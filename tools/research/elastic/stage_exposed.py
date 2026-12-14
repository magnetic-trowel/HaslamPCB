# SPDX-License-Identifier: GPL-3.0-or-later
"""Inspect a source pad and measure the marginal thermal path of its existing vias.
Only thermal barrel conductance changes. No altered layout is written or proposed.
"""

import argparse
import json
import math
from pathlib import Path
from haslam.stage import exposed, thermal
from haslam.stage.options import operating_facts
from haslam.board.kicad_file import load
from haslam.route.critical_recheck import fills_of


def measure(path, source, ref, pad, budget):
    board = load(str(path))
    fills = fills_of(str(path))
    plan = thermal.package_plan(board, operating_facts(source or path))
    entries = [d for d in exposed.stage_evidence(board, plan["cells"], fills, {ref}) if d["pad"] == pad]
    holes = {(h["x"], h["y"]) for row in entries for h in row["holes"]}
    if not holes:
        raise ValueError("no source holes at this pad")
    scene = thermal.Scene(board, fills, plan, budget=budget, pitch=0.15)
    m = scene.grid
    cx, cy = [sum(a) / len(holes) for a in zip(*holes)]
    order = sorted(holes, key=lambda p: (math.dist(p, (cx, cy)), p))
    vias = list(m.vias)
    sweep = []
    for k in range(len(order) + 1):
        disabled = set(order[k:])
        m.vias = [v for v in vias if (v.x, v.y) not in disabled]
        r = scene.solve()
        sweep.append(
            dict(
                enabled=k,
                state=r["state"],
                junction_C=r.get("packages", {}).get(ref, {}).get("junction_C"),
                board_rise_K=r.get("peak_rise_K"),
            )
        )
    return dict(
        pad=entries,
        model="thermal_links_only",
        pitch_mm=m.pitch,
        dc_rails=sum(r["state"] == "nominal" for r in scene.rows),
        sweep=sweep,
    )


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("board", type=Path)
    p.add_argument("ref")
    p.add_argument("pad")
    p.add_argument("--source", type=Path)
    p.add_argument("--budget", type=int, default=58000)
    a = p.parse_args()
    print(json.dumps(measure(a.board, a.source, a.ref, a.pad, a.budget), allow_nan=False))
