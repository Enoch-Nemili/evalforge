"""Self-contained interactive HTML report for one run or a base/head comparison."""

from __future__ import annotations

import json
from pathlib import Path

from .compare import compare_runs


def build_report(
    head: dict,
    base: dict | None = None,
    *,
    calibration: dict | None = None,
    bias: dict | None = None,
    max_drop: float = 0.0,
    title: str = "EvalForge report",
) -> str:
    data = {
        "title": title,
        "head": head,
        "base": base,
        "comparison": compare_runs(base, head, max_drop=max_drop).to_dict() if base else None,
        "calibration": calibration,
        "bias": bias,
    }
    blob = json.dumps(data).replace("</", "<\\/")
    return TEMPLATE.replace("__TITLE__", _esc(title)).replace("__DATA__", blob)


def write_report(path: str | Path, html: str) -> Path:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(html, encoding="utf-8")
    return path


def _esc(s: str) -> str:
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link href="https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700;800&family=JetBrains+Mono:wght@400;500&display=swap" rel="stylesheet">
<style>
:root { --bg:#f7f8fa; --card:#fff; --ink:#0f172a; --ink2:#334155; --muted:#64748b; --line:#e2e8f0; --line2:#cbd5e1;
  --good:#059669; --good-soft:#ecfdf5; --bad:#e11d48; --bad-soft:#fff1f2; --warn:#d97706; --warn-soft:#fffbeb; --accent:#4f46e5; --accent-soft:#eef2ff;
  --mono:"JetBrains Mono",ui-monospace,Menlo,monospace; }
