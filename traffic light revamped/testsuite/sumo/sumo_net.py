"""
Turns FEAR's map into a SUMO road network, so the test suite can run the same
day of traffic on both engines.

    python testsuite/sumo/sumo_net.py front-end/map_data.json <output folder>

Writes into the folder:
  net.net.xml   the network, built by SUMO's netconvert
  net.json      what belongs to what: SUMO edge -> road on the map, map node ->
                SUMO junction, and for every traffic light its approaches and
                its timetable

It follows the rules of backend/engine/traffic/road_graph.hpp: the same roads
are open to traffic, with the same lanes, speed limits and one-way rules, and
the points of one join_group are one junction. Roads are cut at junctions, and
long ones about every 60 m so that a trip can start or end close to its place.
"""

import json
import math
import os
import re
import subprocess
import sys
import xml.etree.ElementTree as ET
from collections import defaultdict
from xml.sax.saxutils import quoteattr

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECT = os.path.dirname(os.path.dirname(HERE))
for folder in (HERE, os.path.join(PROJECT, "backend"), os.path.join(PROJECT, "backend", "tools", "traffic")):
    if folder not in sys.path:
        sys.path.insert(0, folder)

from fear_backend.maps.signals import lamp_color  # noqa: E402  (the engine's fixed timings, in Python)
from sumo_home import binary, sumo_home  # noqa: E402,F401
from generate_vehicles import isRoutableHighway, strongly_connected_components  # noqa: E402

PIECE_M = 60.0         # long roads are cut about this often
MIN_PIECE_M = 40.0
QUEUE_M = 120.0        # a queue counts as waiting for a light up to this far back, as in the engine

RANK = {"motorway": 6, "trunk": 5, "primary": 4, "secondary": 3, "tertiary": 2}
FALLBACK_KMH = {"motorway": 90, "trunk": 60, "primary": 60, "secondary": 60, "tertiary": 60, "unclassified": 60, "motorway_link": 45,
                "trunk_link": 30, "primary_link": 30, "secondary_link": 30, "tertiary_link": 30, "residential": 35, "living_street": 27, "service": 35}


def positive(text):
    try:
        v = float(text)
        return v if v > 0 else None
    except (TypeError, ValueError):
        return None


