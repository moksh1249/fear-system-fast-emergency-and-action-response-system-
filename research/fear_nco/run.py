"""One simulated run of one method.  See study.py for the whole comparison."""
import math
import os
import random
import sys
import tempfile
from dataclasses import dataclass, field, replace

import grid
from planner import EV, SAT, Planner

sys.path.insert(0, os.path.join(grid.SUMO, "tools"))
import sumolib  # noqa: E402
import traci  # noqa: E402

STEP, YELLOW = 5, 3
CAPACITY = 2 * 200 / 7.5
OPPOSITE = {"N": "S", "S": "N", "E": "W", "W": "E"}


@dataclass
class Method:
    name: str
    base: str = "mp"            # signals without emergencies: "ft" fixed timings, "mp" max pressure
    evs: bool = True            # False: the reference run without emergencies
    priority: str = "none"      # "none", "greedy" (nearest first), "urgent" (most urgent first), "nco"
    lead: int = 2               # greedy: junctions ahead that turn green
    dynamic: bool = False       # greedy: new fastest route every 50 s
    # parts of FEAR-NCO that can be switched off
    regret: bool = True         # order at a conflict by who loses more, not by urgency
    joint: bool = True          # routes chosen together with the signal plan
    wake: bool = True
    ledger: float = 0.5         # weight of owed green in the signal decision
    commit: bool = True         # no changes for a vehicle about to pass
    hold: float = 1.0           # price on roads kept free for an EV
    divert: bool = True
    lead_sec: float = -1.0      # fixed extra green in seconds; -1: chosen per vehicle from its spare time
    spread: float = 0.4         # how uncertain arrival predictions are, as a share of the time left
    comply: float = 0.5         # share of drivers who follow advice (the same drivers for both kinds)
    # added after the first study, off by default
    clear: float = 0.0          # drivers this many metres ahead of an EV are asked to leave its lane
    look: float = 120.0         # seconds ahead that roads an EV will use are kept free
    fill: float = 0.15          # diversion advice starts when such a road is this full


@dataclass
class State:
    count: dict = field(default_factory=dict)
    halted: dict = field(default_factory=dict)
    inflow: dict = field(default_factory=dict)
    debt: dict = field(default_factory=dict)
    price: dict = field(default_factory=dict)


class Net:
    def __init__(self, path):
        self.g = sumolib.net.readNet(path, withPrograms=True)
        self.length = {e.getID(): e.getLength() for e in self.g.getEdges()}
        self.head = {e.getID(): e.getToNode().getID() for e in self.g.getEdges()}
        self.next = {e.getID(): [o.getID() for o in e.getOutgoing()] for e in self.g.getEdges()}
        self.signals = [n.getID() for n in self.g.getNodes() if n.getType() == "traffic_light"]
        self.into = {n.getID(): [e.getID() for e in n.getIncoming()] for n in self.g.getNodes()}
        self.side, self.turn = {}, {}
        for e in self.g.getEdges():
            (x0, y0), (x1, y1) = e.getFromNode().getCoord(), e.getToNode().getCoord()
            self.side[e.getID()] = ("S" if y1 > y0 else "N") if abs(y1 - y0) > abs(x1 - x0) else ("W" if x1 > x0 else "E")
            for o, cs in e.getOutgoing().items():
                self.turn[e.getID(), o.getID()] = cs[0].getDirection()
        self.phases = {}
        for n in self.signals:
            links = sorted(((c[2], c[0].getEdge().getID(), c[1].getEdge().getID()) for c in self.g.getTLS(n).getConnections()))
            table = {}
            for name in ("NS", "EW", "N", "S", "E", "W"):
                s = ""
                for _, a, b in links:
                    if self.side[a] not in name:
                        s += "r"
                    else:
                        s += "g" if len(name) == 2 and self.turn[a, b] in "lL" else "G"
                table[name] = s
            self.phases[n] = table

    def compatible(self, a, b):
        """Two visits that can share one green."""
        if a.edge == b.edge:
            return True
        return OPPOSITE[self.side[a.edge]] == self.side[b.edge] and self.turn[a.edge, a.out] not in "lL" and self.turn[b.edge, b.out] not in "lL"

    def shortest(self, start, goal, cost):
        import heapq
        best, heap = {start: 0.0}, [(0.0, start, (start,))]
        while heap:
            d, e, path = heapq.heappop(heap)
            if e == goal:
                return list(path)
            if d > best.get(e, math.inf):
                continue
            for o in self.next[e]:
                nd = d + cost(o)
                if nd < best.get(o, math.inf):
                    best[o] = nd
                    heapq.heappush(heap, (nd, o, path + (o,)))
        return None


