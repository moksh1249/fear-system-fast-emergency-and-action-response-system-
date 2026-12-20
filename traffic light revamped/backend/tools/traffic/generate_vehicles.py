"""
Builds a day of traffic for the simulation engine: who drives, in what, from
where to where, and at what time of day.

The day runs from 05:00 to 23:00. Every trip carries its departure time
(`departSec`, seconds after 05:00) and its purpose. The engine replays them in
order with `--schedule`; the live GUI, which ignores the times, simply keeps
its chosen number of vehicles on the road by taking trips in this order.

How much traffic, when. There are two ways to say it:

--trips N plans exactly N trips for the day (plus the emergencies), however
many that is, and spreads their departures over the day by TRIP_CURVE:
busiest at 10:00 and 17:00, high at 14:00, low at 06:00 and 22:00, moderate
in between. Return journeys count towards N; when more people want to go home
in a minute than the curve allows, the rest leave a little later.

--max-vehicles N instead plans as many trips as it takes to keep the road
filled to a peak of N. The number of vehicles on the road follows the daily
curve in DAY_CURVE (a fraction of --max-vehicles): almost empty at 05:00,
rising to the morning peak at 10:00, easing until 12:00, up again until
14:00, down until 15:00, up to the evening peak at 17:00-18:00, easing until
21:00 and nearly empty by 23:00. For every minute the generator works out how
many vehicles are still driving (each trip has an estimated duration) and
starts enough new trips to reach the curve.

Where to. Every building on the map counts, inside a drawn zone or not: its
footprint gives an estimate of how many people live or work there (see
BUILDING_ROLES), at the road point nearest to it. The residential,
commercial and industrial zones drawn in the editor add to that (see
ZONE_EFFECT) without replacing it, so outlying buildings send and receive
their share of trips. Trip purposes:

  commute  people leave a home in the morning for a workplace (commercial,
           industrial or other employment), stay 4 to 11 hours and drive the
           same vehicle back in the evening. --commute-share sets the share of
           morning trips that are commutes.
  chores   shopping, school, clinics, visits: from a home to a shop, school,
           hospital or another home, and most come back after 20-120 minutes.
           Around midday some start from workplaces instead (lunch, errands).
  goods    trucks between industrial areas and shops or other businesses.
  bus      buses between distant points on main roads.
  emergency incidents through the day (--incidents-per-hour), each answered
           by an ambulance, fire engine or police car from the nearest depot.
           The vehicle drives to the incident and then back to its depot.

The same seed, map and settings always give the same day.

Run:
    python generate_vehicles.py                                  # whole map, peak 5000 on the road
    python generate_vehicles.py --city ghaziabad --max-vehicles 3000
    python generate_vehicles.py --trips 1000000                  # exactly a million trips
    python generate_vehicles.py --list-cities
    python generate_vehicles.py --out-dir some/folder --csv
"""

import argparse
import bisect
import csv
import heapq
import json
import math
import os
import random
import sys
from collections import Counter, defaultdict
from datetime import datetime, timezone

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.normpath(os.path.join(HERE, "..", "..", ".."))
MAP_DATA_PATH = os.path.join(PROJECT_ROOT, "front-end", "map_data.json")
VEHICLES_DIR = os.path.join(PROJECT_ROOT, "maps", "vehicles")

DAY_START_SEC = 5 * 3600
DAY_END_SEC = 23 * 3600

# (hour of day, fraction of --max-vehicles on the road), interpolated linearly.
DAY_CURVE = [
    (5.0, 0.03), (6.0, 0.10), (7.0, 0.30), (8.0, 0.60), (9.0, 0.85), (10.0, 1.00),
    (11.0, 0.78), (12.0, 0.62), (13.0, 0.74), (14.0, 0.82), (15.0, 0.66), (16.0, 0.82),
    (17.0, 0.97), (18.0, 1.00), (19.0, 0.78), (20.0, 0.52), (21.0, 0.28), (22.0, 0.12), (23.0, 0.04),
]

# --trips: how busy departures are at each hour, 1 = the busiest. Interpolated
# linearly, then scaled so the day adds up to the number of trips asked for.
TRIP_CURVE = [
    (5.0, 0.06), (6.0, 0.15), (7.0, 0.35), (8.0, 0.55), (9.0, 0.80), (10.0, 1.00),
    (11.0, 0.75), (12.0, 0.55), (13.0, 0.65), (14.0, 0.80), (15.0, 0.60), (16.0, 0.75),
    (17.0, 1.00), (18.0, 0.80), (19.0, 0.60), (20.0, 0.50), (21.0, 0.35), (22.0, 0.15), (23.0, 0.05),
]

# Mix of the ordinary traffic (emergency vehicles come from incidents only).
DEFAULT_VEHICLE_MIX = {"car": 0.82, "motorcycle": 0.12, "bus": 0.03, "truck": 0.03}

