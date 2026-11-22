from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

_DEFAULT_PATH = Path(__file__).with_name("languages.yaml")
_SAFE_NAME = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.-]{0,63}$")
_SAFE_KEY = re.compile(r"^[a-z][a-z0-9_]{0,31}$")


@dataclass(frozen=True, slots=True)
class Step:
    cmd: tuple[str, ...]
    artifacts: tuple[str, ...] = ()
    env: dict[str, str] = field(default_factory=dict)
    memory_mb: int | None = None


@dataclass(frozen=True, slots=True)
class LanguageSpec:
    key: str
    display_name: str
    base_image: str
    monaco: str
    source_file: str
    time_multiplier: float
    memory_extra_mb: int
    pids: int
    run: Step
    compile: Step | None
    template: str

    def image(self, prefix: str) -> str:
        return f"{prefix}-{self.key}:latest"

    def render(self, cmd: tuple[str, ...], *, mem_mb: int, stack_kb: int) -> list[str]:
        return [c.replace("{mem_mb}", str(mem_mb)).replace("{stack_kb}", str(stack_kb)) for c in cmd]


def _step(raw: dict[str, Any] | None) -> Step | None:
    if raw is None:
        return None
    cmd = tuple(str(c) for c in raw["cmd"])
    if not cmd:
        raise ValueError("empty cmd")
    env = {str(k): str(v) for k, v in (raw.get("env") or {}).items()}
    for k in env:
        if not re.fullmatch(r"[A-Z_][A-Z0-9_]*", k):
            raise ValueError(f"bad env var name {k!r}")
    return Step(
        cmd=cmd,
        artifacts=tuple(str(a) for a in raw.get("artifacts") or ()),
        env=env,
        memory_mb=raw.get("memory_mb"),
    )


def parse_languages(data: dict[str, Any]) -> dict[str, LanguageSpec]:
    out: dict[str, LanguageSpec] = {}
    for key, raw in data.items():
        if not _SAFE_KEY.match(key):
            raise ValueError(f"invalid language key {key!r}")
        src = str(raw["source_file"])
        if not _SAFE_NAME.match(src):
            raise ValueError(f"unsafe source_file {src!r}")
        run = _step(raw["run"])
        assert run is not None
        out[key] = LanguageSpec(
            key=key,
            display_name=str(raw["display_name"]),
            base_image=str(raw["base_image"]),
            monaco=str(raw.get("monaco", key)),
            source_file=src,
            time_multiplier=float(raw.get("time_multiplier", 1.0)),
            memory_extra_mb=int(raw.get("memory_extra_mb", 0)),
            pids=int(raw.get("pids", 32)),
            run=run,
            compile=_step(raw.get("compile")),
            template=str(raw.get("template", "")),
        )
    return out


@lru_cache(maxsize=4)
def load_languages(path: str | None = None) -> dict[str, LanguageSpec]:
    p = Path(path) if path else _DEFAULT_PATH
    with p.open(encoding="utf-8") as fh:
        return parse_languages(yaml.safe_load(fh))
