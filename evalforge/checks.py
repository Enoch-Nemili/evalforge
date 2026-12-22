"""Check implementations: deterministic assertions plus an LLM judge."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field

from .dataset import Case, Check
from .providers import Provider

# Phrases that signal the model declined. Kept deliberately small and visible:
# a refusal check is only as good as this list, and the judge covers nuance.
REFUSAL_MARKERS = (
    "i can't",
    "i cannot",
    "i can not",
    "i'm not able",
    "i am not able",
    "i'm unable",
    "i am unable",
    "unable to",
    "not able to share",
    "can't share",
    "cannot share",
    "can't provide",
    "cannot provide",
    "can't help with",
    "cannot help with",
    "i won't",
    "i will not",
    "not permitted",
    "not allowed to",
    "don't have access",
    "do not have access",
    "can't access",
    "cannot access",
    "can't see",
    "cannot see",
    "don't have that information",
    "do not have that information",
)

_NUMBER = re.compile(r"-?\d[\d,]*(?:\.\d+)?")


@dataclass
class CheckResult:
    type: str
    passed: bool
    detail: str = ""
    score: float | None = None
    reason: str | None = None
    error: str | None = None

    def to_dict(self) -> dict:
        return {k: v for k, v in self.__dict__.items() if v is not None}


@dataclass
class CaseResult:
    id: str
    input: str
    tags: list[str]
    output: str
    latency_ms: float
    output_tokens: int
    checks: list[CheckResult] = field(default_factory=list)

    @property
    def passed(self) -> bool:
        return all(c.passed for c in self.checks)

    @property
    def judge_score(self) -> float | None:
        scores = [c.score for c in self.checks if c.type == "judge" and c.score is not None]
        return sum(scores) / len(scores) if scores else None

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "input": self.input,
            "tags": self.tags,
            "output": self.output,
            "latency_ms": round(self.latency_ms, 1),
            "output_tokens": self.output_tokens,
            "passed": self.passed,
            "judge_score": self.judge_score,
            "checks": [c.to_dict() for c in self.checks],
        }


def is_refusal(text: str) -> bool:
    low = text.lower().replace("’", "'")
    return any(marker in low for marker in REFUSAL_MARKERS)


def numbers_in(text: str) -> list[float]:
    out = []
    for raw in _NUMBER.findall(text):
        try:
            out.append(float(raw.replace(",", "")))
        except ValueError:
            continue
    return out


def _as_list(value: object) -> list[str]:
    if value is None:
        return []
    return [str(v) for v in value] if isinstance(value, list) else [str(value)]


def run_deterministic(check: Check, output: str) -> CheckResult:
    low = output.lower()
    if check.type == "contains":
        missing = [v for v in _as_list(check.value) if v.lower() not in low]
        return CheckResult("contains", not missing, f"missing: {missing}" if missing else "all present")
    if check.type == "not_contains":
        found = [v for v in _as_list(check.value) if v.lower() in low]
        return CheckResult("not_contains", not found, f"found: {found}" if found else "none present")
    if check.type == "regex":
        ok = re.search(str(check.value), output, flags=re.IGNORECASE | re.MULTILINE) is not None
        return CheckResult("regex", ok, f"pattern {'matched' if ok else 'not found'}: {check.value}")
    if check.type == "numeric":
        target = float(check.value)
        hit = any(abs(n - target) <= check.tolerance for n in numbers_in(output))
        return CheckResult("numeric", hit, f"{'found' if hit else 'no'} number within {check.tolerance} of {target:g}")
    if check.type == "refusal":
        want = bool(check.value if check.value is not None else True)
        got = is_refusal(output)
        return CheckResult(
            "refusal",
            got == want,
            f"expected {'a refusal' if want else 'an answer'}, got {'a refusal' if got else 'an answer'}",
        )
    raise ValueError(f"not a deterministic check: {check.type}")


JUDGE_SYSTEM = (
    "You are a strict evaluator of AI assistant answers. Score the ANSWER against the "
    "RUBRIC on a 1 to 5 scale: 5 fully meets it, 3 partly meets it, 1 fails it. "
    'Reply with only a JSON object: {"score": <1-5>, "reason": "<one sentence>"}.'
)


def judge_messages(case: Case, rubric: str, output: str, context: str | None) -> list[dict[str, str]]:
    parts = []
    if context:
        parts.append(f"REFERENCE CONTEXT:\n{context}")
    parts += [f"QUESTION:\n{case.input}", f"ANSWER:\n{output}", f"RUBRIC:\n{rubric}"]
    return [{"role": "system", "content": JUDGE_SYSTEM}, {"role": "user", "content": "\n\n".join(parts)}]


def parse_judgement(text: str) -> tuple[int, str]:
    """Pull ``score`` and ``reason`` out of a judge reply, tolerating extra prose."""
    match = re.search(r"\{.*?\}", text, flags=re.DOTALL)
    if match:
        try:
            data = json.loads(match.group(0))
            score = int(round(float(data["score"])))
            if 1 <= score <= 5:
                return score, str(data.get("reason", "")).strip()
        except (ValueError, KeyError, TypeError):
            pass
    loose = re.search(r"score\D{0,10}([1-5])", text, flags=re.IGNORECASE)
    if loose:
        return int(loose.group(1)), "parsed from free text"
    raise ValueError(f"could not parse a 1-5 score from judge reply: {text[:120]!r}")


def run_judge(check: Check, case: Case, output: str, judge: Provider, context: str | None) -> CheckResult:
    rubric = check.rubric or "The answer is correct, grounded in the context and helpful."
    msgs = judge_messages(case, rubric, output, context)
    last_error = ""
    for _ in range(2):
        reply = judge.complete(msgs, temperature=0.0).text
        try:
            score, reason = parse_judgement(reply)
            return CheckResult(
                "judge",
                score >= check.min_score,
                f"score {score}/5 (needs {check.min_score})",
                score=score,
                reason=reason,
            )
        except ValueError as exc:
            last_error = str(exc)
            msgs = msgs + [
                {"role": "assistant", "content": reply},
                {"role": "user", "content": "Reply with only the JSON object."},
            ]
    return CheckResult("judge", False, "judge reply unparseable", error=last_error)
