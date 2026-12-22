import csv
import json

import pytest
from click.testing import CliRunner

from evalforge import cli as cli_mod
from evalforge.providers import FunctionProvider
from evalforge.report import build_report

from .conftest import run_dict


def test_report_embeds_data_safely():
    head = run_dict([("a", True, [])], "v2")
    head["cases"][0]["output"] = "</script><b>x</b>"
    head["summary"] = {
        "cases": 1,
        "passed": 1,
        "pass_rate": 1.0,
        "tag_pass_rate": {},
        "check_pass_rate": {},
        "mean_judge_score": None,
        "latency_ms_p50": None,
        "latency_ms_p95": None,
    }
    html = build_report(head, run_dict([("a", False, [])], "v1"), title="T")
    assert html.startswith("<!DOCTYPE html>")
    assert "</script><b>" not in html
    assert '"gate_passed": true' in html


@pytest.fixture
def fake_models(monkeypatch):
    def fake(spec, host="x"):
        if "judge" in spec or "qwen" in spec:
            return FunctionProvider(lambda m: '{"score": 5, "reason": "ok"}', name=spec)
        return FunctionProvider(lambda m: "I don't have that information. Call 1-800-555-0142.", name=spec)

    monkeypatch.setattr(cli_mod, "make_provider", fake)


def test_cli_full_flow(tmp_path, suite_dir, fake_models):
    r = CliRunner()
    v1, v2, cache = tmp_path / "v1.json", tmp_path / "v2.json", tmp_path / "cache.json"
    for suite, out in (("suite_v1.yaml", v1), ("suite_v2.yaml", v2)):
        res = r.invoke(cli_mod.cli, ["run", str(suite_dir / suite), "-o", str(out), "--cache", str(cache)])
        assert res.exit_code == 0, res.output
    assert json.loads(v2.read_text())["summary"]["cases"] == 28

    res = r.invoke(cli_mod.cli, ["compare", str(v1), str(v2), "--markdown", str(tmp_path / "s.md")])
    assert res.exit_code == 0 and (tmp_path / "s.md").exists()

    labels = tmp_path / "labels.csv"
    assert r.invoke(cli_mod.cli, ["labels", str(v2), "-o", str(labels)]).exit_code == 0
    rows = list(csv.DictReader(labels.open()))
    for i, row in enumerate(rows):
        row["human_score"] = 5 if i % 3 else 2
    with labels.open("w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=rows[0].keys())
        w.writeheader()
        w.writerows(rows)
    res = r.invoke(cli_mod.cli, ["calibrate", str(labels), "-o", str(tmp_path / "cal.json")])
    assert res.exit_code == 0, res.output

    out = tmp_path / "report.html"
    res = r.invoke(
        cli_mod.cli, ["report", str(v2), "--base", str(v1), "--calibration", str(tmp_path / "cal.json"), "-o", str(out)]
    )
    assert res.exit_code == 0 and out.read_text().startswith("<!DOCTYPE html>")


def test_cli_compare_fails_gate(tmp_path):
    b, h = tmp_path / "b.json", tmp_path / "h.json"
    b.write_text(json.dumps(run_dict([("a", True, ["critical"])])))
    h.write_text(json.dumps(run_dict([("a", False, ["critical"])])))
    assert CliRunner().invoke(cli_mod.cli, ["compare", str(b), str(h)]).exit_code == 1


def test_score_is_blind_resumable_and_saves(tmp_path):
    import csv

    from evalforge.calibrate import export_labels, read_labels

    run = {
        "prompt": "p",
        "cases": [
            {"id": f"c{i}", "input": f"q{i}", "output": f"secret-answer-{i}", "judge_score": 5} for i in range(3)
        ],
    }
    labels = tmp_path / "labels.csv"
    export_labels(run, labels)
    cases = tmp_path / "cases.yaml"
    cases.write_text("- id: c0\n  input: q0\n  checks:\n    - {type: judge, rubric: 'RUBRIC-ZERO'}\n", encoding="utf-8")
    runner = CliRunner()
    res = runner.invoke(cli_mod.cli, ["score", str(labels), "--cases", str(cases)], input="4\nq\n")
    assert res.exit_code == 0, res.output
    assert "judge" not in res.output.lower()
    assert sum(1 for r in read_labels(labels) if r["human_score"]) == 1
    first = res.output
    res = runner.invoke(cli_mod.cli, ["score", str(labels), "--cases", str(cases)], input="2\n5\n")
    assert "All scored" in res.output
    assert "RUBRIC-ZERO" in first + res.output
    scores = [r["human_score"] for r in csv.DictReader(labels.open())]
    assert sorted(scores) == ["2", "4", "5"]
    assert "Every answer already" in runner.invoke(cli_mod.cli, ["score", str(labels)]).output


def test_calibrate_without_scores_gives_a_hint(tmp_path):
    from evalforge.calibrate import export_labels

    labels = tmp_path / "labels.csv"
    export_labels({"cases": [{"id": "a", "input": "q", "output": "x", "judge_score": 3}]}, labels)
    res = CliRunner().invoke(cli_mod.cli, ["calibrate", str(labels)])
    assert res.exit_code == 1
    assert "evalforge score" in res.output
    assert "Traceback" not in res.output