class Signal:
    """One junction: changes phase through yellow, keeps each at least STEP s."""
    def __init__(self, con, node, table, offset):
        self.con, self.node, self.table, self.now, self.target, self.since = con, node, table, "NS", "NS", -offset
        self.con.trafficlight.setRedYellowGreenState(node, table["NS"])

    def ask(self, t, phase):
        if phase == self.target or t < self.since + STEP:
            return
        a, b = self.table[self.now], self.table[phase]
        self.con.trafficlight.setRedYellowGreenState(self.node, "".join("y" if x in "Gg" and y == "r" else (x if y != "r" else "r") for x, y in zip(a, b)))
        self.target, self.since = phase, t + YELLOW

    def tick(self, t):
        if self.target != self.now and t >= self.since:
            self.now = self.target
            self.con.trafficlight.setRedYellowGreenState(self.node, self.table[self.now])


def emergencies(net, seed, number, incident=False, first=600, window=120, kappa=(1.6, 2.2, 3.0)):
    """Who needs to go where: crossing routes, urgency shares as published for
    New Zealand (arXiv 2109.03210), deadline = kappa x the free driving time."""
    rng = random.Random(77000 + seed)
    ins = [e for e in net.head if net.head[e] in net.phases and not net.into[net.g.getEdge(e).getFromNode().getID()][1:]]
    outs = [e for e in net.head if net.head[e] not in net.phases]
    out, scene = [], rng.choice(outs)
    for k in range(number):
        a = rng.choice(ins)
        (x0, y0) = net.g.getEdge(a).getFromNode().getCoord()
        far = [b for b in outs if math.dist((x0, y0), net.g.getEdge(b).getToNode().getCoord()) > 900]
        b = scene if incident else rng.choice(far)  # incident: all go to the same place
        while incident and math.dist(net.g.getEdge(a).getFromNode().getCoord(), net.g.getEdge(b).getToNode().getCoord()) < 600:
            a = rng.choice(ins)
        u = rng.choices((1, 2, 3), (63.6, 23.2, 13.3))[0]
        path = net.shortest(a, b, lambda e: net.length[e])
        free = sum(net.length[e] for e in path) / 12.0
        out.append(dict(id=f"ev{k}", t=first + (0 if number == 1 else STEP * int(rng.uniform(0, window) / STEP)), src=a, dst=b, urgency=u,
                        path=path, free=free, allowed=kappa[u - 1] * free))
    return sorted(out, key=lambda x: x["t"])


