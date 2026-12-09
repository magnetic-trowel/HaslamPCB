# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The disagreement point of a cell for the M3 pick (haslam.stage.integrate.pick, stage_disagreement=FILE): what the
board gets without the stage, from a default-flow run judged the same way.

    m3_disagreement.py DEFAULT_OUT.kicad_pcb SCORE.jsonl OUT.json

DEFAULT_OUT: the default flow's delivered board; SCORE.jsonl: its stage_scoreboard line (same loads, same
evaluator). OUT.json: {cell: {"W.stage": the cell's switching terms (loss.loop, loop_ac, copper_ac, swnode; the
parts' temperature loss left out, as a stage judged alone has none), "W.feed": the board's loss.copper, "u.<limit>":
each limit's u, "area": the copper of the cell's own nets in its region with clearance, all layers,
"displaced": the routing that copper displaces (haslam.stage.resources.of_human: the same account as a held
stage's)}}.
"""
import json
import sys
from pathlib import Path


def main(argv=None):
    board, score, out = (argv or sys.argv[1:])[:3]
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.stage import resources as RS
    rec = json.loads(Path(score).read_text().splitlines()[0])
    b = load(board)
    res = {}
    for s in build(b, facts=False).get("structures") or []:
        v = (rec.get("cells") or {}).get(s.get("id"))
        if s.get("kind") != "commutation_cell" or not v:
            continue
        ct = v.get("cost_terms") or {}
        d = {"W.stage": sum(x for k, xs in ct.items() if k != "loss.part_temp" for x in xs if x is not None),
             "W.feed": sum(o["typ"] for o in (v.get("board_terms") or {}).get("loss.copper") or [] if o.get("typ") is not None)}
        for k, u in (v.get("limit_u") or {}).items():
            if k != "temp.junction":
                d[f"u.{k}"] = u
        try:
            acc = RS.of_human(b, s)
            d["area"] = sum(l["taken_mm2"] for l in acc["layers"].values())
            d["displaced"] = acc["objective_mm2"]
        except Exception as e:  # noqa: BLE001 - reported: watts and limits alone then scale the pick
            d["_account_error"] = f"{type(e).__name__}: {e}"
        d["_state"] = (v.get("cell_row") or {}).get("state")
        res[s["id"]] = d
    Path(out).write_text(json.dumps(res, indent=1))
    print(json.dumps(res))
    return 0


if __name__ == "__main__":
    sys.exit(main())
