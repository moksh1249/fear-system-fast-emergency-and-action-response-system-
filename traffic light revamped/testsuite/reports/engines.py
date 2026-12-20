"""
Compares the two engines of a test run that used both: FEAR's own and SUMO.
Writes engines.json and engines.html into the run's folder.

    python testsuite/reports/engines.py testsuite/results/<run>

Both drove the same trips on the same map under the same signal rules, each
with its own drivers. Two questions:

  do they agree on the traffic?      vehicles on the road and speed through the
                                     day, and which roads and junctions are busy
  do they agree on the signal modes? each mode's change against the first one,
                                     on FEAR's engine and on SUMO

The second matters most: a mode that wins on both engines does not owe it to
one simulator's way of driving.
"""

import json
import math
import os
import shutil
import sys
from datetime import datetime

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analyze  # noqa: E402
import dashboard  # noqa: E402
import days as multiday  # noqa: E402
import partial  # noqa: E402

ENGINES = {"fear": "FEAR engine", "sumo": "SUMO"}
SUMO_FOLDER = "sumo"  # SUMO's results within the run folder; FEAR's are in the run folder itself


def ranks(v):
    order = sorted(range(len(v)), key=v.__getitem__)
    out, i = [0.0] * len(v), 0
    while i < len(order):
        j = i
        while j + 1 < len(order) and v[order[j + 1]] == v[order[i]]:
            j += 1
        for k in range(i, j + 1):
            out[order[k]] = (i + j) / 2
        i = j + 1
    return out


def correlation(a, b):
    n = len(a)
    if n < 3:
        return None
    ma, mb = sum(a) / n, sum(b) / n
    va, vb = sum((x - ma) ** 2 for x in a), sum((y - mb) ** 2 for y in b)
    if va <= 0 or vb <= 0:
        return None
    return sum((x - ma) * (y - mb) for x, y in zip(a, b)) / math.sqrt(va * vb)


def places(folder):
    """Per road: vehicle-hours on it; per junction: vehicle-hours queuing. Keyed by their ids on the map."""
    summary, way, jct = analyze.load_heat(folder)
    h, bins = summary["heat"], summary["bins"]
    use = {w: sum(way[i * bins * 2:(i + 1) * bins * 2:2]) / 3600 for i, w in enumerate(h["ways"])}
    queue = {j["id"]: sum(jct[i * bins:(i + 1) * bins]) / 3600 for i, j in enumerate(h["junctions"])}
    return use, queue


def agree(a, b, top=20):
    """How alike two {place: amount} are. Over every place on the map: leaving out
    those neither engine used would make the rest look less alike than they are."""
    keys = [k for k in a if k in b]
    x, y = [a[k] for k in keys], [b[k] for k in keys]
    best = lambda d: set(sorted(keys, key=lambda k: -d[k])[:top])
    r = correlation(ranks(x), ranks(y))
    return {"places": sum(a[k] > 0 or b[k] > 0 for k in keys), "rank": r and round(r, 3), "top": top, "sameInTop": len(best(a) & best(b))}


def day_pairs(run_dir):
    """[(day number or None, FEAR's folder, SUMO's folder)] for the days both finished."""
    sumo = os.path.join(run_dir, SUMO_FOLDER)
    fear_days = {n for n, _ in multiday.finished_days(run_dir)}
    if not fear_days:
        return [(None, run_dir, sumo)] if all(os.path.exists(os.path.join(d, "results.json")) for d in (run_dir, sumo)) else []
    sumo_days = {n for n, _ in multiday.finished_days(sumo)} if os.path.isdir(sumo) else set()
    return [(n, os.path.join(run_dir, f"day-{n:03d}"), os.path.join(sumo, f"day-{n:03d}")) for n in sorted(fear_days & sumo_days)]


def mean(v):
    v = [x for x in v if x is not None]
    return sum(v) / len(v) if v else None


