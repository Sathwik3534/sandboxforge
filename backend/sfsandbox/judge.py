"""High-level judging pipeline: compile once, run each test in a fresh sandbox,
classify, compare, and stream progress events to a callback."""

from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import asdict, dataclass, field, replace
from typing import Any

from sfsandbox.checker import CheckerSpec, check_output
from sfsandbox.languages import LanguageSpec, load_languages
from sfsandbox.limits import COMPILE_LIMITS, Limits
from sfsandbox.protocol import build_files_tar
from sfsandbox.runner import ExecResult, Runner
from sfsandbox.verdict import Verdict, describe_exit

log = logging.getLogger("sfsandbox.judge")

PREVIEW_BYTES = 4096
INFRA_STATUSES = {"setup_failed", "protocol_error", "docker_error", "hard_timeout", "bad_args"}
OOM_MARKERS = (
    b"MemoryError",
    b"java.lang.OutOfMemoryError",
    b"JavaScript heap out of memory",
    b"std::bad_alloc",
)

JudgeEvent = dict[str, Any]
EventCallback = Callable[[JudgeEvent], None]


class InfraError(RuntimeError):
    """The sandbox infrastructure failed (not the user's fault) -> job should be retried."""


@dataclass(frozen=True, slots=True)
class TestCase:
    __test__ = False  # not a pytest class

    input: bytes
    expected: bytes
    hidden: bool = False
    id: str | int | None = None


@dataclass(slots=True)
class TestOutcome:
    __test__ = False

    index: int
    verdict: Verdict
    time_ms: float
    memory_kb: int
    hidden: bool
    exit_code: int = 0
    message: str = ""
    stdout: str = ""
    stderr: str = ""

    def public(self) -> dict[str, Any]:
        d = asdict(self)
        d["verdict"] = self.verdict.value
        if self.hidden:  # never leak hidden test data/outputs
            d["stdout"] = ""
            d["stderr"] = ""
            # The program picks its exit code, so showing it would let it report hidden input.
            d["exit_code"] = 0
            if self.verdict in (Verdict.WRONG_ANSWER, Verdict.RUNTIME_ERROR):
                d["message"] = ""
        return d


@dataclass(slots=True)
class JudgeReport:
    verdict: Verdict
    compile_output: str = ""
    tests: list[TestOutcome] = field(default_factory=list)
    total: int = 0

    @property
    def passed(self) -> int:
        return sum(1 for t in self.tests if t.verdict == Verdict.ACCEPTED)

    @property
    def time_ms(self) -> float:
        return max((t.time_ms for t in self.tests), default=0.0)

    @property
    def memory_kb(self) -> int:
        return max((t.memory_kb for t in self.tests), default=0)


@dataclass(slots=True)
class PlaygroundResult:
    verdict: Verdict
    stdout: str
    stderr: str
    compile_output: str
    time_ms: float
    memory_kb: int
    exit_code: int
    stdout_truncated: bool


def _text(b: bytes, limit: int = PREVIEW_BYTES) -> str:
    s = b[:limit].decode("utf-8", errors="replace").replace("\0", "\ufffd")  # Postgres text has no NUL
    return s + ("\n…[truncated]" if len(b) > limit else "")


