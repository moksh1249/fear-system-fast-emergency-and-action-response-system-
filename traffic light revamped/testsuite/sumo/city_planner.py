"""FEAR-NCO's full joint planner on a real map, for the planner mode of SUMO
runs. The planning itself is the study's own, ../research/fear_nco/planner.py;
this file tells it what the roads and queues of the map are like and carries
its plans out. FEAR's engine does the same in C++: planner_mode.hpp, whose
comments and constants this follows.

Where the study's grid has one road from light to light, a real map has many
pieces, so here an "edge" of the planner is a Link: everything from one light
on a route to the next."""
import heapq
import math
import os
import sys
import time
from collections import defaultdict
from types import SimpleNamespace

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), os.pardir, "research", "fear_nco"))
from planner import COMMIT, EV, LOST, SLOWER, Plan, Planner  # noqa: E402

EVERY = 5               # s between plans
TAIL_M = 200.0          # the stretch before a light that counts as its queue
AHEAD = 300.0           # s: orders at lights needed later than this are left for later plans
KEEP_FREE = 120.0       # s: roads needed within this are kept from filling up
FILL = 0.15             # share of a road's room in use above which drivers are advised to avoid it
LEDGER = 0.5            # weight of owed green when the next approach is chosen
CAR_M = 7.5
SIREN = 1.3             # how much faster than others an emergency vehicle drives
ROUTES = 4
SAME_ROUTES = 10        # s the routes found for a vehicle are used again while it is on the same piece


class Link:
    """The way to one light (or, at the end, to the destination: light None)."""
    __slots__ = ("light", "way", "last", "tail", "before", "metres", "cars", "room", "free", "crowd", "rate")


class By:
    """Lets the planner ask about a Link as it asks about an edge."""

    def __init__(self, f):
        self.f = f

    def __getitem__(self, link):
        return self.f(link)

    def get(self, link, default=None):
        return self.f(link)


