/* The "all results" page: load the study's results and draw every section from the data. */
{
  const PQ = window.PQ;
  const { esc, fam, fmtMs } = PQ;
  const $ = (id) => document.getElementById(id);
  const TIERS = { "legacy-112": "Legacy, about 112-bit", "L1-128": "Level 1, about 128-bit",
    "L3-192": "Level 3, about 192-bit", "L5-256": "Level 5, about 256-bit" };
  const STEP_NAMES = { kem_keygen: "Make key-share key pair", sign: "Sign the handshake", verify_cert: "Check certificate",
    verify: "Verify peer signature", kem_encaps: "Encapsulate (key share)", kem_decaps: "Decapsulate (key share)",
    kdf_aead: "Session key and AES-GCM" };
  const PART_TONES = { signature: 92, certificate: 68, "key-share public key": 44, "key-share ciphertext": 44 };
  const state = { data: null, runs: [], obs: [] };

  const fmtBytes = (b) => `${Math.round(b).toLocaleString()} B`;
  const fmtSec = (ms) => (ms == null ? "no data" : fmtMs(ms));
  const profileLabel = (r) => (r.ideal ? "Ideal link (compute only)"
    : `802.15.4 mesh, ${r.hops} hop${r.hops > 1 ? "s" : ""}, ${Math.round(r.frame_loss * 100)}% loss`);
  const tone = (part) => `color-mix(in srgb, var(--ink) ${PART_TONES[part] ?? 18}%, var(--track))`;

  async function getJson(url) {
    const res = await fetch(url, { cache: "no-store" });
    const body = await res.json().catch(() => ({}));
    if (!res.ok) throw new Error(body.error || `${url}: HTTP ${res.status}`);
    return body;
  }

  async function load() {
    try {
      state.data = await getJson("api/results");
    } catch {
      try {
        state.data = await getJson("results.json");
      } catch {
        $("source").textContent = "Could not load the results. Start the page with: python -m pqc_iot live";
        return;
      }
    }
    setup();
  }

  function setup() {
    const env = state.data.env;
    $("source").textContent = `Measured ${env.timestamp_utc.slice(0, 10)} on ${env.cpu}, post-quantum backend ${env.pqc_backend}`;
    $("env").textContent = `${env.os}; Python ${env.python}; ${env.openssl}` +
      `${env.liboqs ? `; liboqs ${env.liboqs}` : ""}; full study run ${env.runtime_seconds} s.`;
    keyFigures();
    sizes();
    compute();
    connection();
    lossSweep();
    tiers();
    loadMessages();
  }

  /** One run of each side of the headline pair, to show what the three messages carry. */
  async function loadMessages() {
    const pair = state.data.pair;
    try {
      state.runs = state.data.live
        ? await Promise.all(pair.map((s) => getJson(`api/run?${new URLSearchParams({ suite: s })}`)))
        : await getJson("presets.json").then((all) => pair.map((s) => all.find((p) => p.suite.name === s)));
      inside();
    } catch (e) {
      $("inside").textContent = `Could not load the message breakdown: ${e.message}`;
    }
  }

  function keyFigures() {
    const d = state.data;
    const payload = Math.min(...d.handshake.map((r) => r.payload_bytes));
    const hs = (s) => d.handshake.find((r) => r.suite === s && r.payload_bytes === payload);
    const conn = (s) => d.connection.find((r) => r.suite === s && r.payload_bytes === payload && r.profile === d.focus_profile);
    const opUs = (alg) => d.micro.filter((r) => r.algorithm === alg && r.job === "kem" && ["encaps", "decaps"].includes(r.operation))
      .reduce((a, r) => a + r.us_median, 0);
    const [ecc, pqc] = d.pair;
    const figs = [];
    if (hs(ecc) && hs(pqc)) {
      $("h-ratio").textContent = `${(hs(pqc).total_bytes / hs(ecc).total_bytes).toFixed(0)}× `;
      figs.push([fmtBytes(hs(pqc).total_bytes), `vs ${fmtBytes(hs(ecc).total_bytes)}`, "sent per handshake, post-quantum vs elliptic curve"]);
    }
    const cp = conn(pqc), ce = conn(ecc);
    if (cp && ce && [cp, ce].every((r) => r.connection_median_ms != null && r.energy_median_mj != null)) {
      figs.push([fmtSec(cp.connection_median_ms), `vs ${fmtSec(ce.connection_median_ms)}`, `to a secure session on an ${profileLabel(cp)}`]);
      figs.push([`${cp.energy_median_mj.toFixed(1)} mJ`, `vs ${ce.energy_median_mj.toFixed(1)}`, "device radio energy for that session"]);
    }
    const k = opUs("ML-KEM-512"), e = opUs("ECDH-P256");
    if (k && e) {
      const faster = k < e;
      figs.push([`${(faster ? e / k : k / e).toFixed(1)}×`, faster ? "faster" : "slower",
        "ML-KEM-512 key sharing vs ECDH P-256, computed on this machine"]);
    }
    $("figs").innerHTML = figs.map(([big, small, label]) =>
      `<div class="fig-k"><b>${esc(big)} <small>${esc(small)}</small></b><span>${esc(label)}</span></div>`).join("");
  }

  const byTier = (rows) => Object.keys(TIERS).flatMap((t) => {
    const group = rows.filter((r) => r.security_tier === t);
    return group.length ? [{ group: TIERS[t] }, ...group] : [];
  });

  function sizes() {
    const s = state.data.sizes;
    PQ.barRows($("kem-sizes"), byTier(s.filter((r) => r.job === "kem").map((r) => ({ ...r, label: r.algorithm,
      value: r.public_key_bytes + r.ciphertext_bytes,
      title: `${r.algorithm}: public key ${fmtBytes(r.public_key_bytes)} + ciphertext ${fmtBytes(r.ciphertext_bytes)}` }))), fmtBytes);
    PQ.barRows($("sig-sizes"), byTier(s.filter((r) => r.job === "sig").map((r) => ({ ...r, label: r.algorithm,
      value: r.signature_bytes, title: `${r.algorithm}: signature ${fmtBytes(r.signature_bytes)}, public key ${fmtBytes(r.public_key_bytes)}` }))), fmtBytes);
  }

  function compute() {
    const m = state.data.micro;
    $("cpu-note").textContent = `Median of repeated runs on ${state.data.env.cpu}, log scale; shorter is faster.`;
    PQ.opsGrid($("ops-kem"), m.filter((r) => r.job === "kem"), ["keygen", "encaps", "decaps"]);
    PQ.opsGrid($("ops-sig"), m.filter((r) => r.job === "sig"), ["keygen", "sign", "verify"]);
  }

  function connection() {
    const d = state.data;
    const rows = d.connection.filter((r) => r.payload_bytes === Math.min(...d.connection.map((x) => x.payload_bytes)));
    const profiles = [...new Map(rows.map((r) => [r.profile, r])).values()];
    const show = (profile) => {
      [...$("profile-tabs").children].forEach((b) => b.setAttribute("aria-selected", String(b.dataset.p === profile)));
      PQ.barRows($("conn"), d.suites.map((s) => rows.find((r) => r.suite === s && r.profile === profile)).filter(Boolean)
        .map((r) => ({ label: r.suite, family: r.family, value: r.connection_median_ms,
          title: `${r.suite}: median ${fmtSec(r.connection_median_ms)}, 95th percentile ${fmtSec(r.connection_p95_ms)}, ` +
            `${Math.round(r.success_rate * 100)}% completed, ${r.frames_median} radio frames` })), fmtSec);
    };
    $("profile-tabs").innerHTML = profiles.map((r) =>
      `<button class="tab" type="button" role="tab" data-p="${esc(r.profile)}">${esc(profileLabel(r))}</button>`).join("");
    $("profile-tabs").addEventListener("click", (e) => { const b = e.target.closest("button"); if (b) show(b.dataset.p); });
    show(d.focus_profile);
  }

  function niceTicks(max, n = 5) {
    max = Math.max(max, 1e-9);
    const step = 10 ** Math.floor(Math.log10(max / n)) * [1, 2, 5, 10].find((k) => (10 ** Math.floor(Math.log10(max / n)) * k * n) >= max);
    return Array.from({ length: Math.floor(max / step) + 1 }, (_, i) => +(i * step).toFixed(6));
  }

  function lossSweep() {
    const rows = state.data.loss_sweep;
    if (!rows.length) return;
    const suites = [...new Set(rows.map((r) => r.suite))];
    const series = (key, scale) => suites.map((s) => {
      const pts = rows.filter((r) => r.suite === s).sort((a, b) => a.frame_loss - b.frame_loss);
      return { name: s, short: s, family: pts[0].family,
        points: pts.map((r) => [Math.round(r.frame_loss * 100), r[key] == null ? null : r[key] * scale]) };
    });
    $("loss-note").textContent = `${rows[0].hops}-hop 802.15.4 mesh, 64-byte reading. Each frame on each hop is lost with this probability; one lost fragment means CoAP resends the whole message.`;
    const xs = [...new Set(rows.map((r) => Math.round(r.frame_loss * 100)))];
    const time = series("connection_median_ms", 1 / 1000);
    const tMax = Math.max(...time.flatMap((s) => s.points.map((p) => p[1] ?? 0)));
    const yTicks = niceTicks(tMax * 1.05);
    state.obs.push(PQ.lineChart($("loss-time"), time, { label: "Median connection time against frame loss",
      xTicks: xs, xFmt: (v) => `${v}%`, xLabel: "frame loss per hop", yTicks, yMax: yTicks[yTicks.length - 1],
      yFmt: (v, tip) => (tip ? `${v.toFixed(2)} s` : `${v} s`) }));
    const done = series("success_rate", 100);
    const low = Math.min(...done.flatMap((s) => s.points.map((p) => p[1] ?? 100)));
    const yMin = Math.max(0, Math.min(90, Math.floor(low / 5) * 5 - 5));
    const dTicks = niceTicks(100 - yMin, 4).map((v) => v + yMin);
    $("done-title").textContent = `Handshakes completed (axis starts at ${yMin}%)`;
    state.obs.push(PQ.lineChart($("loss-done"), done, { label: "Share of handshakes completed against frame loss",
      xTicks: xs, xFmt: (v) => `${v}%`, xLabel: "frame loss per hop", yTicks: dTicks,
      yMin, yMax: 100.5, yFmt: (v, tip) => (tip ? `${v.toFixed(1)}%` : `${Math.round(v)}%`) }));
  }

  function tiers() {
    const d = state.data;
    $("tiers").innerHTML = d.recommendations.map((rec) => {
      const rows = d.guide.filter((g) => g.tier === rec.tier);
      const hw = rec.clock_mhz == null ? "Linux-class host; timings measured on this computer"
        : `${rec.ram_kib.toLocaleString()} KiB RAM, ${rec.flash_kib.toLocaleString()} KiB flash, ${rec.clock_mhz} MHz Cortex-M4`;
      const table = rows.map((g) => {
        const fits = g.verdict === "fits";
        const ram = g.device_ram_bytes == null ? "–" : `${(g.device_ram_bytes / 1024).toFixed(1)} KiB`;
        const time = g.handshake_s == null ? "–" : fmtMs(g.handshake_s * 1000);
        return `<tr><td>${esc(g.suite)}</td><td class="n">${esc(ram)}</td><td class="n">${esc(time)}</td>
          <td class="${fits ? "yes" : "no"}">${esc(fits ? "fits" : (g.reason || g.verdict || "no").replace("fails: ", "no: "))}</td></tr>`;
      }).join("");
      return `<article class="tier"><h3>${esc(rec.tier)}</h3><p class="spec">${esc(hw)}. ${esc(rec.example)}.</p>
        <p class="pick">${esc(rec.recommendation)}</p><p class="why">${esc(rec.why)}</p>
        <div class="scroll"><table><thead><tr><th>Suite</th><th class="n">RAM</th><th class="n">Handshake</th><th>Verdict</th></tr></thead>
        <tbody>${table}</tbody></table></div></article>`;
    }).join("");
  }

  function inside() {
    const runs = state.runs;
    const max = Math.max(...runs.flatMap((r) => r.flights.map((f) => f.bytes)));
    const parts = [...new Set(runs.flatMap((r) => r.flights.flatMap((f) => Object.keys(f.parts))))];
    $("inside").innerHTML = runs[0].flights.map((f0, i) => {
      const rows = runs.map((r) => {
        const f = r.flights[i];
        const segs = Object.entries(f.parts).map(([p, b]) =>
          `<i title="${esc(`${p}: ${fmtBytes(b)}`)}" style="width:${((100 * b) / max).toFixed(2)}%;background:${tone(p)}"></i>`).join("");
        return `<div class="stackrow"><span class="who" title="${esc(r.suite.name)}"><i class="chip" style="background:${fam(r.suite.family)}"></i> ${esc(r.suite.name)}</span>
          <span class="stack">${segs}</span><span class="val">${esc(fmtBytes(f.bytes))}</span></div>`;
      }).join("");
      const dir = f0.from === "device" ? "device to gateway" : "gateway to device";
      return `<div class="flight"><h3>${esc(f0.label)} <span>${esc(dir)}</span></h3>${rows}</div>`;
    }).join("") + `<p class="keys">${parts.map((p) => `<span><i style="background:${tone(p)}"></i>${esc(p)}</span>`).join("")}</p>`;
    const table = (who, title) => {
      const steps = [...new Set(runs.flatMap((r) => Object.keys(r.compute[who])))];
      const head = runs.map((r) => `<th class="n">${esc(r.suite.name)}</th>`).join("");
      const body = steps.map((s) => `<tr><td>${esc(STEP_NAMES[s] || s)}</td>${runs.map((r) =>
        `<td class="n">${r.compute[who][s] == null ? "–" : esc(fmtMs(r.compute[who][s]))}</td>`).join("")}</tr>`).join("");
      return `<div><h3>${esc(title)}</h3><div class="scroll"><table><thead><tr><th>Step</th>${head}</tr></thead><tbody>${body}</tbody></table></div></div>`;
    };
    const when = state.data.live ? "measured during this run" : "measured when these runs were recorded";
    $("steps").innerHTML = table("device", `Device crypto, ${when}`) + table("gateway", `Gateway crypto, ${when}`);
  }

  load();
}
