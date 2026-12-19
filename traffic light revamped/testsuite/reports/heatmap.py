"""
Writes heatmap.html for one test run: where the traffic was, every 15
minutes of the day, under each signal mode, side by side on the same map.

    python testsuite/reports/heatmap.py testsuite/results/<run>

Views:
  Congestion       vehicles per km crawling (below 35% of the speed limit)
  Traffic          vehicles per km, moving or not
  Junction queues  average number of vehicles queuing at each junction
  Change           congestion in each mode minus the first mode: where it got
                   better (blue) or worse (red)

All maps share one colour scale per view, so the same colour means the same
amount in every mode. Drag or use two fingers on a touchpad to pan, scroll or
pinch to zoom (the maps move together),
hover a road or junction to read its values in every mode. The lists under
the maps are the worst places at the chosen time.
"""

import base64
import json
import math
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from analyze import MapNames, load_heat  # noqa: E402
import page_style  # noqa: E402

PAGE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Traffic heatmap __RUN__</title>
__FONTS__
<style>
__CSS__
.controls { display: flex; flex-wrap: wrap; align-items: center; gap: 10px 16px; padding: 10px clamp(14px, 3vw, 36px); position: sticky; top: 0; z-index: 2;
  background: var(--page); border-bottom: 3px solid var(--ink); }
