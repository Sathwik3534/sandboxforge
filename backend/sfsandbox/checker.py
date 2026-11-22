"""Output checkers. Pure functions over bytes; never trust either side's format."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

CheckerKind = Literal["exact", "whitespace", "float", "custom"]


@dataclass(frozen=True, slots=True)
class CheckerSpec:
    kind: CheckerKind = "whitespace"
    float_abs_tol: float = 1e-6
    float_rel_tol: float = 1e-6
    #: Python source for kind == "custom"; executed *inside the sandbox* by the judge
    custom_source: str | None = None


def _decode(b: bytes) -> str:
    return b.decode("utf-8", errors="replace")


def _normalize_exact(s: str) -> str:
    # "exact" still forgives CRLF and a single trailing newline difference,
    # which is what every online judge does in practice.
    s = s.replace("\r\n", "\n")
    return s[:-1] if s.endswith("\n") else s


def check_output(spec: CheckerSpec, expected: bytes, actual: bytes) -> tuple[bool, str]:
    """Return (accepted, short human-readable reason)."""
    if spec.kind == "exact":
        ok = _normalize_exact(_decode(expected)) == _normalize_exact(_decode(actual))
        return ok, "" if ok else "output differs"

    exp_tokens = _decode(expected).split()
    act_tokens = _decode(actual).split()

    if spec.kind == "whitespace":
        if exp_tokens == act_tokens:
            return True, ""
        return False, _first_diff(exp_tokens, act_tokens)

    if spec.kind == "float":
        if len(exp_tokens) != len(act_tokens):
            return False, f"expected {len(exp_tokens)} tokens, got {len(act_tokens)}"
        for i, (e, a) in enumerate(zip(exp_tokens, act_tokens, strict=True)):
            if e == a:
                continue
            try:
                ef, af = float(e), float(a)
            except ValueError:
                return False, f"token {i + 1}: expected {e[:32]!r}, got {a[:32]!r}"
            if not (math.isfinite(ef) and math.isfinite(af)):
                return False, f"token {i + 1}: non-finite value"
            if not math.isclose(ef, af, rel_tol=spec.float_rel_tol, abs_tol=spec.float_abs_tol):
                return False, f"token {i + 1}: expected {e[:32]}, got {a[:32]}"
        return True, ""

    raise ValueError(f"checker {spec.kind!r} must be run by the judge")


def _first_diff(exp: list[str], act: list[str]) -> str:
    for i, (e, a) in enumerate(zip(exp, act, strict=False)):
        if e != a:
            return f"token {i + 1}: expected {e[:32]!r}, got {a[:32]!r}"
    if len(exp) != len(act):
        return f"expected {len(exp)} tokens, got {len(act)}"
    return "output differs"
