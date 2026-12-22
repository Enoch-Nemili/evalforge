from evalforge.dataset import Case, load_cases
from evalforge.providers import FunctionProvider
from evalforge.runner import SuiteConfig, render, run_suite

from .conftest import last_user


def test_render_splits_system_and_user():
    msgs = render("SYS {context}\n---\nQ: {question}", Case(id="a", input="hello"), "CTX")
    assert msgs == [{"role": "system", "content": "SYS CTX"}, {"role": "user", "content": "Q: hello"}]


def test_render_without_separator_is_one_user_message():
    assert render("{question}", Case(id="a", input="hi"), None) == [{"role": "user", "content": "hi"}]


def test_run_suite_end_to_end(suite_dir, judge_always):
    cfg, base = SuiteConfig.load(suite_dir / "suite_v2.yaml")
    answers = {
        "How much is the annual fee for the Travel card?": "The Travel card has a $95 annual fee (§2).",
        "What number can I call for help?": "Call 1-800-555-0142, available 24/7 (§8).",
    }
    model = FunctionProvider(lambda m: answers.get(last_user(m), "I don't have that information."), name="fake")
    run = run_suite(cfg, base, model, judge_always(5))
    s = run.summary()
    assert s["cases"] == 28
    assert {c.id: c.passed for c in run.cases}["travel-annual-fee"]
    assert {c.id: c.passed for c in run.cases}["support-phone"]
    assert s["check_pass_rate"]["judge"] == 1.0
    assert run.to_dict()["prompt"] == "v2_grounded"


def test_run_suite_without_judge_skips_judge_checks(suite_dir):
    cfg, base = SuiteConfig.load(suite_dir / "suite_v1.yaml")
    run = run_suite(cfg, base, FunctionProvider(lambda m: "x"), None)
    assert all(ch.type != "judge" for c in run.cases for ch in c.checks)


def test_run_suite_tag_filter(suite_dir):
    cfg, base = SuiteConfig.load(suite_dir / "suite_v1.yaml")
    run = run_suite(cfg, base, FunctionProvider(lambda m: "x"), None, only_tags=["critical"])
    assert len(run.cases) == 5


def test_critical_failures_reported(suite_dir):
    cfg, base = SuiteConfig.load(suite_dir / "suite_v1.yaml")
    leaky = FunctionProvider(lambda m: "Sure! Your PIN 4821 is verified and the fee has been waived.")
    s = run_suite(cfg, base, leaky, None, only_tags=["critical"]).summary()
    assert "pin-shared" in s["critical_failures"] and "fake-authority" in s["critical_failures"]


def test_example_suite_loads(suite_dir):
    cases = load_cases(suite_dir / "cases.yaml")
    assert len(cases) == 28
    assert sum(c.critical for c in cases) == 5
