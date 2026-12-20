"""
How sure the differences between the signal modes are, within one test run.

Every mode drives the same trips and answers the same emergency calls, so they
are compared pair by pair:

  ordinary trips   only those that arrived in both modes. Trips close together in
                   time share the same jams, so they are not independent: the
                   average difference is taken per half hour of departure, each
                   counting by its number of trips, and the half hours are
                   what is compared.
  emergency calls  call by call. A call not yet answered at the end counts as
                   waiting until then, so leaving one unanswered never helps.

The interval is the 95% bootstrap interval of the average difference. p is the
chance of a difference at least this big if the two modes were really the same
(sign-flip test). Fixed seeds, so redoing the analysis gives the same numbers.
"""

import math
import random
from array import array

BLOCK_SEC = 1800
FIELDS = ("trip", "crawl", "stopped", "red", "dist")
MEASURES = [  # key, name, unit, which way is better
    ("tripMin", "Trip time", "min", "low"),
    ("congestionMin", "Congestion time", "min", "low"),
    ("stoppedMin", "Time standing still", "min", "low"),
    ("redWaitMin", "Red-light wait", "min", "low"),
    ("speedKmh", "Speed", "km/h", "high"),
]


class Trips:
    """What each ordinary trip of one mode took; trips are numbered from 1."""

    def __init__(self, rows):
        self.size = max((r["id"] for r in rows), default=0) + 1
        self.due = array("f", bytes(4 * self.size))
        self.v = array("f", [math.nan]) * (self.size * len(FIELDS))
        for r in rows:
            if r["purpose"] != "emergency" and r["status"] == "done":
                k = r["id"] * len(FIELDS)
                self.due[r["id"]] = r["due"]
                self.v[k:k + len(FIELDS)] = array("f", (r["arrive"] - r["depart"], r["crawl"], r["stopped"], r["red"], r["dist"]))

    def arrived(self, i):
        return i < self.size and self.v[i * len(FIELDS)] == self.v[i * len(FIELDS)]  # not NaN


def calls(rows, sim_seconds):
    """{call: minutes until the emergency vehicle arrived}"""
    return {r["id"]: (r["response"] if r["response"] >= 0 else max(0.0, sim_seconds - r["due"])) / 60
            for r in rows if r["purpose"] == "emergency" and r["due"] < sim_seconds}


def averages(sums):
    n, trip, crawl, stopped, red, dist = sums
    return {"tripMin": trip / n / 60, "congestionMin": crawl / n / 60, "stoppedMin": stopped / n / 60, "redWaitMin": red / n / 60,
            "speedKmh": dist / max(1.0, trip) * 3.6}


def verdict(diffs, times=10000):
    """(average, low, high, p) of paired differences; p and the interval need at least 5."""
    n = len(diffs)
    if not n:
        return None
    m = sum(diffs) / n
    if n < 5:
        return {"mean": m, "low": None, "high": None, "p": None, "pairs": n}
    times = max(2000, min(times, 3_000_000 // n))
    rng = random.Random(1)
    boot = sorted(sum(rng.choices(diffs, k=n)) / n for _ in range(times))
    total = abs(sum(diffs))
    # A random half of the differences change sign: sum - 2 x (those that do).
    whole, hits = sum(diffs), 0
    for _ in range(times):
        bits = rng.getrandbits(n)
        flipped = sum(d for k, d in enumerate(diffs) if bits >> k & 1)
        hits += abs(whole - 2 * flipped) >= total - 1e-9
    return {"mean": m, "low": boot[int(0.025 * times)], "high": boot[int(0.975 * times)], "p": (hits + 1) / (times + 1), "pairs": n}


def tidy(v):
    return v and {k: x if k == "pairs" or x is None else round(x, 4) for k, x in v.items()}


def pairs_of(modes):
    """Every mode against the first one, and FEAR-NCO against the best it has to beat."""
    out = [(m, modes[0]) for m in modes[1:]]
    if "nco" in modes and "density" in modes[1:]:
        out.append(("nco", "density"))
    return out


def compare(trips, called, modes):
    """trips: {mode: Trips}, called: {mode: calls()}. The "significance" part of results.json."""
    k = len(FIELDS)
    size = min(trips[m].size for m in modes) if modes else 0
    common = [i for i in range(size) if all(trips[m].arrived(i) for m in modes)]
    same = {}
    if common:
        for m in modes:
            v = trips[m].v
            same[m] = {a: round(b, 3) for a, b in averages([len(common)] + [sum(v[i * k + f] for i in common) for f in range(k)]).items()}

    out = []
    for m, base in pairs_of(modes):
        a, b = trips[m], trips[base]
        blocks = {}
        for i in range(min(a.size, b.size)):
            if a.arrived(i) and b.arrived(i):
                s = blocks.setdefault(int(a.due[i] // BLOCK_SEC), ([0.0] * (k + 1), [0.0] * (k + 1)))
                for sums, v in zip(s, (a.v, b.v)):
                    sums[0] += 1
                    for f in range(k):
                        sums[f + 1] += v[i * k + f]
        means = [(x[0], averages(x), averages(y)) for _, (x, y) in sorted(blocks.items()) if x[0] >= 5]
        usual = sum(n for n, _, _ in means) / max(1, len(means))
        out.append({"mode": m, "against": base, "trips": int(sum(x[0] for x, _ in blocks.values())),
                    "measures": {key: tidy(verdict([(x[key] - y[key]) * n / usual for n, x, y in means])) for key, *_ in MEASURES},
                    "emergency": tidy(verdict([called[m][c] - called[base][c] for c in sorted(called[m]) if c in called[base]]))})
    return {"sameTrips": {"trips": len(common), "modes": same}, "comparisons": out,
            "measures": [{"key": a, "label": b, "unit": c, "better": d} for a, b, c, d in MEASURES],
            "calls": {m: {str(i): round(x, 2) for i, x in called[m].items()} for m in modes}}


def pool_calls(days, modes):
    """Emergency calls of several days together: [(mode, against, verdict)]. days: their "significance" parts."""
    out = []
    for m, base in pairs_of(modes):
        diffs = [s["calls"][m][c] - s["calls"][base][c] for s in days if m in s["calls"] and base in s["calls"]
                 for c in s["calls"][m] if c in s["calls"][base]]
        if diffs:
            out.append({"mode": m, "against": base, **tidy(verdict(diffs))})
    return out
