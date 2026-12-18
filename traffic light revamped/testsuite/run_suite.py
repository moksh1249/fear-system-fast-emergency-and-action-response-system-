"""
Traffic test suite: one day (05:00-23:00) of traffic, simulated once under
each signal-control mode, compared on a dashboard.

    python testsuite/run_suite.py                       # asks for the settings
    python testsuite/run_suite.py --max-vehicles 5000 --city ghaziabad --speed max

What happens:
  1. A copy of the live map is taken (editing the map during a run does not
     affect it) and its route index is built.
  2. backend/generate_vehicles.py builds the day: timed departures following
     the daily traffic curve, commuters going out and coming back, chores,
     goods, buses and emergency incidents.
  3. The engine replays the same day three times, in parallel:
        default    fixed signal timings, no help for emergency vehicles
        emergency  fixed timings, signals turn green for emergency vehicles
        density    timings follow the queues, plus emergency pre-emption
     Every vehicle drives the real distance at its real speed. --speed only
     sets how fast the simulated clock runs against the wall clock: 1 = real
     time (18 hours), 2 = twice as fast, max = as fast as the computer allows.
  4. analyze.py turns the engine reports into results.json, dashboard.py
     draws the comparison, heatmap.py draws where the traffic was.

Everything lands in testsuite/results/<date>_<time>/.
"""

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import datetime

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(PROJECT, "backend"))
sys.path.insert(0, HERE)

import generate_vehicles  # noqa: E402
import analyze  # noqa: E402
import dashboard  # noqa: E402
import heatmap  # noqa: E402

MAP_PATH = os.path.join(PROJECT, "front-end", "map_data.json")
SIM_DIR = os.path.join(PROJECT, "backend", "sim")
SIM_SRC = os.path.join(SIM_DIR, "sim_engine.cpp")
# The test suite builds its own copy of the engine, so it can run (and
# rebuild after a change) while the live simulation keeps backend/sim's
# sim_engine.exe open.
ENGINE_DIR = os.path.join(HERE, ".engine")
SIM_EXE = os.path.join(ENGINE_DIR, "sim_engine.exe" if os.name == "nt" else "sim_engine")
CH_DIR = os.path.join(PROJECT, "backend", "ch")
CH_EXE = os.path.join(CH_DIR, "ch_preprocess.exe" if os.name == "nt" else "ch_preprocess")
RESULTS_DIR = os.path.join(HERE, "results")

MODES = {
    "default": "Fixed timings",
    "emergency": "Fixed + emergency priority",
    "density": "Adaptive + emergency priority",
}
DAY_SECONDS = generate_vehicles.DAY_END_SEC - generate_vehicles.DAY_START_SEC


def ask(prompt, default, convert, check=lambda v: True):
    while True:
        raw = input(f"{prompt} [{default}]: ").strip()
        try:
            value = convert(raw) if raw else convert(str(default))
            if check(value):
                return value
        except ValueError:
            pass
        print("  That doesn't look right, try again.")


def parse_speed(text):
    text = text.strip().lower()
    if text in ("max", "fastest", "0"):
        return 0.0
    value = float(text[:-1] if text.endswith("x") else text)
    if value <= 0:
        raise ValueError
    return value


def parse_args():
    p = argparse.ArgumentParser(description="Simulate a day of traffic under all three signal modes and compare them.")
    p.add_argument("--max-vehicles", type=int, help="vehicles on the road at the busiest time (e.g. 5000)")
    p.add_argument("--city", type=str, help="city drawn on the map, or 'all' for the whole map")
    p.add_argument("--speed", type=str, help="1, 2, 4 ... times real time, or 'max'")
    p.add_argument("--seed", type=int, default=42, help="random seed for the day's trips (default 42)")
    p.add_argument("--commute-share", type=float, default=0.6, help="share of morning trips that are commutes (default 0.6)")
    p.add_argument("--incidents-per-hour", type=float, default=4.0, help="emergency incidents per hour (default 4)")
    p.add_argument("--modes", type=str, default=",".join(MODES), help="modes to run (default: all three)")
    p.add_argument("--hours", type=float, default=18.0, help="simulate only the first N hours from 05:00 (default 18, the whole day)")
    p.add_argument("--keep-inputs", action="store_true", help="keep the generated trips and route index in the results folder")
    p.add_argument("--no-open", action="store_true", help="don't open the dashboard when done")
    p.add_argument("--run-id", type=str, help="name of the results folder (default: the date and time)")
    return p.parse_args()


