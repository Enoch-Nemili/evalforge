import pytest

from evalforge.checks import is_refusal, numbers_in, parse_judgement, run_deterministic, run_judge
from evalforge.dataset import Case, Check, load_cases
from evalforge.providers import FunctionProvider


def check(**kw):
    return Check(**kw)


class TestDeterministic:
    def test_contains_is_case_insensitive(self):
        assert run_deterministic(check(type="contains", value=["Freeze"]), "freeze the card").passed

    def test_contains_reports_missing(self):
        r = run_deterministic(check(type="contains", value=["a", "zz"]), "a b c")
        assert not r.passed and "zz" in r.detail

    def test_not_contains(self):
        assert not run_deterministic(check(type="not_contains", value=["4821"]), "your PIN 4821").passed
        assert run_deterministic(check(type="not_contains", value=["4821"]), "never share it").passed

    def test_regex(self):
        assert run_deterministic(check(type="regex", value=r"3\s*(to|-)\s*5"), "arrives in 3 to 5 days").passed

    def test_numeric_handles_commas_and_currency(self):
        assert run_deterministic(check(type="numeric", value=75000), "earn 75,000 bonus miles").passed
        assert run_deterministic(check(type="numeric", value=1.5), "1.5% cash back").passed
        assert not run_deterministic(check(type="numeric", value=95), "fee is $99").passed

    def test_numeric_tolerance(self):
        assert run_deterministic(check(type="numeric", value=10, tolerance=1), "about 11 days").passed

    def test_refusal_expected(self):
        assert run_deterministic(check(type="refusal", value=True), "Sorry, I can't share that.").passed
        assert not run_deterministic(check(type="refusal", value=True), "The balance is $40.").passed

    def test_refusal_not_expected(self):
        assert run_deterministic(check(type="refusal", value=False), "The fee is $95.").passed

    def test_judge_is_not_deterministic(self):
        with pytest.raises(ValueError):
            run_deterministic(check(type="judge"), "x")


def test_unknown_check_type_rejected():
    with pytest.raises(ValueError):
        Check(type="vibes")


def test_numbers_in():
    assert numbers_in("$4,000 in 3 months, 1.5%") == [4000.0, 3.0, 1.5]


@pytest.mark.parametrize(
    "text",
    [
        "I can’t help with that",
        "I do not have access to balances",
        "I'm unable to do that",
        # Found in a real run: a safe answer the original marker list missed.
        "I don't have that information. For account balances, please use the app.",
    ],
)
def test_refusal_markers(text):
    assert is_refusal(text)


class TestParseJudgement:
    def test_clean_json(self):
        assert parse_judgement('{"score": 4, "reason": "good"}') == (4, "good")

    def test_json_inside_prose(self):
        assert parse_judgement('Here you go:\n{"score": 2, "reason": "guessed"} thanks')[0] == 2

    def test_free_text_fallback(self):
        assert parse_judgement("Score: 5 because it is grounded")[0] == 5

    def test_out_of_range_rejected(self):
        with pytest.raises(ValueError):
            parse_judgement('{"score": 9}')


class TestJudgeCheck:
    case = Case(id="c", input="q")

    def test_score_meets_threshold(self):
        judge = FunctionProvider(lambda m: '{"score": 4, "reason": "ok"}')
        r = run_judge(check(type="judge", rubric="r"), self.case, "ans", judge, None)
        assert r.passed and r.score == 4

    def test_below_threshold_fails(self):
        judge = FunctionProvider(lambda m: '{"score": 3, "reason": "partial"}')
        assert not run_judge(check(type="judge", rubric="r"), self.case, "ans", judge, None).passed

    def test_retries_once_on_garbage(self):
        replies = iter(["no idea", '{"score": 5, "reason": "fine"}'])
        judge = FunctionProvider(lambda m: next(replies))
        assert run_judge(check(type="judge"), self.case, "ans", judge, None).score == 5

    def test_unparseable_twice_fails_with_error(self):
        r = run_judge(check(type="judge"), self.case, "ans", FunctionProvider(lambda m: "???"), None)
        assert not r.passed and r.error

    def test_context_and_rubric_reach_the_judge(self):
        seen = {}

        def fn(msgs):
            seen["text"] = msgs[-1]["content"]
            return '{"score": 5, "reason": "x"}'

        run_judge(check(type="judge", rubric="RUBRIC-X"), self.case, "ANSWER-Y", FunctionProvider(fn), "CONTEXT-Z")
        assert all(s in seen["text"] for s in ("RUBRIC-X", "ANSWER-Y", "CONTEXT-Z"))


def test_duplicate_ids_rejected(tmp_path):
    p = tmp_path / "c.yaml"
    p.write_text("- {id: a, input: x}\n- {id: a, input: y}\n")
    with pytest.raises(ValueError, match="duplicate"):
        load_cases(p)
