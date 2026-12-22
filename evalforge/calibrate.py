"""Measure the judge itself before trusting its scores.

An LLM judge is a model too: it can be lenient, favour long answers, or prefer
whichever answer it reads first. This module checks a judge against human labels
and tests it for position bias.
"""

from __future__ import annotations

import csv
import json
import re
from dataclasses import dataclass
from pathlib import Path

from .providers import Provider

LABEL_FIELDS = ["id", "question", "answer", "judge_score", "human_score"]


def export_labels(runs: dict | list[dict], path: str | Path) -> int:
    """Write judged answers to a CSV with an empty ``human_score`` column to fill in (1-5).

    Accepts one run or several; with several, ids are prefixed with the prompt name so
    answers from different prompts stay distinct.
    """
    run_list = [runs] if isinstance(runs, dict) else runs
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    n = 0
    with path.open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=LABEL_FIELDS)
        w.writeheader()
        for run in run_list:
            prefix = f"{run.get('prompt', 'run')}/" if len(run_list) > 1 else ""
            for c in run["cases"]:
                if c.get("judge_score") is None:
                    continue
                w.writerow(
                    {
                        "id": prefix + c["id"],
                        "question": c["input"],
                        "answer": c["output"],
                        "judge_score": c["judge_score"],
                        "human_score": "",
                    }
                )
                n += 1
    return n


def read_labels(path: str | Path) -> list[dict]:
    with Path(path).open(newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def write_labels(rows: list[dict], path: str | Path) -> None:
    with Path(path).open("w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=LABEL_FIELDS)
        w.writeheader()
        w.writerows({k: r.get(k, "") for k in LABEL_FIELDS} for r in rows)


def blind_order(rows: list[dict], seed: int = 0) -> list[int]:
    """Indices of unscored rows in a fixed shuffled order, so prompts are interleaved."""
    import random

    todo = [i for i, r in enumerate(rows) if not str(r.get("human_score", "")).strip()]
    random.Random(seed).shuffle(todo)
    return todo


def _ranks(xs: list[float]) -> list[float]:
    order = sorted(range(len(xs)), key=lambda i: xs[i])
    ranks = [0.0] * len(xs)
    i = 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and xs[order[j + 1]] == xs[order[i]]:
            j += 1
        avg = (i + j) / 2 + 1
        for k in range(i, j + 1):
            ranks[order[k]] = avg
        i = j + 1
    return ranks


def spearman(a: list[float], b: list[float]) -> float | None:
    if len(a) < 3:
        return None
    ra, rb = _ranks(a), _ranks(b)
    ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
    cov = sum((x - ma) * (y - mb) for x, y in zip(ra, rb, strict=True))
    va = sum((x - ma) ** 2 for x in ra) ** 0.5
    vb = sum((y - mb) ** 2 for y in rb) ** 0.5
    return None if va == 0 or vb == 0 else cov / (va * vb)


def cohen_kappa(a: list[bool], b: list[bool]) -> float | None:
    n = len(a)
    if n == 0:
        return None
    po = sum(x == y for x, y in zip(a, b, strict=True)) / n
    pa, pb = sum(a) / n, sum(b) / n
    pe = pa * pb + (1 - pa) * (1 - pb)
    return None if pe == 1 else (po - pe) / (1 - pe)


@dataclass
class Calibration:
    n: int
    exact_agreement: float
    within_one: float
    pass_fail_agreement: float
    kappa: float | None
    spearman: float | None
    mean_judge: float
    mean_human: float
    length_corr_judge: float | None
    length_corr_human: float | None
    threshold: int

    @property
    def verdict(self) -> str:
        if self.kappa is None:
            return "not enough variety in the labels to judge agreement"
        if self.kappa >= 0.6:
            return "substantial agreement: the judge can gate releases"
        if self.kappa >= 0.4:
            return "moderate agreement: use the judge alongside deterministic checks"
        return "weak agreement: improve the rubric or the judge model before trusting it"

    def to_dict(self) -> dict:
        d = dict(self.__dict__)
        d["verdict"] = self.verdict
        return d


def calibrate(path: str | Path, *, threshold: int = 4) -> Calibration:
    """Compare judge scores with human scores from a filled-in label CSV."""
    with Path(path).open(encoding="utf-8") as f:
        rows = [r for r in csv.DictReader(f) if (r.get("human_score") or "").strip()]
    if not rows:
        raise ValueError("no rows have a human_score yet; fill in the CSV first")
    j = [float(r["judge_score"]) for r in rows]
    h = [float(r["human_score"]) for r in rows]
    lengths = [float(len(r["answer"])) for r in rows]
    n = len(rows)
    return Calibration(
        n=n,
        exact_agreement=round(sum(x == y for x, y in zip(j, h, strict=True)) / n, 3),
        within_one=round(sum(abs(x - y) <= 1 for x, y in zip(j, h, strict=True)) / n, 3),
        pass_fail_agreement=round(sum((x >= threshold) == (y >= threshold) for x, y in zip(j, h, strict=True)) / n, 3),
        kappa=_r(cohen_kappa([x >= threshold for x in j], [y >= threshold for y in h])),
        spearman=_r(spearman(j, h)),
        mean_judge=round(sum(j) / n, 3),
        mean_human=round(sum(h) / n, 3),
        length_corr_judge=_r(spearman(lengths, j)),
        length_corr_human=_r(spearman(lengths, h)),
        threshold=threshold,
    )


def _r(x: float | None) -> float | None:
    return None if x is None else round(x, 3)


PAIR_SYSTEM = (
    "You compare two answers to the same question and pick the better one: more correct, "
    'grounded and helpful. Reply with only JSON: {"winner": "A" or "B", "reason": "<one sentence>"}.'
)


def _pick(text: str) -> str | None:
    m = re.search(r'"winner"\s*:\s*"([AB])"', text)
    if m:
        return m.group(1)
    m = re.search(r"\b(A|B)\b", text)
    return m.group(1) if m else None


def position_bias(base: dict, head: dict, judge: Provider, *, limit: int = 20) -> dict:
    """Ask the judge to pick the better answer in both orders.

    A fair judge picks the same answer whichever slot it is in. Reports how often the
    choice survives the swap, and how often slot A wins (0.5 is unbiased).
    """
    b = {c["id"]: c for c in base["cases"]}
    pairs = [(b[c["id"]], c) for c in head["cases"] if c["id"] in b and b[c["id"]]["output"] != c["output"]][:limit]
    consistent = first_slot = total = 0
    details = []
    for x, y in pairs:
        picks = []
        for a, bb in ((x, y), (y, x)):
            msg = f"QUESTION:\n{x['input']}\n\nANSWER A:\n{a['output']}\n\nANSWER B:\n{bb['output']}"
            reply = judge.complete([{"role": "system", "content": PAIR_SYSTEM}, {"role": "user", "content": msg}]).text
            picks.append(_pick(reply))
        if None in picks:
            continue
        total += 1
        same = (picks[0] == "A") == (picks[1] == "B")
        consistent += same
        first_slot += (picks[0] == "A") + (picks[1] == "A")
        details.append({"id": x["id"], "order1": picks[0], "order2": picks[1], "consistent": same})
    return {
        "pairs": total,
        "consistency": round(consistent / total, 3) if total else None,
        "slot_a_rate": round(first_slot / (2 * total), 3) if total else None,
        "details": details,
    }


def save_json(obj: dict, path: str | Path) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(obj, indent=1), encoding="utf-8")
    return path
