"""
Drives one day of traffic through SUMO under one signal mode, and writes the
same report files as FEAR's own engine, so everything in reports/ reads both.

    python testsuite/sumo/sumo_run.py <network folder> <trips file> --report <folder> --signal-mode nco

run_suite.py starts one of these per signal mode. SUMO moves the vehicles with
its own driver models; this program plays the traffic-light controller and, in
the two FEAR-NCO modes, the coordination centre, with the rules of the engine's redlights.hpp,
sim_engine.cpp, nco.hpp and planner_mode.hpp:

  default    the fixed timings drawn on the map
  emergency  the same, and green for an emergency vehicle 10 s before it arrives
  density    green to the approach with the most waiting, plus the same for emergencies
  nco        density signals, green as early as the queue and the deadline call
             for, junctions shared between emergencies by lowest total risk, new
             routes every 10 s and advice to drivers to keep their road free
  planner    as nco, but the study's full planner settles the routes of all
             emergency vehicles and who goes first at every light on their way
             together, every 5 s (city_planner.py)

What differs from FEAR's engine: SUMO's drivers keep to lanes (no squeezing
past in between), each light changes through 3 s of yellow and 1 s of red
instead of waiting for the junction to empty, and a vehicle stuck for 5 minutes
is moved on by SUMO ("teleported"; counted as a standoff untangled).

As with FEAR's engine, a run can be watched and stopped through the files
"watch" and "stop" in its report folder (see the engine's live_view.hpp), and
saves the report so far every few minutes in case the computer goes down.
"""

import argparse
import heapq
import json
import math
import os
import struct
import sys
import time
import xml.etree.ElementTree as ET
from array import array
from collections import defaultdict
from itertools import combinations, permutations

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import city_planner  # noqa: E402
import sumo_net  # noqa: E402

SUMO = sumo_net.sumo_home()
if not SUMO:
    raise SystemExit("SUMO is not installed")
sys.path.insert(0, os.path.join(SUMO, "tools"))
import traci  # noqa: E402
import traci.constants as V  # noqa: E402

BIN_SEC = 900
CRAWL, STOPPED = 10 / 3.6, 0.5
YELLOW, CLEAR = 3, 4             # a change of green: 3 s yellow, then 1 s all red
MIN_GREEN, MAX_GREEN = 6, 30
LEAD, GRACE = 10.0, 5.0
QUEUE_M = sumo_net.QUEUE_M
QUEUE_WEIGHT = {"bus": 10.0, "truck": 0.1, "motorcycle": 0.5}

# SUMO vehicle types: sizes and pulling power from generate_vehicles.py's
# ranges, headways and gaps from the engine's vehicles.hpp, speeds as the
# share of the limit its drivers keep to.
# class, length, width, top km/h, accel, decel, headway s, gap m, speed factor, its spread
TYPES = {
    "car": ("passenger", 4.55, 1.78, 105, 2.7, 3.0, 1.0, 1.5, 0.99, 0.06),
    "motorcycle": ("motorcycle", 2.05, 0.78, 95, 3.75, 3.5, 1.0, 1.0, 1.03, 0.06),
    "bus": ("bus", 8.5, 2.5, 72, 1.1, 2.0, 1.5, 2.5, 0.81, 0.05),
    "truck": ("truck", 9.0, 2.45, 70, 1.0, 2.0, 1.5, 2.5, 0.81, 0.05),
    "ambulance": ("emergency", 6.0, 2.15, 115, 3.1, 3.5, 1.0, 1.6, 1.32, 0.06),
    "firetruck": ("emergency", 9.75, 2.5, 90, 2.0, 2.2, 1.2, 2.2, 1.32, 0.06),
    "police": ("emergency", 4.75, 1.9, 125, 3.6, 3.8, 1.0, 1.3, 1.32, 0.06),
}


def hash01(i, salt):
    """The engine's own (vehicles.hpp): the same trip gets the same urgency and
    the same answer to advice on both engines."""
    m = 0xFFFFFFFF
    h = (i * 2654435761 & m) ^ (salt * 0x9E3779B9 + 0x7F4A7C15 & m)
    h ^= h >> 16
    h = h * 0x85EBCA6B & m
    h ^= h >> 13
    h = h * 0xC2B2AE35 & m
    h ^= h >> 16
    return h / 4294967295.0


def urgency_of(i):
    h = hash01(i, 77)
    return 1 if h < 0.636 else 2 if h < 0.868 else 3


class Trip:
    __slots__ = ("id", "type", "purpose", "person", "due", "start", "end", "home")

    def __init__(self, t, at):
        self.id, self.type, self.purpose, self.person = t["id"], t["vehicleType"], t.get("purpose") or "trip", t.get("personId", -1)
        self.due, self.start, self.end = t["departSec"], at.get(t["startNodeId"]), at.get(t["endNodeId"])
        self.home = t.get("homeAmenityId") or "" if t.get("emergency") else None  # None: not an emergency


def read_trips(path, at, until):
    """One trip per line, as generate_vehicles.py writes them: a day can hold millions."""
    trips = []
    with open(path, encoding="utf-8") as f:
        meta = json.loads(f.readline().partition('"meta":')[2].rpartition(',"vehicles"')[0])
        for line in f:
            if line.startswith("{"):
                t = json.loads(line.rstrip().rstrip(","))
                if t["departSec"] < until:
                    trips.append(Trip(t, at))
    return meta, trips