class Judge:
    def __init__(
        self,
        runner: Runner,
        *,
        languages: dict[str, LanguageSpec] | None = None,
        image_prefix: str = "sandboxforge/runner",
    ) -> None:
        self.runner = runner
        self.languages = languages or load_languages()
        self.image_prefix = image_prefix

    # ----------------------------------------------------------- helpers
    def lang(self, key: str) -> LanguageSpec:
        try:
            return self.languages[key]
        except KeyError:
            raise ValueError(f"unsupported language {key!r}") from None

    def run_limits(self, lang: LanguageSpec, time_limit_s: float, memory_mb: int) -> Limits:
        cpu = time_limit_s * lang.time_multiplier
        return Limits(
            cpu_time_s=cpu,
            wall_time_s=cpu * 2 + 1.0,
            memory_mb=memory_mb,
            memory_extra_mb=lang.memory_extra_mb,
            pids=lang.pids,
        ).clamped()

    @staticmethod
    def _infra(res: ExecResult) -> None:
        if res.status in INFRA_STATUSES:
            raise InfraError(f"sandbox {res.status}: {res.detail[:500]}")

    # ----------------------------------------------------------- compile
    def compile(self, lang: LanguageSpec, source: str) -> tuple[bool, bytes, str]:
        """Returns (ok, files_for_run_step, compiler_output)."""
        src_tar = build_files_tar({lang.source_file: source.encode("utf-8")})
        if lang.compile is None:
            return True, src_tar, ""
        step = lang.compile
        limits = COMPILE_LIMITS
        if step.memory_mb:
            limits = replace(limits, memory_mb=step.memory_mb)
        cmd = lang.render(step.cmd, mem_mb=limits.memory_mb, stack_kb=limits.stack_kb)
        res = self.runner.execute(
            image=lang.image(self.image_prefix),
            cmd=cmd,
            files=src_tar,
            stdin=None,
            limits=limits,
            mode="compile",
            artifacts=step.artifacts,
            env=step.env,
        )
        self._infra(res)
        output = _text(res.stderr + res.stdout, 16 * 1024)
        if res.wall_ms >= limits.wall_time_s * 1000 or res.cpu_ms >= limits.cpu_time_s * 1000:
            return False, b"", (output + "\nCompilation timed out.").strip()
        if res.oom_killed:
            return False, b"", (output + "\nCompiler ran out of memory.").strip()
        if res.status == "artifact_too_large":
            return False, b"", "Compiled artifact exceeds the size limit."
        if res.exit_code != 0 or res.status != "ok":
            return False, b"", output or describe_exit(res.exit_code)
        return True, res.artifact, output

    # ----------------------------------------------------------- classify
    @staticmethod
    def classify(res: ExecResult, limits: Limits) -> tuple[Verdict | None, str]:
        """Resource/exit classification before output checking. None = ran fine."""
        if res.oom_killed or res.memory_kb > limits.memory_mb * 1024:
            return Verdict.MEMORY_LIMIT, f"used {res.memory_kb // 1024} MB of {limits.memory_mb} MB"
        if any(m in res.stderr for m in OOM_MARKERS) and res.exit_code != 0:
            return Verdict.MEMORY_LIMIT, "runtime reported out of memory"
        if (
            res.cpu_ms >= limits.cpu_time_s * 1000
            or res.wall_ms >= limits.wall_time_s * 1000
            or res.exit_code == 128 + 24  # SIGXCPU
        ):
            return Verdict.TIME_LIMIT, f"cpu {res.cpu_ms:.0f} ms, wall {res.wall_ms:.0f} ms"
        # The stdout file is capped at exactly output_bytes by RLIMIT_FSIZE; runtimes
        # that ignore SIGXFSZ (CPython) get EFBIG and exit non-zero instead.
        if res.stdout_total >= limits.output_bytes or res.exit_code == 128 + 25:  # SIGXFSZ
            return Verdict.OUTPUT_LIMIT, f"output exceeded {limits.output_bytes // 1024} KB"
        if res.exit_code != 0:
            return Verdict.RUNTIME_ERROR, describe_exit(res.exit_code)
        return None, ""

    def _custom_check(self, checker: CheckerSpec, test: TestCase, actual: bytes) -> tuple[bool, str]:
        assert checker.custom_source
        py = self.lang("python")
        files = build_files_tar(
            {
                "checker.py": checker.custom_source.encode(),
                "input.txt": test.input,
                "expected.txt": test.expected,
                "output.txt": actual,
            }
        )
        res = self.runner.execute(
            image=py.image(self.image_prefix),
            cmd=["python3", "-I", "checker.py", "input.txt", "expected.txt", "output.txt"],
            files=files,
            stdin=None,
            limits=Limits(cpu_time_s=5, wall_time_s=10, memory_mb=256),
        )
        self._infra(res)
        return res.exit_code == 0, _text(res.stdout, 256).strip()

    # ----------------------------------------------------------- judge
    def judge(
        self,
        *,
        language: str,
        source: str,
        tests: list[TestCase],
        time_limit_s: float,
        memory_mb: int,
        checker: CheckerSpec | None = None,
        on_event: EventCallback | None = None,
        stop_on_failure: bool = True,
    ) -> JudgeReport:
        emit = on_event or (lambda _e: None)
        checker = checker or CheckerSpec()
        lang = self.lang(language)
        report = JudgeReport(verdict=Verdict.ACCEPTED, total=len(tests))

        emit({"type": "compiling"})
        ok, run_files, compile_out = self.compile(lang, source)
        report.compile_output = compile_out
        emit({"type": "compiled", "ok": ok, "output": compile_out})
        if not ok:
            report.verdict = Verdict.COMPILE_ERROR
            emit({"type": "done", "verdict": report.verdict.value})
            return report

        limits = self.run_limits(lang, time_limit_s, memory_mb)
        cmd = lang.render(lang.run.cmd, mem_mb=memory_mb, stack_kb=limits.stack_kb)
        image = lang.image(self.image_prefix)
        for i, test in enumerate(tests):
            emit({"type": "running", "index": i, "total": len(tests)})
            res = self.runner.execute(
                image=image,
                cmd=cmd,
                files=run_files,
                stdin=test.input,
                limits=limits,
                env=lang.run.env,
            )
            self._infra(res)
            verdict, msg = self.classify(res, limits)
            if verdict is None:
                if checker.kind == "custom":
                    accepted, msg = self._custom_check(checker, test, res.stdout)
                else:
                    accepted, msg = check_output(checker, test.expected, res.stdout)
                verdict = Verdict.ACCEPTED if accepted else Verdict.WRONG_ANSWER
            outcome = TestOutcome(
                index=i,
                verdict=verdict,
                time_ms=round(res.cpu_ms, 1),
                memory_kb=res.memory_kb,
                hidden=test.hidden,
                exit_code=res.exit_code,
                message=msg,
                stdout=_text(res.stdout),
                stderr=_text(res.stderr),
            )
            report.tests.append(outcome)
            emit({"type": "test_result", **outcome.public()})
            if verdict != Verdict.ACCEPTED:
                report.verdict = verdict
                if stop_on_failure:
                    break
        emit({"type": "done", "verdict": report.verdict.value})
        return report

    # ----------------------------------------------------------- playground
    def run_playground(
        self,
        *,
        language: str,
        source: str,
        stdin: bytes,
        time_limit_s: float = 2.0,
        memory_mb: int = 256,
        on_event: EventCallback | None = None,
    ) -> PlaygroundResult:
        emit = on_event or (lambda _e: None)
        lang = self.lang(language)
        emit({"type": "compiling"})
        ok, run_files, compile_out = self.compile(lang, source)
        emit({"type": "compiled", "ok": ok, "output": compile_out})
        if not ok:
            return PlaygroundResult(Verdict.COMPILE_ERROR, "", "", compile_out, 0, 0, 0, False)
        limits = replace(self.run_limits(lang, time_limit_s, memory_mb), stdout_return_bytes=64 * 1024)
        emit({"type": "running", "index": 0, "total": 1})
        res = self.runner.execute(
            image=lang.image(self.image_prefix),
            cmd=lang.render(lang.run.cmd, mem_mb=memory_mb, stack_kb=limits.stack_kb),
            files=run_files,
            stdin=stdin,
            limits=limits,
            env=lang.run.env,
        )
        self._infra(res)
        verdict, _ = self.classify(res, limits)
        return PlaygroundResult(
            verdict=verdict or Verdict.ACCEPTED,
            stdout=_text(res.stdout, 64 * 1024),
            stderr=_text(res.stderr, 16 * 1024),
            compile_output=compile_out,
            time_ms=round(res.cpu_ms, 1),
            memory_kb=res.memory_kb,
            exit_code=res.exit_code,
            stdout_truncated=res.stdout_truncated,
        )
