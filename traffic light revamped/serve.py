"""  """"""
Serves front-end/ over http:// so the map editor (index.html) can fetch
map_data.json (browsers block fetch() of local files opened via file://),
and accepts POST /api/save from the editor's Save button to write the
current map straight back into map_data.json on disk.

Also exposes /api/signal/override, /api/signal/release and
/api/signal/overrides - a tiny JSON API any external Python or C++ script
can use to take control of a traffic light intersection while this server
is running (see the SIGNAL_OVERRIDES comment below for the full contract,
and backend/tools/traffic/signal_control.py / backend/tools/traffic/signal_control_example.cpp for
ready-to-run clients).

Run:
    python serve.py [--port N] [--no-browser]
Then open the printed URL in a browser. (--port: another port than 8765,
e.g. to try out changes beside a copy that is already running.)
"""

import base64
import binascii
import http.server
import importlib.util
import json
import os
import random
import re
import shutil
import socket
import socketserver
import subprocess
import sys
import threading
import time
import urllib.parse
import urllib.request
import uuid
import webbrowser

PORT = 8765
HERE = os.path.dirname(os.path.abspath(__file__))

# Project layout (post-reorg): serve.py stays at the project root; everything
# else lives under one of these three directories.
FRONTEND_DIR = os.path.join(HERE, "front-end")   # servable app: html/js/css + the LIVE map_data.json
BACKEND_DIR = os.path.join(HERE, "backend")       # processing/build tooling (tools/, engine/) and the FEAR backend
MAPS_DIR = os.path.join(HERE, "maps")             # map data assets: source .osm, CH bin/meta output, timestamped backups

MAP_DATA_PATH = os.path.join(FRONTEND_DIR, "map_data.json")

# Amenity icon images uploaded from the editor's Icon section land here, under
# a server-generated filename (never the client-supplied one - see
# /api/upload-icon below). icons/ sits at the project root (a sibling of
# front-end/, not inside it), so it's served via Handler.translate_path's
# special case below rather than the default cwd-relative static serving.
ICONS_DIR = os.path.join(HERE, "icons")
ICON_EXT_WHITELIST = {".png", ".jpg", ".jpeg", ".gif", ".webp"}
ICON_MAX_BYTES = 3 * 1024 * 1024

# Contraction Hierarchy preprocessor (backend/engine/routes/ch_preprocess.cpp). It reads
# map_data.json and writes map_data.ch.bin + map_data.ch.meta.json next to
# it (hardcoded in ch_preprocess.cpp's own argv handling) - i.e. next to
# MAP_DATA_PATH, in front-end/. This app wants that generated pair to live
# in maps/ instead (alongside the other map-data assets, not the served
# app files), so run_ch_preprocess() moves them there right after each run;
# CH_BIN_PATH/CH_META_PATH below are that final, maps/-rooted location, which
# is what the rest of this file (and ch_query.exe) actually reads from. The
# algorithm itself lives only in C++ (never reimplemented in Python/JS); this
# file just (re)compiles it and runs it. Recalculation is manual (the
# "Recalculate CH" sidebar button / POST /api/recalc-ch below) rather than
# automatic on every save, since a save can happen much more often than the
# routing graph actually needs to be refreshed.
CH_DIR = os.path.join(BACKEND_DIR, "engine", "routes")
CH_SRC = os.path.join(CH_DIR, "ch_preprocess.cpp")
CH_EXE = os.path.join(CH_DIR, "ch_preprocess.exe" if os.name == "nt" else "ch_preprocess")
CH_RAW_OUTPUT_BIN = os.path.join(FRONTEND_DIR, "map_data.ch.bin")
CH_RAW_OUTPUT_META = os.path.join(FRONTEND_DIR, "map_data.ch.meta.json")
CH_BIN_PATH = os.path.join(MAPS_DIR, "routing", "map_data.ch.bin")
CH_META_PATH = os.path.join(MAPS_DIR, "routing", "map_data.ch.meta.json")

# engine/routes/ch_query.cpp - the permanent bidirectional-Dijkstra/CH point-to-point
# query engine. Reads map_data.ch.bin (never map_data.json) and answers a
# single start/end query. Compiled on demand the same way as ch_preprocess.
CH_QUERY_SRC = os.path.join(CH_DIR, "ch_query.cpp")
CH_QUERY_EXE = os.path.join(CH_DIR, "ch_query.exe" if os.name == "nt" else "ch_query")

# backend/engine/traffic/sim_engine.cpp - the real-time vehicle simulation engine (see
# its own header comment). Unlike the CH tools, this is a long-running
# process with a websocket server, not a one-shot query - /api/sim/start
# spawns it as a background subprocess and /api/sim/stop tears it down;
# nothing here talks to it directly once it's running, the front-end
# (front-end/js/simulation/sim-client.js) connects its own websocket straight to
# SIM_ENGINE_PORT. Windows-only for now (winsock2, like the rest of this
# project's toolchain assumptions).
SIM_DIR = os.path.join(BACKEND_DIR, "engine", "traffic")
SIM_SRC = os.path.join(SIM_DIR, "sim_engine.cpp")
SIM_EXE = os.path.join(SIM_DIR, "sim_engine.exe" if os.name == "nt" else "sim_engine")
SIM_VEHICLES_PATH = os.path.join(MAPS_DIR, "vehicles", "vehicles.json")
SIM_DAY_DIR = os.path.join(MAPS_DIR, "vehicles", "day")  # the day of trips made for the simulation page
SIM_TRIP_GENERATOR = os.path.join(BACKEND_DIR, "tools", "traffic", "generate_vehicles.py")
SIM_WARM_UP_SEC = 900  # simulated before the hours asked for, so they don't begin on empty roads
SIM_LOG_PATH = os.path.join(SIM_DIR, "sim_engine.log")
SIM_DEFAULT_PORT = 8766

SIM_ENGINE_PROC = None   # subprocess.Popen | None
SIM_ENGINE_PORT = None
SIM_ENGINE_DAY = None    # settings of the day it is running, if any
SIM_PREPARING = None     # {"message", "proc"} while a day is being planned for it
SIM_ERROR = None         # why the last start failed, if it did after start_sim_engine returned
_sim_lock = threading.Lock()


def _sim_log(msg):
    print(f"[sim] {msg}", flush=True)


def ensure_sim_engine_binary():
    """Same on-demand compile pattern as ensure_ch_binary() (including the
    -static reasoning documented there), plus -lws2_32 for sim_engine.cpp's
    own hand-rolled websocket server and -lwinmm for timeBeginPeriod (tighter
    real-time pacing precision - see TimerResolutionGuard there)."""
    if not os.path.exists(SIM_SRC):
        return False
    sources = [SIM_SRC] + [os.path.join(folder, f) for folder, _, files in os.walk(os.path.dirname(SIM_DIR))
                           for f in files if f.endswith(".hpp")]
    if os.path.exists(SIM_EXE) and os.path.getmtime(SIM_EXE) >= max(map(os.path.getmtime, sources)):
        return True

    gxx = shutil.which("g++")
    if not gxx:
        _sim_log("g++ not found on PATH - skipping sim engine build")
        return False

    _sim_log("compiling sim_engine.cpp ...")
    result = subprocess.run(
        [gxx, "-O2", "-std=c++17", "-static", "-o", SIM_EXE, SIM_SRC, "-lws2_32", "-lwinmm"],
        cwd=SIM_DIR, capture_output=True, text=True,
    )
    if result.returncode != 0:
        _sim_log("g++ build FAILED:")
        sys.stderr.write(result.stderr)
        return False
    _sim_log(f"built {SIM_EXE}")
    return True