EMERGENCY_TYPES = ("ambulance", "firetruck", "police")
INCIDENT_TYPE_SHARE = {"ambulance": 0.6, "police": 0.3, "firetruck": 0.1}

VEHICLE_PROFILES = {
    "car":        {"length": (4.0, 5.1), "width": (1.6, 1.95), "maxSpeedKmh": (90, 120), "accelMps2": (2.2, 3.2)},
    "motorcycle": {"length": (1.8, 2.3), "width": (0.65, 0.9), "maxSpeedKmh": (80, 110), "accelMps2": (3.0, 4.5)},
    "bus":        {"length": (7.0, 10.0), "width": (2.4, 2.6), "maxSpeedKmh": (60, 85), "accelMps2": (0.8, 1.4)},
    "truck":      {"length": (6.0, 12.0), "width": (2.3, 2.6), "maxSpeedKmh": (60, 80), "accelMps2": (0.7, 1.3)},
    "ambulance":  {"length": (5.5, 6.5), "width": (2.0, 2.3), "maxSpeedKmh": (100, 130), "accelMps2": (2.6, 3.6)},
    "firetruck":  {"length": (8.5, 11.0), "width": (2.4, 2.6), "maxSpeedKmh": (80, 100), "accelMps2": (1.6, 2.4)},
    "police":     {"length": (4.5, 5.0), "width": (1.8, 2.0), "maxSpeedKmh": (110, 140), "accelMps2": (3.0, 4.2)},
}

# Rough door-to-door speed used only to estimate how long a trip keeps its
# vehicle on the road (m/s along the road), and the road distance per metre
# of straight line.
TYPICAL_SPEED = {"car": 7.0, "motorcycle": 7.5, "bus": 5.0, "truck": 5.5}
DETOUR = 1.35

# Every building, wherever it is, holds people: residents, jobs and visitors,
# estimated from its footprint. Per m² of footprint (floors x 1 / m² each):
#   (residents, jobs, visits for errands)
# A house of 100 m² on two floors houses about 8 people; a 500 m² block of
# five-storey flats about 100; a 300 m² shop on two floors about 25 jobs.
BUILDING_ROLES = {
    "residential": (2 / 25, 0.0, 0.0), "house": (2 / 25, 0.0, 0.0), "apartments": (5 / 25, 0.0, 0.0),
    "yes": (1.5 / 25, 0.15 / 20, 0.0),  # untagged: mostly homes, a few shops
    "commercial": (0.0, 2 / 20, 2 / 40), "retail": (0.0, 1 / 25, 1 / 15), "office": (0.0, 3 / 12, 0.0),
    "industrial": (0.0, 1 / 50, 0.0), "civic": (0.0, 2 / 25, 1 / 60), "hospital": (0.0, 3 / 20, 3 / 30),
    "clinic": (0.0, 1 / 20, 1 / 10), "school": (0.0, 2 / 40, 2 / 10), "religious": (0.0, 1 / 200, 1 / 20),
}
# The zones drawn in the editor make their kind of place more likely without
# replacing the buildings: every road point inside a zone gets a base weight
# (a share of the median weight of a road point that has buildings, so a
# district drawn where no buildings are mapped still sends and receives
# trips), and buildings inside a matching zone count a little more.
ZONE_EFFECT = {  # zoneType: {weight: (base as a share of the median, multiplier for buildings inside)}
    "residential": {"home": (0.5, 1.25)},
    "commercial": {"work": (0.5, 1.25), "chores": (0.5, 1.25), "goods": (0.5, 1.0)},
    "industrial": {"work": (0.5, 1.25), "goods": (1.0, 1.0)},
    "military": {"work": (0.25, 1.0)},
}
MAIN_ROADS = {"trunk", "primary", "secondary", "tertiary", "trunk_link", "primary_link", "secondary_link"}

MIN_DRIVER_AGE, MAX_DRIVER_AGE = 18, 75
MIN_TRIP_M = 400.0


# ---------------------------------------------------------------------------
# Routable road graph (same edges as backend/engine/routes/ch_preprocess.cpp)
# ---------------------------------------------------------------------------

def isRoutableHighway(hw):
    excluded = {
        "footway", "path", "steps", "track", "cycleway", "pedestrian",
        "bridleway", "construction", "proposed", "platform", "elevator",
        "corridor", "razed", "raceway",
    }
    return bool(hw) and hw not in excluded


