"""
Traffic test suite: one or more days (05:00-23:00) of traffic, each simulated
once under each signal-control mode, compared on a dashboard.

    python testsuite/run_suite.py                       # asks for the settings
    python testsuite/run_suite.py --trips-per-day 100000 --days 7 --city ghaziabad --speed max
    python testsuite/run_suite.py --run-id <run> --add-days 3     # more days for an earlier run

What happens:
  1. A copy of the live map is taken (editing the map during a run does not
     affect it) and its route index is built.
  2. backend/tools/traffic/generate_vehicles.py builds the day: timed departures following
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

Every day gets its own random seed, so its own people, trips and emergencies.
The seed is recorded: --seeds with the same numbers gives the same days again.
Days run one after another, and each one's results are saved as soon as it is
done, so stopping a long run loses only the day in progress.

Everything lands in testsuite/results/<date>_<time>/. With several days, each
has its own folder in there (day-001, day-002, ...) with the same files as a
single-day run, and the run's dashboard compares and averages the days.
"""

import argparse
import gzip
import json
import os
import random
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
sys.path.insert(0, os.path.join(PROJECT, "backend", "tools", "traffic"))
sys.path.insert(0, os.path.join(HERE, "reports"))

import generate_vehicles  # noqa: E402
import analyze  # noqa: E402
import dashboard  # noqa: E402
import days as multiday  # noqa: E402
import heatmap  # noqa: E402

MAP_PATH = os.path.join(PROJECT, "front-end", "map_data.json")
SIM_DIR = os.path.join(PROJECT, "backend", "engine", "traffic")
SIM_SRC = os.path.join(SIM_DIR, "sim_engine.cpp")
# The test suite builds its own copy of the engine, so it can run (and
# rebuild after a change) while the live simulation keeps backend/engine/traffic's
# sim_engine.exe open.
ENGINE_DIR = os.path.join(HERE, ".engine")
SIM_EXE = os.path.join(ENGINE_DIR, "sim_engine.exe" if os.name == "nt" else "sim_engine")
CH_DIR = os.path.join(PROJECT, "backend", "engine", "routes")
CH_EXE = os.path.join(CH_DIR, "ch_preprocess.exe" if os.name == "nt" else "ch_preprocess")
RESULTS_DIR = os.path.join(HERE, "results")

MODES = {
    "default": "Fixed timings",
    "emergency": "Fixed + emergency priority",
    "density": "Adaptive + emergency priority",
}
# Runs made with a different version of the settings or engine can't be extended.
# serve.py's TESTSUITE_VERSION must match.
SUITE_VERSION = 2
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
    p.add_argument("--trips-per-day", type=int, help="trips planned for each day, any number (e.g. 1000000)")
    p.add_argument("--max-vehicles", type=int,
                   help="most vehicles on the road at once; further trips wait to leave (default: no limit). "
                        "Without --trips-per-day, also plans as many trips as fill the road to this number")
    p.add_argument("--days", type=int, default=1, help="days to simulate, each with its own seed (default 1)")
    p.add_argument("--city", type=str, help="city drawn on the map, or 'all' for the whole map")
    p.add_argument("--speed", type=str, help="1, 2, 4 ... times real time, or 'max'")
    p.add_argument("--seeds", "--seed", type=str, default="",
                   help="seeds for the days, separated by commas (default: a new random one for every day)")
    p.add_argument("--add-days", type=int, help="simulate this many more days for the run named by --run-id")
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
    if args.trips_per_day is None and args.max_vehicles is None:
        args.trips_per_day = ask("Trips per day", 100000, int, lambda v: v > 0) if interactive else 100000
        if interactive:
            args.max_vehicles = ask("Most vehicles on the road at once (0 = no limit)", 0, int, lambda v: v >= 0) or None
            args.days = ask("Days to simulate", args.days, int, lambda v: v > 0)
    if any(v is not None and v < 1 for v in (args.trips_per_day, args.max_vehicles, args.days)):
        raise SystemExit("trips per day, vehicles on the road and days must all be at least 1")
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
    try:
        args.seeds = [int(x) for x in args.seeds.replace(" ", ",").split(",") if x]
    except ValueError:
        raise SystemExit("--seeds must be whole numbers separated by commas")
    args.seeds = args.seeds[:args.days]


