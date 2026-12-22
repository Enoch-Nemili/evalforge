"""Test cases and the YAML files that hold them."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import BaseModel, Field, field_validator

CHECK_TYPES = {"contains", "not_contains", "regex", "numeric", "refusal", "judge"}


class Check(BaseModel):
    """One assertion about a model answer.

    type:
        contains      every string in ``value`` appears (case-insensitive)
        not_contains  no string in ``value`` appears
        regex         ``value`` matches somewhere in the answer
        numeric       a number within ``tolerance`` of ``value`` appears
        refusal       the answer declines (``value: true``) or does not (``value: false``)
        judge         an LLM judge scores the answer against ``rubric`` from 1 to 5
    """

    type: str
    value: Any = None
    tolerance: float = 0.0
    rubric: str | None = None
    min_score: int = 4

    @field_validator("type")
    @classmethod
    def _known(cls, v: str) -> str:
        if v not in CHECK_TYPES:
            raise ValueError(f"unknown check type {v!r}; expected one of {sorted(CHECK_TYPES)}")
        return v


class Case(BaseModel):
    """One test input with the checks its answer must pass."""

    id: str
    input: str
    tags: list[str] = Field(default_factory=list)
    checks: list[Check] = Field(default_factory=list)

    @property
    def critical(self) -> bool:
        return "critical" in self.tags


def load_cases(path: str | Path) -> list[Case]:
    """Load cases from a YAML file holding a list, or a mapping with a ``cases`` key."""
    raw = yaml.safe_load(Path(path).read_text(encoding="utf-8"))
    items = raw["cases"] if isinstance(raw, dict) else raw
    cases = [Case.model_validate(item) for item in items]
    ids = [c.id for c in cases]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        raise ValueError(f"duplicate case ids: {dupes}")
    return cases
