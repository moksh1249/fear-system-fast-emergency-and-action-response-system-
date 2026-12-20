"""
Writes dashboard.html for one test run: the signal modes side by side.

    python testsuite/reports/dashboard.py testsuite/results/<run>     # redraw from results.json

The page is self-contained (no internet needed): results.json is embedded and
the charts are drawn in the browser with plain SVG.
"""

import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import page_style  # noqa: E402

PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>__TITLE__</title>
__FONTS__
<style>
__CSS__
.settings { display: flex; flex-wrap: wrap; gap: 8px 10px; margin: 12px 0 2px; }
.legend { display: flex; flex-wrap: wrap; gap: 8px 10px; margin: 12px 0 0; }
.grid { display: grid; gap: 18px; grid-template-columns: repeat(auto-fill, minmax(340px, 1fr)); }
.grid.wide { grid-template-columns: repeat(auto-fill, minmax(min(100%, 540px), 1fr)); }
.card .note { color: var(--text-secondary); font-size: 12.5px; margin: 0 0 10px; }
.card .tools { position: absolute; top: 13px; right: 14px; }
.bar-row:hover path.bar, .bar-row:focus path.bar { filter: brightness(1.1); }
.failed { border: 3px solid var(--ink); background: var(--danger); color: #fff; font-weight: 700; padding: 10px 14px; border-radius: 8px; box-shadow: 4px 4px 0 var(--shadow); margin: 14px 0 0; }
.scoreboard td, .scoreboard th { padding: 8px 10px; }
.scoreboard td:first-child { font-weight: 600; }
.scoreboard th .key-box { vertical-align: -2px; margin-right: 6px; }
dl.defs { display: grid; grid-template-columns: max-content 1fr; gap: 6px 20px; margin: 0; }
dl.defs dt { font-weight: 700; }
dl.defs dd { margin: 0; color: var(--text-secondary); }
</style>
</head>
<body>
<div class="viz-root" id="root">
__BODY__</div>
<div class="tip hidden" id="tip"></div>

<script>
const R = __DATA__;
const MODES = Object.keys(R.modes);
const SLOT = {}; ["default", "emergency", "density", "nco", "planner"].forEach((m, i) => SLOT[m] = `var(--series-${i + 1})`);
[["fear", 1], ["sumo", 2]].forEach(([e, i]) => SLOT[e] = `var(--engine-${i})`);
const col = m => SLOT[m] || "var(--series-1)";
const label = m => R.modes[m].label;
const DAY0 = 5 * 3600;
const el = (tag, attrs = {}, parent) => { const e = document.createElement(tag); for (const k in attrs) { if (k === "text") e.textContent = attrs[k]; else e.setAttribute(k, attrs[k]); } if (parent) parent.appendChild(e); return e; };
const NS = "http://www.w3.org/2000/svg";
const sv = (tag, attrs = {}, parent) => { const e = document.createElementNS(NS, tag); for (const k in attrs) { if (k === "text") e.textContent = attrs[k]; else e.setAttribute(k, attrs[k]); } if (parent) parent.appendChild(e); return e; };
const clock = t => { const s = Math.round(DAY0 + t); return String(Math.floor(s / 3600) % 24).padStart(2, "0") + ":" + String(Math.floor(s % 3600 / 60)).padStart(2, "0"); };
const fmt = (v, d = 1) => v == null || Number.isNaN(v) ? "–" : Number(v).toLocaleString(undefined, { maximumFractionDigits: d, minimumFractionDigits: 0 });
// The best figure in a row as shown, or null when every mode shows the same.
function bestOf(vals, better = "low", f = fmt) {
  const ok = vals.filter(v => v != null && !Number.isNaN(v));
  if (ok.length < 2 || new Set(ok.map(v => f(v))).size === 1) return null;
  return f((better === "high" ? Math.max : Math.min)(...ok));
}
const isBest = (v, best, f = fmt) => best != null && v != null && f(v) === best;
const get = (o, p) => p.split(".").reduce((a, k) => a == null ? a : a[k], o);
const tip = document.getElementById("tip");

function niceTicks(max, n = 4) {
  if (!(max > 0.02)) return [0, 1]; // nothing but zeros at the precision shown
  const raw = max / n, mag = Math.pow(10, Math.floor(Math.log10(raw)));
  const step = [1, 2, 2.5, 5, 10].map(s => s * mag).find(s => s >= raw);
  const out = []; for (let v = 0; v <= max + step * 0.001; v += step) out.push(+v.toFixed(10));
  if (out[out.length - 1] < max) out.push(out[out.length - 1] + step);
  return out;
}
const tickFmt = v => Math.abs(v) >= 10000 ? (v / 1000).toLocaleString() + "K" : v.toLocaleString();

function card(parentId, title, note) {
  const c = el("div", { class: "card" }, document.getElementById(parentId));
  el("h3", { text: title }, c);
  if (note) el("p", { class: "note", text: note }, c);
  return c;
}
function withTable(c, chartEl, headers, rows) {
  const tools = el("div", { class: "tools" }, c);
  const b = el("button", { class: "tv", type: "button", text: "Table" }, tools);
  const wrap = el("div", { class: "table-wrap hidden" }, c);
  const t = el("table", {}, wrap); const tr = el("tr", {}, el("thead", {}, t));
  headers.forEach(h => el("th", { text: h }, tr));
  const tb = el("tbody", {}, t);
  rows.forEach(r => { const row = el("tr", {}, tb); r.forEach(v => el("td", { text: v }, row)); });
  b.addEventListener("click", () => { const show = wrap.classList.contains("hidden"); wrap.classList.toggle("hidden", !show); chartEl.classList.toggle("hidden", show); b.textContent = show ? "Chart" : "Table"; });
}
function showTip(evt, title, rows) {
  tip.replaceChildren(); el("div", { class: "t", text: title }, tip);
  rows.forEach(([color, value, name]) => { const r = el("div", { class: "r" }, tip); const k = el("span", { class: "key-line" }, r); k.style.background = color; el("b", { text: value }, r); el("span", { text: name }, r); });
  tip.classList.remove("hidden");
  const x = evt.clientX + 14, y = evt.clientY + 14, w = tip.offsetWidth, h = tip.offsetHeight;
  tip.style.left = (x + w > innerWidth - 8 ? evt.clientX - w - 14 : x) + "px";
  tip.style.top = (y + h > innerHeight - 8 ? evt.clientY - h - 14 : y) + "px";
}
const hideTip = () => tip.classList.add("hidden");

// Horizontal bars, one per mode.
function barCard(parentId, title, unit, better, values, note, valueFmt) {
  const c = card(parentId, title, note || (better === "high" ? "Higher is better." : null));
  const ms = MODES.filter(m => values[m] != null);
  if (!ms.length) { el("p", { class: "note", text: "No data." }, c); return; }
  const f = valueFmt || (v => fmt(v) + (unit ? " " + unit : ""));
  const best = bestOf(ms.map(m => values[m]), better, f);
  const W = 440, rowH = 30, left = 176, right = 96, H = ms.length * rowH + 6;
  const svg = sv("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": title }, c);
  const max = Math.max(...ms.map(m => values[m]), 1e-9);
  const scale = v => (W - left - right) * v / max;
  sv("line", { x1: left, x2: left, y1: 0, y2: H - 4, class: "baseline" }, svg);
  ms.forEach((m, i) => {
    const y = i * rowH + 4, w = Math.max(1, scale(values[m]));
    const g = sv("g", { class: "bar-row", tabindex: 0 }, svg);
    sv("rect", { x: 0, y: y - 2, width: W, height: rowH, fill: "transparent" }, g);
    sv("text", { x: left - 10, y: y + 15, "text-anchor": "end", text: label(m).length > 30 ? label(m).slice(0, 29) + "…" : label(m) }, g);
    const r = Math.min(4, w / 2);
    sv("path", { class: "bar", fill: col(m), d: `M${left},${y + 3} h${w - r} a${r},${r} 0 0 1 ${r},${r} v${18 - 2 * r} a${r},${r} 0 0 1 -${r},${r} h-${w - r} z` }, g);
    const t = sv("text", { class: "val", x: left + w + 6, y: y + 16, text: f(values[m]) }, g);
    if (isBest(values[m], best, f)) sv("tspan", { dx: 6, fill: "var(--good)", "font-weight": 600, text: "✓ best" }, t);
    const show = e => showTip(e, title, [[col(m), f(values[m]), label(m)]]);
    g.addEventListener("pointermove", show); g.addEventListener("pointerleave", hideTip);
    g.addEventListener("focus", () => { const b = g.getBoundingClientRect(); show({ clientX: b.right, clientY: b.top }); }); g.addEventListener("blur", hideTip);
  });
  withTable(c, svg, ["Mode", title], ms.map(m => [label(m), f(values[m])]));
}

