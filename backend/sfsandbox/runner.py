"""Pluggable sandbox runners.

`Runner` is the interface the judge talks to. `DockerRunner` implements it with
fresh, disposable, locked-down containers; `GVisorRunner` is the same thing on
the runsc runtime (user-space kernel). An nsjail/isolate runner only needs to
implement :meth:`Runner.execute`.
"""

from __future__ import annotations

import contextlib
import logging
import os
import shutil
import subprocess
import threading
import time
import uuid
from abc import ABC, abstractmethod
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import IO, Literal

from sfsandbox.limits import Limits
from sfsandbox.protocol import MAX_HEADER, ProtocolError, build_outer_tar, parse_frame

log = logging.getLogger("sfsandbox.runner")

SECCOMP_PROFILE = Path(__file__).with_name("images") / "seccomp.json"
LABEL_MANAGED = "dev.sandboxforge.managed"
LABEL_OWNER = "dev.sandboxforge.owner"
LABEL_CREATED = "dev.sandboxforge.created"
SANDBOX_UID = 10001

ExecStatus = Literal[
    "ok",
    "setup_failed",
    "artifact_too_large",
    "artifact_failed",
    "no_artifacts",
    "protocol_error",
    "hard_timeout",
    "docker_error",
    "bad_args",
]


@dataclass(slots=True)
class ExecResult:
    status: str
    exit_code: int = 0
    wall_ms: float = 0.0
    cpu_ms: float = 0.0
    memory_kb: int = 0
    oom_killed: bool = False
    stdout: bytes = b""
    stdout_total: int = 0
    stderr: bytes = b""
    artifact: bytes = b""
    detail: str = ""
    container: str = ""
    timings: dict[str, float] = field(default_factory=dict)

    @property
    def stdout_truncated(self) -> bool:
        return self.stdout_total > len(self.stdout)


class Runner(ABC):
    """Executes one command in a fresh sandbox and tears it down."""

    @abstractmethod
    def execute(
        self,
        *,
        image: str,
        cmd: list[str],
        files: bytes | None,
        stdin: bytes | None,
        limits: Limits,
        mode: Literal["compile", "run"] = "run",
        artifacts: tuple[str, ...] = (),
        env: dict[str, str] | None = None,
    ) -> ExecResult: ...

    def reap_orphans(self, *, older_than_s: float | None = None) -> int:  # pragma: no cover - optional
        return 0


