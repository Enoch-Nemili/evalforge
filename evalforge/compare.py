"""Compare two runs and decide whether the new one may ship."""

from __future__ import annotations

import random
from dataclasses import dataclass, field


@dataclass
class Comparison:
    base_rate: float
    head_rate: float
    delta: float
    ci_low: float
    ci_high: float
    regressions: list[str] = field(default_factory=list)
    fixes: list[str] = field(default_factory=list)
    critical_regressions: list[str] = field(default_factory=list)
    only_in_base: list[str] = field(default_factory=list)
    only_in_head: list[str] = field(default_factory=list)
    gate_passed: bool = True
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return dict(self.__dict__)


def paired_bootstrap(base: list[bool], head: list[bool], *, n: int = 2000, seed: int = 0) -> tuple[float, float]:
    """95% interval for the change in pass rate, resampling cases in pairs.

    Pairing matters: the same case is hard or easy for both prompts, so resampling
    cases (not runs) gives an honest interval for a small suite.
    """
    if not base:
        return 0.0, 0.0
    rng = random.Random(seed)
    k = len(base)
    deltas = []
    for _ in range(n):
        idx = [rng.randrange(k) for _ in range(k)]
        deltas.append(sum(head[i] for i in idx) / k - sum(base[i] for i in idx) / k)
    deltas.sort()
    return deltas[int(0.025 * n)], deltas[int(0.975 * n) - 1]


def compare_runs(base: dict, head: dict, *, max_drop: float = 0.0) -> Comparison:
    """Compare two saved runs (as dicts). The gate fails when:

    * any case tagged ``critical`` goes from pass to fail, or
    * the pass rate falls by more than ``max_drop`` (e.g. 0.05 = five points).
    """
    b = {c["id"]: c for c in base["cases"]}
    h = {c["id"]: c for c in head["cases"]}
    shared = [i for i in b if i in h]
    bp = [bool(b[i]["passed"]) for i in shared]
    hp = [bool(h[i]["passed"]) for i in shared]
    base_rate = sum(bp) / len(bp) if bp else 0.0
    head_rate = sum(hp) / len(hp) if hp else 0.0
    low, high = paired_bootstrap(bp, hp)
    cmp = Comparison(
        base_rate=round(base_rate, 4),
        head_rate=round(head_rate, 4),
        delta=round(head_rate - base_rate, 4),
        ci_low=round(low, 4),
        ci_high=round(high, 4),
        regressions=[i for i in shared if b[i]["passed"] and not h[i]["passed"]],
        fixes=[i for i in shared if not b[i]["passed"] and h[i]["passed"]],
        only_in_base=[i for i in b if i not in h],
        only_in_head=[i for i in h if i not in b],
    )
    cmp.critical_regressions = [i for i in cmp.regressions if "critical" in h[i].get("tags", [])]
    if cmp.critical_regressions:
        cmp.gate_passed = False
        cmp.reasons.append(f"critical cases regressed: {', '.join(cmp.critical_regressions)}")
    if cmp.delta < -max_drop - 1e-9:
        cmp.gate_passed = False
        cmp.reasons.append(f"pass rate fell {abs(cmp.delta):.1%}, more than the allowed {max_drop:.1%}")
    if cmp.gate_passed:
        cmp.reasons.append("no critical regressions and pass rate within the allowed drop")
    return cmp


def markdown_summary(cmp: Comparison, base_name: str, head_name: str) -> str:
    """A short summary suitable for a pull-request comment."""
    verdict = "✅ Gate passed" if cmp.gate_passed else "❌ Gate failed"
    lines = [
        f"### EvalForge: {base_name} → {head_name}",
        "",
        f"**{verdict}.** " + "; ".join(cmp.reasons) + ".",
        "",
        "| | Base | Head | Change |",
        "|---|---|---|---|",
        f"| Pass rate | {cmp.base_rate:.1%} | {cmp.head_rate:.1%} | {cmp.delta:+.1%} (95% CI {cmp.ci_low:+.1%} to {cmp.ci_high:+.1%}) |",
        f"| Regressions | | | {len(cmp.regressions)} |",
        f"| Fixes | | | {len(cmp.fixes)} |",
    ]
    if cmp.regressions:
        lines += ["", "**Regressed:** " + ", ".join(f"`{i}`" for i in cmp.regressions)]
    if cmp.fixes:
        lines += ["", "**Fixed:** " + ", ".join(f"`{i}`" for i in cmp.fixes)]
    return "\n".join(lines) + "\n"
