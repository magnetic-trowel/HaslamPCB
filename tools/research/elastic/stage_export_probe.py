# SPDX-License-Identifier: GPL-3.0-or-later
"""Check signed export heating on one pre-refilled board. No layout edits."""

import argparse
import json
from pathlib import Path

from haslam.board.kicad_file import load
from haslam.route.critical_recheck import fills_of
from haslam.stage import thermal
from haslam.stage import thermal_export as ex
from haslam.stage.options import operating_facts
from stage_synth import source_circuit


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("source", type=Path)
    p.add_argument("refilled", type=Path)
    p.add_argument("--cell", required=True)
    p.add_argument("--sink", required=True)
    p.add_argument(
        "--cycle-source",
        help="Enable optional Stage 12 model with this input connector",
    )
    p.add_argument("--splits", type=json.loads, default={})
    p.add_argument("--pitch", type=float, default=0.35)
    p.add_argument("--budget", type=int, default=14500)
    p.add_argument("--sheet-pitch", type=float, default=0.25)
    p.add_argument("--check-waveform", action="store_true")
    args = p.parse_args()
    if args.check_waveform and not args.cycle_source:
        p.error("waveform needs --cycle-source")
    if args.pitch <= 0 or args.budget <= 0 or args.sheet_pitch <= 0:
        p.error("positive grid settings required")
    source = args.source.resolve()
    path = str(args.refilled.resolve())
    board = load(path)
    full = source_circuit(source, board)
    fills = fills_of(path)
    facts = operating_facts(source)
    opts = {"pitch": args.pitch, "budget": args.budget, "sheet_pitch": args.sheet_pitch}
    plan, info = ex.export_plan(full, facts, args.cell, args.sink)
    if args.cycle_source:
        result = ex.host_cycle(
            full,
            board,
            fills,
            facts,
            check_waveform=args.check_waveform,
            source=args.cycle_source,
            sink=args.sink,
            splits=args.splits,
            **opts,
        )
    else:
        clone, aliases = ex.split_contacts(board, args.splits)
        injection = ex.distribute(plan["injection"], aliases)
        ex.validate(clone, injection)
        scene = thermal.Scene(clone, fills, dict(plan, injection=injection), **opts)
        result = thermal.summarize(scene, scene.solve())
        result.update(
            scenario=info,
            mean_injection=injection,
            mean_rows=scene.rows,
            contact_shares=aliases,
        )
    print(json.dumps(result, allow_nan=False, default=float))


if __name__ == "__main__":
    main()
