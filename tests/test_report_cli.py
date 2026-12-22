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
