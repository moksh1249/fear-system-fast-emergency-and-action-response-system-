"""FEAR-NCO's joint planner: which route each emergency vehicle (EV) takes and
who passes each contested junction first, decided together.

Every EV gets an arrival-time prediction along a route: driving time, the time
the queue ahead needs to clear, and the queue an earlier EV's preemption leaves
behind (its wake). Two EVs that need a junction from incompatible directions
at overlapping times are in conflict. The planner finds the earliest conflict,
tries both orders, and repeats (a conflict-based search); precedence that
would go round in a circle never converges and is dropped. Plans are compared
on emergency risk first and on the cost to everybody else second."""
import heapq
import math
from dataclasses import dataclass, field

SAT = 0.85        # vehicles per second leaving a two-lane approach on green
V_EV, V_CAR = 12.0, 6.0
LOST = 3.0        # yellow before a direction change
CLASS_WEIGHT = {1: 4.0, 2: 2.0, 3: 1.0}
COMMIT = 12.0     # an EV this close (seconds) to a green it already has keeps it
RISK_STEP = 0.02  # plans whose emergency risk differs by less are compared on cost
MAX_NODES = 60
# Seconds of green given beyond what the standing queue needs. Cars still
# driving ahead of the EV slow it down; a longer lead gets them out of the way
# but costs the others green. SLOWER is how much longer than predicted an EV
# then takes, measured on tuning seeds 101-106 (dev.py).
LEADS = (0.0, 10.0, 20.0)
SLOWER = {0.0: 1.55, 10.0: 1.35, 20.0: 1.28}


@dataclass
class EV:
    id: str
    urgency: int
    due: float               # latest acceptable arrival (simulation time)
    dest: str
    route: list              # edges from the current one on
    dist: float              # metres left on the current edge
    blocked: int = 0         # vehicles ahead on the current edge
    locked: int = 1          # leading edges that can no longer change
    lead: float = 10.0
    served: bool = False     # the next junction is already green for it


@dataclass
class Visit:
    ev: str
    node: str
    edge: str
    out: str
    start: float = 0.0       # green needed from
    arrive: float = 0.0      # at the stop line


@dataclass
class Plan:
    visits: dict = field(default_factory=dict)   # ev id -> [Visit]
    finish: dict = field(default_factory=dict)
    cost: tuple = (math.inf, math.inf)
    conflicts: int = 0