def simulate(method, config=1, seed=1, number=1, horizon=1500, scale=1.0, comply=None, incident=False, trace=None):
    netfile = grid.network()
    net = Net(netfile)
    routes = grid.demand(netfile, config, seed, horizon, scale)
    info = tempfile.NamedTemporaryFile(suffix=".xml", delete=False, dir=grid.WORK)
    info.close()
    label = f"{os.getpid()}_{random.random()}"
    traci.start([os.path.join(grid.SUMO, "bin", "sumo"), "-n", netfile, "-r", routes, "--seed", str(seed), "--no-step-log", "--no-warnings",
                 "--time-to-teleport", "300", "--tripinfo-output", info.name, "--tripinfo-output.write-unfinished",
                 "--duration-log.disable"], label=label)
    con = traci.getConnection(label)
    comply = method.comply if comply is None else comply
    rng = random.Random(5000 + seed)
    st = State()
    planner = Planner(net, regret=method.regret, wake=method.wake, lead=method.lead_sec, commit=method.commit, spread=method.spread)
    signals = {n: Signal(con, n, net.phases[n], rng.randrange(60)) for n in net.signals}
    offset = {n: rng.randrange(66) for n in net.signals}
    V = traci.constants
    for e in net.length:
        con.edge.subscribe(e, [V.LAST_STEP_VEHICLE_NUMBER, V.LAST_STEP_VEHICLE_HALTING_NUMBER])
    calls = emergencies(net, seed, number, incident) if method.evs else []
    live, done, plan = {}, {}, None
    asked, yes, no, told = set(), 1.0, 1.0, set()
    series, queue_max, owed = [], 0, []
    stats = dict(conflicts=0, plans=0, advised=0, followed=0, moved=0, plan_ms=0.0, errors=[])
    predicted = {}
    import time as clock

    for t in (t for t in range(horizon) if t % STEP in (0, YELLOW)):
        for c in calls:
            if c["t"] == t:
                con.route.add(c["id"], c["path"])
                con.vehicle.add(c["id"], c["id"], "ev", departLane="best", departSpeed="max")
                live[c["id"]] = dict(c, route=list(c["path"]), on=False)
        con.simulationStep(t + 0.0)
        for s in signals.values():
            s.tick(t)
        if t % STEP:
            continue
        present = set(con.vehicle.getIDList()) if live else ()
        for v in [v for v in live if live[v]["on"] and v not in present]:
            del live[v]
        res = con.edge.getAllSubscriptionResults()
        for e, r in res.items():
            n = r[V.LAST_STEP_VEHICLE_NUMBER]
            st.inflow[e] = 0.95 * st.inflow.get(e, 0.1) + 0.05 * max(0.0, (n - st.count.get(e, 0)) / STEP + 0.1)
            st.count[e], st.halted[e] = n, r[V.LAST_STEP_VEHICLE_HALTING_NUMBER]
        series.append(sum(st.halted.values()))
        queue_max = max(queue_max, max(sum(st.halted[e] for e in net.into[n]) for n in net.signals))

        # where the emergency vehicles are
        evs = {}
        for i, c in live.items():
            road = con.vehicle.getRoadID(i) if i in present else ""
            if road == "" or road not in net.length and not c["on"]:
                evs[i] = EV(i, c["urgency"], c["t"] + c["allowed"], c["dst"], list(c["route"]), 200.0, int(st.count[c["route"][0]]), 1, c.get("lead", 10.0))
                continue
            c["on"], crossing = True, False
            if road in net.length and road in c["route"]:
                c["route"] = c["route"][c["route"].index(road):]
                left = net.length[road] - con.vehicle.getLanePosition(i)
                ahead = sum(1 for v in con.edge.getLastStepVehicleIDs(road) if v != i and con.vehicle.getLanePosition(v) > net.length[road] - left)
            else:  # crossing a junction: about to enter the next road
                c["route"] = c["route"][1:] if len(c["route"]) > 1 and c.get("crossed") != c["route"][0] else c["route"]
                c["crossed"] = c["route"][0]
                left, ahead = net.length[c["route"][0]], int(st.count[c["route"][0]])
                crossing = True
            evs[i] = EV(i, c["urgency"], c["t"] + c["allowed"], c["dst"], list(c["route"]), left, ahead, len(c["route"]) if crossing else 1 if left > 60 else 2, c.get("lead", 10.0), c.get("served") == c["route"][0])

        green = {}  # junction -> approaches an emergency vehicle needs now
        st.price = {}
        if evs and method.priority == "nco":
            t0 = clock.perf_counter()
            plan = planner.plan(t, evs, st, reroute=method.joint)
            stats["plan_ms"] += 1000 * (clock.perf_counter() - t0)
            stats["plans"] += 1
            stats["conflicts"] += plan.conflicts
            for i, ev in evs.items():
                if i not in predicted:
                    predicted[i] = (t, plan.finish.get(i, t))
                live[i]["lead"] = ev.lead
                if ev.route != live[i]["route"]:
                    live[i]["route"] = list(ev.route)
                    con.vehicle.setRoute(i, ev.route)
            for vs in plan.visits.values():
                for v in vs:
                    if v.start <= t + YELLOW and v.node in signals:
                        green.setdefault(v.node, []).append(v)
                    if v.arrive < t + method.look:  # keep the road ahead of the EV from filling up
                        st.price[v.edge] = max(st.price.get(v.edge, 0.0), method.hold * (4.0 + st.count[v.edge]))
            for n, vs in green.items():  # only those whose turn it is
                first = min(vs, key=lambda v: v.arrive)
                green[n] = [v for v in vs if v is first or net.compatible(first, v)]
                for v in green[n]:
                    if v.edge == evs[v.ev].route[0]:
                        live[v.ev]["served"] = v.edge
        elif evs and method.priority in ("greedy", "urgent"):
            from planner import Visit
            for i, ev in evs.items():
                if method.dynamic and (t - calls[0]["t"]) % 50 == 0 and live[i]["on"] and con.vehicle.getRoadID(i) == ev.route[0] and ev.locked < len(ev.route):
                    r = planner.routes(ev, st, 1)[0]
                    if r != ev.route:
                        ev.route = live[i]["route"] = r
                        con.vehicle.setRoute(i, r)
                reach = ev.dist
                for k, e in enumerate(ev.route[:-1][:method.lead]):
                    if k:
                        reach += net.length[e]
                    if net.head[e] in signals:
                        green.setdefault(net.head[e], []).append(Visit(i, net.head[e], e, ev.route[k + 1], t, t + reach / 12))
            for n, vs in green.items():
                key = (lambda v: v.arrive) if method.priority == "greedy" else (lambda v: (evs[v.ev].urgency, v.arrive))
                first = min(vs, key=key)
                green[n] = [v for v in vs if v is first or net.compatible(first, v)]

        if trace is not None:
            for i, ev in evs.items():
                first = next((v for v in plan.visits[i]), None) if plan and i in plan.visits else None
                node = net.head[ev.route[0]]
                trace.append((t, i, ev.route[0], round(ev.dist), ev.blocked, ev.lead, signals[node].now if node in signals else "", net.side[ev.route[0]],
                              [(v.ev, v.edge) for v in green.get(node, [])], round(first.start - t) if first else None, round(first.arrive - t) if first else None,
                              net.turn.get((ev.route[0], ev.route[1])) if len(ev.route) > 1 else ""))

        # advice to drivers ahead of an EV: leave its lane free
        for i, ev in evs.items() if method.clear else ():
            if not live[i]["on"] or con.vehicle.getRoadID(i) != ev.route[0]:
                continue
            here = net.length[ev.route[0]] - ev.dist
            for k, e in enumerate(ev.route[:2]):
                if k and ev.dist > method.clear:
                    break
                turn = net.turn.get((e, ev.route[k + 1]), "s") if len(ev.route) > k + 1 else "s"
                lane = 0 if turn in "rR" else 1  # the lane the EV needs
                if k == 0:
                    con.vehicle.changeLane(i, lane, 2 * STEP)
                for v in con.edge.getLastStepVehicleIDs(e):
                    ahead = con.vehicle.getLanePosition(v) - here if k == 0 else ev.dist + con.vehicle.getLanePosition(v)
                    if v.startswith("ev") or not 0 < ahead < method.clear or con.vehicle.getLaneIndex(v) != lane:
                        continue
                    if random.Random(f"{seed}{v}").random() >= comply:
                        continue
                    n = con.vehicle.getRouteIndex(v) + 1
                    r = con.vehicle.getRoute(v)
                    if n < len(r) and net.turn[e, r[n]] in ("rR" if lane == 0 else "lL"):
                        continue  # needs this lane for its own turn
                    con.vehicle.changeLane(v, 1 - lane, 2 * STEP)
                    stats["moved"] += 1

        # advice to drivers heading for a road an EV needs
        if method.priority == "nco" and method.divert and st.price and t % 10 == 0:
            p_hat = yes / (yes + no)
            for e in st.price:
                excess = st.count[e] - method.fill * CAPACITY
                if excess <= 0:
                    continue
                room = math.ceil(excess / p_hat)
                for up in net.into[net.g.getEdge(e).getFromNode().getID()]:
                    for v in con.edge.getLastStepVehicleIDs(up):
                        if room <= 0:
                            break
                        if v in told or v.startswith("ev") or net.length[up] - con.vehicle.getLanePosition(v) < 40:
                            continue
                        r = con.vehicle.getRoute(v)[con.vehicle.getRouteIndex(v):]
                        if len(r) < 3 or r[1] != e:
                            continue
                        told.add(v)
                        room -= 1
                        stats["advised"] += 1
                        if random.Random(f"{seed}{v}").random() < comply:
                            alt = net.shortest(up, r[-1], lambda x: net.length[x] / 6 + st.count[x] / SAT + 20 * (x in st.price) + 1000 * (x == e))
                            if alt and e not in alt:
                                con.vehicle.setRoute(v, alt)
                                stats["followed"] += 1
                            yes += 1
                        else:
                            no += 1

        # signals
        for n, s in signals.items():
            if method.base == "ft":
                normal = "NS" if (t + offset[n]) % 66 < 33 else "EW"
            else:
                def weight(p):
                    w = 0.0
                    for e in net.into[n]:
                        if net.side[e] in p:
                            ahead = [st.count[o] + st.price.get(o, 0.0) for o in net.next[e]]
                            if min(ahead) > 0.9 * CAPACITY:
                                continue
                            w += st.count[e] - sum(ahead) / len(ahead) + method.ledger * (method.priority == "nco") * st.debt.get(e, 0.0)
                    return w
                best = max(("NS", "EW", "N", "S", "E", "W"), key=lambda p: (weight(p), p == s.target))
                normal = best if weight(best) > weight(s.target) else s.target
            chosen = normal
            if n in green:
                sides = {net.side[v.edge] for v in green[n]}
                chosen = sides.pop() if len(sides) == 1 else ("NS" if "N" in sides else "EW")
                for e in net.into[n]:  # green the others were due and did not get
                    if net.side[e] in normal and net.side[e] not in chosen:
                        st.debt[e] = min(CAPACITY, st.debt.get(e, 0.0) + min(st.count[e], SAT * STEP))
            for e in net.into[n]:
                if net.side[e] in chosen and st.debt.get(e):
                    st.debt[e] = max(0.0, st.debt[e] - SAT * STEP)
            s.ask(t, chosen)
        owed.append(sum(st.debt.values()))
    con.close()

    import xml.etree.ElementTree as ET
    lost = trip = n = arrived = 0
    for _, x in ET.iterparse(info.name):
        if x.tag == "tripinfo":
            if x.get("id").startswith("c"):
                n += 1
                lost += float(x.get("timeLoss")) + max(0.0, float(x.get("departDelay")))
                if float(x.get("arrival")) >= 0:
                    arrived += 1
                    trip += float(x.get("duration")) + float(x.get("departDelay"))
            elif float(x.get("arrival")) >= 0:
                v = x.get("id")
                done[v] = float(x.get("arrival"))
                if v in predicted:
                    stats["errors"].append((done[v] - predicted[v][0]) / max(1.0, predicted[v][1] - predicted[v][0]))
            x.clear()
    os.remove(info.name)
    ev = [dict(id=c["id"], urgency=c["urgency"], free=c["free"], allowed=c["allowed"], start=c["t"],
               time=(done[c["id"]] if c["id"] in done else horizon) - c["t"], arrived=c["id"] in done) for c in calls]
    stats["plan_ms"] = stats["plan_ms"] / max(1, stats["plans"])
    return dict(method=method.name, config=config, seed=seed, number=number, scale=scale, incident=incident, ev=ev, car_delay=lost / max(1, n), car_trip=trip / max(1, arrived),
                cars=n, arrived=arrived, queue_max=queue_max, series=series, owed=owed, **stats)


