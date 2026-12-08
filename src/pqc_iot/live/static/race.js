/* Race engine: replays traced handshakes (from pqc_iot.live.session) frame by frame on one shared clock.
   It only draws what the Python simulator recorded; it never invents or alters a frame or a time. */
{
  const PQ = (window.PQ = window.PQ || {});
  const FIT_SCREEN_MS = 12000;   // "Fit" speed: the slower lane finishes in about 12 s on screen
  const MIN_TRAVEL_MS = 110;     // a frame stays visible at least this long on screen
  const LOST_FADE_MS = 700;      // how long a lost-frame cross stays on screen
  const PAD = 46;                // canvas side padding for the end nodes and their labels
  const MESH_Y = 0.40;           // node row, as a share of canvas height
  const BAR_H = 10;              // phase timeline height
  const [START, END, FROM, TO, PSDU, OK, FLIGHT, ACK] = [0, 1, 2, 3, 4, 5, 6, 7];

  const probe = document.createElement("i");
  probe.style.display = "none";
  document.body.appendChild(probe);
  const resolve = (v) => { probe.style.color = `var(${v})`; return getComputedStyle(probe).color; };

  const fmtMs = (ms) => (Math.round(ms) >= 1000 ? `${(ms / 1000).toFixed(2)} s` : `${ms.toFixed(ms < 9.95 ? 1 : 0)} ms`);
  const lowerBound = (arr, value, key) => {
    let lo = 0, hi = arr.length;
    while (lo < hi) { const mid = (lo + hi) >> 1; if (arr[mid][key] < value) lo = mid + 1; else hi = mid; }
    return lo;
  };
  PQ.fmtMs = fmtMs;

  class Lane {
    constructor(el) {
      this.el = el;
      el.innerHTML = `<div class="lane-head"><div><div class="lane-name"><i class="chip"></i><span class="nm"></span>
        <span class="lane-tag"></span></div><div class="lane-status" aria-live="polite"></div></div>
        <div class="lane-time">0 ms</div></div><div class="mesh"><canvas></canvas></div><div class="stats"></div>`;
      this.canvas = el.querySelector("canvas");
      this.ctx = this.canvas.getContext("2d");
      this.parts = ["nm", "lane-tag", "lane-status", "lane-time", "stats", "chip"]
        .reduce((o, c) => ({ ...o, [c]: el.querySelector("." + c) }), {});
    }

    load(run) {
      this.run = run;
      this.frames = run.frames;
      this.lostAt = []; this.bytesAt = [];
      let lost = 0, bytes = 0;
      for (const f of this.frames) { lost += f[OK] ? 0 : 1; bytes += f[PSDU]; this.lostAt.push(lost); this.bytesAt.push(bytes); }
      this.total = run.result.total_ms;
      const s = run.suite;
      this.parts.nm.textContent = s.name;
      this.parts["lane-tag"].textContent = `${s.tier}, ${s.quantum_safe ? "quantum-safe" : "not quantum-safe"}`;
      this.parts.chip.style.background = `var(--${s.family})`;
    }

    stats(t) {
      const n = lowerBound(this.frames, t, START);
      const r = this.run.result;
      const done = t >= this.total;
      const retries = this.run.retries.filter((x) => x[0] <= t).length;
      const kib = n ? this.bytesAt[n - 1] / 1024 : 0;
      const items = [["frames sent", `${n.toLocaleString()} / ${r.frames.toLocaleString()}`],
        ["lost", (n ? this.lostAt[n - 1] : 0).toLocaleString()], ["CoAP resends", retries],
        ["on the air", `${kib.toFixed(1)} KiB`],
        ["device radio energy", done ? `${r.energy_mj.toFixed(1)} mJ` : "…"]];
      this.parts.stats.innerHTML = items.map(([k, v]) => `<span>${PQ.esc(k)} <b>${PQ.esc(v)}</b></span>`).join("");
      this.parts["lane-time"].textContent = fmtMs(Math.min(t, this.total));
      const st = this.parts["lane-status"];
      st.className = "lane-status";
      if (done) {
        st.classList.add(r.success ? "ok" : "fail");
        st.textContent = r.success ? `Secure session in ${fmtMs(this.total)}` : "Failed: a message ran out of CoAP retries";
        return;
      }
      st.textContent = this.activity(t);
    }

    activity(t) {
      const wait = this.run.retries.find((x) => x[0] <= t && t < x[1]);
      if (wait) return `Message lost; CoAP resends it at ${fmtMs(wait[1])}`;
      const p = this.run.phases.find((x) => x.start <= t && t < x.end) || this.run.phases[0];
      if (p.kind === "cpu") return `${p.label} (${fmtMs(p.end - p.start)})`;
      const f = this.run.flights[p.flight];
      return `${f.label}: ${f.bytes.toLocaleString()} B, ${f.from === "device" ? "device to gateway" : "gateway to device"}`;
    }

    draw(t, maxTotal, speed, colors) {
      const c = this.canvas, dpr = window.devicePixelRatio || 1;
      const W = c.clientWidth, H = c.clientHeight;
      if (c.width !== Math.round(W * dpr) || c.height !== Math.round(H * dpr)) {
        c.width = Math.round(W * dpr); c.height = Math.round(H * dpr);
      }
      const g = this.ctx;
      g.setTransform(dpr, 0, 0, dpr, 0, 0);
      g.clearRect(0, 0, W, H);
      const hops = this.run.request.hops;
      const y = Math.round(H * MESH_Y);
      const nodeX = (i) => PAD + (i * (W - 2 * PAD)) / hops;
      const series = colors[this.run.suite.family];
      this.drawLinks(g, t, speed, hops, nodeX, y, colors, series);
      this.drawFrames(g, t, speed, nodeX, y, colors, series);
      this.drawNodes(g, t, hops, nodeX, y, W, colors, series);
      this.drawTimeline(g, t, maxTotal, W, H, colors, series);
    }

    visible(t, speed) {
      const travel = MIN_TRAVEL_MS * speed;
      const from = lowerBound(this.frames, t - travel - LOST_FADE_MS * speed - 50, START);
      const out = [];
      for (let i = from; i < this.frames.length && this.frames[i][START] <= t; i++) out.push(this.frames[i]);
      return out;
    }

    drawLinks(g, t, speed, hops, nodeX, y, colors, series) {
      const travel = MIN_TRAVEL_MS * speed;
      const busy = new Set(this.visible(t, speed).filter((f) => t <= f[START] + Math.max(f[END] - f[START], travel))
        .map((f) => Math.min(f[FROM], f[TO])));
      for (let i = 0; i < hops; i++) {
        g.strokeStyle = busy.has(i) ? series : colors.rule;
        g.globalAlpha = busy.has(i) ? 0.55 : 1;
        g.lineWidth = busy.has(i) ? 3 : 2;
        g.beginPath(); g.moveTo(nodeX(i), y); g.lineTo(nodeX(i + 1), y); g.stroke();
      }
      g.globalAlpha = 1;
    }

    drawFrames(g, t, speed, nodeX, y, colors, series) {
      if (t >= this.total) return;  // the session is over: nothing left on the air
      const travel = MIN_TRAVEL_MS * speed;
      for (const f of this.visible(t, speed)) {
        const span = Math.max(f[END] - f[START], travel);
        const k = (t - f[START]) / span;
        const x0 = nodeX(f[FROM]), x1 = nodeX(f[TO]);
        const lane = f[FROM] < f[TO] ? -9 : 9;  // device-to-gateway above the line, back below it
        if (k <= 1) {
          const x = x0 + (x1 - x0) * (f[OK] ? k : Math.min(k, 0.65));
          const w = 6 + (12 * f[PSDU]) / 127;
          g.globalAlpha = f[OK] ? 1 : Math.max(0.25, 1 - k);
          this.pill(g, x - w / 2, y + lane - 3.5, w, 7, f[ACK] ? null : series, series);
          g.globalAlpha = 1;
        } else if (!f[OK]) {
          const fade = 1 - (t - f[START] - span) / (LOST_FADE_MS * speed);
          if (fade > 0) this.cross(g, x0 + (x1 - x0) * 0.65, y + lane, colors.lost, fade);
        }
      }
    }

    pill(g, x, y, w, h, fill, stroke) {
      g.beginPath(); g.roundRect(x, y, w, h, h / 2);
      if (fill) { g.fillStyle = fill; g.fill(); } else { g.strokeStyle = stroke; g.lineWidth = 1.5; g.stroke(); }
    }

    cross(g, x, y, color, alpha) {
      g.globalAlpha = alpha; g.strokeStyle = color; g.lineWidth = 2;
      g.beginPath(); g.moveTo(x - 4, y - 4); g.lineTo(x + 4, y + 4); g.moveTo(x + 4, y - 4); g.lineTo(x - 4, y + 4); g.stroke();
      g.globalAlpha = 1;
    }

    drawNodes(g, t, hops, nodeX, y, W, colors, series) {
      const p = this.run.phases.find((x) => x.kind === "cpu" && x.start <= t && t < x.end);
      const busyNode = p ? (p.who === "device" ? 0 : hops) : -1;
      const short = W < 520;
      g.font = `12px ${getComputedStyle(document.body).fontFamily}`;
      g.textAlign = "center"; g.textBaseline = "top";
      for (let i = 0; i <= hops; i++) {
        const x = nodeX(i), end = i === 0 || i === hops;
        if (i === busyNode) {
          const pulse = 15 + 3 * Math.sin(performance.now() / 120);
          g.strokeStyle = series; g.lineWidth = 2;
          g.beginPath(); g.arc(x, y, pulse, 0, 2 * Math.PI); g.stroke();
        }
        g.fillStyle = colors.panel; g.strokeStyle = colors.ink; g.lineWidth = 1.5;
        g.beginPath();
        if (end) g.roundRect(x - 11, y - 8, 22, 16, 4); else g.arc(x, y, 6, 0, 2 * Math.PI);
        g.fill(); g.stroke();
        if (end) {  // antenna
          g.beginPath(); g.moveTo(x + 6, y - 8); g.lineTo(x + 6, y - 16); g.stroke();
          g.beginPath(); g.arc(x + 6, y - 17, 1.8, 0, 2 * Math.PI); g.fillStyle = colors.ink; g.fill();
        }
        const label = i === 0 ? "Device" : i === hops ? "Gateway" : short ? `R${i}` : `Relay ${i}`;
        g.fillStyle = end ? colors.ink : colors.muted;
        g.fillText(label, x, y + 20);
      }
    }

    drawTimeline(g, t, maxTotal, W, H, colors, series) {
      const x0 = PAD - 20, span = W - 2 * (PAD - 20), top = H - BAR_H - 6;
      const sx = (ms) => x0 + (span * ms) / maxTotal;
      g.fillStyle = colors.track; g.fillRect(x0, top, span, BAR_H);
      g.font = `11px ${getComputedStyle(document.body).fontFamily}`;
      g.textBaseline = "bottom"; g.textAlign = "center";
      for (const p of this.run.phases) {
        const a = sx(p.start), w = Math.max(1.5, sx(p.end) - a);
        g.fillStyle = p.kind === "cpu" ? colors.ink : series;
        g.globalAlpha = p.kind === "cpu" ? 1 : t >= p.start ? 0.95 : 0.35;
        g.fillRect(a, top, w, BAR_H);
        g.globalAlpha = 1;
        if (p.kind === "net" && w > 26) { g.fillStyle = colors.muted; g.fillText(`F${p.flight + 1}`, a + w / 2, top - 2); }
      }
      for (const r of this.run.retries) {
        g.fillStyle = colors.lost; g.globalAlpha = 0.35;
        g.fillRect(sx(r[0]), top, Math.max(1.5, sx(r[1]) - sx(r[0])), BAR_H);
        g.globalAlpha = 1;
      }
      const px = sx(Math.min(t, this.total));
      g.fillStyle = colors.ink; g.fillRect(px - 1, top - 4, 2, BAR_H + 8);
    }
  }

  PQ.Race = class {
    constructor(laneEls, onTick) {
      this.lanes = laneEls.map((el) => new Lane(el));
      this.onTick = onTick;
      this.t = 0; this.playing = false; this.speedMode = "fit";
      this.reduced = matchMedia("(prefers-reduced-motion: reduce)").matches;
      this.colors = null;
      const refresh = () => { this.colors = null; this.render(); };
      matchMedia("(prefers-color-scheme: dark)").addEventListener("change", refresh);
      this.themeObserver = new MutationObserver(refresh);
      this.themeObserver.observe(document.documentElement, { attributes: true, attributeFilter: ["data-theme"] });
      this.resizeObserver = new ResizeObserver(() => this.render());
      laneEls.forEach((el) => this.resizeObserver.observe(el));
      this.loop = this.loop.bind(this);
    }

    get maxTotal() { return Math.max(1, ...this.lanes.map((l) => l.total || 0)); }
    get speed() { return this.speedMode === "fit" ? this.maxTotal / FIT_SCREEN_MS : Number(this.speedMode); }

    load(runs) {
      this.playing = false;
      cancelAnimationFrame(this.raf);
      runs.forEach((run, i) => this.lanes[i].load(run));
      this.seek(this.reduced ? this.maxTotal : 0);
      if (!this.reduced) this.play();
    }

    palette() {
      if (!this.colors) {
        this.colors = Object.fromEntries(["classical", "pqc", "hybrid", "lost", "ink", "muted", "rule", "track", "panel"]
          .map((k) => [k, resolve(`--${k}`)]));
      }
      return this.colors;
    }

    render() {
      if (!this.lanes[0].run) return;
      const colors = this.palette();
      for (const lane of this.lanes) { lane.draw(this.t, this.maxTotal, this.speed, colors); lane.stats(this.t); }
      this.onTick(this.t, this.maxTotal, this.playing);
    }

    seek(t) { this.t = Math.max(0, Math.min(t, this.maxTotal)); this.render(); }
    setSpeed(mode) { this.speedMode = mode; this.render(); }
    pause() { this.playing = false; cancelAnimationFrame(this.raf); this.render(); }

    play() {
      if (this.t >= this.maxTotal) this.t = 0;
      if (this.playing) return;  // one animation loop at a time
      this.playing = true; this.last = performance.now();
      cancelAnimationFrame(this.raf);
      this.raf = requestAnimationFrame(this.loop);
    }

    loop(now) {
      if (!this.playing) return;
      this.t = Math.min(this.maxTotal, this.t + (now - this.last) * this.speed);
      this.last = now;
      if (this.t >= this.maxTotal) this.playing = false;
      this.render();
      if (this.playing) this.raf = requestAnimationFrame(this.loop);
    }
  };
}