def same_hours(run_dir, n, folders, res):
    """A run that was stopped left the engines at different times of the day, as SUMO is slower.
    The one that got further is then taken back to where the other was, in a copy."""
    hours = [r["settings"]["simulatedHours"] for r in res]
    if abs(hours[0] - hours[1]) < 1e-6:
        return
    k, until = (0 if hours[0] > hours[1] else 1), min(hours)
    longer, settings = res[k], {**res[k]["settings"], "simulatedHours": until, "day": res[1 - k]["settings"]["day"]}
    copy, modes = os.path.join(run_dir, ".compare", str(n or 1)), list(longer["modes"])
    partial.copy(folders[k], modes, copy)
    for m in modes:
        partial.cut(os.path.join(copy, m), until * 3600)
    start = datetime.fromisoformat(longer["testRun"]["startedAt"])
    res[k] = analyze.analyze(copy, modes, {m: longer["modes"][m]["label"] for m in modes}, settings, longer["demand"], start, start, 0)
    folders[k] = copy


def combine(run_dir):
    try:
        return compare(run_dir)
    finally:
        shutil.rmtree(os.path.join(run_dir, ".compare"), ignore_errors=True)


def compare(run_dir):
    pairs = day_pairs(run_dir)
    if not pairs:
        return None
    days = []
    for n, *folders in pairs:
        res = []
        for d in folders:
            with open(os.path.join(d, "results.json"), encoding="utf-8") as f:
                res.append(json.load(f))
        same_hours(run_dir, n, folders, res)
        days.append((n, folders, res))
    first = days[0][2][0]
    modes = [m for m in first["modes"] if all(m in r["modes"] for _, _, res in days for r in res)]
    if not modes:
        return None

    metrics = []
    for path, label, unit, better in analyze.KEY_METRICS:
        row = {"key": path, "label": label, "unit": unit, "better": better, "values": {}, "change": {}}
        for e, name in enumerate(ENGINES):
            value = {m: [analyze.get(res[e]["modes"][m], path) for _, _, res in days] for m in modes}
            row["values"][name] = {m: mean(value[m]) for m in modes}
            row["change"][name] = {m: mean([a - b if None not in (a, b) else None for a, b in zip(value[m], value[modes[0]])]) for m in modes[1:]}
        metrics.append(row)

    sure = {}  # how sure each engine is of the change in the emergency response and the same trips' time
    for e, name in enumerate(ENGINES):
        sure[name] = {}
        for c in days[0][2][e].get("significance", {}).get("comparisons", []) if len(days) == 1 else []:
            if c["against"] == modes[0]:
                sure[name][c["mode"]] = {"emergency": c["emergency"], "tripMin": c["measures"].get("tripMin")}

    series, roads = {}, {}
    for m in modes:
        runs = [[res[e]["modes"][m]["series"] for _, _, res in days] for e in range(2)]
        series[m] = {"t": max((s["t"] for e in runs for s in e), key=len),
                     **{k: {name: multiday.average([s[k] for s in runs[e]]) for e, name in enumerate(ENGINES)} for k in ("onRoad", "avgSpeedKmh")}}
        found = []
        for _, (a, b), _ in days:
            (ua, qa), (ub, qb) = places(os.path.join(a, m)), places(os.path.join(b, m))
            found.append((agree(ua, ub), agree(qa, qb)))
        line = {}
        for k in ("onRoad", "avgSpeedKmh"):
            xy = [(x, y) for x, y in zip(*series[m][k].values()) if x is not None and y is not None]
            r = correlation(*map(list, zip(*xy))) if xy else None
            line[k] = r and round(r, 3)
        roads[m] = {"roads": {k: mean([f[0][k] for f in found]) for k in found[0][0]}, "junctions": {k: mean([f[1][k] for f in found]) for k in found[0][1]}, "through": line}
    return {"kind": "engines", "testRun": {"id": os.path.basename(os.path.normpath(run_dir)), "startedAt": first["testRun"]["startedAt"]},
            "settings": first["settings"], "days": len(days), "trips": mean([res[0]["demand"]["trips"] for _, _, res in days]),
            "modes": {k: {"label": v} for k, v in ENGINES.items()},  # what the page's charts tell apart
            "signals": {m: first["modes"][m]["label"] for m in modes}, "metrics": metrics, "sure": sure, "series": series, "places": roads}