def sim_engine_status():
    """Polls the tracked subprocess (if any) and reports its live state.
    Also clears SIM_ENGINE_PROC if the process has exited on its own (ran to
    --sim-seconds, or crashed) so a stale handle doesn't linger."""
    global SIM_ENGINE_PROC, SIM_ENGINE_PORT, SIM_ENGINE_DAY, SIM_ERROR
    with _sim_lock:
        if SIM_ENGINE_PROC is not None and SIM_ENGINE_PROC.poll() is not None:
            if SIM_ENGINE_PROC.returncode:  # it did not end by itself: its log says why
                with open(SIM_LOG_PATH, encoding="utf-8", errors="replace") as f:
                    SIM_ERROR = "the engine stopped: " + (f.read().strip().splitlines() or ["no reason given"])[-1][:300]
            SIM_ENGINE_DAY = None
            SIM_ENGINE_PROC = None
            SIM_ENGINE_PORT = None
        running = SIM_ENGINE_PROC is not None
        return {"running": running, "port": SIM_ENGINE_PORT if running else None,
                "pid": SIM_ENGINE_PROC.pid if running else None, "day": SIM_ENGINE_DAY,
                "preparing": SIM_PREPARING["message"] if SIM_PREPARING else None, "error": SIM_ERROR}


def sim_day_settings(opts):
    """The day asked for on the simulation page, checked. The same settings as a
    test run of one day, and the same trips for the same seed."""
    try:
        day = {"tripsPerDay": int(opts.get("tripsPerDay") or 100000), "from": float(opts.get("from", 5)), "to": float(opts.get("to", 23)),
               "city": str(opts.get("city") or "all").strip(), "commuteShare": float(opts.get("commuteShare", 0.6)),
               "incidentsPerHour": float(opts.get("incidentsPerHour", 4)), "comply": float(opts.get("comply", 0.5)),
               "maxVehicles": int(opts["maxVehicles"]) if opts.get("maxVehicles") else None,
               "seed": int(opts["seed"]) if opts.get("seed") not in (None, "") else random.randrange(1, 10**6)}
    except (TypeError, ValueError) as e:
        raise ValueError(f"bad setting: {e}") from None
    if day["tripsPerDay"] < 1 or (day["maxVehicles"] is not None and day["maxVehicles"] < 1):
        raise ValueError("trips per day and vehicles on the road must be at least 1")
    if not 5 <= day["from"] < day["to"] <= 23:
        raise ValueError("the hours must lie between 05:00 and 23:00, the end after the start")
    if day["seed"] < 0:
        raise ValueError("the seed can't be negative")
    if not 0 <= day["commuteShare"] <= 1 or not 0 <= day["incidentsPerHour"] <= 60 or not 0 <= day["comply"] <= 1:
        raise ValueError("shares must be 0-1 and emergencies per hour 0-60")
    if day["city"].lower() != "all" and day["city"] not in testsuite_options()["cities"]:
        raise ValueError(f"no city called '{day['city']}' on the map")
    return day


def prepare_sim_day(day, job):
    """Plans the trips of `day` into SIM_DAY_DIR, or keeps the ones there if
    they are for the same day on the same map. Returns the trip file."""
    trips_path, key_path = os.path.join(SIM_DAY_DIR, "vehicles.json"), os.path.join(SIM_DAY_DIR, "settings.json")
    key = {k: day[k] for k in ("tripsPerDay", "city", "commuteShare", "incidentsPerHour", "seed")}
    key["madeFrom"] = [[os.path.getmtime(f), os.path.getsize(f)] for f in (MAP_DATA_PATH, SIM_TRIP_GENERATOR)]
    if _read_json(key_path) == key and os.path.exists(trips_path):
        return trips_path
    job["message"] = f"Planning {day['tripsPerDay']:,} trips"
    _sim_log(f"planning {day['tripsPerDay']:,} trips for the simulation page (seed {day['seed']})")
    os.makedirs(SIM_DAY_DIR, exist_ok=True)
    if os.path.exists(key_path):
        os.remove(key_path)  # what is there is about to be overwritten
    argv = [sys.executable, SIM_TRIP_GENERATOR, "--map", MAP_DATA_PATH, "--trips", str(day["tripsPerDay"]), "--seed", str(day["seed"]),
            "--commute-share", str(day["commuteShare"]), "--incidents-per-hour", str(day["incidentsPerHour"]), "--out-dir", SIM_DAY_DIR]
    if day["city"].lower() != "all":
        argv += ["--city", day["city"]]
    job["proc"] = subprocess.Popen(argv, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True, encoding="utf-8", errors="replace")
    _, errors = job["proc"].communicate()
    if job["proc"].returncode:
        raise RuntimeError((errors.strip().splitlines() or ["the trips could not be planned"])[-1])
    with open(key_path, "w", encoding="utf-8") as f:
        json.dump(key, f)
    return trips_path


def start_sim_engine(opts):
    """Spawns sim_engine.exe as a background, non-blocking subprocess (its
    stdout/stderr - periodic stats, warnings - go to SIM_LOG_PATH, since it
    runs indefinitely and nothing here reads its pipes as it goes). Returns
    the status dict; a start request while one is already running is a no-op
    that just reports the existing instance, rather than an error - the
    front-end's Start button shouldn't have to know or care whether a
    previous session's engine is still alive.

    With `opts["day"]` (see sim_day_settings) it runs those hours of a day made
    for it, like a test run does. Planning the trips takes a while, so this then
    returns at once and /api/sim/status tells how it is going (`preparing`)."""
    global SIM_PREPARING, SIM_ERROR
    status = sim_engine_status()
    if status["running"]:
        return {"ok": True, "status": "already-running", **status}
    if status["preparing"]:
        return {"ok": True, "status": "preparing", **status}

    if not os.path.exists(MAP_DATA_PATH):
        return {"ok": False, "error": "map_data.json not found"}
    if not os.path.exists(CH_BIN_PATH):
        return {"ok": False, "error": "no map_data.ch.bin yet - click Recalculate CH first"}
    if opts.get("day") and opts.get("mode") != "realistic":
        try:
            day = sim_day_settings(opts["day"])
        except ValueError as e:
            return {"ok": False, "error": str(e)}
        job = {"message": "Getting ready", "proc": None, "cancelled": False}
        with _sim_lock:
            if SIM_PREPARING:
                return {"ok": True, "status": "preparing"}
            SIM_PREPARING, SIM_ERROR = job, None

        def prepare():
            global SIM_PREPARING, SIM_ERROR
            error = None
            try:
                trips_path = prepare_sim_day(day, job)
                job["message"] = "Starting the engine"
                if not job["cancelled"]:
                    result = launch_sim_engine({**opts, "vehiclesPath": trips_path}, day, job)
                    error = result.get("error")
            except Exception as e:  # noqa: BLE001 - shown on the page
                error = str(e)
            with _sim_lock:
                if SIM_PREPARING is job:
                    SIM_PREPARING, SIM_ERROR = None, None if job["cancelled"] else error
        threading.Thread(target=prepare, daemon=True).start()
        return {"ok": True, "status": "preparing", **sim_engine_status()}
    SIM_ERROR = None
    return launch_sim_engine(opts)