def build_directed_edges(nodes, ways):
    adj, touched = {}, set()

    def add_edge(a, b):
        adj.setdefault(a, []).append(b)
        touched.add(a)
        touched.add(b)

    for way in ways:
        tags = way.get("tags") or {}
        if not isRoutableHighway(tags.get("highway", "")) or tags.get("access") == "no":
            continue
        way_nodes = way.get("nodes") or []
        if len(way_nodes) < 2 or any(nid not in nodes for nid in way_nodes):
            continue
        oneway, junction = tags.get("oneway", ""), tags.get("junction", "")
        forward, backward = True, True
        if oneway == "yes":
            backward = False
        elif oneway == "-1":
            forward = False
        elif oneway != "no" and junction == "roundabout":
            backward = False
        for a, b in zip(way_nodes, way_nodes[1:]):
            if forward:
                add_edge(a, b)
            if backward:
                add_edge(b, a)

    join_groups = {}
    for nid in touched:
        jg = (nodes[nid].get("tags") or {}).get("join_group")
        if jg:
            join_groups.setdefault(jg, []).append(nid)
    for members in join_groups.values():
        for a in members:
            for b in members:
                if a != b:
                    add_edge(a, b)
    return adj, touched


def strongly_connected_components(all_nodes, adj):
    """Iterative Kosaraju. Any two nodes of one component can reach each other."""
    visited, order = set(), []
    for start in all_nodes:
        if start in visited:
            continue
        visited.add(start)
        stack = [(start, iter(adj.get(start, ())))]
        while stack:
            node, it = stack[-1]
            for nxt in it:
                if nxt not in visited:
                    visited.add(nxt)
                    stack.append((nxt, iter(adj.get(nxt, ()))))
                    break
            else:
                order.append(node)
                stack.pop()
    radj = {}
    for u, vs in adj.items():
        for v in vs:
            radj.setdefault(v, []).append(u)
    seen, comps = set(), []
    for node in reversed(order):
        if node in seen:
            continue
        seen.add(node)
        comp, stack = [node], [node]
        while stack:
            for nb in radj.get(stack.pop(), ()):
                if nb not in seen:
                    seen.add(nb)
                    comp.append(nb)
                    stack.append(nb)
        comps.append(comp)
    return comps


def largest_connected_component(nodes, ways):
    adj, touched = build_directed_edges(nodes, ways)
    # Sorted: set order changes from one Python process to the next, and the
    # same seed must always give the same day.
    comps = strongly_connected_components(sorted(touched), adj)
    return sorted(max(comps, key=len)) if comps else []


# ---------------------------------------------------------------------------
# Geometry
# ---------------------------------------------------------------------------

def point_in_polygon(x, y, poly):
    inside, j = False, len(poly) - 1
    for i in range(len(poly)):
        xi, yi, xj, yj = poly[i]["x"], poly[i]["y"], poly[j]["x"], poly[j]["y"]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi:
            inside = not inside
        j = i
    return inside


def polygon_area(poly):
    a = 0.0
    for i in range(len(poly)):
        p, q = poly[i], poly[(i + 1) % len(poly)]
        a += p["x"] * q["y"] - q["x"] * p["y"]
    return abs(a) / 2


def polygon_centroid(polygon):
    return {"x": sum(p["x"] for p in polygon) / len(polygon), "y": sum(p["y"] for p in polygon) / len(polygon)}


