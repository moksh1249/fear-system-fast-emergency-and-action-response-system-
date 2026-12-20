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
                   Whether it missed its target is left open if the target had
                   not passed by then.

The interval is the 95% bootstrap interval of the average difference. p is the
chance of a difference at least this big if the two modes were really the same
(sign-flip test). Two modes are compared on a dozen measures, and one of those
would look significant by luck now and then, so `sure` is p corrected for that
(Holm's method over the measures of one pair of modes). Fixed seeds, so redoing
the analysis gives the same numbers.
"""

import math
import random
from array import array

BLOCK_SEC = 1800
FIELDS = ("trip", "crawl", "stopped", "red", "dist", "free")
TARGET_MIN = {1: 8, 2: 12, 3: 16}  # response targets by urgency, as in the FEAR-NCO study (arXiv 2109.03210) and nco.hpp; a third of it on the 5x5 grid
MEASURES = [  # key, name, unit, which way is better
    ("tripMin", "Trip time", "min", "low"),
    ("congestionMin", "Congestion time", "min", "low"),
    ("stoppedMin", "Time standing still", "min", "low"),
    ("redWaitMin", "Red-light wait", "min", "low"),
    ("speedKmh", "Speed", "km/h", "high"),
    ("travelTimeIndex", "Travel time index", "", "low"),
]
CALL_MEASURES = [
    ("response", "Emergency response", "min", "low"),
    ("missed", "Emergencies past their target", "% points", "low"),
    ("missedTop", "The most urgent past their target", "% points", "low"),
    ("over", "Time past the target, per call", "min", "low"),
    ("ratio", "Response against an empty road", "times", "low"),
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
                self.v[k:k + len(FIELDS)] = array("f", (r["arrive"] - r["depart"], r["crawl"], r["stopped"], r["red"], r["dist"], r["free"]))

    def arrived(self, i):
        return i < self.size and self.v[i * len(FIELDS)] == self.v[i * len(FIELDS)]  # not NaN


def calls(rows, sim_seconds, free_known=True):
    """{call: (minutes until the emergency vehicle arrived, whether it did, urgency or 0, minutes on empty roads or None)}"""
    return {r["id"]: ((r["response"] if r["response"] >= 0 else max(0.0, sim_seconds - r["due"])) / 60, r["response"] >= 0, r["urgency"],
                      r["free"] / 60 if free_known and r["free"] > 0 else None)
            for r in rows if r["purpose"] == "emergency" and r["due"] < sim_seconds}


def call_measures(called, modes, target_scale=1.0):
    """{mode: {measure: {call: value}}}. A call's time on empty roads is that of
    the quickest of the ways the modes chose, so it is the same for all of them.
    `ratio` is divided by the average of those times and not call by call, or a
    call around the corner would count for more than one across town."""
    free = {c: min(f) for c in called[modes[0]] for f in [[called[m][c][3] for m in modes if c in called[m] and called[m][c][3]]] if f}
    usual = sum(free.values()) / len(free) if free else None
    out = {}
    for m in modes:
        got = {k: {} for k, *_ in CALL_MEASURES}
        for c, (took, reached, urgency, _) in called[m].items():
            got["response"][c] = took
            if c in free:
                got["ratio"][c] = took / usual
            target = TARGET_MIN.get(urgency, math.inf) * target_scale
            if target == math.inf or (not reached and took <= target):
                continue
            got["missed"][c] = 100.0 * (took > target)
            got["over"][c] = max(0.0, took - target)
            if urgency == 1:
                got["missedTop"][c] = 100.0 * (took > target)
        out[m] = got
    return out


def averages(sums):
    n, trip, crawl, stopped, red, dist, free = sums
    return {"tripMin": trip / n / 60, "congestionMin": crawl / n / 60, "stoppedMin": stopped / n / 60, "redWaitMin": red / n / 60,
            "speedKmh": dist / max(1.0, trip) * 3.6, "travelTimeIndex": trip / max(1.0, free)}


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


def interval(values, share=False, times=4000):
    """Average and its 95% range: by bootstrap as in the study, and for shares
    (every value 0 or 100) by Wilson's method, as none late in 70 calls does not
    mean that none ever would be."""
    n = len(values)
    if not n:
        return None
    m = sum(values) / n
    if n < 5:
        return {"mean": round(m, 4), "low": None, "high": None, "of": n}
    if share:
        p, z = m / 100, 1.96
        mid, half = (p + z * z / (2 * n)) / (1 + z * z / n), z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / (1 + z * z / n)
        return {"mean": round(m, 4), "low": round(100 * max(0.0, mid - half), 4), "high": round(100 * min(1.0, mid + half), 4), "of": n}
    if min(values) == max(values):
        return {"mean": round(m, 4), "low": None, "high": None, "of": n}
    rng = random.Random(1)
    boot = sorted(sum(rng.choices(values, k=n)) / n for _ in range(times))
    return {"mean": round(m, 4), "low": round(boot[int(0.025 * times)], 4), "high": round(boot[int(0.975 * times)], 4), "of": n}


def correct(verdicts):
    """Adds `sure`: p after Holm's correction for having made this many comparisons."""
    tested = sorted((v for v in verdicts if v and v["p"] is not None), key=lambda v: v["p"])
    same = [v for v in tested if v["low"] == v["high"] == 0]  # no call or half hour differed: nothing luck could have shown
    tested = [v for v in tested if v not in same]
    for v in same:
        v["sure"] = 1.0
    so_far = 0.0
    for k, v in enumerate(tested):
        so_far = max(so_far, min(1.0, v["p"] * (len(tested) - k)))
        v["sure"] = round(so_far, 4)


def tidy(v):
    return v and {k: x if k == "pairs" or x is None else round(x, 4) for k, x in v.items()}


def pairs_of(modes):
    """Every mode against the first one, and FEAR-NCO against the others it has to beat."""
    out = [(m, modes[0]) for m in modes[1:]]
    for ours, usual in (("nco", ("emergency", "density")), ("planner", ("emergency", "density", "nco"))):
        if ours in modes[1:]:
            out += [(ours, m) for m in modes[1:] if m in usual]
    return out


def compare(trips, called, modes, target_scale=1.0):
    """trips: {mode: Trips}, called: {mode: calls()}. The "significance" part of results.json."""
    k = len(FIELDS)
    size = min(trips[m].size for m in modes) if modes else 0
    common = [i for i in range(size) if all(trips[m].arrived(i) for m in modes)]
    same = {}
    if common:
        for m in modes:
            v = trips[m].v
            same[m] = {a: round(b, 3) for a, b in averages([len(common)] + [sum(v[i * k + f] for i in common) for f in range(k)]).items()}

    out, by_call = [], call_measures(called, modes, target_scale) if modes else {}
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
        measures = {key: tidy(verdict([(x[key] - y[key]) * n / usual for n, x, y in means])) for key, *_ in MEASURES}
        emergencies = {}
        for key, *_ in CALL_MEASURES:
            if key == "ratio":
                continue  # the response time on another scale: the same test again
            x, y = by_call[m][key], by_call[base][key]
            emergencies[key] = tidy(verdict([x[c] - y[c] for c in sorted(x) if c in y]))
        correct([*measures.values(), *emergencies.values()])
        out.append({"mode": m, "against": base, "trips": int(sum(x[0] for x, _ in blocks.values())),
                    "measures": measures, "emergencies": emergencies, "emergency": emergencies["response"]})
    return {"sameTrips": {"trips": len(common), "modes": same}, "comparisons": out,
            "measures": [{"key": a, "label": b, "unit": c, "better": d} for a, b, c, d in MEASURES],
            "callMeasures": [{"key": a, "label": b, "unit": c, "better": d} for a, b, c, d in CALL_MEASURES],
            "perMode": {m: {key: interval([by_call[m][key][c] for c in sorted(by_call[m][key])], key.startswith("missed")) for key, *_ in CALL_MEASURES} for m in modes},
            "calls": {m: {str(i): round(x[0], 2) for i, x in called[m].items()} for m in modes},
            # past its target: 1, in time: 0
            "missed": {m: {str(i): int(x > 0) for i, x in by_call[m]["missed"].items()} for m in modes}}


def pool_calls(days, modes):
    """Emergency calls of several days together: [(mode, against, verdict)], with the
    verdict on the share past their target under "missed". days: their "significance" parts."""
    def pooled(part, m, base):
        return [s[part][m][c] - s[part][base][c] for s in days if part in s and m in s[part] and base in s[part]
                for c in s[part][m] if c in s[part][base]]

    out = []
    for m, base in pairs_of(modes):
        diffs = pooled("calls", m, base)
        if diffs:
            missed = tidy(verdict([100.0 * x for x in pooled("missed", m, base)]))
            row = {"mode": m, "against": base, **tidy(verdict(diffs)), "missed": missed}
            correct([row, missed])
            out.append(row)
    return out