def launch_sim_engine(opts, day=None, job=None):
    global SIM_ENGINE_PROC, SIM_ENGINE_PORT, SIM_ENGINE_DAY
    vehicles_path = opts.get("vehiclesPath") or SIM_VEHICLES_PATH
    if not os.path.exists(vehicles_path):
        return {"ok": False, "error": f"vehicle manifest not found at {vehicles_path} - "
                                       f"run backend/tools/traffic/generate_vehicles.py first"}
    if not ensure_sim_engine_binary():
        return {"ok": False, "error": "sim_engine.exe not available (g++ missing or build failed - check server console)"}

    port = int(opts.get("port") or SIM_DEFAULT_PORT)
    argv = [SIM_EXE, MAP_DATA_PATH, CH_BIN_PATH, vehicles_path, "--port", str(port),
            "--threads", str(max(2, (os.cpu_count() or 4) - 2))]  # leave some for the browser
    if day:
        start, end = (day["from"] - 5) * 3600, (day["to"] - 5) * 3600
        argv += ["--schedule", "--start", str(max(0, start - SIM_WARM_UP_SEC)), "--warm-until", str(start), "--sim-seconds", str(end),
                 "--comply", str(day["comply"])]
        if day["maxVehicles"]:
            argv += ["--concurrency", str(day["maxVehicles"])]
    elif opts.get("concurrency"):
        argv += ["--concurrency", str(int(opts["concurrency"]))]
    if opts.get("simSeconds") and not day:
        argv += ["--sim-seconds", str(float(opts["simSeconds"]))]
    if opts.get("rampSeconds"):
        argv += ["--ramp-seconds", str(float(opts["rampSeconds"]))]
    if opts.get("speed"):
        argv += ["--speed", "max" if opts["speed"] == "max" else str(float(opts["speed"]))]
    if opts.get("signalMode") in TESTSUITE_MODES:
        argv += ["--signal-mode", opts["signalMode"]]
    # Which vehicles the engine puts on the road - see sim_engine.cpp's SimMode.
    # "simulation" drives the vehicles.json manifest; "realistic" spawns nothing
    # and shows only the real, GPS-tracked vehicles fear_backend forwards in.
    # Also switchable on a running engine via the setSimMode websocket command,
    # so this only decides what it STARTS in.
    if opts.get("mode") in ("simulation", "realistic"):
        argv += ["--mode", opts["mode"]]

    with _sim_lock:
        if job and job["cancelled"]:
            return {"ok": True, "status": "stopped"}
        log_f = open(SIM_LOG_PATH, "w", encoding="utf-8")
        proc = subprocess.Popen(argv, cwd=SIM_DIR, stdout=subprocess.DEVNULL, stderr=log_f)
        SIM_ENGINE_PROC = proc
        SIM_ENGINE_PORT = port
        SIM_ENGINE_DAY = day
    _sim_log(f"started sim_engine.exe (pid {proc.pid}) on port {port} - log: {SIM_LOG_PATH}")
    return {"ok": True, "status": "started", "running": True, "port": port, "pid": proc.pid}


def stop_sim_engine():
    global SIM_ENGINE_PROC, SIM_ENGINE_PORT, SIM_ENGINE_DAY, SIM_PREPARING, SIM_ERROR
    with _sim_lock:
        if SIM_PREPARING:  # still planning the trips
            SIM_PREPARING["cancelled"] = True
            if SIM_PREPARING["proc"] and SIM_PREPARING["proc"].poll() is None:
                SIM_PREPARING["proc"].kill()
            SIM_PREPARING = None
        proc = SIM_ENGINE_PROC
        SIM_ENGINE_PROC = None
        SIM_ENGINE_PORT = None
        SIM_ENGINE_DAY = SIM_ERROR = None
    if proc is None or proc.poll() is not None:
        return {"ok": True, "status": "not-running"}
    proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
    _sim_log("stopped sim_engine.exe")
    return {"ok": True, "status": "stopped"}


# ============================================================
# TRAFFIC TEST SUITE - testsuite/run_suite.py simulates one or more days under
# every signal mode, on FEAR's engine and SUMO. The viewer's "Test suite" panel
# starts a run here, follows it through the run's status.json, and opens its
# dashboard/heatmap, which this server serves read-only under
# /testsuite-results/<run>/ (and the research results under
# /testsuite-research/). A run is its own
# process: it keeps going if this server stops, and the panel picks it up
# again from status.json.
# ============================================================
TESTSUITE_DIR = os.path.join(HERE, "testsuite")
TESTSUITE_RESULTS_DIR = os.path.join(TESTSUITE_DIR, "results")
TESTSUITE_RESEARCH_DIR = os.path.join(TESTSUITE_DIR, "research")
TESTSUITE_SCRIPT = os.path.join(TESTSUITE_DIR, "run_suite.py")
TESTSUITE_LOG_NAME = "run.log"
TESTSUITE_MODES = ("default", "emergency", "density", "nco", "planner")
TESTSUITE_GRID = "5x5 grid"  # testsuite/grid_map.py's made-up town, which only the test suite simulates
TESTSUITE_ENGINES = ("both", "fear", "sumo")
_testsuite_lock = threading.Lock()
TESTSUITE_PROC = None   # (subprocess.Popen, run id, start time) | None
TESTSUITE_VERSION = 2   # run_suite.py's SUITE_VERSION: days can be added to runs made with it
TESTSUITE_ENDED = ("done", "failed", "stopped", "unknown")


def _read_json(path):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def _pid_alive(pid):
    if not pid:
        return False
    if os.name == "nt":
        out = subprocess.run(["tasklist", "/FI", f"PID eq {int(pid)}", "/NH"], capture_output=True, text=True).stdout
        return str(int(pid)) in out
    try:
        os.kill(int(pid), 0)
        return True
    except OSError:
        return False


def testsuite_run_info(run_id, check_alive=True):
    """One run, as the panel lists it."""
    run_dir = os.path.join(TESTSUITE_RESULTS_DIR, run_id)
    results = _read_json(os.path.join(run_dir, "results.json"))
    status = _read_json(os.path.join(run_dir, "status.json")) or {}
    info = {"id": run_id, "phase": status.get("phase") or ("done" if results else "unknown"),
            "settings": (results or {}).get("settings") or status.get("settings") or {},
            "startedAt": ((results or {}).get("testRun") or {}).get("startedAt") or status.get("startedAt"),
            "hasDashboard": os.path.exists(os.path.join(run_dir, "dashboard.html")),
            "hasHeatmap": os.path.exists(os.path.join(run_dir, "heatmap.html")),
            "error": status.get("error")}
    info["engines"] = info["settings"].get("engines") or ["fear"]
    info["hasEngineCheck"] = os.path.exists(os.path.join(run_dir, "engines.html"))
    several = (results or {}).get("kind") == "days"
    if results:
        # A run of several days has results from its first finished day on.
        early = bool(info["settings"].get("stoppedEarly"))
        if not several and info["phase"] in TESTSUITE_ENDED:
            info["phase"] = "stopped" if early else "done"
        info["days"] = [{"day": d["day"], "seed": d["seed"]} for d in results["days"]] if several else []
        stopped_day = results.get("stoppedDay")
        if stopped_day and all(d["day"] != stopped_day["day"] for d in info["days"]):
            info["days"].append({"day": stopped_day["day"], "hours": stopped_day["hours"]})
        info["canExtend"] = info["settings"].get("suiteVersion") == TESTSUITE_VERSION and not early
        info["summary"] = {m: {"label": v.get("label"), "avgTripMin": v.get("avgTripMin"),
                               "avgResponseMin": (v.get("emergency") or {}).get("avgResponseMin")}
                           for m, v in (results.get("modes") or {}).items()}
    if not results or several:
        info["canProcess"] = testsuite_can_process(run_dir, info["settings"], status)
    if info["phase"] not in ("done", "failed", "stopped") and check_alive:
        # Still running, unless its process is gone.
        if not _pid_alive(status.get("pid")):
            info["phase"] = "stopped"
    if info["phase"] not in TESTSUITE_ENDED:
        info["progress"] = {k: status.get(k) for k in ("modes", "etaSec", "elapsedSec", "planned", "updatedAt", "day", "daysDone", "seed")}
    return info


def testsuite_can_process(run_dir, settings, status):
    """Whether a run that was cut off left enough to work out results (run_suite.py --process)."""
    folder = os.path.join(run_dir, f"day-{status.get('day') or 1:03d}") if (settings.get("days") or 1) > 1 else run_dir
    return (os.path.exists(os.path.join(folder, "vehicles.json")) and not os.path.exists(os.path.join(folder, "results.json"))
            and any(os.path.exists(os.path.join(folder, m, "summary.json")) for m in settings.get("modes") or []))


def testsuite_list():
    if not os.path.isdir(TESTSUITE_RESULTS_DIR):
        return []
    runs = []
    for name in sorted(os.listdir(TESTSUITE_RESULTS_DIR), reverse=True):
        if os.path.isdir(os.path.join(TESTSUITE_RESULTS_DIR, name)):
            runs.append(testsuite_run_info(name, check_alive=False))
    return runs


