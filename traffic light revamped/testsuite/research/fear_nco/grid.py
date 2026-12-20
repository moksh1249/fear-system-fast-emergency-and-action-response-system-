"""Builds the 5x5 test grid: the layout and demand published for EMVLight's
"Synthetic Grid 5x5" (arXiv 2206.13441: 200 m links, two lanes each way,
12 m/s for emergency vehicles, 6 m/s for others, demand in their Table 2).
What the paper does not give (turn shares, junction geometry, signal offsets)
is chosen here, so absolute times are not comparable with theirs, only the
differences between methods are."""
import os
import random
import subprocess

SUMO = os.environ.get("SUMO_HOME") or r"C:\Program Files (x86)\SUMO"
HERE = os.path.dirname(os.path.abspath(__file__))
WORK = os.path.join(HERE, "work")
N = 5
# vehicles per lane per hour outside and inside the peak, and where they go
CONFIGS = {1: (200, 240, "ns-ew"), 2: (160, 320, "ns-ew"), 3: (200, 240, "random"), 4: (160, 320, "random")}


def network():
    os.makedirs(WORK, exist_ok=True)
    net = os.path.join(WORK, "grid.net.xml")
    if not os.path.exists(net):
        subprocess.run([os.path.join(SUMO, "bin", "netgenerate"), "--grid", "--grid.number", str(N), "--grid.length", "200",
                        "--grid.attach-length", "200", "--default.lanenumber", "2", "--default.speed", "12",
                        "--default-junction-type", "traffic_light", "--no-turnarounds", "true", "-o", net],
                       check=True, capture_output=True)
    return net


def demand(net, config, seed, horizon, scale=1.0, peak=(400, 800)):
    """Poisson arrivals at every entry road; the same file for every method."""
    import sumolib
    path = os.path.join(WORK, f"d_{config}_{seed}_{scale:g}_{horizon}.rou.xml")
    if os.path.exists(path):
        return path
    g = sumolib.net.readNet(net)
    entries = [e for e in g.getEdges() if not e.getFromNode().getIncoming()[1:] and e.getToNode().getType() == "traffic_light"
               and e.getFromNode().getType() != "traffic_light"]
    exits = [e for e in g.getEdges() if e.getToNode().getType() != "traffic_light"]
    side = lambda node: "ns" if abs(node.getCoord()[1] - 600) > abs(node.getCoord()[0] - 600) else "ew"
    low, high, kind = CONFIGS[config]
    if kind == "ns-ew":
        entries = [e for e in entries if side(e.getFromNode()) == "ns"]
        exits = [e for e in exits if side(e.getToNode()) == "ew"]
    rng = random.Random(1000 * config + seed)
    rows = []
    for e in entries:
        t = 0.0
        while True:
            rate = scale * 2 * (high if peak[0] <= t < peak[1] else low) / 3600
            t += rng.expovariate(rate)
            if t >= horizon:
                break
            rows.append((t, e.getID(), rng.choice([x for x in exits if x.getToNode() is not e.getFromNode()]).getID()))
    rows.sort()
    with open(path + f".{os.getpid()}", "w") as f:
        f.write('<routes>\n<vType id="car" maxSpeed="6" speedDev="0.1"/>\n'
                '<vType id="ev" vClass="emergency" maxSpeed="12" speedFactor="1" speedDev="0" accel="3" '
                'lcStrategic="0.5" lcSpeedGain="10" minGap="1.5"/>\n')
        for k, (t, a, b) in enumerate(rows):
            f.write(f'<trip id="c{k}" type="car" depart="{t:.1f}" from="{a}" to="{b}" departLane="best" departSpeed="max"/>\n')
        f.write("</routes>\n")
    try:
        os.replace(path + f".{os.getpid()}", path)
    except PermissionError:  # another process has just made the same file
        os.remove(path + f".{os.getpid()}")
    return path
