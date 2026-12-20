"""
Puts the days of a several-day test run together: results.json (every day's
seed and key figures, the averages, and how sure the differences between the
signal modes are) and dashboard.html (the same, drawn).

    python testsuite/reports/days.py testsuite/results/<run>     # redo it from the days' own results

Each day was the same for all modes, so the modes are compared day by day: the
difference from the first mode is worked out for every day, then averaged. Its
margin is the 95% confidence interval of that average (Student's t).
"""

import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import analyze  # noqa: E402
import dashboard  # noqa: E402
import significance  # noqa: E402

# 97.5% points of Student's t by degrees of freedom; 1.96 in the limit.
T975 = [None, 12.71, 4.30, 3.18, 2.78, 2.57, 2.45, 2.36, 2.31, 2.26, 2.23, 2.20, 2.18, 2.16, 2.14, 2.13, 2.12, 2.11,
        2.10, 2.09, 2.09, 2.08, 2.07, 2.07, 2.06, 2.06, 2.06, 2.05, 2.05, 2.05, 2.04]

HOURLY = ("arrivals", "avgTripMin", "avgCongestionMin", "avgDelayMin", "avgWaitToLeaveMin")
SERIES = ("onRoad", "avgSpeedKmh", "waitingToLeave", "crawlingShare")


def mean(v):
    return sum(v) / len(v)


def spread(v):
    m = mean(v)
    return math.sqrt(sum((x - m) ** 2 for x in v) / (len(v) - 1)) if len(v) > 1 else None


def finished_days(run_dir):
    """[(number, that day's results)] for every day that was completed. A day that was
    stopped half way would spoil the averages, so it only counts when there is no other."""
    days = saved_days(run_dir)
    return [d for d in days if not d[1]["settings"].get("stoppedEarly")] or days


def saved_days(run_dir):
    out = []
    for name in sorted(os.listdir(run_dir)):
        m = re.fullmatch(r"day-(\d+)", name)
        path = os.path.join(run_dir, name, "results.json")
        if m and os.path.exists(path):
            with open(path, encoding="utf-8") as f:
                out.append((int(m.group(1)), json.load(f)))
    return sorted(out, key=lambda d: d[0])


def average(lists):
    """Element by element over lists that may be of unequal length or hold None."""
    out = []
    for k in range(max(map(len, lists), default=0)):
        v = [x[k] for x in lists if k < len(x) and x[k] is not None]
        out.append(round(mean(v), 3) if v else None)
    return out


