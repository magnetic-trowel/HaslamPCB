# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay KiCad-driven repair on a copy of an existing OBD-Solar route."""

import argparse
import json
import shutil
from pathlib import Path

from haslam.board import pcbnew_io
from haslam.route import bridge, constraints, repair, critical_write, drc

HANDOFF = Path(__file__).resolve().parents[2] / "llm-design/designs/obd-solar/handoff"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--board", type=Path, default=HANDOFF / "routed-s1/obd-solar.kicad_pcb")
    parser.add_argument("--time", type=float, default=120)
    args = parser.parse_args()
    root = args.output.resolve()
    root.mkdir(parents=True)
    source = args.board.resolve()
    board = root / source.name
    for suffix in (".kicad_pcb", ".kicad_pro", ".kicad_dru", ".haslam_intent.json"):
        path = source.with_suffix(suffix)
        if path.exists():
            shutil.copy2(path, root / path.name)
    info = pcbnew_io.export_dsn(source, root / "kicad.dsn")
    opts = dict(
        bridge.DEFAULT_OPTS,
        seed=1,
        rounds=2,
        last_mile=False,
        severities=bridge.severities(source),
        fixed_uuids=[r["uuid"] for r in critical_write.routing(source) if r.get("locked")],
    )
    plan = constraints.plan(info, source, opts)
    plan.plane_policy = bridge.plane_policy(opts)
    plan.plane_cost = opts.get("plane_cost")
    plan.pad_shapes = opts.get("pad_shapes") or "kicad"
    report = repair.loop(source, board, root, plan, info, opts, bridge.clock_now() + args.time)
    report.pop("_report", None)
    staged = drc.stage_board(board, source, root / "independent")
    report["written"] = drc.summary(drc.run(staged, root / "independent/drc.json", cache=False))
    (root / "report.json").write_text(json.dumps(report, indent=2))
    if report["written"] != report["final"]:
        raise RuntimeError("Repair verdict differs from fresh DRC")


if __name__ == "__main__":
    main()
