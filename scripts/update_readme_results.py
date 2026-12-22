"""Fill the README's results section from the committed run files.

    python scripts/update_readme_results.py

Reads runs/banking-faq-*.json plus optional runs/calibration.json and runs/bias.json,
and rewrites the block between <!-- results:start --> and <!-- results:end -->.
"""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from evalforge.compare import compare_runs  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RUNS = ROOT / "runs"


def load(name: str) -> dict | None:
    p = RUNS / name
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def pct(x: float | None) -> str:
    return "–" if x is None else f"{x:.0%}"


def num(x: float | None) -> str:
    return "–" if x is None else f"{x:.2f}"


PROMPTS = ["v1_basic", "v2_grounded", "v3_balanced"]


def main() -> None:
    runs = [(name, r) for name in PROMPTS if (r := load(f"banking-faq-{name}.json"))]
    if len(runs) < 2:
        sys.exit("run at least two prompt versions first (runs/banking-faq-<prompt>.json)")
    cal, bias = load("calibration.json"), load("bias.json")
    (base_name, base), (head_name, head) = runs[0], runs[-1]
    cmp = compare_runs(base, head, max_drop=0.05)
    sums = [r["summary"] for _, r in runs]
    tags = sorted({t for s in sums for t in s["tag_pass_rate"]})
    lines = [
        f"Model `{head['model']}`, judge `{head['judge']}`, {sums[-1]['cases']} cases, temperature 0. "
        "Full detail in the [interactive report](https://enoch-nemili.github.io/evalforge/).",
        "",
        "| | " + " | ".join(n for n, _ in runs) + " |",
        "|---" * (len(runs) + 1) + "|",
        "| **Pass rate** | " + " | ".join(pct(s["pass_rate"]) for s in sums) + " |",
    ]
    lines += [f"| {t} | " + " | ".join(pct(s["tag_pass_rate"].get(t)) for s in sums) + " |" for t in tags]
    lines += [
        "| Critical failures | " + " | ".join(str(len(s["critical_failures"])) for s in sums) + " |",
        "| Mean judge score (1–5) | " + " | ".join(num(s["mean_judge_score"]) for s in sums) + " |",
        "",
        f"{base_name} → {head_name}: pass rate **{cmp.delta:+.0%}** (95% paired-bootstrap CI {cmp.ci_low:+.0%} to {cmp.ci_high:+.0%}); "
        f"{len(cmp.fixes)} fixes, {len(cmp.regressions)} regressions. Gate: **{'passed' if cmp.gate_passed else 'failed'}**.",
    ]
    if cal:
        lines += [
            "",
            f"**Judge calibration** on {cal['n']} hand-scored answers: pass/fail agreement {pct(cal['pass_fail_agreement'])}, "
            f"Cohen's κ {cal['kappa']}, within ±1 {pct(cal['within_one'])}, leniency {cal['mean_judge'] - cal['mean_human']:+.2f}. "
            f"Length correlation: judge {cal['length_corr_judge']}, human {cal['length_corr_human']}. Verdict: {cal['verdict']}.",
        ]
    if not cal:
        lines += ["", "**Judge calibration** against human labels: not yet measured."]
    if bias and bias.get("pairs"):
        lines += [
            "",
            f"**Position bias** on {bias['pairs']} answer pairs judged in both orders: choice kept {pct(bias['consistency'])}, "
            f"slot A won {pct(bias['slot_a_rate'])} (50% is unbiased)."
            + (
                " The judge often flips its pick when the order is swapped, so EvalForge gates on absolute 1–5 scores, not side-by-side comparisons."
                if bias["consistency"] < 0.7
                else ""
            ),
        ]
    readme = ROOT / "README.md"
    text = readme.read_text(encoding="utf-8")
    block = "<!-- results:start -->\n" + "\n".join(lines) + "\n<!-- results:end -->"
    new = re.sub(r"<!-- results:start -->.*?<!-- results:end -->", block, text, flags=re.DOTALL)
    readme.write_text(new, encoding="utf-8")
    print(f"README results updated ({', '.join(n for n, _ in runs)}).")


if __name__ == "__main__":
    main()