// Lines over the day, one per mode, one y-axis.
// opt.ticks: x positions to label, when xs is not a time of day. opt.dots: mark every point.
function lineCard(parentId, title, note, xs, seriesByMode, yFmt, xLabelFmt = clock, opt = {}) {
  const c = card(parentId, title, note);
  const W = 620, H = 220, L = 46, Rm = 12, T = 8, B = 26;
  const svg = sv("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": title }, c);
  const ms = MODES.filter(m => seriesByMode[m]);
  const ymax = Math.max(1e-9, ...ms.flatMap(m => seriesByMode[m].filter(v => v != null)));
  const ticks = niceTicks(ymax); const top = ticks[ticks.length - 1];
  const x0 = xs[0], x1 = xs[xs.length - 1] || 1;
  const X = x => L + (W - L - Rm) * (x - x0) / Math.max(1e-9, x1 - x0), Y = v => T + (H - T - B) * (1 - v / top);
  ticks.forEach(v => { sv("line", { x1: L, x2: W - Rm, y1: Y(v), y2: Y(v), class: v === 0 ? "baseline" : "gridline" }, svg); sv("text", { x: L - 6, y: Y(v) + 4, "text-anchor": "end", text: tickFmt(v) }, svg); });
  const hourStep = (x1 - x0) > 8 * 3600 ? 3 * 3600 : (x1 - x0) > 2 * 3600 ? 3600 : 900;
  const xTicks = opt.ticks || [];
  if (!opt.ticks) for (let t = Math.ceil(x0 / hourStep) * hourStep; t <= x1; t += hourStep) xTicks.push(t);
  for (const t of xTicks) sv("text", { x: X(t), y: H - 6, "text-anchor": "middle", text: xLabelFmt(t) }, svg);
  ms.forEach(m => {
    let d = "", pen = false;
    seriesByMode[m].forEach((v, i) => { if (v == null) { pen = false; return; } d += (pen ? "L" : "M") + X(xs[i]).toFixed(1) + "," + Y(v).toFixed(1); pen = true; });
    sv("path", { d, fill: "none", stroke: col(m), "stroke-width": 2, "stroke-linejoin": "round", "stroke-linecap": "round" }, svg);
    if (opt.dots) seriesByMode[m].forEach((v, i) => { if (v != null) sv("circle", { cx: X(xs[i]), cy: Y(v), r: 4, fill: col(m), stroke: "var(--surface-1)", "stroke-width": 2 }, svg); });
  });
  const hair = sv("line", { y1: T, y2: H - B, class: "xhair", visibility: "hidden" }, svg);
  const dots = ms.map(m => sv("circle", { r: 4, fill: col(m), stroke: "var(--surface-1)", "stroke-width": 2, visibility: "hidden" }, svg));
  const hit = sv("rect", { x: L, y: T, width: W - L - Rm, height: H - T - B, fill: "transparent", tabindex: 0 }, svg);
  const at = i => {
    hair.setAttribute("x1", X(xs[i])); hair.setAttribute("x2", X(xs[i])); hair.setAttribute("visibility", "visible");
    ms.forEach((m, k) => { const v = seriesByMode[m][i]; dots[k].setAttribute("visibility", v == null ? "hidden" : "visible"); if (v != null) { dots[k].setAttribute("cx", X(xs[i])); dots[k].setAttribute("cy", Y(v)); } });
    return ms.map(m => [col(m), seriesByMode[m][i] == null ? "–" : yFmt(seriesByMode[m][i]), label(m)]);
  };
  let cur = 0;
  hit.addEventListener("pointermove", e => {
    const b = svg.getBoundingClientRect(), px = (e.clientX - b.left) / b.width * W;
    const t = x0 + (px - L) / (W - L - Rm) * (x1 - x0);
    let i = 0, bd = Infinity; xs.forEach((x, k) => { const d = Math.abs(x - t); if (d < bd) { bd = d; i = k; } });
    cur = i; showTip(e, xLabelFmt(xs[i]), at(i));
  });
  const leave = () => { hideTip(); hair.setAttribute("visibility", "hidden"); dots.forEach(d => d.setAttribute("visibility", "hidden")); };
  hit.addEventListener("pointerleave", leave); hit.addEventListener("blur", leave);
  hit.addEventListener("keydown", e => {
    if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
    cur = Math.max(0, Math.min(xs.length - 1, cur + (e.key === "ArrowRight" ? 1 : -1)));
    const b = svg.getBoundingClientRect(); showTip({ clientX: b.left + X(xs[cur]) / W * b.width, clientY: b.top }, xLabelFmt(xs[cur]), at(cur)); e.preventDefault();
  });
  withTable(c, svg, [opt.ticks ? "Day" : "Time", ...ms.map(label)], xs.map((x, i) => [xLabelFmt(x), ...ms.map(m => seriesByMode[m][i] == null ? "–" : yFmt(seriesByMode[m][i]))]));
}

