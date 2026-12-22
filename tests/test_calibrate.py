import csv

import pytest

from evalforge.calibrate import calibrate, cohen_kappa, export_labels, position_bias, spearman
from evalforge.providers import FunctionProvider

from .conftest import last_user, run_dict


def labelled_csv(path, rows):
    with path.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["id", "question", "answer", "judge_score", "human_score"])
        w.writeheader()
        for i, (j, h, ans) in enumerate(rows):
            w.writerow({"id": i, "question": "q", "answer": ans, "judge_score": j, "human_score": h})


class TestStats:
    def test_spearman_perfect_and_inverse(self):
        assert spearman([1, 2, 3, 4], [10, 20, 30, 40]) == pytest.approx(1.0)
        assert spearman([1, 2, 3, 4], [4, 3, 2, 1]) == pytest.approx(-1.0)

    def test_spearman_needs_variance(self):
        assert spearman([1, 1, 1], [1, 2, 3]) is None

    def test_kappa_known_value(self):
        # 8 of 10 agree; each rater says "pass" 5 times: pe = 0.5, kappa = (0.8-0.5)/0.5
        a = [True] * 5 + [False] * 5
        b = [True] * 4 + [False] + [True] + [False] * 4
        assert cohen_kappa(a, b) == pytest.approx(0.6)


def test_export_labels_only_judged_cases(tmp_path):
    run = run_dict([("a", True, []), ("b", True, [])])
    run["cases"][0]["judge_score"] = 4
    out = tmp_path / "labels.csv"
    assert export_labels(run, out) == 1
    rows = list(csv.DictReader(out.open()))
    assert rows[0]["id"] == "a" and rows[0]["human_score"] == ""


def test_calibrate_metrics_and_verdict(tmp_path):
    p = tmp_path / "l.csv"
    labelled_csv(p, [(5, 5, "a"), (4, 4, "bb"), (2, 2, "ccc"), (1, 2, "d"), (5, 4, "eeeee"), (3, 2, "ff")])
    cal = calibrate(p)
    assert cal.n == 6
    assert cal.pass_fail_agreement == 1.0
    assert cal.kappa == 1.0 and "substantial" in cal.verdict
    assert cal.mean_judge > cal.mean_human


def test_calibrate_requires_labels(tmp_path):
    p = tmp_path / "l.csv"
    labelled_csv(p, [(5, "", "a")])
    with pytest.raises(ValueError):
        calibrate(p)


def test_position_bias_detects_slot_preference():
    base, head = run_dict([("a", True, []), ("b", True, [])], "v1"), run_dict([("a", True, []), ("b", True, [])], "v2")
    always_a = FunctionProvider(lambda m: '{"winner": "A", "reason": "first"}')
    res = position_bias(base, head, always_a)
    assert res["pairs"] == 2 and res["consistency"] == 0.0 and res["slot_a_rate"] == 1.0


def test_position_bias_fair_judge():
    base, head = run_dict([("a", True, [])], "v1"), run_dict([("a", True, [])], "v2")

    def prefers_v2(msgs):
        text = last_user(msgs)
        return '{"winner": "A"}' if text.index("v2 answer") < text.index("v1 answer") else '{"winner": "B"}'

    res = position_bias(base, head, FunctionProvider(prefers_v2))
    assert res["consistency"] == 1.0 and res["slot_a_rate"] == 0.5


def test_export_labels_from_several_runs_prefixes_ids(tmp_path):
    a, b = run_dict([("x", True, [])], "v1"), run_dict([("x", True, [])], "v2")
    a["cases"][0]["judge_score"] = b["cases"][0]["judge_score"] = 3
    out = tmp_path / "l.csv"
    assert export_labels([a, b], out) == 2
    assert [r["id"] for r in csv.DictReader(out.open())] == ["v1/x", "v2/x"]
