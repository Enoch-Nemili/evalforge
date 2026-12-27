/* EvalForge's release gate (compare.py), running in the page on the real results embedded in it. */
(() => {
  const $ = id => document.getElementById(id); if (!D.base) return;
  const base = Object.fromEntries(D.base.cases.map(c => [c.id, c])), cases = D.head.cases.filter(c => base[c.id]), real = cases.map(c => !!c.passed), b = cases.map(c => !!base[c.id].passed), crit = cases.map(c => c.tags.includes("critical")); let h = [...real];
  const p1 = x => (x * 100).toFixed(1) + "%", sg = x => (x > 0 ? "+" : "") + (x * 100).toFixed(1), r4 = x => Math.round(x * 1e4) / 1e4;
  const rng = s => () => { s |= 0; s = s + 0x6D2B79F5 | 0; let t = Math.imul(s ^ s >>> 15, 1 | s); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; };
  function gate(b, h, maxDrop) {
    const k = b.length, n = 2000, r = rng(7), ds = []; for (let j = 0; j < n; j++) { let s = 0; for (let i = 0; i < k; i++) { const x = r() * k | 0; s += h[x] - b[x]; } ds.push(s / k); } ds.sort((x, y) => x - y);
    const rate = a => a.reduce((s, v) => s + v, 0) / k, delta = r4(rate(h) - rate(b)), reg = [], why = []; h.forEach((v, i) => b[i] && !v && reg.push(i)); const cr = reg.filter(i => crit[i]);
    if (cr.length) why.push(`${cr.length} critical question${cr.length > 1 ? "s" : ""} broke: ${cr.map(i => cases[i].id).join(", ")}`); if (delta < -maxDrop - 1e-9) why.push(`the pass rate fell ${p1(-delta)}, more than the ${p1(maxDrop)} you allow`);
    return { base: rate(b), head: rate(h), delta, lo: ds[Math.floor(.025 * n)], hi: ds[Math.floor(.975 * n) - 1], reg, fix: h.filter((v, i) => v && !b[i]).length, ok: !why.length, why, ds };
  }
  window.EFgate = gate;
  $("lab-grid").innerHTML = cases.map((c, i) => `<button type="button" data-i="${i}"><i></i><span></span>${crit[i] ? "<em>critical</em>" : ""}</button>`).join(""); const tiles = [...$("lab-grid").children]; tiles.forEach((t, i) => t.children[1].textContent = cases[i].id);
  function hist(r) { const c = $("lab-hist"), w = c.clientWidth, H = 120, d = Math.min(devicePixelRatio || 1, 2), g = c.getContext("2d"), s = getComputedStyle(document.documentElement), v = n => s.getPropertyValue(n).trim(); c.width = w * d; c.height = H * d; g.scale(d, d);
    const k = b.length, M = Math.max(8, ...r.ds.map(x => Math.abs(Math.round(x * k)))), bins = new Array(2 * M + 1).fill(0); r.ds.forEach(x => bins[Math.round(x * k) + M]++); const top = Math.max(...bins), bw = w / bins.length; bins.forEach((n, i) => { const x = (i - M) / k, y = n / top * (H - 26); g.globalAlpha = x >= r.lo - 1e-9 && x <= r.hi + 1e-9 ? 1 : .3; g.fillStyle = v(x < 0 ? "--bad" : "--good"); g.fillRect(i * bw + 1, H - 20 - y, Math.max(bw - 2, 1), y); });
    g.globalAlpha = 1; g.fillStyle = v("--ink"); g.fillRect(w / 2 - .75, 0, 1.5, H - 18); g.fillStyle = v("--muted"); g.font = "13px Inter,sans-serif"; g.textAlign = "center"; g.fillText("no change", w / 2, H - 4); g.textAlign = "left"; g.fillText("worse", 0, H - 4); g.textAlign = "right"; g.fillText("better", w, H - 4); }
  function draw() {
    const m = +$("lab-drop").value / 100, r = gate(b, h, m); $("lab-dropv").textContent = p1(m);
    tiles.forEach((t, i) => { const s = b[i] ? (h[i] ? "same" : "reg") : h[i] ? "fix" : "both"; t.dataset.s = s; t.setAttribute("aria-label", `${cases[i].id}${crit[i] ? ", critical" : ""}: ${{ same: "passes in both", reg: "broke", fix: "fixed", both: "fails in both" }[s]}`); });
    $("lab-v").className = r.ok ? "ok" : "no"; $("lab-v").textContent = r.ok ? "Ship it" : "Blocked"; $("lab-why").textContent = r.ok ? "Nothing critical broke, and the pass rate is within the drop you allow." : r.why.join(". Also, ").replace(/^./, c => c.toUpperCase()) + ".";
    $("lab-n").innerHTML = `<div><b>${p1(r.base)}</b>old prompt</div><div><b>${p1(r.head)}</b>new prompt</div><div><b>${sg(r.delta)}</b>points</div>`;
    $("lab-ci").textContent = r.lo > 0 ? `Likely between ${sg(r.lo)} and ${sg(r.hi)} points. A real improvement.` : r.hi < 0 ? `Likely between ${sg(r.lo)} and ${sg(r.hi)} points. Really worse.` : `Likely between ${sg(r.lo)} and ${sg(r.hi)} points. That includes zero, so it could be luck.`; hist(r);
  }
  $("lab-grid").onclick = e => { const t = e.target.closest("button"); if (t) { h[t.dataset.i] = !h[t.dataset.i]; draw(); } }; $("lab-drop").oninput = draw; addEventListener("resize", draw); matchMedia("(prefers-color-scheme:dark)").addEventListener("change", draw);
  const set = f => () => { h = f(); draw(); }; $("lab-real").onclick = set(() => [...real]); $("lab-crit").onclick = set(() => { const x = [...real], i = crit.findIndex((c, i) => c && b[i]); x[i] = false; return x; }); $("lab-swap").onclick = set(() => { const x = [...b]; let n = 0, m = 0; x.forEach((v, i) => { if (v && !crit[i] && n < 3) { x[i] = false; n++; } else if (!v && m < 4) { x[i] = true; m++; } }); return x; });
  draw();
})();