function tableCard(parentId, title, note, headers, rows, bestCols) {
  const c = card(parentId, title, note);
  const wrap = el("div", { class: "table-wrap" }, c);
  const t = el("table", {}, wrap); const tr = el("tr", {}, el("thead", {}, t));
  headers.forEach(h => el("th", { text: h }, tr));
  const tb = el("tbody", {}, t);
  rows.forEach(r => { const row = el("tr", {}, tb); r.forEach(v => { const td = el("td", {}, row); if (v && typeof v === "object") { td.textContent = v.text; if (v.best) { td.classList.add("best"); el("span", { class: "best-tag", text: "✓" }, td); } } else td.textContent = v; }); });
  return c;
}

__SCRIPT__</script>
</body>
</html>
"""

BODY = r"""<header class="band">
<span class="kicker">FEAR · Traffic test suite</span>
<h1 id="title"></h1>
<p class="sub" id="subtitle"></p>
<div class="settings" id="settings"></div>
<div class="legend" id="legend"></div>
<div id="failed"></div>
</header>
<main class="content">

<h2>Scoreboard</h2>
<p class="sub">The main measures side by side. The best mode on each row is highlighted and ticked.</p>
<div class="card table-wrap"><table class="scoreboard" id="scoreboard"></table></div>

<h2>Key results</h2>
<p class="sub">Each panel compares the modes on one measure. Shorter bars are better unless the panel says otherwise.</p>
<div class="grid" id="kpis"></div>