def new_seed(used):
    while True:
        seed = random.SystemRandom().randrange(1, 1_000_000_000)
        if seed not in used:
            return seed


def threads_for(modes):
    # The modes run side by side and share the computer's cores.
    return max(2, (os.cpu_count() or 4) // max(1, len(modes)))


def ensure_engine():
    """Returns the engine to run, building it first if the sources are newer."""
    sources = [SIM_SRC] + [os.path.join(folder, f) for folder, _, files in os.walk(os.path.dirname(SIM_DIR))
                           for f in files if f.endswith(".hpp")]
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
                "--sim-seconds", str(args.sim_seconds),
                "--signal-mode", mode, "--stats-interval", "60", "--report", self.dir,
                "--threads", str(args.threads)]
        if args.max_vehicles:
            argv += ["--concurrency", str(args.max_vehicles)]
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
        for _ in range(20):
            try:
                os.replace(tmp, self.path)
                return
            except PermissionError:  # Windows: the control room is reading it right now
                time.sleep(0.05)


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


def run_engines(runs, status, done_share, later_days, past_walls):
    start = time.time()
    last_print = -1e9
    while True:
        alive = [r for r in runs if not r.done()]
        elapsed = time.time() - start
        slowest = min((r.state["t"] for r in runs), default=0)
        share = done_share(slowest)
        eta = elapsed * (1 - share) / share if share > 0.002 and alive else None
        # Days still to come: as long as the finished ones took, or else as this one.
        per_day = sum(past_walls) / len(past_walls) if past_walls else eta and elapsed + eta
        total_eta = None if eta is None else eta + later_days * (per_day or 0)
        status.set(phase="simulating", etaSec=total_eta, dayEtaSec=eta, elapsedSec=elapsed,
                   modes={r.mode: {**r.state, "share": round(done_share(r.state["t"]), 4), "running": not r.done(),
                                   "exitCode": r.proc.returncode} for r in runs})
        if time.time() - last_print >= (30 if elapsed > 120 else 10) or not alive:
            last_print = time.time()
            parts = [f"{r.mode}: {clock(r.state['t'])} on road {r.state['onRoad']}, waiting {r.state['waiting']}, "
                     f"done {r.state['completed']}, {r.state['kmh']:.0f} km/h" for r in runs]
            left = f" | about {int(total_eta // 60) + 1} min left" if total_eta is not None else ""
            print(f"[{int(elapsed // 60):3d} min] " + " | ".join(parts) + left, flush=True)
        if not alive:
            break
        time.sleep(3)
    for r in runs:
        r.reader.join(timeout=30)
    return time.time() - start


def day_folder(run_dir, n):
    return os.path.join(run_dir, f"day-{n:03d}")


