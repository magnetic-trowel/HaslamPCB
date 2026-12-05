# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Load every built input with haslam.elastic.io and check its geometry.

    PYTHONPATH=haslam/src python tools/research/elastic/check_inputs.py [INPUTS_DIR] [--info]

For each <slug>/<slug>.kicad_pcb: load time, bodies, pads, nets, and the largest distance between a pad's
position from Body.to_board (with the body at the footprint's file pose) and the board model's absolute
pad position (should be ~1e-12 mm). --info also prints io.summary.
"""
import os
import sys
import time
from pathlib import Path

from haslam.board import kicad_file
from haslam.elastic import io


def check(path):
    t = time.time()
    d = io.load(path)
    dt = time.time() - t
    b = kicad_file.load(str(path))
    worst, n = 0.0, 0
    for fp in b.footprints:
        body = next((x for x in d.bodies if fp.ref in x.refs), None)
        if body is None:
            continue
        body.x, body.y, body.theta, body.side = fp.x, fp.y, fp.rot, fp.side
        for p in fp.pads:
            (x, y), = body.to_board([(p.lx, p.ly)])
            worst = max(worst, abs(x - p.x), abs(y - p.y))
            n += 1
    return d, dict(load_s=round(dt, 2), bodies=len(d.bodies), pads=n, nets=len(d.nets),
                   back=sum(f.side == "B" for f in b.footprints), worst_mm=worst, notes=len(d.notes))


def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    root = Path(args[0] if args else os.environ.get("ELASTIC_INPUTS", f"/var/tmp/{os.environ.get('USER')}/elastic/inputs"))
    for pcb in sorted(root.glob("*/*.kicad_pcb")):
        if pcb.stem != pcb.parent.name:
            continue
        try:
            d, r = check(pcb)
        except Exception as e:      # noqa: BLE001 - report and go on
            print(f"{pcb.parent.name}: FAILED {type(e).__name__}: {e}")
            continue
        print(f"{pcb.parent.name}: " + ", ".join(f"{k} {v:.1e}" if k == "worst_mm" else f"{k} {v}" for k, v in r.items()))
        if "--info" in sys.argv:
            print(io.summary(d) + "\n")


if __name__ == "__main__":
    main()