<h2>How sure the differences are</h2>
<p class="sub" id="surenote"></p>
<div class="grid wide" id="sure"></div>

<h2>Research statistics</h2>
<p class="sub" id="researchnote"></p>
<div class="grid wide" id="research"></div>

<h2>Through the day</h2>
<p class="sub">Five-minute averages from 05:00. Hover a chart (or focus it and use the arrow keys) to read every mode at that time.</p>
<div class="grid wide" id="series"></div>

<h2>Trips by the hour they were due to leave</h2>
<div class="grid wide" id="hourly"></div>

<h2>Emergency response</h2>
<p class="sub">Time from the call to the emergency vehicle reaching the incident. Emergency vehicles always get onto the road at once, so they never wait to leave.</p>
<div class="grid wide" id="emergency"></div>

<h2>By kind of trip</h2>
<div class="grid wide" id="groups"></div>

<h2>Bottlenecks</h2>
<p class="sub">Junctions where vehicles spent the most time queuing (crawling within 120 m of the junction), and roads with the most time spent below 35% of the speed limit. The heatmap shows where and when.</p>
<div class="grid wide" id="bottlenecks"></div>

<h2>The day that was simulated</h2>
<div class="grid wide" id="demand"></div>

<h2>Definitions</h2>
<div class="card"><dl class="defs" id="defs"></dl></div>
</main>
"""

SCRIPT = r"""// ---- header ----
const tr = R.testRun, st = R.settings;
document.getElementById("title").textContent = `${tr.day ? `Day ${tr.day} of a several-day test` : "Traffic test run"}, ${tr.startedAt.replace("T", " ")}`;
if (tr.day) { const a = el("a", { class: "btn", href: "../dashboard.html", text: "← All days" }); a.style.cssText = "display:inline-block;text-decoration:none;margin-bottom:10px"; document.getElementById("subtitle").before(a); }
document.getElementById("subtitle").textContent = `Simulated ${st.day} of a day planned with ${R.demand.trips.toLocaleString()} trips by ${R.demand.people.toLocaleString()} people, replayed under each signal-control mode. Same trips, same drivers, same map in every mode; only the signals differ.`;
const sets = document.getElementById("settings");
[["Engine", { fear: "FEAR", sumo: "SUMO" }[st.engine] || "FEAR"], ["Trips planned", R.demand.trips.toLocaleString()], ["Most on the road", st.maxVehicles ? st.maxVehicles.toLocaleString() : "no limit"], ["Area", st.city], ["Speed", st.speed === "max" ? "as fast as possible" : st.speed + "× real time"],
 ["Simulated", st.simulatedHours < 1 ? fmt(st.simulatedHours * 60, 0) + " min" : fmt(st.simulatedHours) + " h"], ["Computer time", tr.wallMinutes < 1 ? "under a minute" : fmt(tr.wallMinutes, 0) + " min"], ["Emergencies", R.demand.incidents], ["Seed", st.seed]]
  .forEach(([k, v]) => { const s = el("span", { class: "chip" }, sets); s.append(k + " "); el("b", { text: String(v) }, s); });
if (st.stoppedEarly) el("div", { class: "failed", text: `This run was stopped before the day was over: of ${fmt(st.plannedHours)} hours planned, every mode had simulated at least ${st.day}. The figures cover that time only, and trips still on the road then count as not arrived.` }, document.getElementById("failed"));
if (tr.failedModes.length) el("div", { class: "failed", text: "The simulation failed in: " + tr.failedModes.join(", ") + ". See engine.log in that mode's folder." }, document.getElementById("failed"));
const lg = document.getElementById("legend");
MODES.forEach(m => { const s = el("span", { class: "chip" }, lg); const k = el("span", { class: "key-box" }, s); k.style.background = col(m); s.append(label(m)); });

// ---- scoreboard ----
{
  const t = document.getElementById("scoreboard");
  const hr = el("tr", {}, el("thead", {}, t)); el("th", { text: "Measure" }, hr);
  MODES.forEach(m => { const th = el("th", {}, hr); const k = el("span", { class: "key-box" }, th); k.style.background = col(m); th.append(label(m)); });
  const tb = el("tbody", {}, t);
  const rows = [
    ["Average trip time", "avgTripMin", "low", v => fmt(v) + " min"],
    ["Average congestion time per trip", "avgCongestionMin", "low", v => fmt(v) + " min"],
    ["Average delay per trip", "avgDelayMin", "low", v => fmt(v) + " min"],
    ["Average red-light wait per trip", "avgRedWaitMin", "low", v => fmt(v) + " min"],
    ["Average wait to leave", "avgWaitToLeaveMin", "low", v => fmt(v) + " min"],
    ["Average speed", "avgSpeedKmh", "high", v => fmt(v) + " km/h"],
    ["Trips that arrived", "trips.arrivedShare", "high", v => fmt(v * 100) + "%"],
    ["Travel time index (1 = empty roads)", "travelTimeIndex", "low", v => fmt(v, 2)],
    ["Vehicle-hours lost", "hoursLost", "low", v => fmt(v, 0) + " h"],
    ["Average emergency response", "emergency.avgResponseMin", "low", v => fmt(v) + " min"],
    ["Emergency response, slowest 10%", "emergency.p90ResponseMin", "low", v => fmt(v) + " min"],
    ["Emergencies past their target", "emergency.missedShare", "low", v => fmt(v * 100) + "%"],
  ];
  rows.forEach(([name, path, better, f]) => {
    const vals = MODES.map(m => get(R.modes[m], path)); const ok = vals.filter(v => v != null);
    const best = bestOf(vals, better, f);
    const r = el("tr", {}, tb); el("td", { text: name + (better === "high" ? " (higher is better)" : "") }, r);
    vals.forEach(v => { const td = el("td", { text: v == null ? "–" : f(v) }, r); if (isBest(v, best, f)) { td.classList.add("best"); el("span", { class: "best-tag", text: "✓" }, td); } });
  });
}