.controls label { display: inline-flex; align-items: center; gap: 8px; font-weight: 700; }
.controls select { padding: 5px 10px; font-size: 13px; }
.btn { padding: 6px 14px; font-size: 13px; }
.btn.play { background: var(--accent); color: #fff; }
input[type=range] { width: min(40vw, 460px); accent-color: var(--accent); }
.time { font-weight: 700; font-variant-numeric: tabular-nums; min-width: 10em; background: var(--highlight); color: #1a1a2e; border: 2px solid var(--ink); border-radius: 6px; padding: 3px 9px; box-shadow: 2px 2px 0 var(--shadow); }
.maps { display: grid; gap: 18px; grid-template-columns: repeat(auto-fit, minmax(340px, 1fr)); padding: 18px clamp(14px, 3vw, 36px) 40px; }
.card h2 { font-size: 15px; margin: 0 0 8px; }
.card h2::before { display: none; }
canvas { width: 100%; aspect-ratio: 1 / 1; display: block; border: 2px solid var(--ink); border-radius: 6px; cursor: grab; touch-action: none; }
canvas.dragging { cursor: grabbing; }
.total { color: var(--text-secondary); font-size: 12.5px; margin: 8px 0 6px; }
.legend { display: flex; align-items: center; gap: 10px; color: var(--text-secondary); font-size: 12.5px; }
.ramp { width: 200px; height: 12px; border: 2px solid var(--ink); border-radius: 4px; }
.tip .n { color: var(--text-secondary); }
</style>
</head>
<body>
<div class="viz-root">
<header class="band">
<span class="kicker">FEAR · Traffic test suite</span>
<h1>Where the traffic was</h1>
<p class="sub" id="sub"></p>
</header>
<div class="controls">
  <label>Show <select id="view">
    <option value="slow">Congestion (crawling vehicles per km)</option>
    <option value="all">Traffic (vehicles per km)</option>
    <option value="queue">Junction queues (vehicles)</option>
    <option value="diff">Change in congestion against the first mode</option>
  </select></label>
  <button id="play" class="btn play" type="button">▶ Play</button>
  <input id="slider" type="range" min="-1" value="-1" step="1" aria-label="Time of day">
  <span class="time" id="time"></span>
  <span class="legend"><span id="lmin"></span><span class="ramp" id="ramp"></span><span id="lmax"></span></span>
  <button id="reset" class="btn" type="button">Reset view</button>
</div>
<div class="maps" id="maps"></div>
</div>
<div class="tip hidden" id="tip"></div>
<script>
const D = __DATA__;
const MODES = D.modes.map(m => m.key);
const BINS = D.bins, BIN = D.binSec, NW = D.ways.length, NJ = D.junctions.length;
const b64 = s => { const b = atob(s), u = new Uint8Array(b.length); for (let i = 0; i < b.length; i++) u[i] = b.charCodeAt(i); return new Float32Array(u.buffer); };
const heat = D.modes.map(m => ({ way: b64(m.way), jct: b64(m.jct) }));
const css = getComputedStyle(document.querySelector(".viz-root"));
const cssv = n => getComputedStyle(document.querySelector(".viz-root")).getPropertyValue(n).trim();
const dark = () => { const t = document.documentElement.getAttribute("data-theme"); return t ? t === "dark" : matchMedia("(prefers-color-scheme: dark)").matches; };
// Sequential blue (one hue, light to dark) and a blue/red diverging scale with a grey middle.
const SEQ = ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"];
const SEQ_DARK = ["#0e3d7e", "#1757ac", "#2370cd", "#338ced", "#6aabf1", "#9dc8f7", "#cce3fd"];
const DIV = ["#1757ac", "#519ced", "#b6d5f8", "#efefef", "#f7b3b3", "#eb6263", "#b52b2c"];
const DIV_DARK = ["#6aabf1", "#2370cd", "#1b3f6b", "#383838", "#6b2b2b", "#c84a4b", "#f19494"];
const hex = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
function ramp(stops, t) {
  t = Math.max(0, Math.min(1, t)); const x = t * (stops.length - 1), i = Math.min(stops.length - 2, Math.floor(x)), f = x - i;
  const a = hex(stops[i]), b = hex(stops[i + 1]); return `rgb(${a.map((v, k) => Math.round(v + (b[k] - v) * f)).join(",")})`;
}
const clock = s => { s = Math.round(D.dayStartSec + s); return String(Math.floor(s / 3600) % 24).padStart(2, "0") + ":" + String(Math.floor(s % 3600 / 60)).padStart(2, "0"); };
const fmt = (v, d = 1) => v == null ? "–" : Number(v).toLocaleString(undefined, { maximumFractionDigits: d });

// ---- values ----
const lenKm = D.ways.map(w => Math.max(0.02, w.len / 1000));
function wayVal(mi, w, bin, slow) {
  const a = heat[mi].way; let s = 0;
  if (bin < 0) { for (let b = 0; b < BINS; b++) s += a[(w * BINS + b) * 2 + (slow ? 1 : 0)]; return s / (BINS * BIN) / lenKm[w]; }
  return a[(w * BINS + bin) * 2 + (slow ? 1 : 0)] / BIN / lenKm[w];
}
function jctVal(mi, j, bin) {
  const a = heat[mi].jct; let s = 0;
  if (bin < 0) { for (let b = 0; b < BINS; b++) s += a[j * BINS + b]; return s / (BINS * BIN); }
  return a[j * BINS + bin] / BIN;
}
// Shared scale per view: the 98th percentile of all non-zero values, all modes, all times.
function pctl(vals, p) { if (!vals.length) return 1; vals.sort((a, b) => a - b); return vals[Math.min(vals.length - 1, Math.floor(vals.length * p))]; }
const SCALE = {};
{
  const s = [], a = [], q = [], d = [];
  for (let mi = 0; mi < MODES.length; mi++) for (let b = 0; b < BINS; b++) {
    for (let w = 0; w < NW; w++) { const v = wayVal(mi, w, b, true); if (v > 0) s.push(v); const u = wayVal(mi, w, b, false); if (u > 0) a.push(u); if (mi > 0) { const x = Math.abs(v - wayVal(0, w, b, true)); if (x > 0) d.push(x); } }
    for (let j = 0; j < NJ; j++) { const v = jctVal(mi, j, b); if (v > 0) q.push(v); }
  }
  SCALE.slow = pctl(s, 0.98); SCALE.all = pctl(a, 0.98); SCALE.queue = pctl(q, 0.98); SCALE.diff = pctl(d, 0.98);
}

// ---- view ----
let bin = -1, view = "slow";
const bbox = D.bbox; let cam = null;
function resetCam() { const cx = (bbox[0] + bbox[2]) / 2, cy = (bbox[1] + bbox[3]) / 2, span = Math.max(bbox[2] - bbox[0], bbox[3] - bbox[1]) * 1.04; cam = { cx, cy, span }; }
resetCam();
const cards = [];
const mapsEl = document.getElementById("maps");
D.modes.forEach((m, mi) => {
  const card = document.createElement("div"); card.className = "card"; mapsEl.appendChild(card);
  const h = document.createElement("h2"); const k = document.createElement("span"); k.className = "key-box"; k.style.background = `var(--series-${["default", "emergency", "density"].indexOf(m.key) + 1 || mi + 1})`; h.append(k, m.label); card.appendChild(h);
  const cv = document.createElement("canvas"); cv.setAttribute("role", "img"); cv.setAttribute("aria-label", "Traffic map: " + m.label); card.appendChild(cv);
  const total = document.createElement("div"); total.className = "total"; card.appendChild(total);
  const table = document.createElement("table"); card.appendChild(table);
  cards.push({ cv, total, table, mi });
});

function toScreen(c, x, y) { const W = c.cv.width, s = W / cam.span; return [(x - cam.cx) * s + W / 2, -(y - cam.cy) * s + W / 2]; }
function draw() {
  const isDark = dark(), seq = isDark ? SEQ_DARK : SEQ, div = isDark ? DIV_DARK : DIV;
  const road = cssv("--road"), surf = cssv("--surface-1");
  for (const c of cards) {
    const dpr = devicePixelRatio || 1, W = Math.round(c.cv.clientWidth * dpr);
    if (c.cv.width !== W) { c.cv.width = W; c.cv.height = W; }
    const g = c.cv.getContext("2d"); g.fillStyle = surf; g.fillRect(0, 0, W, W);
    g.lineCap = "round"; g.lineJoin = "round";
    const path = w => { const p = D.ways[w].pts; g.beginPath(); for (let i = 0; i < p.length; i += 2) { const [x, y] = toScreen(c, p[i], p[i + 1]); i ? g.lineTo(x, y) : g.moveTo(x, y); } };
    g.strokeStyle = road; g.lineWidth = 1.2 * dpr;
    for (let w = 0; w < NW; w++) { path(w); g.stroke(); }
    if (view === "queue") {
      g.lineWidth = 0;
      const order = [...Array(NJ).keys()].map(j => [j, jctVal(c.mi, j, bin)]).filter(x => x[1] > 0.05).sort((a, b) => a[1] - b[1]);
      for (const [j, v] of order) {
        const t = v / SCALE.queue, [x, y] = toScreen(c, D.junctions[j].x, D.junctions[j].y);
        g.beginPath(); g.arc(x, y, (3 + 9 * Math.sqrt(Math.min(1.5, t))) * dpr, 0, 7);
        g.fillStyle = ramp(seq, 0.15 + 0.85 * Math.min(1, t)); g.fill(); g.strokeStyle = surf; g.lineWidth = 2 * dpr; g.stroke();
      }
    } else {
      const items = [];
      for (let w = 0; w < NW; w++) {
        let v;
        if (view === "diff") { if (c.mi === 0) continue; v = wayVal(c.mi, w, bin, true) - wayVal(0, w, bin, true); if (Math.abs(v) < SCALE.diff * 0.03) continue; }
        else { v = wayVal(c.mi, w, bin, view === "slow"); if (v <= 0.001) continue; }
        items.push([w, v]);
      }
      items.sort((a, b) => Math.abs(a[1]) - Math.abs(b[1]));
      for (const [w, v] of items) {
        const t = view === "diff" ? v / SCALE.diff : v / SCALE[view];
        g.strokeStyle = view === "diff" ? ramp(div, 0.5 + 0.5 * Math.max(-1, Math.min(1, t))) : ramp(seq, 0.12 + 0.88 * Math.min(1, t));
        g.lineWidth = (1.6 + 3.2 * Math.min(1, Math.abs(t))) * dpr; path(w); g.stroke();
      }
      if (view === "diff" && c.mi === 0) { g.fillStyle = cssv("--text-secondary"); g.font = `${13 * dpr}px system-ui`; g.fillText("The first mode is the baseline for the change view.", 12 * dpr, 24 * dpr); }
    }
    lists(c);
  }
  const t = document.getElementById("time");
  t.textContent = bin < 0 ? "Whole run (average)" : `${clock(bin * BIN)}–${clock((bin + 1) * BIN)}`;
  const r = document.getElementById("ramp"), lo = document.getElementById("lmin"), hi = document.getElementById("lmax");
  if (view === "diff") { r.style.background = `linear-gradient(90deg, ${div.join(",")})`; lo.textContent = "better −" + fmt(SCALE.diff); hi.textContent = "+" + fmt(SCALE.diff) + " worse"; }
  else { r.style.background = `linear-gradient(90deg, ${seq.join(",")})`; lo.textContent = "0"; hi.textContent = fmt(SCALE[view]) + (view === "queue" ? " vehicles or more" : " per km or more"); }
}

function lists(c) {
  c.table.replaceChildren();
  const tr = c.table.insertRow(); const th = (t) => { const e = document.createElement("th"); e.textContent = t; tr.appendChild(e); };
  if (view === "queue" || view === "diff" && c.mi === 0) {
    let sum = 0; const top = [];
    for (let j = 0; j < NJ; j++) { const v = jctVal(c.mi, j, bin); sum += v; if (v > 0) top.push([j, v]); }
    top.sort((a, b) => b[1] - a[1]);
    c.total.textContent = `${fmt(sum, 0)} vehicles queuing at junctions on average${bin < 0 ? " over the run" : " in these 15 minutes"}.`;
    th("Worst junctions"); th("Queue");
    top.slice(0, 6).forEach(([j, v]) => { const r = c.table.insertRow(); r.insertCell().textContent = D.junctions[j].name + (D.junctions[j].signal ? " (signal)" : ""); r.insertCell().textContent = fmt(v); });
    return;
  }
  const slow = view !== "all"; let sum = 0; const top = [];
  for (let w = 0; w < NW; w++) {
    const v = view === "diff" ? wayVal(c.mi, w, bin, true) - wayVal(0, w, bin, true) : wayVal(c.mi, w, bin, slow);
    sum += v * lenKm[w]; if (v !== 0) top.push([w, v * lenKm[w]]);
  }
  top.sort((a, b) => Math.abs(b[1]) - Math.abs(a[1]));
  c.total.textContent = view === "diff" ? `${sum >= 0 ? "+" : ""}${fmt(sum, 0)} crawling vehicles across the map compared with the first mode.`
    : `${fmt(sum, 0)} ${slow ? "crawling vehicles" : "vehicles"} on the map on average${bin < 0 ? " over the run" : " in these 15 minutes"}.`;
  th(view === "diff" ? "Biggest changes" : "Worst roads"); th(view === "diff" ? "Change (vehicles)" : slow ? "Crawling vehicles" : "Vehicles");
  top.slice(0, 6).forEach(([w, v]) => { const r = c.table.insertRow(); r.insertCell().textContent = D.ways[w].name; r.insertCell().textContent = (view === "diff" && v > 0 ? "+" : "") + fmt(v); });
}

// ---- interaction ----
const slider = document.getElementById("slider"); slider.max = BINS - 1;
slider.addEventListener("input", () => { bin = +slider.value; draw(); });
document.getElementById("view").addEventListener("change", e => { view = e.target.value; draw(); });
document.getElementById("reset").addEventListener("click", () => { resetCam(); draw(); });
let timer = null; const play = document.getElementById("play");
play.addEventListener("click", () => {
  if (timer) { clearInterval(timer); timer = null; play.textContent = "▶ Play"; return; }
  play.textContent = "❚❚ Pause"; if (bin < 0 || bin >= BINS - 1) bin = -1;
  timer = setInterval(() => { bin++; if (bin >= BINS) { clearInterval(timer); timer = null; play.textContent = "▶ Play"; bin = BINS - 1; } slider.value = bin; draw(); }, 450);
});
matchMedia("(prefers-color-scheme: dark)").addEventListener("change", draw);
addEventListener("resize", draw);
const tip = document.getElementById("tip");
// A wheel turns in whole notches, straight up or down; two fingers on a
// touchpad send small steps in any direction. Same test as the map's
// (front-end/js/core/map-core.js).
let wheelKind = "", wheelAt = -1e9;
function twoFingers(e) {
  const fresh = e.timeStamp - wheelAt > 250; wheelAt = e.timeStamp;
  if (fresh) wheelKind = e.deltaMode || (!e.deltaX && e.wheelDeltaY && e.wheelDeltaY % 120 === 0) ? "wheel" : "fingers";
  else if (e.deltaX && e.deltaY) wheelKind = "fingers";
  return wheelKind === "fingers";
}
cards.forEach(c => {
  let drag = null;
  c.cv.addEventListener("pointerdown", e => { drag = { x: e.clientX, y: e.clientY }; c.cv.setPointerCapture(e.pointerId); c.cv.classList.add("dragging"); });
  c.cv.addEventListener("pointerup", () => { drag = null; c.cv.classList.remove("dragging"); });
  c.cv.addEventListener("pointermove", e => {
    const rect = c.cv.getBoundingClientRect(), k = cam.span / rect.width;
    if (drag) { cam.cx -= (e.clientX - drag.x) * k; cam.cy += (e.clientY - drag.y) * k; drag = { x: e.clientX, y: e.clientY }; draw(); tip.classList.add("hidden"); return; }
    const wx = cam.cx + (e.clientX - rect.left - rect.width / 2) * k, wy = cam.cy - (e.clientY - rect.top - rect.height / 2) * k;
    hover(e, wx, wy, 12 * k);
  });
  c.cv.addEventListener("pointerleave", () => tip.classList.add("hidden"));
  c.cv.addEventListener("wheel", e => {
    e.preventDefault(); const rect = c.cv.getBoundingClientRect(), k = cam.span / rect.width;
    const pinch = e.ctrlKey && Math.abs(e.deltaY) < 50;
    if (!e.ctrlKey && twoFingers(e)) { cam.cx += e.deltaX * k; cam.cy -= e.deltaY * k; draw(); return; }
    const wx = cam.cx + (e.clientX - rect.left - rect.width / 2) * k, wy = cam.cy - (e.clientY - rect.top - rect.height / 2) * k;
    const f = Math.exp(e.deltaY * (pinch ? 0.01 : 0.0015)); cam.span = Math.max(150, Math.min(cam.span * f, 4 * Math.max(bbox[2] - bbox[0], bbox[3] - bbox[1])));
    const k2 = cam.span / rect.width; cam.cx = wx - (e.clientX - rect.left - rect.width / 2) * k2; cam.cy = wy + (e.clientY - rect.top - rect.height / 2) * k2; draw();
  }, { passive: false });
});
function segDist(px, py, ax, ay, bx, by) { const dx = bx - ax, dy = by - ay, l = dx * dx + dy * dy; let t = l ? ((px - ax) * dx + (py - ay) * dy) / l : 0; t = Math.max(0, Math.min(1, t)); return Math.hypot(px - ax - t * dx, py - ay - t * dy); }
function hover(e, x, y, tol) {
  let best = null, bd = tol;
  if (view === "queue") for (let j = 0; j < NJ; j++) { const d = Math.hypot(D.junctions[j].x - x, D.junctions[j].y - y); if (d < bd) { bd = d; best = { j }; } }
  else for (let w = 0; w < NW; w++) { const p = D.ways[w].pts; for (let i = 2; i < p.length; i += 2) { const d = segDist(x, y, p[i - 2], p[i - 1], p[i], p[i + 1]); if (d < bd) { bd = d; best = { w }; } } }
  if (!best) { tip.classList.add("hidden"); return; }
  tip.replaceChildren();
  const t = document.createElement("div"); t.className = "t"; t.textContent = best.j != null ? D.junctions[best.j].name : D.ways[best.w].name; tip.appendChild(t);
  const unit = best.j != null ? "vehicles queuing" : view === "all" ? "vehicles per km" : "crawling per km";
  D.modes.forEach((m, mi) => {
    const v = best.j != null ? jctVal(mi, best.j, bin) : wayVal(mi, best.w, bin, view !== "all");
    const r = document.createElement("div"); r.className = "r";
    const k = document.createElement("span"); k.className = "key-line"; k.style.background = `var(--series-${["default", "emergency", "density"].indexOf(m.key) + 1 || mi + 1})`;
    const b = document.createElement("b"); b.textContent = fmt(v);
    const n = document.createElement("span"); n.className = "n"; n.textContent = m.label;
    r.append(k, b, n); tip.appendChild(r);
  });
  const u = document.createElement("div"); u.className = "n"; u.style.color = "var(--text-secondary)"; u.style.marginTop = "4px";
  u.textContent = unit + (bin < 0 ? ", whole-run average" : ", " + clock(bin * BIN) + "–" + clock((bin + 1) * BIN)); tip.appendChild(u);
  tip.classList.remove("hidden");
  const px = e.clientX + 14, py = e.clientY + 14;
  tip.style.left = (px + tip.offsetWidth > innerWidth - 8 ? e.clientX - tip.offsetWidth - 14 : px) + "px";
  tip.style.top = (py + tip.offsetHeight > innerHeight - 8 ? e.clientY - tip.offsetHeight - 14 : py) + "px";
}
document.getElementById("sub").textContent = `Test run ${D.run}. ${D.modes.length} signal modes on the same day of traffic. Each road shows the average over 15 minutes; drag the slider or press Play to watch the day. Drag, or slide two fingers on a touchpad, to pan; scroll or pinch to zoom. The maps move together. Hover a road for its values in every mode.`;
draw();
</script>
</body>
</html>
"""


def write(run_dir, modes=None, labels=None):
    results_path = os.path.join(run_dir, "results.json")
    labels = labels or {}
    if not labels and os.path.exists(results_path):
        with open(results_path, encoding="utf-8") as f:
            labels = {m: v["label"] for m, v in json.load(f)["modes"].items()}
    if modes is None:
        modes = [m for m in ("default", "emergency", "density") if os.path.exists(os.path.join(run_dir, m, "heat.bin"))]
    names = MapNames(run_dir)
    loaded = [(m, *load_heat(os.path.join(run_dir, m))) for m in modes]
    if not loaded:
        raise SystemExit("no engine reports (heat.bin) in " + run_dir)
    summary = loaded[0][1]
    way_ids, junctions, bins = summary["heat"]["ways"], summary["heat"]["junctions"], summary["bins"]

    loaded_way = [way for _, _, way, _ in loaded]
    ways, keep = [], []
    xs, ys = [], []
    for i, wid in enumerate(way_ids):
        w = names.ways.get(wid)
        if not w:
            continue
        pts = []
        used = any(any(a[i * bins * 2:(i + 1) * bins * 2]) for a in loaded_way)
        for nid in w.get("nodes") or []:
            n = names.nodes.get(nid)
            if n:
                pts += [round(n["x"], 1), round(n["y"], 1)]
                if used:
                    xs.append(n["x"]); ys.append(n["y"])
        if len(pts) < 4:
            continue
        name, hw = names.road(wid)
        ways.append({"name": name, "len": round(names.length_m(wid), 1), "pts": pts})
        keep.append(i)

    def pack(arr):
        return base64.b64encode(arr.tobytes()).decode("ascii")

    from array import array
    data_modes = []
    for m, s, way, jct in loaded:
        if s["heat"]["ways"] != way_ids or s["bins"] != bins:
            raise SystemExit("the modes' reports do not share a road layout - were they run on different maps?")
        w2 = array("f")
        for i in keep:
            w2.extend(way[i * bins * 2:(i + 1) * bins * 2])
        data_modes.append({"key": m, "label": labels.get(m, m), "way": pack(w2), "jct": pack(jct)})

    data = {
        "run": "/".join(os.path.normpath(os.path.abspath(run_dir)).split(os.sep)[-2 if os.path.basename(os.path.normpath(run_dir)).startswith("day-") else -1:]),
        "dayStartSec": 5 * 3600, "bins": bins, "binSec": summary["binSec"],
        "bbox": [min(xs), min(ys), max(xs), max(ys)] if xs else [0, 0, 1, 1],
        "ways": ways,
        "junctions": [{"name": names.junction(j["id"]), "x": round(j["x"], 1), "y": round(j["y"], 1), "signal": j["signal"]}
                      for j in junctions],
        "modes": data_modes,
    }
    html = PAGE.replace("__FONTS__", page_style.HEAD).replace("__CSS__", page_style.CSS).replace("__RUN__", data["run"]).replace("__DATA__", json.dumps(data, separators=(",", ":")).replace("</", "<\\/"))
    path = os.path.join(run_dir, "heatmap.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(html)
    return path


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 1
    print(write(sys.argv[1]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
