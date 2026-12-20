"""Joins the roads of a new area to the roads already on the map.

map_import.py calls this with a parsed .osm file and the map it goes into.
Two exports overlap or touch more often than not, and on the map a road no
longer looks the way OpenStreetMap has it: it is cut at every junction, its
ends are pulled back from the junction (trim_N nodes, in one join_group), the
junction's own point is gone, very short connecting pieces are merged into the
junction, and some roads were edited or removed by hand. So for every road of
the file this works out what is really new:

  - a road that is on the map already is left as it is. If its earlier export
    ended in the middle of it, only the missing stretch is added;
  - a road that earlier imports of the same place had, but the map has not,
    was removed by hand or merged into a junction: it stays away (unless the
    whole area was removed, which is then imported afresh);
  - a road that runs along one on the map under another id (OpenStreetMap
    splits and renumbers roads; others were drawn by hand) is the same road:
    only the stretches that the map does not have are added;

and for every place where a new road meets one on the map, which junction that
is: an existing one is used as it is, and where the road on the map ran
through, or just ended, it is cut there and a new junction is made.
"""

from __future__ import annotations

import math
from collections import defaultdict
from datetime import datetime, timezone

from . import osm_to_json as o2j

CELL_M = 40.0
SAME_ROAD_M = 3.5       # a road this close to another, in the same direction, is the same road
SAME_ROAD_DEG = 20.0
OWN_ROAD_M = 4.0        # a road on the map against its own line in the file
STEP_M = 4.0            # how closely a road is compared
MIN_STRETCH_M = 8.0     # shorter stretches are neither added nor left out on their own
JUNCTION_REACH_M = o2j.SHORTEN_M + 1.0
NEAR_JUNCTION_M = 6.0   # a road met this close to one of its junctions is met at that junction


def base_id(way_id: str) -> str:
    return way_id.split("_s")[0]


def is_road(way: dict) -> bool:
    return way["tags"].get("highway") in o2j.VEHICLE_HIGHWAY_TYPES


def _when(text) -> float:
    try:
        t = datetime.fromisoformat(str(text).replace("Z", "+00:00"))
        return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).timestamp()
    except ValueError:
        return 0.0


def _nearest(px, py, ax, ay, bx, by):
    """Distance from a point to a segment, and how far along the segment (0..1)."""
    dx, dy = bx - ax, by - ay
    d2 = dx * dx + dy * dy
    t = 0.0 if d2 < 1e-12 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / d2))
    return math.hypot(px - ax - t * dx, py - ay - t * dy), t


