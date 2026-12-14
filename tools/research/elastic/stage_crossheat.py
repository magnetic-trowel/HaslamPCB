#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched ablation on a routed board. Retain all passive heat paths in each solve."""

from pathlib import Path
import json
import argparse
from haslam.stage.thermal import Scene, package_plan
from haslam.stage.options import operating_facts
from haslam.route.critical_recheck import fills_of
from haslam.board.kicad_file import load


def compare(path, source=None, **kwargs):
    from stage_synth import source_circuit

    b = load(str(path))
    src = source or path
    full = source_circuit(src, b) if source else b
    plan = package_plan(full, operating_facts(src))
    scene = Scene(b, fills_of(str(path)), plan, **kwargs)
    both = scene.solve()
    row = dict(
        state=both["state"],
        pitch_mm=scene.grid.pitch,
        rails=sum(r["state"] == "nominal" for r in scene.rows),
        incomplete=sum(r["state"] != "nominal" for r in scene.rows),
        missing_parts=len(scene.missing) + len(scene.unknown),
        parts=len(scene.refs),
    )
    if both["state"] != "estimated" or not scene.refs:
        return row
    ref = max(scene.refs, key=lambda r: both["packages"][r]["junction_C"])
    scene.q.fill(0.0)
    no_sheet = scene.solve()
    for i, r in enumerate(scene.refs):
        if r != ref:
            scene.p[i] = scene.s[i] = 0.0
    single = scene.solve()
    row.update(
        package_W=both["package_W"],
        copper_W=both["copper_W"],
        energy_residual_W=both["energy_residual_W"],
        peak_rise_K=both["peak_rise_K"],
        junction_C=both["junction_C"],
        same_junction_without_sheet_C=no_sheet["packages"][ref]["junction_C"],
        same_junction_alone_C=single["packages"][ref]["junction_C"],
    )
    return row


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("board", type=Path)
    ap.add_argument("--source", type=Path)
    ap.add_argument("--budget", type=int, default=14500)
    a = ap.parse_args()
    print(json.dumps(compare(a.board, a.source, budget=a.budget), allow_nan=False))
