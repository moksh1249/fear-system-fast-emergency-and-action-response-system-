"""
Draws the research results page of the control room's Test suite panel
(index.html here) from the results in fear_nco/results/.

    python testsuite/research/build_page.py

What each result is and how it was made: fear_nco/README.md.
"""

import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
STUDY = os.path.join(HERE, "fear_nco")
sys.path[:0] = [STUDY, os.path.join(HERE, "..", "reports")]

import dashboard  # noqa: E402
import significance  # noqa: E402
import study  # noqa: E402

TRAFFIC = {1.0: "Normal traffic", 1.4: "Heavy traffic (40% more)"}
METHODS = [  # the simple rules with their best-known setting, 2 junctions ahead; 1 and 3 are in the table
    ("none-ft", "Fixed timings, no priority"),
    ("none-mp", "Adaptive, no priority"),
    ("greedy-ft", "Fixed timings, nearest first"),
    ("greedy-mp-1", "Adaptive, nearest first, 1 ahead"),
    ("greedy-mp", "Adaptive, nearest first, 2 ahead"),
    ("greedy-mp-3", "Adaptive, nearest first, 3 ahead"),
    ("urgent-mp-1", "Adaptive, most urgent first, 1 ahead"),
    ("urgent-mp", "Adaptive, most urgent first, 2 ahead"),
    ("urgent-mp-3", "Adaptive, most urgent first, 3 ahead"),
    ("nco", "FEAR-NCO"),
]
PARTS = {"nco-joint": "Routes chosen before the signals", "nco-divert": "No advice to drivers", "nco-regret": "Most urgent always first",
         "nco-wake": "Ignore queues left behind", "nco-lead": "Always the same green lead", "nco-ledger": "No giving back lost green",
         "nco-hold": "No holding back of cars", "nco-commit": "Free to change its mind late", "nco": "Complete FEAR-NCO"}
GHAZIABAD = [  # file, mode, name
    ("", "default", "Fixed timings"), ("", "emergency", "Fixed + emergency priority"),
    ("", "density", "Adaptive + emergency priority"), ("", "nco", "FEAR-NCO"),
    ("_warning", "density+300", "Adaptive, drivers warned 300 m ahead"), ("_warning", "density+600", "Adaptive, drivers warned 600 m ahead"),
    ("_standby", "default@2", "Fixed timings, 2 standby points"), ("_standby", "density@2", "Adaptive, 2 standby points"),
]
LENGTH = 4500  # s simulated, as in ghaziabad.py


def spread(x, digits=2):
    m, lo, hi = study.interval(x)
    return [round(m, digits), round(lo, digits), round(hi, digits)]


def sumo_study():
    by = {(r["method"], r["seed"], r["number"], r["scale"]): r for r in study.load("main") + study.load("simple") if not r["incident"]}
    out = []
    for scale, name in TRAFFIC.items():
        rows, got = [], {}
        for m, _ in METHODS:
            ref = "ft-ref" if m.endswith("ft") else "mp-ref"
            got[m] = {s: {**study.measures(by[m, s, 10, scale], by[ref, s, 0, scale]), "delay": by[m, s, 10, scale]["car_delay"]}
                      for s in study.SEEDS if (m, s, 10, scale) in by}
        for m, label in METHODS:
            x = got[m]
            rows.append({"key": m, "label": label, **{k: spread([v[k] for v in x.values()]) for k in ("late", "extra", "delay", "ratio", "queue")},
                         "p": {k: None if m == "nco" else round(study.sign_flip([got["nco"][s][k] - x[s][k] for s in x]), 4) for k in ("late", "delay")},
                         "diff": {k: None if m == "nco" else spread([got["nco"][s][k] - x[s][k] for s in x]) for k in ("late", "delay")}})
        out.append({"name": name, "runs": len(got["nco"]), "rows": rows})
    return out


def variants(part, names, base, scale=1.4):
    refs = {r["seed"]: r for r in study.load("main") if r["method"] == "mp-ref" and r["scale"] == scale}
    got = {}
    for r in study.load(part):
        got.setdefault(r["method"] if part == "parts" else r["key"][5], {})[r["seed"]] = study.measures(r, refs[r["seed"]])
    return [{"key": str(k), "label": label, "late": spread([v["late"] for v in got[k].values()]), "extra": spread([v["extra"] for v in got[k].values()]),
             "p": None if k == base else [round(study.sign_flip([got[k][s][q] - got[base][s][q] for s in got[k]]), 4) for q in ("late", "extra")]}
            for k, label in names.items() if k in got]


