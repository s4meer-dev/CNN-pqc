/* The live race: replays two traced handshakes (from pqc_iot.live.session) frame by frame on one shared clock.
   It only draws what the Python simulator recorded; it never invents or alters a frame or a time.
   The animation always plays when asked for, because pressing Start is an explicit request to see it. */
{
  const PQ = (window.PQ = window.PQ || {});
  const SCREEN_MS = 11000;   // the slower side finishes in about this long on screen
  const TRAVEL_MS = 300;     // a packet takes at least this long to cross one link on screen
  const LOST_MS = 600;       // how long a lost packet takes to fall away on screen
  const [START, END, FROM, TO, PSDU, OK] = [0, 1, 2, 3, 4, 5];
  const STEPS = ["Sensor says hello", "Gateway sends its key and ID", "Sensor sends its proof and first reading"];
  const SIDES = [{ key: "today", label: "Today's lock", color: "--classical" },
    { key: "safe", label: "Quantum-safe lock", color: "--pqc" }];

  const css = (name) => getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  const lowerBound = (frames, value) => {
    let lo = 0, hi = frames.length;
    while (lo < hi) { const mid = (lo + hi) >> 1; if (frames[mid][START] < value) lo = mid + 1; else hi = mid; }
    return lo;
  };

  /** Size a canvas to its box at device resolution; returns a context drawing in CSS pixels. */
  PQ.fitCanvas = (canvas) => {
    const dpr = window.devicePixelRatio || 1, W = canvas.clientWidth, H = canvas.clientHeight;
    if (canvas.width !== Math.round(W * dpr) || canvas.height !== Math.round(H * dpr)) {
      canvas.width = Math.round(W * dpr);
      canvas.height = Math.round(H * dpr);
    }
    const g = canvas.getContext("2d");
    g.setTransform(dpr, 0, 0, dpr, 0, 0);
    g.clearRect(0, 0, W, H);
    return { g, W, H };
  };

  /** Largest square cell at which `count` cells fit the box when filled column by column. */
  const cellSize = (count, W, H) => {
    for (let s = Math.min(22, Math.floor(H)); s > 2; s--) {
      const rows = Math.floor(H / s);
      if (rows && Math.ceil(count / rows) * s <= W) return s;
    }
    return 2;
  };

  class Lane {
    constructor(parent, side) {
      this.side = side;
      const el = document.createElement("article");
      el.className = `lane ${side.key}`;
      el.innerHTML = `<div class="lane-title"><h3>${side.label}</h3><span class="small name"></span>
        <span class="lane-status" aria-live="polite">Ready</span></div>
        <div class="track"><canvas aria-hidden="true"></canvas></div><div class="packets"><canvas aria-hidden="true"></canvas></div>
        <div class="lane-side"><div class="timer">0 ms</div><div class="tally"><span class="count">0</span> packets
        <small class="lost">&nbsp;</small></div></div>`;
      parent.appendChild(el);
      const q = (s) => el.querySelector(s);
      this.ui = { name: q(".name"), status: q(".lane-status"), timer: q(".timer"), count: q(".count"), lost: q(".lost") };
      this.track = q(".track canvas");
      this.wall = q(".packets canvas");
      this.run = null;
    }

    load(run) {
      this.run = run;
      this.frames = run.frames;
      this.total = run.result.total_ms;
      this.lostBefore = [0];
      for (const f of this.frames) this.lostBefore.push(this.lostBefore[this.lostBefore.length - 1] + (f[OK] ? 0 : 1));
      this.ui.name.textContent = run.suite.name;
    }

    reset() {
      this.run = null;
      this.ui.name.textContent = "";
      this.ui.status.textContent = "Ready";
      this.ui.status.className = "lane-status";
      this.ui.timer.textContent = "0 ms";
      this.ui.count.textContent = "0";
      this.ui.lost.textContent = " ";
    }

    status(t) {
      const r = this.run.result;
      if (t >= this.total) return r.success ? ["ok", "✓ Secure channel open"] : ["fail", "Gave up: too many packets lost"];
      if (this.run.retries.some((x) => x[0] <= t && t < x[1])) return ["warn", "A message got lost. Waiting, then sending it again"];
      const p = this.run.phases.find((x) => x.start <= t && t < x.end) || this.run.phases[0];
      if (p.kind === "cpu") return ["", `${p.who === "device" ? "Sensor" : "Gateway"} is doing the maths`];
      return ["", `Step ${p.flight + 1} of 3: ${STEPS[p.flight]}`];
    }

    text(t) {
      const n = lowerBound(this.frames, t);
      const [kind, words] = this.status(t);
      if (this.ui.status.textContent !== words) this.ui.status.textContent = words;
      this.ui.status.className = `lane-status ${kind}`;
      this.ui.timer.textContent = PQ.fmtMs(Math.min(t, this.total));
      this.ui.count.textContent = n.toLocaleString();
      const lost = this.lostBefore[n];
      this.ui.lost.textContent = lost ? `${lost.toLocaleString()} lost and resent` : "none lost";
    }

    drawWall(t, cell) {
      const { g, H } = PQ.fitCanvas(this.wall);
      if (!this.run) return;
      const rows = Math.max(1, Math.floor(H / cell)), gap = cell > 5 ? Math.max(1, Math.round(cell * 0.18)) : 0.5;
      const n = lowerBound(this.frames, t), ok = css(this.side.color), bad = css("--lost");
      for (let i = 0; i < n; i++) {
        g.fillStyle = this.frames[i][OK] ? ok : bad;
        g.fillRect(Math.floor(i / rows) * cell, (i % rows) * cell, cell - gap, cell - gap);
      }
    }

    drawTrack(t, speed, hops) {
      const { g, W, H } = PQ.fitCanvas(this.track);
      const unit = parseFloat(getComputedStyle(document.documentElement).fontSize);
      const pad = 2.6 * unit, y = H * 0.44;
      const x = (i) => pad + (i * (W - 2 * pad)) / hops;
      g.strokeStyle = css("--rule");
      g.lineWidth = 2;
      g.beginPath(); g.moveTo(x(0), y); g.lineTo(x(hops), y); g.stroke();
      if (this.run && t < this.total) this.drawFlying(g, t, speed, x, y, unit);
      this.drawNodes(g, t, hops, x, y, unit);
    }

    drawFlying(g, t, speed, x, y, unit) {
      const travel = TRAVEL_MS * speed, color = css(this.side.color), bad = css("--lost");
      const first = lowerBound(this.frames, t - travel - LOST_MS * speed);
      for (let i = first; i < this.frames.length && this.frames[i][START] <= t; i++) {
        const f = this.frames[i];
        const span = Math.max(f[END] - f[START], travel);
        const k = (t - f[START]) / span;
        const forward = f[FROM] < f[TO];
        const size = unit * (0.35 + (0.55 * f[PSDU]) / 127);
        const lane = forward ? -unit * 0.75 : unit * 0.75;
        const px = x(f[FROM]) + (x(f[TO]) - x(f[FROM])) * (f[OK] ? Math.min(k, 1) : Math.min(k, 0.6));
        if (f[OK] && k <= 1) {
          g.fillStyle = color;
          g.fillRect(px - size / 2, y + lane - size / 2, size, size);
        } else if (!f[OK]) {
          const fall = Math.max(0, (t - f[START] - 0.6 * span) / (LOST_MS * speed));
          if (fall >= 1) continue;
          g.globalAlpha = 1 - fall;
          g.fillStyle = bad;
          g.fillRect(px - size / 2, y + lane - size / 2 + fall * unit * 1.6, size, size);
          g.globalAlpha = 1;
        }
      }
    }

    drawNodes(g, t, hops, x, y, unit) {
      const ink = css("--ink"), bg = css("--bg"), color = css(this.side.color);
      const busy = this.run && this.run.phases.find((p) => p.kind === "cpu" && p.start <= t && t < p.end);
      g.textAlign = "center";
      g.textBaseline = "top";
      g.font = `600 ${0.8 * unit}px ${getComputedStyle(document.body).fontFamily}`;
      for (let i = 0; i <= hops; i++) {
        const end = i === 0 || i === hops, w = end ? 2.1 * unit : 0.8 * unit, h = end ? 1.9 * unit : 0.8 * unit;
        if (busy && i === (busy.who === "device" ? 0 : hops)) {
          g.strokeStyle = color;
          g.lineWidth = 3;
          g.beginPath(); g.arc(x(i), y, 1.65 * unit + 0.15 * unit * Math.sin(performance.now() / 110), 0, 2 * Math.PI); g.stroke();
        }
        g.fillStyle = end ? ink : bg;
        g.strokeStyle = ink;
        g.lineWidth = 2;
        g.beginPath(); g.roundRect(x(i) - w / 2, y - h / 2, w, h, end ? 0.3 * unit : w / 2); g.fill(); g.stroke();
        if (end) this.drawGlyph(g, x(i), y, unit, i === 0, bg);
        g.fillStyle = end ? ink : css("--muted");
        if (end || hops <= 3) g.fillText(i === 0 ? "Sensor" : i === hops ? "Gateway" : "Relay", x(i), y + 1.35 * unit);
      }
    }

    /** A thermometer on the sensor, radio waves on the gateway. */
    drawGlyph(g, cx, cy, unit, sensor, color) {
      g.strokeStyle = color;
      g.lineWidth = Math.max(1.5, 0.14 * unit);
      g.lineCap = "round";
      g.beginPath();
      if (sensor) {
        g.moveTo(cx, cy - 0.5 * unit); g.lineTo(cx, cy + 0.2 * unit);
        g.stroke();
        g.beginPath(); g.arc(cx, cy + 0.38 * unit, 0.2 * unit, 0, 2 * Math.PI); g.stroke();
      } else {
        for (const r of [0.25, 0.55]) {
          g.beginPath(); g.arc(cx, cy + 0.32 * unit, r * unit, 1.2 * Math.PI, 1.8 * Math.PI); g.stroke();
        }
        g.beginPath(); g.arc(cx, cy + 0.34 * unit, 0.04 * unit, 0, 2 * Math.PI); g.stroke();
      }
    }
  }

  /** Verdict sentence for two finished runs; every number comes from the runs themselves. */
  const verdictFor = (today, safe) => {
    const a = today.result, b = safe.result;
    if (!a.success || !b.success) {
      const who = !a.success && !b.success ? "Both locks" : !b.success ? "The quantum-safe lock" : "Today's lock";
      return `<b>${who} gave up</b>: too many packets were lost. Try a clearer signal or a shorter distance.`;
    }
    const ratio = b.total_ms / a.total_ms;
    if (ratio < 1) {
      return "This time <b>today's lock was slower</b>: it lost a whole message and had to wait to send it again. Press Run again to see the usual picture.";
    }
    const times = (v) => `${v >= 10 ? v.toFixed(0) : v.toFixed(1)}×`;
    return `Quantum-safe took <b class="c-safe">${times(ratio)} longer</b> (${PQ.fmtMs(b.total_ms)} against ${PQ.fmtMs(a.total_ms)}) and needed <b class="c-safe">${times(b.frames / a.frames)} more radio packets</b>. In return, it is built to resist a quantum computer.`;
  };

  PQ.createRace = (data, api) => {
    const $ = (id) => document.getElementById(id);
    const lanes = SIDES.map((side) => new Lane($("lanes"), side));
    const choice = { level: 0, distance: Math.min(1, data.distances.length - 1), signal: Math.min(1, data.signals.length - 1) };
    let runs = null, t = 0, playing = false, loading = false, failed = false, raf = 0, last = 0, token = 0;

    const maxTotal = () => Math.max(1, ...lanes.map((l) => (l.run ? l.total : 0)));
    const speed = () => maxTotal() / SCREEN_MS;
    const hops = () => data.distances[choice.distance].hops;

    function render() {
      const box = lanes[0].wall;
      const count = runs ? Math.max(...runs.map((r) => r.result.frames)) : 1;
      const cell = cellSize(count, box.clientWidth, box.clientHeight);
      for (const lane of lanes) {
        lane.drawTrack(t, speed(), runs ? lane.run.request.hops : hops());
        lane.drawWall(t, cell);
        if (lane.run) lane.text(t);
      }
    }

    function controls() {
      $("go").disabled = loading;
      $("go").textContent = loading ? "Making keys…" : runs ? "Run again" : "Start race";
      $("player").hidden = !runs;
      $("pause").textContent = playing ? "Pause" : t >= maxTotal() ? "Replay" : "Resume";
      const s = speed();
      $("slow").textContent = s < 0.9 ? `Shown ${(1 / s).toFixed(1)}× slower than real life`
        : s > 1.1 ? `Shown ${s.toFixed(1)}× faster than real life` : "Shown at real speed";
    }

    function finish() {
      playing = false;
      $("race-verdict").innerHTML = verdictFor(...runs);
      controls();
    }

    function step(now) {
      if (!playing) return;
      t = Math.min(maxTotal(), t + Math.max(0, now - last) * speed());
      last = now;
      render();
      if (t >= maxTotal()) finish(); else raf = requestAnimationFrame(step);
    }

    function play() {
      cancelAnimationFrame(raf);
      if (t >= maxTotal()) t = 0;
      playing = true;
      last = performance.now();
      controls();
      raf = requestAnimationFrame(step);
    }

    function pause() {
      playing = false;
      cancelAnimationFrame(raf);
      controls();
      render();
    }

    async function start() {
      const mine = ++token;
      const level = data.levels[choice.level];
      const net = { hops: hops(), loss: data.signals[choice.signal].loss, seed: 1 + Math.floor(Math.random() * 1e6) };
      if (playing) pause();
      loading = true;
      failed = false;
      controls();
      try {
        const next = await Promise.all([level.today, level.safe].map((s) => api.run(s, net)));
        if (mine !== token) return;  // a newer choice was made while waiting
        runs = next;
        runs.forEach((run, i) => lanes[i].load(run));
        t = 0;
        loading = false;
        $("race-verdict").textContent = data.live
          ? "Both locks just made real keys on this computer. Watch the two walls of packets grow."
          : "A recorded run of both locks. Watch the two walls of packets grow.";
        play();
      } catch (e) {
        if (mine !== token) return;
        loading = false;
        failed = true;
        runs = null;
        lanes.forEach((lane) => lane.reset());
        t = 0;
        $("race-verdict").textContent = `Could not run the race: ${e.message}. Check that the live server is still running (start_demo.bat).`;
        controls();
        render();
      }
    }

    const pick = (id, key, names) => PQ.segmented($(id), names, choice[key], (i) => {
      choice[key] = i;
      if (runs || loading) start(); else render();  // after the first race, every change replays at once
    });
    pick("r-level", "level", data.levels.map((l) => ({ 1: "Standard", 3: "Strong", 5: "Maximum" })[l.level]));
    pick("r-distance", "distance", data.distances.map((d) => d.name));
    pick("r-signal", "signal", data.signals.map((s) => s.name));
    $("go").addEventListener("click", start);
    $("pause").addEventListener("click", () => (playing ? pause() : play()));
    new ResizeObserver(() => render()).observe($("lanes"));
    controls();

    return {
      enter: render,
      leave() { failed = false; if (playing) pause(); },
      /** "Next" first starts the race, then jumps to the result, then lets the presentation move on. */
      advance() {
        if (loading) return true;
        if (failed) return false;  // never trap the presenter on a step that cannot run
        if (!runs) { start(); return true; }
        if (t < maxTotal()) { cancelAnimationFrame(raf); t = maxTotal(); render(); finish(); return true; }
        return false;
      },
    };
  };
}