@media (prefers-color-scheme: dark) { :root { --bg:#0b0f17; --card:#111827; --ink:#e5e7eb; --ink2:#cbd5e1; --muted:#94a3b8; --line:#1f2937; --line2:#334155;
  --good:#34d399; --good-soft:rgba(52,211,153,.12); --bad:#fb7185; --bad-soft:rgba(251,113,133,.12); --warn:#fbbf24; --warn-soft:rgba(251,191,36,.12); --accent:#818cf8; --accent-soft:rgba(129,140,248,.14); } }
* { box-sizing:border-box } body { margin:0; background:var(--bg); color:var(--ink); font:15px/1.55 Inter,system-ui,sans-serif; -webkit-font-smoothing:antialiased }
.wrap { max-width:1160px; margin:0 auto; padding:28px 24px 60px }
header { display:flex; justify-content:space-between; gap:16px; flex-wrap:wrap; align-items:flex-end; margin-bottom:20px }
.brand { font:600 12px var(--mono); letter-spacing:.12em; text-transform:uppercase; color:var(--accent) }
h1 { font-size:clamp(24px,3.4vw,34px); letter-spacing:-.02em; margin:6px 0 4px }
.meta { color:var(--muted); font-size:13px } .meta code { font-family:var(--mono); color:var(--ink2) }
.verdict { display:flex; gap:12px; align-items:center; padding:14px 18px; border-radius:14px; border:1px solid; margin-bottom:18px; font-weight:600 }
.verdict.ok { background:var(--good-soft); border-color:var(--good); color:var(--good) } .verdict.no { background:var(--bad-soft); border-color:var(--bad); color:var(--bad) }
.verdict span { font-weight:400; color:var(--ink2) }
.cards { display:grid; grid-template-columns:repeat(5,minmax(0,1fr)); gap:12px; margin-bottom:18px }
.card { background:var(--card); border:1px solid var(--line); border-radius:14px; padding:16px; min-width:0 }
.card small { display:block; color:var(--muted); font-size:12px; text-transform:uppercase; letter-spacing:.06em; font-weight:600 }
.card b { display:block; font-size:28px; letter-spacing:-.02em; margin:4px 0 2px; font-variant-numeric:tabular-nums }
.card span { font-size:12.5px; color:var(--muted) } .up { color:var(--good)!important } .down { color:var(--bad)!important }
.grid2 { display:grid; grid-template-columns:minmax(0,1fr) minmax(0,1fr); gap:14px; margin-bottom:18px }
.panel { background:var(--card); border:1px solid var(--line); border-radius:14px; padding:18px; min-width:0 }
.panel h2 { font-size:15px; margin:0 0 12px; display:flex; justify-content:space-between; gap:10px }
.panel h2 em { font-style:normal; font-weight:400; color:var(--muted); font-size:12.5px }
.bars { display:grid; gap:9px } .bar { display:grid; grid-template-columns:130px 1fr 124px; gap:10px; align-items:center; font-size:13px }
.bar .lbl { font-family:var(--mono); font-size:12.5px; color:var(--ink2); overflow:hidden; text-overflow:ellipsis; white-space:nowrap }
.track { position:relative; height:16px; background:var(--bg); border-radius:5px; overflow:hidden }
.track i { position:absolute; left:0; top:0; bottom:0; border-radius:5px } .track i.b { background:var(--line2); height:6px; top:auto } .track i.h { background:var(--accent); height:10px }
.bar .v { text-align:right; font-family:var(--mono); font-size:12.5px; color:var(--ink2) }
.legend { display:flex; gap:14px; font-size:12px; color:var(--muted); margin-top:10px } .legend i { display:inline-block; width:12px; height:6px; border-radius:3px; margin-right:6px; vertical-align:2px }
.filters { display:flex; gap:8px; flex-wrap:wrap; align-items:center; margin-bottom:10px }
.chip { border:1px solid var(--line2); background:var(--card); color:var(--ink2); border-radius:999px; padding:5px 12px; font:500 13px Inter,sans-serif; cursor:pointer }
.chip[aria-pressed=true] { background:var(--ink); color:var(--card); border-color:var(--ink) }
.chip b { font-weight:600; margin-left:4px; opacity:.7 }
input[type=search] { flex:1; min-width:180px; border:1px solid var(--line2); background:var(--card); color:var(--ink); border-radius:10px; padding:7px 12px; font:inherit }
table { width:100%; border-collapse:collapse; font-size:13.5px } th { text-align:left; font-size:11.5px; text-transform:uppercase; letter-spacing:.06em; color:var(--muted); padding:8px 10px; border-bottom:1px solid var(--line) }
td { padding:9px 10px; border-bottom:1px solid var(--line); vertical-align:top } tr.row { cursor:pointer } tr.row:hover td { background:var(--bg) }
.id { font-family:var(--mono); font-size:12.5px } .tag { display:inline-block; font:11px var(--mono); border:1px solid var(--line2); color:var(--muted); border-radius:5px; padding:0 5px; margin:0 3px 3px 0 }
.tag.critical { border-color:var(--bad); color:var(--bad) }
.pf { font:600 12px var(--mono); padding:2px 7px; border-radius:6px } .pf.p { background:var(--good-soft); color:var(--good) } .pf.f { background:var(--bad-soft); color:var(--bad) }
.chg { font:600 11.5px var(--mono) } .chg.reg { color:var(--bad) } .chg.fix { color:var(--good) }
tr.detail td { background:var(--bg); padding:16px }
.q { font-weight:600; margin-bottom:10px } .answers { display:grid; grid-template-columns:repeat(auto-fit,minmax(280px,1fr)); gap:12px }
.ans { background:var(--card); border:1px solid var(--line); border-radius:10px; padding:12px; min-width:0 } .ans h4 { margin:0 0 8px; font:600 12px var(--mono); color:var(--muted); text-transform:uppercase; letter-spacing:.06em }
.ans pre { white-space:pre-wrap; word-break:break-word; font:13px/1.55 Inter,sans-serif; margin:0 0 10px; color:var(--ink) }
.ck { font-size:12.5px; display:flex; gap:8px; padding:4px 0; border-top:1px dashed var(--line) } .ck .t { font-family:var(--mono); min-width:86px } .ck .d { color:var(--muted) } .ck.p .t { color:var(--good) } .ck.f .t { color:var(--bad) }
.calib { display:grid; grid-template-columns:repeat(4,minmax(0,1fr)); gap:10px; margin-bottom:12px } .calib div { background:var(--bg); border-radius:10px; padding:12px }
.calib b { display:block; font-size:22px; font-variant-numeric:tabular-nums } .calib span { font-size:12px; color:var(--muted) }
.note { font-size:13px; color:var(--ink2); background:var(--accent-soft); border-radius:10px; padding:10px 12px; margin-top:10px }
.empty { color:var(--muted); font-size:13.5px } svg text { font:11px var(--mono); fill:var(--muted) }
footer { margin-top:24px; color:var(--muted); font-size:12.5px }
@media (max-width:900px) { .cards { grid-template-columns:repeat(2,1fr) } .grid2 { grid-template-columns:1fr } .calib { grid-template-columns:repeat(2,1fr) } }
@media (max-width:560px) { .wrap { padding:20px 14px 48px } .bar { grid-template-columns:92px 1fr 108px } th.hide, td.hide { display:none } }
</style>
</head>
<body>
<div class="wrap">
<header><div><div class="brand">EvalForge</div><h1 id="title"></h1><div class="meta" id="meta"></div></div><div class="meta" id="when"></div></header>
<div id="verdict"></div>
<div class="cards" id="cards"></div>
<div class="grid2"><div class="panel"><h2>Pass rate by tag <em id="tagnote"></em></h2><div class="bars" id="tags"></div><div class="legend" id="legend"></div></div>
<div class="panel"><h2>Pass rate by check type <em>a case passes only if every check passes</em></h2><div class="bars" id="types"></div></div></div>
<div class="panel" id="calibPanel" style="margin-bottom:18px"></div>
<div class="panel"><h2>Cases <em>click a row to compare answers</em></h2>
<div class="filters" id="filters"></div>
<table><thead><tr><th>Case</th><th class="hide">Tags</th><th id="thBase">Base</th><th>Head</th><th class="hide">Judge</th><th>Change</th></tr></thead><tbody id="rows"></tbody></table></div>
<footer>Generated by <a href="https://github.com/Enoch-Nemili/evalforge">EvalForge</a>. Every number on this page comes from the run files embedded in it.</footer>
</div>
<script>
const D = __DATA__;
const $ = id => document.getElementById(id);
const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const pct = x => x == null ? '–' : (x * 100).toFixed(1) + '%';
const H = D.head, B = D.base, C = D.comparison;
const bIdx = B ? Object.fromEntries(B.cases.map(c => [c.id, c])) : {};

$('title').textContent = D.title;
$('meta').innerHTML = `Suite <code>${esc(H.suite)}</code> · model <code>${esc(H.model)}</code> · judge <code>${esc(H.judge)}</code>` + (B ? ` · prompt <code>${esc(B.prompt)}</code> → <code>${esc(H.prompt)}</code>` : ` · prompt <code>${esc(H.prompt)}</code>`);
$('when').textContent = H.started_at;

if (C) {
  $('verdict').innerHTML = `<div class="verdict ${C.gate_passed ? 'ok' : 'no'}">${C.gate_passed ? '✓ Gate passed' : '✕ Gate failed'} <span>${esc(C.reasons.join('; '))}</span></div>`;
}
const hs = H.summary, bs = B ? B.summary : null;
const delta = (a, b, good = 1, fmt = v => (v * 100).toFixed(1) + ' pts') => { if (a == null || b == null) return ''; const d = a - b; return `<span class="${d * good > 0 ? 'up' : d * good < 0 ? 'down' : ''}">${d > 0 ? '+' : ''}${fmt(d)}</span>`; };
const cards = [
  ['Pass rate', pct(hs.pass_rate), bs ? delta(hs.pass_rate, bs.pass_rate) + (C ? ` · 95% CI ${(C.ci_low*100).toFixed(0)} to ${(C.ci_high*100).toFixed(0)}` : '') : `${hs.passed}/${hs.cases} cases`],
  ['Regressions', C ? C.regressions.length : '–', C ? `${C.critical_regressions.length} critical` : 'needs a base run'],
  ['Fixes', C ? C.fixes.length : '–', C ? 'failed before, pass now' : ''],
  ['Judge score', hs.mean_judge_score != null ? hs.mean_judge_score.toFixed(2) : '–', bs && hs.mean_judge_score != null ? delta(hs.mean_judge_score, bs.mean_judge_score, 1, v => v.toFixed(2)) + ' (1–5)' : 'mean, 1–5'],
  ['Latency p50', hs.latency_ms_p50 != null ? Math.round(hs.latency_ms_p50) + ' ms' : '–', bs && bs.latency_ms_p50 != null ? delta(hs.latency_ms_p50, bs.latency_ms_p50, -1, v => Math.round(v) + ' ms') : `p95 ${hs.latency_ms_p95 != null ? Math.round(hs.latency_ms_p95) + ' ms' : '–'}`],
];
$('cards').innerHTML = cards.map(([k, v, s]) => `<div class="card"><small>${k}</small><b>${v}</b><span>${s}</span></div>`).join('');

function bars(el, hmap, bmap) {
  const keys = Object.keys(hmap);
  el.innerHTML = keys.map(k => { const h = hmap[k], b = bmap ? bmap[k] : null;
    return `<div class="bar"><span class="lbl" title="${esc(k)}">${esc(k)}</span><span class="track">${b != null ? `<i class="b" style="width:${b*100}%"></i>` : ''}<i class="h" style="width:${h*100}%"></i></span><span class="v">${b != null ? pct(b) + ' → ' : ''}${pct(h)}</span></div>`; }).join('');
}
bars($('tags'), hs.tag_pass_rate, bs && bs.tag_pass_rate);
bars($('types'), hs.check_pass_rate, bs && bs.check_pass_rate);
$('legend').innerHTML = B ? `<span><i style="background:var(--line2)"></i>base (${esc(B.prompt)})</span><span><i style="background:var(--accent)"></i>head (${esc(H.prompt)})</span>` : '';
$('tagnote').textContent = `${hs.cases} cases`;

// calibration
const cal = D.calibration, bias = D.bias, cp = $('calibPanel');
if (!cal && !bias) { cp.innerHTML = '<h2>Judge calibration</h2><p class="empty">No calibration data yet. Run <code>evalforge labels</code>, score the answers yourself, then <code>evalforge calibrate</code>.</p>'; }
else {
  let h = `<h2>Can we trust the judge? <em>${cal ? `${cal.n} answers scored by a human and by the judge` : ''}</em></h2>`;
  if (cal) {
    h += `<div class="calib"><div><b>${pct(cal.pass_fail_agreement)}</b><span>pass/fail agreement (threshold ${cal.threshold})</span></div><div><b>${cal.kappa ?? '–'}</b><span>Cohen's κ (chance-corrected)</span></div><div><b>${pct(cal.within_one)}</b><span>scores within ±1</span></div><div><b>${(cal.mean_judge - cal.mean_human >= 0 ? '+' : '') + (cal.mean_judge - cal.mean_human).toFixed(2)}</b><span>leniency (judge − human mean)</span></div></div>`;
    h += `<div class="note"><b>Verdict:</b> ${esc(cal.verdict)}. Length bias: judge scores vs answer length ρ = ${cal.length_corr_judge ?? '–'}, human ρ = ${cal.length_corr_human ?? '–'}${cal.length_corr_judge != null && cal.length_corr_human != null && cal.length_corr_judge - cal.length_corr_human > 0.2 ? ' — the judge rewards longer answers more than the human does.' : '.'}</div>`;
  }
  if (bias && bias.pairs) {
    h += `<div class="note"><b>Position bias:</b> on ${bias.pairs} answer pairs judged in both orders, the judge kept its choice ${pct(bias.consistency)} of the time; slot A won ${pct(bias.slot_a_rate)} of comparisons (50% is unbiased).${bias.consistency < 0.7 ? ' Swapping the order often flips its pick, so this judge should not be used for side-by-side comparisons. Pass/fail here uses its absolute 1–5 score on each answer instead.' : ''}</div>`;
  }
  if (!cal) h += `<div class="note"><b>Human calibration:</b> not yet measured. Judge scores have not been checked against human labels, so treat them as indicative.</div>`;
  cp.innerHTML = h;
}

// cases
const status = c => { const b = bIdx[c.id]; if (!b) return 'new'; if (b.passed && !c.passed) return 'reg'; if (!b.passed && c.passed) return 'fix'; return 'same'; };
const filters = [['all', 'All', () => true], ['reg', 'Regressions', c => status(c) === 'reg'], ['fix', 'Fixes', c => status(c) === 'fix'], ['fail', 'Failing', c => !c.passed], ['crit', 'Critical', c => c.tags.includes('critical')]].filter(f => B || !['reg', 'fix'].includes(f[0]));
let fsel = C && C.regressions.length ? 'reg' : 'all', open = null;
if (!B) $('thBase').style.display = 'none';
function renderFilters() {
  $('filters').innerHTML = filters.map(([k, l, fn]) => `<button class="chip" data-k="${k}" aria-pressed="${k === fsel}">${l}<b>${H.cases.filter(fn).length}</b></button>`).join('') + '<input type="search" id="q" placeholder="Search questions and answers">';
  document.querySelectorAll('.chip').forEach(b => b.onclick = () => { fsel = b.dataset.k; renderFilters(); renderRows(); });
  $('q').oninput = renderRows;
}
const pf = c => c == null ? '<span class="empty">–</span>' : `<span class="pf ${c.passed ? 'p' : 'f'}">${c.passed ? 'PASS' : 'FAIL'}</span>`;
function checks(c) { return c.checks.map(k => `<div class="ck ${k.passed ? 'p' : 'f'}"><span class="t">${k.passed ? '✓' : '✗'} ${esc(k.type)}</span><span class="d">${esc(k.detail)}${k.reason ? ' — ' + esc(k.reason) : ''}${k.error ? ' — ' + esc(k.error) : ''}</span></div>`).join(''); }
function renderRows() {
  const fn = filters.find(f => f[0] === fsel)[2], q = ($('q').value || '').toLowerCase();
  const list = H.cases.filter(fn).filter(c => !q || (c.input + ' ' + c.output + ' ' + c.id).toLowerCase().includes(q));
  $('rows').innerHTML = list.map(c => { const b = bIdx[c.id], s = status(c);
    const row = `<tr class="row" data-id="${esc(c.id)}"><td class="id">${esc(c.id)}</td><td class="hide">${c.tags.map(t => `<span class="tag ${t === 'critical' ? 'critical' : ''}">${esc(t)}</span>`).join('')}</td>${B ? `<td>${pf(b)}</td>` : ''}<td>${pf(c)}</td><td class="hide">${b && b.judge_score != null ? b.judge_score + ' → ' : ''}${c.judge_score ?? '–'}</td><td>${s === 'reg' ? '<span class="chg reg">▼ regressed</span>' : s === 'fix' ? '<span class="chg fix">▲ fixed</span>' : ''}</td></tr>`;
    const det = open === c.id ? `<tr class="detail"><td colspan="6"><div class="q">${esc(c.input)}</div><div class="answers">${b ? `<div class="ans"><h4>Base · ${esc(B.prompt)}</h4><pre>${esc(b.output)}</pre>${checks(b)}</div>` : ''}<div class="ans"><h4>Head · ${esc(H.prompt)}</h4><pre>${esc(c.output)}</pre>${checks(c)}</div></div></td></tr>` : '';
    return row + det; }).join('') || `<tr><td colspan="6" class="empty">No cases match.</td></tr>`;
  document.querySelectorAll('tr.row').forEach(r => r.onclick = () => { open = open === r.dataset.id ? null : r.dataset.id; renderRows(); });
}
renderFilters(); renderRows();
</script>
</body>
</html>
"""
