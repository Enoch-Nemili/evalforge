from evalforge.compare import compare_runs, markdown_summary, paired_bootstrap

from .conftest import run_dict


class TestCompare:
    def test_regressions_and_fixes(self):
        base = run_dict([("a", True, []), ("b", False, []), ("c", True, [])])
        head = run_dict([("a", False, []), ("b", True, []), ("c", True, [])])
        cmp = compare_runs(base, head, max_drop=0.5)
        assert cmp.regressions == ["a"] and cmp.fixes == ["b"] and cmp.gate_passed

    def test_critical_regression_fails_gate_even_if_rate_improves(self):
        base = run_dict([("a", True, ["critical"]), ("b", False, []), ("c", False, [])])
        head = run_dict([("a", False, ["critical"]), ("b", True, []), ("c", True, [])])
        cmp = compare_runs(base, head)
        assert cmp.delta > 0 and not cmp.gate_passed
        assert cmp.critical_regressions == ["a"]

    def test_pass_rate_drop_beyond_budget_fails(self):
        base = run_dict([(str(i), True, []) for i in range(10)])
        head = run_dict([(str(i), i >= 2, []) for i in range(10)])
        assert not compare_runs(base, head, max_drop=0.1).gate_passed
        assert compare_runs(base, head, max_drop=0.2).gate_passed

    def test_new_and_removed_cases_listed(self):
        cmp = compare_runs(
            run_dict([("a", True, []), ("old", True, [])]), run_dict([("a", True, []), ("new", True, [])])
        )
        assert cmp.only_in_base == ["old"] and cmp.only_in_head == ["new"]

    def test_bootstrap_is_deterministic_and_brackets_delta(self):
        base = [True] * 10 + [False] * 10
        head = [True] * 16 + [False] * 4
        lo, hi = paired_bootstrap(base, head)
        assert (lo, hi) == paired_bootstrap(base, head)
        assert lo <= 0.3 <= hi

    def test_markdown_summary(self):
        cmp = compare_runs(run_dict([("a", True, [])]), run_dict([("a", False, [])]))
        md = markdown_summary(cmp, "v1", "v2")
        assert "Gate failed" in md and "`a`" in md