def testsuite_has_sumo():
    """Whether SUMO is installed, so a test can use it."""
    folder = os.path.join(TESTSUITE_DIR, "sumo")
    if folder not in sys.path:
        sys.path.append(folder)
    try:
        import sumo_home
        return bool(sumo_home.sumo_home())
    except Exception as e:
        print(f"[testsuite] SUMO can't be used: {e}", flush=True)
        return False


def testsuite_options():
    cities = []
    data = _read_json(MAP_DATA_PATH) or {}
    for a in data.get("areas") or []:
        if a.get("kind") == "jurisdiction" and a.get("polygon") and not a.get("default"):
            cities.append(a.get("name") or a.get("id"))
    return {"cities": sorted(set(cities), key=str.lower), "grid": TESTSUITE_GRID, "modes": list(TESTSUITE_MODES), "sumo": testsuite_has_sumo(),
            "research": os.path.exists(os.path.join(TESTSUITE_RESEARCH_DIR, "index.html")), "cpus": os.cpu_count() or 1}


def testsuite_active():
    """The run in progress, if any (started here or still running from before)."""
    with _testsuite_lock:
        if TESTSUITE_PROC and TESTSUITE_PROC[0].poll() is None:
            info = testsuite_run_info(TESTSUITE_PROC[1], check_alive=False)
            if not testsuite_status_is_current():  # it has not written its status yet
                info["phase"] = "starting"
                info.pop("progress", None)
            return info
    for run in testsuite_list():
        if run["phase"] not in TESTSUITE_ENDED:
            info = testsuite_run_info(run["id"])
            if info["phase"] not in TESTSUITE_ENDED:
                return info
    return None


def testsuite_status_is_current():
    """Whether status.json is from the process started here, not from before
    (a run that days are being added to already has one)."""
    _, run_id, started = TESTSUITE_PROC
    try:
        return os.path.getmtime(os.path.join(TESTSUITE_RESULTS_DIR, run_id, "status.json")) >= started - 1
    except OSError:
        return False


def testsuite_last_failure():
    """The run started from here, if it ended in an error before it could
    record one in its own folder (a bad setting, say): its id and log."""
    with _testsuite_lock:
        if not TESTSUITE_PROC or TESTSUITE_PROC[0].poll() in (None, 0):
            return None
        run_id = TESTSUITE_PROC[1]
        current = testsuite_status_is_current()
    if current:
        return None  # the run's own status says what happened
    return {"id": run_id, "log": testsuite_log_tail(run_id)}


def testsuite_start(opts):
    if testsuite_active():
        return {"ok": False, "error": "a test run is already in progress - wait for it or stop it first"}
    try:
        trips = int(opts["tripsPerDay"]) if opts.get("tripsPerDay") else None
        max_vehicles = int(opts["maxVehicles"]) if opts.get("maxVehicles") else None
        days = int(opts.get("days") or 1)
        hours = float(opts.get("hours", 18))
        seeds = [int(x) for x in opts.get("seeds") or []]
        commute = float(opts.get("commuteShare", 0.6))
        incidents = float(opts.get("incidentsPerHour", 4))
        speed = str(opts.get("speed", "max")).strip().lower()
        city = str(opts.get("city") or "all").strip()
        modes = [m for m in (opts.get("modes") or TESTSUITE_MODES) if m in TESTSUITE_MODES]
        engine = str(opts.get("engine") or "both").strip().lower()
        comply = float(opts.get("comply", 0.5))
    except (TypeError, ValueError) as e:
        return {"ok": False, "error": f"bad setting: {e}"}
    if trips is None and max_vehicles is None:
        return {"ok": False, "error": "give the trips per day, the most vehicles on the road, or both"}
    if any(v is not None and v < 1 for v in (trips, max_vehicles, days)):
        return {"ok": False, "error": "trips per day, vehicles on the road and days must be at least 1"}
    if any(x < 0 for x in seeds):
        return {"ok": False, "error": "seeds can't be negative"}
    if not 0.25 <= hours <= 18:
        return {"ok": False, "error": "hours must be between 0.25 and 18"}
    if not 0 <= commute <= 1 or not 0 <= incidents <= 60:
        return {"ok": False, "error": "commute share must be 0-1 and incidents per hour 0-60"}
    if speed != "max":
        try:
            if float(speed.rstrip("x")) <= 0:
                raise ValueError
        except ValueError:
            return {"ok": False, "error": "speed must be a number (times real time) or 'max'"}
    if engine not in TESTSUITE_ENGINES:
        return {"ok": False, "error": "the engine must be both, fear or sumo"}
    if engine != "fear" and not testsuite_has_sumo():
        return {"ok": False, "error": "SUMO is not installed on this computer - choose FEAR's engine"}
    if not 0 <= comply <= 1:
        return {"ok": False, "error": "the share of drivers who follow advice must be 0-1"}
    if not modes:
        return {"ok": False, "error": "choose at least one signal mode"}
    if city.lower() != "all" and city != TESTSUITE_GRID and city not in testsuite_options()["cities"]:
        return {"ok": False, "error": f"no city called '{city}' on the map"}

    run_id = time.strftime("%Y-%m-%d_%H-%M-%S")
    argv = ["--city", city, "--speed", speed, "--hours", str(hours), "--days", str(days),
            "--commute-share", str(commute), "--incidents-per-hour", str(incidents), "--modes", ",".join(modes),
            "--engine", engine, "--comply", str(comply)]
    if trips:
        argv += ["--trips-per-day", str(trips)]
    if max_vehicles:
        argv += ["--max-vehicles", str(max_vehicles)]
    if seeds:
        argv += ["--seeds", ",".join(map(str, seeds))]
    return testsuite_launch(run_id, argv)


def testsuite_add_days(opts):
    """More days, with new seeds, for a run that already has results."""
    if testsuite_active():
        return {"ok": False, "error": "a test run is already in progress - wait for it or stop it first"}
    run_id = str(opts.get("runId") or "")
    run = next((r for r in testsuite_list() if r["id"] == run_id), None)
    if not run or not run.get("canExtend"):
        return {"ok": False, "error": "days can't be added to this run"}
    try:
        days = int(opts.get("days") or 0)
    except (TypeError, ValueError):
        days = 0
    if days < 1:
        return {"ok": False, "error": "the number of days must be at least 1"}
    return testsuite_launch(run_id, ["--add-days", str(days)])


def testsuite_launch(run_id, args):
    global TESTSUITE_PROC
    argv = [sys.executable, "-u", TESTSUITE_SCRIPT, "--run-id", run_id, "--no-open", *args]
    os.makedirs(TESTSUITE_RESULTS_DIR, exist_ok=True)
    log_path = os.path.join(TESTSUITE_RESULTS_DIR, f".{run_id}.{TESTSUITE_LOG_NAME}")
    flags = (subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW) if os.name == "nt" else 0
    with open(log_path, "a", encoding="utf-8") as log:  # (more days, or late results, follow the log of the run itself)
        proc = subprocess.Popen(argv, cwd=HERE, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                creationflags=flags)
    with _testsuite_lock:
        TESTSUITE_PROC = (proc, run_id, time.time())
    print(f"[testsuite] started run {run_id} (pid {proc.pid})", flush=True)
    return {"ok": True, "runId": run_id}


def testsuite_process(opts):
    """Results of a run that was cut off, from the last checkpoint of its simulations."""
    if testsuite_active():
        return {"ok": False, "error": "a test run is in progress - wait for it or stop it first"}
    run = next((r for r in testsuite_list() if r["id"] == str(opts.get("runId") or "")), None)
    if not run or not run.get("canProcess"):
        return {"ok": False, "error": "this run left nothing to work out results from"}
    return testsuite_launch(run["id"], ["--process"])


