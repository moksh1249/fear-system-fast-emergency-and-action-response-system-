"""
Turns the engine's reports for one test run into results.json.

    python testsuite/reports/analyze.py testsuite/results/<run>      # redo the analysis of a run

Definitions used throughout (also shown on the dashboard):
  trip time          leaving to arriving, for trips that arrived
  delay              trip time minus the time the same route takes on empty
                     roads at the speed limit
  congestion time    time spent slower than 10 km/h: queues, jams and red lights
  red-light wait     time stopped in front of a red or yellow light
  wait to leave      a trip waits before it can start while its own road has
                     no room, or the limit on vehicles at once is reached
  hours lost         delay of arrived trips + congestion time of trips still
                     driving at the end + all waiting to leave, in vehicle-hours
  response time      emergency call to the vehicle reaching the incident
  research measures  those of the FEAR-NCO study (testsuite/research/): emergencies
                     past their target, time past it, response against an empty
                     road; and the travel time indexes traffic studies use
"""

import csv
import gzip
import json
import math
import os
import re
import sys
from array import array
from collections import Counter, defaultdict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import significance  # noqa: E402

DAY_START = 5 * 3600

DEFINITIONS = {
    "Trip time": "Leaving to arriving, for trips that arrived.",
    "Delay": "Trip time minus the time the same route takes on empty roads at the speed limit, with no lights.",
    "Congestion time": "Time spent slower than 10 km/h: queues, jams and red lights.",
    "Red-light wait": "Time stopped in front of a red or yellow light.",
    "Wait to leave": "A trip waits before it can start while its own road has no room, or the limit on vehicles at once is reached.",
    "Vehicle-hours lost": "Delay of arrived trips, plus congestion time of trips still driving at the end, plus all waiting to leave.",
    "Response time": "From the emergency call to the vehicle reaching the incident.",
    "Junction queue": "Vehicle-seconds spent crawling within 120 m of a junction, waiting to cross it.",
    "Slow road time": "Vehicle-seconds spent on a road below 35% of its speed limit (and below 10 km/h at the least).",
    "Standoffs untangled": "Vehicles the engine moved on along their own route, past the next junction, because they were stuck "
                           "in a standoff nobody could get out of: drivers waiting for each other in a circle for 2 minutes, "
                           "or the head of a queue that had not moved for 5 minutes with no red light. Real drivers would "
                           "reverse or squeeze past. SUMO does the same after 5 minutes (it calls it teleporting).",
    "Same trips": "Trips that arrived in every mode. Comparing only these is fair: a mode that lets more trips finish also finishes harder ones.",
    "95% range": "Where the real average difference most likely lies, from resampling the day's half hours (trips) or calls (emergencies).",
    "Response target": "8 minutes for the most urgent calls, 12 for the second and 16 for the third level, as in the FEAR-NCO study; a third of that on the 5x5 grid, where the ways are short. "
                       "A call still waiting at the end counts once its target has passed.",
    "Time past the target": "Minutes by which a call missed its target, 0 if it did not, averaged over all calls.",
    "Response against an empty road": "All response times together, divided by the time the quickest routes take at the speed limit on empty roads. "
                                      "Below 1 is possible: a vehicle may find a better way on the road.",
    "Travel time index": "Trip time divided by the time the same route takes on empty roads. 1.3 means 30% longer than without traffic.",
    "Planning time index": "The travel time index that 95% of trips stay below: the time to allow for being on time 19 times out of 20. Trips of a minute or more.",
    "Buffer index": "How much more time than the average that is, as a share of the average. Lower means more predictable trips.",
    "Two emergencies at one junction": "How often two emergency vehicles needed the same lights from different roads at once. Counted under FEAR-NCO, which decides who goes first.",
    "p": "The chance of seeing a difference this big if the two modes were really the same. Below 0.05 is usually called significant.",
    "Corrected p": "With a dozen measures compared, one can fall below 0.05 by luck. This p allows for that (Holm's method), and a difference is only called better or worse if it stays below 0.05.",
}


def pct(values, p):
    if not values:
        return None
    v = sorted(values)
    k = (len(v) - 1) * p / 100
    lo, hi = math.floor(k), math.ceil(k)
    return v[lo] + (v[hi] - v[lo]) * (k - lo)


def mean(values):
    return sum(values) / len(values) if values else None


def r1(x):
    return None if x is None else round(x, 3)  # the pages round further; averages over days need the rest


