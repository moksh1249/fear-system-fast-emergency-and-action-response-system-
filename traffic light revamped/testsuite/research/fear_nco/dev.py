"""Tuning runs on seeds 101-110, which study.py never uses.
python dev.py 1.0 nco nco:lead_sec=10 greedy-mp      (first: demand multiplier)"""
import os
import sys
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

import grid
from run import METHODS, simulate

SEEDS, NUMBERS = range(101, 106), ((4, False), (10, False), (8, True))


def parse(text):
    name, _, rest = text.partition(":")
    change = {}
    for kv in filter(None, rest.split(",")):
        k, v = kv.split("=")
        change[k] = type(getattr(METHODS[name], k))(float(v))
    return replace(METHODS[name], name=text, **change)


def table(rows, name):
    ev = [e for r in rows for e in r["ev"]]
    err = sorted(x for r in rows for x in r["errors"])
    top = [e for e in ev if e["urgency"] == 1]
    return (f"{name:34} EV/free {sum(e['time'] / e['free'] for e in ev) / len(ev):5.2f}  late {sum(e['time'] > e['allowed'] for e in ev) / len(ev):5.1%}"
            f"  late(urgent) {sum(e['time'] > e['allowed'] for e in top) / max(1, len(top)):5.1%}"
            f"  car delay {sum(r['car_delay'] for r in rows) / len(rows):6.2f}  qmax {sum(r['queue_max'] for r in rows) / len(rows):5.1f}"
            f"  real/predicted {err[len(err) // 2] if err else 0:4.2f} p90 {err[int(len(err) * .9)] if err else 0:4.2f}")


if __name__ == "__main__":
    grid.network()
    methods = [parse(a) for a in sys.argv[2:]]
    scale = float(sys.argv[1])
    if os.environ.get("SEEDS"):
        SEEDS = range(101, 101 + int(os.environ["SEEDS"]))
    with ProcessPoolExecutor(14) as pool:
        jobs = [(m, pool.submit(simulate, m, 1 + s % 4, s, n, scale=scale, incident=i)) for n, i in NUMBERS for s in SEEDS for m in methods]
        rows = {m.name: [f.result() for k, f in jobs if k is m] for m in methods}
    for m in methods:
        for n, i in NUMBERS:
            print(n, "to one place" if i else "apart       ", table([r for r in rows[m.name] if (r["number"], r["incident"]) == (n, i)], m.name))