// ---- key results ----
const M = R.modes;
const pick = p => Object.fromEntries(MODES.map(m => [m, get(M[m], p)]));
barCard("kpis", "Average trip time", "min", "low", pick("avgTripMin"), "Leaving to arriving, trips that arrived.");
barCard("kpis", "Average congestion time per trip", "min", "low", pick("avgCongestionMin"), "Time spent slower than 10 km/h.");
barCard("kpis", "Average emergency response", "min", "low", pick("emergency.avgResponseMin"), "Call to arrival at the incident.");
barCard("kpis", "Average delay per trip", "min", "low", pick("avgDelayMin"), "Trip time beyond the same route on empty roads.");
barCard("kpis", "Average red-light wait per trip", "min", "low", pick("avgRedWaitMin"));
barCard("kpis", "Trips that arrived", "", "high", pick("trips.arrivedShare"), "Share of the day's trips that reached their destination by the end. Higher is better.", v => fmt(v * 100) + "%");
barCard("kpis", "Average speed of arrived trips", "km/h", "high", pick("avgSpeedKmh"), "Distance over time on the road. Higher is better.");
barCard("kpis", "Average wait to leave", "min", "low", pick("avgWaitToLeaveMin"), "Trips due while there was no room to start: their road was full, or the limit on vehicles was reached.");
barCard("kpis", "Vehicle-hours lost", "h", "low", pick("hoursLost"), "Delay, congestion of unfinished trips and waiting to leave, added up.", v => fmt(v, 0) + " h");
barCard("kpis", "Emergency response, slowest 10%", "min", "low", pick("emergency.p90ResponseMin"));
{
  const pc = R.pairedComparison;
  barCard("kpis", "Same trips, every mode", "min", "low", pc.avgTripMin, `Average trip time of the ${pc.trips.toLocaleString()} trips that arrived in all modes: a like-for-like comparison.`);
}

// ---- how sure ----
const pText = p => p == null ? "too few" : p < 0.001 ? "<0.001" : p.toFixed(p < 0.1 ? 3 : 2);
const signed = (v, d = 2) => v == null ? "–" : (Math.abs(v) < 0.5 / 10 ** d ? "" : v > 0 ? "+" : "−") + fmt(Math.abs(v), d);
const clearCell = (v, better) => {
  if (!v) return "–";
  const good = better === "high" ? v.mean > 0 : v.mean < 0;
  if (v.p == null) return { text: "too few to say" };
  if ((v.sure ?? v.p) < 0.05) return { text: good ? "better" : "worse", best: good };
  return { text: v.p < 0.05 ? (good ? "perhaps better" : "perhaps worse") : "not clear" };
};
{
  const s = R.significance, note = document.getElementById("surenote"), box = document.getElementById("sure");
  if (!s || !s.comparisons.length) {
    note.textContent = s ? "Only one mode was simulated, so there is nothing to compare it with." : "This run was analysed before these figures were kept. Run testsuite/reports/analyze.py on it to add them.";
  } else {
    note.textContent = "Every mode drove the same trips and answered the same emergency calls, so they are compared pair by pair. p is the chance of a difference this big if two modes were really the same. The corrected p allows for comparing a dozen measures at once: below 0.05 the difference is marked better or worse. “Perhaps” means only the plain p is that low. One simulated day is one sample; more days make this firmer.";
    const same = s.sameTrips;
    if (same.trips) tableCard("sure", "The same trips in every mode", `The ${same.trips.toLocaleString()} ordinary trips that arrived in all modes. Averages per trip.`, ["", ...MODES.map(label)],
      s.measures.map(x => { const vals = MODES.map(m => same.modes[m][x.key]), f = v => fmt(v, 2), b = bestOf(vals, x.better, f); return [x.label + (x.unit ? ", " + x.unit : ""), ...vals.map(v => ({ text: f(v), best: isBest(v, b, f) }))]; }));
    s.comparisons.forEach(c => {
      const e = c.emergency, lines = (list, got) => (list || []).filter(x => got && got[x.key]).map(x => { const v = got[x.key]; return [x.label + (x.unit ? ", " + x.unit : ""), signed(v.mean), v.low == null ? "–" : `${signed(v.low)} to ${signed(v.high)}`, pText(v.p), pText(v.sure), clearCell(v, x.better)]; });
      const rows = [...lines(s.callMeasures, c.emergencies), ...lines(s.measures, c.measures)];
      tableCard("sure", `${label(c.mode)} minus ${label(c.against)}`, `${e ? e.pairs + " emergency calls" : "No emergency calls"} and ${c.trips.toLocaleString()} ordinary trips that arrived in both.`, ["", "Difference", "95% range", "p", "Corrected p", ""], rows);
    });
  }
}

