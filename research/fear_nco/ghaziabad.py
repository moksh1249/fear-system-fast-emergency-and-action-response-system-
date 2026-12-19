"""FEAR-NCO in FEAR's own engine, on the Ghaziabad map: a morning rush with 60
emergencies an hour (a disaster-day load; the normal rate of 4 an hour almost
never has two at once), the same trips under every signal mode.

    python ghaziabad.py run --engine E.exe --map map.json --index map.ch.bin [--seeds 1,2,3]
    python ghaziabad.py run ... --modes density+300,density+600 --save ghaziabad_warning.json
    python ghaziabad.py report

"density+300" is the density mode with drivers up to 300 m ahead of an emergency
vehicle told to pull over; half of them do (the engine's --comply). "density@2" starts
each police car and fire engine from the closer of its depot and the first 2
standby points of results/standby.json (standby.py), by driving distance.

The engine (backend/engine/traffic/sim_engine.cpp) and the route index (backend/engine/routes) are
built as described in the project README."""
import argparse
import csv
import json
import os
import random
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))
WORK, OUT = os.path.join(HERE, "work", "ghaziabad"), os.path.join(HERE, "results", "ghaziabad.json")
BACKEND = os.path.join(HERE, "..", "..", "traffic light revamped", "backend")
MODES = ("default", "emergency", "density", "nco")
START, LENGTH, LAST_CALL = 11000, 4500, 3300  # s after 05:00; calls after LAST_CALL may not finish and are not counted


def day(a, seed):
    d = os.path.join(WORK, f"day{seed}")
    path = os.path.join(d, "rush.json")
    if not os.path.exists(path):
        os.makedirs(d, exist_ok=True)
        subprocess.run([sys.executable, os.path.join(BACKEND, "tools", "traffic", "generate_vehicles.py"), "--map", a.map, "--out-dir", d,
                        "--max-vehicles", str(a.vehicles), "--incidents-per-hour", "60", "--seed", str(9000 + seed)], check=True, capture_output=True)
        full = os.path.join(d, "vehicles.json")
        with open(full, encoding="utf8") as f:
            data = json.load(f)
        key = "vehicles" if "vehicles" in data else "trips"
        data[key] = [dict(x, departSec=x["departSec"] - START) for x in data[key] if START <= x["departSec"] < START + LENGTH]
        with open(path, "w", encoding="utf8") as f:
            json.dump(data, f)
        os.remove(full)
    return path


def from_standby(a, seed, points):
    """The same day, with police cars and fire engines that may wait elsewhere."""
    path = os.path.join(WORK, f"day{seed}", f"rush@{points}.json")
    if not os.path.exists(path):
        import standby
        with open(day(a, seed), encoding="utf8") as f:
            data = json.load(f)
        with open(os.path.join(HERE, "results", "standby.json")) as f:
            spots = json.load(f)
        moved = 0
        for x in data["vehicles" if "vehicles" in data else "trips"]:
            if x.get("emergency") and x["vehicleType"] in ("police", "firetruck"):
                start = min([x["startNodeId"]] + spots[x["vehicleType"]][:points], key=lambda n: standby.km(n, x["endNodeId"]))
                moved += start != x["startNodeId"]
                x["startNodeId"] = start
        with open(path + ".part", "w", encoding="utf8") as f:
            json.dump(data, f)
        os.replace(path + ".part", path)
        print(f"day {seed}: {moved} units start from a standby point")
    return path


def options(mode):
    signals, _, warn = mode.partition("@")[0].partition("+")
    return ["--signal-mode", signals] + (["--warn-ahead", warn] if warn else [])


def simulate(a, seed, mode):
    out = os.path.join(WORK, f"day{seed}", mode)
    if not os.path.exists(os.path.join(out, "summary.json")):
        os.makedirs(out, exist_ok=True)
        with open(os.path.join(out, "engine.log"), "w") as log:
            subprocess.run([a.engine, a.map, a.index, from_standby(a, seed, int(mode.partition("@")[2])) if "@" in mode else day(a, seed), "--headless", "--schedule", "--concurrency", "1000000", "--sim-seconds", str(LENGTH),
                            "--threads", str(a.threads), *options(mode), "--stats-interval", "300", "--report", out], check=True, stdout=log, stderr=log)
    with open(os.path.join(out, "trips.csv")) as f:
        rows = list(csv.DictReader(f))
    with open(os.path.join(out, "summary.json")) as f:
        s = json.load(f)
    return dict(seed=seed, mode=mode, extra={k: s.get(k) for k in ("advised", "followedAdvice", "emergencyConflicts", "redEntries", "untangled")},
                calls=[dict(id=int(r["id"]), due=float(r["dueSec"]), urgency=int(r["urgency"]), type=r["type"], response=float(r["responseSec"]))
                       for r in rows if r["purpose"] == "emergency" and float(r["dueSec"]) < LAST_CALL],
                others={r["id"]: [float(r["arriveSec"]) - float(r["dueSec"]), float(r["freeFlowSec"])] for r in rows if r["purpose"] != "emergency" and r["status"] == "done"},
                arrived=sum(r["purpose"] != "emergency" and r["status"] == "done" for r in rows), planned=sum(r["purpose"] != "emergency" for r in rows))


