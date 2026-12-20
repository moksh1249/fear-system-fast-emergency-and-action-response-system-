"""Checks that the engine's planner (backend/engine/traffic/planner.hpp) makes
the same plans as planner.py, on random traffic on the 5x5 grid. One approach
is green at a time here, the rule FEAR's signals follow (the study let opposite
approaches share a green). Run: python compare_cpp.py [cases]"""
import os
import random
import subprocess
import sys
import tempfile

import grid
from planner import EV, Planner
from run import Net, State

HERE = os.path.dirname(os.path.abspath(__file__))


def main(cases=400):
    net = Net(grid.network())
    net.compatible = lambda a, b: a.edge == b.edge
    edges, lights = sorted(net.head), sorted(net.signals)
    entries = [e for e in edges if net.head[e] in net.phases]
    problems, plans = [], []
    for seed in range(cases):
        rng = random.Random(seed)
        st = State({e: rng.randrange(0, 22) for e in edges}, {}, {e: rng.random() * 0.2 for e in edges}, {e: rng.random() * 5 for e in edges}, {})
        evs = {}
        for k in range(rng.choice((1, 2, 3, 4, 5, 6))):
            a, b = rng.sample(entries, 2)
            path = net.shortest(a, b, lambda e: net.length[e])
            if path and len(path) > 2:
                left = rng.uniform(5, 180)
                evs[f"e{k}"] = EV(f"e{k}", rng.choice((1, 2, 3)), rng.uniform(20, 220), b, path, left, rng.randrange(int(left / 8) + 1), 1,
                                  rng.choice((0.0, 10.0, 20.0)), rng.random() < 0.4)
        if not evs:
            continue
        p = Planner(net, spread=0.4)
        out = [f"0.4 {len(lights)} {len(edges)} {len(evs)}"]
        out += [f"{lights.index(net.head[e]) if net.head[e] in net.phases else -1} {st.count[e] + st.debt[e]!r} {st.inflow[e]!r}" for e in edges]
        choices = {}
        for ev in evs.values():
            fast = []
            if len(ev.route) - ev.locked >= 2:  # (the made-up route is there to see which are found without the present one)
                fast = p.routes(EV(**{**vars(ev), "route": ev.route[:ev.locked] + ["?"]}), st)[:-1]
            choices[ev.id] = [ev.route] + [r for r in fast if r != ev.route]
            out.append(f"{ev.urgency} {ev.due!r} {ev.lead} {int(ev.served)} {int(ev.route in fast)} {len(choices[ev.id])}")
            for r in choices[ev.id]:
                out.append(f"{len(r) - 1} {net.length[r[-1]] / p.speed(st.count[r[-1]], 200)!r}")
                for i, e in enumerate(r[:-1]):
                    length, cars = (ev.dist, ev.blocked) if i == 0 else (net.length[e], st.count[e])
                    out.append(f"{lights.index(net.head[e])} {edges.index(e)} {length!r} {cars} {length * 2 / 7.5!r}")
        problems.append("\n".join(out))
        plan = p.plan(0.0, evs, st)
        plans.append((plan, [(choices[e.id].index(e.route), e.lead, plan.finish[e.id], plan.visits[e.id]) for e in evs.values() if plan.finish]))

    with tempfile.TemporaryDirectory() as tmp:
        exe = os.path.join(tmp, "compare.exe")
        subprocess.run(["g++", "-O2", "-std=c++17", "-static", "-o", exe, os.path.join(HERE, "compare_cpp.cpp")], check=True)
        got = subprocess.run([exe], input=f"{len(problems)}\n" + "\n".join(problems), capture_output=True, text=True, check=True).stdout.splitlines()
    assert len(got) == len(plans), (len(got), len(plans))
    orders = switched = different = 0
    for k, (line, (plan, evs)) in enumerate(zip(got, plans)):
        if not plan.finish or line == "none":
            different += bool(plan.finish) or line != "none"
            continue
        want = [plan.cost[0], plan.cost[1], len(plan.before)]
        for route, lead, finish, visits in evs:
            want += [route, lead, finish] + [x for v in visits for x in (v.start, v.arrive)]
        have = [float(x) for x in line.replace("|", "").split()]
        same = len(have) == len(want) and all(abs(a - b) < 1e-3 for a, b in zip(have, want))
        if not same:
            different += 1
            print("case", k, "differs\n  python", " ".join(f"{x:g}" for x in want), "\n  engine", " ".join(f"{x:g}" for x in have))
        orders += len(plan.before)
        switched += sum(route > 0 for route, *_ in evs)
    print(f"{len(plans)} problems, {orders} orders settled, {switched} routes changed: {different} plans differ")
    return different


if __name__ == "__main__":
    sys.exit(1 if main(*map(int, sys.argv[1:])) else 0)
