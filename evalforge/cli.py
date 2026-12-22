"""Command-line interface: run, compare, label, calibrate, bias, report."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import click
from rich.console import Console
from rich.table import Table

from .calibrate import blind_order, export_labels, position_bias, read_labels, save_json, write_labels
from .calibrate import calibrate as calibrate_labels
from .compare import compare_runs, markdown_summary
from .dataset import load_cases
from .providers import CachedProvider, make_provider
from .report import build_report, write_report
from .runner import SuiteConfig, run_suite

console = Console()


def _load(path: str | Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))


@click.group()
@click.version_option(package_name="evalforge")
def cli() -> None:
    """EvalForge: regression testing for LLM apps, with a judge you can check."""


@cli.command()
@click.argument("suite", type=click.Path(exists=True, dir_okay=False))
@click.option("--out", "-o", type=click.Path(dir_okay=False), help="Where to save the run JSON.")
@click.option("--model", help="Override the model, e.g. ollama:llama3.2:3b")
@click.option("--judge", help="Override the judge model, e.g. ollama:qwen2.5:7b")
@click.option("--no-judge", is_flag=True, help="Skip LLM-judge checks (deterministic checks only).")
@click.option("--host", default="http://localhost:11434", show_default=True, help="Ollama server URL.")
@click.option(
    "--cache",
    type=click.Path(dir_okay=False),
    default="runs/cache.json",
    show_default=True,
    help="Response cache file.",
)
@click.option("--tag", "tags", multiple=True, help="Only run cases with this tag (repeatable).")
def run(suite, out, model, judge, no_judge, host, cache, tags):
    """Run SUITE and save the results."""
    cfg, base = SuiteConfig.load(suite)
    if model:
        cfg.model = model
    if judge:
        cfg.judge = judge
    m = CachedProvider(make_provider(cfg.model, host=host), Path(cache))
    j = None if no_judge else CachedProvider(make_provider(cfg.judge, host=host), Path(cache))

    def progress(i, n, r):
        mark = "[green]PASS[/]" if r.passed else "[red]FAIL[/]"
        console.print(f"  [{i:>2}/{n}] {mark} {r.id}")

    console.print(
        f"[bold]{cfg.name}[/] · prompt [cyan]{Path(cfg.prompt).stem}[/] · model [cyan]{cfg.model}[/] · judge [cyan]{'off' if no_judge else cfg.judge}[/]"
    )
    result = run_suite(cfg, base, m, j, only_tags=list(tags) or None, progress=progress)
    path = result.save(out or f"runs/{cfg.name}-{Path(cfg.prompt).stem}.json")
    s = result.summary()
    console.print(
        f"\n[bold]{s['passed']}/{s['cases']} passed ({s['pass_rate']:.1%})[/] · judge mean {s['mean_judge_score']} · saved to {path}"
    )
    if s["critical_failures"]:
        console.print(f"[red]Critical failures:[/] {', '.join(s['critical_failures'])}")


@cli.command()
@click.argument("base", type=click.Path(exists=True, dir_okay=False))
@click.argument("head", type=click.Path(exists=True, dir_okay=False))
@click.option(
    "--max-drop", default=0.0, show_default=True, help="Allowed fall in pass rate, e.g. 0.05 for five points."
)
@click.option(
    "--markdown", "md_out", type=click.Path(dir_okay=False), help="Also write a Markdown summary (for PR comments)."
)
def compare(base, head, max_drop, md_out):
    """Compare two runs. Exits with status 1 if the gate fails."""
    b, h = _load(base), _load(head)
    cmp = compare_runs(b, h, max_drop=max_drop)
    t = Table(show_header=True, header_style="bold")
    t.add_column("")
    t.add_column("Base")
    t.add_column("Head")
    t.add_row("Pass rate", f"{cmp.base_rate:.1%}", f"{cmp.head_rate:.1%}")
    t.add_row("Change", "", f"{cmp.delta:+.1%}  (95% CI {cmp.ci_low:+.1%} to {cmp.ci_high:+.1%})")
    t.add_row("Regressions", "", ", ".join(cmp.regressions) or "none")
    t.add_row("Fixes", "", ", ".join(cmp.fixes) or "none")
    console.print(t)
    console.print(("[green]Gate passed:[/] " if cmp.gate_passed else "[red]Gate failed:[/] ") + "; ".join(cmp.reasons))
    if md_out:
        Path(md_out).write_text(
            markdown_summary(cmp, b.get("prompt", "base"), h.get("prompt", "head")), encoding="utf-8"
        )
    sys.exit(0 if cmp.gate_passed else 1)


@cli.command()
@click.argument("run_files", nargs=-1, required=True, type=click.Path(exists=True, dir_okay=False))
@click.option("--out", "-o", default="labels/labels.csv", show_default=True, type=click.Path(dir_okay=False))
def labels(run_files, out):
    """Export judged answers from one or more runs to a CSV for you to score by hand (1-5)."""
    n = export_labels([_load(f) for f in run_files], out)
    console.print(
        f"Wrote {n} answers to {out}. Score them with `evalforge score {out} --cases <suite>/cases.yaml`, then run `evalforge calibrate {out}`."
    )


@cli.command()
@click.argument("labels_file", type=click.Path(exists=True, dir_okay=False))
@click.option(
    "--cases", "cases_file", type=click.Path(exists=True, dir_okay=False), help="cases.yaml, to show each rubric."
)
@click.option("--seed", default=0, show_default=True, help="Shuffle seed for the blind order.")
def score(labels_file, cases_file, seed):
    """Score answers by hand, one at a time, blind to the judge's score and the prompt.

    Answers are shuffled across prompts. Your score is saved after every answer, so you
    can stop with q and pick up later.
    """
    rows = read_labels(labels_file)
    rubrics = {}
    if cases_file:
        rubrics = {
            c.id: next((ch.rubric for ch in c.checks if ch.type == "judge" and ch.rubric), "")
            for c in load_cases(cases_file)
        }
    todo = blind_order(rows, seed)
    if not todo:
        console.print("Every answer already has a human_score.")
        return
    for n, i in enumerate(todo, 1):
        r = rows[i]
        case_id = r["id"].split("/")[-1]
        console.rule(f"Answer {n} of {len(todo)}")
        console.print(f"[bold]Question:[/] {r['question']}")
        if rubrics.get(case_id):
            console.print(f"[bold]Rubric:[/] {rubrics[case_id]}")
        console.print(f"[bold]Answer:[/]\n{r['answer']}\n")
        choice = click.prompt(
            "Score 1-5 (q to stop)", type=click.Choice(["1", "2", "3", "4", "5", "q"]), show_choices=False
        )
        if choice == "q":
            break
        r["human_score"] = choice
        write_labels(rows, labels_file)
    left = len(blind_order(rows, seed))
    console.print(f"Saved. {left} left." if left else f"All scored. Next: `evalforge calibrate {labels_file}`")


@cli.command()
@click.argument("labels_file", type=click.Path(exists=True, dir_okay=False))
@click.option("--threshold", default=4, show_default=True, help="Score at or above which an answer passes.")
@click.option("--out", "-o", default="runs/calibration.json", show_default=True, type=click.Path(dir_okay=False))
def calibrate(labels_file, threshold, out):
    """Measure agreement between the judge and your human scores."""
    try:
        cal = calibrate_labels(labels_file, threshold=threshold)
    except ValueError as e:
        raise click.ClickException(f"{e}. Try `evalforge score {labels_file} --cases <suite>/cases.yaml`.") from e
    save_json(cal.to_dict(), out)
    console.print(
        f"{cal.n} labelled answers · pass/fail agreement {cal.pass_fail_agreement:.0%} · kappa {cal.kappa} · within ±1 {cal.within_one:.0%}"
    )
    console.print(
        f"Leniency (judge − human mean): {cal.mean_judge - cal.mean_human:+.2f} · length correlation judge {cal.length_corr_judge} vs human {cal.length_corr_human}"
    )
    console.print(f"[bold]Verdict:[/] {cal.verdict}. Saved to {out}")


@cli.command()
@click.argument("base", type=click.Path(exists=True, dir_okay=False))
@click.argument("head", type=click.Path(exists=True, dir_okay=False))
@click.option("--judge", default="ollama:qwen2.5:7b", show_default=True)
@click.option("--host", default="http://localhost:11434", show_default=True)
@click.option("--limit", default=20, show_default=True, help="Maximum answer pairs to test.")
@click.option("--cache", default="runs/cache.json", show_default=True, type=click.Path(dir_okay=False))
@click.option("--out", "-o", default="runs/bias.json", show_default=True, type=click.Path(dir_okay=False))
def bias(base, head, judge, host, limit, cache, out):
    """Test the judge for position bias by judging answer pairs in both orders."""
    j = CachedProvider(make_provider(judge, host=host), Path(cache))
    res = position_bias(_load(base), _load(head), j, limit=limit)
    save_json(res, out)
    if res["pairs"]:
        console.print(
            f"{res['pairs']} pairs · choice kept after swap {res['consistency']:.0%} · slot A won {res['slot_a_rate']:.0%} (50% is unbiased). Saved to {out}"
        )
    else:
        console.print("No differing answer pairs to test.")


@cli.command()
@click.argument("head", type=click.Path(exists=True, dir_okay=False))
@click.option("--base", type=click.Path(exists=True, dir_okay=False), help="A baseline run to compare against.")
@click.option("--calibration", type=click.Path(exists=True, dir_okay=False))
@click.option("--bias", "bias_file", type=click.Path(exists=True, dir_okay=False))
@click.option("--max-drop", default=0.0, show_default=True)
@click.option("--title", default="EvalForge report", show_default=True)
@click.option("--out", "-o", default="report.html", show_default=True, type=click.Path(dir_okay=False))
def report(head, base, calibration, bias_file, max_drop, title, out):
    """Write a self-contained interactive HTML report."""
    html = build_report(
        _load(head),
        _load(base) if base else None,
        calibration=_load(calibration) if calibration else None,
        bias=_load(bias_file) if bias_file else None,
        max_drop=max_drop,
        title=title,
    )
    console.print(f"Report written to {write_report(out, html)}")


if __name__ == "__main__":
    cli()
