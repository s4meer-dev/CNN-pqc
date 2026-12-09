/* Runs the presentation: loads the data (live server or recorded files) and moves between the steps.
   Keys: right arrow / Page Down / space = next, left arrow / Page Up = back, Home, End, F = full screen. */
{
  const PQ = window.PQ;
  const $ = (id) => document.getElementById(id);
  const sections = [...document.querySelectorAll(".scene")];
  const REQUEST_TIMEOUT_MS = 15000;  // a stalled server must end in an error, never an endless wait
  let scenes = {}, current = 0;

  async function getJson(url) {
    const res = await fetch(url, { cache: "no-store", signal: AbortSignal.timeout(REQUEST_TIMEOUT_MS) });
    const body = await res.json().catch(() => null);
    if (!res.ok || body === null) throw new Error((body && body.error) || `${url}: HTTP ${res.status}`);
    return body;
  }

  /** The same two calls work against the live server and against the recorded files of the static copy. */
  function makeApi(data) {
    if (data.live) {
      return {
        run: (suite, net) => getJson(`api/run?${new URLSearchParams({ suite, ...net })}`),
        keys: (level) => getJson(`api/keys?level=${level}`),
      };
    }
    const cache = {};
    const file = (name) => (cache[name] ??= getJson(name).catch((e) => { delete cache[name]; throw e; }));
    const find = async (name, test, what) => {
      const hit = (await file(name)).find(test);
      if (!hit) throw new Error(`no recorded ${what}`);
      return hit;
    };
    return {
      run: (suite, net) => find("presets.json", (p) => p.suite.name === suite && p.request.hops === net.hops &&
        Math.abs(p.request.loss - net.loss) < 1e-9, "run for this choice"),
      keys: (level) => find("keys.json", (k) => k.level === level, "keys for this strength"),
    };
  }

  const scene = (i) => scenes[sections[i].id] || {};

  function go(index) {
    const next = Math.max(0, Math.min(index, sections.length - 1));
    if (next !== current) scene(current).leave?.();
    current = next;
    sections.forEach((s, i) => s.classList.toggle("on", i === current));
    [...$("steps").querySelectorAll("button")].forEach((b, i) => {
      b.classList.toggle("done", i < current);
      if (i === current) b.setAttribute("aria-current", "step"); else b.removeAttribute("aria-current");
    });
    $("prev").disabled = current === 0;
    $("next").disabled = current === sections.length - 1;
    try { history.replaceState(null, "", `#${sections[current].id}`); } catch { /* sandboxed viewers refuse this */ }
    scene(current).enter?.();
  }

  function forward() {
    if (scene(current).advance?.()) return;
    go(current + 1);
  }

  const fromHash = () => Math.max(0, sections.findIndex((s) => `#${s.id}` === location.hash));

  function toggleFullScreen() {
    const request = document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen();
    request?.catch(() => { $("full").textContent = "Press F11 for full screen"; });
  }

  function onKey(e) {
    if (e.altKey || e.ctrlKey || e.metaKey) return;
    const onSlider = e.target.matches?.("input");
    const onControl = e.target.closest?.("button, a, input");
    let act = null;
    if (e.key === "PageDown" || (e.key === "ArrowRight" && !onSlider) || ((e.key === " " || e.key === "Enter") && !onControl)) act = forward;
    else if (e.key === "PageUp" || (e.key === "ArrowLeft" && !onSlider)) act = () => go(current - 1);
    else if (e.key === "Home" && !onSlider) act = () => go(0);
    else if (e.key === "End" && !onSlider) act = () => go(sections.length - 1);
    else if (e.key === "f" || e.key === "F") act = toggleFullScreen;
    if (!act) return;
    e.preventDefault();
    if (!e.repeat) act();
  }

  function wireDeck() {
    $("steps").innerHTML = sections.map((s) => `<li><button type="button">${PQ.esc(s.dataset.label)}</button></li>`).join("");
    [...$("steps").querySelectorAll("button")].forEach((b, i) => b.addEventListener("click", () => go(i)));
    $("prev").addEventListener("click", () => go(current - 1));
    $("next").addEventListener("click", forward);
    $("begin").addEventListener("click", () => go(1));
    $("again").addEventListener("click", () => go(sections.findIndex((s) => s.id === "race")));
    $("full").addEventListener("click", toggleFullScreen);
    document.addEventListener("keydown", onKey);
    // after a mouse click, drop focus so that space and a presenter's clicker keep moving the steps
    document.addEventListener("click", (e) => { if (e.detail > 0) e.target.closest("button")?.blur(); });
    window.addEventListener("hashchange", () => go(fromHash()));
    window.addEventListener("resize", () => scene(current).enter?.());
  }

  async function load() {
    wireDeck();
    let data;
    try {
      data = await getJson("api/results");
    } catch {
      try {
        data = await getJson("results.json");
      } catch {
        $("mode").textContent = "Could not load the results. Start with start_demo.bat";
        go(fromHash());
        return;
      }
    }
    const api = makeApi(data);
    scenes = Object.fromEntries(Object.entries(PQ.scenes).map(([id, create]) => [id, create(data, api)]));
    scenes.race = PQ.createRace(data, api);
    $("mode").textContent = data.live ? "Live on this computer" : "Recorded runs";
    $("mode").classList.toggle("live", !!data.live);
    go(fromHash());
    document.fonts?.addEventListener("loadingdone", () => scene(current).enter?.());  // redraw canvases in the new type
  }

  load();
}
