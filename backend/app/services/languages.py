"""Language metadata for the API. Reads the same languages.yaml the sandbox
uses but only as *data* - the API image does not ship the sandbox library."""

from __future__ import annotations

import os
from functools import lru_cache
from pathlib import Path
from typing import Any

import yaml

_DEFAULT = Path(__file__).resolve().parents[2] / "sfsandbox" / "languages.yaml"


@lru_cache
def languages() -> dict[str, dict[str, Any]]:
    path = Path(os.environ.get("SF_LANGUAGES_FILE", str(_DEFAULT)))
    with path.open(encoding="utf-8") as fh:
        data: dict[str, dict[str, Any]] = yaml.safe_load(fh)
    return data


def is_supported(key: str) -> bool:
    return key in languages()
