from __future__ import annotations

import pytest

from sfsandbox import CheckerSpec, Judge, Limits, TestCase, Verdict, check_output
from sfsandbox.protocol import ProtocolError, build_files_tar, parse_frame
from sfsandbox.runner import ExecResult, Runner

LIM = Limits(cpu_time_s=1, wall_time_s=3, memory_mb=64, output_bytes=1024)


@pytest.mark.parametrize(
    "res,expected",
    [
        (ExecResult("ok", exit_code=0, cpu_ms=10, wall_ms=12), None),
        (ExecResult("ok", exit_code=137, oom_killed=True), Verdict.MEMORY_LIMIT),
        (ExecResult("ok", exit_code=0, memory_kb=70 * 1024), Verdict.MEMORY_LIMIT),
        (ExecResult("ok", exit_code=1, stderr=b"MemoryError"), Verdict.MEMORY_LIMIT),
        (ExecResult("ok", exit_code=137, cpu_ms=1000), Verdict.TIME_LIMIT),
        (ExecResult("ok", exit_code=137, wall_ms=3000), Verdict.TIME_LIMIT),
        (ExecResult("ok", exit_code=152), Verdict.TIME_LIMIT),  # SIGXCPU
        (ExecResult("ok", exit_code=153), Verdict.OUTPUT_LIMIT),  # SIGXFSZ
        (ExecResult("ok", exit_code=1, stdout_total=1024), Verdict.OUTPUT_LIMIT),  # CPython: EFBIG
        (ExecResult("ok", exit_code=139), Verdict.RUNTIME_ERROR),  # SIGSEGV
        (ExecResult("ok", exit_code=1), Verdict.RUNTIME_ERROR),
    ],
)
def test_classify(res: ExecResult, expected: Verdict | None) -> None:
    assert Judge.classify(res, LIM)[0] == expected


def test_mle_takes_precedence_over_tle() -> None:
    res = ExecResult("ok", exit_code=137, oom_killed=True, cpu_ms=5000)
    assert Judge.classify(res, LIM)[0] == Verdict.MEMORY_LIMIT


@pytest.mark.parametrize(
    "kind,exp,act,ok",
    [
        ("exact", b"1 2\n", b"1 2", True),
        ("exact", b"1 2\n", b"1  2\n", False),
        ("exact", b"a\r\nb\r\n", b"a\nb\n", True),
        ("whitespace", b"1 2\n3", b"1\n2   3\n\n", True),
        ("whitespace", b"1 2", b"1 3", False),
        ("whitespace", b"1 2", b"1 2 3", False),
        ("float", b"0.333333", b"0.3333331", True),
        ("float", b"0.5", b"0.51", False),
        ("float", b"1e9", b"1000000000.0004", True),
        ("float", b"1.0", b"nan", False),
        ("float", b"abc 1.0", b"abc 1.0000000001", True),
        ("float", b"abc", b"abd", False),
    ],
)
def test_checkers(kind: str, exp: bytes, act: bytes, ok: bool) -> None:
    assert check_output(CheckerSpec(kind=kind), exp, act)[0] is ok  # type: ignore[arg-type]


def test_checker_handles_garbage_bytes() -> None:
    assert check_output(CheckerSpec("whitespace"), b"ok", b"\xff\xfe\x00ok")[0] is False


def _frame(out: bytes = b"7\n", err: bytes = b"", art: bytes = b"", **kw: int | str) -> bytes:
    f = {
        "status": "ok",
        "exit": 0,
        "wall_us": 1000,
        "cpu_us": 900,
        "mem_peak": 9 << 20,
        "mem_base": 1 << 20,
        "oom": 0,
        "out_total": len(out),
        "out": len(out),
        "err_total": len(err),
        "err": len(err),
        "art": len(art),
    }
    f.update(kw)
    head = ("SFRAME1 " + " ".join(f"{k}={v}" for k, v in f.items()) + "\n").encode()
    return head + out + err + art


