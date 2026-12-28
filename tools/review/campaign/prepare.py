# SPDX-License-Identifier: GPL-3.0-or-later
"""Prepare from the 12 fixture PCBs with default project rules and locked interfaces."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import argparse
import json
import shutil
import sys
import subprocess
from haslam.stage import mechanics
from briefs import SEEDS, TESTS, freeze


def prepare(source, name):
    d = Path("data")/name
    d.mkdir(parents=True)
    human = d/"human.kicad_pcb"
    shutil.copyfile(source/(name+".kicad_pcb"), human)
    start = d/"start.kicad_pcb"
    anchors = mechanics.prepare(human,start)
    (d/"fixed.json").write_text(json.dumps(anchors))
    mechanics.reference_plane(start)


def place(pair):
    name, seed = pair
    d = Path("data")/name
    out = d/str(seed)
    out.mkdir()
    with (out/"place.log").open("w") as log:
        subprocess.run([sys.executable,"-m","haslam.cli","place",d/"start.kicad_pcb",out/"placed.kicad_pcb",
                        "--seed",str(seed),"--time","25","--workers","1","--fix-class","connectors,mounting,user",
                        "--recheck","off","--report",out/"place.json"],stdout=log,stderr=log,check=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("source", type=Path)
    args = ap.parse_args()
    for name in TESTS:
        prepare(args.source,name)
    freeze(Path.cwd())
    with ThreadPoolExecutor(4) as pool:
        list(pool.map(place,[(name,seed) for seed in SEEDS for name in sorted(TESTS)]))
