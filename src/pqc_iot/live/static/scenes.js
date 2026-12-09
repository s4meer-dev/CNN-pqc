/* The other steps of the presentation. Every number shown here comes from the study's results or from a
   key-making request; nothing is typed in by hand. Each scene may offer enter(), leave() and advance()
   (return true to use up a "next" press). */
{
  const PQ = (window.PQ = window.PQ || {});
  const { esc } = PQ;
  const $ = (id) => document.getElementById(id);
  const calm = () => matchMedia("(prefers-reduced-motion: reduce)").matches;
  const times = (v) => `${v >= 10 ? v.toFixed(0) : v.toFixed(1)}×`;
  const bytes = (b) => Math.round(b).toLocaleString();

  /** A row of choice buttons; calls onPick(index) when the choice changes. */
  PQ.segmented = (el, names, selected, onPick) => {
    el.innerHTML = names.map((n, i) => `<button type="button" aria-pressed="${i === selected}">${esc(n)}</button>`).join("");
    [...el.children].forEach((button, i) => button.addEventListener("click", () => {
      if (button.getAttribute("aria-pressed") === "true") return;
      [...el.children].forEach((b) => b.setAttribute("aria-pressed", String(b === button)));
      onPick(i);
    }));
  };

  /** The headline comparison: study rows for today's lock and the quantum-safe one at the same strength. */
  const headline = (data) => {
    const payload = Math.min(...data.connection.map((r) => r.payload_bytes));
    const [today, safe] = data.pair.map((suite) => ({
      conn: data.connection.find((r) => r.suite === suite && r.payload_bytes === payload && r.profile === data.focus_profile),
      shake: data.handshake.find((r) => r.suite === suite && r.payload_bytes === payload),
    }));
    return today.conn && safe.conn && today.shake && safe.shake ? { today, safe } : null;
  };

  /** The quantum-safe suite's compute time on the mid-range microcontroller tier (published pqm4 figures). */
  const smallChip = (data) => {
    for (const rec of data.recommendations.filter((r) => r.clock_mhz != null)) {
      const row = data.guide.find((g) => g.tier === rec.tier && g.suite === data.pair[1] && g.verdict === "fits");
      if (row && row.device_compute_s != null) return { mhz: rec.clock_mhz, ms: row.device_compute_s * 1000 };
    }
    return null;
  };

  /* ---------- cover: a thin stream and a thick stream, previewing the whole story ---------- */
  function cover() {
    const canvas = $("cover-canvas");
    let raf = 0;
    const draw = (now) => {
      const { g, W, H } = PQ.fitCanvas(canvas);
      const unit = parseFloat(getComputedStyle(document.documentElement).fontSize);
      const x0 = W * 0.04 + 3 * unit, x1 = W * 0.96 - 3 * unit, size = 0.8 * unit;
      const stream = (y, every, rows, color) => {
        g.fillStyle = color;
        for (let k = 0; k * every < x1 - x0; k++) {
          const x = x0 + ((k * every + now * 0.09) % (x1 - x0));
          for (let r = 0; r < rows; r++) g.fillRect(x, y + (r - rows / 2) * (size * 1.35), size, size);
        }
      };
      stream(H * 0.24, 9 * unit, 1, "#ffffff");
      stream(H * 0.66, 1.35 * unit, 4, "#ff4b14");
      for (const [x, label] of [[x0 - 3 * unit, "Sensor"], [x1, "Gateway"]]) {
        g.fillStyle = "#ffffff";
        g.beginPath(); g.roundRect(x, H * 0.12, 3 * unit, H * 0.68, 0.4 * unit); g.fill();
        g.font = `700 ${unit}px ${getComputedStyle(document.body).fontFamily}`;
        g.textAlign = "center";
        g.textBaseline = "top";
        g.fillText(label, x + 1.5 * unit, H * 0.84);
      }
      if (!calm()) raf = requestAnimationFrame(draw);
    };
    return {
      enter() { cancelAnimationFrame(raf); raf = requestAnimationFrame(draw); },
      leave() { cancelAnimationFrame(raf); },
    };
  }

  /* ---------- real keys, drawn byte for byte at one shared type size ---------- */
  function keys(data, api) {
    const REVEAL_MS = 1100;
    let made = null, level = 0, busy = false, failed = false, raf = 0, shown = 1, token = 0;
    const sides = ["today", "safe"];
    const hex = (side) => made[side].public_key_hex + made[side].signature_hex;

    function drawWalls() {
      const boxes = sides.map((s) => $(`k-${s}`));
      const drawn = sides.map((s) => PQ.fitCanvas($(`k-${s}`)));
      if (!made) return;
      const most = Math.max(...sides.map((s) => hex(s).length));
      const { W, H } = drawn[1];
      let size = 16, cols = 1, line = 1;
      for (; size > 3; size -= 0.25) {
        drawn[1].g.font = `${size}px "Cascadia Mono", Consolas, monospace`;
        cols = Math.max(1, Math.floor(W / drawn[1].g.measureText("0").width));
        line = size * 1.18;
        if (Math.ceil(most / cols) * line <= H) break;
      }
      drawn.forEach(({ g }, i) => {
        const text = hex(sides[i]).slice(0, Math.round(hex(sides[i]).length * shown));
        g.font = `${size}px "Cascadia Mono", Consolas, monospace`;
        g.textBaseline = "top";
        g.fillStyle = getComputedStyle(boxes[i].closest(".key")).borderTopColor;
        for (let at = 0, row = 0; at < text.length; at += cols, row++) g.fillText(text.slice(at, at + cols), 0, row * line);
      });
    }

    function words() {
      const total = (s) => made[s].public_key_bytes + made[s].signature_bytes;
      for (const s of sides) {
        $(`k-${s}-name`).textContent = made[s].suite;
        $(`k-${s}-bytes`).textContent = bytes(total(s) * shown);
        $(`k-${s}-time`).textContent = `${data.live ? "Just made on this computer" : "Recorded on the study computer"}: key in ${PQ.fmtMs(made[s].keygen_ms)}, signature in ${PQ.fmtMs(made[s].sign_ms)}`;
      }
      const slowest = Math.max(...sides.map((s) => made[s].keygen_ms + made[s].sign_ms));
      $("key-verdict").innerHTML = shown < 1 ? "Making keys…"
        : `<b class="c-safe">${times(total("safe") / total("today"))} more bytes</b> to send.${slowest < 100 ? " Both are made faster than you can blink, so the difference you feel is the size." : ""}`;
    }

    function reveal() {
      cancelAnimationFrame(raf);
      const from = performance.now();
      const tick = (now) => {
        shown = calm() ? 1 : Math.min(1, (now - from) / REVEAL_MS);
        drawWalls();
        words();
        if (shown < 1) raf = requestAnimationFrame(tick);
      };
      tick(from);
    }

    async function make() {
      const mine = ++token;
      busy = true;
      failed = false;
      $("make").disabled = true;
      try {
        const next = await api.keys(data.levels[level].level);
        if (mine !== token) return;
        made = next;
        $("make").textContent = data.live ? "Make new keys" : "Show again";
        reveal();
      } catch (e) {
        if (mine !== token) return;
        failed = true;
        $("key-verdict").textContent = `Could not make keys: ${e.message}. Check that the live server is still running (start_demo.bat).`;
      } finally {
        if (mine === token) { busy = false; $("make").disabled = false; }
      }
    }

    PQ.segmented($("key-level"), data.levels.map((l) => ({ 1: "Standard", 3: "Strong", 5: "Maximum" })[l.level]), 0,
      (i) => { level = i; make(); });
    $("make").addEventListener("click", make);
    new ResizeObserver(drawWalls).observe($("k-safe"));
    return {
      enter: drawWalls,
      leave() { failed = false; },
      advance() {
        if (busy) return true;
        if (failed) return false;
        if (!made) { make(); return true; }
        return false;
      },
    };
  }

  /* ---------- why it is slower ---------- */
  function why(data) {
    const h = headline(data);
    const draw = () => {
      if (!h) { $("why-rows").textContent = "These results do not include the headline comparison."; return; }
      const max = Math.max(h.today.conn.connection_median_ms, h.safe.conn.connection_median_ms);
      const row = (side, cls, title, sub) => {
        const c = h[side].conn;
        return `<div class="why-row ${cls}"><h3>${esc(title)}<small>${esc(sub)}, ${bytes(h[side].shake.total_bytes)} bytes</small></h3>
          <div class="why-bar"><i style="--w:${((72 * c.connection_median_ms) / max).toFixed(2)}%"></i><b class="c-${cls}">${esc(PQ.fmtMs(c.connection_median_ms))}</b></div>
          <p class="why-split"><span>Maths: <b>${esc(PQ.fmtMs(c.compute_median_ms))}</b></span><span>Radio: <b>${esc(PQ.fmtMs(c.network_median_ms))}</b></span><span><b>${bytes(c.frames_median)}</b> radio packets</span></p></div>`;
      };
      $("why-rows").innerHTML = row("today", "today", "Today's lock", "Elliptic curves") + row("safe", "safe", "Quantum-safe lock", "ML-KEM and ML-DSA");
      const c = h.safe.conn;
      $("why-lead").textContent = `Where the time goes in one secure connection (${c.hops} radio hops, ${Math.round(c.frame_loss * 100)}% of packets lost). Medians: maths measured on the study computer, radio from our network simulator.`;
      const maths = Math.max(1, Math.round(Math.max(h.today.conn.compute_median_ms, c.compute_median_ms)));
      const chip = smallChip(data);
      $("why-verdict").innerHTML = `The maths takes <b>about ${maths} ms</b> either way. But <b class="c-safe">${times(h.safe.shake.total_bytes / h.today.shake.total_bytes)} more data</b> has to squeeze through a radio that carries at most 127 bytes in one packet.${chip ? ` Even on a small ${chip.mhz} MHz chip, the quantum-safe maths is only <b>${esc(PQ.fmtMs(chip.ms))}</b>.` : ""}`;
    };
    return { enter: draw };
  }

  /* ---------- bad signal ---------- */
  function signal(data) {
    const STEP_MS = 1100;
    const rows = data.pair.map((suite) => data.loss_sweep.filter((r) => r.suite === suite).sort((a, b) => a.frame_loss - b.frame_loss));
    const slider = $("loss");
    let timer = 0, played = false;
    if (rows.some((r) => !r.length)) {
      $("loss-cols").textContent = "These results do not include a loss sweep.";
      return {};
    }
    const max = Math.max(...rows.flat().map((r) => r.connection_median_ms || 0));
    slider.max = String(rows[0].length - 1);
    $("loss-cols").innerHTML = [["today", "Today's lock"], ["safe", "Quantum-safe lock"]].map(([cls, title]) =>
      `<article class="loss-col ${cls}"><h3>${title}</h3><div class="well"><i></i></div><p><b class="c-${cls}">–</b><span></span></p></article>`).join("");
    $("loss-note").textContent = `Typical (median) time to connect across ${rows[0][0].hops} radio hops, from the study's simulated trials.`;

    const show = () => {
      const at = Number(slider.value);
      $("loss-value").textContent = `${Math.round(rows[0][at].frame_loss * 100)}%`;
      [...$("loss-cols").children].forEach((col, i) => {
        const r = rows[i][at];
        col.querySelector("i").style.setProperty("--h", `${((100 * (r.connection_median_ms || 0)) / max).toFixed(2)}%`);
        col.querySelector("b").textContent = r.connection_median_ms == null ? "never" : PQ.fmtMs(r.connection_median_ms);
        const done = Math.floor(r.success_rate * 1000) / 10;
        col.querySelector("p span").textContent = `to connect; ${done}% of attempts succeeded`;
      });
    };
    const stop = () => { clearInterval(timer); timer = 0; $("sweep").textContent = "Play it"; };
    const sweep = () => {
      stop();
      played = true;
      slider.value = "0";
      show();
      $("sweep").textContent = "Stop";
      timer = setInterval(() => {
        slider.value = String(Number(slider.value) + 1);
        show();
        if (slider.value === slider.max) stop();
      }, STEP_MS);
    };
    slider.addEventListener("input", () => { stop(); played = true; show(); });
    slider.addEventListener("pointerup", () => slider.blur());  // so a clicker moves the slides again
    $("sweep").addEventListener("click", () => (timer ? stop() : sweep()));
    show();
    return {
      leave: stop,
      advance() {
        if (timer) { stop(); slider.value = slider.max; show(); return true; }
        if (!played) { sweep(); return true; }
        return false;
      },
    };
  }

  /* ---------- which devices ---------- */
  const ART = [
    '<path d="M60 88V56"/><path d="M60 66c-16 2-26-8-28-20 14-2 26 6 28 20zM60 58c2-16 14-22 28-22 0 14-12 24-28 22z"/><rect x="42" y="12" width="36" height="22" rx="4"/><path d="M52 23h16M24 88h72"/>',
    '<rect x="34" y="26" width="52" height="46" rx="14"/><path d="M44 26l5-18h22l5 18M44 72l5 18h22l5-18"/><path d="M60 38v12l9 6"/>',
    '<rect x="14" y="48" width="92" height="34" rx="6"/><path d="M28 65h.1M42 65h.1M56 65h34M34 48L24 14M86 48l10-34"/><path d="M47 30a18 18 0 0 1 26 0M53 38a10 10 0 0 1 14 0"/>',
  ];
  const DEVICE_NAMES = ["Tiny sensor", "Smart lock or wearable", "Hub or smart camera"];

  /** One plain-language verdict per device tier of the study's guide. */
  const deviceVerdicts = (data) => data.recommendations.map((rec) => {
    const rows = data.guide.filter((g) => g.tier === rec.tier);
    const full = rows.some((g) => g.verdict === "fits" && g.family !== "classical");
    const chosen = rows.find((g) => g.suite === rec.recommendation);
    const memory = rec.ram_kib >= 1e6 ? "Gigabytes of memory" : `${bytes(rec.ram_kib)} KB of memory`;
    if (!full) {
      return { rec, memory, full, big: "Only partly", cls: "partly",
        text: "It can share a quantum-safe key, but a full quantum-safe handshake does not fit its memory. It needs a pre-shared secret or help from the gateway." };
    }
    const big = rec.clock_mhz == null ? "Yes, easily" : "Yes";
    const time = chosen && chosen.handshake_s != null ? PQ.fmtMs(chosen.handshake_s * 1000) : null;
    const text = !time ? "" : rec.clock_mhz == null ? `The whole handshake computes in ${time}.` : `Connects in about ${time} over the radio.`;
    return { rec, memory, full, big, cls: "yes", text };
  });

  function devices(data) {
    $("device-cols").innerHTML = deviceVerdicts(data).map((d, i) =>
      `<article class="device"><svg viewBox="0 0 120 96" aria-hidden="true"><g class="ln">${ART[i] || ""}</g></svg>
        <h3>${esc(DEVICE_NAMES[i] || d.rec.tier)}<small>${esc(d.memory)}</small></h3>
        <p class="verdict-big ${d.cls}">${esc(d.big)}</p><p>${esc(d.text)}</p><p class="use">Use: ${esc(d.rec.recommendation)}</p></article>`).join("");
    return {};
  }

  /* ---------- our answer ---------- */
  function answer(data) {
    const h = headline(data), verdicts = deviceVerdicts(data);
    const points = [];
    if (h) {
      const a = h.today.conn, b = h.safe.conn;
      points.push([`${Math.max(1, Math.round(b.compute_median_ms))} ms`, "or so of maths per connection on the study computer, much like today's lock. The sums are not what slows it."]);
      points.push([times(b.connection_median_ms / a.connection_median_ms),
        `longer to connect on a low-power radio, using ${times(b.energy_median_mj / a.energy_median_mj)} the radio energy.`]);
    }
    points.push([`${verdicts.filter((v) => v.full).length} of ${verdicts.length}`,
      "device classes can run a full quantum-safe handshake today. The tiniest need help."]);
    $("points").innerHTML = points.map(([big, text]) => `<li><b>${esc(big)}</b>${esc(text)}</li>`).join("");
    return {};
  }

  PQ.scenes = { cover, keys, why, signal, devices, answer };
}
