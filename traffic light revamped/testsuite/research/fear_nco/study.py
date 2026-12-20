"""The comparison reported in README.md, on seeds no tuning run has used.

    python study.py run main        every method, normal and heavy traffic
    python study.py run parts       FEAR-NCO with one part switched off at a time
    python study.py run comply      how many drivers follow the advice
    python study.py run simple      the nearest-first and urgent-first rules with 1 and 3 junctions of lead
    python study.py report          tables from what has been run

Results are appended to results/<part>.jsonl, and a stopped run carries on."""
import json
import math
import os
import random
import sys
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import replace

import grid
from run import METHODS, STEP, simulate

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, "results")
SEEDS = range(1, 21)
CASES = {"one": (1, False), "ten": (10, False), "incident": (8, True)}
MAIN = ["none-ft", "greedy-ft", "none-mp", "greedy-mp", "urgent-mp", "nco"]
PARTS = ["nco"] + [m for m in METHODS if m.startswith("nco-")]
for rule in ("greedy", "urgent"):  # the main comparison uses a lead of 2
    for k in (1, 3):
        METHODS[f"{rule}-mp-{k}"] = replace(METHODS[f"{rule}-mp"], name=f"{rule}-mp-{k}", lead=k)
SHARES = (0.0, 0.25, 0.5, 0.75, 1.0)


def jobs(part):
    if part == "main":
        for scale in (1.0, 1.4):
            for s in SEEDS:
                for m in ("ft-ref", "mp-ref"):
                    yield m, s, 0, False, scale, None
                for number, incident in CASES.values():
                    for m in MAIN:
                        yield m, s, number, incident, scale, None
    elif part == "parts":
        for s in SEEDS:
            for m in PARTS:
                yield m, s, 10, False, 1.4, None
    elif part == "simple":
        for scale in (1.0, 1.4):
            for s in SEEDS:
                for m in ("greedy-mp-1", "greedy-mp-3", "urgent-mp-1", "urgent-mp-3"):
                    yield m, s, 10, False, scale, None
    elif part == "comply":
        for s in SEEDS:
            for p in SHARES:
                yield "nco", s, 10, False, 1.4, p


def one(job):
    m, s, number, incident, scale, p = job
    r = simulate(METHODS[m], 1 + s % 4, s, number, scale=scale, comply=p, incident=incident)
    r["key"] = list(job)
    return r


def run(part):
    os.makedirs(OUT, exist_ok=True)
    path = os.path.join(OUT, part + ".jsonl")
    have = {json.dumps(r["key"]) for r in load(part)}
    todo = [j for j in jobs(part) if json.dumps(list(j)) not in have]
    print(len(todo), "runs to do", flush=True)
    grid.network()
    with ProcessPoolExecutor(14) as pool, open(path, "a") as f:
        for k, done in enumerate(as_completed([pool.submit(one, j) for j in todo]), 1):
            f.write(json.dumps(done.result()) + "\n")
            f.flush()
            if k % 50 == 0:
                print(k, flush=True)


def load(part):
    path = os.path.join(OUT, part + ".jsonl")
    return [json.loads(x) for x in open(path)] if os.path.exists(path) else []


# ---- measures ----