def ghaziabad():
    """The same calls and the same ordinary trips under every mode, over all days."""
    runs, names = {}, {}
    for file, mode, name in GHAZIABAD:
        path = os.path.join(study.OUT, f"ghaziabad{file}.json")
        if os.path.exists(path):
            with open(path) as f:
                for r in json.load(f):
                    if r["mode"] == mode:
                        runs[mode, r["seed"]] = r
                        names[mode] = name
    if not names:
        return None
    modes = list(names)
    seeds = sorted({s for _, s in runs})
    modes = [m for m in modes if all((m, s) in runs for s in seeds)]
    took, rows = {}, []
    same = [(s, i) for s in seeds for i in runs[modes[0], s]["others"] if all(i in runs[m, s]["others"] for m in modes)]
    minutes = lambda m, s, i: runs[m, s]["others"][i][0] / 60
    for m in modes:
        calls = [(s, c) for s in seeds for c in runs[m, s]["calls"]]
        took[m] = {(s, c["id"]): (c["response"] if c["response"] >= 0 else LENGTH - c["due"]) / 60 for s, c in calls}
        late = [took[m][s, c["id"]] > 4 + 4 * c["urgency"] for s, c in calls]
        t = sorted(took[m].values())
        rows.append({"key": m, "label": names[m], "response": spread(t), "p90": round(t[int(0.9 * len(t))], 2), "late": round(100 * sum(late) / len(late), 1),
                     "finished": round(100 * sum(runs[m, s]["arrived"] for s in seeds) / sum(runs[m, s]["planned"] for s in seeds), 1),
                     "trip": round(sum(minutes(m, *k) for k in same) / len(same), 2)})
    diffs = []
    for a, b in [(m, "default") for m in modes if m != "default"] + [(m, "density") for m in modes if m.startswith("density") and m != "density" or m == "nco"]:
        if b not in modes:
            continue
        per_day = [[minutes(a, s, i) - minutes(b, s, i) for d, i in same if d == s] for s in seeds]
        diffs.append({"a": a, "b": b, "response": significance.tidy(significance.verdict([took[a][k] - took[b][k] for k in took[a]])),
                      "tripByDay": [round(sum(d) / len(d), 2) for d in per_day]})
    return {"days": len(seeds), "calls": len(took[modes[0]]), "trips": len(same), "rows": rows, "diffs": diffs,
            "extra": {s: runs["nco", s]["extra"] for s in seeds} if "nco" in modes else {}}


CSS = """
.prose { max-width: 78ch; line-height: 1.6; margin: 0 0 14px; }
.prose li { margin: 4px 0; }
.verdict { border-left: 8px solid var(--series-4); }
a { color: var(--accent); font-weight: 600; }
svg.dots { max-width: 680px; }
svg.dots text.val { paint-order: stroke; stroke: var(--surface-1); stroke-width: 4px; }
"""

BODY = r"""
<header class="band">
<span class="kicker">FEAR · Research</span>
<h1>FEAR-NCO: several emergencies at once</h1>
<p class="sub">Each emergency vehicle wants green lights all the way. When several need the same junctions, simple rules get in each other's way and in everyone else's. FEAR-NCO plans them together: in which order they pass, by which road, how early each light turns, and which drivers to ask to take another way.</p>
</header>
<main class="content">
<h2>What was found</h2>
<div class="card verdict" id="found"></div>

<h2>Against other methods, on SUMO</h2>
<p class="sub" id="sumonote"></p>
<div id="sumo"></div>

<h2>Which parts matter</h2>
<p class="sub">Heavy traffic, 10 emergencies, 20 runs each. One part switched off at a time; p compares with the complete method.</p>
<div class="grid wide" id="parts"></div>

<h2>On the Ghaziabad map</h2>
<p class="sub" id="ghnote"></p>
<div class="grid wide" id="gh"></div>

<h2>How far to trust this</h2>
<div class="card"><ul class="prose" id="limits"></ul></div>
</main>
"""

