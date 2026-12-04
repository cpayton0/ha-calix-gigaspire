"""Helpers to load sanitized gateway fixtures."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

FIXTURES = Path(__file__).parent / "fixtures"
DEFAULT_SET = "gs5229xg_exos_26.1"


def load_raw(name: str, fixture_set: str = DEFAULT_SET) -> str:
    folder = FIXTURES / fixture_set
    for suffix in (".json", ".txt"):
        path = folder / f"{name}{suffix}"
        if path.exists():
            return path.read_text(encoding="utf-8")
    raise FileNotFoundError(name)


def load_json(name: str, fixture_set: str = DEFAULT_SET) -> Any:
    return json.loads(load_raw(name, fixture_set))
