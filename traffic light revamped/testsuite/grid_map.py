"""The test suite's made-up town: a 5x5 grid of streets, in the map format of
front-end/map_data.json, so that everything that works on the real map works on
it too (both engines, the trip generator, the dashboards, the live view).

The layout is the one most studies of emergency vehicles and traffic lights
compare on, and FEAR-NCO's own study as well (research/fear_nco/grid.py):
EMVLight's "Synthetic Grid 5x5" (arXiv 2206.13441), 25 junctions with lights
200 m apart, two lanes each way, and 20 roads in and out around the edge.
People live, work and shop along those 20 roads, so all traffic crosses the
grid, and the emergency services have a station each on three sides.

It differs from the study where FEAR has rules of its own: one approach is
green at a time, and other drivers may do 33 km/h, at which an emergency
vehicle here drives the 12 m/s of the study.

    python testsuite/grid_map.py out.json      # writes the map, to look at it in the editor
"""
import json
import sys

NAME = "5x5 grid"
N, BLOCK, EDGE = 5, 200.0, 200.0
KERB = 9.0            # from a junction's centre to where its roads end
STEP = 40.0           # between the points along a road
GREEN, YELLOW, ALL_RED = 25, 3, 2.0
# Response targets, as a share of the usual 8, 12 and 16 minutes: 2:40, 4:00 and
# 5:20. The distances are short, and with whole minutes to spare no call would
# ever be late. The study allowed about as much.
TARGET_SCALE = 1 / 3


def is_grid(city):
    return (city or "").strip().lower().replace("×", "x").replace("*", "x").replace("-", " ") in (NAME, "grid", "5x5")


def build():
    half = (N - 1) * BLOCK / 2
    nodes, ways, buildings, amenities = {}, [], [], []
    arms = {(c, r): {} for c in range(N) for r in range(N)}  # junction -> {side: road}

    def road(key, name, a, b, junction_a, junction_b):
        """A road from a to b. An end at a junction stops short of its centre."""
        (xa, ya), (xb, yb) = a, b
        length = abs(xb - xa) + abs(yb - ya)
        dx, dy = (xb - xa) / length, (yb - ya) / length
        start, end = KERB if junction_a else 0.0, length - (KERB if junction_b else 0.0)
        parts = round((end - start) / STEP)
        ids = []
        for i in range(parts + 1):
            d = start + (end - start) * i / parts
            nid = f"{key}_{i}"
            node = {"x": round(xa + dx * d, 2), "y": round(ya + dy * d, 2), "tags": {}}
            at = junction_a if i == 0 else junction_b if i == parts else None
            if at:
                node["tags"]["join_group"] = f"grid_{at[0]}_{at[1]}"
                side = {(1, 0): "E", (-1, 0): "W", (0, 1): "N", (0, -1): "S"}[(round(dx), round(dy)) if i == 0 else (-round(dx), -round(dy))]
                arms[at][side] = (key, nid)
            nodes[nid] = node
            ids.append(nid)
        ways.append({"id": key, "nodes": ids, "curve": "line", "tags": {
            "highway": "secondary", "name": name, "lanes": "4", "lane_width": "3.2", "divider": "no", "oneway": "no",
            "maxspeed": "33", "avg_min_speed": "20", "avg_max_speed": "33"}})
        return ids

    at = lambda k: k * BLOCK - half
    edge_roads = []
    for line in range(N):
        for k in range(-1, N):
            for across in (True, False):
                ends = []
                for q in (k, k + 1):
                    inside = 0 <= q < N
                    far = at(q) if inside else at(0) - EDGE if q < 0 else at(N - 1) + EDGE
                    ends.append(((far, at(line)) if across else (at(line), far), ((q, line) if across else (line, q)) if inside else None))
                name = f"{'Street' if across else 'Avenue'} {line + 1}"
                ids = road(f"grid_{'s' if across else 'a'}{line + 1}_{k + 1}", name, ends[0][0], ends[1][0], ends[0][1], ends[1][1])
                if not all(j for _, j in ends):
                    edge_roads.append((ids if ends[1][1] is None else ids[::-1], across))  # from the junction outwards

    for junction, sides in arms.items():
        order = [sides[s] for s in "NESW"]  # clockwise, one approach at a time
        first = (junction[0] + 2 * junction[1]) % 4  # they don't all start with the same side
        order = order[first:] + order[:first]
        signal = nodes[sides["N"][1]]
        signal["tags"]["highway"] = "traffic_signals"
        signal["signal"] = {"allRedSec": ALL_RED, "scheme": "phases", "facing": "inward", "phases": [
            {"id": f"ph_{i + 1}", "label": f"Approach {i + 1}", "wayIds": [way], "greenSec": GREEN, "yellowSec": YELLOW} for i, (way, _) in enumerate(order)]}

    def box(key, x, y, w, h, kind):
        buildings.append({"id": key, "tags": {"building": kind}, "polygon": [
            {"x": round(x + sx * w / 2, 2), "y": round(y + sy * h / 2, 2)} for sx, sy in ((-1, -1), (1, -1), (1, 1), (-1, 1))]})

    # Homes on one side of every edge road, offices and shops on the other.
    for i, (ids, across) in enumerate(edge_roads):
        for k, nid in enumerate(ids[1:]):
            x, y = nodes[nid]["x"], nodes[nid]["y"]
            for side, kind in ((1, "apartments"), (-1, "commercial")):
                off = 22.0 * side
                box(f"grid_b{i}_{k}_{'h' if side > 0 else 'w'}", x + (0 if across else off), y + (off if across else 0), 20, 20, kind)
    for key, kind, name, x, y in (("grid_hospital", "hospital", "Grid hospital", -half - EDGE, 0.0),
                                  ("grid_fire", "fire_station", "Grid fire station", BLOCK, half + EDGE),
                                  ("grid_police", "police", "Grid police station", -BLOCK, -half - EDGE)):
        amenities.append({"id": key, "x": x, "y": y, "tags": {"amenity": kind, "name": name}})

    reach = (half + EDGE + 60) / 111195
    return {"meta": {"source": "testsuite/grid_map.py", "name": NAME, "projection": "equirectangular-metres", "origin": {"lat": 0.0, "lon": 0.0},
                     "bounds": {"minlat": -reach, "minlon": -reach, "maxlat": reach, "maxlon": reach}, "nextIdCounter": 1},
            "nodes": nodes, "ways": ways, "buildings": buildings, "amenities": amenities, "areas": [], "redlightGroups": []}


def write(path):
    with open(path, "w", encoding="utf-8") as f:
        json.dump(build(), f, separators=(",", ":"))


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    write(sys.argv[1])
    print(f"{NAME} written to {sys.argv[1]}")