// ---- research statistics ----
{
  const s = R.significance || {}, note = document.getElementById("researchnote"), per = s.perMode;
  note.textContent = "The measures of the FEAR-NCO study, and the travel time indexes used in traffic research, for this run. How sure the differences are stands in the tables above. "
    + "The study's own figures are under Research results: they come from another road network with ten emergencies at once, so they can't be compared with these one to one.";
  if (per) {
    const cell = (v, d, u = "") => !v ? "–" : fmt(v.mean, d) + u + (v.low == null ? "" : ` [${fmt(v.low, d)}, ${fmt(v.high, d)}]`);
    const row = (name, key, d, u) => [name, ...MODES.map(m => cell(per[m][key], d, u))];
    const planning = MODES.filter(m => (m === "nco" || m === "planner") && M[m].engine.emergencyMeetings != null), plan = MODES.includes("planner") ? M.planner.engine : null;
    const met = planning.length ? Math.max(...planning.map(m => M[m].engine.emergencyMeetings)) : null;
    const rows = [["Calls", ...MODES.map(m => String(M[m].emergency.calls))], row("Past their target", "missed", 1, "%"), row("The most urgent past their target", "missedTop", 1, "%"),
      row("Time past the target, min per call", "over", 2), row("Response time, min", "response", 2), row("Response against an empty road, times", "ratio", 2)];
    if (met != null) rows.push(["Two emergencies at one junction", ...MODES.map(m => planning.includes(m) ? fmt(M[m].engine.emergencyMeetings, 0) : "–")]);
    tableCard("research", "Emergencies", `Averages over the calls, with their 95% range in brackets. Targets: ${[8, 12, 16].map(x => fmt(x * (R.settings.targetScale || 1), R.settings.targetScale ? 1 : 0)).join(", ").replace(/, ([^,]*)$/, " and $1")} minutes by urgency.`, ["", ...MODES.map(label)], rows);
    if (plan && plan.plans) el("p", { class: "note", text: `The full planner made ${fmt(plan.plans, 0)} plans, ${fmt(plan.planMs, 1)} ms each on average and ${fmt(plan.worstPlanMs, 0)} ms at most. It sent emergency vehicles another way ${fmt(plan.plannedRoutes, 0)} times and settled ${fmt(plan.ordersSettled, 0)} orders at shared lights. The calls took ${fmt(plan.timeAgainstPlan, 2)} times as long as first planned.` }, document.querySelector("#research .card"));
    if (met != null && met < 10 && !(plan && plan.ordersSettled >= 10)) el("p", { class: "note", text: `${met ? `Only ${met} time${met === 1 ? "" : "s"}` : "Never"} in this run did two emergency vehicles need the same lights from different roads. Deciding who goes first is what sets FEAR-NCO apart, so this run hardly tests it. That takes many emergencies in heavy traffic, such as 60 an hour through the morning rush.` }, document.querySelector("#research .card"));
  }
  const line = (name, f) => [name, ...MODES.map(m => f(M[m]))], q = x => x.bottlenecks.longestQueue;
  tableCard("research", "Other traffic", "1.00 is an empty road. The planning time index is what 95% of trips stay below, the buffer index the spare time that takes on top of the average.", ["", ...MODES.map(label)],
    [line("Travel time index", x => fmt(x.travelTimeIndex, 2)), line("Planning time index", x => fmt(x.planningTimeIndex, 2)), line("Buffer index", x => x.bufferIndex == null ? "–" : fmt(x.bufferIndex * 100, 0) + "%"),
     line("Stops per trip", x => fmt(x.avgStops, 2)), line("Longest junction queue, vehicles (15 min average)", x => q(x) ? `${fmt(q(x).vehicles)} at ${q(x).at}` : "–")]);
}

// ---- through the day ----
const xs = M[MODES[0]].series.t;
const ser = k => Object.fromEntries(MODES.map(m => [m, M[m].series[k]]));
lineCard("series", "Vehicles on the road", null, xs, ser("onRoad"), v => fmt(v, 0));
lineCard("series", "Average speed of vehicles on the road", "km/h", xs, ser("avgSpeedKmh"), v => fmt(v) + " km/h");
lineCard("series", "Share of vehicles in congestion", "Slower than 10 km/h, in %.", xs, Object.fromEntries(MODES.map(m => [m, M[m].series.crawlingShare.map(v => v * 100)])), v => fmt(v) + "%");
lineCard("series", "Trips waiting to leave", "Due, but no room to start yet.", xs, ser("waitingToLeave"), v => fmt(v, 0));