def spread(x):
    rng, n = random.Random(1), len(x)
    m = sorted(sum(rng.choices(x, k=n)) / n for _ in range(4000))
    return f"{sum(x) / n:.1f} [{m[100]:.1f}, {m[3899]:.1f}]"


def report():
    runs = []
    for p in (OUT, OUT.replace(".json", "_warning.json"), OUT.replace(".json", "_standby.json")):
        if os.path.exists(p):
            with open(p) as f:
                runs += json.load(f)
    by = {(r["seed"], r["mode"]): r for r in runs}
    seeds = sorted({s for s, _ in by})
    modes = [m for m in dict.fromkeys(list(MODES) + [r["mode"] for r in runs]) if all((s, m) in by for s in seeds)]
    print(f"{len(seeds)} days, seeds {seeds}. Response in s (a call not answered by the end counts as waiting until then); intervals are 95 % over calls.\n")
    print("| mode | calls | mean response | 90th percentile | past its target (8/12/16 min) | unanswered | other trips finished | their mean time, s (finished in every mode) |\n|---|---|---|---|---|---|---|---|")
    took = {}
    for m in modes:
        calls = [(s, c) for s in seeds for c in by[s, m]["calls"]]
        took[m] = {(s, c["id"]): c["response"] if c["response"] >= 0 else LENGTH - c["due"] for s, c in calls}
        t = sorted(took[m].values())
        late = sum(took[m][s, c["id"]] > 60 * (4 + 4 * c["urgency"]) for s, c in calls) / len(calls)
        same = [(s, i) for s in seeds for i in by[s, m]["others"] if all(i in by[s, k]["others"] for k in modes)]
        print(f"| {m} | {len(t)} | {spread(t)} | {t[int(.9 * len(t))]:.0f} | {late:.1%} | {sum(c['response'] < 0 for _, c in calls)} "
              f"| {sum(by[s, m]['arrived'] for s in seeds) / sum(by[s, m]['planned'] for s in seeds):.1%} | {sum(by[s, m]['others'][i][0] for s, i in same) / len(same):.1f} |")
    print()
    for base in ("default", "density"):
        for m in modes:
            if m != base and base in took:
                d = [took[m][k] - took[base][k] for k in took[m]]
                rng, seen = random.Random(2), abs(sum(d))
                p = sum(abs(sum(x if rng.random() < 0.5 else -x for x in d)) >= seen - 1e-9 for _ in range(10000)) / 10000
                print(f"{m} minus {base}, same calls: {spread(d)} s, p = {p:.4f}")
    for s in seeds:
        print(s, by.get((s, "nco"), {}).get("extra"))


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("what", choices=("run", "report"))
    p.add_argument("--engine")
    p.add_argument("--map")
    p.add_argument("--index")
    p.add_argument("--seeds", default="1,2,3")
    p.add_argument("--vehicles", type=int, default=4000)
    p.add_argument("--threads", type=int, default=3)
    p.add_argument("--modes", default=",".join(MODES))
    p.add_argument("--at-once", type=int, default=4)
    p.add_argument("--save", default=os.path.basename(OUT))
    a = p.parse_args()
    if a.what == "run":
        seeds = [int(x) for x in a.seeds.split(",")]
        for s in seeds:
            day(a, s)
        with ThreadPoolExecutor(a.at_once) as pool:
            runs = list(pool.map(lambda j: simulate(a, *j), [(s, m) for s in seeds for m in a.modes.split(",")]))
        os.makedirs(os.path.dirname(OUT), exist_ok=True)
        with open(os.path.join(os.path.dirname(OUT), a.save), "w") as f:
            json.dump(runs, f)
    report()