def read_trips(path):
    out = []
    word = {}  # one copy of each repeated word: a day can hold millions of rows
    opened = open(path, encoding="utf-8", newline="") if os.path.exists(path) else gzip.open(path + ".gz", "rt", encoding="utf-8", newline="")
    with opened as f:
        for row in csv.DictReader(f):
            for k in ("type", "purpose", "status"):
                row[k] = word.setdefault(row[k], row[k])
            out.append({
                "id": int(row["id"]), "type": row["type"], "purpose": row["purpose"],
                "due": float(row["dueSec"]), "depart": float(row["departSec"]), "arrive": float(row["arriveSec"]),
                "status": row["status"], "dist": float(row["distanceM"]), "free": float(row["freeFlowSec"]),
                "crawl": float(row["crawlSec"]), "stopped": float(row["stoppedSec"]), "red": float(row["redWaitSec"]),
                "stops": int(row["stops"]), "response": float(row["responseSec"]), "urgency": int(row.get("urgency") or 0),
            })
    return out


def read_series(path, step_sec=300):
    rows = []
    with open(path, encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            rows.append({k: float(v) for k, v in row.items()})
    buckets = defaultdict(list)
    for r in rows:
        buckets[int(r["t"] // step_sec)].append(r)
    out = {"t": [], "onRoad": [], "waitingToLeave": [], "avgSpeedKmh": [], "crawlingShare": [], "stoppedShare": []}
    for b in sorted(buckets):
        rs = buckets[b]
        on = mean([r["onRoad"] for r in rs])
        out["t"].append(b * step_sec)
        out["onRoad"].append(round(on))
        out["waitingToLeave"].append(round(mean([r["waitingToLeave"] for r in rs])))
        out["avgSpeedKmh"].append(r1(mean([r["avgSpeedKmh"] for r in rs if r["onRoad"] > 0]) or 0.0))
        out["crawlingShare"].append(round(mean([r["crawling"] / r["onRoad"] for r in rs if r["onRoad"] > 0]) or 0.0, 3))
        out["stoppedShare"].append(round(mean([r["stopped"] / r["onRoad"] for r in rs if r["onRoad"] > 0]) or 0.0, 3))
    return out


# ---------------------------------------------------------------------------
# Bottlenecks from heat.bin
# ---------------------------------------------------------------------------

def load_heat(mode_dir):
    with open(os.path.join(mode_dir, "summary.json"), encoding="utf-8") as f:
        summary = json.load(f)
    h = summary["heat"]
    bins, nw, nj = summary["bins"], len(h["ways"]), len(h["junctions"])
    data = array("f")
    with open(os.path.join(mode_dir, "heat.bin"), "rb") as f:
        data.frombytes(f.read())
    if sys.byteorder != "little":
        data.byteswap()
    way = data[: nw * bins * 2]
    jct = data[nw * bins * 2: nw * bins * 2 + nj * bins]
    return summary, way, jct


class MapNames:
    """Road names and where every road is, from the run's copy of the map (in a
    folder above for a day of a several-day run, or a run on both engines)."""

    def __init__(self, run_dir):
        folder = os.path.abspath(run_dir)
        while not os.path.exists(os.path.join(folder, "map_data.json")) and os.path.dirname(folder) != folder:
            folder = os.path.dirname(folder)
        map_path = os.path.join(folder, "map_data.json")
        with open(map_path, encoding="utf-8") as f:
            m = json.load(f)
        self.nodes = m["nodes"]
        self.ways = {w["id"]: w for w in m["ways"]}
        self.node_ways = defaultdict(set)
        for w in m["ways"]:
            for n in w.get("nodes") or []:
                self.node_ways[n].add(w["id"])
        self.groups = defaultdict(list)
        for nid, n in self.nodes.items():
            g = (n.get("tags") or {}).get("join_group")
            if g:
                self.groups[g].append(nid)

    def road(self, way_id):
        w = self.ways.get(way_id)
        if not w:
            return way_id, ""
        t = w.get("tags") or {}
        return t.get("name") or f"unnamed {t.get('highway', 'road')} ({way_id})", t.get("highway", "")

    def length_m(self, way_id):
        w = self.ways.get(way_id)
        if not w:
            return 0.0
        pts = [self.nodes[n] for n in w.get("nodes") or [] if n in self.nodes]
        return sum(math.hypot(a["x"] - b["x"], a["y"] - b["y"]) for a, b in zip(pts, pts[1:]))

    def junction(self, group_id):
        names = []
        for nid in self.groups.get(group_id, []):
            for wid in self.node_ways.get(nid, ()):
                name = ((self.ways[wid].get("tags") or {}).get("name") or "").strip()
                if name and name not in names:
                    names.append(name)
        return " & ".join(names[:3]) if names else f"junction {group_id}"


def bottlenecks(mode_dir, names, top=10):
    summary, way, jct = load_heat(mode_dir)
    h, bins, bin_sec = summary["heat"], summary["bins"], summary["binSec"]
    roads = []
    for i, wid in enumerate(h["ways"]):
        base = i * bins * 2
        slow = sum(way[base + 2 * b + 1] for b in range(bins))
        if slow <= 0:
            continue
        peak = max(range(bins), key=lambda b: way[base + 2 * b + 1])
        name, hw = names.road(wid)
        roads.append({"wayId": wid, "name": name, "highway": hw, "slowVehicleHours": round(slow / 3600, 1),
                      "lengthM": round(names.length_m(wid)), "worstAt": clock(peak * bin_sec)})
    roads.sort(key=lambda r: -r["slowVehicleHours"])
    junctions = []
    for j, info in enumerate(h["junctions"]):
        base = j * bins
        q = sum(jct[base + b] for b in range(bins))
        if q <= 0:
            continue
        peak = max(range(bins), key=lambda b: jct[base + b])
        junctions.append({"id": info["id"], "name": names.junction(info["id"]), "signal": info["signal"],
                          "x": round(info["x"]), "y": round(info["y"]), "queueVehicleHours": round(q / 3600, 1),
                          "worstAt": clock(peak * bin_sec), "worstQueueVehicles": round(jct[base + peak] / bin_sec, 1)})
    junctions.sort(key=lambda r: -r["queueVehicleHours"])
    longest = max(junctions, key=lambda r: r["worstQueueVehicles"], default=None)
    return {"roads": roads[:top], "junctions": junctions[:top],
            "longestQueue": longest and {"vehicles": longest["worstQueueVehicles"], "name": longest["name"], "at": longest["worstAt"]},
            "totalQueueVehicleHours": round(sum(j["queueVehicleHours"] for j in junctions), 1)}


def clock(sim_sec):
    s = int(DAY_START + sim_sec)
    return f"{s // 3600 % 24:02d}:{s % 3600 // 60:02d}"


# ---------------------------------------------------------------------------
# One mode
# ---------------------------------------------------------------------------

def summarize_mode(all_trips, series, summary, sim_seconds):
    # Trips due before the end of the simulated time. Emergency vehicles drive
    # out and back, so they are measured by their response time only.
    in_time = [t for t in all_trips if t["due"] < sim_seconds]
    em = [t for t in in_time if t["purpose"] == "emergency"]
    trips = [t for t in in_time if t["purpose"] != "emergency"]
    status = Counter(t["status"] for t in trips)
    done = [t for t in trips if t["status"] == "done"]
    started = [t for t in trips if t["depart"] >= 0]
    travel = [t["arrive"] - t["depart"] for t in done]
    delay = [max(0.0, t["arrive"] - t["depart"] - t["free"]) for t in done]
    wait_leave = [t["depart"] - t["due"] for t in started] + [sim_seconds - t["due"] for t in trips if t["status"] == "notStarted"]
    unfinished = [t for t in trips if t["status"] == "unfinished"]
    index = [(t["arrive"] - t["depart"]) / t["free"] for t in done if t["free"] >= 60]  # on very short trips a second decides
    hours_lost = (sum(delay) + sum(t["crawl"] for t in unfinished) + sum(max(0.0, w) for w in wait_leave)) / 3600
    km = sum(t["dist"] for t in trips) / 1000

    def group(key):
        out = {}
        groups = defaultdict(list)
        for t in done:
            groups[key(t)].append(t)
        for k, ts in sorted(groups.items()):
            tt = [t["arrive"] - t["depart"] for t in ts]
            out[k] = {"trips": len(ts), "avgTripMin": r1(mean(tt) / 60), "avgDelayMin": r1(mean([max(0, x - t["free"]) for x, t in zip(tt, ts)]) / 60),
                      "avgCongestionMin": r1(mean([t["crawl"] for t in ts]) / 60),
                      "avgSpeedKmh": r1(sum(t["dist"] for t in ts) / max(1, sum(tt)) * 3.6)}
        return out

    by_hour = []
    hours = int(math.ceil(sim_seconds / 3600))
    for h in range(hours):
        due = [t for t in trips if h * 3600 <= t["due"] < (h + 1) * 3600]
        dn = [t for t in due if t["status"] == "done"]
        st = [t for t in due if t["depart"] >= 0]
        by_hour.append({
            "hour": clock(h * 3600), "due": len(due), "arrived": len(dn),
            "avgTripMin": r1(mean([t["arrive"] - t["depart"] for t in dn]) / 60) if dn else None,
            "avgCongestionMin": r1(mean([t["crawl"] for t in dn]) / 60) if dn else None,
            "avgDelayMin": r1(mean([max(0, t["arrive"] - t["depart"] - t["free"]) for t in dn]) / 60) if dn else None,
            "avgWaitToLeaveMin": r1(mean([t["depart"] - t["due"] for t in st]) / 60) if st else None,
            "arrivals": sum(1 for t in done if h * 3600 <= t["arrive"] < (h + 1) * 3600),
        })

    reached = [t for t in em if t["response"] >= 0]
    resp = [t["response"] for t in reached]
    emergency = {
        "calls": len(em), "reached": len(reached),
        "avgResponseMin": r1(mean(resp) / 60) if resp else None,
        "medianResponseMin": r1(pct(resp, 50) / 60) if resp else None,
        "p90ResponseMin": r1(pct(resp, 90) / 60) if resp else None,
        "maxResponseMin": r1(max(resp) / 60) if resp else None,
        "byType": {k: {"calls": sum(1 for t in em if t["type"] == k),
                       "avgResponseMin": r1(mean([t["response"] for t in reached if t["type"] == k]) / 60) if any(t["type"] == k for t in reached) else None}
                   for k in sorted({t["type"] for t in em})},
        "responses": [{"id": t["id"], "type": t["type"], "callAt": clock(t["due"]), "responseMin": round(t["response"] / 60, 2)}
                      for t in sorted(reached, key=lambda t: t["due"])],
    }
    return {
        "trips": {"due": len(trips), "arrived": status["done"], "stillDriving": status["unfinished"],
                  "neverLeft": status["notStarted"], "noRoute": status["noRoute"],
                  "arrivedShare": round(status["done"] / max(1, len(trips)), 4)},
        "avgTripMin": r1(mean(travel) / 60) if travel else None,
        "medianTripMin": r1(pct(travel, 50) / 60) if travel else None,
        "p90TripMin": r1(pct(travel, 90) / 60) if travel else None,
        "avgDelayMin": r1(mean(delay) / 60) if delay else None,
        "avgCongestionMin": r1(mean([t["crawl"] for t in done]) / 60) if done else None,
        "congestionShareOfTrip": round(sum(t["crawl"] for t in done) / max(1, sum(travel)), 3),
        "avgStoppedMin": r1(mean([t["stopped"] for t in done]) / 60) if done else None,
        "avgRedWaitMin": r1(mean([t["red"] for t in done]) / 60) if done else None,
        "avgStops": r1(mean([t["stops"] for t in done])) if done else None,
        "avgWaitToLeaveMin": r1(mean([max(0.0, w) for w in wait_leave]) / 60) if wait_leave else None,
        "avgSpeedKmh": r1(sum(t["dist"] for t in done) / max(1, sum(travel)) * 3.6),
        "travelTimeIndex": r1(sum(travel) / max(1.0, sum(t["free"] for t in done))) if done else None,
        "planningTimeIndex": r1(pct(index, 95)),
        "bufferIndex": r1(pct(index, 95) / mean(index) - 1) if index else None,
        "vehicleKm": round(km),
        "hoursLost": round(hours_lost, 1),
        "peakOnRoad": max(series["onRoad"]) if series["onRoad"] else 0,
        "peakWaitingToLeave": max(series["waitingToLeave"]) if series["waitingToLeave"] else 0,
        "byVehicleType": group(lambda t: t["type"]),
        "byPurpose": group(lambda t: t["purpose"]),
        "byHour": by_hour,
        "emergency": emergency,
        "series": series,
        "engine": {k: summary.get(k) for k in ("wallSeconds", "redEntries", "overtakes", "laneChanges", "simSeconds", "untangled",
                                                    "advised", "followedAdvice", "emergencyMeetings",
                                                    "plans", "planMs", "worstPlanMs", "plannedRoutes", "ordersSettled", "timeAgainstPlan")},
    }


# Higher or lower is better, for picking the best mode per metric.
KEY_METRICS = [
    ("trips.arrivedShare", "Trips that arrived", "share", "high"),
    ("avgTripMin", "Average trip time", "min", "low"),
    ("avgCongestionMin", "Average congestion time per trip", "min", "low"),
    ("avgDelayMin", "Average delay per trip", "min", "low"),
    ("avgRedWaitMin", "Average red-light wait per trip", "min", "low"),
    ("avgWaitToLeaveMin", "Average wait to leave", "min", "low"),
    ("avgSpeedKmh", "Average speed of arrived trips", "km/h", "high"),
    ("travelTimeIndex", "Travel time index", "index", "low"),
    ("hoursLost", "Vehicle-hours lost", "h", "low"),
    ("emergency.avgResponseMin", "Average emergency response", "min", "low"),
    ("emergency.p90ResponseMin", "Emergency response, slowest 10%", "min", "low"),
    ("emergency.missedShare", "Emergencies past their target", "share", "low"),
]


def get(d, path):
    for k in path.split("."):
        d = d.get(k) if isinstance(d, dict) else None
    return d


def run_name(folder):
    """The run's name, with the engine's and the day's folder where there are any: "<run>/sumo/day-001"."""
    folder = os.path.abspath(folder)
    parts = [os.path.basename(folder)]
    while re.fullmatch(r"day-\d+|sumo", parts[0]):
        folder = os.path.dirname(folder)
        parts.insert(0, os.path.basename(folder))
    return "/".join(parts)


def analyze(run_dir, modes, labels, settings, demand, started, finished, wall_sec, failed=(), day=None):
    names = MapNames(run_dir)
    sim_seconds = settings["simulatedHours"] * 3600
    per_mode, took, called = {}, {}, {}
    for m in modes:
        d = os.path.join(run_dir, m)
        trips = read_trips(os.path.join(d, "trips.csv"))
        series = read_series(os.path.join(d, "timeseries.csv"))
        with open(os.path.join(d, "summary.json"), encoding="utf-8") as f:
            summary = json.load(f)
        res = summarize_mode(trips, series, summary, sim_seconds)
        res["label"] = labels[m]
        res["bottlenecks"] = bottlenecks(d, names)
        per_mode[m] = res
        took[m], called[m] = significance.Trips(trips), significance.calls(trips, sim_seconds, summary.get("engine") != "sumo" or summary.get("freeToIncident", False))
        del trips

    # The same trips, arrived in every mode: a like-for-like comparison.
    sure = significance.compare(took, called, modes, settings.get("targetScale", 1.0))
    same = sure["sameTrips"]
    for m in modes:
        missed = sure["perMode"][m]["missed"]
        per_mode[m]["emergency"]["missedShare"] = missed and round(missed["mean"] / 100, 4)
    paired = {"trips": same["trips"], "avgTripMin": {m: same["modes"][m]["tripMin"] if m in same["modes"] else None for m in modes}}

    best = {}
    for path, label, unit, better in KEY_METRICS:
        vals = {m: get(per_mode[m], path) for m in modes if get(per_mode[m], path) is not None}
        if len(vals) >= 2:
            pick = (max if better == "high" else min)(vals, key=vals.get)
            best[path] = {"label": label, "unit": unit, "better": better, "best": pick, "values": vals}

    return {
        "testRun": {"id": run_name(run_dir), "day": day,
                    "startedAt": started.isoformat(timespec="seconds"), "finishedAt": finished.isoformat(timespec="seconds"),
                    "wallMinutes": round(wall_sec / 60, 1), "failedModes": list(failed)},
        "settings": settings,
        "demand": {k: demand.get(k) for k in ("trips", "people", "purposes", "vehicleCounts", "incidents", "districts",
                                               "expectedOnRoad", "dayCurve", "returnsAfterDayEnd", "city")},
        "definitions": DEFINITIONS,
        "modes": per_mode,
        "pairedComparison": paired,
        "significance": sure,
        "best": best,
    }


def main():
    if len(sys.argv) != 2:
        print(__doc__)
        return 1
    run_dir = sys.argv[1]
    with open(os.path.join(run_dir, "results.json"), encoding="utf-8") as f:
        old = json.load(f)
    from datetime import datetime
    import dashboard
    modes = [m for m in old["modes"]]
    labels = {m: old["modes"][m]["label"] for m in modes}
    res = analyze(run_dir, modes, labels, old["settings"], old["demand"],
                  datetime.fromisoformat(old["testRun"]["startedAt"]), datetime.fromisoformat(old["testRun"]["finishedAt"]),
                  old["testRun"]["wallMinutes"] * 60, old["testRun"]["failedModes"], old["testRun"].get("day"))
    with open(os.path.join(run_dir, "results.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1)
    print(dashboard.write(run_dir, res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
