// Traffic test suite panel for the simulation viewer (simulation.html).
//
// Sidebar: "Open test suite" plus a dropdown of every finished run. The
// panel covers the map: on the left, the settings for a new run (trips per
// day, vehicles on the road, days, city, speed, hours, signal modes) and the
// progress of the run in progress; on the right, the chosen run's dashboard
// or heatmap. A run of several days has one page for all of them and a
// dashboard and heatmap for each; more days can be added to it later.
//
// serve.py does the work: /api/testsuite/runs lists runs and the cities on
// the map, /api/testsuite/start, /add-days and /stop start and stop
// testsuite/run_suite.py, /api/testsuite/status reports progress, and the
// pages themselves come from /testsuite-results/<run>/.
(function () {
  if (window.FEAR_MOBILE) return; // phone map: no test suite
  const sidebar = document.getElementById("sidebar");
  if (!sidebar) return;

  const MODE_LABEL = { default: "Fixed timings", emergency: "Fixed + emergency priority", density: "Adaptive + emergency priority" };
  const PHASE_LABEL = { starting: "Starting", preparing: "Building the route index", planning: "Planning the day's trips",
    simulating: "Simulating", analysing: "Analysing the results", done: "Finished", failed: "Failed", stopped: "Stopped", unknown: "Unknown" };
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
    if (st.simulatedHours && st.simulatedHours < 18) bits.push(`${st.simulatedHours} h`);
    if (r.phase === "failed" || r.phase === "stopped") bits.push(PHASE_LABEL[r.phase]);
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
    el("button", { id: "testSuiteOpenBtn", type: "button", title: "Set up and run a day-long test of the three signal modes, and see the results", onclick: () => openPanel() }, "📊 Open test suite"),
    el("label", { class: "sim-control-label", for: "testSuiteRunSelect", text: "View results" }),
    sideSelect,
    el("div", { class: "ext-ctrl-hint", text: "Simulates 05:00–23:00 under fixed timings, emergency priority and adaptive signals on the same trips, for one day or many, then compares them." }));
  const liveSection = document.getElementById("liveSimSection");
  (liveSection ? liveSection.nextSibling : null) ? sidebar.insertBefore(section, liveSection.nextSibling) : sidebar.appendChild(section);
  sideSelect.addEventListener("change", () => { if (sideSelect.value) openPanel(sideSelect.value); });

  // ---- panel ----
  let panel = null, state = { runs: [], cities: [], active: null, view: "dashboard", runId: null, day: null, startedId: null };
  const f = {};

  function buildPanel() {
    const field = (label, input, hint) => el("label", { class: "ts-field" }, el("span", { class: "ts-label", text: label }), input, hint ? el("span", { class: "ts-hint", text: hint }) : null);
    f.trips = el("input", { type: "number", min: 1, step: 1, value: 100000 });
    f.vehicles = el("input", { type: "number", min: 1, step: 1, placeholder: "No limit" });
    f.days = el("input", { type: "number", min: 1, step: 1, value: 1 });
    f.city = el("select", {});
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
      field("City", f.city),
      el("div", { class: "ts-field" }, el("span", { class: "ts-label", text: "Speed" }), el("div", { class: "ts-row" }, f.speed, f.speedCustom)),
      field("Hours to simulate from 05:00", f.hours, "18 = the whole day, to 23:00."),
      el("fieldset", { class: "ts-field ts-modes" }, el("legend", { class: "ts-label", text: "Signal modes" }),
        ...f.modes.map((c, i) => el("label", { class: "ts-check" }, c, el("span", { class: `ts-swatch s${i + 1}` }), MODE_LABEL[c.value]))),
      el("details", { class: "ts-more" }, el("summary", { text: "More settings" }),
        field("Seeds", f.seeds, "To repeat certain days, give their seeds, separated by commas."),
        field("Share of morning trips that are commutes", f.commute),
        field("Emergencies per hour", f.incidents)),
      f.estimate, f.error, f.run);

    f.progress = el("div", { class: "ts-card ts-progress", hidden: true });

    f.viewSelect = el("select", { "aria-label": "Test run to view" });
    f.viewSelect.addEventListener("change", () => showRun(f.viewSelect.value));
    f.tabDash = el("button", { type: "button", class: "ts-tab", onclick: () => { state.view = "dashboard"; showRun(state.runId, state.day); } }, "Dashboard");
    f.tabHeat = el("button", { type: "button", class: "ts-tab", onclick: () => { state.view = "heatmap"; showRun(state.runId, state.day); } }, "Heatmap");
    f.daySelect = el("select", { class: "ts-day", "aria-label": "Day to view" });
    f.daySelect.addEventListener("change", () => { state.day = +f.daySelect.value || null; if (!state.day) state.view = "dashboard"; showRun(state.runId, state.day); });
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
        el("div", { class: "ts-sub", text: "A simulated day under each signal mode, on the same trips and drivers." }),
        el("button", { type: "button", class: "ts-close", title: "Close", "aria-label": "Close", onclick: closePanel }, "×")),
      el("div", { class: "ts-body" },
        el("div", { class: "ts-left" }, f.progress, form),
        el("div", { class: "ts-right" },
          el("div", { class: "ts-viewbar" }, el("span", { class: "ts-label", text: "Results" }), f.viewSelect, f.daySelect, el("div", { class: "ts-tabs" }, f.tabDash, f.tabHeat), f.newTab, f.addBox),
          f.empty, f.frame)));
    document.getElementById("workspace").appendChild(panel);
    document.addEventListener("keydown", e => { if (e.key === "Escape" && !panel.hidden) closePanel(); });
  }

  function estimate() {
    // 1M trips in Ghaziabad put about 12,500 vehicles on the road at the busiest time.
    const trips = +f.trips.value || 0, limit = +f.vehicles.value || Infinity, days = Math.max(1, Math.round(+f.days.value || 1));
    const veh = Math.min(trips ? trips * 0.0125 : limit, limit);
    if (!isFinite(veh)) { f.estimate.textContent = ""; return; }
    const hours = Math.min(18, Math.max(0.25, +f.hours.value || 18));
    const nModes = f.modes.filter(c => c.checked).length;
    const speed = f.speed.value === "max" ? 0 : f.speed.value === "custom" ? +f.speedCustom.value : +f.speed.value;
    // Three modes with 5,000 vehicles run at about 6.4x real time on a 20-core computer, 20,000 at about 1.4x.
    const maxPace = 6.4 * Math.pow(5000 / Math.max(300, veh), 1.1);
    const pace = speed > 0 ? Math.min(speed, maxPace) : maxPace;
    f.estimate.textContent = nModes ? `${nModes} mode${nModes > 1 ? "s" : ""} side by side, about ${num(Math.round(veh / 100) * 100 || Math.round(veh))} vehicles on the road at the busiest time. Roughly ${duration(hours * 3600 / pace)}${days > 1 ? ` a day, ${duration(days * hours * 3600 / pace)} in all` : ""}, longer if the roads jam${speed > maxPace ? " (this computer can't keep up with the speed chosen)" : ""}.` : "";
  }

  function fillCities() {
    const cur = f.city.value;
    if (state.error && !state.cities.length) {
      f.city.replaceChildren(el("option", { value: "", text: "Cities not loaded" }));
      return;
    }
    f.city.replaceChildren(el("option", { value: "all", text: "Whole map" }), ...state.cities.map(c => el("option", { value: c, text: c })));
    f.city.value = cur && [...f.city.options].some(o => o.value === cur) ? cur : (state.cities.length === 1 ? state.cities[0] : "all");
  }

  function fillRunSelects() {
    const finished = state.runs.filter(r => r.hasDashboard);
    for (const sel of [sideSelect, panel && f.viewSelect].filter(Boolean)) {
      const keep = sel === sideSelect ? "" : (state.runId || "");
      sel.replaceChildren(el("option", { value: "", text: finished.length ? "Choose a test run…" : state.error ? "Test runs not loaded" : "No finished test runs yet" }),
        ...finished.map(r => el("option", { value: r.id, text: runLabel(r) })));
      sel.value = keep && finished.some(r => r.id === keep) ? keep : "";
    }
  }

  function renderProgress() {
    const a = state.active, box = f.progress;
    if (!box) return;
    box.hidden = !a;
    if (!a) return;
    const p = a.progress || {}, st = a.settings || {};
    const modes = p.modes || {};
    const days = st.days || 1;
    const simEnd = (st.simulatedHours || 18) * 3600;
    box.replaceChildren(...[
      el("h3", { text: "Running now" }),
      el("div", { class: "ts-phase" }, el("span", { class: "ts-dot" }), (days > 1 && p.day ? `Day ${p.day}: ` : "") + (PHASE_LABEL[a.phase] || a.phase || "Starting")),
      el("div", { class: "ts-hint", text: `${runLabel(a)}${p.planned ? ` · ${num(p.planned.trips)} trips planned today, about ${num(p.planned.busiest)} on the road at the busiest hour if traffic flows` : ""}` }),
      days > 1 && p.day ? el("div", { class: "ts-hint", text: `${p.daysDone || 0} of ${days} days finished · today's seed ${p.seed}` }) : null,
      ...Object.keys(modes).map((m, i) => {
        const s = modes[m], share = Math.min(1, (s.t || 0) / simEnd);
        return el("div", { class: "ts-mode" },
          el("div", { class: "ts-mode-head" }, el("span", { class: `ts-swatch s${Object.keys(MODE_LABEL).indexOf(m) + 1}` }), MODE_LABEL[m] || m,
            el("span", { class: "ts-mode-time", text: s.running === false ? (s.exitCode ? "failed" : "finished") : clock(s.t || 0) })),
          el("div", { class: "ts-bar", role: "progressbar", "aria-valuemin": 0, "aria-valuemax": 100, "aria-valuenow": Math.round(share * 100) },
            el("div", { class: `ts-fill s${Object.keys(MODE_LABEL).indexOf(m) + 1}`, style: `width:${(share * 100).toFixed(1)}%` })),
          el("div", { class: "ts-hint", text: `${Number(s.onRoad || 0).toLocaleString()} on the road · ${Number(s.waiting || 0).toLocaleString()} waiting to leave · ${Number(s.completed || 0).toLocaleString()} arrived · ${Math.round(s.kmh || 0)} km/h` }));
      }),
      p.etaSec != null ? el("div", { class: "ts-eta", text: `About ${duration(p.etaSec)} left (running for ${duration(p.elapsedSec)})` }) : null,
      a.log && a.log.length ? el("details", { class: "ts-more" }, el("summary", { text: "Log" }), el("pre", { class: "ts-log", text: a.log.join("\n") })) : null,
      el("button", { type: "button", class: "ts-btn ts-danger", onclick: stopRun }, "◼ Stop this run")].filter(Boolean));
    f.run.disabled = true;
    f.run.title = "A test is already running";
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

  const pageUrl = (id, day, page) => `/testsuite-results/${encodeURIComponent(id)}/${day ? `day-${String(day).padStart(3, "0")}/` : ""}${page}`;

  function showRun(id, day, reload) {
    state.runId = id || null;
    state.day = day || null;
    if (!panel) return;
    f.viewSelect.value = id || "";
    const run = state.runs.find(r => r.id === id);
    f.tabDash.classList.toggle("on", state.view === "dashboard");
    f.tabHeat.classList.toggle("on", state.view === "heatmap");
    const days = (run && run.days) || [];
    f.daySelect.hidden = !days.length;
    f.addBox.hidden = !(run && run.canExtend);
    f.addBtn.disabled = !!state.active;
    if (!run) {
      f.frame.hidden = true; f.newTab.hidden = true; f.empty.hidden = false;
      f.empty.textContent = state.runs.some(r => r.hasDashboard) ? "Choose a test run above to see its results." : state.error ? state.error : "No finished test runs yet. Set one up on the left and press Run test.";
      return;
    }
    // Heatmaps are made for single days.
    if (days.length && state.view === "heatmap" && !state.day) state.day = days[0].day;
    f.daySelect.replaceChildren(el("option", { value: "", text: `All days (${days.length})` }),
      ...days.map(d => el("option", { value: d.day, text: `Day ${d.day} · seed ${d.seed}` })));
    f.daySelect.value = state.day || "";
    const url = pageUrl(run.id, state.day, state.view === "heatmap" && (run.hasHeatmap || state.day) ? "heatmap.html" : "dashboard.html");
    f.empty.hidden = true; f.frame.hidden = false; f.newTab.hidden = false; f.newTab.href = url;
    let shown = f.frame.getAttribute("src"); // the user may have followed a link inside the page
    try { if (shown) shown = f.frame.contentWindow.location.pathname; } catch (_) { /* not loaded */ }
    if (shown !== url || reload) f.frame.setAttribute("src", url);
  }

  // A link inside the page (to one day, or back to all days) changes the choices above it too.
  function followFrame() {
    let path;
    try { path = f.frame.contentWindow.location.pathname; } catch (_) { return; }
    const m = /^\/testsuite-results\/([^/]+)\/(?:day-(\d+)\/)?(dashboard|heatmap)\.html$/.exec(path);
    if (!m || decodeURIComponent(m[1]) !== state.runId) return;
    state.day = m[2] ? +m[2] : null; state.view = m[3];
    f.daySelect.value = state.day || "";
    f.newTab.href = path;
    f.tabDash.classList.toggle("on", state.view === "dashboard");
    f.tabHeat.classList.toggle("on", state.view === "heatmap");
  }

  async function refresh(endedId) {
    try {
      const data = await api("/api/testsuite/runs");
      const wasActive = endedId || (state.active && state.active.id);
      const recovered = !!state.error;
      state.error = null;
      state.runs = data.runs || []; state.cities = data.cities || []; state.active = data.active || null;
      if (panel) fillCities();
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
        if (ended && ended.hasDashboard) { state.view = "dashboard"; showRun(ended.id, null, true); }
        if (ended && ended.phase === "failed") f.error.textContent = `The test run ${ended.id} failed: ${ended.error || "see its run.log"}`;
      }
      const lf = data.lastFailure;
      if (panel && lf && lf.id === state.startedId)
        f.error.textContent = "The test run could not start:\n" + (lf.log || []).slice(-4).join("\n");
      section.hidden = false;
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
      renderProgress(); renderSidebarStatus();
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
    const body = { tripsPerDay: +f.trips.value || null, maxVehicles: +f.vehicles.value || null, days: +f.days.value || 1, city: f.city.value, speed, hours: +f.hours.value, modes,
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
    const several = ((state.active || {}).settings || {}).days > 1;
    if (!confirm(several ? "Stop the test run in progress? Finished days are kept; the day being simulated is lost. You can add days to this run again later."
      : "Stop the test run in progress? Its results so far will not be analysed.")) return;
    try { await api("/api/testsuite/stop", {}); } catch (e) { alert(e.message); }
    const ended = state.active && state.active.id;
    state.active = null;
    await refresh(ended);
  }

  function openPanel(runId) {
    if (!panel) { buildPanel(); fillCities(); estimate(); }
    panel.hidden = false;
    fillRunSelects();
    renderProgress();
    if (!state.active) { f.run.disabled = !!state.error; f.run.title = state.error || ""; }
    if (state.error) refresh(); // the server may be back
    const latest = state.runs.find(r => r.hasDashboard);
    showRun(runId || state.runId || (latest && latest.id));
    sideSelect.value = "";
  }
  function closePanel() { if (panel) panel.hidden = true; }

  refresh();
  setInterval(() => { state.active ? pollActive() : null; }, 3000);
  setInterval(refresh, 30000);
})();