// ---- hourly ----
const hrs = M[MODES[0]].byHour.map((h, i) => i * 3600);
const hour = k => Object.fromEntries(MODES.map(m => [m, M[m].byHour.map(h => h[k])]));
lineCard("hourly", "Average trip time", "Minutes, by the hour the trip was due to leave.", hrs, hour("avgTripMin"), v => fmt(v) + " min");
lineCard("hourly", "Average congestion time per trip", "Minutes below 10 km/h.", hrs, hour("avgCongestionMin"), v => fmt(v) + " min");
lineCard("hourly", "Trips arriving per hour", null, hrs, hour("arrivals"), v => fmt(v, 0));
lineCard("hourly", "Average delay per trip", "Minutes beyond empty-road time.", hrs, hour("avgDelayMin"), v => fmt(v) + " min");

// ---- emergency ----
{
  const c = card("emergency", "Response time per call", "Each dot is one call, by the time it came in. Hover for details.");
  const W = 620, H = 240, L = 46, Rm = 12, T = 8, B = 26;
  const svg = sv("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": "Response time per call" }, c);
  const all = MODES.flatMap(m => M[m].emergency.responses.map(r => ({ ...r, m })));
  const toSec = s => { const [h, mi] = s.split(":").map(Number); return h * 3600 + mi * 60 - DAY0; };
  const ticks = niceTicks(Math.max(1, ...all.map(r => r.responseMin))); const top = ticks[ticks.length - 1];
  const x1 = st.simulatedHours * 3600;
  const X = t => L + (W - L - Rm) * t / x1, Y = v => T + (H - T - B) * (1 - v / top);
  ticks.forEach(v => { sv("line", { x1: L, x2: W - Rm, y1: Y(v), y2: Y(v), class: v === 0 ? "baseline" : "gridline" }, svg); sv("text", { x: L - 6, y: Y(v) + 4, "text-anchor": "end", text: tickFmt(v) }, svg); });
  for (let t = 0; t <= x1; t += 3 * 3600) sv("text", { x: X(t), y: H - 6, "text-anchor": "middle", text: clock(t) }, svg);
  all.forEach(r => {
    const g = sv("g", { tabindex: 0 }, svg); const cx = X(toSec(r.callAt)), cy = Y(r.responseMin);
    sv("circle", { cx, cy, r: 12, fill: "transparent" }, g);
    sv("circle", { cx, cy, r: 4, fill: col(r.m), stroke: "var(--surface-1)", "stroke-width": 2 }, g);
    const show = e => showTip(e, `Call at ${r.callAt}, ${r.type}`, [[col(r.m), fmt(r.responseMin) + " min", label(r.m)]]);
    g.addEventListener("pointermove", show); g.addEventListener("pointerleave", hideTip);
  });
  withTable(c, svg, ["Call", "Vehicle", ...MODES.map(label)], (M[MODES[0]].emergency.responses).map(r => [r.callAt, r.type, ...MODES.map(m => { const x = M[m].emergency.responses.find(q => q.id === r.id); return x ? fmt(x.responseMin) : "not reached"; })]));
  const types = [...new Set(MODES.flatMap(m => Object.keys(M[m].emergency.byType)))];
  const rows = [["Calls", ...MODES.map(m => String(M[m].emergency.calls))], ["Reached the incident", ...MODES.map(m => String(M[m].emergency.reached))]];
  for (const [k, name] of [["avgResponseMin", "Average"], ["medianResponseMin", "Median"], ["p90ResponseMin", "Slowest 10%"], ["maxResponseMin", "Slowest"]]) {
    const vals = MODES.map(m => M[m].emergency[k]); const b = bestOf(vals);
    rows.push([name + " response, min", ...vals.map(v => ({ text: fmt(v), best: isBest(v, b) }))]);
  }
  types.forEach(t => { const vals = MODES.map(m => (M[m].emergency.byType[t] || {}).avgResponseMin); const b = bestOf(vals); rows.push([`${t}: average, min`, ...vals.map(v => ({ text: fmt(v), best: isBest(v, b) }))]); });
  tableCard("emergency", "Response summary", null, ["", ...MODES.map(label)], rows);
}

// ---- groups ----
function groupTable(title, key) {
  const names = [...new Set(MODES.flatMap(m => Object.keys(M[m][key])))].sort((a, b) => (M[MODES[0]][key][b] || {}).trips - (M[MODES[0]][key][a] || {}).trips);
  const rows = names.map(n => {
    const vals = MODES.map(m => (M[m][key][n] || {}).avgTripMin); const b = bestOf(vals);
    const cg = MODES.map(m => (M[m][key][n] || {}).avgCongestionMin);
    return [n + ` (${fmt((M[MODES[0]][key][n] || {}).trips, 0)})`, ...vals.map(v => ({ text: fmt(v), best: isBest(v, b) })), ...cg.map(v => fmt(v))];
  });
  tableCard("groups", title, "Average trip time, then average congestion time, in minutes. In brackets: trips that arrived in the first mode.", ["", ...MODES.map(m => "Trip · " + m), ...MODES.map(m => "Congestion · " + m)], rows);
}
groupTable("By purpose", "byPurpose");
groupTable("By vehicle type", "byVehicleType");

