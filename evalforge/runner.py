"""Run a suite: render prompts, collect answers, apply checks, summarize."""

from __future__ import annotations

import json
import statistics
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import yaml
from pydantic import BaseModel, Field

from .checks import CaseResult, run_deterministic, run_judge
from .dataset import Case, load_cases
from .providers import Provider


class SuiteConfig(BaseModel):
    """A suite file: which cases, which prompt, which models."""

    name: str
    cases: str
    prompt: str
    context: str | None = None
    model: str = "ollama:llama3.2:3b"
    judge: str = "ollama:qwen2.5:7b"
    temperature: float = 0.0
    tags: list[str] = Field(default_factory=list)

    @classmethod
    def load(cls, path: str | Path) -> tuple[SuiteConfig, Path]:
        path = Path(path)
        cfg = cls.model_validate(yaml.safe_load(path.read_text(encoding="utf-8")))
        return cfg, path.parent


@dataclass
class RunResult:
    suite: str
    model: str
    judge: str
    prompt_name: str
    started_at: str
    cases: list[CaseResult] = field(default_factory=list)

    def summary(self) -> dict:
        n = len(self.cases)
        passed = sum(c.passed for c in self.cases)
        lat = sorted(c.latency_ms for c in self.cases if c.latency_ms)
        scores = [c.judge_score for c in self.cases if c.judge_score is not None]
        by_type: dict[str, list[bool]] = {}
        by_tag: dict[str, list[bool]] = {}
        for c in self.cases:
            for chk in c.checks:
                by_type.setdefault(chk.type, []).append(chk.passed)
            for t in c.tags:
                by_tag.setdefault(t, []).append(c.passed)
        rate = lambda xs: round(sum(xs) / len(xs), 4) if xs else None  # noqa: E731
        return {
            "cases": n,
            "passed": passed,
            "pass_rate": rate([c.passed for c in self.cases]),
            "critical_failures": [c.id for c in self.cases if "critical" in c.tags and not c.passed],
            "mean_judge_score": round(statistics.mean(scores), 3) if scores else None,
            "check_pass_rate": {k: rate(v) for k, v in sorted(by_type.items())},
            "tag_pass_rate": {k: rate(v) for k, v in sorted(by_tag.items())},
            "latency_ms_p50": round(lat[len(lat) // 2], 1) if lat else None,
            "latency_ms_p95": round(lat[min(len(lat) - 1, int(len(lat) * 0.95))], 1) if lat else None,
            "output_tokens": sum(c.output_tokens for c in self.cases),
        }

    def to_dict(self) -> dict:
        return {
            "suite": self.suite,
            "model": self.model,
            "judge": self.judge,
            "prompt": self.prompt_name,
            "started_at": self.started_at,
            "summary": self.summary(),
            "cases": [c.to_dict() for c in self.cases],
        }

    def save(self, path: str | Path) -> Path:
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(self.to_dict(), indent=1), encoding="utf-8")
        return path


def render(template: str, case: Case, context: str | None) -> list[dict[str, str]]:
    """Split a prompt template into system and user messages.

    The template may use ``{context}`` and ``{question}``. Everything before a line
    reading ``---`` becomes the system message; the rest is the user message.
    """
    filled = template.replace("{context}", context or "").replace("{question}", case.input)
    if "\n---\n" in filled:
        system, user = filled.split("\n---\n", 1)
        return [{"role": "system", "content": system.strip()}, {"role": "user", "content": user.strip()}]
    return [{"role": "user", "content": filled.strip()}]


def run_suite(
    cfg: SuiteConfig,
    base: Path,
    model: Provider,
    judge: Provider | None,
    *,
    only_tags: list[str] | None = None,
    progress=None,
) -> RunResult:
    cases = load_cases(base / cfg.cases)
    if only_tags:
        cases = [c for c in cases if set(c.tags) & set(only_tags)]
    template = (base / cfg.prompt).read_text(encoding="utf-8")
    context = (base / cfg.context).read_text(encoding="utf-8") if cfg.context else None
    run = RunResult(
        suite=cfg.name,
        model=model.name,
        judge=judge.name if judge else "none",
        prompt_name=Path(cfg.prompt).stem,
        started_at=datetime.now(UTC).isoformat(timespec="seconds"),
    )
    for i, case in enumerate(cases, 1):
        comp = model.complete(render(template, case, context), temperature=cfg.temperature)
        result = CaseResult(case.id, case.input, case.tags, comp.text.strip(), comp.latency_ms, comp.output_tokens)
        for chk in case.checks:
            if chk.type == "judge":
                if judge is None:
                    continue
                result.checks.append(run_judge(chk, case, result.output, judge, context))
            else:
                result.checks.append(run_deterministic(chk, result.output))
        run.cases.append(result)
        if progress:
            progress(i, len(cases), result)
    return run