def read_roads(m):
    """The roads open to traffic: id, node ids, directions, speed, lanes each way, rank."""
    nodes, out = m["nodes"], []
    for w in m["ways"]:
        t = w.get("tags") or {}
        hw, chain = t.get("highway", ""), w.get("nodes") or []
        if not isRoutableHighway(hw) or t.get("access") == "no" or len(chain) < 2 or any(n not in nodes for n in chain):
            continue
        kmh = positive(t.get("avg_max_speed")) or positive(t.get("maxspeed")) or FALLBACK_KMH.get(hw, 30)
        oneway = t.get("oneway", "")
        forward = oneway != "-1"
        backward = oneway not in ("yes",) and (oneway in ("-1", "no") or t.get("junction") != "roundabout")
        lanes = max(1, int(positive(t.get("lanes")) or 1))
        both = forward and backward
        out.append({"id": w["id"], "chain": chain, "speed": kmh / 3.6, "rank": RANK.get(hw.replace("_link", ""), 1), "highway": hw,
                    "width": positive(t.get("lane_width")) or 3.2,
                    "fwd": ((lanes + 1) // 2 if both else lanes) if forward else 0, "bwd": (max(1, lanes // 2) if both else lanes) if backward else 0})
    return out


def pieces(m, roads):
    """Cuts the roads at junctions and about every PIECE_M. Returns the pieces
    and, for every map node on a road, the junction a trip there starts or ends at."""
    nodes = m["nodes"]
    group = {}
    uses = defaultdict(int)
    for r in roads:
        for n in r["chain"]:
            uses[n] += 1
            g = (nodes[n].get("tags") or {}).get("join_group")
            if g:
                group[n] = g
    key = lambda n: group.get(n, n)
    out, at = [], {}
    for r in roads:
        c = r["chain"]
        xy = [(nodes[n]["x"], nodes[n]["y"]) for n in c]
        along = [0.0]
        for a, b in zip(xy, xy[1:]):
            along.append(along[-1] + math.dist(a, b))
        cuts, last = [0], 0.0
        for i in range(1, len(c) - 1):
            fixed = c[i] in group or uses[c[i]] > 1
            if fixed or (along[i] - last >= PIECE_M and along[-1] - along[i] >= MIN_PIECE_M):
                cuts.append(i)
                last = along[i]
        cuts.append(len(c) - 1)
        for i, n in enumerate(c):  # trips at a point in between use the nearest cut
            near = min(cuts, key=lambda k: abs(along[k] - along[i]))
            if n not in at or i in cuts:
                at[n] = key(c[near])
        for k, (a, b) in enumerate(zip(cuts, cuts[1:])):
            if key(c[a]) != key(c[b]) or along[b] - along[a] > 25.0:
                out.append({"road": r, "k": k, "from": key(c[a]), "to": key(c[b]), "shape": xy[a:b + 1], "ends": (c[a], c[b])})
    members = defaultdict(list)
    for n, g in group.items():
        members[g].append(n)
    return out, at, members


def timetable(signal, node_id, groups, ways):
    """One cycle of the fixed timings: for every second, the colour of each approach."""
    g = groups.get(signal.get("groupId")) if signal.get("groupId") else None
    if g and len(g.get("memberIds") or []) >= 2:
        cycle = max(1.0, float(g.get("turnSec") or 30)) * len(g["memberIds"])
    elif signal.get("scheme") == "paired4way" and signal.get("paired"):
        cycle = sum(4 * max(1.0, float(p.get("stepSec") or 15)) + float(signal.get("allRedSec") or 0) for p in signal["paired"]["pairs"][:2])
    else:
        cycle = sum(max(0.0, float(p.get("greenSec") or 0)) + max(0.0, float(p.get("yellowSec") or 0)) + max(0.0, float(signal.get("allRedSec") or 0))
                    for p in signal.get("phases") or [])
    cycle = max(1, round(cycle))
    return {"cycle": cycle, "colours": {mv: ["".join(lamp_color(signal, node_id, groups, w, mv, t) for w in ways) for t in range(cycle)]
                                        for mv in ("through", "right")}}


def approaches(edges, into, goals):
    """{edge: [junction, road it is reached by, metres from this edge's end to it]}
    for the edges within QUEUE_M before a junction in `goals`."""
    out = {}
    for e, v in edges.items():
        if v["to"] not in goals:
            continue
        here, dist = e, 0.0
        while here and here not in out and dist < QUEUE_M:
            out[here] = [v["to"], v["way"], round(dist, 1)]
            dist += edges[here]["length"]
            start = edges[here]["from"]
            back = [a for a in into[here] if a.lstrip("-") != here.lstrip("-") and edges[a]["way"] == edges[here]["way"]]
            here = back[0] if len(back) == 1 and start not in goals else None
    return out


def keep_overtaking_to_minor_roads(net_path, edges):
    """Only minor two-way roads let drivers use the oncoming side to overtake."""
    edge = None
    with open(net_path, encoding="utf-8") as f, open(net_path + ".tmp", "w", encoding="utf-8") as out:
        for line in f:
            found = re.match(r'\s*<edge id="([^"]+)"', line)
            edge = found[1] if found else edge
            if "<neigh" not in line or edges.get(edge, {}).get("rank", 9) <= 1:
                out.write(line)
    os.replace(net_path + ".tmp", net_path)


def build(map_path, out_dir):
    home = sumo_home()
    if not home:
        raise SystemExit("SUMO is not installed (https://eclipse.dev/sumo), so the test can only run on FEAR's own engine")
    with open(map_path, encoding="utf-8") as f:
        m = json.load(f)
    os.makedirs(out_dir, exist_ok=True)
    nodes = m["nodes"]
    roads = read_roads(m)
    cut, at, members = pieces(m, roads)

    number = {}  # plain names: the map's ids may hold characters SUMO dislikes
    junction = lambda k: number.setdefault(k, f"j{len(number)}")
    signal_of = {}
    for g, ns in members.items():
        first = next((n for n in sorted(ns) if nodes[n].get("signal")), None)
        if first:
            signal_of[g] = first
    edges, used = {}, {}
    for i, p in enumerate(cut):
        r = p["road"]
        for name, n, a, b, shape, ends in ((f"e{i}", r["fwd"], p["from"], p["to"], p["shape"], p["ends"]),
                                           (f"-e{i}", r["bwd"], p["to"], p["from"], p["shape"][::-1], p["ends"][::-1])):
            if n:
                edges[name] = {"way": r["id"], "from": junction(a), "to": junction(b), "lanes": n, "speed": round(r["speed"], 3), "rank": r["rank"]}
                used[name] = (r, shape, bool(r["fwd"] and r["bwd"]))

    def centre(k):
        ns = members.get(k) or [k]
        return sum(nodes[n]["x"] for n in ns) / len(ns), sum(nodes[n]["y"] for n in ns) / len(ns)

    plain = os.path.join(out_dir, "plain")
    with open(plain + ".nod.xml", "w", encoding="utf-8") as f:
        f.write("<nodes>\n")
        for k, j in number.items():
            x, y = centre(k)
            f.write(f'<node id="{j}" x="{x:.2f}" y="{y:.2f}" type="{"traffic_light" if k in signal_of else "priority"}"/>\n')
        f.write("</nodes>\n")
    with open(plain + ".edg.xml", "w", encoding="utf-8") as f:
        f.write("<edges>\n")
        for name, e in edges.items():
            r, shape, both = used[name]
            f.write(f'<edge id="{name}" from="{e["from"]}" to="{e["to"]}" numLanes="{e["lanes"]}" speed="{e["speed"]}" priority="{e["rank"]}" '
                    f'width="{r["width"]}" spreadType="{"right" if both else "center"}" type={quoteattr(r["highway"])} '
                    f'shape="{" ".join(f"{x:.2f},{y:.2f}" for x, y in shape)}"/>\n')
        f.write("</edges>\n")
    net_path = os.path.join(out_dir, "net.net.xml")
    r = subprocess.run([binary("netconvert", home), "-n", plain + ".nod.xml", "-e", plain + ".edg.xml", "-o", net_path, "--lefthand",
                        "--offset.disable-normalization", "--no-warnings", "--geometry.max-grade.fix", "false", "--junctions.small-radius", "2",
                        "--tls.default-type", "static", "--opposites.guess", "--opposites.guess.fix-lengths"],
                       capture_output=True, text=True)
    if r.returncode != 0 or not os.path.exists(net_path):
        raise SystemExit("converting the map for SUMO failed: " + (r.stderr.strip() or r.stdout.strip())[-400:])
    for ext in (".nod.xml", ".edg.xml"):
        os.remove(plain + ext)
    keep_overtaking_to_minor_roads(net_path, edges)

    # What netconvert made of it: final lengths, the turns, and the lights' links.
    links, nxt = defaultdict(list), defaultdict(list)
    for _, x in ET.iterparse(net_path):
        if x.tag == "edge" and x.get("id") in edges:
            edges[x.get("id")]["length"] = round(max(float(l.get("length")) for l in x.iter("lane")), 2)
        elif x.tag == "connection" and not x.get("from").startswith(":"):
            a, b = x.get("from"), x.get("to")
            if b not in nxt[a]:
                nxt[a].append(b)
            if x.get("tl"):
                links[x.get("tl")].append((int(x.get("linkIndex")), a, b, x.get("dir")))
        if x.tag in ("edge", "connection", "junction", "tlLogic"):
            x.clear()
    edges = {e: v for e, v in edges.items() if "length" in v}

    groups = m.get("redlightGroups") or []
    groups = {g["id"]: g for g in groups} if isinstance(groups, list) else groups
    lights = {}
    for k, node_id in signal_of.items():
        j = number.get(k)
        if j not in links:
            continue
        table = sorted(links[j])
        ways = list(dict.fromkeys(edges[a]["way"] for _, a, _, _ in table))
        size = table[-1][0] + 1
        # Right turns cross oncoming traffic here, so they have their own colour (paired lights).
        lights[j] = {"group": k, "ways": ways, "size": size,
                     "links": [[ways.index(edges[a]["way"]), "right" if d in ("r", "R", "t") else "through"] for _, a, _, d in table],
                     "table": timetable(nodes[node_id]["signal"], node_id, groups, ways)}

    # What each road leads up to within QUEUE_M: a junction to queue for, and the light there.
    into = defaultdict(list)
    for x, bs in nxt.items():
        for y in bs:
            into[y].append(x)
    crossings = {number[g] for g in members if g in number}
    ahead, near = approaches(edges, into, set(lights)), approaches(edges, into, crossings)

    # Trips start and end only where every other place can be reached from and back.
    whole = max(strongly_connected_components(set(edges), nxt), key=len)
    for e in edges:
        edges[e]["open"] = False
    for e in whole:
        edges[e]["open"] = True

    data = {"edges": edges, "next": nxt, "at": {n: number[k] for n, k in at.items() if k in number},
            "junctions": {j: {"group": k if k in members else None, "xy": [round(c, 1) for c in centre(k)]} for k, j in number.items()},
            "lights": lights, "ahead": ahead, "near": near, "ways": [r["id"] for r in roads]}
    with open(os.path.join(out_dir, "net.json"), "w", encoding="utf-8") as f:
        json.dump(data, f, separators=(",", ":"))
    return data


if __name__ == "__main__":
    d = build(sys.argv[1], sys.argv[2])
    print(f"{len(d['edges']):,} road pieces, {len(d['junctions']):,} junctions, {len(d['lights'])} traffic lights")
