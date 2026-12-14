# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare finite and marginal proposals on an already refilled routed board."""

import argparse
import json
from pathlib import Path
from time import monotonic

from haslam.board.kicad_file import load
from haslam.route.critical_recheck import fills_of
from haslam.stage import thermal, thermal_sensitivity
from haslam.stage.options import operating_facts
from stage_synth import source_circuit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("refilled", type=Path)
    parser.add_argument("--cell", action="append", required=True)
    parser.add_argument("--ref", help="Fixed junction reference. Defaults to hottest.")
    parser.add_argument("--pitch", type=float, default=0.175)
    parser.add_argument("--budget", type=int, default=58000)
    parser.add_argument("--area", type=float, default=4.0)
    args = parser.parse_args()
    source = args.source.resolve()
    board = load(str(args.refilled.resolve()))
    fills = fills_of(str(args.refilled.resolve()))
    plan = thermal.package_plan(source_circuit(source, board), operating_facts(source))
    selected = {c["id"]: c for c in plan["cells"]}
    cells = [selected[name] for name in args.cell]
    scene = thermal.Scene(board, fills, plan, pitch=args.pitch, budget=args.budget)
    baseline = scene.solve()
    if baseline["state"] != "estimated" or not baseline["packages"]:
        parser.error("baseline unavailable or no junctions")
    packages = baseline["packages"]
    ref = args.ref or max(packages, key=lambda r: packages[r]["junction_C"])
    start = packages[ref]["junction_C"]
    print(
        json.dumps(
            {
                "scope": "fixed excitation, unverified",
                "ref": ref,
                "baseline_C": start,
                "pitch_mm": scene.grid.pitch,
            }
        )
    )
    for name, method, options in [
        (
            "marginal",
            thermal_sensitivity.ranked_patches,
            {"areas": (args.area,), "seeds": 1},
        ),
        ("finite", thermal_sensitivity.finite_patches, {"area": args.area}),
    ]:
        tick = monotonic()
        rows = list(method(scene, fills, cells, [], ref=ref, **options))
        print(
            json.dumps(
                {"method": name, "count": len(rows), "proposal_s": monotonic() - tick}
            )
        )
        for net, layer, goal, polygon, score in rows:
            tick = monotonic()
            result = scene.solve((layer, polygon))
            gain = None
            if result["state"] == "estimated":
                gain = start - result["packages"][ref]["junction_C"]
            print(
                json.dumps(
                    {
                        "net": net,
                        "layer": layer,
                        "goal_mm2": goal,
                        "predicted_K" if name == "finite" else "seed_K_mm2": score,
                        "state": result["state"],
                        "fixed_gain_K": gain,
                        "solve_s": monotonic() - tick,
                    },
                    allow_nan=False,
                )
            )


if __name__ == "__main__":
    main()
