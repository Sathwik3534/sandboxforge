"""Prove the seed set is consistent: run every reference solution through the
REAL sandbox against all of its tests and require Accepted.

    python -m scripts.verify_seed [slug ...]
"""

from __future__ import annotations

import inspect
import sys
import time

from scripts.seed import build_tests
from seed.problems import PROBLEMS
from sfsandbox import CheckerSpec, DockerRunner, Judge, TestCase

HARNESS = """
import sys, heapq, random
from collections import Counter, OrderedDict, deque
def ints(s): return list(map(int, s.split()))
def arr(xs): return " ".join(map(str, xs))
{src}
sys.setrecursionlimit(10000)
sys.stdout.write({fn}(sys.stdin.read()) + "\\n")
"""


def main(only: list[str]) -> int:
    judge = Judge(DockerRunner(owner="verify-seed"))
    failures = 0
    for spec in PROBLEMS:
        if only and spec.slug not in only:
            continue
        src = HARNESS.format(src=inspect.getsource(spec.solve), fn=spec.solve.__name__)
        tests = [
            TestCase(t.input.encode(), t.expected.encode(), hidden=not t.is_sample) for t in build_tests(spec)
        ]
        t0 = time.time()
        rep = judge.judge(
            language="python",
            source=src,
            tests=tests,
            time_limit_s=spec.time_limit_ms / 1000,
            memory_mb=spec.memory_limit_mb,
            checker=CheckerSpec(kind=spec.checker),
        )  # type: ignore[arg-type]
        ok = rep.verdict.value == "AC"
        failures += not ok
        print(
            f"{'OK ' if ok else 'FAIL'} {spec.slug:<40} {rep.verdict.value:<4} {rep.passed}/{rep.total} "
            f"max {rep.time_ms:.0f} ms {rep.memory_kb // 1024} MB  ({time.time() - t0:.1f}s)",
            flush=True,
        )
        if not ok and rep.tests:
            print("     ", rep.tests[-1].message, rep.tests[-1].stderr[:300])
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