def test_frame_roundtrip() -> None:
    fr = parse_frame(_frame(err=b"warn"), max_out=100, max_err=100, max_art=0)
    assert fr.stdout == b"7\n" and fr.stderr == b"warn" and fr.cpu_us == 900


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"garbage",
        _frame()[:-1],  # truncated
        _frame() + b"extra",  # trailing junk
        _frame(out=b"x" * 200),  # over negotiated cap
        b"SFRAME1 status=ok exit=0; rm -rf / \n",  # injection-y header
        _frame().replace(b"exit=0", b"exit=-1"),
    ],
)
def test_frame_rejects_malformed(raw: bytes) -> None:
    with pytest.raises(ProtocolError):
        parse_frame(raw, max_out=100, max_err=100, max_art=0)


def test_files_tar_refuses_path_traversal() -> None:
    for bad in ("../x", "/etc/passwd", ".hidden", "a/b", ""):
        with pytest.raises(ValueError):
            build_files_tar({bad: b"x"})


class FakeRunner(Runner):
    """Scripted runner: compile ok, then returns queued results per test."""

    def __init__(self, results: list[ExecResult]) -> None:
        self.results = results
        self.calls = 0

    def execute(self, **kw):  # type: ignore[no-untyped-def,override]
        self.calls += 1
        if kw.get("mode") == "compile":
            return ExecResult("ok", artifact=b"tar")
        return self.results.pop(0)


def test_judge_stops_on_first_failure_and_emits_timeline() -> None:
    runner = FakeRunner(
        [
            ExecResult("ok", stdout=b"1\n", stdout_total=2),
            ExecResult("ok", stdout=b"9\n", stdout_total=2),
            ExecResult("ok", stdout=b"3\n", stdout_total=2),
        ]
    )
    events: list[dict] = []
    rep = Judge(runner).judge(
        language="cpp",
        source="int main(){}",
        time_limit_s=1,
        memory_mb=64,
        on_event=events.append,
        tests=[TestCase(b"", b"1"), TestCase(b"", b"2", hidden=True), TestCase(b"", b"3")],
    )
    assert rep.verdict == Verdict.WRONG_ANSWER and rep.passed == 1 and len(rep.tests) == 2
    assert runner.calls == 3  # compile + 2 tests; third never ran
    assert [e["type"] for e in events] == [
        "compiling",
        "compiled",
        "running",
        "test_result",
        "running",
        "test_result",
        "done",
    ]
    assert events[5]["stdout"] == ""  # hidden test output masked in the live event too


def test_judge_compile_error() -> None:
    class CE(FakeRunner):
        def execute(self, **kw):  # type: ignore[no-untyped-def,override]
            return ExecResult("ok", exit_code=1, stderr=b"main.cpp:1: error: expected ';'")

    rep = Judge(CE([])).judge(
        language="cpp", source="x", tests=[TestCase(b"", b"")], time_limit_s=1, memory_mb=64
    )
    assert rep.verdict == Verdict.COMPILE_ERROR and "expected ';'" in rep.compile_output


def test_judge_infra_failure_raises() -> None:
    from sfsandbox.judge import InfraError

    class Broken(FakeRunner):
        def execute(self, **kw):  # type: ignore[no-untyped-def,override]
            return ExecResult("docker_error", detail="daemon down")

    with pytest.raises(InfraError):
        Judge(Broken([])).judge(
            language="cpp", source="x", tests=[TestCase(b"", b"")], time_limit_s=1, memory_mb=64
        )


def test_limits_are_clamped() -> None:
    lim = Limits(cpu_time_s=10_000, memory_mb=1 << 20, pids=100_000, output_bytes=1 << 40).clamped()
    assert lim.cpu_time_s <= 30 and lim.memory_mb <= 2048 and lim.pids <= 256 and lim.output_bytes <= 64 << 20


def test_language_registry_rejects_unsafe_entries() -> None:
    from sfsandbox.languages import parse_languages

    base = {"display_name": "x", "base_image": "x", "source_file": "main.x", "run": {"cmd": ["x"]}}
    with pytest.raises(ValueError):
        parse_languages({"bad key": base})
    with pytest.raises(ValueError):
        parse_languages({"x": {**base, "source_file": "../../etc/passwd"}})
    assert "python" in parse_languages({"python": base})
