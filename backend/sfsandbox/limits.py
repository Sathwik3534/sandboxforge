from __future__ import annotations

import math
from dataclasses import dataclass, replace

MiB = 1024 * 1024


@dataclass(frozen=True, slots=True)
class Limits:
    """Resource limits for ONE sandboxed execution.

    Every field is bounded by :meth:`clamped` so a malicious/buggy problem
    definition or job payload can't ask the worker for unbounded resources.
    """

    cpu_time_s: float = 2.0
    wall_time_s: float = 5.0
    memory_mb: int = 256
    #: extra cgroup headroom for runtime overhead (JVM etc.), not visible to users
    memory_extra_mb: int = 0
    pids: int = 32
    cpus: float = 1.0
    stack_kb: int = 64 * 1024
    #: max bytes the program may write to stdout (RLIMIT_FSIZE on the file)
    output_bytes: int = 8 * MiB
    #: how much of stdout/stderr is shipped back to the worker
    stdout_return_bytes: int = 8 * MiB
    stderr_return_bytes: int = 64 * 1024
    #: compile artifacts (binaries/classes) cap
    artifact_bytes: int = 64 * MiB
    #: tmpfs size for /work (scratch dir)
    scratch_mb: int = 64

    def clamped(self) -> Limits:
        return replace(
            self,
            cpu_time_s=_clamp(self.cpu_time_s, 0.1, 30.0),
            wall_time_s=_clamp(self.wall_time_s, 0.2, 60.0),
            memory_mb=int(_clamp(self.memory_mb, 16, 2048)),
            memory_extra_mb=int(_clamp(self.memory_extra_mb, 0, 1024)),
            pids=int(_clamp(self.pids, 8, 256)),
            cpus=_clamp(self.cpus, 0.1, 4.0),
            stack_kb=int(_clamp(self.stack_kb, 1024, 512 * 1024)),
            output_bytes=int(_clamp(self.output_bytes, 1024, 64 * MiB)),
            stdout_return_bytes=int(_clamp(self.stdout_return_bytes, 0, 64 * MiB)),
            stderr_return_bytes=int(_clamp(self.stderr_return_bytes, 0, 1 * MiB)),
            artifact_bytes=int(_clamp(self.artifact_bytes, 0, 256 * MiB)),
            scratch_mb=int(_clamp(self.scratch_mb, 4, 512)),
        )

    @property
    def fsize_kb(self) -> int:
        return max(1, math.ceil(self.output_bytes / 1024))

    def container_memory_mb(self, input_bytes: int = 0) -> int:
        """cgroup memory.max for the container.

        tmpfs pages (input file, captured output, scratch files) are charged to
        the container's memory cgroup, so we add headroom for them; the user's
        *own* usage is then checked against ``memory_mb`` from the measured
        peak (see ExecResult.memory_kb).
        """
        io = (input_bytes + self.output_bytes + self.stderr_return_bytes) / MiB
        return int(self.memory_mb + self.memory_extra_mb + io + 24)


def _clamp(v: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, v))


# Compile steps get looser limits than run steps but are still bounded.
COMPILE_LIMITS = Limits(
    cpu_time_s=15.0,
    wall_time_s=30.0,
    memory_mb=768,
    pids=64,
    cpus=2.0,
    output_bytes=1 * MiB,
    stdout_return_bytes=64 * 1024,
    stderr_return_bytes=64 * 1024,
    artifact_bytes=64 * MiB,
    scratch_mb=128,
)
