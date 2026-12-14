# SPDX-License-Identifier: GPL-3.0-or-later
"""Diagnostic for stage_pair_bench fixtures. No assembly acceptance."""

import argparse
import json
from pathlib import Path

import numpy as np
from haslam.board.kicad_file import load
from haslam.route.critical_recheck import fills_of, pad_poly
from haslam.stage.contact_sheet import ContactSheet
from shapely.ops import unary_union


def measure(folder, pitches, resistances, inset):
    meta = json.loads((folder / "metrics.json").read_text())
    if meta.get("failure") or meta["errors"] or meta["unconnected"] or inset < 0:
        raise ValueError("bad fixture")
    path = folder / "trial.kicad_pcb"
    b = load(str(path))
    fills = fills_of(str(path))
    if (
        b.vias
        or b.tracks
        or len(meta["terminals"]) != 2
        or any(len(v) != 3 for v in meta["terminals"].values())
        or any(
            layer != "F.Cu" and polys
            for layers in fills.values()
            for layer, polys in layers.items()
        )
    ):
        raise ValueError("expected zone-only fixture")
    for net, loads in meta["terminals"].items():
        pads = {
            f"{fp.ref}.{p.number}": pad_poly(fp, p, "F.Cu")
            for fp in b.footprints
            for p in fp.pads
            if p.net == net
        }
        if (
            pads.keys() != loads.keys()
            or len(b.footprints) != 1
            or len(b.footprints[0].pads) != 6
        ):
            raise ValueError("terminal mismatch")
        metal = unary_union([*fills[net]["F.Cu"], *pads.values()])
        for h in pitches:
            model = ContactSheet(
                metal,
                [pads[k].buffer(-inset) for k in loads],
                pitch_mm=h,
                thickness_mm=b.stackup.cu_thickness[0],
            )
            for r in resistances:
                m = model.solve(np.array(list(loads.values())).T, r)
                yield {
                    "seed": meta["seed"],
                    "method": meta["method"],
                    "net": net,
                    "pitch": h,
                    "r": r,
                    "inset": inset,
                    "nodes": m.nodes,
                    "mW": (1000 * m.total_W).tolist(),
                    "mV": (1000 * np.ptp(m.volts, axis=1)).tolist(),
                    "peak": m.peak_sheet_A_mm2.tolist(),
                    "rms": m.rms_contact_A_mm2.tolist(),
                    "joint_mW": (1000 * m.interface_W).tolist(),
                }


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("folders", type=Path, nargs="+")
    p.add_argument("--pitch", type=float, nargs="+", required=True)
    p.add_argument("--resistance", type=float, nargs="+", required=True)
    p.add_argument("--inset", type=float, default=0)
    args = p.parse_args()
    for folder in args.folders:
        for row in measure(folder, args.pitch, args.resistance, args.inset):
            print(json.dumps(row), flush=True)