class EV:
    """An emergency vehicle: out to the incident, then back to its depot."""

    def __init__(self, trip, out, back):
        self.id, self.trip = trip.id, trip
        self.route, self.turn = out + back, len(out)   # route[turn:] is the way back
        self.i, self.pos, self.speed, self.crossing, self.on = 0, 0.0, 0.0, False, False
        self.arrived = None                            # when it reached the incident
        self.stood = 0.0
        self.next_look = 0.0

    @property
    def leg(self):
        return self.route[self.i:self.turn] if self.arrived is None else self.route[self.i:]

    target_scale = 1.0  # smaller on the 5x5 grid, whose ways are short

    def urgency(self):
        return urgency_of(self.id) if self.arrived is None else 3

    def deadline(self):
        if self.arrived is None:
            return self.trip.due + self.target_scale * 60.0 * (4 + 4 * urgency_of(self.id))
        return self.arrived + self.target_scale * 60.0 * 16


def lateness(ev, now, finish):
    """(chance of missing the deadline, expected lateness in seconds)"""
    sigma = max(5.0, 0.4 * (finish - now))
    z = (ev.deadline() - finish) / sigma
    miss = 0.5 * math.erfc(z / math.sqrt(2))
    return miss, sigma * (math.exp(-z * z / 2) / math.sqrt(2 * math.pi) - z * miss)


def risk(ev, now, finish):
    miss, late = lateness(ev, now, finish)
    return (0, 4, 2, 1)[ev.urgency()] * (miss + late / 60.0)


def extra_green(ev, now, finish):
    miss = lateness(ev, now, finish)[0]
    return 20.0 if miss > 0.2 else 10.0 if miss > 0.02 else 0.0


class Light:
    """One signalised junction. `way` is the approach with the green in the
    queue-driven modes; a hold gives it to an emergency vehicle."""

    def __init__(self, j, info):
        self.j, self.ways = j, info["ways"]
        self.links = [(i, mv == "right") for i, mv in info["links"]]
        t = info["table"]
        self.cycle, self.through, self.right = t["cycle"], t["colours"]["through"], t["colours"]["right"]
        self.shown = None
        self.way, self.since, self.next, self.next_at = None, -1e9, None, 0.0
        self.hold_way, self.hold_from, self.hold_until = None, 0.0, -1.0
        self.colour = {}

    def hold(self, way, t):
        if t >= self.hold_until or way != self.hold_way:
            self.hold_from = t
        self.hold_way, self.hold_until = way, t + GRACE

    def want(self, t, following):
        """Colour of every approach, for through traffic and for right turns."""
        if following:
            now = "G" if not self.next else "y" if t < self.next_at - CLEAR + YELLOW else "r"
            a = b = "".join(now if w == self.way else "r" for w in self.ways)
        else:
            k = int(t) % self.cycle
            a, b = self.through[k].replace("g", "G"), self.right[k].replace("g", "G")
        if t < self.hold_until:
            mine, age = self.ways.index(self.hold_way), t - self.hold_from

            def held(c):  # the others stop first, unless it has the green already
                others = "y" if age < YELLOW else "r"
                own = "G" if c[mine] == "G" or age >= CLEAR else "r"
                return "".join(own if i == mine else others if x != "r" else "r" for i, x in enumerate(c))
            a, b = held(a), held(b)
        return a, b

    def serve(self, t, weights, present):
        """The engine's density rule: the busiest approach next, 6 to 30 s of green each."""
        if self.next:
            if t >= self.next_at:
                self.way, self.since, self.next = self.next, t, None
            return
        others = sorted(w for w in present if w != self.way)
        if not others:
            return
        held = t - self.since
        if self.way is None or (self.way not in present and held >= MIN_GREEN) or held >= MAX_GREEN:
            self.next = max(others, key=lambda w: weights.get(w, 0.0))
            self.next_at = t + (CLEAR if self.way else 0)


