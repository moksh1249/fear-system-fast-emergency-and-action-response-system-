"""Finds SUMO on this computer (serve.py asks too, to know whether a test can use it)."""

import os
import shutil


def sumo_home():
    """Where SUMO is installed, or None."""
    places = [os.environ.get("SUMO_HOME"), r"C:\Program Files (x86)\SUMO", r"C:\Program Files\SUMO", "/usr/share/sumo", "/usr/local/share/sumo", "/opt/sumo"]
    for p in places:
        if p and os.path.isdir(os.path.join(p, "tools", "traci")) and binary("sumo", p):
            return p
    return None


def binary(name, home):
    """SUMO's own program `name`, from its folder or (on Linux) from PATH."""
    path = os.path.join(home, "bin", name + (".exe" if os.name == "nt" else ""))
    return path if os.path.exists(path) else shutil.which(name)