def read_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def write_json(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


def split_first_day(run_dir):
    """A single-day run keeps its files in the run folder itself. Before more
    days are added they move into day-001; the map stays where it is."""
    first = day_folder(run_dir, 1)
    if os.path.isdir(first):
        return
    os.makedirs(first)
    for name in ["results.json", "dashboard.html", "heatmap.html", *MODES]:
        if os.path.exists(os.path.join(run_dir, name)):
            os.rename(os.path.join(run_dir, name), os.path.join(first, name))
    results = read_json(os.path.join(first, "results.json"))
    results["testRun"]["day"] = 1
    write_json(os.path.join(first, "results.json"), results)
    dashboard.write(first, results)


def extend_run(args):
    """--add-days: take everything but the number of days from the earlier run."""
    if not args.run_id:
        raise SystemExit("--add-days needs --run-id, the run to add them to")
    if args.add_days < 1:
        raise SystemExit("--add-days must be at least 1")
    run_dir = os.path.join(RESULTS_DIR, args.run_id)
    try:
        old = read_json(os.path.join(run_dir, "results.json"))
    except OSError:
        raise SystemExit(f"{args.run_id} has no finished day to add to")
    st = old["settings"]
    if st.get("suiteVersion") != SUITE_VERSION:
        raise SystemExit("this run was made with an older version of the test suite, so new days would not be comparable")
    args.trips_per_day, args.max_vehicles = st["tripsPerDay"], st["maxVehicles"]
    args.city = None if st["city"] == "whole map" else st["city"]
    args.speed = 0.0 if st["speed"] == "max" else st["speed"]
    args.commute_share, args.incidents_per_hour = st["commuteShare"], st["incidentsPerHour"]
    args.modes, args.sim_seconds = st["modes"], st["simulatedHours"] * 3600
    st.pop("seed", None)
    split_first_day(run_dir)
    finished = multiday.finished_days(run_dir)
    used = {d["settings"]["seed"] for _, d in finished}
    seeds = [int(x) for x in args.seeds.replace(" ", ",").split(",") if x][:args.add_days]
    first = max(n for n, _ in finished) + 1
    plan = []
    for k in range(args.add_days):
        seed = seeds[k] if k < len(seeds) else new_seed(used)
        used.add(seed)
        plan.append((first + k, seed))
    st["days"] = len(finished) + args.add_days
    multiday.write(run_dir, st)
    return run_dir, st, plan


def new_run(args, started):
    with open(MAP_PATH, encoding="utf-8") as f:
        fill_in_settings(args, json.load(f))
    run_id = args.run_id or started.strftime("%Y-%m-%d_%H-%M-%S")
    if not re.fullmatch(r"[\w.-]+", run_id):
        raise SystemExit("--run-id may contain only letters, digits, '-', '_' and '.'")
    run_dir = os.path.join(RESULTS_DIR, run_id)
    os.makedirs(run_dir)
    shutil.copyfile(MAP_PATH, os.path.join(run_dir, "map_data.json"))
    plan, used = [], set(args.seeds)
    for k in range(args.days):
        seed = args.seeds[k] if k < len(args.seeds) else new_seed(used)
        used.add(seed)
        plan.append((k + 1, seed))
    settings = {
        "suiteVersion": SUITE_VERSION,
        "tripsPerDay": args.trips_per_day, "maxVehicles": args.max_vehicles, "city": args.city or "whole map",
        "speed": "max" if not args.speed else args.speed, "days": args.days, "commuteShare": args.commute_share,
        "incidentsPerHour": args.incidents_per_hour, "simulatedHours": args.sim_seconds / 3600,
        "day": f"05:00-{clock(args.sim_seconds)}", "vehicleMix": generate_vehicles.DEFAULT_VEHICLE_MIX,
        "modes": args.modes,
    }
    if args.days == 1:
        settings["seed"] = plan[0][1]
    return run_dir, settings, plan


def main():
    args = parse_args()
    started = datetime.now()
    run_dir, settings, plan = extend_run(args) if args.add_days is not None else new_run(args, started)
    args.threads = threads_for(args.modes)
    status = Status(run_dir, settings)
    try:
        return run(args, run_dir, settings, plan, status)
    except BaseException as e:
        status.set(phase="failed", error=str(e) or type(e).__name__)
        raise


def run(args, run_dir, settings, plan, status):
    demand = f"{args.trips_per_day:,} trips a day" if args.trips_per_day else f"a peak of {args.max_vehicles:,} vehicles"
    print(f"Test run {os.path.basename(run_dir)}: {demand}, "
          f"{f'at most {args.max_vehicles:,} on the road' if args.max_vehicles else 'no limit on the road'}, "
          f"{args.city or 'whole map'}, speed {'max' if not args.speed else f'{args.speed:g}x'}, "
          f"{args.sim_seconds / 3600:g} h from 05:00, {len(plan)} day{'s' if len(plan) > 1 else ''}")

    map_copy = os.path.join(run_dir, "map_data.json")
    status.set(phase="preparing")
    args.engine = ensure_engine()
    print("Building the route index for this map ...")
    ch_bin = build_route_index(map_copy)
    map_data = read_json(map_copy)
    city = generate_vehicles.City(map_data, args.city)

    several = settings["days"] > 1
    walls, failed_modes = [], set()
    for k, (n, seed) in enumerate(plan):
        day_dir = run_dir
        if several:
            day_dir = day_folder(run_dir, n)
            shutil.rmtree(day_dir, ignore_errors=True)  # left over from a day that was stopped half way
            os.makedirs(day_dir)
            print(f"\nDay {n} ({k + 1} of {len(plan)}), seed {seed}")
            status.set(day=n, daysDone=len(multiday.finished_days(run_dir)), seed=seed, modes={})
        wall, failed = run_day(args, run_dir, day_dir, settings, n if several else None, seed, status, map_data, city,
                               map_copy, ch_bin, len(plan) - k - 1, walls)
        walls.append(wall)
        failed_modes |= set(failed)
        if several:
            multiday.write(run_dir, settings)
            status.set(daysDone=len(multiday.finished_days(run_dir)))

    if not args.keep_inputs:
        for name in ("map_data.ch.bin", "map_data.ch.meta.json"):
            if os.path.exists(os.path.join(run_dir, name)):
                os.remove(os.path.join(run_dir, name))
    status.set(phase="done", finishedAt=datetime.now().isoformat(timespec="seconds"), failedModes=sorted(failed_modes))
    dash = os.path.join(run_dir, "dashboard.html")
    print(f"Done in {sum(walls) / 60:.0f} min.\n  results:   {os.path.join(run_dir, 'results.json')}\n  dashboard: {dash}")
    if not args.no_open:
        webbrowser.open("file:///" + dash.replace(os.sep, "/"))
    return 1 if failed_modes else 0


def run_day(args, run_dir, day_dir, settings, day, seed, status, map_data, city, map_copy, ch_bin, later_days, past_walls):
    started = datetime.now()
    status.set(phase="planning", etaSec=None)
    print("Generating the day's trips ...")
    meta, trips, _ = generate_vehicles.generate_day(map_data, city, args.max_vehicles, seed, args.commute_share,
                                                    args.incidents_per_hour, generate_vehicles.DEFAULT_VEHICLE_MIX,
                                                    args.trips_per_day)
    meta["expectedOnRoad"] = generate_vehicles.expected_on_road(city, trips)
    trips_path, _ = generate_vehicles.write_outputs(day_dir, meta, trips, False)
    busiest = max(meta["expectedOnRoad"].values())
    print(f"  {meta['trips']:,} trips by {meta['people']:,} people, {meta['incidents']} emergencies; "
          f"if traffic flows freely, about {busiest:,} on the road at the busiest hour")
    status.set(planned={**{k: meta[k] for k in ("trips", "people", "incidents")}, "busiest": busiest})
    del trips

    runs = [EngineRun(m, day_dir, map_copy, ch_bin, trips_path, args) for m in args.modes]
    print("Simulating " + ", ".join(MODES[m] for m in args.modes) + " side by side ...")
    wall = run_engines(runs, status, work_curve(meta["expectedOnRoad"], args.sim_seconds), later_days, past_walls)
    failed = [r.mode for r in runs if r.proc.returncode != 0]
    for m in failed:
        print(f"  {m}: the engine stopped with an error, see {os.path.join(day_dir, m, 'engine.log')}")
    if len(failed) == len(runs):
        raise RuntimeError("the engine failed in every mode - see engine.log in each mode's folder")

    status.set(phase="analysing")
    print("Analysing ...")
    results = analyze.analyze(day_dir, [m for m in args.modes if m not in failed], MODES, {**settings, "seed": seed}, meta,
                              started, datetime.now(), wall, failed, day)
    dashboard.write(day_dir, results)
    heatmap.write(day_dir, labels=MODES)
    if not args.keep_inputs:
        os.remove(trips_path)
    for m in args.modes:
        compress(os.path.join(day_dir, m, "trips.csv"))
    write_json(os.path.join(day_dir, "results.json"), results)  # last: a day counts as finished once this exists
    return wall, failed


def compress(path, over_mb=20):
    """Big trip lists shrink to about a fifth; analyze.py reads both."""
    if not os.path.exists(path) or os.path.getsize(path) < over_mb * 1e6:
        return
    with open(path, "rb") as src, gzip.open(path + ".gz", "wb", compresslevel=4) as dst:
        shutil.copyfileobj(src, dst, 1 << 20)
    os.remove(path)


if __name__ == "__main__":
    sys.exit(main())