def combine(run_dir, settings):
    days = finished_days(run_dir)
    stopped = [(n, r["settings"]["day"]) for n, r in saved_days(run_dir) if r["settings"].get("stoppedEarly")]
    modes = [m for m in settings["modes"] if any(m in r["modes"] for _, r in days)]
    per_day = []
    for n, r in days:
        per_day.append({
            "day": n, "folder": f"day-{n:03d}", "seed": r["settings"]["seed"], "startedAt": r["testRun"]["startedAt"],
            "finishedAt": r["testRun"]["finishedAt"], "wallMinutes": r["testRun"]["wallMinutes"],
            "failedModes": r["testRun"]["failedModes"], "trips": r["demand"]["trips"], "people": r["demand"]["people"],
            "incidents": r["demand"]["incidents"],
            "metrics": {m: {path: analyze.get(r["modes"][m], path) for path, *_ in analyze.KEY_METRICS}
                        for m in modes if m in r["modes"]},
        })

    metrics = []
    for path, label, unit, better in analyze.KEY_METRICS:
        row = {"key": path, "label": label, "unit": unit, "better": better, "modes": {}, "difference": {}}
        values = {m: {d["day"]: d["metrics"][m][path] for d in per_day
                      if m in d["metrics"] and d["metrics"][m][path] is not None} for m in modes}
        for m in modes:
            v = list(values[m].values())
            if v:
                row["modes"][m] = {"mean": mean(v), "spread": spread(v), "min": min(v), "max": max(v), "days": len(v), "bestDays": 0}
        pick = max if better == "high" else min
        for d in per_day:
            todays = {m: values[m][d["day"]] for m in modes if d["day"] in values[m]}
            if len(todays) > 1 and len(set(todays.values())) > 1:
                top = pick(todays.values())
                for m, v in todays.items():
                    row["modes"][m]["bestDays"] += v == top
        if not row["modes"]:
            continue  # days analysed before this was measured
        for m in modes[1:]:
            diff = [values[m][k] - values[modes[0]][k] for k in values[m] if k in values[modes[0]]]
            if not diff:
                continue
            margin = None
            if len(diff) > 1:
                df = len(diff) - 1
                margin = (T975[df] if df < len(T975) else 1.96) * spread(diff) / math.sqrt(len(diff))
            row["difference"][m] = {"mean": mean(diff), "margin": margin, "days": len(diff),
                                    "sure": margin is not None and abs(mean(diff)) > margin}
        metrics.append(row)

    typical = {}
    for m in modes:
        rs = [r["modes"][m] for _, r in days if m in r["modes"]]
        longest = max((r["series"]["t"] for r in rs), key=len)
        typical[m] = {"t": longest, **{k: average([r["series"][k] for r in rs]) for k in SERIES},
                      "byHour": {k: average([[h[k] for h in r["byHour"]] for r in rs]) for k in HOURLY}}
    by = {row["key"]: row["modes"] for row in metrics}
    val = lambda key, m: round(by[key][m]["mean"], 2) if m in by[key] else None
    return {
        "kind": "days",
        "testRun": {"id": os.path.basename(os.path.normpath(run_dir)), "startedAt": per_day[0]["startedAt"],
                    "finishedAt": max(d["finishedAt"] for d in per_day),
                    "wallMinutes": round(sum(d["wallMinutes"] for d in per_day), 1),
                    "failedModes": sorted({m for d in per_day for m in d["failedModes"]})},
        "settings": settings,
        "days": per_day,
        "stoppedDay": {"day": stopped[-1][0], "hours": stopped[-1][1]} if stopped else None,  # left out of the averages
        # Averages over the days, named as in a single day's results.
        "modes": {m: {"label": next(r["modes"][m]["label"] for _, r in days if m in r["modes"]),
                      "avgTripMin": val("avgTripMin", m),
                      "emergency": {"avgResponseMin": val("emergency.avgResponseMin", m)}} for m in modes},
        "metrics": metrics,
        "typicalDay": typical,
        # Every day's emergency calls together, call by call.
        "emergencyCalls": significance.pool_calls([r["significance"] for _, r in days if "significance" in r], modes),
        "definitions": {
            **{k: analyze.DEFINITIONS[k] for k in ("Trip time", "Delay", "Congestion time", "Red-light wait", "Wait to leave",
                                                   "Vehicle-hours lost", "Response time", "Response target", "Travel time index", "Corrected p")},
            "± after an average": "How much single days differ from the average (one standard deviation).",
            "Difference": "Each mode minus the first one on the same day, averaged over the days, with its 95% confidence margin. "
                          "\"Clear\" means the margin does not reach zero, so the days agree that the mode really is better or worse. "
                          "It takes at least two days, and more days narrow the margin.",
        },
    }


BODY = r"""
<header class="band">
<span class="kicker">FEAR · Traffic test suite</span>
<h1 id="title"></h1>
<p class="sub" id="subtitle"></p>
<div class="settings" id="settings"></div>
<div class="legend" id="legend"></div>
<div id="failed"></div>
</header>
<main class="content">

<h2>Average over the days</h2>
<p class="sub" id="avgnote"></p>
<div class="card table-wrap"><table class="scoreboard" id="scoreboard"></table></div>

<h2>How sure the differences are</h2>
<p class="sub" id="diffnote"></p>
<div class="card table-wrap"><table class="scoreboard" id="differences"></table></div>

<div class="grid wide" id="calls" style="margin-top:18px"></div>

<h2>Day by day</h2>
<p class="sub">Every day has its own random seed: other people, trips and emergencies. Within a day, all modes get the same ones.</p>
<div class="grid wide" id="daily"></div>

<h2>The typical day</h2>
<p class="sub">The average of all days at each time of day.</p>
<div class="grid wide" id="typical"></div>

<h2>The days</h2>
<p class="sub">Open a day for its full dashboard or heatmap. The seed gives the same day again.</p>
<div class="card table-wrap"><table id="days"></table></div>

<h2>Definitions</h2>
<div class="card"><dl class="defs" id="defs"></dl></div>
</main>
"""