def testsuite_stop(opts):
    """Ends the run where it is. Its results up to then are worked out, unless
    opts["now"]: then its programs are ended at once."""
    active = testsuite_active()
    if not active:
        return {"ok": True, "status": "not-running"}
    if not opts.get("now"):
        if active["phase"] in ("simulating", "stopping"):
            with open(os.path.join(TESTSUITE_RESULTS_DIR, active["id"], "stop"), "w"):
                pass  # run_suite.py looks for it
            print(f"[testsuite] stopping run {active['id']}", flush=True)
            return {"ok": True, "status": "stopping", "runId": active["id"]}
        if active["phase"] == "analysing":
            return {"ok": True, "status": "stopping", "runId": active["id"]}
    run_dir = os.path.join(TESTSUITE_RESULTS_DIR, active["id"])
    status = _read_json(os.path.join(run_dir, "status.json")) or {}
    pid = status.get("pid")
    with _testsuite_lock:
        if TESTSUITE_PROC and TESTSUITE_PROC[1] == active["id"] and TESTSUITE_PROC[0].poll() is None:
            pid = TESTSUITE_PROC[0].pid  # status.json may still be from before days were added
    if pid:
        if os.name == "nt":  # the run and the engines it started
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(int(pid))], capture_output=True)
        else:
            try:
                os.killpg(os.getpgid(int(pid)), 15)
            except OSError:
                pass
    status["phase"] = "stopped"
    try:
        with open(os.path.join(run_dir, "status.json"), "w", encoding="utf-8") as f:
            json.dump(status, f)
    except OSError:
        pass
    print(f"[testsuite] stopped run {active['id']}", flush=True)
    return {"ok": True, "status": "stopped", "runId": active["id"]}


def testsuite_log_path(run_id):
    return os.path.join(TESTSUITE_RESULTS_DIR, f".{run_id}.{TESTSUITE_LOG_NAME}")


def testsuite_log_tail(run_id, lines=12):
    try:
        with open(testsuite_log_path(run_id), encoding="utf-8", errors="replace") as f:
            return f.read()[-6000:].splitlines()[-lines:]
    except OSError:
        return []


def testsuite_log(run_id, since):
    """The run's log from byte `since` on, up to its last whole line."""
    if not re.fullmatch(r"[\w.-]+", run_id):
        raise ValueError("no such run")
    try:
        with open(testsuite_log_path(run_id), "rb") as f:
            size = f.seek(0, os.SEEK_END)
            start = since if 0 <= since <= size else 0
            f.seek(start)
            data = f.read(4_000_000)
    except OSError:
        return {"ok": True, "from": 0, "next": 0, "text": ""}
    data = data[:data.rfind(b"\n") + 1]
    return {"ok": True, "from": start, "next": start + len(data), "text": data.decode("utf-8", "replace").replace("\r\n", "\n")}


def testsuite_live(run_id, sim):
    """Asks one running simulation for a few seconds of its traffic, and returns the
    latest it has saved: (its number, bytes), (None, None) before the first one, or
    None when that simulation is not running (any more). The engines save a new one
    each time `watch` is touched (backend/engine/traffic/live_view.hpp)."""
    status = _read_json(os.path.join(TESTSUITE_RESULTS_DIR, run_id, "status.json")) if re.fullmatch(r"[\w.-]+", run_id) else None
    mode = ((status or {}).get("modes") or {}).get(sim)
    if not mode or not mode.get("running") or status.get("phase") != "simulating" or time.time() - status.get("updatedAt", 0) > 60:
        return None
    folder = os.path.join(TESTSUITE_RESULTS_DIR, run_id, *mode["folder"].split("/"))
    with open(os.path.join(folder, "watch"), "w"):
        pass
    try:
        with open(os.path.join(folder, "live.bin"), "rb") as f:
            at = os.fstat(f.fileno()).st_mtime_ns
            if time.time() - at / 1e9 > 15:
                return None, None  # from the last time somebody watched
            return str(at), f.read()
    except OSError:
        return None, None


# ============================================================
# FEAR BACKEND - backend/fear_backend/, the REST API + UDP LAN-discovery
# responder + sim-engine bridge the fear_* phone apps talk to. Launched from
# here at startup so `python serve.py` is the only command needed for a phone
# to connect (it used to be a separate uvicorn command). It runs as its own
# process (FastAPI/uvicorn, not this stdlib server) bound to every interface,
# since phones reach it over Wi-Fi - while this server itself stays
# loopback-only: the phone's map page is served read-only by fear_backend
# (its /web mount), never by this server, whose POST endpoints write
# map_data.json. Set FEAR_AUTOSTART=0 to skip launching it.
# ============================================================
FEAR_API_PORT = int(os.environ.get("FEAR_API_PORT", "8080"))
FEAR_DATA_DIR = os.path.join(BACKEND_DIR, "fear_backend", "data")
FEAR_LOG_PATH = os.path.join(FEAR_DATA_DIR, "fear_backend.log")

FEAR_BACKEND_PROC = None   # subprocess.Popen | None


def _fear_log(msg):
    print(f"[fear] {msg}", flush=True)


def fear_backend_already_running():
    """True if something already answers as fear_backend on its port (one
    started by hand, or left over from a serve.py that was killed hard) -
    launching a second copy would only fail to bind the port."""
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{FEAR_API_PORT}/health", timeout=1) as resp:
            return json.loads(resp.read()).get("service") == "fear_backend"
    except Exception:
        return False


