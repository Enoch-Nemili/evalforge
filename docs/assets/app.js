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