class DockerRunner(Runner):
    runtime: str | None = None

    def __init__(
        self,
        *,
        docker_bin: str | None = None,
        owner: str | None = None,
        seccomp_profile: Path | None = SECCOMP_PROFILE,
        startup_grace_s: float = 20.0,
        observer: Callable[[str, float], None] | None = None,
    ) -> None:
        self.docker = docker_bin or shutil.which("docker") or "docker"
        self.owner = owner or f"local-{os.getpid()}"
        self.seccomp_profile = seccomp_profile
        self.startup_grace_s = startup_grace_s
        #: optional metrics hook: observer(mode, seconds) per container lifecycle
        self.observer = observer

    # ------------------------------------------------------------------ argv
    def build_argv(
        self,
        *,
        name: str,
        image: str,
        cmd: list[str],
        limits: Limits,
        mode: str,
        artifacts: tuple[str, ...],
        input_bytes: int,
        env: dict[str, str] | None,
    ) -> list[str]:
        lim = limits.clamped()
        mem = lim.container_memory_mb(input_bytes)
        sf_mb = max(
            8,
            (input_bytes + lim.output_bytes + lim.stderr_return_bytes + lim.artifact_bytes) // (1 << 20) + 8,
        )
        # fmt: off
        argv = [
            self.docker, "run", "-i", "--rm",
            "--name", name,
            "--label", f"{LABEL_MANAGED}=1",
            "--label", f"{LABEL_OWNER}={self.owner}",
            "--label", f"{LABEL_CREATED}={int(time.time())}",
            "--init",                                    # tini as PID 1: reaps zombies
            "--network", "none",                         # no network stack beyond loopback
            "--read-only",                               # immutable rootfs
            "--user", "0:0",                             # only the shim; code runs as 10001
            "--cap-drop", "ALL",
            # Just enough for the uid-0 shim: setpriv (SETUID/SETGID) and killing
            # uid-10001 stragglers in its own pid namespace (KILL). setuid() to a
            # non-zero uid clears all of these before user code runs.
            "--cap-add", "SETUID", "--cap-add", "SETGID", "--cap-add", "KILL",
            "--security-opt", "no-new-privileges",
            "--pids-limit", str(lim.pids),               # fork-bomb protection
            "--cpus", f"{lim.cpus:g}",
            "--memory", f"{mem}m",
            "--memory-swap", f"{mem}m",                  # no swap
            "--ulimit", "core=0:0",
            "--ulimit", "nofile=256:256",
            "--ipc", "none",
            "--hostname", "sandbox",
            "--log-driver", "none",                      # nothing persisted by dockerd
            "--stop-timeout", "1",
            # (the /tmp below is the sandbox's own tmpfs, not a host temp dir)
            "--tmpfs", f"/work:rw,exec,nosuid,nodev,size={lim.scratch_mb}m,uid={SANDBOX_UID},gid={SANDBOX_UID},mode=0755",
            "--tmpfs", "/tmp:rw,noexec,nosuid,nodev,size=32m,mode=1777",  # noqa: S108  # nosec B108
            "--tmpfs", f"/sf:rw,noexec,nosuid,nodev,size={sf_mb}m,mode=0700",
        ]
        # fmt: on
        if self.seccomp_profile is not None and self.runtime is None:
            argv += ["--security-opt", f"seccomp={self.seccomp_profile}"]
        if self.runtime:
            argv += ["--runtime", self.runtime]
        argv.append(image)

        # sfwrap positional args (see images/sfwrap.sh)
        argv += [
            mode,
            f"{lim.cpu_time_s:g}",
            f"{lim.wall_time_s:g}",
            str(lim.stdout_return_bytes),
            str(lim.stderr_return_bytes),
            str(lim.fsize_kb),
            str(lim.stack_kb),
            str(lim.artifact_bytes),
            " ".join(artifacts) if artifacts else "-",
            "--",
            "env",
            "-i",
            "HOME=/work",
            "TMPDIR=/tmp",
            "LANG=C.UTF-8",
            "PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin:/opt/java/openjdk/bin",
            *[f"{k}={v}" for k, v in (env or {}).items()],
            *cmd,
        ]
        return argv

    # --------------------------------------------------------------- execute
    def execute(
        self,
        *,
        image: str,
        cmd: list[str],
        files: bytes | None,
        stdin: bytes | None,
        limits: Limits,
        mode: Literal["compile", "run"] = "run",
        artifacts: tuple[str, ...] = (),
        env: dict[str, str] | None = None,
    ) -> ExecResult:
        lim = limits.clamped()
        name = f"sf-{uuid.uuid4().hex[:20]}"
        stdin_tar = build_outer_tar(files, stdin)
        argv = self.build_argv(
            name=name,
            image=image,
            cmd=cmd,
            limits=lim,
            mode=mode,
            artifacts=artifacts,
            input_bytes=len(stdin or b""),
            env=env,
        )
        cap = MAX_HEADER + lim.stdout_return_bytes + lim.stderr_return_bytes + lim.artifact_bytes
        hard_timeout = lim.wall_time_s + self.startup_grace_s

        t0 = time.perf_counter()
        proc = subprocess.Popen(argv, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        out_buf = bytearray()
        err_buf = bytearray()
        overflow = threading.Event()

        def feed() -> None:
            assert proc.stdin is not None
            try:
                proc.stdin.write(stdin_tar)
            except OSError:
                pass
            finally:
                with contextlib.suppress(OSError):
                    proc.stdin.close()

        def drain(stream: IO[bytes], buf: bytearray, limit: int, flag: bool) -> None:
            while True:
                chunk = stream.read(65536)
                if not chunk:
                    return
                room = limit - len(buf)
                if room > 0:
                    buf.extend(chunk[:room])
                if len(chunk) > room and flag:
                    overflow.set()
                    self._kill(name)
                    # keep draining so the CLI can exit, but discard

        assert proc.stdout is not None and proc.stderr is not None
        threads = [
            threading.Thread(target=feed, daemon=True),
            threading.Thread(target=drain, args=(proc.stdout, out_buf, cap, True), daemon=True),
            threading.Thread(target=drain, args=(proc.stderr, err_buf, 16 * 1024, False), daemon=True),
        ]
        for t in threads:
            t.start()

        timed_out = False
        try:
            proc.wait(timeout=hard_timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            self._kill(name)
            proc.kill()
            proc.wait(timeout=30)
        for t in threads:
            t.join(timeout=10)
        elapsed = time.perf_counter() - t0
        if self.observer is not None:
            self.observer(mode, elapsed)

        if timed_out or overflow.is_set() or proc.returncode != 0:
            self._kill(name)  # belt and braces; --rm normally removes it

        if timed_out:
            return ExecResult(
                status="hard_timeout",
                detail="sandbox exceeded hard wall-clock deadline",
                wall_ms=elapsed * 1000,
                container=name,
            )
        if overflow.is_set():
            return ExecResult(
                status="protocol_error", detail="sandbox produced more output than negotiated", container=name
            )
        try:
            frame = parse_frame(
                bytes(out_buf),
                max_out=lim.stdout_return_bytes,
                max_err=lim.stderr_return_bytes,
                max_art=lim.artifact_bytes,
            )
        except ProtocolError as exc:
            detail = f"{exc}; docker exit={proc.returncode}; {bytes(err_buf[:2000]).decode(errors='replace')}"
            status = "docker_error" if proc.returncode not in (0, None) else "protocol_error"
            log.warning("sandbox frame error: %s", detail)
            return ExecResult(status=status, detail=detail, container=name)

        user_mem = max(0, frame.mem_peak - frame.mem_base - frame.out_total - frame.err_total)
        return ExecResult(
            status=frame.status,
            exit_code=frame.exit_code,
            wall_ms=frame.wall_us / 1000,
            cpu_ms=frame.cpu_us / 1000,
            memory_kb=user_mem // 1024,
            oom_killed=frame.oom_kills > 0,
            stdout=frame.stdout,
            stdout_total=frame.out_total,
            stderr=frame.stderr,
            artifact=frame.artifact,
            container=name,
            timings={"total_ms": elapsed * 1000},
        )

    # ---------------------------------------------------------------- cleanup
    def _kill(self, name: str) -> None:
        subprocess.run([self.docker, "rm", "-f", name], capture_output=True, timeout=30, check=False)

    def reap_orphans(self, *, older_than_s: float | None = None, all_owners: bool = False) -> int:
        """Remove sandbox containers left behind by a crashed worker.

        On worker start we reap everything we own; periodically we also reap
        any managed container older than ``older_than_s`` regardless of owner.
        """
        filt = ["--filter", f"label={LABEL_MANAGED}=1"]
        if not all_owners:
            filt += ["--filter", f"label={LABEL_OWNER}={self.owner}"]
        fmt = '{{.ID}} {{.Label "' + LABEL_CREATED + '"}}'
        res = subprocess.run(
            [self.docker, "ps", "-a", *filt, "--format", fmt],
            capture_output=True,
            text=True,
            timeout=30,
            check=False,
        )
        now = time.time()
        victims: list[str] = []
        for line in res.stdout.splitlines():
            parts = line.split()
            if not parts:
                continue
            created = float(parts[1]) if len(parts) > 1 and parts[1].isdigit() else 0.0
            if older_than_s is None or now - created > older_than_s:
                victims.append(parts[0])
        if victims:
            subprocess.run([self.docker, "rm", "-f", *victims], capture_output=True, timeout=60, check=False)
            log.info("reaped %d orphan sandbox containers", len(victims))
        return len(victims)


class GVisorRunner(DockerRunner):
    """Same contract, but containers run on gVisor's user-space kernel (runsc).

    Requires runsc to be registered with dockerd (see docs/SANDBOX.md). gVisor
    applies its own syscall filtering, so the custom seccomp profile is not
    passed (it would only constrain the Sentry's view, not the host).
    """

    runtime = "runsc"


def make_runner(kind: str = "docker", **kwargs: object) -> Runner:
    if kind == "docker":
        return DockerRunner(**kwargs)  # type: ignore[arg-type]
    if kind == "gvisor":
        return GVisorRunner(**kwargs)  # type: ignore[arg-type]
    raise ValueError(f"unknown runner {kind!r}")
