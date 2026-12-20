// Traffic test suite panel for the simulation viewer (simulation.html).
//
// Sidebar: "Open test suite" plus a dropdown of every finished run. The
// panel covers the map: on the left, the settings for a new run (trips per
// day, vehicles on the road, days, city, engine, speed, hours, signal modes)
// and the progress of the run in progress; on the right, the chosen run's
// dashboard or heatmap, on FEAR's engine, on SUMO or the two compared, or the
// FEAR-NCO research results (testsuite/research/). A run of several days has one page for all of them and a
// dashboard and heatmap for each; more days can be added to it later. A run can
// be watched while it runs (testsuite-live.html), and one that is stopped, or
// was cut off by a crash, still gets results for the time it covered.
//
// serve.py does the work: /api/testsuite/runs lists runs and the cities on
// the map, /api/testsuite/start, /add-days and /stop start and stop
// testsuite/run_suite.py, /process works out the results of a run that was cut
// off, /api/testsuite/status reports progress, /log has the log, and the
// pages themselves come from /testsuite-results/<run>/.
(function () {
  if (window.FEAR_MOBILE) return; // phone map: no test suite
  const sidebar = document.getElementById("sidebar");
  if (!sidebar) return;

  const MODE_LABEL = { default: "Fixed timings", emergency: "Fixed + emergency priority", density: "Adaptive + emergency priority", nco: "FEAR-NCO", planner: "FEAR-NCO full planner" };
  const ENGINE_LABEL = { fear: "FEAR engine", sumo: "SUMO" };
  const RESEARCH = "research"; // in the list of runs: the research results
  const PHASE_LABEL = { starting: "Starting", preparing: "Preparing the map", planning: "Planning the day's trips",
    simulating: "Simulating", stopping: "Stopping the simulations", analysing: "Analysing the results", done: "Finished", failed: "Failed", stopped: "Stopped", unknown: "Unknown" };
  const DAY0 = 5 * 3600;

  const el = (tag, attrs = {}, ...kids) => {
    const e = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k === "text") e.textContent = v;
      else if (k === "class") e.className = v;
      else if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
      else if (v !== false && v != null) e.setAttribute(k, v === true ? "" : v);
    }
    for (const k of kids) if (k != null) e.append(k);
    return e;
  };
  const clock = t => { const s = Math.round(DAY0 + t); return String(Math.floor(s / 3600) % 24).padStart(2, "0") + ":" + String(Math.floor(s % 3600 / 60)).padStart(2, "0"); };
  const duration = sec => { if (sec == null || !isFinite(sec)) return "–"; sec = Math.max(0, Math.round(sec)); const h = Math.floor(sec / 3600), m = Math.round(sec % 3600 / 60); return h ? `${h} h ${String(m).padStart(2, "0")} min` : `${Math.max(1, m)} min`; };
  const num = v => Number(v).toLocaleString();
  const runLabel = r => {
    const st = r.settings || {};
    const when = (r.startedAt || r.id).replace("T", " ").replace(/_/, " ").replace(/-(\d\d)-(\d\d)$/, ":$1:$2").slice(0, 16);
    const bits = [when];
    if (st.days > 1) bits.push(`${r.days && r.days.length < st.days && !r.progress ? `${r.days.length} of ` : ""}${st.days} days`);
    if (st.tripsPerDay) bits.push(`${num(st.tripsPerDay)} trips${st.days > 1 ? " a day" : ""}`);
    if (st.maxVehicles) bits.push(`${st.tripsPerDay ? "max " : ""}${num(st.maxVehicles)} vehicles`);
    if (st.city) bits.push(st.city);
    if ((r.engines || []).includes("sumo")) bits.push(r.engines.length > 1 ? "FEAR + SUMO" : "SUMO");
    if (st.stoppedEarly) bits.push(`stopped at ${String(st.day).split("-")[1]}`);
    else {
      if (st.simulatedHours && st.simulatedHours < 18) bits.push(`${st.simulatedHours} h`);
      if (r.phase === "failed" || r.phase === "stopped") bits.push(PHASE_LABEL[r.phase]);
    }
    return bits.join(" · ");
  };
  async function api(path, body) {
    let res;
    try {
      res = await fetch(path, body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });
    } catch (_) { throw new Error("The control room server isn't answering. Check that serve.py is running."); }
    // This page is read from disk, so it can be newer than the server process behind it.
    if (res.status === 404 || res.status === 501) throw new Error("The control room server was started before the test suite was added. Close it and start it again, then come back here.");
    const data = await res.json().catch(() => ({ ok: false, error: `HTTP ${res.status}` }));
    if (!res.ok || data.ok === false) throw new Error(data.error || `HTTP ${res.status}`);
    return data;
  }

  // ---- sidebar section ----
  const sideStatus = el("div", { class: "ext-ctrl-count", text: "Loading test runs…" });
  const sideSelect = el("select", { class: "sim-number-input", id: "testSuiteRunSelect", "aria-label": "View the results of a test run" });
  const section = el("div", { class: "sidebar-section", id: "testSuiteSection" },
    el("div", { class: "sidebar-section-title", text: "📊 Traffic Test Suite" }),
    sideStatus,
    el("button", { id: "testSuiteOpenBtn", type: "button", title: "Set up and run a day-long test of the signal modes, and see the results", onclick: () => openPanel() }, "📊 Open test suite"),
    el("button", { id: "testSuiteResearchBtn", type: "button", title: "FEAR-NCO compared with other methods on SUMO, and on your own map", onclick: () => openPanel(RESEARCH) }, "🔬 Research results"),
    el("label", { class: "sim-control-label", for: "testSuiteRunSelect", text: "View results" }),
    sideSelect,
    el("div", { class: "ext-ctrl-hint", text: "Simulates 05:00–23:00 under fixed timings, emergency priority, adaptive signals, FEAR-NCO and its full planner on the same trips, on FEAR's engine and SUMO, for one day or many, then compares them." }));
  const liveSection = document.getElementById("liveSimSection");
  (liveSection ? liveSection.nextSibling : null) ? sidebar.insertBefore(section, liveSection.nextSibling) : sidebar.appendChild(section);
  sideSelect.addEventListener("change", () => { if (sideSelect.value) openPanel(sideSelect.value); });

  // ---- panel ----
  let panel = null, state = { runs: [], cities: [], grid: null, active: null, view: "dashboard", engine: "fear", sumo: true, runId: null, day: null, startedId: null };
  const f = {};

  function buildPanel() {
    const field = (label, input, hint) => el("label", { class: "ts-field" }, el("span", { class: "ts-label", text: label }), input, hint ? el("span", { class: "ts-hint", text: hint }) : null);
    f.trips = el("input", { type: "number", min: 1, step: 1, value: 100000 });
    f.vehicles = el("input", { type: "number", min: 1, step: 1, placeholder: "No limit" });
    f.days = el("input", { type: "number", min: 1, step: 1, value: 1 });
    f.city = el("select", {});
    f.city.addEventListener("change", estimate);
    f.engine = el("select", {}, el("option", { value: "both", text: "Both: FEAR and SUMO" }), el("option", { value: "fear", text: "FEAR engine only" }), el("option", { value: "sumo", text: "SUMO only" }));
    f.engineHint = el("span", { class: "ts-hint" });
    f.engine.addEventListener("change", estimate);
    f.comply = el("input", { type: "number", min: 0, max: 1, step: 0.05, value: 0.5 });
    f.speed = el("select", {},
      ...[["max", "As fast as possible"], ["1", "1× (real time)"], ["2", "2×"], ["4", "4×"], ["8", "8×"], ["16", "16×"], ["custom", "Other…"]]
        .map(([v, t]) => el("option", { value: v, text: t })));
    f.speedCustom = el("input", { type: "number", min: 0.1, max: 1000, step: "any", value: 3, hidden: true, "aria-label": "Times real time" });
    f.speed.addEventListener("change", () => { f.speedCustom.hidden = f.speed.value !== "custom"; estimate(); });
    f.hours = el("input", { type: "number", min: 0.25, max: 18, step: 0.25, value: 18 });
    f.modes = Object.keys(MODE_LABEL).map(m => el("input", { type: "checkbox", value: m, checked: true }));
    f.seeds = el("input", { type: "text", inputmode: "numeric", placeholder: "Random", autocomplete: "off" });
    f.commute = el("input", { type: "number", min: 0, max: 1, step: 0.05, value: 0.6 });
    f.incidents = el("input", { type: "number", min: 0, max: 60, step: 0.5, value: 4 });
    f.estimate = el("div", { class: "ts-hint ts-estimate" });
    f.error = el("div", { class: "ts-error", role: "alert" });
    f.run = el("button", { type: "submit", class: "ts-btn ts-primary" }, "▶ Run test");
    [f.trips, f.vehicles, f.days, f.hours, f.speedCustom, ...f.modes].forEach(i => i.addEventListener("input", estimate));

    const form = el("form", { class: "ts-card", novalidate: true, onsubmit: e => { e.preventDefault(); startRun(); } },
      el("h3", { text: "New test" }),
      field("Trips per day", f.trips, "Busiest at 10:00 and 17:00, high at 14:00, low at 06:00 and 22:00, moderate in between. Empty = as many as fill the road to the limit below."),
      field("Most vehicles on the road at once", f.vehicles, "Further trips wait to leave. Empty = no limit."),
      field("Days", f.days, "Each day gets its own random seed: other people, trips and emergencies. The seeds are saved with the results."),
      field("Area to simulate", f.city, "The 5×5 grid is a made-up town of 25 junctions with lights, 200 m apart, like the one studies of emergency vehicles test on. Every signal mode runs on every area."),
      el("label", { class: "ts-field" }, el("span", { class: "ts-label", text: "Engine" }), f.engine, f.engineHint),
      el("div", { class: "ts-field" }, el("span", { class: "ts-label", text: "Speed" }), el("div", { class: "ts-row" }, f.speed, f.speedCustom)),
      field("Hours to simulate from 05:00", f.hours, "18 = the whole day, to 23:00."),
      el("fieldset", { class: "ts-field ts-modes" }, el("legend", { class: "ts-label", text: "Signal modes" }),
        ...f.modes.map((c, i) => el("label", { class: "ts-check" }, c, el("span", { class: `ts-swatch s${i + 1}` }), MODE_LABEL[c.value])),
        el("span", { class: "ts-hint", text: "FEAR-NCO decides light by light. Its full planner settles the routes of all emergency vehicles and who goes first at every light together." })),
      el("details", { class: "ts-more" }, el("summary", { text: "More settings" }),
        field("Seeds", f.seeds, "To repeat certain days, give their seeds, separated by commas."),
        field("Share of morning trips that are commutes", f.commute),
        field("Emergencies per hour", f.incidents),
        field("Share of drivers who follow FEAR-NCO's advice", f.comply, "FEAR-NCO asks drivers to keep off the roads an emergency vehicle needs. Nobody has to: 0.5 = half of them do.")),
      f.estimate, f.error, f.run);

    f.progress = el("div", { class: "ts-card ts-progress", hidden: true });
    f.cutOff = el("div", { class: "ts-card ts-cutoff", hidden: true });
    f.logTitle = el("span", { text: "Log" });
    f.logCopy = el("button", { type: "button", class: "ts-btn ts-small", title: "Copy the whole log to the clipboard", onclick: copyLog }, "Copy log");
    f.logText = el("pre", { class: "ts-log", tabindex: 0, "aria-label": "Log of the test run" });
    f.logCard = el("div", { class: "ts-card", hidden: true }, el("div", { class: "ts-log-head" }, f.logTitle, f.logCopy), f.logText);

    f.viewSelect = el("select", { "aria-label": "Test run to view" });
    f.viewSelect.addEventListener("change", () => showRun(f.viewSelect.value));
    f.tabDash = el("button", { type: "button", class: "ts-tab", onclick: () => { state.view = "dashboard"; showRun(state.runId, state.day); } }, "Dashboard");
    f.tabHeat = el("button", { type: "button", class: "ts-tab", onclick: () => { state.view = "heatmap"; showRun(state.runId, state.day); } }, "Heatmap");
    f.daySelect = el("select", { class: "ts-day", "aria-label": "Day to view" });
    f.daySelect.addEventListener("change", () => { state.day = +f.daySelect.value || null; if (!state.day) state.view = "dashboard"; showRun(state.runId, state.day); });
    f.engineTabs = {};
    for (const [key, text] of [["compare", "Compare both"], ["fear", ENGINE_LABEL.fear], ["sumo", ENGINE_LABEL.sumo]])
      f.engineTabs[key] = el("button", { type: "button", class: "ts-tab", onclick: () => {
        state.engine = key;
        if (key === "compare") state.view = "dashboard";
        showRun(state.runId, key === "compare" ? null : state.day);
      } }, text);
    f.engineView = el("div", { class: "ts-tabs", role: "group", "aria-label": "Engine to view" }, ...Object.values(f.engineTabs));
    f.oneEngine = el("span", { class: "ts-label", title: "To compare the engines, run a test with Engine set to both." });
    f.addDays = el("input", { type: "number", min: 1, step: 1, value: 1, "aria-label": "Days to add" });
    f.addBtn = el("button", { type: "button", class: "ts-btn ts-small", title: "Simulate more days with the same settings and new random seeds, and compare them with the ones already here", onclick: addDays }, "+ Add days");
    f.addBox = el("div", { class: "ts-add", hidden: true }, f.addDays, f.addBtn);
    f.newTab = el("a", { class: "ts-btn ts-small", target: "_blank", rel: "noopener" }, "Open in new tab ↗");
    f.frame = el("iframe", { class: "ts-frame", title: "Test run results" });
    f.frame.addEventListener("load", followFrame);
    f.empty = el("div", { class: "ts-empty" });

    panel = el("div", { id: "testSuitePanel", role: "dialog", "aria-label": "Traffic test suite", hidden: true },
      el("div", { class: "ts-head" },
        el("div", { class: "ts-title", text: "📊 Traffic test suite" }),
        el("div", { class: "ts-sub", text: "A simulated day under each signal mode, on the same trips, on FEAR's engine and SUMO." }),
        el("button", { type: "button", class: "ts-close", title: "Close", "aria-label": "Close", onclick: closePanel }, "×")),
      el("div", { class: "ts-body" },
        el("div", { class: "ts-left" }, f.progress, f.cutOff, f.logCard, form),
        el("div", { class: "ts-right" },
          el("div", { class: "ts-viewbar" }, el("span", { class: "ts-label", text: "Results" }), f.viewSelect, f.engineView, f.oneEngine, f.daySelect, f.tabs = el("div", { class: "ts-tabs" }, f.tabDash, f.tabHeat), f.newTab, f.addBox),
          f.empty, f.frame)));
    document.getElementById("workspace").appendChild(panel);
    document.addEventListener("keydown", e => { if (e.key === "Escape" && !panel.hidden) closePanel(); });
  }

  function estimate() {
    // 1M trips in Ghaziabad put about 12,500 vehicles on the road at the busiest time.
    const trips = +f.trips.value || 0, limit = +f.vehicles.value || Infinity, days = Math.max(1, Math.round(+f.days.value || 1));
    const perTrip = state.grid && f.city.value === state.grid ? 0.006 : 0.0125; // (trips on the grid are short)
    const veh = Math.min(trips ? trips * perTrip : limit, limit);
    if (!isFinite(veh)) { f.estimate.textContent = ""; return; }
    const hours = Math.min(18, Math.max(0.25, +f.hours.value || 18));
    const nModes = f.modes.filter(c => c.checked).length;
    const speed = f.speed.value === "max" ? 0 : f.speed.value === "custom" ? +f.speedCustom.value : +f.speed.value;
    // Measured on a 20-core computer, four modes a side on both engines at once: how many
    // times faster than real time each simulation runs with so many vehicles on the road.
    const both = f.engine.value === "both", crowd = nModes > 4 ? 0.7 : 1;
    const paceAt = { fear: v => Math.min(90, 7 * Math.pow(5300 / v, 1.4)), sumo: v => Math.min(45, 5.2 * Math.pow(3200 / v, 1.2)) };
    const HOURLY = [0.06, 0.2, 0.45, 0.72, 0.92, 0.9, 0.7, 0.68, 0.78, 0.74, 0.74, 0.9, 0.98, 0.8, 0.6, 0.4, 0.2, 0.08]; // of the busiest, from 05:00
    const wall = engine => Array.from({ length: Math.ceil(hours) }, (_, h) => {
      const own = paceAt[engine](Math.max(200, veh * HOURLY[h])) * (both ? 1 : 1.35) * crowd;
      return Math.min(1, hours - h) * 3600 / (speed > 0 ? Math.min(speed, own) : own);
    }).reduce((a, b) => a + b, 0);
    const sec = Math.max(...(both ? ["fear", "sumo"] : [f.engine.value || "fear"]).map(wall));
    const perDay = duration(Math.max(60, sec)), jam = veh > 5000;
    f.estimate.textContent = nModes ? `${nModes} mode${nModes > 1 ? "s" : ""} side by side${both ? " on both engines" : ""}, about ${num(Math.round(veh / 100) * 100 || Math.round(veh))} vehicles on the road at the busiest time. Roughly ${perDay}${days > 1 ? ` a day, ${duration(days * sec)} in all` : ""}.`
      + (jam ? " With this many the roads may jam: then far more are on the road, and it takes several times as long." : "")
      + (both && veh > 2500 ? " SUMO is the slower one; FEAR's engine alone needs about half the time or less." : "") : "";
  }

  function fillCities() {
    const cur = f.city.value;
    if (state.error && !state.cities.length) {
      f.city.replaceChildren(el("option", { value: "", text: "Cities not loaded" }));
      return;
    }
    f.city.replaceChildren(el("option", { value: "all", text: "Whole map" }), ...state.cities.map(c => el("option", { value: c, text: c })),
      state.grid ? el("option", { value: state.grid, text: state.grid.replace("x", "×") }) : "");
    f.city.value = cur && [...f.city.options].some(o => o.value === cur) ? cur : (state.cities.length === 1 ? state.cities[0] : "all");
  }

  // Without SUMO installed, only FEAR's engine can be chosen.
  function fillEngines() {
    for (const o of f.engine.options) o.disabled = !state.sumo && o.value !== "fear";
    if (!state.sumo) f.engine.value = "fear";
    f.engineHint.textContent = state.sumo ? "SUMO is the simulator most published studies use. Running both shows whether a result depends on the engine." : "SUMO isn't installed on this computer, so only FEAR's engine can be used.";
  }

  function fillRunSelects() {
    const finished = state.runs.filter(r => r.hasDashboard);
    for (const sel of [sideSelect, panel && f.viewSelect].filter(Boolean)) {
      const keep = sel === sideSelect ? "" : (state.runId || "");
      sel.replaceChildren(el("option", { value: "", text: finished.length ? "Choose a test run…" : state.error ? "Test runs not loaded" : "No finished test runs yet" }),
        state.research && sel !== sideSelect ? el("option", { value: RESEARCH, text: "🔬 FEAR-NCO research results" }) : "",
        ...finished.map(r => el("option", { value: r.id, text: runLabel(r) })));
      sel.value = keep && [...sel.options].some(o => o.value === keep) ? keep : "";
    }
  }

  // Built once for a run, then only its texts change: a button must not be
  // swapped for a new one while somebody presses it.
  let shown = { key: null };
  function renderProgress() {
    const a = state.active, box = f.progress;
    if (!box) return;
    renderCutOff();
    box.hidden = !a;
    if (!a) { shown = { key: null }; return; }
    const p = a.progress || {}, st = a.settings || {};
    const modes = p.modes || {}, keys = Object.keys(modes);
    const days = st.days || 1, simEnd = (st.simulatedHours || 18) * 3600;
    const key = [a.id, ...keys].join("|");
    if (shown.key !== key) {
      const hint = () => el("div", { class: "ts-hint" });
      shown = { key, phase: el("span", {}), what: hint(), day: hint(), eta: el("div", { class: "ts-eta" }), stop: el("button", { type: "button", class: "ts-btn ts-danger", onclick: stopRun }), rows: {} };
      const list = keys.flatMap((k, i) => {
        const s = modes[k], m = s.mode || k, swatch = `s${Object.keys(MODE_LABEL).indexOf(m) + 1}`;
        const row = shown.rows[k] = { time: el("span", { class: "ts-mode-time" }), fill: el("div", { class: `ts-fill ${swatch}` }), hint: hint() };
        row.bar = el("div", { class: "ts-bar", role: "progressbar", "aria-valuemin": 0, "aria-valuemax": 100 }, row.fill);
        row.live = el("a", { class: "ts-btn ts-small ts-live", target: "_blank", rel: "noopener", href: `testsuite-live.html?run=${encodeURIComponent(a.id)}&sim=${encodeURIComponent(k)}`,
          title: "Watch this simulation's vehicles and signals on the map, in a new tab" }, "👁 Live view ↗");
        const head = s.engine && (!i || modes[keys[i - 1]].engine !== s.engine) && (a.engines || []).length > 1 ? [el("div", { class: "ts-engine", text: ENGINE_LABEL[s.engine] })] : [];
        return [...head, el("div", { class: "ts-mode" },
          el("div", { class: "ts-mode-head" }, el("span", { class: `ts-swatch ${swatch}` }), MODE_LABEL[m] || m, row.time),
          row.bar, el("div", { class: "ts-mode-foot" }, row.hint, row.live))];
      });
      box.replaceChildren(el("h3", { text: "Running now" }), el("div", { class: "ts-phase" }, el("span", { class: "ts-dot" }), shown.phase), shown.what, shown.day, ...list, shown.eta, shown.stop);
    }
    shown.phase.textContent = (days > 1 && p.day ? `Day ${p.day}: ` : "") + (PHASE_LABEL[a.phase] || a.phase || "Starting");
    shown.what.textContent = `${runLabel(a)}${p.planned ? ` · ${num(p.planned.trips)} trips planned today, about ${num(p.planned.busiest)} on the road at the busiest hour if traffic flows` : ""}`;
    shown.day.textContent = days > 1 && p.day ? `${p.daysDone || 0} of ${days} days finished · today's seed ${p.seed}` : "";
    for (const k of keys) {
      const s = modes[k], row = shown.rows[k], share = Math.min(1, (s.t || 0) / simEnd);
      row.time.textContent = s.running === false ? (s.exitCode ? "failed" : a.phase === "simulating" ? "finished" : clock(s.t || 0)) : clock(s.t || 0);
      row.fill.style.width = `${(share * 100).toFixed(1)}%`;
      row.bar.setAttribute("aria-valuenow", Math.round(share * 100));
      row.hint.textContent = `${num(s.onRoad || 0)} on the road · ${num(s.waiting || 0)} waiting to leave · ${num(s.completed || 0)} arrived · ${Math.round(s.kmh || 0)} km/h`;
      row.live.hidden = !s.running || a.phase !== "simulating" || !s.folder;
    }
    shown.eta.textContent = p.etaSec != null ? `About ${duration(p.etaSec)} left (running for ${duration(p.elapsedSec)})` : a.phase === "stopping" || a.phase === "analysing" ? "The results follow in a moment." : "";
    shown.stop.textContent = canEndWithResults(a) ? "◼ Stop and show the results so far" : a.phase === "stopping" || a.phase === "analysing" ? "◼ End it now, without results" : "◼ Stop this run";
    f.run.disabled = true;
    f.run.title = "A test is already running";
  }
  const canEndWithResults = a => a.phase === "simulating" && Object.values((a.progress || {}).modes || {}).every(s => s.folder);

  // Runs that were cut off (the computer went down, say) but had saved enough for results.
  function renderCutOff() {
    const runs = state.active ? [] : state.runs.filter(r => r.canProcess).slice(0, 3);
    f.cutOff.hidden = !runs.length;
    f.cutOff.replaceChildren(el("h3", { text: "Cut off before the end" }),
      ...runs.map(r => el("div", { class: "ts-field" }, el("span", { class: "ts-hint", text: `${runLabel(r)}. What its simulations had saved is enough for results up to then.` }),
        el("button", { type: "button", class: "ts-btn ts-small", onclick: async e => {
          e.target.disabled = true; f.error.textContent = "";
          try { state.startedId = (await api("/api/testsuite/process", { runId: r.id })).runId; await refresh(); } catch (err) { f.error.textContent = err.message; e.target.disabled = false; }
        } }, "Work out its results"))));
  }

  // The log of the run in progress, or else of the one being viewed. Lines are only ever added.
  const log = { id: null, next: 0, text: "" };
  async function updateLog() {
    if (!panel || panel.hidden) return;
    const id = state.active ? state.active.id : state.startedId || (state.runId !== RESEARCH && state.runId) || null;
    if (id !== log.id) { Object.assign(log, { id, next: 0, text: "" }); f.logText.textContent = ""; f.logCard.hidden = true; }
    if (!id) return;
    let got;
    try { got = await api(`/api/testsuite/log?run=${encodeURIComponent(id)}&from=${log.next}`); } catch (_) { return; } // an older server, or busy: next time
    if (id !== log.id || got.from !== log.next && got.from !== 0 || !got.text) return;
    if (got.from === 0) { log.text = ""; f.logText.textContent = ""; }
    const atEnd = f.logText.scrollHeight - f.logText.scrollTop - f.logText.clientHeight < 30;
    log.text += got.text; log.next = got.next;
    f.logText.append(got.text);
    f.logCard.hidden = false;
    f.logTitle.textContent = state.active ? "Log" : `Log of ${id}`;
    if (atEnd) f.logText.scrollTop = f.logText.scrollHeight; // scrolled up to read something: stay there
  }
  async function copyLog() {
    const text = log.text;
    let done = true;
    try { await navigator.clipboard.writeText(text); }
    catch (_) { // no clipboard access: the old way
      const t = el("textarea", { style: "position:fixed;opacity:0" });
      t.value = text; document.body.append(t); t.select(); done = document.execCommand("copy"); t.remove();
    }
    f.logCopy.textContent = done ? "Copied ✓" : "Copying was refused";
    clearTimeout(copyLog.timer);
    copyLog.timer = setTimeout(() => { f.logCopy.textContent = "Copy log"; }, 2000);
  }

  function renderSidebarStatus() {
    const a = state.active;
    if (a) {
      const modes = Object.values((a.progress || {}).modes || {});
      const t = modes.length ? Math.min(...modes.map(m => m.t || 0)) : 0;
      sideStatus.textContent = a.phase === "simulating"
        ? `Test running: ${(a.settings || {}).days > 1 && a.progress.day ? `day ${a.progress.day} of ${a.settings.days}, ` : ""}${clock(t)}${(a.progress || {}).etaSec != null ? `, about ${duration(a.progress.etaSec)} left` : ""}`
        : `Test running: ${(PHASE_LABEL[a.phase] || a.phase).toLowerCase()}…`;
    } else {
      const n = state.runs.filter(r => r.hasDashboard).length;
      sideStatus.textContent = n ? `${n} finished test run${n > 1 ? "s" : ""}` : "No test runs yet";
    }
  }

  const pageUrl = (id, day, page, sumo) => `/testsuite-results/${encodeURIComponent(id)}/${sumo ? "sumo/" : ""}${day ? `day-${String(day).padStart(3, "0")}/` : ""}${page}`;

  function markEngine() {
    for (const [key, tab] of Object.entries(f.engineTabs)) {
      tab.classList.toggle("on", key === state.engine);
      tab.setAttribute("aria-pressed", key === state.engine);
    }
  }

  function showRun(id, day, reload) {
    const another = (id || null) !== state.runId;
    if (id !== state.runId && !state.active) { state.startedId = null; setTimeout(updateLog); }
    state.runId = id || null;
    state.day = day || null;
    if (!panel) return;
    f.viewSelect.value = id || "";
    const run = state.runs.find(r => r.id === id);
    const research = id === RESEARCH, both = !!run && (run.engines || []).length > 1;
    if (!both) state.engine = "fear";
    else if (another && !day && run.hasEngineCheck) { state.engine = "compare"; state.view = "dashboard"; } // a run of both engines opens on their comparison
    else if (state.engine === "compare" && !run.hasEngineCheck) state.engine = "fear";
    const compare = state.engine === "compare";
    f.engineView.hidden = !both;
    f.engineTabs.compare.hidden = !(both && run.hasEngineCheck);
    f.oneEngine.hidden = !run || both;
    f.oneEngine.textContent = run ? `${ENGINE_LABEL[(run.engines || [])[0]] || ENGINE_LABEL.fear} only` : "";
    markEngine();
    f.tabs.hidden = !run || compare;
    f.tabDash.classList.toggle("on", state.view === "dashboard");
    f.tabHeat.classList.toggle("on", state.view === "heatmap");
    const days = (run && run.days) || [];
    f.daySelect.hidden = !days.length || compare;
    f.addBox.hidden = !(run && run.canExtend);
    f.addBtn.disabled = !!state.active;
    if (research) {
      f.empty.hidden = true; f.frame.hidden = false; f.newTab.hidden = false;
      f.newTab.href = "/testsuite-research/index.html";
      openPage(f.newTab.getAttribute("href"), reload);
      return;
    }
    if (!run) {
      f.frame.hidden = true; f.newTab.hidden = true; f.empty.hidden = false;
      f.empty.textContent = state.runs.some(r => r.hasDashboard) ? "Choose a test run above to see its results." : state.error ? state.error : "No finished test runs yet. Set one up on the left and press Run test.";
      return;
    }
    // Heatmaps are made for single days.
    if (days.length && state.view === "heatmap" && !state.day) state.day = days[0].day;
    f.daySelect.replaceChildren(el("option", { value: "", text: `All days (${days.filter(d => !d.hours).length || days.length})` }),
      ...days.map(d => el("option", { value: d.day, text: d.hours ? `Day ${d.day} · stopped, ${d.hours} only` : `Day ${d.day} · seed ${d.seed}` })));
    f.daySelect.value = state.day || "";
    const url = compare ? pageUrl(run.id, null, "engines.html")
      : pageUrl(run.id, state.day, state.view === "heatmap" && (run.hasHeatmap || state.day) ? "heatmap.html" : "dashboard.html", state.engine === "sumo");
    f.empty.hidden = true; f.frame.hidden = false; f.newTab.hidden = false; f.newTab.href = url;
    openPage(url, reload);
  }

  function openPage(url, reload) {
    let shown = f.frame.getAttribute("src"); // the user may have followed a link inside the page
    try { if (shown) shown = f.frame.contentWindow.location.pathname; } catch (_) { /* not loaded */ }
    if (shown !== url || reload) f.frame.setAttribute("src", url);
  }

  // A link inside the page (to one day, or back to all days) changes the choices above it too.
  function followFrame() {
    let path;
    try { path = f.frame.contentWindow.location.pathname; } catch (_) { return; }
    const m = /^\/testsuite-results\/([^/]+)\/(sumo\/)?(?:day-(\d+)\/)?(dashboard|heatmap)\.html$/.exec(path);
    if (!m || decodeURIComponent(m[1]) !== state.runId) return;
    state.engine = m[2] ? "sumo" : "fear"; state.day = m[3] ? +m[3] : null; state.view = m[4];
    markEngine();
    f.daySelect.value = state.day || "";
    f.newTab.href = path;
    f.tabDash.classList.toggle("on", state.view === "dashboard");
    f.tabHeat.classList.toggle("on", state.view === "heatmap");
  }

  async function refresh(endedId) {
    try {
      const data = await api("/api/testsuite/runs");
      const wasActive = endedId || (state.active && state.active.id);
      const recovered = !!state.error || !state.loaded; // also the first time, when the panel was opened before the list arrived
      state.error = null; state.loaded = true;
      state.runs = data.runs || []; state.cities = data.cities || []; state.grid = data.grid || null; state.active = data.active || null;
      state.sumo = data.sumo !== false; state.research = !!data.research;
      document.getElementById("testSuiteResearchBtn").hidden = !state.research;
      if (panel) { fillCities(); fillEngines(); }
      fillRunSelects();
      renderSidebarStatus();
      renderProgress();
      if (panel && !state.active) { f.run.disabled = false; f.run.title = ""; }
      if (panel) f.addBtn.disabled = !!state.active;
      if (panel && recovered) {
        f.error.textContent = "";
        const latest = state.runs.find(r => r.hasDashboard);
        showRun(state.runId || (latest && latest.id));
      }
      // A run just ended: show its results, or why there are none.
      if (wasActive && !state.active && panel) {
        const ended = state.runs.find(r => r.id === wasActive);
        if (ended && ended.hasDashboard) { state.view = "dashboard"; state.engine = "compare"; showRun(ended.id, null, true); }
        if (ended && ended.phase === "stopped" && !ended.hasDashboard) f.error.textContent = `The test run was stopped${ended.error ? ": " + ended.error : " before it had any results"}.`;
        if (ended && ended.phase === "failed") f.error.textContent = `The test run ${ended.id} failed: ${ended.error || "see its run.log"}`;
      }
      const lf = data.lastFailure;
      if (panel && lf && lf.id === state.startedId)
        f.error.textContent = "The test run could not start:\n" + (lf.log || []).slice(-4).join("\n");
      section.hidden = false;
      updateLog();
      return true;
    } catch (e) {
      state.error = e.message;
      sideStatus.textContent = e.message;
      fillRunSelects();
      if (panel) {
        fillCities();
        f.run.disabled = true; f.run.title = e.message;
        if (!state.runId) showRun(null);
      }
      return false;
    }
  }

  async function pollActive() {
    if (!state.active) return;
    try {
      const data = await api("/api/testsuite/status");
      if (!data.active) { const ended = state.active.id; state.active = null; await refresh(ended); return; }
      const before = (state.active.progress || {}).daysDone || 0, now = (data.active.progress || {}).daysDone || 0;
      state.active = data.active;
      renderProgress(); renderSidebarStatus(); updateLog();
      if (now > before) { // one more day is in: show it
        await refresh();
        if (panel && (!state.runId || (state.runId === data.active.id && !state.day))) showRun(data.active.id, null, true);
      }
    } catch (_) { /* keep the last state; try again next tick */ }
  }

  async function startRun() {
    f.error.textContent = "";
    const modes = f.modes.filter(c => c.checked).map(c => c.value);
    const speed = f.speed.value === "custom" ? String(+f.speedCustom.value) : f.speed.value;
    const seeds = f.seeds.value.split(/[\s,]+/).filter(Boolean);
    const bad = !f.trips.value && !f.vehicles.value ? "Give the trips per day, the most vehicles on the road, or both."
      : [f.trips, f.vehicles, f.days].some(i => i.value && !(+i.value >= 1 && Number.isInteger(+i.value))) ? "Trips, vehicles and days must be whole numbers of at least 1."
      : seeds.some(x => !/^\d+$/.test(x)) ? "Seeds must be whole numbers, separated by commas." : "";
    if (bad) { f.error.textContent = bad; return; }
    const body = { tripsPerDay: +f.trips.value || null, maxVehicles: +f.vehicles.value || null, days: +f.days.value || 1, city: f.city.value, engine: f.engine.value, comply: +f.comply.value, speed, hours: +f.hours.value, modes,
      seeds: seeds.map(Number), commuteShare: +f.commute.value, incidentsPerHour: +f.incidents.value };
    f.run.disabled = true;
    try {
      state.startedId = (await api("/api/testsuite/start", body)).runId;
      await refresh();
      await pollActive();
    } catch (e) {
      f.error.textContent = e.message;
      f.run.disabled = false;
    }
  }

  async function addDays() {
    f.error.textContent = "";
    f.addBtn.disabled = true;
    try {
      state.startedId = (await api("/api/testsuite/add-days", { runId: state.runId, days: +f.addDays.value })).runId;
      await refresh();
      await pollActive();
    } catch (e) {
      alert(e.message);
      f.addBtn.disabled = !!state.active;
    }
  }

  async function stopRun() {
    const a = state.active;
    if (!a) return;
    const several = (a.settings || {}).days > 1;
    const withResults = canEndWithResults(a);
    if (!confirm(withResults ? `Stop the test run now? Its results up to this point are worked out and shown, over the time every signal mode has simulated.${several ? " Days not simulated yet are left out." : ""}`
      : `End the test run at once, without results${several ? " for today? Finished days are kept." : "?"}`)) return;
    shown.stop && (shown.stop.disabled = true);
    try {
      const res = await api("/api/testsuite/stop", withResults ? {} : { now: true });
      if (res.status === "stopping") await pollActive();
      else { state.active = null; await refresh(a.id); }
    } catch (e) { alert(e.message); }
    if (shown.stop) shown.stop.disabled = false;
  }

  function openPanel(runId) {
    if (!panel) { buildPanel(); fillCities(); fillEngines(); estimate(); }
    panel.hidden = false;
    fillRunSelects();
    renderProgress();
    if (!state.active) { f.run.disabled = !!state.error; f.run.title = state.error || ""; }
    if (state.error) refresh(); // the server may be back
    const latest = state.runs.find(r => r.hasDashboard);
    showRun(runId || state.runId || (latest && latest.id));
    sideSelect.value = "";
    updateLog();
  }
  function closePanel() { if (panel) panel.hidden = true; }

  refresh();
  setInterval(() => { state.active ? pollActive() : null; }, 3000);
  setInterval(refresh, 30000);
})();