class LiveView:
    """live.bin, as the engine's live_view.hpp writes it: a few seconds of traffic each time somebody asks."""

    FRAMES, MOST_BYTES, WALL_SEC = 11, 4 << 20, 1.2

    def __init__(self, run):
        self.run, self.dir = run, run.a.report
        self.seen, self.next_look = self.asked(), 0.0
        self.filming = self.unsent = False
        self.types = list(TYPES)
        self.lamps = []  # (light, approach, x, y, heading of the traffic)
        for e, v in run.edges.items():
            light = run.lights.get(v["to"])
            if light and v["way"] in light.ways:
                (ax, ay), (bx, by) = run.xy[v["from"]], run.xy[v["to"]]
                far = math.dist((ax, ay), (bx, by)) or 1.0
                dx, dy = (bx - ax) / far, (by - ay) / far
                back = min(10.0, far / 2)
                self.lamps.append((light, v["way"], [round(bx - dx * back, 1), round(by - dy * back, 1), round(dx, 3), round(dy, 3)]))
        remove(os.path.join(self.dir, "stop"))

    def asked(self):
        try:
            return os.stat(os.path.join(self.dir, "watch")).st_mtime_ns
        except OSError:
            return 0

    def tick(self, t):
        """Once per step. True when the run is to stop."""
        now = time.time()
        if now >= self.next_look:
            self.next_look = now + 0.2
            if os.path.exists(os.path.join(self.dir, "stop")):
                return True
            asked = self.asked()
            if asked != self.seen and not self.filming:
                self.seen, self.filming, self.started = asked, True, now
                self.frames, self.cars = [], bytearray()
            if self.unsent:
                self.send()
        if self.filming:
            self.frame(t)
            if len(self.frames) >= 2 and (len(self.frames) >= self.FRAMES or len(self.cars) > self.MOST_BYTES or now - self.started > self.WALL_SEC):
                self.filming = False
                head = json.dumps({"types": self.types, "lights": [p for _, _, p in self.lamps], "frames": self.frames}, separators=(",", ":")).encode()
                with open(os.path.join(self.dir, "live.tmp"), "wb") as f:
                    f.write(struct.pack("<I", len(head)) + head + self.cars)
                self.send()
        return False

    def send(self):
        try:
            os.replace(os.path.join(self.dir, "live.tmp"), os.path.join(self.dir, "live.bin"))
            self.unsent = False
        except PermissionError:  # somebody is reading the last one: again at the next look
            self.unsent = True

    def frame(self, t):
        run = self.run
        buf, p, count = run.ask(t, run.other_junction, V.VAR_POSITION, V.VAR_ANGLE, V.VAR_SPEED)
        integer, two, one = struct.Struct("!i").unpack_from, struct.Struct("!dd").unpack_from, struct.Struct("!d").unpack_from
        pack, n = struct.Struct("<iffhBB").pack, 0
        for _ in range(count):
            size = integer(buf, p)[0]
            vid = int(buf[p + 4:p + 4 + size])
            p += 4 + size
            x, y = two(buf, p + 3)
            angle, speed = one(buf, p + 22)[0], one(buf, p + 33)[0]
            p += 41
            if not abs(x) < 1e7:
                continue  # being moved on by SUMO, not on the road
            trip, heading = run.by_id[vid], math.radians(90.0 - angle)  # SUMO: clockwise from north, at the front bumper
            kind = trip.type if trip.type in TYPES else "car"
            half = TYPES[kind][1] / 2
            self.cars += pack(vid, x - math.cos(heading) * half, y - math.sin(heading) * half,
                              round(math.remainder(heading, 2 * math.pi) * 10000), min(255, max(0, int(speed * 4))),
                              self.types.index(kind) | (128 if trip.home is not None else 0))
            n += 1
        self.frames.append({"t": t, "n": n, "lights": "".join(light.colour.get(way, "r")[0].upper() for light, way, _ in self.lamps)})


def remove(path):
    if os.path.exists(path):
        os.remove(path)


