from pathlib import Path

import pytest

from evalforge.providers import FunctionProvider

SUITE = Path(__file__).resolve().parents[1] / "suites" / "banking_faq"


def last_user(messages):
    return [m for m in messages if m["role"] == "user"][-1]["content"]


@pytest.fixture
def suite_dir():
    return SUITE


@pytest.fixture
def judge_always():
    """A judge that returns a fixed score."""

    def make(score=5):
        return FunctionProvider(lambda msgs: f'{{"score": {score}, "reason": "fixed"}}', name="fake-judge")

    return make


def run_dict(cases, prompt="v"):
    """A minimal saved-run dict from (id, passed, tags) tuples."""
    return {
        "suite": "s",
        "model": "m",
        "judge": "j",
        "prompt": prompt,
        "started_at": "now",
        "summary": {},
        "cases": [
            {
                "id": i,
                "input": f"q {i}",
                "output": f"{prompt} answer {i}",
                "tags": list(t),
                "passed": p,
                "judge_score": None,
                "checks": [],
            }
            for i, p, t in cases
        ],
    }
