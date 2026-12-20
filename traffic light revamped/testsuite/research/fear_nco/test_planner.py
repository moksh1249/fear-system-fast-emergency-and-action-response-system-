"""Checks on the planner. Run: python test_planner.py"""
import itertools
import random

import grid
from planner import EV, Planner
from run import Net, State


def brute(p, now, evs, state):
    """Lowest risk over every order of every pair at every shared junction."""
    visits, _ = p.schedule(now, evs, state, frozenset())
    at = {}
    for vs in visits.values():
        for v in vs:
            at.setdefault(v.node, []).append(v)
    pairs = [(n, a.ev, b.ev) for n, vs in at.items() for a, b in itertools.combinations(vs, 2) if not p.net.compatible(a, b)]
    best = None
    for pick in itertools.product((0, 1, 2), repeat=len(pairs)):  # 2: no order, allowed only if they don't meet
        before = frozenset((n, a, b) if k == 0 else (n, b, a) for k, (n, a, b) in zip(pick, pairs) if k < 2)
        got = p.schedule(now, evs, state, before)
        if got and p.first_conflict(got[0], before) is None:
            cost = p.value(now, evs, state, *got)
            best = cost[0] if best is None else min(best, cost[0])
    return best, len(pairs)


def test_search_finds_the_lowest_risk():
    net, rng, checked = Net(grid.network()), random.Random(4), 0
    ins = [e for e in net.head if net.head[e] in net.phases]
    p = Planner(net)
    while checked < 60:
        state = State({e: rng.randrange(0, 14) for e in net.head}, {}, {e: rng.random() * 0.2 for e in net.head}, {}, {})
        evs = {}
        for k in range(rng.choice((2, 3, 3, 4))):
            a, b = rng.sample(ins, 2)
            path = net.shortest(a, b, lambda e: net.length[e])
            if path and len(path) > 2:
                evs[f"e{k}"] = EV(f"e{k}", rng.choice((1, 2, 3)), rng.uniform(40, 200), b, path, rng.uniform(20, 180), rng.randrange(5), 1, rng.choice((0.0, 10.0, 20.0)))
        if len(evs) < 2:
            continue
        best, pairs = brute(p, 0, evs, state) if sum(1 for _ in evs) else (None, 0)
        if not 1 <= pairs <= 7:
            continue
        plan = p.resolve(0, evs, state)
        assert plan.cost[0] == best, (plan.cost, best, pairs)
        assert p.first_conflict(plan.visits, plan.before) is None
        checked += 1
    print("lowest-risk order found in", checked, "of", checked, "random cases")


def test_phases_never_clash():
    net = Net(grid.network())
    for n, table in net.phases.items():
        links = sorted((c[2], c[0].getEdge().getID(), c[1].getEdge().getID()) for c in net.g.getTLS(n).getConnections())
        for name, s in table.items():
            on = {net.side[a] for (_, a, _), x in zip(links, s) if x in "Gg"}
            assert on <= {"N", "S"} or on <= {"E", "W"}, (n, name, s)
    print("no phase gives crossing roads green together")


if __name__ == "__main__":
    test_phases_never_clash()
    test_search_finds_the_lowest_risk()