def recovery(r, ref):
    """Seconds from the last EV's arrival until the number of waiting cars is
    back to what it is in the same run without emergencies (within 10 %, for a
    minute), and the extra waiting in between in vehicle-hours."""
    end = max(e["start"] + e["time"] for e in r["ev"])
    start = min(e["start"] for e in r["ev"])
    a, b = r["series"], ref["series"]
    smooth = lambda x, i: sum(x[max(0, i - 5):i + 6]) / len(x[max(0, i - 5):i + 6])
    first, n = int(end // STEP), len(a)
    back = n
    for i in range(first, n):
        if all(smooth(a, j) <= 1.1 * smooth(b, j) + 5 for j in range(i, min(n, i + 12))):
            back = i
            break
    area = sum(a[i] - b[i] for i in range(int(start // STEP), n)) * STEP / 3600
    return dict(recovery=(back - first) * STEP, never=back >= n, area=area)


def measures(r, ref):
    ev = r["ev"]
    top = [e for e in ev if e["urgency"] == 1]
    out = dict(time=sum(e["time"] for e in ev) / len(ev), ratio=sum(e["time"] / e["free"] for e in ev) / len(ev),
               late=100 * sum(e["time"] > e["allowed"] for e in ev) / len(ev),
               over=sum(max(0.0, e["time"] - e["allowed"]) for e in ev) / len(ev),
               queue=r["queue_max"], plan_ms=r["plan_ms"], worst=max(e["time"] / e["allowed"] for e in ev))
    if top:
        out["late_top"] = 100 * sum(e["time"] > e["allowed"] for e in top) / len(top)
    if ref:
        out["extra"] = r["car_delay"] - ref["car_delay"]
        out.update(recovery(r, ref))
    return out


def interval(x, seed=1):
    """Mean and 95 % bootstrap interval over seeds."""
    rng = random.Random(seed)
    n = len(x)
    means = sorted(sum(rng.choices(x, k=n)) / n for _ in range(4000))
    return sum(x) / n, means[100], means[3899]


def sign_flip(d, seed=1):
    """Two-sided paired randomisation test."""
    rng = random.Random(seed)
    if not any(d):
        return 1.0
    real = abs(sum(d))
    return (1 + sum(abs(sum(x if rng.random() < 0.5 else -x for x in d)) >= real - 1e-9 for _ in range(10000))) / 10001


def report():
    rows = load("main")
    by = {tuple(r["key"][:5]): r for r in rows}
    lines = []

    def emit(x=""):
        print(x)
        lines.append(x)

    def ref(m, s, scale):
        return by.get(("ft-ref" if m.endswith("ft") else "mp-ref", s, 0, False, scale))

    show = [("ratio", "time / free time", 2), ("late", "late %", 1), ("late_top", "late % (most urgent)", 1), ("over", "s over deadline", 1),
            ("extra", "extra delay per car, s", 2), ("queue", "longest queue", 1), ("recovery", "recovery, s", 0), ("area", "extra waiting, veh-h", 2)]
    for scale in (1.0, 1.4):
        for case, (number, incident) in CASES.items():
            seeds = [s for s in SEEDS if all((m, s, number, incident, scale) in by and ref(m, s, scale) for m in MAIN)]
            if not seeds:
                continue
            emit(f"\n### Traffic x{scale}, {case} ({number} EV{'s to one place' if incident else 's' if number > 1 else ''}), {len(seeds)} seeds\n")
            emit("| method | " + " | ".join(t for _, t, _ in show) + " |")
            emit("|---" * (len(show) + 1) + "|")
            got = {m: {s: measures(by[m, s, number, incident, scale], ref(m, s, scale)) for s in seeds} for m in MAIN}
            for m in MAIN:
                cells = []
                for k, _, d in show:
                    x = [v[k] for v in got[m].values() if k in v]
                    if not x:
                        cells.append("-")
                        continue
                    a, lo, hi = interval(x)
                    cells.append(f"{a:.{d}f} [{lo:.{d}f}, {hi:.{d}f}]")
                emit(f"| {m} | " + " | ".join(cells) + " |")
            for other in ("greedy-mp", "urgent-mp"):
                t = []
                for k, name, d in show:
                    both = [s for s in seeds if k in got["nco"][s] and k in got[other][s]]
                    x = [got["nco"][s][k] - got[other][s][k] for s in both]
                    if x:
                        a, lo, hi = interval(x)
                        t.append(f"{name} {a:+.{d}f} [{lo:+.{d}f}, {hi:+.{d}f}] p={sign_flip(x):.3f}")
                emit(f"\nnco minus {other}: " + "; ".join(t))
    errors = [x for r in rows if r["method"] == "nco" for x in r["errors"]]
    if errors:
        errors.sort()
        n = len(errors)
        emit(f"\nFirst arrival prediction of nco, {n} EVs: median real/predicted {errors[n // 2]:.2f}, 90 % below {errors[int(.9 * n)]:.2f}; "
             f"planning {sum(r['plan_ms'] for r in rows if r['method'] == 'nco' and r['number'] == 10) / max(1, sum(r['method'] == 'nco' and r['number'] == 10 for r in rows)):.0f} ms per decision with ten EVs")
    simple = load("simple")
    for scale in (1.0, 1.4):
        got = {}
        for r in simple + [r for r in rows if r["method"] in ("greedy-mp", "urgent-mp", "nco") and r["number"] == 10]:
            if r["scale"] == scale and ref("mp", r["seed"], scale):
                got.setdefault(r["method"], {})[r["seed"]] = measures(r, ref("mp", r["seed"], scale))
        if not simple or "nco" not in got:
            continue
        emit(f"\n### How far ahead the simple rules turn lights green: 10 EVs, traffic x{scale}\n")
        emit("| method | junctions ahead | " + " | ".join(t for _, t, _ in show) + " | nco late % minus this | nco extra delay minus this |")
        emit("|---" * (len(show) + 4) + "|")
        for m in sorted(got):
            cells = []
            for k, _, d in show:
                a, lo, hi = interval([v[k] for v in got[m].values() if k in v])
                cells.append(f"{a:.{d}f} [{lo:.{d}f}, {hi:.{d}f}]")
            for k in ("late", "extra"):
                x = [got["nco"][s][k] - v[k] for s, v in got[m].items() if s in got["nco"]]
                a, lo, hi = interval(x)
                cells.append("" if m == "nco" else f"{a:+.1f} [{lo:+.1f}, {hi:+.1f}] p={sign_flip(x):.3f}")
            emit(f"| {m} | {METHODS[m].lead if m != 'nco' else 'chosen'} | " + " | ".join(cells) + " |")
    for part, label in (("parts", lambda r: r["method"]), ("comply", lambda r: f"{r['key'][5]:.0%} follow")):
        data = load(part)
        if not data:
            continue
        groups = {}
        for r in data:
            groups.setdefault(label(r), {})[r["seed"]] = r
        base = groups["nco"] if part == "parts" else groups["50% follow"]
        emit(f"\n### {part}: 10 EVs, traffic x1.4\n")
        emit("| variant | " + " | ".join(t for _, t, _ in show) + " | p (late) | p (extra delay) |")
        emit("|---" * (len(show) + 3) + "|")
        for name, rs in groups.items():
            ms = {s: measures(r, by.get(("mp-ref", s, 0, False, 1.4))) for s, r in rs.items()}
            mb = {s: measures(base[s], by.get(("mp-ref", s, 0, False, 1.4))) for s in rs if s in base}
            cells = []
            for k, _, d in show:
                x = [v[k] for v in ms.values() if k in v]
                a, lo, hi = interval(x) if x else (math.nan,) * 3
                cells.append(f"{a:.{d}f} [{lo:.{d}f}, {hi:.{d}f}]")
            ps = [sign_flip([ms[s][k] - mb[s][k] for s in mb if k in ms[s] and k in mb[s]]) for k in ("late", "extra")]
            emit(f"| {name} | " + " | ".join(cells) + f" | {ps[0]:.3f} | {ps[1]:.3f} |")
    with open(os.path.join(OUT, "tables.md"), "w", encoding="utf8") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    if sys.argv[1] == "run":
        run(sys.argv[2])
    else:
        report()