SCRIPT = r"""
const pText = p => p == null ? "" : p < 0.001 ? "<0.001" : p.toFixed(p < 0.1 ? 3 : 2);
const signed = (v, d = 1) => (Math.abs(v) < 0.5 / 10 ** d ? "" : v > 0 ? "+" : "−") + fmt(Math.abs(v), d);
const hue = k => k === "nco" ? "var(--series-4)" : "var(--series-1)";

// One dot per method with its 95% range.
function dotCard(parent, title, note, rows, f) {
  const c = card(parent, title, note);
  const W = 560, rowH = 27, left = 248, right = 60, H = rows.length * rowH + 26;
  const svg = sv("svg", { viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": title, class: "dots" }, c);
  const ticks = niceTicks(Math.max(...rows.map(r => r.v[2])), 4), low = Math.min(0, ...rows.map(r => r.v[1]));
  const x = v => left + (W - left - right) * (v - low) / (ticks[ticks.length - 1] - low);
  ticks.forEach(t => { sv("line", { x1: x(t), x2: x(t), y1: 0, y2: H - 22, class: t ? "gridline" : "baseline" }, svg); sv("text", { x: x(t), y: H - 6, "text-anchor": "middle", text: tickFmt(t) }, svg); });
  rows.forEach((r, i) => {
    const y = i * rowH + 14, g = sv("g", { class: "bar-row", tabindex: 0 }, svg);
    sv("rect", { x: 0, y: y - 13, width: W, height: rowH, fill: "transparent" }, g);
    sv("text", { x: left - 10, y: y + 4, "text-anchor": "end", text: r.label, ...(r.key === "nco" ? { "font-weight": 700 } : {}) }, g);
    sv("line", { x1: x(r.v[1]), x2: x(r.v[2]), y1: y, y2: y, stroke: hue(r.key), "stroke-width": 2, "stroke-linecap": "round" }, g);
    sv("circle", { cx: x(r.v[0]), cy: y, r: 5, fill: hue(r.key), stroke: "var(--surface-1)", "stroke-width": 2 }, g);
    sv("text", { class: "val", x: x(r.v[2]) + 7, y: y + 4, text: f(r.v[0]) }, g);
    const show = e => showTip(e, r.label, [[hue(r.key), f(r.v[0]), "average"], ["transparent", `${f(r.v[1])} to ${f(r.v[2])}`, "95% range"]]);
    g.addEventListener("pointermove", show); g.addEventListener("pointerleave", hideTip);
    g.addEventListener("focus", () => { const b = g.getBoundingClientRect(); show({ clientX: b.right, clientY: b.top }); }); g.addEventListener("blur", hideTip);
  });
  withTable(c, svg, ["", title, "95% range"], rows.map(r => [r.label, f(r.v[0]), `${f(r.v[1])} to ${f(r.v[2])}`]));
}
const list = (id, items) => items.forEach(t => el("li", { text: t }, document.getElementById(id)));

const found = document.getElementById("found"), ul = el("ul", { class: "prose" }, found);
R.found.forEach(([b, t]) => { const li = el("li", {}, ul); el("b", { text: b + " " }, li); li.append(t); });

document.getElementById("sumonote").textContent = `Signals on a 5 × 5 grid of junctions in SUMO, 10 emergencies close together, ${R.sumo[0].runs} runs per method on traffic no tuning had used. A call counts as late when it misses its deadline, which is stricter for more urgent calls.`;
R.sumo.forEach((s, i) => {
  const box = el("div", { class: "grid wide", id: "sumo" + i }, document.getElementById("sumo"));
  box.style.marginBottom = "18px";
  dotCard(box.id, `Emergencies that arrive late: ${s.name.toLowerCase()}`, "Lower is better.", s.rows.map(r => ({ ...r, v: r.late })), v => fmt(v) + "%");
  dotCard(box.id, `Delay per car: ${s.name.toLowerCase()}`, "Lower is better. Everyone else's lost time, in seconds per trip.", s.rows.map(r => ({ ...r, v: r.delay })), v => fmt(v, 0) + " s");
  const c = tableCard(box.id, `FEAR-NCO minus each method: ${s.name.toLowerCase()}`, "Run by run on the same traffic and emergencies. Minus is better for FEAR-NCO.", ["", "Late calls, points", "p", "Delay per car, s", "p"],
    s.rows.filter(r => r.key !== "nco").map(r => [r.label, { text: signed(r.diff.late[0]), best: r.p.late < 0.05 && r.diff.late[0] < 0 }, pText(r.p.late), { text: signed(r.diff.delay[0]), best: r.p.delay < 0.05 && r.diff.delay[0] < 0 }, pText(r.p.delay)]));
  c.style.gridColumn = "1 / -1";
});

tableCard("parts", "With one part switched off", "Late calls and the extra delay per car that the emergencies cause.", ["", "Late", "p", "Extra delay", "p"],
  R.parts.map(r => [r.label, fmt(r.late[0]) + "%", r.p ? pText(r.p[0]) : "", fmt(r.extra[0]) + " s", r.p ? pText(r.p[1]) : ""]));
dotCard("parts", "Late calls, by how many drivers follow the advice", "Nobody is made to turn off: drivers are asked, and each decides. Lower is better.", R.comply.map(r => ({ ...r, key: "", v: r.late })), v => fmt(v) + "%");

const G = R.ghaziabad;
if (!G) document.getElementById("ghnote").textContent = "These runs have not finished yet.";
else {
  document.getElementById("ghnote").textContent = `FEAR's own engine, the real street map, ${G.days} simulated morning rushes with 60 emergencies an hour, as on the day of a disaster. All setups answered the same ${G.calls} calls.`;
  const name = Object.fromEntries(G.rows.map(r => [r.key, r.label]));
  dotCard("gh", "Average response time", "From the call until the vehicle is there. Lower is better.", G.rows.map(r => ({ ...r, v: r.response })), v => fmt(v, 2) + " min");
  tableCard("gh", "Emergencies and everyone else", `Trip time: the ${G.trips.toLocaleString()} trips that finished under every setup.`, ["", "1 in 10 waits over", "Late calls", "Trip time", "Trips finished"],
    (() => { const best = (k, b, f) => { const v = G.rows.map(r => r[k]), t = bestOf(v, b, f); return x => ({ text: f(x), best: isBest(x, t, f) }); };
      const a = best("p90", "low", v => fmt(v, 1) + " min"), l = best("late", "low", v => fmt(v) + "%"), t = best("trip", "low", v => fmt(v, 1) + " min"), d = best("finished", "high", v => fmt(v, 0) + "%");
      return G.rows.map(r => [r.label, a(r.p90), l(r.late), t(r.trip), d(r.finished)]); })());
  const rows = G.diffs.map(d => [`${name[d.a]} minus ${name[d.b]}`, { text: signed(d.response.mean * 60, 0) + " s", best: d.response.p < 0.05 && d.response.mean < 0 },
    `${signed(d.response.low * 60, 0)} to ${signed(d.response.high * 60, 0)} s`, pText(d.response.p), d.tripByDay.map(v => signed(v, 1)).join(" / ") + " min"]);
  tableCard("gh", "Call by call", "Minus is faster. The last column is other people's trip time, for each simulated day.", ["", "Response", "95% range", "p", "Others' trips"], rows).style.gridColumn = "1 / -1";
}
list("limits", R.limits);
"""


def main():
    sys.path.insert(0, STUDY)
    with open(os.path.join(HERE, "findings.json"), encoding="utf-8") as f:
        words = json.load(f)
    data = {"modes": {}, "sumo": sumo_study(), "parts": variants("parts", PARTS, "nco"),
            "comply": variants("comply", {p: f"{p:.0%} follow it" for p in study.SHARES}, 0.5), "ghaziabad": ghaziabad(), **words}
    path = os.path.join(HERE, "index.html")
    with open(path, "w", encoding="utf-8") as f:
        f.write(dashboard.page("FEAR-NCO research results", BODY, SCRIPT, data, CSS))
    with open(os.path.join(HERE, "summary.json"), "w", encoding="utf-8") as f:
        json.dump({k: v for k, v in data.items() if k != "modes"}, f, indent=1)
    print(path)


if __name__ == "__main__":
    main()