class Stitcher:
    def __init__(self, data: dict, file_nodes: dict, file_ways: list, sources: list, next_id):
        self.nodes = data["nodes"]
        self.ways = data["ways"]
        self.file_nodes = file_nodes
        self.next_id = next_id
        self.sources = [(s["bounds"], _when(s.get("importedAt"))) for s in sources if s.get("bounds")]
        self.file_roads = [w for w in file_ways if is_road(w)]
        self.file_by_id = {w["id"]: w for w in file_ways}
        self.stats = {"on the map": 0, "left away": 0, "other id": 0, "continued": 0, "joined": 0, "cut": 0, "not joined": 0}
        self.by_base = defaultdict(list)
        for w in self.ways:
            self.by_base[base_id(w["id"])].append(w)
        self.sources = [s for s in self.sources if self._still_there(s[0])]
        self.at_node = defaultdict(list)  # node -> roads on the map through it
        self.grid = defaultdict(list)     # cell -> (road, index of its piece)
        self.members = defaultdict(list)  # cell -> nodes of junctions
        self.node_layers = defaultdict(set)
        for w in self.ways:
            if is_road(w):
                self._index(w)
        self.anchors = {}   # (file node, layer) -> junction on the map
        self.touched = set()
        self._renamed_cache = {}

    def _still_there(self, b) -> bool:
        """Whether the map still has the roads of an area imported earlier: at least
        half of what the file has there (by length), and not an area deleted since."""
        there = gone = 0.0
        for w in self.file_roads:
            pts = [self.file_nodes[n] for n in w["nodes"] if n in self.file_nodes]
            pts = [p for p in pts if b["minlat"] <= p["lat"] <= b["maxlat"] and b["minlon"] <= p["lon"] <= b["maxlon"]]
            if w["id"] in self.by_base:
                there += o2j.path_length(pts)
            else:
                gone += o2j.path_length(pts)
        return there >= gone

    # ---- the map as it is ----
    def _index(self, w):
        layer = o2j.way_layer(w)
        for n in w["nodes"]:
            self.at_node[n].append(w)
            self.node_layers[n].add(layer)
        for n in (w["nodes"][0], w["nodes"][-1]):
            if (self.nodes[n].get("tags") or {}).get("join_group"):
                p = self.nodes[n]
                self.members[(int(p["x"] // CELL_M), int(p["y"] // CELL_M))].append(n)
        for i in range(len(w["nodes"]) - 1):
            a, b = self.nodes[w["nodes"][i]], self.nodes[w["nodes"][i + 1]]
            for cx in range(int((min(a["x"], b["x"]) - 11) // CELL_M), int((max(a["x"], b["x"]) + 11) // CELL_M) + 1):
                for cy in range(int((min(a["y"], b["y"]) - 11) // CELL_M), int((max(a["y"], b["y"]) + 11) // CELL_M) + 1):
                    self.grid[(cx, cy)].append((w, i))

    def _near(self, x, y, layer, reach, wanted=None, direction=None):
        """The nearest piece of road on the map: (distance, road, index, share) or None."""
        best = None
        seen = set()
        for w, i in self.grid.get((int(x // CELL_M), int(y // CELL_M)), ()):
            if (id(w), i) in seen or i + 1 >= len(w["nodes"]) or o2j.way_layer(w) != layer:
                continue
            seen.add((id(w), i))
            a, b = self.nodes[w["nodes"][i]], self.nodes[w["nodes"][i + 1]]
            d, t = _nearest(x, y, a["x"], a["y"], b["x"], b["y"])
            if d > reach or (best and d >= best[0]):
                continue
            if direction is not None:
                turn = abs((math.degrees(math.atan2(b["y"] - a["y"], b["x"] - a["x"])) - direction + 90) % 180 - 90)
                if turn > SAME_ROAD_DEG:
                    continue
            if wanted and not wanted(w, i):
                continue
            best = (d, w, i, t)
        return best

    def _renamed(self, w, i) -> bool:
        """Whether this piece of a road on the map is missing from the file under the
        road's own id, so that the file may have it under another one."""
        key = (w["id"], i, len(w["nodes"]))
        if key not in self._renamed_cache:
            own = self.file_by_id.get(base_id(w["id"]))
            a, b = self.nodes[w["nodes"][i]], self.nodes[w["nodes"][i + 1]]
            x, y = (a["x"] + b["x"]) / 2, (a["y"] + b["y"]) / 2
            self._renamed_cache[key] = own is None or self._distance_to(x, y, own["nodes"], self.file_nodes) > 1.5
        return self._renamed_cache[key]

    @staticmethod
    def _distance_to(x, y, ids, nodes):
        pts = [nodes[n] for n in ids if n in nodes]
        return min((_nearest(x, y, a["x"], a["y"], b["x"], b["y"])[0] for a, b in zip(pts, pts[1:])), default=math.inf)

    # ---- what is new ----
    def _covered_before(self, n) -> float:
        """When the place of this file node was last imported (0: never)."""
        p = self.file_nodes[n]
        return max((at for b, at in self.sources if b["minlat"] <= p["lat"] <= b["maxlat"] and b["minlon"] <= p["lon"] <= b["maxlon"]), default=0.0)

    def was_left_away(self, way) -> bool:
        """An earlier import had this road (or building) too, and the map hasn't got it any more.
        (Of a road with one point in the area, an extract cut off at its edge had nothing.)"""
        before = sorted(self._covered_before(n) for n in set(way["nodes"]) if n in self.file_nodes)
        return len(before) > 1 and _when(way.get("at")) < before[-2]

    def new_ways(self) -> list:
        """The file's ways (and parts of ways) that go onto the map."""
        out = []
        for w in self.file_by_id.values():
            w = {**w, "nodes": [n for n in w["nodes"] if n in self.file_nodes]}
            if len(w["nodes"]) < 2:
                continue
            known = w["id"] in self.by_base
            if not is_road(w):
                if known:
                    self.stats["on the map"] += 1
                elif not self.was_left_away(w):
                    out.append(w)
            elif known:
                more = self._continuations(w)
                self.stats["continued" if more else "on the map"] += 1
                out.extend(p for m in more for p in self._without_doubles(m))
            elif self.was_left_away(w):
                self.stats["left away"] += 1
            else:
                out.extend(self._without_doubles(w))
        return out

    def _continuations(self, w) -> list:
        """The parts of a road on the map that its earlier export did not reach."""
        own = self.by_base[w["id"]]
        there = []
        for n in w["nodes"]:
            p = self.file_nodes[n]
            there.append(any(n in o["nodes"] for o in own) or self._covered_before(n) > 0
                         or min(self._distance_to(p["x"], p["y"], o["nodes"], self.nodes) for o in own) <= OWN_ROAD_M)
        out, i = [], 0
        while i < len(there):
            if there[i]:
                i += 1
                continue
            j = i
            while j + 1 < len(there) and not there[j + 1]:
                j += 1
            ids = w["nodes"][max(0, i - 1):min(len(there), j + 2)]
            if len(ids) >= 2:
                out.append(self._part(w, ids, len(own) + len(out)))
            i = j + 1
        return out

    def _part(self, w, ids, k):
        used = {o["id"] for o in self.by_base[base_id(w["id"])]}
        while k and f"{base_id(w['id'])}_s{k}" in used:
            k += 1
        # (a letter after the number: this id is cut up further, _s1, _s2 ..., at its junctions)
        return {"id": f"{base_id(w['id'])}_s{k}p" if k else w["id"], "tags": dict(w["tags"]), "nodes": ids}

    def _without_doubles(self, w) -> list:
        """The stretches of a road that don't run along one already on the map."""
        layer, ids = o2j.way_layer(w), w["nodes"]
        marks = []  # (distance along, piece, share, double?)
        along = 0.0
        for i in range(len(ids) - 1):
            a, b = self.file_nodes[ids[i]], self.file_nodes[ids[i + 1]]
            length = math.hypot(b["x"] - a["x"], b["y"] - a["y"])
            direction = math.degrees(math.atan2(b["y"] - a["y"], b["x"] - a["x"]))
            n = max(1, math.ceil(length / STEP_M))
            for k in range(n):
                t = (k + 0.5) / n
                hit = self._near(a["x"] + t * (b["x"] - a["x"]), a["y"] + t * (b["y"] - a["y"]), layer, SAME_ROAD_M, self._renamed, direction)
                marks.append((along + t * length, i, t, hit is not None))
            along += length
        if not any(m[3] for m in marks):
            return [w]
        runs = []  # [double?, first mark, last mark]
        for k, m in enumerate(marks):
            if runs and runs[-1][0] == m[3]:
                runs[-1][2] = k
            else:
                runs.append([m[3], k, k])
        size = lambda r: marks[r[2]][0] - marks[r[1]][0] + STEP_M
        k = 0
        while len(runs) > 1 and k < len(runs):  # a short run belongs to what is around it
            if size(runs[k]) < MIN_STRETCH_M:
                other = runs[k - 1] if k else runs[1]
                runs[k][0] = other[0]
                merged = [runs[0]]
                for r in runs[1:]:
                    if r[0] == merged[-1][0]:
                        merged[-1][2] = r[2]
                    else:
                        merged.append(r)
                runs, k = merged, 0
                continue
            k += 1
        if all(r[0] for r in runs):
            self.stats["other id"] += 1
            return []
        if not any(r[0] for r in runs):
            return [w]
        self.stats["other id"] += 1
        out = []
        for r in runs:
            if r[0]:
                continue
            first, last = marks[r[1]], marks[r[2]]
            part = ids[first[1] + 1:last[1] + 1]
            part = ([ids[0]] if r[1] == 0 else [self._cut_point(ids, first, layer)]) + part
            part += [ids[-1]] if r[2] == len(marks) - 1 else [self._cut_point(ids, last, layer)]
            out.append(self._part(w, part, len(out)))
        return out

    def _cut_point(self, ids, mark, layer) -> str:
        """A point of the file's road where it leaves the road on the map, placed on that road."""
        a, b = self.file_nodes[ids[mark[1]]], self.file_nodes[ids[mark[1] + 1]]
        x, y = a["x"] + mark[2] * (b["x"] - a["x"]), a["y"] + mark[2] * (b["y"] - a["y"])
        hit = self._near(x, y, layer, 3 * SAME_ROAD_M, self._renamed)
        if hit:
            p, q = (self.nodes[hit[1]["nodes"][hit[2] + k]] for k in (0, 1))
            x, y = p["x"] + hit[3] * (q["x"] - p["x"]), p["y"] + hit[3] * (q["y"] - p["y"])
        nid = f"n_{self.next_id()}"
        self.file_nodes[nid] = {"x": x, "y": y, "tags": {}}
        return nid

    # ---- where it meets the map ----
    def join(self, new: list) -> dict:
        """Finds (or makes) the junction for every place where a new road meets one
        on the map. Returns {(file node, layer): junction}."""
        added = defaultdict(int)
        for w in new:
            for n in set(w["nodes"]):
                added[n] += 1
        in_file = defaultdict(int)
        for w in self.file_roads:
            for n in set(w["nodes"]):
                in_file[n] += 1
        for w in new:
            if not is_road(w):
                continue
            layer = o2j.way_layer(w)
            for k, n in enumerate(w["nodes"]):
                if (n, layer) in self.anchors:
                    continue
                end = k in (0, len(w["nodes"]) - 1)
                meets = in_file[n] > added[n]  # with a road that isn't new
                if not (meets or end or n in self.at_node):
                    continue
                g = self._junction_at(n, layer, meets or n in self.at_node or n.startswith("n_"))
                if g:
                    self.anchors[(n, layer)] = g
                    self.touched.add(g)
                    self.stats["joined"] += 1
                elif meets:
                    self.stats["not joined"] += 1
        return self.anchors

    def _junction_at(self, n, layer, meets):
        p = self.file_nodes[n]
        here = [w for w in self.at_node.get(n, ()) if o2j.way_layer(w) == layer and n in w["nodes"]]
        if here:
            p["x"], p["y"] = self.nodes[n]["x"], self.nodes[n]["y"]  # (it may have been moved in the editor)
            return self._cut(n, layer, here)
        if meets:
            g = self._member_near(p["x"], p["y"], layer, JUNCTION_REACH_M)
            if g:
                return g
        # Its end may lie on a road that the file doesn't have: drawn by hand, or renumbered.
        hit = self._near(p["x"], p["y"], layer, SAME_ROAD_M, None if meets else self._renamed)
        if not hit:
            return None
        _, w, i, t = hit
        a, b = self.nodes[w["nodes"][i]], self.nodes[w["nodes"][i + 1]]
        x, y = a["x"] + t * (b["x"] - a["x"]), a["y"] + t * (b["y"] - a["y"])
        g = self._member_near(x, y, layer, NEAR_JUNCTION_M)
        if g:
            return g
        for m in (w["nodes"][i], w["nodes"][i + 1]):  # at (almost) one of its own points
            if math.hypot(self.nodes[m]["x"] - x, self.nodes[m]["y"] - y) < 1.0:
                break
        else:
            m = f"n_{self.next_id()}"
            self.nodes[m] = {"x": round(x, 2), "y": round(y, 2)}
            w["nodes"].insert(i + 1, m)
            self._index(w)
        p["x"], p["y"] = self.nodes[m]["x"], self.nodes[m]["y"]
        return self._cut(m, layer, [o for o in self.at_node[m] if o2j.way_layer(o) == layer and m in o["nodes"]])

    def _member_near(self, x, y, layer, reach):
        best = None
        cx, cy = int(x // CELL_M), int(y // CELL_M)
        for i in (cx - 1, cx, cx + 1):
            for j in (cy - 1, cy, cy + 1):
                for n in self.members.get((i, j), ()):
                    g = (self.nodes[n].get("tags") or {}).get("join_group")
                    d = math.hypot(self.nodes[n]["x"] - x, self.nodes[n]["y"] - y)
                    if g and d <= reach and layer in self.node_layers[n] and (not best or d < best[0]):
                        best = (d, g)
        return best and best[1]

    def _cut(self, n, layer, roads):
        """Makes a junction at a point of the roads on the map: each is cut there and
        its ends are pulled back, as osm_to_json.py does it."""
        own = (self.nodes[n].get("tags") or {}).get("join_group")
        if own:
            return own
        roads = list({id(w): w for w in roads}.values())
        pieces = []
        for w in roads:
            ids, start = w["nodes"], 0
            for i in range(1, len(ids)):
                if ids[i] == n or i == len(ids) - 1:
                    if i > start:
                        pieces.append((w, ids[start:i + 1]))
                    start = i
        for w, ids in pieces:  # right beside one of its junctions: that junction
            far = ids[-1] if ids[0] == n else ids[0]
            g = (self.nodes[far].get("tags") or {}).get("join_group")
            if g and far != n and o2j.path_length([self.nodes[k] for k in ids]) <= NEAR_JUNCTION_M:
                return g
        g = f"jg_{self.next_id()}"
        signal = self.nodes[n].pop("signal", None)
        done, first = set(), None
        for w, ids in pieces:
            pts = [self.nodes[k] for k in ids]
            back = min(o2j.SHORTEN_M, 0.4 * o2j.path_length(pts))
            cut_ids, cut_pts = o2j.shorten_points(ids, pts, back if ids[0] == n else 0.0, back if ids[-1] == n else 0.0)
            if cut_ids is None:
                continue
            for e in (0, -1):
                if cut_ids[e] is None:
                    cut_ids[e] = f"trim_{self.next_id()}"
                    self.nodes[cut_ids[e]] = {"x": round(cut_pts[e]["x"], 2), "y": round(cut_pts[e]["y"], 2), "tags": {"join_group": g}}
                    first = first or cut_ids[e]
            if id(w) not in done:
                done.add(id(w))
                w["nodes"] = cut_ids
                self._index(w)
            else:  # the rest of the road becomes a road piece of its own
                base, k = base_id(w["id"]), 1
                taken = {o["id"] for o in self.by_base[base]}
                while f"{base}_s{k}" in taken:
                    k += 1
                rest = {**w, "id": f"{base}_s{k}", "tags": dict(w["tags"]), "nodes": cut_ids}
                self.ways.append(rest)
                self.by_base[base].append(rest)
                self._index(rest)
                self._rename_approach(cut_ids[-1], w["id"], rest["id"])
                self.stats["cut"] += 1
        if signal and first:
            self.nodes[first]["signal"] = signal
        self.touched.add(g)
        return g

    def _rename_approach(self, end, old, new):
        """The signal at the far end of a cut road knows that road by its new id."""
        g = (self.nodes[end].get("tags") or {}).get("join_group")
        for n in self._group(g, end) if g else [end]:
            for phase in (self.nodes[n].get("signal") or {}).get("phases") or []:
                phase["wayIds"] = [new if i == old else i for i in phase.get("wayIds") or []]

    def _group(self, g, near):
        p = self.nodes[near]
        cx, cy = int(p["x"] // CELL_M), int(p["y"] // CELL_M)
        return {n for i in range(cx - 4, cx + 5) for j in range(cy - 4, cy + 5) for n in self.members.get((i, j), ())
                if (self.nodes[n].get("tags") or {}).get("join_group") == g}


def network(data: dict, new_ids: set) -> dict:
    """How the new roads hang together with the rest: lengths in km."""
    parent: dict = {}

    def find(a):
        parent.setdefault(a, a)
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    roads = [w for w in data["ways"] if is_road(w)]
    for w in roads:
        ids = list(w["nodes"])
        ids += [f"group {g}" for g in ((data["nodes"][n].get("tags") or {}).get("join_group") for n in (ids[0], ids[-1])) if g]
        for n in ids[1:]:
            parent[find(n)] = find(ids[0])
    km = defaultdict(lambda: [0.0, 0.0])
    for w in roads:
        km[find(w["nodes"][0])][w["id"] in new_ids] += o2j.path_length([data["nodes"][n] for n in w["nodes"]]) / 1000
    linked = sum(new for old, new in km.values() if old > 1.0)
    return {"new km": sum(v[1] for v in km.values()), "linked km": linked}
