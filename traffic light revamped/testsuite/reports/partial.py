"""
Makes the report files of simulations that did not reach the end of the day
comparable: a test run that was stopped, or cut off by a crash or a power cut.

Every signal mode runs at its own pace, so when a run ends early each has come
to a different time. Comparing them is only fair over the time all of them
covered, so cut() takes a mode's report back to that moment, as if the day had
ended there:

  trips.csv       trips that arrived later are still on the road, and trips
                  that left later never left. The time a trip spent crawling or
                  stopped is only known for the whole trip, so a trip cut short
                  gets the share that fits the part of it that counts.
  timeseries.csv  ends there
  heat.bin        ends there; the last quarter of an hour is shared out evenly
  summary.json    says so

A simulation that was killed leaves its last checkpoint behind, at most a few
minutes old: the trips under way are then in open-trips.csv.
"""

import csv
import gzip
import json
import math
import os
import shutil
import sys
from array import array

LEAST_SEC = 300  # less than this of a day says nothing
PARTS = ("trips.csv", "trips.csv.gz", "open-trips.csv", "timeseries.csv", "heat.bin", "summary.json")


def read_summary(mode_dir):
    try:
        with open(os.path.join(mode_dir, "summary.json"), encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return None


def reached(mode_dir):
    """The simulated second the report goes up to; None without a report."""
    summary = read_summary(mode_dir)
    return summary and float(summary["simSeconds"])


def common_end(mode_dirs):
    """The last whole minute every one of the reports covers; None if that is too little to tell anything."""
    ends = [reached(d) for d in mode_dirs]
    if not ends or None in ends:
        return None
    end = (min(ends) + 0.01) // 60 * 60
    return end if end >= LEAST_SEC else None


def copy(day_dir, modes, to):
    for m in modes:
        os.makedirs(os.path.join(to, m), exist_ok=True)
        for name in PARTS:
            if os.path.exists(os.path.join(day_dir, m, name)):
                shutil.copyfile(os.path.join(day_dir, m, name), os.path.join(to, m, name))


def trip_rows(mode_dir):
    """Header, then every trip: the finished ones, then those under way at the last checkpoint."""
    seen = set()
    for k, name in enumerate(("trips.csv", "trips.csv.gz", "open-trips.csv")):
        path = os.path.join(mode_dir, name)
        if not os.path.exists(path) or (k == 1 and seen):
            continue
        with (gzip.open if name.endswith(".gz") else open)(path, "rt", encoding="utf-8", newline="") as f:
            rows = csv.reader(f)
            header = next(rows, None)
            if header and not seen:
                yield header
                seen.add("")
            for row in rows:
                if len(row) == 16 and row[0] not in seen:  # (the last line of a killed run can be cut off)
                    seen.add(row[0])
                    yield row


def cut(mode_dir, until):
    summary = read_summary(mode_dir)
    end = float(summary["simSeconds"])
    path = lambda name: os.path.join(mode_dir, name)
    if end <= until and not summary.get("checkpoint"):
        return

    counts = {"done": 0, "unfinished": 0, "notStarted": 0, "noRoute": 0}
    with open(path("trips.tmp"), "w", encoding="utf-8", newline="") as f:
        rows = trip_rows(mode_dir)
        out = csv.writer(f, lineterminator="\n")
        out.writerow(next(rows))
        for row in rows:
            due, left, arrived, status = float(row[4]), float(row[5]), float(row[6]), row[7]
            if due >= until:
                continue
            if left >= until:
                row[5:15] = ["-1.0", "-1.0", "notStarted", "0", "0.0", "0.0", "0.0", "0.0", "0", "-1.0"]
            elif status == "unfinished" or (status == "done" and arrived > until):
                whole = (arrived if status == "done" else end) - left
                share = min(1.0, (until - left) / whole) if whole > 0 else 1.0
                row[6:8] = ["-1.0", "unfinished"]
                for k in (8, 10, 11, 12):  # metres, and seconds crawling, stopped and at red lights
                    row[k] = f"{float(row[k]) * share:.1f}"
                row[13] = str(round(int(row[13]) * share))
                if float(row[14]) >= 0 and due + float(row[14]) > until:
                    row[14] = "-1.0"
            counts[row[7]] = counts.get(row[7], 0) + 1
            out.writerow(row)

    with open(path("timeseries.csv"), encoding="utf-8") as f:
        lines = f.read().splitlines()
    with open(path("timeseries.tmp"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines[:1] + [x for x in lines[1:] if x.count(",") == 7 and float(x.split(",")[0]) <= until]) + "\n")

    bins, width, h = summary["bins"], summary["binSec"], summary["heat"]
    keep = min(bins, math.ceil(until / width))
    last = (keep - 1) * width  # what is left of the last part-filled quarter of an hour
    share = min(1.0, (until - last) / max(1.0, min(end, last + width) - last))
    heat = array("f")
    with open(path("heat.bin"), "rb") as f:
        heat.frombytes(f.read())
    if sys.byteorder != "little":
        heat.byteswap()
    short, at = array("f"), 0
    for places, values in ((len(h["ways"]), 2), (len(h["junctions"]), 1), (len(h["junctions"]), 1)):
        for _ in range(places):
            row = heat[at:at + keep * values]
            for k in range((keep - 1) * values, keep * values):
                row[k] *= share
            short.extend(row)
            at += bins * values
    if sys.byteorder != "little":
        short.byteswap()
    with open(path("heat.tmp"), "wb") as f:
        f.write(short.tobytes())

    summary.pop("checkpoint", None)
    summary.update(simSeconds=until, bins=keep, completed=counts["done"], **{k: counts[k] for k in ("unfinished", "notStarted", "noRoute")})
    with open(path("summary.tmp"), "w", encoding="utf-8") as f:
        json.dump(summary, f, separators=(",", ":"))
    for name in ("trips.csv", "timeseries.csv", "heat.bin", "summary.json"):
        os.replace(path(os.path.splitext(name)[0] + ".tmp"), path(name))
    for name in ("trips.csv.gz", "open-trips.csv"):
        if os.path.exists(path(name)):
            os.remove(path(name))