class NearestNode:
    """Grid lookup of the nearest routable road point."""

    def __init__(self, nodes, ids, cell=150.0):
        self.cell, self.nodes, self.grid = cell, nodes, defaultdict(list)
        for nid in ids:
            n = nodes[nid]
            self.grid[(int(n["x"] // cell), int(n["y"] // cell))].append(nid)

    def find(self, x, y, max_rings=12):
        cx, cy = int(x // self.cell), int(y // self.cell)
        best, best_d2 = None, None
        for r in range(max_rings + 1):
            for gx in range(cx - r, cx + r + 1):
                for gy in range(cy - r, cy + r + 1):
                    if max(abs(gx - cx), abs(gy - cy)) != r:
                        continue
                    for nid in self.grid.get((gx, gy), ()):
                        n = self.nodes[nid]
                        d2 = (n["x"] - x) ** 2 + (n["y"] - y) ** 2
                        if best_d2 is None or d2 < best_d2:
                            best, best_d2 = nid, d2
            if best is not None and r >= 1:
                return best
        return best


class WeightedPicker:
    def __init__(self, items, weights):
        pairs = [(i, w) for i, w in zip(items, weights) if w > 0]
        self.items = [p[0] for p in pairs]
        self.cum, total = [], 0.0
        for _, w in pairs:
            total += w
            self.cum.append(total)
        self.total = total

    def __bool__(self):
        return self.total > 0

    def pick(self, rng):
        return self.items[bisect.bisect_left(self.cum, rng.random() * self.total)]


# ---------------------------------------------------------------------------
# The city: where people live, work and go
# ---------------------------------------------------------------------------

def in_area(x, y, area):
    """Is the point on this area's ground? An area can have several parts, each
    an outline followed by its holes; a plain one only has its outline."""
    inside = False
    for part in area.get("parts") or [[area["polygon"]]]:
        for ring in part:
            if point_in_polygon(x, y, ring):
                inside = not inside
    return inside


def drawn_areas(map_data, kind):
    """The default areas ("Unzoned land", "Unassigned locality") are only the
    ground nobody has drawn on, so they say nothing about it."""
    return [a for a in map_data.get("areas") or []
            if a.get("kind") == kind and a.get("polygon") and not a.get("default")]


def list_cities(map_data):
    return drawn_areas(map_data, "jurisdiction")


def find_city(map_data, name):
    for a in list_cities(map_data):
        if (a.get("name") or "").strip().lower() == name.strip().lower():
            return a
    known = ", ".join(sorted({a.get("name") or a["id"] for a in list_cities(map_data)})) or "none drawn"
    raise ValueError(f"no city called '{name}' on the map (cities: {known})")


class City:
    def __init__(self, map_data, city_name=None):
        nodes, ways = map_data["nodes"], map_data["ways"]
        self.nodes = nodes
        routable = largest_connected_component(nodes, ways)
        if city_name:
            area = find_city(map_data, city_name)
            self.name = area.get("name") or area["id"]
            routable = [n for n in routable if in_area(nodes[n]["x"], nodes[n]["y"], area)]
        else:
            self.name = "whole map"
        if len(routable) < 50:
            raise ValueError(f"only {len(routable)} connected road points in {self.name} - too few for a day of traffic")
        self.routable = routable
        self.nearest = NearestNode(nodes, routable)

        # Districts: the zones drawn in the editor.
        self.zones = []
        counts = Counter()
        for a in drawn_areas(map_data, "zone"):
            ztype = a.get("zoneType") or "zone"
            counts[ztype] += 1
            label = (a.get("name") or "").strip() or f"{ztype} zone {counts[ztype]}"
            self.zones.append({"id": a["id"], "type": ztype, "name": label, "polygon": a["polygon"], "parts": a.get("parts")})
        self.zone_of = {}
        for nid in routable:
            n = nodes[nid]
            for z in self.zones:
                if in_area(n["x"], n["y"], z):
                    self.zone_of[nid] = z
                    break

        weights = {k: Counter() for k in ("home", "work", "chores", "goods")}
        self.buildings_used = Counter()
        for b in map_data.get("buildings") or []:
            btype = (b.get("tags") or {}).get("building") or "yes"
            role = BUILDING_ROLES.get(btype)
            if not role or len(b.get("polygon") or []) < 3:
                continue
            c = polygon_centroid(b["polygon"])
            nid = self.nearest.find(c["x"], c["y"], max_rings=2)
            if nid is None:
                continue
            area = max(30.0, min(8000.0, polygon_area(b["polygon"])))
            zone = next((z for z in self.zones if in_area(c["x"], c["y"], z)), None)
            effect = ZONE_EFFECT.get(zone["type"], {}) if zone else {}
            for k, per_m2 in (("home", role[0]), ("work", role[1]), ("chores", role[2])):
                weights[k][nid] += per_m2 * area * effect.get(k, (0, 1.0))[1]
            if btype in ("industrial", "commercial", "retail"):
                weights["goods"][nid] += area / 50 * effect.get("goods", (0, 1.0))[1]
            self.buildings_used["in zones" if zone else "outside zones"] += 1
        for a in map_data.get("amenities") or []:
            if (a.get("tags") or {}).get("amenity") in ("marketplace", "bank", "restaurant", "fast_food", "food_court",
                                                       "school", "college", "hospital", "clinic", "doctors", "post_office",
                                                       "place_of_worship", "bus_station", "theatre", "events_venue"):
                nid = self.nearest.find(a["x"], a["y"], max_rings=2)
                if nid is not None:
                    weights["chores"][nid] += 15.0
        for k, w in weights.items():
            vals = sorted(v for v in w.values() if v > 0)
            median = vals[len(vals) // 2] if vals else 1.0
            for nid, z in self.zone_of.items():
                base = ZONE_EFFECT.get(z["type"], {}).get(k, (0, 1.0))[0]
                if base:
                    w[nid] += base * median
        home, work, chores, goods = (weights[k] for k in ("home", "work", "chores", "goods"))
        self.home = WeightedPicker(routable, [home[n] for n in routable])
        self.work = WeightedPicker(routable, [work[n] for n in routable])
        self.chores = WeightedPicker(routable, [chores[n] for n in routable])
        self.goods = WeightedPicker(routable, [goods[n] for n in routable])
        self.anywhere = WeightedPicker(routable, [1.0] * len(routable))
        for label, picker in (("homes", self.home), ("workplaces", self.work), ("places for chores", self.chores)):
            if not picker:
                print(f"[generate_vehicles] no {label} found in {self.name} - using any road point instead", file=sys.stderr)
        if not self.home: self.home = self.anywhere
        if not self.work: self.work = self.anywhere
        if not self.chores: self.chores = self.anywhere
        if not self.goods: self.goods = self.work

        on_main = set()
        for w in ways:
            if (w.get("tags") or {}).get("highway") in MAIN_ROADS:
                on_main.update(w.get("nodes") or [])
        main = [n for n in routable if n in on_main]
        self.main_roads = WeightedPicker(main, [1.0] * len(main)) if len(main) > 10 else self.anywhere

    def district(self, nid):
        z = self.zone_of.get(nid)
        return z["name"] if z else "outside zones"

    def dist(self, a, b):
        na, nb = self.nodes[a], self.nodes[b]
        return math.hypot(na["x"] - nb["x"], na["y"] - nb["y"])

    def pick_far(self, rng, picker, origin, min_m=MIN_TRIP_M, tries=40):
        best, best_d = None, -1.0
        for _ in range(tries):
            nid = picker.pick(rng)
            d = self.dist(origin, nid)
            if d >= min_m:
                return nid
            if d > best_d:
                best, best_d = nid, d
        return best if best != origin else self.anywhere.pick(rng)


# ---------------------------------------------------------------------------
# Emergency depots (hospitals, fire stations, police stations)
# ---------------------------------------------------------------------------

def find_depots(map_data, city, amenity_tag, label, building_tag=None):
    depots, covered = [], set()
    for a in map_data.get("amenities") or []:
        if (a.get("tags") or {}).get("amenity") != amenity_tag:
            continue
        depots.append({"id": a["id"], "name": (a.get("tags") or {}).get("name") or f"{label} (amenity {a['id']})",
                       "x": a["x"], "y": a["y"]})
        if a.get("buildingId"):
            covered.add(a["buildingId"])
    if building_tag:
        for b in map_data.get("buildings") or []:
            if (b.get("tags") or {}).get("building") == building_tag and b["id"] not in covered:
                c = polygon_centroid(b["polygon"])
                depots.append({"id": b["id"], "name": (b.get("tags") or {}).get("name") or f"{label} (building {b['id']})",
                               "x": c["x"], "y": c["y"]})
    depots.sort(key=lambda d: str(d["id"]))
    out = []
    for d in depots:
        nid = city.nearest.find(d["x"], d["y"], max_rings=4)
        if nid is not None and math.hypot(city.nodes[nid]["x"] - d["x"], city.nodes[nid]["y"] - d["y"]) < 600:
            d["nodeId"] = nid
            out.append(d)
    return out


def find_emergency_depot_groups(map_data, city):
    hospital = find_depots(map_data, city, "hospital", "Hospital", building_tag="hospital")
    fire = find_depots(map_data, city, "fire_station", "Fire station")
    police = find_depots(map_data, city, "police", "Police station")
    if not fire and police:
        print("[generate_vehicles] no fire stations in the area - fire engines start from police stations.", file=sys.stderr)
        fire = police
    if not police and fire:
        police = fire
    return {"ambulance": hospital, "firetruck": fire, "police": police}


# ---------------------------------------------------------------------------
# People and vehicles
# ---------------------------------------------------------------------------

def day_fraction(sec_of_day, curve=DAY_CURVE):
    h = sec_of_day / 3600.0
    if h <= curve[0][0]:
        return curve[0][1]
    for (h0, f0), (h1, f1) in zip(curve, curve[1:]):
        if h <= h1:
            return f0 + (f1 - f0) * (h - h0) / (h1 - h0)
    return curve[-1][1]


def departures_per_minute(trips):
    """Splits `trips` over the minutes of the day by TRIP_CURVE, adding up exactly."""
    weights = [day_fraction(DAY_START_SEC + m * 60 + 30, TRIP_CURVE) for m in range((DAY_END_SEC - DAY_START_SEC) // 60)]
    total, so_far, given, out = sum(weights), 0.0, 0, []
    for w in weights:
        so_far += w
        upto = round(trips * so_far / total)
        out.append(upto - given)
        given = upto
    return out


def morning_commute_weight(sec_of_day):
    h = sec_of_day / 3600.0
    if h < 6.0 or h > 11.5:
        return 0.0
    if h < 7.0:
        return h - 6.0
    if h > 10.5:
        return 11.5 - h
    return 1.0


def response_time(rng, age, trained):
    base = 0.55 if trained else 0.75
    if age < 21:
        base += 0.15 * (21 - age) / 5
    elif age > 65:
        base += 0.10 * (age - 65) / 10
    return round(max(0.35, min(2.0, base + rng.uniform(-0.1, 0.15))), 3)


def make_vehicle(rng, vtype, person_id):
    """Vehicle and driver: kept for every trip of the same person."""
    p = VEHICLE_PROFILES[vtype]
    age = rng.randint(MIN_DRIVER_AGE, MAX_DRIVER_AGE)
    mean = {"motorcycle": 0.62, "bus": 0.38, "truck": 0.38}.get(vtype, 0.6 if vtype in EMERGENCY_TYPES else 0.5)
    mean += max(-0.15, min(0.12, (38 - age) * 0.006))
    bell = lambda: (rng.random() + rng.random() + rng.random()) / 3.0
    aggressiveness = max(0.0, min(1.0, mean + (bell() - 0.5) * 1.5))
    calmness = max(0.0, min(1.0, 0.55 + (bell() - 0.5) * 1.6 - 0.3 * (aggressiveness - 0.5)))
    return {
        "vehicleType": vtype, "personId": person_id,
        "length": round(rng.uniform(*p["length"]), 2), "width": round(rng.uniform(*p["width"]), 2),
        "maxSpeedKmh": round(rng.uniform(*p["maxSpeedKmh"]), 1), "accelMps2": round(rng.uniform(*p["accelMps2"]), 2),
        "driverAge": age, "aggressiveness": round(aggressiveness, 3), "calmness": round(calmness, 3),
        "responseTimeSec": response_time(rng, age, vtype in EMERGENCY_TYPES),
    }


def estimate_duration(city, a, b, vtype):
    return 45.0 + city.dist(a, b) * DETOUR / TYPICAL_SPEED.get(vtype, 7.0)


def generate_day(map_data, city, max_vehicles, seed, commute_share, incidents_per_hour, vehicle_mix, trips_per_day=None):
    """One day: exactly `trips_per_day` trips if given, else as many as keep
    `max_vehicles` on the road at the peak. Emergencies come on top."""
    rng = random.Random(seed)
    mix_types = [t for t, w in vehicle_mix.items() if w > 0 and t in VEHICLE_PROFILES and t not in EMERGENCY_TYPES]
    mix = WeightedPicker(mix_types, [vehicle_mix[t] for t in mix_types])
    personal = [t for t in mix_types if t in ("car", "motorcycle")] or ["car"]
    personal_pick = WeightedPicker(personal, [vehicle_mix.get(t, 1.0) for t in personal])

    trips = []          # (departSec, trip dict)
    ends = []           # heap of estimated end times of trips already started
    due = defaultdict(list)  # minute -> trips that must start then (return legs)
    persons = 0
    purpose_counts = Counter()
    dropped_returns = 0
    carry = 0.0
    day_len = DAY_END_SEC - DAY_START_SEC
    planned = departures_per_minute(trips_per_day) if trips_per_day else None
    curve = TRIP_CURVE if planned else DAY_CURVE

    def start(trip, depart):
        trip["departSec"] = round(depart, 1)
        trips.append(trip)
        if not planned:
            heapq.heappush(ends, depart + estimate_duration(city, trip["startNodeId"], trip["endNodeId"], trip["vehicleType"]))
        purpose_counts[trip["purpose"]] += 1

    def trip_of(vehicle, a, b, purpose):
        t = dict(vehicle)
        t.update({"startNodeId": a, "endNodeId": b, "purpose": purpose,
                  "originDistrict": city.district(a), "destDistrict": city.district(b)})
        return t

    def schedule_return(trip, depart, stay_sec, purpose):
        nonlocal dropped_returns
        back = depart + estimate_duration(city, trip["startNodeId"], trip["endNodeId"], trip["vehicleType"]) + stay_sec
        if back >= day_len - 60:
            dropped_returns += 1
            return
        vehicle = {k: trip[k] for k in ("vehicleType", "personId", "length", "width", "maxSpeedKmh", "accelMps2",
                                         "driverAge", "aggressiveness", "calmness", "responseTimeSec")}
        ret = trip_of(vehicle, trip["endNodeId"], trip["startNodeId"], purpose)
        ret["departSec"] = back
        due[int(back // 60)].append(ret)

    for minute in range(day_len // 60):
        t0 = minute * 60.0
        sec_of_day = DAY_START_SEC + t0
        while ends and ends[0] <= t0:
            heapq.heappop(ends)
        obliged = due.pop(minute, [])
        if planned:
            for trip in obliged[planned[minute]:]:  # no room in this minute: they leave in the next
                trip["departSec"] = t0 + 60.0 + trip["departSec"] % 60.0
                if minute + 1 < len(planned):
                    due[minute + 1].append(trip)
                else:
                    dropped_returns += 1
            obliged = obliged[:planned[minute]]
        for trip in obliged:
            start(trip, trip["departSec"])
        if planned:
            n_new = planned[minute] - len(obliged)
        else:
            need = max_vehicles * day_fraction(sec_of_day + 30) - len(ends) + carry
            n_new = max(0, int(need))
            carry = need - n_new if need > 0 else 0.0
        commute_p = commute_share * morning_commute_weight(sec_of_day)
        midday = 12 * 3600 <= sec_of_day < 15 * 3600
        for _ in range(n_new):
            depart = t0 + rng.random() * 60.0
            vtype = mix.pick(rng)
            persons += 1
            if vtype == "bus":
                a = city.main_roads.pick(rng)
                start(trip_of(make_vehicle(rng, "bus", persons), a, city.pick_far(rng, city.main_roads, a, 1500), "bus"), depart)
            elif vtype == "truck":
                a = city.goods.pick(rng)
                start(trip_of(make_vehicle(rng, "truck", persons), a, city.pick_far(rng, city.goods, a), "goods"), depart)
            elif rng.random() < commute_p:
                vehicle = make_vehicle(rng, personal_pick.pick(rng), persons)
                home = city.home.pick(rng)
                trip = trip_of(vehicle, home, city.pick_far(rng, city.work, home), "commute")
                start(trip, depart)
                stay = min(11.0, max(4.0, rng.gauss(8.5, 1.3))) * 3600
                schedule_return(trip, depart, stay, "commute home")
            else:
                vehicle = make_vehicle(rng, personal_pick.pick(rng), persons)
                origin = city.work.pick(rng) if midday and rng.random() < 0.4 else city.home.pick(rng)
                dest_picker = city.home if rng.random() < 0.15 else city.chores
                trip = trip_of(vehicle, origin, city.pick_far(rng, dest_picker, origin), "chores")
                start(trip, depart)
                if rng.random() < 0.75:
                    schedule_return(trip, depart, rng.uniform(20, 120) * 60, "chores return")

    # Emergencies: half spread evenly over the day, half following the traffic.
    depots = find_emergency_depot_groups(map_data, city)
    incidents = []
    n_incidents = int(round(incidents_per_hour * day_len / 3600))
    type_pick = WeightedPicker(list(INCIDENT_TYPE_SHARE), list(INCIDENT_TYPE_SHARE.values()))
    for i in range(n_incidents):
        while True:
            t = rng.random() * day_len
            if rng.random() < 0.5 or rng.random() < day_fraction(DAY_START_SEC + t, curve):
                break
        etype = type_pick.pick(rng)
        if not depots[etype]:
            continue
        where = city.home.pick(rng) if rng.random() < 0.6 else city.chores.pick(rng)
        depot = min(depots[etype], key=lambda d: city.dist(d["nodeId"], where))
        if depot["nodeId"] == where:
            continue
        persons += 1
        trip = trip_of(make_vehicle(rng, etype, persons), depot["nodeId"], where, "emergency")
        trip.update({"emergency": True, "homeAmenityId": depot["id"], "homeDepotName": depot["name"]})
        start(trip, t)
        incidents.append({"timeSec": round(t, 1), "type": etype, "nodeId": where, "depot": depot["name"]})

    trips.sort(key=lambda tr: tr["departSec"])
    for i, tr in enumerate(trips, start=1):
        tr["id"] = i

    all_depots = {}
    for etype in EMERGENCY_TYPES:
        for d in depots[etype]:
            all_depots.setdefault(d["id"], {**{k: d[k] for k in ("id", "name", "x", "y", "nodeId")}, "types": []})["types"].append(etype)
    meta = {
        "generatedAt": datetime.now(timezone.utc).isoformat(),
        "seed": seed,
        "city": city.name,
        "maxVehicles": max_vehicles,
        "tripsPerDay": trips_per_day,
        "commuteShare": commute_share,
        "incidentsPerHour": incidents_per_hour,
        "vehicleMix": vehicle_mix,
        "dayStartSec": DAY_START_SEC,
        "dayEndSec": DAY_END_SEC,
        "dayCurve": curve,
        "trips": len(trips),
        "people": persons,
        "purposes": dict(purpose_counts),
        "returnsAfterDayEnd": dropped_returns,
        "incidents": len(incidents),
        "vehicleCounts": dict(Counter(t["vehicleType"] for t in trips)),
        "districts": [{"name": z["name"], "type": z["type"]} for z in city.zones],
        "routableNodeCount": len(city.routable),
        "sourceMap": {"path": "front-end/map_data.json", "savedAt": (map_data.get("meta") or {}).get("savedAt")},
        "depots": sorted(all_depots.values(), key=lambda d: str(d["id"])),
    }
    return meta, trips, incidents


def expected_on_road(city, trips):
    """Estimated vehicles on the road at each whole hour - a sanity check."""
    out = {}
    day_len = DAY_END_SEC - DAY_START_SEC
    starts = sorted(t["departSec"] for t in trips)
    ends = sorted(t["departSec"] + estimate_duration(city, t["startNodeId"], t["endNodeId"], t["vehicleType"]) for t in trips)
    for h in range(0, day_len // 3600 + 1):
        s = h * 3600
        out[f"{5 + h:02d}:00"] = bisect.bisect_right(starts, s) - bisect.bisect_right(ends, s)
    return out


CSV_FIELDS = ["id", "departSec", "purpose", "vehicleType", "personId", "startNodeId", "endNodeId", "originDistrict",
              "destDistrict", "length", "width", "maxSpeedKmh", "accelMps2", "driverAge", "aggressiveness", "calmness",
              "responseTimeSec", "homeAmenityId", "homeDepotName"]


def write_outputs(out_dir, meta, trips, write_csv):
    os.makedirs(out_dir, exist_ok=True)
    json_path = os.path.join(out_dir, "vehicles.json")
    with open(json_path, "w", encoding="utf-8") as f:
        # One trip per line, in blocks: a day can hold millions.
        encode = json.JSONEncoder(separators=(",", ":")).encode
        f.write('{"meta":' + encode(meta) + ',"vehicles":[\n')
        for i in range(0, len(trips), 5000):
            f.write((",\n" if i else "") + ",\n".join(map(encode, trips[i:i + 5000])))
        f.write("\n]}\n")
    csv_path = None
    if write_csv:
        csv_path = os.path.join(out_dir, "vehicles.csv")
        with open(csv_path, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=CSV_FIELDS, extrasaction="ignore")
            w.writeheader()
            for t in trips:
                w.writerow(t)
    return json_path, csv_path


def parse_args(argv):
    p = argparse.ArgumentParser(description="Generate a day (05:00-23:00) of vehicle trips for the simulation engine.")
    p.add_argument("--trips", type=int, default=None,
                   help="exactly this many trips in the day, spread by the time-of-day curve (any number, e.g. 1000000)")
    p.add_argument("--max-vehicles", type=int, default=5000,
                   help="without --trips: as many trips as keep this many on the road at the busiest time (default 5000)")
    p.add_argument("--city", type=str, default=None, help="limit trips to one city drawn on the map (see --list-cities)")
    p.add_argument("--list-cities", action="store_true", help="print the cities drawn on the map and stop")
    p.add_argument("--commute-share", type=float, default=0.6,
                   help="share of morning trips that are home-to-work commutes, 0-1 (default 0.6)")
    p.add_argument("--incidents-per-hour", type=float, default=4.0, help="emergency incidents per hour (default 4)")
    p.add_argument("--seed", type=int, default=42, help="random seed (default 42)")
    p.add_argument("--vehicle-mix", type=str, default=None,
                   help='JSON weights for ordinary traffic, e.g. \'{"car":0.8,"motorcycle":0.15,"bus":0.02,"truck":0.03}\'')
    p.add_argument("--map", type=str, default=MAP_DATA_PATH, help="map_data.json to use (default: the live map)")
    p.add_argument("--out-dir", type=str, default=None, help="output directory (default maps/)")
    p.add_argument("--csv", action="store_true", help="also write vehicles.csv")
    return p.parse_args(argv)


def main(argv=None):
    args = parse_args(argv if argv is not None else sys.argv[1:])
    with open(args.map, encoding="utf-8") as f:
        map_data = json.load(f)
    if args.list_cities:
        for a in list_cities(map_data):
            print(a.get("name") or a["id"])
        return 0
    if args.max_vehicles <= 0 or (args.trips is not None and args.trips <= 0) or not 0 <= args.commute_share <= 1 or args.incidents_per_hour < 0:
        print("--trips and --max-vehicles must be positive, --commute-share between 0 and 1, --incidents-per-hour not negative", file=sys.stderr)
        return 1
    mix = DEFAULT_VEHICLE_MIX
    if args.vehicle_mix:
        try:
            mix = json.loads(args.vehicle_mix)
        except json.JSONDecodeError as e:
            print(f"--vehicle-mix is not valid JSON: {e}", file=sys.stderr)
            return 1
    try:
        city = City(map_data, args.city)
        meta, trips, _ = generate_day(map_data, city, args.max_vehicles, args.seed, args.commute_share,
                                      args.incidents_per_hour, mix, args.trips)
    except ValueError as e:
        print(f"[generate_vehicles] {e}", file=sys.stderr)
        return 1
    meta["expectedOnRoad"] = expected_on_road(city, trips)
    json_path, csv_path = write_outputs(args.out_dir or VEHICLES_DIR, meta, trips, args.csv)
    print(f"[generate_vehicles] {meta['trips']} trips by {meta['people']} people in {city.name} -> {json_path}")
    if csv_path:
        print(f"  {csv_path}")
    print(f"  purposes: {meta['purposes']}")
    print(f"  vehicles: {meta['vehicleCounts']}")
    print(f"  incidents: {meta['incidents']}, depots: {len(meta['depots'])}, return trips after 23:00 dropped: {meta['returnsAfterDayEnd']}")
    print("  estimated on the road: " + ", ".join(f"{k} {v}" for k, v in meta["expectedOnRoad"].items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