def lan_ipv4():
    """This machine's address on the network the phones are on (the interface
    that holds the default route). A UDP connect() sends no packets - it only
    makes the OS pick the outbound interface."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("8.8.8.8", 80))
        return s.getsockname()[0]
    except OSError:
        return None
    finally:
        s.close()


def start_fear_backend():
    global FEAR_BACKEND_PROC
    if os.environ.get("FEAR_AUTOSTART", "1") == "0":
        return
    if fear_backend_already_running():
        _fear_log(f"fear_backend already running on port {FEAR_API_PORT} - not starting another")
        return
    missing = [m for m in ("uvicorn", "fastapi", "aiosqlite", "websockets") if importlib.util.find_spec(m) is None]
    if missing:
        _fear_log(f"fear_backend NOT started - missing {', '.join(missing)} for {sys.executable} "
                  f"(pip install {' '.join(missing)})")
        return
    os.makedirs(FEAR_DATA_DIR, exist_ok=True)
    log_f = open(FEAR_LOG_PATH, "w", encoding="utf-8")
    FEAR_BACKEND_PROC = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "backend.fear_backend.main:app",
         "--host", "0.0.0.0", "--port", str(FEAR_API_PORT)],
        cwd=HERE, stdout=log_f, stderr=subprocess.STDOUT,
    )
    ip = lan_ipv4()
    where = f"http://{ip}:{FEAR_API_PORT}" if ip else f"port {FEAR_API_PORT}"
    _fear_log(f"started fear_backend (pid {FEAR_BACKEND_PROC.pid}) - phones connect to {where} "
              f"(or find it by UDP broadcast) - log: {FEAR_LOG_PATH}")


def stop_fear_backend():
    global FEAR_BACKEND_PROC
    proc, FEAR_BACKEND_PROC = FEAR_BACKEND_PROC, None
    if proc is None or proc.poll() is not None:
        return
    if os.name == "nt":
        # A venv's python.exe is a launcher that runs the real interpreter as
        # a child process - terminating only the launcher can orphan the
        # actual server, still holding the port. Take down the whole tree.
        subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True)
    else:
        proc.terminate()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
    _fear_log("stopped fear_backend")


# ============================================================
# EXTERNAL SIGNAL CONTROL - lets any process (a Python or C++ script, see
# backend/tools/traffic/signal_control.py and backend/tools/traffic/signal_control_example.cpp, or the
# "Test override" button in the simulation viewer's own inspector) take
# control of a traffic light intersection over plain HTTP.
#
# This is a dumb in-memory registry, nothing more: it doesn't know about the
# map's actual topology (nodes/ways), doesn't validate that a wayId is a real
# approach at that node, and doesn't persist across a server restart. All the
# real meaning - forcing one approach green and every other red, freezing
# that intersection's phase clock while held, resuming it on release - lives
# entirely in the front-end (see front-end/js/core/redlight.js's "External control"
# section), which polls GET /api/signal/overrides and reacts to whatever's
# here. An unrecognized nodeId/wayId is simply ignored client-side (or, for a
# wayId that doesn't match any real approach, every lamp at that
# intersection shows red) - a safe, fail-red default rather than a crash.
#
# SIGNAL_OVERRIDES: nodeId -> {"greenLamps": [{"wayId": str, "movement":
#                               "through"|"right"}, ...], "controller": str,
#                               "token": str, "since": float (unix time)}
# greenLamps lists EXACTLY which (wayId, movement) lamps this hold forces
# green - every other lamp at that intersection is forced red. An empty list
# means "force every lamp red" (a full stop / emergency-preemption style
# hold) rather than picking any green. A single entry takes control of one
# of the (up to) 8 individual lamps at a 4-way intersection; multiple
# entries can force an arbitrary combination green at once - e.g. an entire
# approach (both its movements) or one of the paired-4-way scheme's own
# phases (see front-end/js/core/redlight.js's "Paired 4-way choreography" section).
#
# For backward compatibility, a request may instead send the OLDER
# {"wayId": str|None} shape (no movement granularity) - see do_POST below,
# which expands that into greenLamps = both movements of that wayId (or []
# if wayId is null), i.e. exactly the old "force this whole approach green"
# behaviour.
# ============================================================
SIGNAL_OVERRIDES = {}
_signal_lock = threading.Lock()


def _ch_log(msg):
    print(f"[ch] {msg}", flush=True)


def ensure_ch_binary():
    """(Re)compiles ch_preprocess.cpp with g++ if the binary is missing or
    older than its source. Returns True if a usable binary is ready.

    -static matters: without it, the compiled .exe dynamically links against
    the compiler's own runtime DLLs (libstdc++-6.dll etc.), findable only via
    PATH - which works fine when you run the .exe directly from the same
    shell g++ was found in, but not when THIS process later runs it via
    subprocess.run() from a plain double-clicked/task-launched Python (a
    different process environment) - it then fails immediately with no
    stdout/stderr, just a nonzero exit code. Static linking removes the
    dependency on the runtime DLLs being reachable at all."""
    if not os.path.exists(CH_SRC):
        return False
    if os.path.exists(CH_EXE) and os.path.getmtime(CH_EXE) >= os.path.getmtime(CH_SRC):
        return True

    gxx = shutil.which("g++")
    if not gxx:
        _ch_log("g++ not found on PATH - skipping contraction hierarchy build "
                 "(install a C++ toolchain, e.g. MSYS2 UCRT64, to enable it)")
        return False

    _ch_log("compiling ch_preprocess.cpp ...")
    result = subprocess.run(
        [gxx, "-O2", "-std=c++17", "-static", "-o", CH_EXE, CH_SRC],
        cwd=CH_DIR, capture_output=True, text=True,
    )
    if result.returncode != 0:
        _ch_log("g++ build FAILED:")
        sys.stderr.write(result.stderr)
        return False
    _ch_log(f"built {CH_EXE}")
    return True


_ch_lock = threading.Lock()


def run_ch_preprocess():
    """Runs the compiled CH tool against the current map_data.json (blocking).
    Never raises - a failed/skipped build just means routing data goes stale,
    it must not take the save/server down. Serialized: two rebuilds at once
    would write the same output files."""
    with _ch_lock:
        _run_ch_preprocess_locked()


def _run_ch_preprocess_locked():
    try:
        if not os.path.exists(MAP_DATA_PATH):
            return
        if not ensure_ch_binary():
            return
        result = subprocess.run(
            [CH_EXE, MAP_DATA_PATH], cwd=CH_DIR, capture_output=True, text=True,
        )
        for line in result.stdout.splitlines():
            print(line, flush=True)
        if result.returncode != 0:
            _ch_log(f"FAILED (exit {result.returncode})")
            if result.stderr:
                sys.stderr.write(result.stderr)
            return
        # ch_preprocess.exe always writes next to its input (front-end/) -
        # relocate the pair into maps/, this app's actual read location for
        # them (see the CH_BIN_PATH/CH_META_PATH comment above).
        os.makedirs(os.path.dirname(CH_BIN_PATH), exist_ok=True)
        if os.path.exists(CH_RAW_OUTPUT_BIN):
            os.replace(CH_RAW_OUTPUT_BIN, CH_BIN_PATH)
        if os.path.exists(CH_RAW_OUTPUT_META):
            os.replace(CH_RAW_OUTPUT_META, CH_META_PATH)
    except Exception as e:
        _ch_log(f"ERROR: {e}")


def ensure_ch_query_binary():
    """Same on-demand compile pattern as ensure_ch_binary() (including the
    -static reasoning documented there), for ch_query.cpp."""
    if not os.path.exists(CH_QUERY_SRC):
        return False
    if os.path.exists(CH_QUERY_EXE) and os.path.getmtime(CH_QUERY_EXE) >= os.path.getmtime(CH_QUERY_SRC):
        return True

    gxx = shutil.which("g++")
    if not gxx:
        _ch_log("g++ not found on PATH - skipping ch_query build")
        return False

    _ch_log("compiling ch_query.cpp ...")
    result = subprocess.run(
        [gxx, "-O2", "-std=c++17", "-static", "-o", CH_QUERY_EXE, CH_QUERY_SRC],
        cwd=CH_DIR, capture_output=True, text=True,
    )
    if result.returncode != 0:
        _ch_log("g++ build FAILED:")
        sys.stderr.write(result.stderr)
        return False
    _ch_log(f"built {CH_QUERY_EXE}")
    return True


class Handler(http.server.SimpleHTTPRequestHandler):
    # Browsers cache static files aggressively by default, which makes it
    # easy to keep looking at a stale editor.js/redlight.js after they've
    # been edited (a plain refresh doesn't always re-fetch). This is a local
    # dev server for actively-edited source, not a CDN, so disable caching
    # entirely - every GET always re-fetches the current file from disk.
    def end_headers(self):
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Pragma", "no-cache")
        self.send_header("Expires", "0")
        super().end_headers()

    def translate_path(self, path):
        # Every static file this app serves (editor.html, map-core.js,
        # map_data.json, ...) lives in front-end/, which main() chdir()s into
        # before serve_forever() - so the default SimpleHTTPRequestHandler
        # behavior (resolve relative to cwd) already covers all of it. The
        # one exception is /icons/... (uploaded amenity icons, referenced by
        # relative "icons/xxx.png" src from editor.html/simulation.html - see
        # /api/upload-icon below): that directory lives at the project root,
        # a sibling of front-end/ rather than inside it, so it needs its own
        # base directory instead of the cwd-relative default.
        url_path = path.split("?", 1)[0].split("#", 1)[0]
        if url_path.startswith(("/testsuite-results/", "/testsuite-research/")):
            # Finished runs' pages and data, read-only (GET only reaches here).
            prefix = "/" + url_path.split("/")[1]
            stripped = path[len(prefix):] or "/"
            saved_directory = self.directory
            self.directory = TESTSUITE_RESULTS_DIR if prefix == "/testsuite-results" else TESTSUITE_RESEARCH_DIR
            try:
                return super().translate_path(stripped)
            finally:
                self.directory = saved_directory
        if url_path == "/icons" or url_path.startswith("/icons/"):
            stripped = path[len("/icons"):] or "/"
            saved_directory = self.directory
            self.directory = ICONS_DIR
            try:
                return super().translate_path(stripped)
            finally:
                self.directory = saved_directory
        return super().translate_path(path)

    def do_GET(self):
        if self.path == "/api/signal/overrides":
            with _signal_lock:
                overrides = {
                    node_id: {"greenLamps": v["greenLamps"], "controller": v["controller"], "since": v["since"]}
                    for node_id, v in SIGNAL_OVERRIDES.items()
                }
            self._send_json(200, {"ok": True, "overrides": overrides})
            return
        if self.path == "/api/sim/status":
            self._send_json(200, {"ok": True, **sim_engine_status()})
            return
        if self.path == "/api/testsuite/runs":
            self._send_json(200, {"ok": True, "runs": testsuite_list(), "active": testsuite_active(),
                                  "lastFailure": testsuite_last_failure(), **testsuite_options()})
            return
        if self.path.startswith(("/api/testsuite/log?", "/api/testsuite/live?")):
            url = urllib.parse.urlsplit(self.path)
            q = {k: v[0] for k, v in urllib.parse.parse_qs(url.query).items()}
            try:
                if url.path.endswith("/log"):
                    self._send_json(200, testsuite_log(q.get("run", ""), int(q.get("from", 0))))
                    return
                clip = testsuite_live(q.get("run", ""), q.get("sim", ""))
            except (OSError, ValueError) as e:
                self._send_json(400, {"ok": False, "error": str(e)})
                return
            if clip is None:
                self._send_json(410, {"ok": False, "error": "this simulation is not running"})
            elif clip[0] is None or clip[0] == q.get("after"):
                self.send_response(204)
                self.end_headers()
            else:
                self.send_response(200)
                self.send_header("Content-Type", "application/octet-stream")
                self.send_header("Content-Length", str(len(clip[1])))
                self.send_header("X-Clip", clip[0])
                self.end_headers()
                self.wfile.write(clip[1])
            return
        if self.path == "/api/testsuite/status":
            active = testsuite_active()
            if active:
                active["log"] = testsuite_log_tail(active["id"])
            self._send_json(200, {"ok": True, "active": active, "lastFailure": testsuite_last_failure()})
            return
        super().do_GET()

    def do_POST(self):
        if self.path == "/api/signal/override":
            # See the SIGNAL_OVERRIDES comment above for the full contract.
            try:
                length = int(self.headers.get("Content-Length", 0))
                raw = self.rfile.read(length)
                body = json.loads(raw)
                node_id = str(body.get("nodeId", "")).strip()
                if not node_id:
                    raise ValueError("missing nodeId")

                if "greenLamps" in body and body["greenLamps"] is not None:
                    green_lamps = []
                    for lamp in body["greenLamps"]:
                        lamp_way_id = str(lamp.get("wayId", "")).strip()
                        movement = str(lamp.get("movement", "")).strip()
                        if not lamp_way_id or movement not in ("through", "right"):
                            raise ValueError(f"malformed greenLamps entry: {lamp!r}")
                        green_lamps.append({"wayId": lamp_way_id, "movement": movement})
                else:
                    # Legacy shape: a single wayId (or null for all-red) with
                    # no movement granularity - expands to "both movements of
                    # this approach", the old override's exact behaviour.
                    way_id_raw = body.get("wayId")
                    way_id = str(way_id_raw).strip() if way_id_raw not in (None, "") else None
                    green_lamps = (
                        [{"wayId": way_id, "movement": "through"}, {"wayId": way_id, "movement": "right"}]
                        if way_id else []
                    )

                controller = str(body.get("controller") or "unknown").strip()[:200]
                force = bool(body.get("force"))
                token = str(body.get("token") or "").strip() or uuid.uuid4().hex

                with _signal_lock:
                    existing = SIGNAL_OVERRIDES.get(node_id)
                    if existing and existing["token"] != token and not force:
                        self._send_json(409, {
                            "ok": False,
                            "error": f"'{node_id}' is already under external control (by {existing['controller']!r}) - pass force:true to steal it",
                        })
                        return
                    # The same token re-asserting (a script or the manual test
                    # UI switching which lamps are green) is a CHANGE to an
                    # existing hold, not a new one - keep the original "since"
                    # so it still reads as one continuous hold, not a series
                    # of fresh ones every time the forced lamps change. A
                    # brand new hold, or a force-steal from a different
                    # controller, does get a fresh "since".
                    since = existing["since"] if (existing and existing["token"] == token) else time.time()
                    SIGNAL_OVERRIDES[node_id] = {
                        "greenLamps": green_lamps, "controller": controller, "token": token, "since": since,
                    }
                self._send_json(200, {"ok": True, "token": token})
            except Exception as e:
                self._send_json(400, {"ok": False, "error": str(e)})
            return

        if self.path == "/api/signal/release":
            try:
                length = int(self.headers.get("Content-Length", 0))
                raw = self.rfile.read(length)
                body = json.loads(raw)
                node_id = str(body.get("nodeId", "")).strip()
                token = str(body.get("token") or "").strip()
                force = bool(body.get("force"))
                with _signal_lock:
                    existing = SIGNAL_OVERRIDES.get(node_id)
                    if existing and (force or existing["token"] == token):
                        del SIGNAL_OVERRIDES[node_id]
                self._send_json(200, {"ok": True})
            except Exception as e:
                self._send_json(400, {"ok": False, "error": str(e)})
            return

        if self.path == "/api/signal/release-all":
            # Admin/testing convenience (wired to no UI by default beyond the
            # per-row "Release" buttons, which force-release one at a time) -
            # clears every held override in one call, e.g. after a test
            # script crashed without releasing.
            with _signal_lock:
                SIGNAL_OVERRIDES.clear()
            self._send_json(200, {"ok": True})
            return

        if self.path == "/api/shutdown":
            self._send_json(200, {"ok": True})
            # A still-running sim_engine.exe has its own lifetime independent
            # of this HTTP server (see start_sim_engine) - closing the app
            # from the "Close" button should take it down too rather than
            # orphan it in the background.
            stop_sim_engine()
            # Run in a separate thread: shutdown() blocks until serve_forever's
            # loop exits, which can't happen from this same request-handling thread.
            stop_fear_backend()
            threading.Thread(target=self.server.shutdown, daemon=True).start()
            return

        if self.path == "/api/recalc-ch":
            # Manual trigger for the "Recalculate CH" sidebar button. Runs
            # synchronously (unlike the old auto-trigger) so the response
            # reflects a finished build, and the button can show real stats.
            try:
                run_ch_preprocess()
                meta = {}
                if os.path.exists(CH_META_PATH):
                    with open(CH_META_PATH, encoding="utf-8") as f:
                        meta = json.load(f)
                self._send_json(200, {"ok": True, "meta": meta})
            except Exception as e:
                self._send_json(500, {"ok": False, "error": str(e)})
            return

        # ============================================================
        # ROUTING - point-to-point shortest path via ch_query.exe.
        # `start`/`end` in the request body are each either a plain existing
        # node id string (unchanged since this endpoint was written), or, for
        # a point clicked mid-road, an object
        #   {nodeA, nodeB, distToA, distToB, directions}
        # built client-side (see routetest.js) - encoded here as a single
        # "V:nodeA:nodeB:distToA:distToB:directions" argv string, which
        # ch_query.cpp's parseEndpointSpec() decodes. Node ids in this project
        # are always plain alphanumeric, so ":" is a safe delimiter.
        # ============================================================
        if self.path == "/api/route":
            try:
                length = int(self.headers.get("Content-Length", 0))
                raw = self.rfile.read(length)
                body = json.loads(raw)

                def encode_endpoint(v):
                    if isinstance(v, dict):
                        node_a = str(v.get("nodeA", "")).strip()
                        node_b = str(v.get("nodeB", "")).strip()
                        directions = str(v.get("directions", "")).strip()
                        if not node_a or not node_b or directions not in ("AtoB", "BtoA", "both"):
                            raise ValueError("malformed virtual route endpoint")
                        dist_a = float(v.get("distToA", 0))
                        dist_b = float(v.get("distToB", 0))
                        return f"V:{node_a}:{node_b}:{dist_a}:{dist_b}:{directions}"
                    return str(v).strip()

                start = encode_endpoint(body.get("start", ""))
                end = encode_endpoint(body.get("end", ""))
                if not start or not end:
                    raise ValueError("missing start/end")
                if not os.path.exists(CH_BIN_PATH):
                    raise ValueError("no map_data.ch.bin yet - click Recalculate CH first")
                if not ensure_ch_query_binary():
                    raise ValueError("ch_query.exe not available (g++ missing or build failed - check server console)")

                result = subprocess.run(
                    [CH_QUERY_EXE, CH_BIN_PATH, start, end],
                    cwd=CH_DIR, capture_output=True, text=True,
                )
                if result.stderr:
                    sys.stderr.write(result.stderr)
                out = json.loads(result.stdout)
                self._send_json(200, out)
            except Exception as e:
                self._send_json(400, {"ok": False, "error": str(e)})
            return

        # ============================================================
        # LIVE SIMULATION ENGINE lifecycle - start/stop backend/engine/traffic/sim_engine.exe
        # as a background subprocess. The engine's own websocket server (not
        # this HTTP server) streams vehicle positions; front-end/js/simulation/sim-client.js
        # connects to it directly at ws://127.0.0.1:<port> once /api/sim/start
        # reports "started". See start_sim_engine()'s docstring for the body
        # shape (all fields optional).
        # ============================================================
        if self.path == "/api/sim/start":
            try:
                length = int(self.headers.get("Content-Length", 0))
                raw = self.rfile.read(length) if length else b"{}"
                opts = json.loads(raw) if raw.strip() else {}
                self._send_json(200, start_sim_engine(opts))
            except Exception as e:
                self._send_json(400, {"ok": False, "error": str(e)})
            return

        if self.path == "/api/sim/stop":
            try:
                self._send_json(200, stop_sim_engine())
            except Exception as e:
                self._send_json(400, {"ok": False, "error": str(e)})
            return

        if self.path == "/api/testsuite/start":
            try:
                length = int(self.headers.get("Content-Length", 0))
                raw = self.rfile.read(length) if length else b"{}"
                self._send_json(200, testsuite_start(json.loads(raw) if raw.strip() else {}))
            except Exception as e:
                self._send_json(400, {"ok": False, "error": str(e)})
            return

        if self.path == "/api/testsuite/add-days":
            try:
                length = int(self.headers.get("Content-Length", 0))
                raw = self.rfile.read(length) if length else b"{}"
                self._send_json(200, testsuite_add_days(json.loads(raw) if raw.strip() else {}))
            except Exception as e:
                self._send_json(400, {"ok": False, "error": str(e)})
            return

        if self.path == "/api/testsuite/process":
            try:
                length = int(self.headers.get("Content-Length", 0))
                raw = self.rfile.read(length) if length else b"{}"
                self._send_json(200, testsuite_process(json.loads(raw) if raw.strip() else {}))
            except Exception as e:
                self._send_json(400, {"ok": False, "error": str(e)})
            return

        if self.path == "/api/testsuite/stop":
            try:
                length = int(self.headers.get("Content-Length", 0))
                raw = self.rfile.read(length) if length else b"{}"
                self._send_json(200, testsuite_stop(json.loads(raw) if raw.strip() else {}))
            except Exception as e:
                self._send_json(400, {"ok": False, "error": str(e)})
            return

        if self.path == "/api/upload-icon":
            try:
                length = int(self.headers.get("Content-Length", 0))
                raw = self.rfile.read(length)
                body = json.loads(raw)
                filename = str(body.get("filename", ""))
                data_b64 = body.get("dataBase64", "")
                ext = os.path.splitext(filename)[1].lower()
                if ext not in ICON_EXT_WHITELIST:
                    raise ValueError(f"unsupported image type '{ext}' - use one of {sorted(ICON_EXT_WHITELIST)}")
                try:
                    raw_bytes = base64.b64decode(data_b64, validate=True)
                except (binascii.Error, ValueError):
                    raise ValueError("invalid base64 image data")
                if not raw_bytes:
                    raise ValueError("empty image data")
                if len(raw_bytes) > ICON_MAX_BYTES:
                    raise ValueError(f"image too large - max {ICON_MAX_BYTES // (1024 * 1024)}MB")

                os.makedirs(ICONS_DIR, exist_ok=True)
                # Never trust the client-supplied filename for the path on disk -
                # generate our own, only reusing the (already whitelisted) extension.
                out_name = f"{uuid.uuid4().hex}{ext}"
                with open(os.path.join(ICONS_DIR, out_name), "wb") as f:
                    f.write(raw_bytes)

                self._send_json(200, {"ok": True, "path": f"icons/{out_name}"})
            except Exception as e:
                self._send_json(400, {"ok": False, "error": str(e)})
            return

        if self.path != "/api/save":
            self.send_error(404, "Not found")
            return

        try:
            length = int(self.headers.get("Content-Length", 0))
            raw = self.rfile.read(length)
            data = json.loads(raw)
            if not isinstance(data, dict) or "nodes" not in data or "ways" not in data:
                raise ValueError("payload is missing nodes/ways")
            # Stale-copy guard: the editor says which saved version of the map
            # it started from. If the file has changed since (an area import,
            # another editor tab), saving would silently throw that work away.
            base = self.headers.get("X-Base-Saved-At")
            if base is not None and base != "force" and os.path.exists(MAP_DATA_PATH):
                with open(MAP_DATA_PATH, encoding="utf-8") as f:
                    current = (json.load(f).get("meta") or {}).get("savedAt") or "none"
                if base != current:
                    self._send_json(409, {"ok": False, "conflict": True, "serverSavedAt": current,
                                          "error": "the map on the server changed after this editor loaded it"})
                    return
            # One approach green at a time, whatever the editor sent - see backend/tools/maps/signal_rules.py.
            if HERE not in sys.path:  # main() chdirs into front-end/; keep backend/ importable however serve.py was launched
                sys.path.insert(0, HERE)
            from backend.tools.maps.signal_rules import normalize_signals
            signal_fix = normalize_signals(data)

            # Write to a temp file first and rename over the original so a
            # crash or interrupted request can't leave map_data.json half-written.
            tmp_path = MAP_DATA_PATH + ".tmp"
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(data, f, separators=(",", ":"))
            os.replace(tmp_path, MAP_DATA_PATH)

            self._send_json(200, {"ok": True, "signalsNormalized": signal_fix})
        except Exception as e:
            self._send_json(400, {"ok": False, "error": str(e)})

    def _send_json(self, status, payload):
        body = json.dumps(payload).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


class Server(socketserver.ThreadingMixIn, socketserver.TCPServer):
    # One thread per request: a long job (a 90 s routing-index rebuild after a
    # big map import, a route query) must not freeze every other request - the
    # viewer's polling, the editor loading the map. Shared state already sits
    # behind locks (_signal_lock, _sim_lock, _ch_lock).
    allow_reuse_address = True
    daemon_threads = True


def main():
    global PORT
    args = sys.argv[1:]
    if "--port" in args:
        PORT = int(args[args.index("--port") + 1])
    if "--no-browser" in args:
        os.environ["FEAR_OPEN_BROWSER"] = "0"
    os.chdir(FRONTEND_DIR)
    run_ch_preprocess()  # make sure the CH is fresh before we even start serving
    with Server(("127.0.0.1", PORT), Handler) as httpd:
        url = f"http://127.0.0.1:{PORT}/index.html"
        print(f"Serving {FRONTEND_DIR}  (icons/ from {ICONS_DIR})")
        print(f"Open {url}")
        start_fear_backend()
        # The launcher (launcher/fear.ps1, "Start FEAR") sets FEAR_OPEN_BROWSER=0
        # and opens the GUI itself once everything is up.
        if os.environ.get("FEAR_OPEN_BROWSER", "1") != "0":
            try:
                webbrowser.open(url)
            except Exception:
                pass
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass
        stop_sim_engine()  # don't orphan a running sim_engine.exe on Ctrl+C either
        stop_fear_backend()
        print("Server closed.")


if __name__ == "__main__":
    main()