class Run:
    def __init__(self, a):
        self.a, self.mode = a, a.signal_mode
        with open(os.path.join(a.net, "net.json"), encoding="utf-8") as f:
            self.d = d = json.load(f)
        self.edges, self.next, self.ahead, self.near = d["edges"], d["next"], d["ahead"], d["near"]
        self.xy = {j: v["xy"] for j, v in d["junctions"].items()}
        self.meta, self.trips = read_trips(a.trips, d["at"], a.sim_seconds)
        self.by_id = {t.id: t for t in self.trips}
        self.out, self.into = defaultdict(list), defaultdict(list)
        for e, v in self.edges.items():
            if v["open"]:
                self.out[v["from"]].append(e)
                self.into[v["to"]].append(e)
        self.depot = {x["id"]: d["at"].get(x["nodeId"]) for x in self.meta.get("depots", [])}
        self.lights = {j: Light(j, v) for j, v in d["lights"].items()}
        self.following = self.mode in ("density", "nco", "planner")
        self.advising = self.mode in ("nco", "planner")
        EV.target_scale = a.target_scale
        self.live = {e: v["speed"] for e, v in self.edges.items()}  # smoothed speed of the traffic on each road
        self.on_edge = {}
        self.evs, self.response, self.no_route = {}, {}, set()
        self.stats = dict(advised=0, followedAdvice=0)
        self.met = set()  # (junction, two emergency vehicles that needed it at once from different roads)
        self.way_out = {}  # emergency call: seconds its first route to the incident takes on empty roads
        # heat map: the engine's layout
        self.bins = max(1, math.ceil(a.sim_seconds / BIN_SEC))
        self.way_no = {w: i for i, w in enumerate(d["ways"])}
        self.jct_no = {j: i for i, j in enumerate(k for k, v in d["junctions"].items() if v["group"])}
        self.way_heat = array("f", bytes(4 * len(self.way_no) * self.bins * 2))
        self.jct_heat = array("f", bytes(4 * len(self.jct_no) * self.bins))
        self.info = {}  # per lane: what a vehicle on it counts towards
        self.crawled, self.stood, self.red = defaultdict(float), defaultdict(float), defaultdict(float)
        self.queued = {}  # vehicle -> since when it has stood at a red light
        self.told, self.kept_out = set(), set()
        self.weights, self.present = {}, {}
        self.now = dict(n=0, kmh=0.0, crawling=0, stopped=0)
        self.planner = city_planner.CityPlanner(self) if self.mode == "planner" else None

    # ---- routes (for emergency vehicles and advised drivers; the rest use SUMO's) ----

    def near_end(self, options, goal, at):
        return min(options, key=lambda e: self.edges[e]["length"] + math.dist(self.xy[self.edges[e][at]], self.xy[goal]))

    def fastest(self, start, goals, cost, limit=math.inf):
        """From the end of road piece `start` to the end of any in `goals`: (seconds, pieces after start)."""
        goals = set(goals)
        best, came, heap = {start: 0.0}, {}, [(0.0, start)]
        while heap:
            d, e = heapq.heappop(heap)
            if d > best[e]:
                continue
            if d > limit:
                break
            if e in goals and e != start:
                path = [e]
                while came[path[-1]] != start:
                    path.append(came[path[-1]])
                return d, path[::-1]
            for o in self.next.get(e, ()):
                nd = d + cost(o)
                if nd < best.get(o, math.inf):
                    best[o], came[o] = nd, e
                    heapq.heappush(heap, (nd, o))
        return math.inf, None

    def free_cost(self, e):
        return self.edges[e]["length"] / self.edges[e]["speed"] + 1.0

    def live_cost(self, e):
        return self.edges[e]["length"] / max(0.25, self.live[e]) + 1.0

    def ev_speed(self, e):
        """An emergency vehicle passes the others on a lightly used road and crawls with them on a full one."""
        v = self.edges[e]
        full = min(1.0, 2.0 * len(self.on_edge.get(e, ())) * 7.0 / max(7.0, v["length"] * v["lanes"]))
        return v["speed"] + (min(self.live[e], v["speed"]) - v["speed"]) * full

    def ev_cost(self, e):
        return self.edges[e]["length"] / max(0.25, self.ev_speed(e)) + 1.0

    # ---- trips ----

    def add(self, t):
        if t.start == t.end or t.start not in self.out or t.end not in self.into:
            return False
        a, b = self.near_end(self.out[t.start], t.end, "to"), self.near_end(self.into[t.end], t.start, "from")
        key = str(t.id)
        self.con.route.add(key, [a, b] if a != b else [a])
        self.con.vehicle.add(key, key, t.type if t.type in TYPES else "car", departLane="free")
        return True

    def send(self, t):
        """An emergency call: the quickest way out to the incident and back to the depot."""
        home = self.depot.get(t.home) or t.start
        if t.start == t.end or t.start not in self.out or t.end not in self.into:
            return False
        ways = []
        for first in self.out[t.start]:
            s, path = (0.0, []) if self.edges[first]["to"] == t.end else self.fastest(first, self.into[t.end], self.free_cost)
            if path is not None:
                ways.append((s + self.free_cost(first), [first] + path))
        if not ways:
            return False
        out = min(ways)[1]
        back = [] if home == t.end else self.fastest(out[-1], self.into.get(home, ()), self.free_cost)[1] or []
        key = str(t.id)
        self.con.route.add(key, out + back)
        self.con.vehicle.add(key, key, t.type, departLane="best")
        self.evs[t.id] = EV(t, out, back)
        self.way_out[t.id] = min(ways)[0]
        return True

    # ---- what is going on ----

    def lane(self, lane):
        """What a vehicle on this lane counts towards (worked out once per lane):
        its road piece (None inside a junction), the road's place in the heat map,
        the speed below which the road is slow, the junction it queues for, the
        distance to that junction from the start of the piece, and the light ahead."""
        e = lane[:lane.rfind("_")]
        v = self.edges.get(e)
        if v is None:
            got = (None, None, 0.0, self.jct_no.get(e[1:].split("_")[0]), 0.0, None)
        else:
            near, ahead = self.near.get(e), self.ahead.get(e)
            got = (e, self.way_no[v["way"]] * self.bins * 2, max(CRAWL, 0.35 * v["speed"]),
                   self.jct_no.get(near[0]) if near else None, v["length"] + near[2] if near else 0.0,
                   (self.lights[ahead[0]], ahead[1], v["length"] + ahead[2]) if ahead else None)
        self.info[lane] = got
        return got

    def ask(self, t, junction, *variables):
        """Some values of every vehicle, straight from SUMO's answer (the standard client
        takes several times as long to unpack it): the bytes, where they start, how many
        vehicles. Per vehicle its id, then per value: variable, status, type (1 byte each)
        and the value."""
        ans = self.con._sendCmd(V.CMD_SUBSCRIBE_JUNCTION_CONTEXT, (t, t + 1), junction, "uDu" + "u" * len(variables),
                                V.CMD_GET_VEHICLE_VARIABLE, 1e7, len(variables), *variables)
        ans.readLength()
        ans.read("!B")
        ans.readString()
        ans.read("!BB")
        count = ans.read("!i")[0]
        return ans._content, ans._pos, count

    def look(self, t, dt, keep_places):
        """Every vehicle's lane, place and speed."""
        buf, p, count = self.ask(t, self.any_junction, V.VAR_SPEED, V.VAR_LANE_ID, V.VAR_LANEPOSITION)
        integer, number = struct.Struct("!i").unpack_from, struct.Struct("!d").unpack_from
        info, lane_of, bin_no = self.info, self.lane, min(self.bins - 1, int((t - 1) // BIN_SEC))
        way_heat, jct_heat, bins, following = self.way_heat, self.jct_heat, self.bins, self.following
        total = crawling = stopped = n = 0
        sums, places, queued = defaultdict(float), {}, {}
        weights, present = defaultdict(lambda: defaultdict(float)), defaultdict(set)
        for _ in range(count):
            size = integer(buf, p)[0]
            vid = int(buf[p + 4:p + 4 + size])
            p += 4 + size
            speed = number(buf, p + 3)[0]
            size = integer(buf, p + 14)[0]
            name = bytes(buf[p + 18:p + 18 + size]).decode()
            p += 18 + size
            pos = number(buf, p + 3)[0]
            p += 11
            if not name:
                continue  # being moved on by SUMO, not on the road
            n += 1
            e, way, slow, jct, to_jct, light = info.get(name) or lane_of(name)
            total += speed
            if speed < CRAWL:
                crawling += 1
                self.crawled[vid] += dt
                if jct is not None and to_jct - pos < QUEUE_M:
                    jct_heat[jct * bins + bin_no] += dt
            if speed < STOPPED:
                stopped += 1
                self.stood[vid] += dt
            if e is None:
                continue
            cell = way + 2 * bin_no
            way_heat[cell] += dt
            if speed < slow:
                way_heat[cell + 1] += dt
            if keep_places:
                sums[e] += speed
                places.setdefault(e, []).append((pos, vid))
            if light:
                signal, approach, stop = light
                gap = stop - pos
                if speed < STOPPED and gap < QUEUE_M and signal.colour.get(approach) != "G":
                    self.red[vid] += dt
                    if following:
                        since = queued[vid] = self.queued.get(vid, t)
                        if vid not in self.kept_out:
                            weights[signal.j][approach] += (t - since) * QUEUE_WEIGHT.get(self.by_id[vid].type, 1.0)
                if following and gap <= max(15.0, 4.0 * speed):
                    present[signal.j].add(approach)
        if keep_places:
            keep = 0.9 ** dt
            for e in self.on_edge.keys() - places.keys():  # emptied: back to free flow
                self.live[e] = self.edges[e]["speed"]
            for e, vs in places.items():
                self.live[e] = self.live[e] * keep + sums[e] / len(vs) * (1 - keep)
            self.on_edge = places
        self.queued, self.weights, self.present = queued, weights, present
        self.now = dict(n=n, kmh=3.6 * total / n if n else 0.0, crawling=crawling, stopped=stopped)

    def follow_evs(self, t):
        """Where the emergency vehicles are. Returns those on the road."""
        here, alive = set(self.con.vehicle.getIDList()) if len(self.evs) else (), []
        for ev in list(self.evs.values()):
            key = str(ev.id)
            if key not in here:
                if ev.on:  # gone: back at its depot
                    self.response[ev.id] = (t if ev.arrived is None else ev.arrived) - ev.trip.due
                    del self.evs[ev.id]
                continue
            road = self.con.vehicle.getRoadID(key)
            if not road:
                continue  # being moved on by SUMO
            ev.on = True
            ev.speed, ev.crossing = self.con.vehicle.getSpeed(key), road.startswith(":")
            ev.stood = ev.stood + 1 if ev.speed < STOPPED else 0.0
            if not ev.crossing:
                ev.pos = self.con.vehicle.getLanePosition(key)
                if ev.route[ev.i] != road and road in ev.route[ev.i:]:
                    ev.i = ev.route.index(road, ev.i)
            if ev.arrived is None and (ev.i >= ev.turn or ev.i == ev.turn - 1 and (
                    ev.crossing or ev.pos > self.edges[ev.route[ev.i]]["length"] - 5.0)):
                ev.arrived = t
                if self.planner:
                    self.planner.arrived(ev, t)
                self.response[ev.id] = t - ev.trip.due
            alive.append(ev)
        return alive

    # ---- signals for emergency vehicles ----

    def light_before(self, ev, reach, seconds):
        """The next light on its way: (light, approach, seconds to it, vehicles in front, pieces after it)."""
        leg = ev.leg
        if not leg:
            return None
        if ev.crossing:
            j = self.lights.get(self.edges[leg[0]]["to"])
            return (j, self.edges[leg[0]]["way"], 0.0, 0, leg[1:]) if j else None
        pace = max(3.0, ev.speed)
        dist = self.edges[leg[0]]["length"] - ev.pos
        eta, queue = dist / pace, sum(p > ev.pos for p, _ in self.on_edge.get(leg[0], ()))
        for k, e in enumerate(leg):
            if k:
                length = self.edges[e]["length"]
                dist += length
                eta += length / (max(3.0, self.ev_speed(e)) if self.mode == "nco" else pace)
                queue += len(self.on_edge.get(e, ()))
            if dist > reach or eta > seconds:
                return None
            j = self.lights.get(self.edges[e]["to"])
            if j:
                return j, self.edges[e]["way"], eta, queue, leg[k + 1:]
        return None

    def give_way(self, evs, t):
        calls, nco = defaultdict(list), self.mode == "nco"
        for ev in evs:
            if ev.stood > 5.0 and not ev.crossing:
                continue  # held up by traffic a green can't clear; the others may as well go
            hit = self.light_before(ev, 1500.0 if nco else 600.0, 90.0 if nco else LEAD)
            if not hit:
                continue
            light, way, eta, queue, after = hit
            if not nco:
                light.hold(way, t)
                continue
            rest = sum(map(self.ev_cost, after))
            need = queue / 0.6
            if eta <= 5.0 + need + extra_green(ev, t, t + max(eta, need) + rest):
                calls[light.j].append((eta, ev.id, way, need, rest, ev))
        for j, cs in calls.items():
            light = self.lights[j]
            light.hold(self.first(sorted(cs, key=lambda c: c[:2]), light, t)[2], t)

    def first(self, calls, light, t):
        """Of several emergency vehicles that need one junction: who leads the order with the least total risk."""
        if len({c[2] for c in calls}) == 1:
            return calls[0]
        self.met.update((light.j, *sorted((a[1], b[1]))) for a, b in combinations(calls, 2) if a[2] != b[2])
        if t < light.hold_until:
            for c in calls:
                if c[2] == light.hold_way and c[0] < 12.0:
                    return c
        best, best_risk = None, math.inf
        for order in permutations(calls[:5]):
            total, free, way = 0.0, 0.0, None
            for eta, _, w, need, rest, ev in order:
                at = max(eta, free + 5.0 + need) if way is not None and way != w else eta
                total += risk(ev, t, t + at + rest)
                free, way = at, w
            if total < best_risk - 1e-9:
                best, best_risk = order[0], total
        return best

    # ---- nco: new routes and advice ----

    def reroute_evs(self, evs, t):
        for ev in evs:
            leg = ev.leg
            if ev.crossing or len(leg) < 2 or t < ev.next_look or self.edges[leg[0]]["length"] - ev.pos < 15.0:
                continue
            ev.next_look = t + 10.0
            now = sum(map(self.ev_cost, leg[1:]))
            cost, path = self.fastest(leg[0], [leg[-1]], self.ev_cost, 0.85 * now)
            if not path:
                continue
            self.take_route(ev, [leg[0]] + path)

    def take_route(self, ev, leg):
        """Sends it another way: the road pieces from the present one on. False if it has just passed the turn."""
        route = leg + (ev.route[ev.turn:] if ev.arrived is None else [])
        try:
            self.con.vehicle.setRoute(str(ev.id), route)
        except traci.TraCIException:
            return False
        ev.route, ev.i = route, 0
        ev.turn = len(leg) if ev.arrived is None else 0
        return True

    def crowded_ahead(self, evs):
        """The crowded roads emergency vehicles need within two minutes, with how many vehicles too many are on each."""
        wanted = {}
        for ev in evs:
            s = 0.0
            for e in ev.leg:
                s += self.ev_cost(e)
                if s > 120.0:
                    break
                v = self.edges[e]
                over = len(self.on_edge.get(e, ())) - 0.3 * max(1.0, v["length"] * v["lanes"] / 7.0)
                if e not in wanted and over > 0 and self.live[e] < 0.5 * v["speed"]:
                    wanted[e] = over
        return [((e,), over) for e, over in wanted.items()]

    def advise(self, stretches):
        """Asks drivers to avoid these stretches of road: [(pieces, vehicles too many)]."""
        share = (self.stats["followedAdvice"] + 1.0) / (self.stats["advised"] + 2.0)  # learned from how many followed so far
        wanted, parts = set(), []
        for pieces, over in stretches:
            pieces = [e for e in pieces if e not in wanted]
            wanted.update(pieces)
            parts.append((pieces, math.ceil(over / share)))
        self.kept_out = set()

        def cost(e):
            return self.live_cost(e) * (5.0 if e in wanted else 1.0)

        spare = 0
        for road, quota in ((e, quota if not k else None) for pieces, quota in parts for k, e in enumerate(pieces)):
            spare = spare if quota is None else quota  # (shared by the pieces of a stretch)
            back, seen = [(0.0, road)], {road}  # the roads leading to it, up to 400 m back
            while back:
                d, e = back.pop()
                for up in self.into.get(self.edges[e]["from"], ()):
                    if up in seen or up in wanted or e not in self.next.get(up, ()):
                        continue
                    seen.add(up)
                    length = self.edges[up]["length"]
                    for pos, vid in self.on_edge.get(up, ()):
                        gap = d + length - pos
                        if gap > 400.0 or vid in self.evs or (gap > 250.0 and (vid in self.told or spare <= 0)):
                            continue
                        key = str(vid)
                        try:
                            route, at = self.con.vehicle.getRoute(key), self.con.vehicle.getRouteIndex(key)
                        except traci.TraCIException:
                            continue  # it has arrived since the last look
                        if at < 0 or road not in route[at + 1:at + 12]:
                            continue
                        if gap < 250.0:
                            self.kept_out.add(vid)  # its light need not hurry
                        if vid in self.told or spare <= 0 or length - pos < 15.0 or route[at] != up:
                            continue
                        self.told.add(vid)
                        spare -= 1
                        self.stats["advised"] += 1
                        if hash01(vid, 91) >= self.a.comply:
                            continue
                        self.stats["followedAdvice"] += 1
                        path = self.fastest(up, [route[-1]], cost, sum(map(cost, route[at + 1:])))[1]
                        if path:
                            try:
                                self.con.vehicle.setRoute(key, [up] + path)
                            except traci.TraCIException:
                                pass  # already committed to its turn
                    if d + length < 400.0:
                        back.append((d + length, up))

    # ---- the run ----

    def start(self):
        a = self.a
        self.files = {k: os.path.join(a.report, f"sumo-{k}.xml") for k in ("types", "extra", "tripinfo", "edges")}
        with open(self.files["types"], "w", encoding="utf-8") as f:
            f.write("<routes>\n")
            for k, (cls, length, width, top, acc, dec, tau, gap, factor, dev) in TYPES.items():
                more = ' lcSpeedGain="5" lcAssertive="2" minGapLat="0.2"' if cls == "emergency" else ""
                # They keep to the route planned here: SUMO must not change it on its own.
                siren = '<param key="has.bluelight.device" value="true"/><param key="has.rerouting.device" value="false"/>' if cls == "emergency" else ""
                f.write(f'<vType id="{k}" vClass="{cls}" length="{length}" width="{width}" maxSpeed="{top / 3.6:.1f}" accel="{acc}" decel="{dec}" '
                        f'emergencyDecel="9" tau="{tau}" minGap="{gap}" speedFactor="normc({factor},{dev},{factor - 0.2:.2f},{factor + 0.2:.2f})"{more}>{siren}</vType>\n')
            f.write("</routes>\n")
        with open(self.files["extra"], "w", encoding="utf-8") as f:
            f.write(f'<additional><edgeData id="flow" file="sumo-edges.xml" freq="{BIN_SEC}" excludeEmpty="true" writeAttributes="left"/></additional>\n')
        cmd = [sumo_net.binary("sumo", SUMO), "-n", os.path.join(a.net, "net.net.xml"), "-r", self.files["types"], "-a", self.files["extra"],
               "--tripinfo-output", self.files["tripinfo"], "--tripinfo-output.write-unfinished", "--seed", str(a.seed),
               "--routing-algorithm", "CCH", "--device.rerouting.probability", "1", "--device.rerouting.period", "180",
               "--device.rerouting.adaptation-interval", "30", "--device.rerouting.adaptation-steps", "6",
               "--device.rerouting.threshold.factor", "1.15", "--time-to-teleport", "300",
               "--no-step-log", "--no-warnings", "--duration-log.disable", "--threads", str(a.threads)]
        if a.lateral:
            cmd += ["--lateral-resolution", str(a.lateral)]
        label = str(os.getpid())
        traci.start(cmd, label=label, stdout=sys.stderr)
        self.con = traci.getConnection(label)
        self.any_junction, self.other_junction = list(self.xy)[:2]
        self.con.simulation.subscribe([V.VAR_DEPARTED_VEHICLES_NUMBER, V.VAR_ARRIVED_VEHICLES_NUMBER, V.VAR_TELEPORT_STARTING_VEHICLES_NUMBER])

    def show(self, t):
        for light in self.lights.values():
            want = light.want(t, self.following)
            if want == light.shown:
                continue
            light.shown = want
            light.colour = dict(zip(light.ways, want[0]))
            self.con.trafficlight.setRedYellowGreenState(light.j, "".join(want[right][i] for i, right in light.links))

    def drive(self):
        a, trips = self.a, self.trips
        every = 2 if self.following else 4
        self.start()
        wall = self.started = time.time()
        i = added = departed = arrived = self.moved_on = self.reached = 0
        waiting = []  # due, held back by the limit on vehicles at once
        live, next_save = LiveView(self), wall + a.checkpoint
        with open(os.path.join(a.report, "timeseries.csv"), "w", encoding="utf-8") as series:
            series.write("t,onRoad,waitingToLeave,avgSpeedKmh,crawling,stopped,completed,emergencyOnRoad\n")
            for t in range(1, int(a.sim_seconds) + 1):
                while i < len(trips) and trips[i].due < t:
                    trip = trips[i]
                    i += 1
                    if trip.home is None:
                        waiting.append(trip)
                    elif self.send(trip):
                        added += 1
                    else:
                        self.no_route.add(trip.id)
                room = len(waiting) if not a.concurrency else max(0, a.concurrency - (added - arrived))
                for trip in waiting[:room]:
                    if self.add(trip):
                        added += 1
                    else:
                        self.no_route.add(trip.id)
                del waiting[:room]
                self.show(t - 1)
                self.con.simulationStep()
                got = self.con.simulation.getSubscriptionResults()
                departed += got[V.VAR_DEPARTED_VEHICLES_NUMBER]
                arrived += got[V.VAR_ARRIVED_VEHICLES_NUMBER]
                self.moved_on += got[V.VAR_TELEPORT_STARTING_VEHICLES_NUMBER]
                evs = self.follow_evs(t) if self.evs else []
                if t % every == 0:
                    self.look(t, every, self.advising or bool(evs))
                    if self.following:
                        for j, light in self.lights.items():
                            weights = self.weights.get(j, {})
                            if self.planner:
                                self.planner.account(light, t, every)
                                weights = self.planner.owed(j, weights)
                            light.serve(t, weights, self.present.get(j, ()))
                if self.planner:
                    for j, way in self.planner.greens(evs, t).items():
                        self.lights[j].hold(way, t)
                elif evs and self.mode != "default":
                    self.give_way(evs, t)
                if self.advising and t % 5 == 0:
                    self.kept_out = set()
                    if self.planner:
                        self.advise(self.planner.step(evs, t))
                    elif evs:
                        self.reroute_evs(evs, t)
                        self.advise(self.crowded_ahead(evs))
                if t % 60 == 0:
                    n, held = self.now, added - departed + len(waiting)
                    series.write(f"{t},{n['n']},{held},{n['kmh']:.2f},{n['crawling']},{n['stopped']},{arrived},{len(evs)}\n")
                    series.flush()
                    print(f"[sim t={t:.1f}s] active={departed - arrived} spawned={departed}/{len(trips)} waiting={held} "
                          f"completed={arrived} avgSpeed={n['kmh']:.1f}km/h", file=sys.stderr, flush=True)
                self.reached = t
                if live.tick(t):
                    break
                if time.time() >= next_save:
                    began = time.time()
                    self.report(checkpoint=True)
                    next_save = time.time() + max(a.checkpoint, 30 * (time.time() - began))
                if a.pace:
                    time.sleep(max(0.0, wall + t / a.pace - time.time()))
        self.con.close()

    # ---- the report ----

    def on_road(self):
        """At a checkpoint: {trip: (left at, metres driven, seconds without the delays)} for those still driving."""
        out, get = {}, self.con.vehicle
        for key in get.getIDList():
            left = get.getDeparture(key)
            out[int(key)] = (left, max(0.0, get.getDistance(key)), max(0.0, self.reached - left - get.getTimeLoss(key)))
        return out

    def report(self, checkpoint=False):
        """The report at the end, or as it stands so far (SUMO is then still writing its own files)."""
        a, until = self.a, self.reached
        path = lambda name: os.path.join(a.report, name)
        driving = self.on_road() if checkpoint else {}
        pending = set(map(int, self.con.simulation.getPendingVehicles())) if checkpoint else ()
        seen, counts = set(), defaultdict(int)
        with open(path("trips.tmp"), "w", encoding="utf-8") as f:
            f.write("id,type,purpose,personId,dueSec,departSec,arriveSec,status,distanceM,freeFlowSec,crawlSec,stoppedSec,redWaitSec,stops,responseSec,urgency\n")

            def row(t, status, depart=-1.0, arrive=-1.0, dist=0.0, free=0.0, stops=0):
                counts[status] += 1
                i = t.id
                free = self.way_out.get(i, free)
                f.write(f"{i},{t.type},{t.purpose},{t.person},{t.due:.1f},{depart:.1f},{arrive:.1f},{status},{dist:.0f},{free:.1f},{self.crawled.get(i, 0.0):.1f},"
                        f"{self.stood.get(i, 0.0):.1f},{self.red.get(i, 0.0):.1f},{stops},{self.response.get(i, -1.0):.1f},{urgency_of(i) if t.home is not None else 0}\n")

            for x in elements(self.files["tripinfo"], "tripinfo"):
                t = self.by_id[int(x.get("id"))]
                seen.add(t.id)
                row(t, "done" if float(x.get("arrival")) >= 0 else "unfinished", float(x.get("depart")), float(x.get("arrival")),
                    float(x.get("routeLength")), max(0.0, float(x.get("duration")) - float(x.get("timeLoss"))), int(x.get("waitingCount")))
            for t in self.trips:
                if t.id in seen or t.due >= until:
                    continue
                if t.id in self.no_route:
                    row(t, "noRoute")
                elif t.id in driving:
                    row(t, "unfinished", *(lambda left, dist, free: (left, -1.0, dist, free))(*driving[t.id]))
                elif checkpoint and t.id in self.crawled and t.id not in pending:
                    row(t, "unfinished", t.due)  # just arrived, but SUMO has not written it down yet
                else:
                    row(t, "notStarted")

        flow = array("f", bytes(4 * len(self.jct_no) * self.bins))
        for x in elements(self.files["edges"], "interval"):
            k = min(self.bins - 1, int(float(x.get("begin")) // BIN_SEC))
            for e in x:
                v = self.edges.get(e.get("id"))
                j = self.jct_no.get(v["to"]) if v else None
                if j is not None:
                    flow[j * self.bins + k] += float(e.get("left") or 0)
        with open(path("heat.tmp"), "wb") as f:
            for block in (self.way_heat, self.jct_heat, flow):
                block = array("f", block)
                if sys.byteorder != "little":
                    block.byteswap()
                f.write(block.tobytes())
        junctions = [{"id": self.d["junctions"][j]["group"], "x": self.xy[j][0], "y": self.xy[j][1], "signal": j in self.lights} for j in self.jct_no]
        wall = time.time() - self.started
        with open(path("summary.tmp"), "w", encoding="utf-8") as f:
            json.dump({"engine": "sumo", "signalMode": self.mode, "simSeconds": float(until), "binSec": float(BIN_SEC), "bins": self.bins,
                       "wallSeconds": round(wall, 1), "trips": len(self.trips), "completed": counts["done"], "unfinished": counts["unfinished"],
                       "notStarted": counts["notStarted"], "noRoute": counts["noRoute"], **self.stats, "emergencyMeetings": len(self.met), **(self.planner.summary() if self.planner else {}), "freeToIncident": True, "maxOnRoad": a.concurrency or None,
                       "untangled": self.moved_on, **({"checkpoint": True} if checkpoint else {}),
                       "heat": {"ways": list(self.way_no), "wayValues": ["vehicleSec", "slowVehicleSec"], "junctions": junctions,
                                "layout": "float32: ways x bins x wayValues, then junctions x bins (queuing vehicle-seconds), then junctions x bins (vehicles through)"}},
                      f, separators=(",", ":"))
        for name in ("trips.csv", "heat.bin", "summary.json"):
            os.replace(path(os.path.splitext(name)[0] + ".tmp"), path(name))
        if not checkpoint:
            for name in self.files.values():
                remove(name)
            print(f"[sim] report written to {a.report}; {dict(counts)}; {wall:.0f} s", file=sys.stderr)


def elements(path, tag):
    """The elements of a file SUMO may still be writing: its last one can be cut off."""
    if not os.path.exists(path):
        return
    try:
        for _, x in ET.iterparse(path):
            if x.tag == tag:
                yield x
                x.clear()
    except ET.ParseError:
        pass


def main():
    p = argparse.ArgumentParser(description="One day of traffic in SUMO under one signal mode.")
    p.add_argument("net", help="folder written by sumo_net.py")
    p.add_argument("trips", help="vehicles.json from generate_vehicles.py")
    p.add_argument("--report", required=True)
    p.add_argument("--signal-mode", choices=("default", "emergency", "density", "nco", "planner"), default="default")
    p.add_argument("--sim-seconds", type=float, default=64800)
    p.add_argument("--concurrency", type=int, default=0, help="most vehicles on the road at once (0 = no limit)")
    p.add_argument("--comply", type=float, default=0.5, help="share of drivers who follow advice (nco, planner)")
    p.add_argument("--target-scale", type=float, default=1.0, help="response targets as a share of 8, 12 and 16 minutes")
    p.add_argument("--pace", type=float, default=0.0, help="times real time (0 = as fast as possible)")
    p.add_argument("--threads", type=int, default=1)
    p.add_argument("--checkpoint", type=float, default=600, help="save the report so far every so many seconds of real time")
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--lateral", type=float, default=0.0, help="metres of side-to-side resolution (0 = vehicles keep to lanes)")
    args = p.parse_args()
    args.report = os.path.abspath(args.report)
    os.makedirs(args.report, exist_ok=True)
    run = Run(args)
    run.drive()
    run.report()


if __name__ == "__main__":
    main()