// ---- bottlenecks ----
MODES.forEach(m => {
  const b = M[m].bottlenecks;
  const c = tableCard("bottlenecks", "Junction queues: " + label(m), `${fmt(b.totalQueueVehicleHours, 0)} vehicle-hours queuing at junctions over the day.`,
    ["Junction", "Signal", "Vehicle-hours", "Worst 15 min", "Avg queue then"],
    b.junctions.map(j => [j.name, j.signal ? "yes" : "no", fmt(j.queueVehicleHours), j.worstAt, fmt(j.worstQueueVehicles)]));
  const k = el("span", { class: "key-box" }, c.querySelector("h3")); k.style.background = col(m); k.style.marginLeft = "8px";
});
MODES.forEach(m => {
  tableCard("bottlenecks", "Slowest roads: " + label(m), null, ["Road", "Type", "Length m", "Slow vehicle-hours", "Worst 15 min"],
    M[m].bottlenecks.roads.map(r => [r.name, r.highway, fmt(r.lengthM, 0), fmt(r.slowVehicleHours), r.worstAt]));
});

// ---- demand ----
{
  const exp = R.demand.expectedOnRoad || {};
  const hs = Object.keys(exp); const xsH = hs.map((h, i) => i * 3600);
  const planned = { [MODES[0]]: null };
  const c = card("demand", "Planned and actual vehicles on the road", "The plan's estimate (from typical speeds, before simulation) against what each mode carried at each hour.");
  const series = {}; MODES.forEach(m => series[m] = xsH.map(t => { const i = M[m].series.t.findIndex(x => x >= t); return i < 0 ? null : M[m].series.onRoad[i]; }));
  c.remove();
  lineCard("demand", "Vehicles on the road at each hour", "Compare with the plan in the table below.", xsH, series, v => fmt(v, 0));
  const rows = hs.map((h, i) => [h, fmt(exp[h], 0), ...MODES.map(m => fmt(series[m][i], 0))]);
  tableCard("demand", "Plan against simulation", "Planned: vehicles expected on the road from typical speeds. The rest: what each mode actually had.", ["Time", "Planned", ...MODES.map(label)], rows);
  const p = R.demand.purposes || {};
  tableCard("demand", "Trips in the plan", `${R.demand.trips.toLocaleString()} trips by ${R.demand.people.toLocaleString()} people in ${R.demand.city}. Return trips that would start after 23:00 were left out: ${fmt(R.demand.returnsAfterDayEnd, 0)}.`,
    ["Purpose", "Trips"], Object.entries(p).sort((a, b) => b[1] - a[1]).map(([k, v]) => [k, v.toLocaleString()]));
  tableCard("demand", "Vehicles in the plan", null, ["Vehicle", "Trips"], Object.entries(R.demand.vehicleCounts || {}).sort((a, b) => b[1] - a[1]).map(([k, v]) => [k, v.toLocaleString()]));
  const t = MODES.map(m => M[m].trips);
  tableCard("demand", "What became of the trips", null, ["", ...MODES.map(label)],
    [["Arrived", ...t.map(x => x.arrived.toLocaleString())], ["Still driving at the end", ...t.map(x => x.stillDriving.toLocaleString())],
     ["Never got onto the road", ...t.map(x => x.neverLeft.toLocaleString())], ["No route", ...t.map(x => x.noRoute.toLocaleString())],
     ["Vehicle-km driven", ...MODES.map(m => fmt(M[m].vehicleKm, 0))],
     ...(MODES.some(m => M[m].engine.advised) ? [["Drivers advised to leave a road free (and who did)", ...MODES.map(m => M[m].engine.advised ? `${fmt(M[m].engine.advised, 0)} (${fmt(M[m].engine.followedAdvice, 0)})` : "–")]] : []),
     ["Red lights run", ...MODES.map(m => fmt(M[m].engine.redEntries, 0))],
     ["Standoffs untangled (see Definitions)", ...MODES.map(m => fmt(M[m].engine.untangled, 0))]]);
}

// ---- definitions ----
const dl = document.getElementById("defs");
Object.entries(R.definitions || {}).forEach(([k, v]) => { el("dt", { text: k }, dl); el("dd", { text: v }, dl); });
"""


def page(title, body, script, results, css=""):
    """The shared frame and chart code around one page's own body and script
    (days.py draws the comparison of several days with it too)."""
    data = json.dumps(results, separators=(",", ":")).replace("</", "<\\/")
    return (PAGE.replace("__FONTS__", page_style.HEAD).replace("__CSS__", page_style.CSS + css).replace("__TITLE__", title)
            .replace("__BODY__", body).replace("__SCRIPT__", script).replace("__DATA__", data))


def write(run_dir, results):
    html = page(f"Traffic test run {results['testRun']['id']}", BODY, SCRIPT, results)
    path = os.path.join(run_dir, "dashboard.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    return path


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 1
    with open(os.path.join(sys.argv[1], "results.json"), encoding="utf-8") as f:
        print(write(sys.argv[1], json.load(f)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