BODY = r"""
<header class="band">
<span class="kicker">FEAR · Traffic test suite</span>
<h1>Do the two engines agree?</h1>
<p class="sub" id="subtitle"></p>
<div class="legend" id="legend"></div>
</header>
<main class="content">

<h2>The signal modes, on each engine</h2>
<p class="sub" id="modenote"></p>
<div class="grid wide" id="change"></div>

<h2>The figures themselves</h2>
<p class="sub">Both engines ran the same trips on the same roads. They drive differently, so the figures are not expected to be equal.</p>
<div class="card table-wrap"><table class="scoreboard" id="figures"></table></div>

<h2>Through the day</h2>
<p class="sub">Each signal mode on both engines. Hover a chart to read both.</p>
<div class="grid wide" id="series"></div>

<h2>The same busy places?</h2>
<p class="sub">Rank agreement says whether both engines put the roads (or junctions) in the same order, from most to least used: 1 is the same order, 0 is no relation.</p>
<div class="grid wide" id="places"></div>

<h2>How the engines differ</h2>
<div class="card"><dl class="defs" id="defs"></dl></div>
</main>
"""

SCRIPT = r"""
const SIGNALS = Object.keys(R.signals), sig = m => R.signals[m], base = SIGNALS[0];
document.getElementById("subtitle").textContent = `${Math.round(R.trips).toLocaleString()} trips${R.days > 1 ? ` a day, ${R.days} days` : ""}, ${R.settings.city}, simulated on FEAR's own engine and on SUMO, the traffic simulator most published studies use.${R.settings.stoppedEarly || R.settings.day !== "05:00-23:00" ? ` Compared over ${R.settings.day}.` : ""}`;
MODES.forEach(m => { const s = el("span", { class: "chip" }, document.getElementById("legend")); const k = el("span", { class: "key-box" }, s); k.style.background = col(m); s.append(label(m)); });
const units = { share: [100, "%", 1], min: [1, " min", 2], "km/h": [1, " km/h", 1], h: [1, " h", 0], index: [1, "", 2] };
const show = (v, u) => v == null ? "–" : fmt(v * units[u][0], units[u][2]) + units[u][1];
const diff = (v, u) => v == null ? "–" : (Math.abs(v * units[u][0]) < 0.5 / 10 ** units[u][2] ? "" : v > 0 ? "+" : "−") + show(Math.abs(v), u);

// ---- each mode's change ----
if (SIGNALS.length < 2) document.getElementById("modenote").textContent = "Only one signal mode was simulated, so there is no change to compare.";
else {
  let same = 0, all = 0;
  SIGNALS.slice(1).forEach(m => {
    const rows = R.metrics.map(x => {
      const [a, b] = MODES.map(e => x.change[e][m]);
      // Under 2% of the figure itself, or too small to show: no real change.
      const [smallA, smallB] = MODES.map(e => { const v = Math.abs(x.change[e][m] || 0); return v < 0.02 * Math.abs(x.values[e][base] || 0) || parseFloat(show(v, x.unit)) === 0; });
      const good = v => x.better === "high" ? v > 0 : v < 0;
      let verdict;
      if (a == null || b == null) verdict = "–";
      else if (smallA && smallB) verdict = "both: hardly any";
      else if (smallA || smallB) { verdict = `only ${smallA ? "SUMO" : "FEAR"} changes`; all++; }
      else { all++; if (good(a) === good(b)) { same++; verdict = { text: good(a) ? "both better" : "both worse", best: good(a) }; } else verdict = "they disagree"; }
      return [x.label, diff(a, x.unit), diff(b, x.unit), verdict];
    });
    const c = tableCard("change", `${sig(m)}, against ${sig(base)}`, null, ["", ...MODES.map(label), ""], rows);
    const s = MODES.map(e => (R.sure[e] || {})[m]).map(x => x && x.emergency && x.emergency.p);
    if (s.every(p => p != null)) el("p", { class: "note", text: `Emergency response: p = ${s.map((p, i) => `${p < 0.001 ? "<0.001" : p.toFixed(3)} on ${label(MODES[i])}`).join(", ")}.` }, c).style.marginTop = "10px";
  });
  document.getElementById("modenote").textContent = `Each mode's change against ${sig(base)}. Changes under 2% count as hardly any. Of the ${all} figures that change by more, the engines agree on ${same}. A result that holds on both does not depend on one simulator's way of driving.`;
}

// ---- figures ----
{
  const t = document.getElementById("figures"), h = el("thead", {}, t), r1 = el("tr", {}, h), r2 = el("tr", {}, h);
  el("th", { text: "Measure" }, r1); el("th", {}, r2);
  SIGNALS.forEach(m => { el("th", { text: sig(m), colspan: 2 }, r1); MODES.forEach(e => { const th = el("th", {}, r2), k = el("span", { class: "key-box" }, th); k.style.background = col(e); th.append(e === "fear" ? "FEAR" : "SUMO"); }); });
  const tb = el("tbody", {}, t);
  R.metrics.forEach(x => { const r = el("tr", {}, tb); el("td", { text: x.label }, r); SIGNALS.forEach(m => MODES.forEach(e => el("td", { text: show(x.values[e][m], x.unit) }, r))); });
}

// ---- through the day ----
SIGNALS.forEach(m => {
  const s = R.series[m];
  lineCard("series", "Vehicles on the road: " + sig(m), null, s.t, s.onRoad, v => fmt(v, 0));
  lineCard("series", "Average speed: " + sig(m), "km/h", s.t, s.avgSpeedKmh, v => fmt(v) + " km/h");
});

// ---- places ----
const two = v => v == null ? "–" : v.toFixed(2);
tableCard("places", "Roads, by time vehicles spent on them", null, ["", "Rank agreement", "Busiest 20 in common", "Roads used"],
  SIGNALS.map(m => { const p = R.places[m].roads; return [sig(m), two(p.rank), fmt(p.sameInTop, 0) + " of " + p.top, fmt(p.places, 0)]; }));
tableCard("places", "Junctions, by time spent queuing", null, ["", "Rank agreement", "Longest 20 in common", "Junctions with a queue"],
  SIGNALS.map(m => { const p = R.places[m].junctions; return [sig(m), two(p.rank), fmt(p.sameInTop, 0) + " of " + p.top, fmt(p.places, 0)]; }));
tableCard("places", "Through the day", "Correlation of the two lines in the charts above: 1 means they rise and fall together.", ["", "Vehicles on the road", "Average speed"],
  SIGNALS.map(m => { const p = R.places[m].through; return [sig(m), two(p.onRoad), two(p.avgSpeedKmh)]; }));

const dl = document.getElementById("defs");
[["Driving", "FEAR's drivers may sit anywhere across the road and squeeze past each other; SUMO's keep to lanes. SUMO's use its standard model (Krauss) with the same vehicle sizes, headways and speeds."],
 ["Routes", "Both start on the quickest way and look for a better one on the road: FEAR's every 30 seconds, SUMO's every 3 minutes. Both change only for a gain of 15% or so."],
 ["Signals", "The same timetable, the same rule for following the queues and the same rules for emergencies. FEAR changes a green once the junction is empty; on SUMO it takes 3 s of yellow and 1 s of red."],
 ["Standoffs", "FEAR moves a vehicle on after 2 to 5 minutes in a standoff nobody can leave, SUMO after 5 minutes of standing still."],
 ["Trip ends", "On SUMO a trip starts and ends at the nearest junction or cut in the road, up to about 50 m from its place."]]
  .forEach(([k, v]) => { el("dt", { text: k }, dl); el("dd", { text: v }, dl); });
"""


def write(run_dir):
    """Returns the page's path, or None when the run has no day on both engines."""
    data = combine(run_dir)
    if not data:
        return None
    with open(os.path.join(run_dir, "engines.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    path = os.path.join(run_dir, "engines.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(dashboard.page("Do the two engines agree?", BODY, SCRIPT, data))
    return path


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    print(write(sys.argv[1]) or "this run has no day simulated on both engines")
