from __future__ import annotations

from enum import StrEnum


class Verdict(StrEnum):
    ACCEPTED = "AC"
    WRONG_ANSWER = "WA"
    TIME_LIMIT = "TLE"
    MEMORY_LIMIT = "MLE"
    OUTPUT_LIMIT = "OLE"
    RUNTIME_ERROR = "RE"
    COMPILE_ERROR = "CE"
    INTERNAL_ERROR = "IE"

    @property
    def label(self) -> str:
        return _LABELS[self]

    @property
    def is_final_failure(self) -> bool:
        return self not in (Verdict.ACCEPTED,)


_LABELS = {
    Verdict.ACCEPTED: "Accepted",
    Verdict.WRONG_ANSWER: "Wrong Answer",
    Verdict.TIME_LIMIT: "Time Limit Exceeded",
    Verdict.MEMORY_LIMIT: "Memory Limit Exceeded",
    Verdict.OUTPUT_LIMIT: "Output Limit Exceeded",
    Verdict.RUNTIME_ERROR: "Runtime Error",
    Verdict.COMPILE_ERROR: "Compile Error",
    Verdict.INTERNAL_ERROR: "Internal Error",
}

# Precedence when aggregating: the first failing test decides, but if we ever
# aggregate across tests without short-circuiting, the "worst" wins.
SEVERITY = [
    Verdict.INTERNAL_ERROR,
    Verdict.COMPILE_ERROR,
    Verdict.RUNTIME_ERROR,
    Verdict.MEMORY_LIMIT,
    Verdict.TIME_LIMIT,
    Verdict.OUTPUT_LIMIT,
    Verdict.WRONG_ANSWER,
    Verdict.ACCEPTED,
]

SIGNAL_NAMES = {
    4: "SIGILL",
    6: "SIGABRT",
    7: "SIGBUS",
    8: "SIGFPE",
    9: "SIGKILL",
    11: "SIGSEGV",
    13: "SIGPIPE",
    15: "SIGTERM",
    24: "SIGXCPU",
    25: "SIGXFSZ",
}


def describe_exit(code: int) -> str:
    if code > 128 and (code - 128) in SIGNAL_NAMES:
        return f"killed by {SIGNAL_NAMES[code - 128]}"
    return f"exit code {code}"
