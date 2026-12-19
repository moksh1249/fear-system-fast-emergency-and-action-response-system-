"""How much closer could help start from?  Driving distance from the unit that
answers to 4,000 drawn emergency places in Ghaziabad, with today's depots and
the nearest unit by straight line (what FEAR's day planner does now), with the
nearest by road, and with extra standby points where idle units wait.

    python standby.py

Standby points are chosen one at a time on one set of places (always the
junction that shortens the mean most) and judged on another."""
import os
import random
import sys

import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import dijkstra

BASE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "traffic light revamped")
sys.path.insert(0, os.path.join(BASE, "backend", "tools", "traffic"))
import generate_vehicles as g  # noqa: E402
import json  # noqa: E402

with open(os.path.join(BASE, "front-end", "map_data.json"), encoding="utf8") as f:
    data = json.load(f)
city = g.City(data, "ghaziabad")
ids = list(data["nodes"])
at = {n: i for i, n in enumerate(ids)}
a, b, w = [], [], []
for way in data["ways"]:
    rule = str((way.get("tags") or {}).get("oneway", "")).lower()
    one, line = rule in ("yes", "true", "1", "-1"), way["nodes"][::-1] if rule == "-1" else way["nodes"]
    for u, v in zip(line, line[1:]):
        if u in at and v in at:
            p, q = data["nodes"][u], data["nodes"][v]
            d = max(0.1, ((p["x"] - q["x"]) ** 2 + (p["y"] - q["y"]) ** 2) ** 0.5)
            a.append(at[u]); b.append(at[v]); w.append(d)
            if not one:
                a.append(at[v]); b.append(at[u]); w.append(d)
groups = {}  # junctions drawn as several points are one junction
for n, node in data["nodes"].items():
    if (node.get("tags") or {}).get("join_group"):
        groups.setdefault(node["tags"]["join_group"], []).append(at[n])
for members in groups.values():
    for i, j in zip(members, members[1:] + members[:1]):
        a.append(i); b.append(j); w.append(0.1)
        a.append(j); b.append(i); w.append(0.1)
order = np.argsort(-np.array(w))  # the shortest of parallel roads wins
m = csr_matrix((len(ids), len(ids)))
best = {}
for i in order:
    best[a[i], b[i]] = w[i]
m = csr_matrix((list(best.values()), tuple(zip(*best))), shape=(len(ids), len(ids)))


def places(seed, n=2000):
    rng = random.Random(seed)
    return [at[city.home.pick(rng) if rng.random() < 0.6 else city.chores.pick(rng)] for _ in range(n)]


_from = {}


def km(start, end):
    """Driving distance between two map points."""
    if start not in _from:
        _from[start] = dijkstra(m, indices=at[start]) / 1000
    return float(_from[start][at[end]])


def main():
    choose, judge = places(1), places(2)
    depots = g.find_emergency_depot_groups(data, city)
    rng = random.Random(3)
    spots = [at[n] for n in rng.sample(city.routable, min(700, len(city.routable)))]
    far = dijkstra(m, indices=spots) / 1000
    print("| service | depots | nearest by straight line, km (now) | nearest by road | " + " | ".join(f"+{k} standby" for k in (1, 2, 3, 4)) + " |\n|---" + "|---" * 7 + "|")
    chosen = {}
    for service, ds in depots.items():
        nodes = [at[d["nodeId"]] for d in ds]
        reach = dijkstra(m, indices=nodes) / 1000
        xy = np.array([[data["nodes"][ids[i]]["x"], data["nodes"][ids[i]]["y"]] for i in range(len(ids))])
        straight = np.array([[np.hypot(*(xy[p] - xy[n])) for p in judge] for n in nodes])
        now = reach[straight.argmin(axis=0), judge]
        ok = np.isfinite(now)  # places the map's one-way roads cut off are left out
        now = now[ok]
        cells = [f"{now.mean():.2f} (90th pct {np.percentile(now, 90):.2f})"]
        cur_c, cur_j = reach[:, choose].min(axis=0), reach[:, judge].min(axis=0)
        fmt = lambda x: f"{x[ok].mean():.2f} ({1 - x[ok].mean() / now.mean():.0%} less)"
        cells.append(fmt(cur_j))
        good = np.isfinite(cur_c)
        for _ in range(4):
            means = np.where(np.isfinite(far), far, 99)[:, choose]
            k = np.minimum(cur_c, means)[:, good].mean(axis=1).argmin()
            cur_c, cur_j = np.minimum(cur_c, far[k][choose]), np.minimum(cur_j, far[k][judge])
            chosen.setdefault(service, []).append(ids[spots[k]])
            cells.append(fmt(cur_j))
        print(f"| {service} | {len(ds)} | " + " | ".join(cells) + f" | ({ok.mean():.0%} of places)")
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "results", "standby.json"), "w") as f:
        json.dump(chosen, f, indent=1)


if __name__ == "__main__":
    main()
