# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Hot-loop inductance of every commutation cell of written boards, by the stage checkout's critical_recheck.

    PYTHONPATH=$HASLAM_STAGE_SRC/haslam/src python stage_loops.py RUNS_DIR

For each RUNS_DIR/<arm>/<board>-s<seed>/board.kicad_pcb writes loops_stage.json beside it: {cell id: nH} from
critical_recheck.board_physics(kinds=("cell",)) on KiCad's refill. Runs in the interpreter of the stage checkout, whose
critical_recheck.cell_value combines the loops through several input capacitors as one coupled network (the engine's
grounds/metrics.py calls the same board_physics -> cell_value of this checkout, which still combined them as
uncoupled parallel loops, 1/sum(1/L)). stage_table.py reads both.
"""
import glob
import json
import os
import sys


def main():
    from haslam.route.critical_recheck import board_physics
    runs = sys.argv[1]
    for f in sorted(glob.glob(os.path.join(runs, "*", "*-s*", "board.kicad_pcb"))):
        out = os.path.join(os.path.dirname(f), "loops_stage.json")
        try:
            phys = board_physics(f, kinds=("cell",), rails=False)
            vals = {k: (round(v["value"], 3) if v.get("value") is not None else None)
                    for k, v in phys.items() if isinstance(v, dict) and not k.startswith("_") and v.get("kind") == "cell"}
        except Exception as e:  # noqa: BLE001 - one board failing leaves the others
            vals = {"_error": f"{type(e).__name__}: {e}"[:300]}
        with open(out, "w") as fh:
            json.dump(vals, fh, indent=1)
        print(f, vals, flush=True)


if __name__ == "__main__":
    main()