class CityPlanner(Planner):
    def __init__(self, run):
        net = SimpleNamespace(head=By(lambda l: l.light), compatible=lambda a, b: a.edge.way == b.edge.way)  # one approach is green at a time
        super().__init__(net, spread=0.4)
        self.rule_nodes = 1000
        self.run = run
        self.tails = defaultdict(list)  # (light, approach) -> the road pieces its queue stands on
        for e, (j, way, _) in run.ahead.items():
            if j in run.lights:
                self.tails[j, way].append(e)
        self.rates = {(v["to"], v["way"]): max(0.5, 0.425 * v["lanes"]) for v in run.edges.values()}  # the study: 0.85 for two lanes
        self.space = {k: max(1.0, sum(self.room(e) for e in es)) for k, es in self.tails.items()}
        self.count, self.inflow, self.debt = defaultdict(int), defaultdict(lambda: 0.1), defaultdict(float)
        self.state = SimpleNamespace(inflow=By(lambda l: self.inflow[l.light, l.way]))
        self.fastest = 1.0 / (SIREN * max(v["speed"] for v in run.edges.values()))
        self.calls, self.lead_of, self.served_at, self.found, self.predicted = [], {}, {}, {}, {}
        self.stats = dict(plans=0, plannedRoutes=0, ordersSettled=0)
        self.seconds = self.worst = 0.0
        self.errors = []

    # ---- what the planner asks about a road (planner.py) ----

    def rate(self, link):
        return link.rate

    def cars(self, ev, i, link, state):
        return link.cars

    def drive(self, ev, i, link, cars):
        return link.before + link.metres / (link.free - (link.free - link.crowd) * min(1.0, 2 * cars / link.room)) * SLOWER[ev.lead]

    def last_stretch(self, ev, state):
        return ev.route[-1].before

    def waiting(self, v, state):
        return self.at_light[v.node] - self.count[v.node, v.edge.way] - self.debt[v.node, v.edge.way]

    def near_green(self, ev):
        link = ev.route[0]
        return link.before + link.metres / link.free + link.cars / link.rate

    def routes(self, ev, state, k=ROUTES):
        return self.choices[ev.id]

    # ---- the roads ----

    def room(self, e):
        v = self.run.edges[e]
        return v["length"] * v["lanes"] / CAR_M

    def on(self, e):
        return len(self.run.on_edge.get(e, ()))

    def top(self, e):
        return SIREN * self.run.edges[e]["speed"]

    def crowded(self, e):
        return max(1.0, min(self.run.live[e], self.run.edges[e]["speed"]))

    def pace(self, e):
        """Seconds an emergency vehicle needs for a road piece: it passes the others
        on a lightly used one and crawls with them on a full one."""
        top, n = self.top(e), self.on(e)
        speed = top - (top - self.crowded(e)) * min(1.0, 2 * n / max(1.0, self.room(e))) if n else top
        return self.run.edges[e]["length"] / speed + 1.0

    def look(self):
        self.at_light = defaultdict(float)
        for k, es in self.tails.items():
            n = sum(map(self.on, es))
            self.inflow[k] = 0.95 * self.inflow[k] + 0.05 * max(0.0, (n - self.count[k]) / EVERY + 0.1)
            self.count[k] = n
            self.at_light[k[0]] += n + self.debt[k]

    def links(self, ev, pieces):
        """A route (road pieces from the present one on) as the planner sees it."""
        edges, lights, out = self.run.edges, self.run.lights, []
        here = None if ev.crossing else pieces[0]
        left = max(1.0, edges[pieces[0]]["length"] - ev.pos)
        in_front = sum(p > ev.pos for p, _ in self.run.on_edge.get(pieces[0], ()))
        before, start = 2.0 if ev.crossing else 0.0, 0
        for k, e in enumerate(pieces):
            light = edges[e]["to"] if k + 1 < len(pieces) and edges[e]["to"] in lights else None
            if light is None and k + 1 < len(pieces):
                continue
            link = Link()
            link.light, link.way, link.last = light, edges[e]["way"], e
            metres = free = slow = cars = room = 0.0
            i = k + 1
            while i > start and (metres < TAIL_M and light is not None):
                i -= 1
                x = pieces[i]
                m, n = (left, in_front) if x is here and i == 0 else (edges[x]["length"], self.on(x))
                metres, free, slow, cars = metres + m, free + m / self.top(x), slow + m / self.crowded(x), cars + n
                room += m * edges[x]["lanes"] / CAR_M
            link.tail = pieces[i:k + 1]
            link.before = before + sum(left * self.pace(x) / edges[x]["length"] if n == 0 and here else self.pace(x) for n, x in enumerate(pieces[start:i], start))
            link.metres, link.cars, link.room = metres, cars, max(1.0, room)
            link.free, link.crowd = (metres / free, metres / slow) if metres else (1.0, 1.0)
            link.rate = self.rates[edges[e]["to"], edges[e]["way"]]
            out.append(link)
            before, start = 0.0, k + 1
        return out

    def quickest(self, start, goal, price):
        """The cheapest way from the end of one road piece to the end of another."""
        edges, xy, nxt = self.run.edges, self.run.xy, self.run.next
        gx, gy = xy[edges[goal]["to"]]

        def least(e):
            x, y = xy[edges[e]["to"]]
            return math.hypot(x - gx, y - gy) * self.fastest

        best, came, heap = {start: 0.0}, {}, [(least(start), 0.0, start)]
        while heap:
            _, d, e = heapq.heappop(heap)
            if e == goal and e != start:
                path = [e]
                while came[path[-1]] != start:
                    path.append(came[path[-1]])
                return path[::-1]
            if d > best[e]:
                continue
            for o in nxt.get(e, ()):
                nd = d + price(o)
                if nd < best.get(o, math.inf):
                    best[o], came[o] = nd, e
                    heapq.heappush(heap, (nd + least(o), nd, o))
        return None

    def fast_routes(self, ev, leg, t):
        """Up to ROUTES different fast ways from the end of its road piece."""
        had = self.found.get(ev.id)
        if had and had[0] == leg[0] and had[1] == leg[-1] and t < had[2] + SAME_ROUTES:
            return had[3]
        out, penalty, known = [], {}, {}

        def price(e):
            if e not in known:
                v = self.run.edges[e]
                k = (v["to"], v["way"])
                known[e] = self.pace(e) + (self.count[k] / self.rates[k] + 2.0 if k in self.tails else 0.0)  # the queue costs time as well
            return known[e] * penalty.get(e, 1.0)

        for _ in range(2 * ROUTES):
            path = self.quickest(leg[0], leg[-1], price)
            if path is None or len(out) == ROUTES:
                break
            if path not in out:
                out.append(path)
            for e in path:
                penalty[e] = penalty.get(e, 1.0) * 1.3
        self.found[ev.id] = (leg[0], leg[-1], t, out)
        return out

    # ---- every plan ----

    def step(self, evs, t):
        """Plans for every emergency vehicle on the road. Returns the stretches of
        road to keep free, each with how many vehicles too many are on it."""
        began = time.perf_counter()
        self.look()
        self.calls, self.choices = [], {}
        mine, pieces_of, by_id, stretches = {}, {}, {}, []
        for ev in evs:
            leg = ev.leg[1:] if ev.crossing else ev.leg
            if not leg:
                continue
            by_id[ev.id] = ev
            now = self.links(ev, leg)
            fast, offered = [], []
            if not ev.crossing and len(leg) > 1 and self.run.edges[leg[0]]["length"] - ev.pos > 15.0:
                fast = self.fast_routes(ev, leg, t)
            pieces_of[ev.id] = {id(now): leg}
            for path in fast:
                route = [leg[0]] + path
                links = now if route == leg else self.links(ev, route)
                pieces_of[ev.id][id(links)] = route
                offered.append(links)
            self.choices[ev.id] = offered
            p = mine[ev.id] = EV(ev.id, ev.urgency(), ev.deadline(), None, now, 0.0, 0, -1 if offered else 99, self.lead_of.get(ev.id, 10.0))
            p.served = len(now) > 1 and self.served_at.get(ev.id) == now[0].light
        # Vehicles whose possible routes share no light can't get in each other's way: each group is planned by itself.
        group, first_at = {i: i for i in mine}, {}

        def root(i):
            while group[i] != i:
                i = group[i]
            return i

        for i, p in mine.items():
            for links in [p.route] + self.choices[i]:
                for link in links[:-1]:
                    group[root(i)] = root(first_at.setdefault(link.light, i))
        members = defaultdict(dict)
        for i, p in mine.items():
            members[root(i)][i] = p
        self.until = t + AHEAD
        for some in members.values():
            before = {i: p.route for i, p in some.items()}
            plan = self.plan(t, some, self.state)
            if not plan.finish:  # no order found: whoever comes first
                got = self.schedule(t, some, self.state, frozenset())
                plan = Plan(*got) if got else plan
            self.stats["ordersSettled"] += len(getattr(plan, "before", ()))
            for i, p in some.items():
                ev = by_id[i]
                self.lead_of[i] = p.lead
                key = (i, ev.arrived is not None)
                if key not in self.predicted and i in plan.finish:
                    self.predicted[key] = (t, plan.finish[i])
                if p.route is not before[i]:
                    if not self.run.take_route(ev, pieces_of[i][id(p.route)]):
                        continue  # it has just passed the turn: next time
                    self.stats["plannedRoutes"] += 1
                for n, v in enumerate(plan.visits.get(i, ())):
                    self.calls.append((v.arrive, v.start, ev, v.node, v.edge.way, v.edge.last, v.edge.cars / v.edge.rate if n == 0 else 0.0))
                    if v.arrive < t + KEEP_FREE:
                        over = sum(map(self.on, v.edge.tail)) - FILL * sum(map(self.room, v.edge.tail))
                        if over > 0:
                            stretches.append((v.edge.tail, over))
        self.stats["plans"] += bool(mine)
        took = time.perf_counter() - began
        if mine:
            self.seconds += took
            self.worst = max(self.worst, took)
        return stretches

    # ---- every second ----

    def greens(self, evs, t):
        """Which approach each light should be held for now: {light: approach}."""
        due = {}
        for ev in evs:  # crossing: the light stays
            if ev.crossing and ev.leg and self.run.edges[ev.leg[0]]["to"] in self.run.lights:
                due[self.run.edges[ev.leg[0]]["to"]] = (0.0, None, self.run.edges[ev.leg[0]]["way"])
        for arrive, start, ev, j, way, piece, queue in self.calls:
            if ev.id not in self.run.evs or piece not in ev.leg or (ev.crossing and ev.leg[0] == piece):
                continue
            light = self.run.lights[j]
            has = self.served_at.get(ev.id) == j and t < light.hold_until and light.hold_way == way
            if start > t + LOST and not (has and arrive < t + COMMIT):
                continue
            if ev.stood > 20.0 + queue:
                continue  # held up by traffic a green can't clear; the others may as well go
            old = due.get(j)
            if old is None:
                due[j] = (arrive, ev, way)
            elif old[1]:
                if old[2] != way:
                    self.run.met.add((j, *sorted((old[1].id, ev.id))))
                if arrive < old[0]:
                    due[j] = (arrive, ev, way)
        for j, (_, ev, _) in due.items():
            if ev:
                self.served_at[ev.id] = j
        return {j: way for j, (_, _, way) in due.items()}

    # ---- the ledger: green that others were due and an emergency vehicle took ----

    def account(self, light, t, dt):
        shown = light.hold_way if t < light.hold_until else light.way
        if light.way and light.way != shown:
            k = (light.j, light.way)
            self.debt[k] = min(self.space.get(k, 1.0), self.debt[k] + min(self.count[k], self.rates.get(k, 0.5) * dt))
        k = (light.j, shown)
        if self.debt[k]:
            self.debt[k] = max(0.0, self.debt[k] - self.rates.get(k, 0.5) * dt)

    def owed(self, j, weights):
        return {way: w * (1.0 + LEDGER * self.debt[j, way] / max(1, self.count[j, way])) for way, w in weights.items()}

    def arrived(self, ev, t):
        got = self.predicted.get((ev.id, False))
        if got and got[1] > got[0]:
            self.errors.append((t - got[0]) / (got[1] - got[0]))

    def summary(self):
        n = self.stats["plans"]
        return {**self.stats, "planMs": round(1000 * self.seconds / n, 3) if n else 0.0, "worstPlanMs": round(1000 * self.worst, 1),
                "timeAgainstPlan": round(sum(self.errors) / len(self.errors), 3) if self.errors else 0.0}