class Planner:
    def __init__(self, net, spread=0.25, regret=True, wake=True, lead=-1.0, commit=True):
        self.net, self.spread, self.regret, self.wake, self.lead, self.commit = net, spread, regret, wake, lead, commit
        self.rule_nodes = MAX_NODES  # steps the search by the usual rule may take
        self.until = math.inf    # conflicts expected later than this are left for a later plan

    # ---- what a road is like (the test suite's SUMO runs replace these for a real map: ../../sumo/city_planner.py) ----

    def cars(self, ev, i, edge, state):
        """Vehicles ahead of it along the i-th edge of its route."""
        return ev.blocked if i == 0 else state.count.get(edge, 0)

    def rate(self, edge):
        """Vehicles per second leaving it on green."""
        return SAT

    def drive(self, ev, i, edge, cars):
        """Seconds an EV needs along the i-th edge of its route with so many vehicles ahead."""
        length = ev.dist if i == 0 else self.net.length[edge]
        return length / self.speed(cars, length) * SLOWER[ev.lead]

    def last_stretch(self, ev, state):
        """Seconds from the last junction to the destination."""
        last = ev.route[-1]
        return (ev.dist if len(ev.route) == 1 else self.net.length[last]) / self.speed(state.count.get(last, 0), 200)

    def waiting(self, v, state):
        """Vehicles on the other approaches of a visit's junction, with the green they are owed."""
        return sum(state.count.get(e, 0) + state.debt.get(e, 0.0) for e in self.net.into[v.node] if e != v.edge)

    def near_green(self, ev):
        """Seconds until it passes a green it already has."""
        return ev.dist / V_EV + ev.blocked / SAT

    # ---- prediction ----

    def schedule(self, now, evs, state, before):
        """Arrival times given `before`: {(node, first ev, second ev)}. None if
        the precedences contradict each other."""
        visits = {}
        for ev in evs.values():
            visits[ev.id] = [Visit(ev.id, self.net.head[e], e, ev.route[i + 1]) for i, e in enumerate(ev.route[:-1])]
        at = {(v.ev, v.node): v for vs in visits.values() for v in vs}
        finish, limit = {}, 3 + 2 * len(before)
        for round_ in range(limit + 1):
            changed = False
            for ev in evs.values():
                t = now
                for i, v in enumerate(visits[ev.id]):
                    ahead = self.cars(ev, i, v.edge, state)
                    release = now
                    for node, a, b in before:
                        if node == v.node and b == ev.id and (a, node) in at:
                            first = at[(a, node)]
                            release = max(release, first.arrive + LOST)
                            if self.wake:  # held up by the other's passage: the queue grows meanwhile
                                ahead += state.inflow.get(v.edge, 0.1) * max(0.0, first.arrive - max(now, first.start))
                    queue = ahead / self.rate(v.edge)
                    clear = LOST + ev.lead + queue
                    arrive = max(t + self.drive(ev, i, v.edge, ahead), release + LOST + queue)
                    start = max(release, arrive - clear)
                    if abs(arrive - v.arrive) > 0.5 or abs(start - v.start) > 0.5:
                        changed = True
                    v.arrive, v.start = arrive, start
                    t = arrive + 1.0
                finish[ev.id] = t + self.last_stretch(ev, state)
            if not changed:
                return visits, finish
        return None

    @staticmethod
    def speed(cars, length):
        """An EV overtakes freely on an empty road and crawls with the rest on a full one."""
        fill = min(1.0, cars / (length * 2 / 7.5))
        return V_EV - (V_EV - V_CAR) * min(1.0, 2 * fill)

    # ---- value of a plan ----

    def risk(self, ev, now, finish):
        """Chance of missing the deadline plus the expected relative lateness.
        The second part keeps a vehicle that will be late anyway from being
        given up on."""
        left = max(1.0, finish - now)
        sigma = max(2.0, self.spread * left)
        z = (ev.due - finish) / sigma
        miss = 0.5 * math.erfc(z / math.sqrt(2))
        late = sigma * (math.exp(-z * z / 2) / math.sqrt(2 * math.pi) - z * miss)
        return CLASS_WEIGHT[ev.urgency] * (miss + late / 60.0)

    def value(self, now, evs, state, visits, finish):
        risk = sum(self.risk(evs[i], now, f) for i, f in finish.items())
        cost = 0.0
        for vs in visits.values():
            for v in vs:
                cost += (v.arrive - v.start) * self.waiting(v, state) / 60.0
        cost += sum(CLASS_WEIGHT[evs[i].urgency] * (f - now) / 10.0 for i, f in finish.items())
        return (round(risk / RISK_STEP), cost)

    # ---- conflicts ----

    def first_conflict(self, visits, before):
        by_node = {}
        for vs in visits.values():
            for v in vs:
                by_node.setdefault(v.node, []).append(v)
        found, when = None, math.inf
        for node, vs in by_node.items():
            for i, a in enumerate(vs):
                for b in vs[i + 1:]:
                    if a.ev == b.ev or (node, a.ev, b.ev) in before or (node, b.ev, a.ev) in before or self.net.compatible(a, b):
                        continue
                    t = max(a.start, b.start)
                    if a.start < b.arrive + LOST and b.start < a.arrive + LOST and t < when and t < self.until:
                        found, when = (node, a, b), t
        return found

    def committed(self, now, evs, state):
        """Orders that can't change any more: switching back and forth costs
        a yellow each time, so a vehicle about to pass goes first."""
        keep = [e for e in evs.values() if self.commit and e.served and len(e.route) > 1 and self.near_green(e) < COMMIT]
        fixed = set()
        for a in keep:
            mine = Visit(a.id, self.net.head[a.route[0]], a.route[0], a.route[1])
            for b in evs.values():
                if b.id == a.id:
                    continue
                for e, o in zip(b.route, b.route[1:]):
                    if self.net.head[e] == mine.node and not self.net.compatible(mine, Visit(b.id, mine.node, e, o)):
                        fixed.add((mine.node, a.id, b.id))
        return frozenset(fixed)

    def resolve(self, now, evs, state):
        """Best order at every contested junction for the given routes."""
        start = self.committed(now, evs, state)
        # the usual rule first: the search can then only improve on it
        best = self.search(now, evs, state, start, Plan(), False)
        return self.search(now, evs, state, start, best, True) if self.regret else best

    def search(self, now, evs, state, start, best, both):
        heap, count, nodes = [(0, 0, start)], 0, 0
        while heap and nodes < (MAX_NODES if both else self.rule_nodes):
            _, _, before = heapq.heappop(heap)
            got = self.schedule(now, evs, state, before)
            nodes += 1
            if got is None:
                continue
            visits, finish = got
            cost = self.value(now, evs, state, visits, finish)
            if cost >= best.cost:
                continue  # more orders only delay vehicles further, so the risk can't fall
            hit = self.first_conflict(visits, before)
            if hit is None:
                best = Plan(visits, finish, cost, len(before))
                best.before = before
                continue
            node, a, b = hit
            orders = [(node, a.ev, b.ev), (node, b.ev, a.ev)]
            if not both:  # more urgent first, then whoever is closer
                first, second = sorted((a, b), key=lambda v: (evs[v.ev].urgency, v.arrive))
                orders = [(node, first.ev, second.ev)]
            for o in orders:
                count += 1
                heapq.heappush(heap, (cost, count, before | {o}))
        return best

    # ---- routes ----

    def routes(self, ev, state, k=4):
        """Up to k different fast routes, keeping the part that can't change."""
        fixed = ev.route[:ev.locked]
        out, penalty = [], {}
        for _ in range(2 * k):
            path = self.net.shortest(fixed[-1], ev.dest, lambda e: (self.net.length[e] / self.speed(state.count.get(e, 0), 200)
                                     + state.count.get(e, 0) / SAT + 2) * penalty.get(e, 1.0))
            if path is None:
                break
            full = fixed[:-1] + path
            if full not in out:
                out.append(full)
            if len(out) >= k:
                break
            for e in path[1:-1]:
                penalty[e] = penalty.get(e, 1.0) * 1.3
        if ev.route not in out:
            out.append(ev.route)
        return out

    def plan(self, now, evs, state, reroute=True):
        """Each EV in turn switches to the route that lowers the shared cost.
        Every switch lowers it, so this ends."""
        if self.lead >= 0:
            for ev in evs.values():
                ev.lead = self.lead
        best = self.resolve(now, evs, state)
        for _ in range(3):
            improved = False
            for ev in sorted(evs.values(), key=lambda e: -self.risk(e, now, best.finish.get(e.id, now))):
                keep = (ev.route, ev.lead)
                options = []
                if reroute and len(ev.route) - ev.locked >= 2:
                    options += [(r, ev.lead) for r in self.routes(ev, state)]
                if self.lead < 0:
                    options += [(None, lead) for lead in LEADS if lead >= ev.lead or not (self.commit and ev.served)]
                for r, lead in options:
                    option = (r or keep[0], lead)
                    if option == keep:
                        continue
                    ev.route, ev.lead = option
                    p = self.resolve(now, evs, state)
                    if p.cost[0] < best.cost[0] or (p.cost[0] == best.cost[0] and p.cost[1] < best.cost[1] - 0.5):
                        best, keep, improved = p, option, True
                ev.route, ev.lead = keep
            if not improved:
                break
        return best