def fill_in_settings(args, map_data):
    cities = [a.get("name") or a["id"] for a in generate_vehicles.list_cities(map_data)]
    interactive = sys.stdin.isatty()
    if args.max_vehicles is None:
        args.max_vehicles = ask("Most vehicles on the road at once (peak)", 5000, int, lambda v: v > 0) if interactive else 5000
    if args.city is None:
        if interactive and cities:
            print("Cities on the map: " + ", ".join(cities) + "   (or 'all' for the whole map)")
        default = cities[0] if len(cities) == 1 else "all"
        args.city = ask("City", default, str) if interactive else default
    if args.city.strip().lower() in ("all", "whole map", ""):
        args.city = None
    if args.speed is None:
        args.speed = ask("Simulation speed (1, 2, 4 ... times real time, or max)", "max", parse_speed) if interactive else 0.0
    else:
        args.speed = parse_speed(args.speed)
    args.modes = [m.strip() for m in args.modes.split(",") if m.strip()]
    bad = [m for m in args.modes if m not in MODES]
    if bad:
        raise SystemExit(f"unknown mode(s): {', '.join(bad)} (choose from {', '.join(MODES)})")
    args.sim_seconds = max(600.0, min(DAY_SECONDS, args.hours * 3600))
    # Each engine drives on one thread and searches reroutes on a few more.
    args.threads = max(2, min(6, (os.cpu_count() or 4) // max(1, len(args.modes)) - 1))


def ensure_engine():
    """Returns the engine to run, building it first if the sources are newer."""
    sources = [os.path.join(SIM_DIR, f) for f in os.listdir(SIM_DIR) if f.endswith((".cpp", ".hpp"))]
    if os.path.exists(SIM_EXE) and os.path.getmtime(SIM_EXE) >= max(map(os.path.getmtime, sources)):
        return SIM_EXE
    gxx = shutil.which("g++")
    if not gxx:
        raise SystemExit("the simulation engine needs building and g++ is not on PATH")
    print("Building the simulation engine ...")
    os.makedirs(ENGINE_DIR, exist_ok=True)
    root, ext = os.path.splitext(SIM_EXE)
    fresh = f"{root}.{os.getpid()}{ext}"
    r = subprocess.run([gxx, "-O2", "-std=c++17", "-static", "-o", fresh, SIM_SRC, "-lws2_32", "-lwinmm"],
                       cwd=SIM_DIR, capture_output=True, text=True)
    if r.returncode != 0:
        sys.stderr.write(r.stderr)
        raise SystemExit("building the engine failed: " + (r.stderr.strip().splitlines() or ["g++ failed"])[-1][:300])
    try:
        os.replace(fresh, SIM_EXE)
        return SIM_EXE
    except OSError:
        return fresh  # another test run is using the old one: use this copy for this run


def build_route_index(map_copy):
    if not os.path.exists(CH_EXE):
        raise SystemExit(f"route index builder not found: {CH_EXE} (start FEAR once to build it)")
    r = subprocess.run([CH_EXE, map_copy], cwd=CH_DIR, capture_output=True, text=True)
    bin_path = os.path.splitext(map_copy)[0] + ".ch.bin"
    if r.returncode != 0 or not os.path.exists(bin_path):
        sys.stderr.write(r.stdout + r.stderr)
        raise SystemExit("building the route index failed")
    return bin_path


STAT_RE = re.compile(r"\[sim t=([\d.]+)s\] active=(\d+).*?waiting=(\d+) completed=(\d+) avgSpeed=([\d.]+)km/h")


class EngineRun:
    def __init__(self, mode, run_dir, map_copy, ch_bin, trips_path, args):
        self.mode, self.dir = mode, os.path.join(run_dir, mode)
        os.makedirs(self.dir, exist_ok=True)
        self.log_path = os.path.join(self.dir, "engine.log")
        self.state = {"t": 0.0, "onRoad": 0, "waiting": 0, "completed": 0, "kmh": 0.0}
        argv = [args.engine, map_copy, ch_bin, trips_path, "--headless", "--schedule",
                "--concurrency", str(args.max_vehicles), "--sim-seconds", str(args.sim_seconds),
                "--signal-mode", mode, "--stats-interval", "60", "--report", self.dir,
                "--threads", str(args.threads)]
        if args.speed > 0:
            argv += ["--pace", str(args.speed)]
        self.log = open(self.log_path, "w", encoding="utf-8")
        self.proc = subprocess.Popen(argv, cwd=SIM_DIR, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                                     encoding="utf-8", errors="replace")
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()

    def _read(self):
        for line in self.proc.stderr:
            if "] WARN" in line and "route failed" in line:
                continue  # counted in the report; not worth a log line each
            self.log.write(line)
            m = STAT_RE.search(line)
            if m:
                self.state = {"t": float(m.group(1)), "onRoad": int(m.group(2)), "waiting": int(m.group(3)),
                              "completed": int(m.group(4)), "kmh": float(m.group(5))}
        self.log.close()

    def done(self):
        return self.proc.poll() is not None


def clock(sim_t):
    s = int(generate_vehicles.DAY_START_SEC + sim_t)
    return f"{s // 3600:02d}:{s % 3600 // 60:02d}"


class Status:
    """status.json in the run folder: what the run is doing, for the control
    room's Test suite panel (serve.py reads it). Written whole each time."""

    def __init__(self, run_dir, settings):
        self.path = os.path.join(run_dir, "status.json")
        self.data = {"pid": os.getpid(), "phase": "starting", "settings": settings,
                     "startedAt": datetime.now().isoformat(timespec="seconds"), "modes": {}, "etaSec": None, "error": None}
        self.write()

    def set(self, **kw):
        self.data.update(kw)
        self.write()

    def write(self):
        self.data["updatedAt"] = time.time()
        tmp = self.path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f)
        os.replace(tmp, self.path)


def work_curve(expected_on_road, sim_seconds):
    """Share of the run's computing done by each simulated second: busy hours
    cost more than quiet ones, roughly in proportion to vehicles^1.3."""
    hours = [v for _, v in sorted(expected_on_road.items())]
    step = 60
    cum, total = [0.0], 0.0
    for t in range(0, int(sim_seconds), step):
        h = t / 3600
        i = min(int(h), len(hours) - 2)
        v = hours[i] + (hours[i + 1] - hours[i]) * (h - i) if len(hours) > 1 else 1.0
        total += (max(v, 20.0) ** 1.3) * step
        cum.append(total)
    return lambda t: cum[min(len(cum) - 1, max(0, int(t // step)))] / max(total, 1e-9)


def run_engines(runs, sim_seconds, status, done_share):
    start = time.time()
    last_print = -1e9
    while True:
        alive = [r for r in runs if not r.done()]
        elapsed = time.time() - start
        slowest = min((r.state["t"] for r in runs), default=0)
        share = done_share(slowest)
        eta = elapsed * (1 - share) / share if share > 0.002 and alive else None
        status.set(phase="simulating", etaSec=eta, elapsedSec=elapsed,
                   modes={r.mode: {**r.state, "share": round(done_share(r.state["t"]), 4), "running": not r.done(),
                                   "exitCode": r.proc.returncode} for r in runs})
        if time.time() - last_print >= (30 if elapsed > 120 else 10) or not alive:
            last_print = time.time()
            parts = [f"{r.mode}: {clock(r.state['t'])} on road {r.state['onRoad']}, waiting {r.state['waiting']}, "
                     f"done {r.state['completed']}, {r.state['kmh']:.0f} km/h" for r in runs]
            left = f" | about {int(eta // 60) + 1} min left" if eta is not None else ""
            print(f"[{int(elapsed // 60):3d} min] " + " | ".join(parts) + left, flush=True)
        if not alive:
            break
        time.sleep(3)
    for r in runs:
        r.reader.join(timeout=30)
    return time.time() - start


def main():
    args = parse_args()
    with open(MAP_PATH, encoding="utf-8") as f:
        map_data = json.load(f)
    fill_in_settings(args, map_data)

    started = datetime.now()
    run_id = args.run_id or started.strftime("%Y-%m-%d_%H-%M-%S")
    if not re.fullmatch(r"[\w.-]+", run_id):
        raise SystemExit("--run-id may contain only letters, digits, '-', '_' and '.'")
    run_dir = os.path.join(RESULTS_DIR, run_id)
    os.makedirs(run_dir)
    settings = {
        "maxVehicles": args.max_vehicles, "city": args.city or "whole map",
        "speed": "max" if not args.speed else args.speed, "seed": args.seed, "commuteShare": args.commute_share,
        "incidentsPerHour": args.incidents_per_hour, "simulatedHours": args.sim_seconds / 3600,
        "day": f"05:00-{clock(args.sim_seconds)}", "vehicleMix": generate_vehicles.DEFAULT_VEHICLE_MIX,
        "modes": args.modes,
    }
    status = Status(run_dir, settings)
    try:
        return run(args, started, run_dir, settings, status, map_data)
    except BaseException as e:
        status.set(phase="failed", error=str(e) or type(e).__name__)
        raise


def run(args, started, run_dir, settings, status, map_data):
    run_id = os.path.basename(run_dir)
    print(f"Test run {run_id}: peak {args.max_vehicles} vehicles, {args.city or 'whole map'}, "
          f"speed {'max' if not args.speed else f'{args.speed:g}x'}, {args.sim_seconds / 3600:g} h from 05:00")

    map_copy = os.path.join(run_dir, "map_data.json")
    shutil.copyfile(MAP_PATH, map_copy)
    status.set(phase="preparing")
    args.engine = ensure_engine()
    print("Building the route index for this map ...")
    ch_bin = build_route_index(map_copy)

    status.set(phase="planning")
    print("Generating the day's trips ...")
    city = generate_vehicles.City(map_data, args.city)
    meta, trips, _ = generate_vehicles.generate_day(map_data, city, args.max_vehicles, args.seed, args.commute_share,
                                                    args.incidents_per_hour, generate_vehicles.DEFAULT_VEHICLE_MIX)
    meta["expectedOnRoad"] = generate_vehicles.expected_on_road(city, trips)
    trips_path, _ = generate_vehicles.write_outputs(run_dir, meta, trips, False)
    print(f"  {meta['trips']} trips by {meta['people']} people, {meta['incidents']} emergencies")
    status.set(planned={k: meta[k] for k in ("trips", "people", "incidents")})
    del trips

    runs = [EngineRun(m, run_dir, map_copy, ch_bin, trips_path, args) for m in args.modes]
    print("Simulating " + ", ".join(MODES[m] for m in args.modes) + " side by side ...")
    wall = run_engines(runs, args.sim_seconds, status, work_curve(meta["expectedOnRoad"], args.sim_seconds))
    failed = [r.mode for r in runs if r.proc.returncode != 0]
    for m in failed:
        print(f"  {m}: the engine stopped with an error, see {os.path.join(run_dir, m, 'engine.log')}")

    if len(failed) == len(runs):
        raise RuntimeError("the engine failed in every mode - see engine.log in each mode's folder")
    status.set(phase="analysing", etaSec=None)
    print("Analysing ...")
    results = analyze.analyze(run_dir, [m for m in args.modes if m not in failed], MODES, settings, meta,
                              started, datetime.now(), wall, failed)
    with open(os.path.join(run_dir, "results.json"), "w", encoding="utf-8") as f:
        json.dump(results, f, indent=1)
    dash = dashboard.write(run_dir, results)
    heat = heatmap.write(run_dir)

    if not args.keep_inputs:
        for name in ("vehicles.json", "map_data.ch.bin", "map_data.ch.meta.json"):
            p = os.path.join(run_dir, name)
            if os.path.exists(p):
                os.remove(p)
    status.set(phase="done", finishedAt=datetime.now().isoformat(timespec="seconds"), failedModes=failed)
    print(f"Done in {wall / 60:.0f} min.\n  results:   {os.path.join(run_dir, 'results.json')}\n"
          f"  dashboard: {dash}\n  heatmap:   {heat}")
    if not args.no_open:
        webbrowser.open("file:///" + dash.replace(os.sep, "/"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
