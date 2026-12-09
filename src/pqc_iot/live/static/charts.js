/* Small chart helpers: HTML bar rows, a log-scale grid for compute times, and an SVG line chart.
   Every value from data files is escaped before it joins an HTML or SVG string. */
{
  const PQ = (window.PQ = window.PQ || {});
  const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
  const esc = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ESC[c]);
  const fam = (f) => `var(--${["classical", "pqc", "hybrid"].includes(f) ? f : "muted"})`;
  PQ.esc = esc;
  PQ.fam = fam;
  PQ.fmtMs = (ms) => (Math.round(ms) >= 1000 ? `${(ms / 1000).toFixed(2)} s` : `${ms.toFixed(ms < 9.95 ? 1 : 0)} ms`);

  /** rows: [{label, value, family, title?}] or [{group: "heading"}]; value null = no data. */
  PQ.barRows = (el, rows, fmt) => {
    const max = Math.max(...rows.filter((r) => r.value != null).map((r) => r.value), 1e-9);
    el.innerHTML = rows.map((r) => {
      if (r.group) return `<div class="bar group">${esc(r.group)}</div>`;
      const pct = r.value == null ? 0 : (100 * r.value) / max;
      const val = r.value == null ? "no data" : fmt(r.value);
      return `<div class="bar" title="${esc(r.title || `${r.label}: ${val}`)}"><span class="lab">${esc(r.label)}</span>
        <span class="trk"><span class="fill" style="display:block;width:${pct.toFixed(2)}%;background:${fam(r.family)}"></span></span>
        <span class="val">${esc(val)}</span></div>`;
    }).join("");
  };

  const fmtUs = (us) => (us >= 1e6 ? `${(us / 1e6).toFixed(2)} s` : us >= 1e3 ? `${(us / 1e3).toFixed(us >= 1e4 ? 0 : 1)} ms`
    : `${us.toFixed(us >= 100 ? 0 : 1)} µs`);
  PQ.fmtUs = fmtUs;

  /** Grid of algorithms x operations; bars share one log scale from 1 µs to the slowest operation. */
  PQ.opsGrid = (el, rows, ops) => {
    const algs = [...new Map(rows.map((r) => [r.algorithm, r])).values()];
    const at = new Map(rows.map((r) => [`${r.algorithm}|${r.operation}`, r.us_median]));
    const hi = Math.log10(Math.max(...rows.map((r) => r.us_median), 10));
    const pct = (us) => Math.max(2, (100 * Math.log10(Math.max(us, 1))) / hi);
    el.style.gridTemplateColumns = `minmax(9em, 12em) repeat(${ops.length}, minmax(0, 1fr))`;
    const head = `<span class="oh">Algorithm</span>${ops.map((o) => `<span class="oh">${esc(o)}</span>`).join("")}`;
    el.innerHTML = head + algs.map((a) => `<span class="alg" title="${esc(a.algorithm)}">${esc(a.algorithm)}</span>` +
      ops.map((o) => {
        const us = at.get(`${a.algorithm}|${o}`);
        if (us == null) return "<span></span>";
        return `<span class="cell" title="${esc(`${a.algorithm} ${o}: ${fmtUs(us)} median`)}"><span class="trk">
          <span class="fill" style="display:block;width:${pct(us).toFixed(1)}%;background:${fam(a.family)}"></span></span>
          <span class="val">${esc(fmtUs(us))}</span></span>`;
      }).join("")).join("");
  };

  /** series: [{name, family, points: [[x, y], ...]}]; draws at real pixel size and redraws on resize. */
  PQ.lineChart = (box, series, opt) => {
    box.innerHTML = '<svg role="img"></svg><div class="tip" hidden></div>';
    const svg = box.querySelector("svg"), tip = box.querySelector(".tip");
    svg.setAttribute("aria-label", opt.label);
    const xs = series.flatMap((s) => s.points.map((p) => p[0]));
    const ys = series.flatMap((s) => s.points.map((p) => p[1])).filter((v) => v != null);
    const xMax = Math.max(...xs) || 1, yMax = opt.yMax ?? Math.max(...ys) * 1.08, yMin = opt.yMin ?? 0;
    let geo = null;
    const draw = () => {
      const W = box.clientWidth, H = box.clientHeight, narrow = W < 520;
      const m = { l: 52, r: narrow ? 16 : 170, t: 12, b: 40 };
      const X = (x) => m.l + ((W - m.l - m.r) * x) / xMax;
      const Y = (y) => m.t + (H - m.t - m.b) * (1 - (y - yMin) / (yMax - yMin));
      const ticks = opt.yTicks.filter((v, i) => !narrow || i % 2 === 0);
      let out = ticks.map((v) => `<line x1="${m.l}" x2="${W - m.r}" y1="${Y(v)}" y2="${Y(v)}" stroke="var(--rule)"/>
        <text x="${m.l - 8}" y="${Y(v) + 4}" text-anchor="end">${esc(opt.yFmt(v))}</text>`).join("");
      out += opt.xTicks.map((v) => `<text x="${X(v)}" y="${H - m.b + 20}" text-anchor="middle">${esc(opt.xFmt(v))}</text>`).join("");
      out += `<text x="${(m.l + W - m.r) / 2}" y="${H - 4}" text-anchor="middle">${esc(opt.xLabel)}</text>`;
      for (const s of series) {
        const pts = s.points.filter((p) => p[1] != null);
        const d = pts.map((p, i) => `${i ? "L" : "M"}${X(p[0]).toFixed(1)},${Y(p[1]).toFixed(1)}`).join("");
        out += `<path d="${d}" fill="none" stroke="${fam(s.family)}" stroke-width="2"/>`;
        out += pts.map((p) => `<circle cx="${X(p[0])}" cy="${Y(p[1])}" r="4" fill="${fam(s.family)}" stroke="var(--bg)" stroke-width="2"/>`).join("");
        const last = pts[pts.length - 1];
        if (!narrow && last) out += `<text class="lbl" x="${X(last[0]) + 10}" y="${Y(last[1]) + 4}">${esc(s.short || s.name)}</text>`;
      }
      out += `<line class="cross" x1="0" x2="0" y1="${m.t}" y2="${H - m.b}" stroke="var(--muted)" stroke-dasharray="3 3" visibility="hidden"/>`;
      svg.innerHTML = out;
      geo = { X, Y, m, W, H };
    };
    const ro = new ResizeObserver(draw);
    ro.observe(box);
    const xVals = [...new Set(xs)].sort((a, b) => a - b);
    svg.addEventListener("pointermove", (e) => {
      if (!geo) return;
      const r = svg.getBoundingClientRect(), px = e.clientX - r.left;
      const x = xVals.reduce((best, v) => (Math.abs(geo.X(v) - px) < Math.abs(geo.X(best) - px) ? v : best), xVals[0]);
      const lines = series.map((s) => { const p = s.points.find((q) => q[0] === x); return p && p[1] != null ? `${s.short || s.name}: ${opt.yFmt(p[1], true)}` : null; })
        .filter(Boolean);
      const cross = svg.querySelector(".cross");
      cross.setAttribute("x1", geo.X(x)); cross.setAttribute("x2", geo.X(x)); cross.setAttribute("visibility", "visible");
      tip.hidden = false;
      tip.textContent = `${opt.xFmt(x)}: ${lines.join(" · ")}`;
      tip.style.left = `${Math.min(Math.max(geo.X(x), 120), geo.W - 120)}px`;
      tip.style.top = `${geo.m.t + 8}px`;
    });
    svg.addEventListener("pointerleave", () => { tip.hidden = true; svg.querySelector(".cross")?.setAttribute("visibility", "hidden"); });
    return ro;
  };
}