SCRIPT = r"""
const tr = R.testRun, st = R.settings, DAYS = R.days, N = DAYS.length;
const unitFmt = { share: v => fmt(v * 100) + "%", min: v => fmt(v) + " min", "km/h": v => fmt(v) + " km/h", h: v => fmt(v, 0) + " h", index: v => fmt(v, 2) };
const bare = { share: v => fmt(v * 100) + " points", min: v => fmt(v) + " min", "km/h": v => fmt(v) + " km/h", h: v => fmt(v, 0) + " h", index: v => fmt(v, 2) };
const days = n => n === 1 ? "1 day" : n + " days";
document.getElementById("title").textContent = `${days(N)} of traffic, from ${tr.startedAt.replace("T", " ")}`;
document.getElementById("subtitle").textContent = `Simulated ${st.day} on ${N === 1 ? "one day" : "each of " + days(N)}${N < st.days ? ` (of ${st.days} planned)` : ""}, under each signal-control mode.`;
const sets = document.getElementById("settings");
[["Engine", { fear: "FEAR", sumo: "SUMO" }[st.engine] || "FEAR"], ["Trips a day", st.tripsPerDay ? st.tripsPerDay.toLocaleString() : "enough for the peak"],
 ["Most on the road", st.maxVehicles ? st.maxVehicles.toLocaleString() : "no limit"], ["Area", st.city],
 ["Days", N < st.days ? `${N} of ${st.days}` : N], ["Computer time", tr.wallMinutes < 90 ? fmt(tr.wallMinutes, 0) + " min" : fmt(tr.wallMinutes / 60) + " h"]]
  .forEach(([k, v]) => { const s = el("span", { class: "chip" }, sets); s.append(k + " "); el("b", { text: String(v) }, s); });
if (R.stoppedDay) {
  const p = el("p", { class: "failed", text: DAYS.some(d => d.day === R.stoppedDay.day) ? `The run was stopped during day ${R.stoppedDay.day}: the figures cover only ${R.stoppedDay.hours} of it. ` : `The run was stopped during day ${R.stoppedDay.day}. Its results, for ${R.stoppedDay.hours}, are not part of the averages. ` }, document.getElementById("failed"));
  el("a", { href: `day-${String(R.stoppedDay.day).padStart(3, "0")}/dashboard.html`, text: "Open that day" }, p);
}
if (tr.failedModes.length) el("div", { class: "failed", text: "On some days the simulation failed in: " + tr.failedModes.join(", ") + ". Those days are left out of that mode's averages." }, document.getElementById("failed"));
const modeKey = (m, parent) => { const k = el("span", { class: "key-box" }, parent); k.style.background = col(m); parent.append(label(m)); };
MODES.forEach(m => modeKey(m, el("span", { class: "chip" }, document.getElementById("legend"))));
const head = (t, names) => { const r = el("tr", {}, el("thead", {}, t)); el("th", { text: "Measure" }, r); names.forEach(m => modeKey(m, el("th", {}, r))); return el("tbody", {}, t); };
const named = row => row.label + (row.better === "high" ? " (higher is better)" : "");

// ---- averages ----
document.getElementById("avgnote").textContent = N > 1
  ? "The average day under each mode, ± how much single days differ from it. The best average is highlighted, with the number of days that mode was best on."
  : "Only one day so far, so there is nothing to average yet.";
{
  const tb = head(document.getElementById("scoreboard"), MODES);
  R.metrics.forEach(row => {
    const f = unitFmt[row.unit], cells = MODES.map(m => row.modes[m]);
    const best = bestOf(cells.map(c => c && c.mean), row.better, f);
    const r = el("tr", {}, tb); el("td", { text: named(row) }, r);
    cells.forEach(c => {
      const td = el("td", { text: c ? f(c.mean) : "–" }, r);
      if (!c) return;
      if (c.spread != null) el("span", { class: "pm", text: " ± " + bare[row.unit](c.spread).replace(/ .*/, "") }, td);
      if (isBest(c.mean, best, f)) { td.classList.add("best"); el("span", { class: "best-tag", text: "✓" }, td); }
      if (N > 1) el("div", { class: "under", text: `best on ${c.bestDays} of ${c.days}` }, td);
    });
  });
}

// ---- differences ----
{
  const others = MODES.slice(1), t = document.getElementById("differences");
  document.getElementById("diffnote").textContent = others.length
    ? `Each mode minus “${label(MODES[0])}” on the same day, averaged, with its 95% margin. ${N > 1 ? "A difference is clear when the margin does not reach zero." : "With one day there is no margin: add days to see whether the difference holds."}`
    : "Only one mode was simulated, so there is nothing to compare it with.";
  if (!others.length) t.parentElement.classList.add("hidden");
  else {
    const tb = head(t, others);
    R.metrics.forEach(row => {
      const r = el("tr", {}, tb); el("td", { text: named(row) }, r);
      others.forEach(m => {
        const d = row.difference[m], td = el("td", {}, r);
        if (!d) { td.textContent = "–"; return; }
        const f = bare[row.unit], better = row.better === "high" ? d.mean > 0 : d.mean < 0;
        const size = f(Math.abs(d.mean));
        td.textContent = (/^0( |$)/.test(size) ? "" : d.mean > 0 ? "+" : "−") + size;
        if (d.margin != null) el("span", { class: "pm", text: " ± " + f(d.margin).replace(/ .*/, "") }, td);
        el("div", { class: "under" + (d.sure ? better ? " good" : " bad" : ""), text: d.margin == null ? "one day only" : d.sure ? (better ? "✓ clearly better" : "✗ clearly worse") : "not clear" }, td);
      });
    });
  }
}

// ---- emergency calls of all days ----
if ((R.emergencyCalls || []).length) {
  const s = (v, d = 2) => v == null ? "–" : (v > 0 ? "+" : v < 0 ? "−" : "") + fmt(Math.abs(v), d);
  tableCard("calls", "Emergency response, call by call", `All days together: the same ${R.emergencyCalls[0].pairs.toLocaleString()} calls under both modes, in minutes. p is the chance of a difference this big if the two were really the same; the corrected p allows for comparing two measures.`,
    ["", "", "Difference", "95% range", "p", "Corrected p", ""], R.emergencyCalls.flatMap(c => [["Response, min", c, "faster", "slower"], ["Past their target, % points", c.missed, "fewer", "more"]].filter(x => x[1]).map(([what, v, good, bad]) => {
      const p = x => x == null ? "too few" : x < 0.001 ? "<0.001" : x.toFixed(3), sure = v.sure ?? v.p;
      return [`${label(c.mode)} minus ${label(c.against)}`, what, s(v.mean), v.low == null ? "–" : `${s(v.low)} to ${s(v.high)}`, p(v.p), p(v.sure),
        v.p == null ? "too few to say" : sure >= 0.05 ? "not clear" : { text: v.mean < 0 ? good : bad, best: v.mean < 0 }];
    })));
}

// ---- day by day ----
const byDay = path => Object.fromEntries(MODES.map(m => [m, DAYS.map(d => d.metrics[m] ? d.metrics[m][path] : null)]));
const dayX = DAYS.map((d, i) => i), dayName = i => DAYS[i] ? "Day " + DAYS[i].day : "";
const every = Math.ceil(N / 12);
R.metrics.forEach(row => {
  const f = unitFmt[row.unit], k = row.unit === "share" ? 100 : 1, v = byDay(row.key);
  lineCard("daily", row.label, row.better === "high" ? "Higher is better." : null, dayX,
    Object.fromEntries(MODES.map(m => [m, v[m].map(x => x == null ? null : x * k)])), x => f(x / k), dayName,
    { ticks: dayX.filter(i => i % every === 0), dots: N <= 40 });
});

// ---- typical day ----
const T = R.typicalDay, first = T[MODES[0]];
const ser = (k, f = v => v) => Object.fromEntries(MODES.map(m => [m, T[m][k].map(v => v == null ? null : f(v))]));
const hour = k => Object.fromEntries(MODES.map(m => [m, T[m].byHour[k]]));
const hrs = first.byHour.arrivals.map((_, i) => i * 3600);
lineCard("typical", "Vehicles on the road", null, first.t, ser("onRoad"), v => fmt(v, 0));
lineCard("typical", "Average speed of vehicles on the road", "km/h", first.t, ser("avgSpeedKmh"), v => fmt(v) + " km/h");
lineCard("typical", "Share of vehicles in congestion", "Slower than 10 km/h, in %.", first.t, ser("crawlingShare", v => v * 100), v => fmt(v) + "%");
lineCard("typical", "Trips waiting to leave", "Due, but no room to start yet.", first.t, ser("waitingToLeave"), v => fmt(v, 0));
lineCard("typical", "Average trip time", "Minutes, by the hour the trip was due to leave.", hrs, hour("avgTripMin"), v => fmt(v) + " min");
lineCard("typical", "Trips arriving per hour", null, hrs, hour("arrivals"), v => fmt(v, 0));

// ---- the days ----
{
  const t = document.getElementById("days"), r = el("tr", {}, el("thead", {}, t));
  ["Day", "Open", "Seed", "Trips", "Emergencies"].forEach(h => el("th", { text: h }, r));
  ["Avg trip", "Arrived"].forEach(h => MODES.forEach(m => { const k = el("span", { class: "key-box", title: label(m) }, el("th", {}, r)); k.style.background = col(m); k.after(" " + h); }));
  el("th", { text: "Computer" }, r);
  const tb = el("tbody", {}, t);
  DAYS.forEach(d => {
    const row = el("tr", {}, tb), m = (k, p) => d.metrics[k] ? d.metrics[k][p] : null;
    const cell = v => el("td", { text: String(v) }, row);
    cell(d.day);
    const td = el("td", {}, row);
    el("a", { href: d.folder + "/dashboard.html", text: "Dashboard" }, td); td.append(" · "); el("a", { href: d.folder + "/heatmap.html", text: "Heatmap" }, td);
    [d.seed, d.trips.toLocaleString(), d.incidents, ...MODES.map(k => fmt(m(k, "avgTripMin")) + " min"),
     ...MODES.map(k => { const v = m(k, "trips.arrivedShare"); return v == null ? "–" : fmt(v * 100) + "%"; }), fmt(d.wallMinutes, d.wallMinutes < 10 ? 1 : 0) + " min"].forEach(cell);
  });
}

// ---- definitions ----
const dl = document.getElementById("defs");
Object.entries(R.definitions).forEach(([k, v]) => { el("dt", { text: k }, dl); el("dd", { text: v }, dl); });
"""

EXTRA_CSS = """
.pm { color: var(--text-secondary); font-weight: 400; }
td.best .pm { color: inherit; }
.under { font-size: 11.5px; color: var(--text-secondary); }
td.best .under { color: inherit; }
.under.good { color: var(--good); font-weight: 700; }
.under.bad { color: var(--danger); font-weight: 700; }
a { color: var(--accent); font-weight: 600; }
"""


def write(run_dir, settings):
    results = combine(run_dir, settings)
    with open(os.path.join(run_dir, "dashboard.html"), "w", encoding="utf-8") as f:
        f.write(dashboard.page(f"Traffic test, {len(results['days'])} days", BODY, SCRIPT, results, EXTRA_CSS))
    tmp = os.path.join(run_dir, "results.json.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(results, f, indent=1)
    os.replace(tmp, os.path.join(run_dir, "results.json"))
    return results


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 1
    with open(os.path.join(sys.argv[1], "results.json"), encoding="utf-8") as f:
        settings = json.load(f)["settings"]
    print(f"{len(write(sys.argv[1], settings)['days'])} days")
    return 0


if __name__ == "__main__":
    sys.exit(main())