METHODS = {m.name: m for m in [
    Method("ft-ref", base="ft", evs=False),
    Method("mp-ref", evs=False),
    Method("none-ft", base="ft"),
    Method("none-mp"),
    Method("greedy-ft", base="ft", priority="greedy"),
    Method("greedy-mp", priority="greedy", dynamic=True),
    Method("urgent-mp", priority="urgent", dynamic=True),
    Method("nco", priority="nco"),
]}
NCO = METHODS["nco"]
for part, change in {"regret": dict(regret=False), "joint": dict(joint=False), "wake": dict(wake=False), "ledger": dict(ledger=0.0),
                     "hold": dict(hold=0.0), "divert": dict(divert=False), "lead": dict(lead_sec=20.0), "commit": dict(commit=False)}.items():
    METHODS["nco-" + part] = replace(NCO, name="nco-" + part, **change)

if __name__ == "__main__":
    import time
    for name in sys.argv[3:] or ["none-mp", "greedy-mp", "nco"]:
        t0 = time.time()
        r = simulate(METHODS[name], 1, int(sys.argv[1]), int(sys.argv[2]))
        e = r["ev"]
        print(f"{name:10} EV {sum(x['time'] for x in e) / max(1, len(e)):6.1f}s free {sum(x['free'] for x in e) / max(1, len(e)):5.1f} "
              f"missed {sum(x['time'] > x['allowed'] for x in e)}/{len(e)} car delay {r['car_delay']:6.1f} trip {r['car_trip']:6.1f} "
              f"arrived {r['arrived']}/{r['cars']} qmax {r['queue_max']} conflicts {r['conflicts']} adv {r['advised']}/{r['followed']} "
              f"plan {r['plan_ms']:.0f}ms  [{time.time() - t0:.0f}s]")
