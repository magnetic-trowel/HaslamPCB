# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The judge on one board file, for the M3 pipeline's measurements (haslam.stage.integrate).

    m3_judge.py BOARD.kicad_pcb OUT.json [--facts FACTS.json] [--thermal-facts] [--seed N] [--pitch MM] [--tag T]

The stage scoreboard's reading (stage_scoreboard.score: haslam.excite.evaluate full scope, stage_terms' compact view
per commutation cell: cost_W, its cell terms, the board's loss.copper, every limit's u) of any board file, with the
evaluator's corner seed and mesh pitch open, so that the judge's own spread (seed, mesh) can be measured on a board
before a difference between two boards is read as an effect. OUT.json: {board, tag, seed, pitch, cells, split}, split
per cell: stage_W (cell terms + its parts' temperature loss), feed_W (the board's loss.copper), total_W, worst limit.
"""
import argparse
import json
import sys
import time
from pathlib import Path


def split(view):
    """(stage W, feed W, total W, worst limit (name, u)) of a compact stage view; None where a term is open."""
    ct = view.get("cost_terms") or {}
    stage = sum(x for k, xs in ct.items() for x in xs if x is not None)
    feed = sum(o["typ"] for o in (view.get("board_terms") or {}).get("loss.copper") or [] if o.get("typ") is not None)
    lim = max((view.get("limit_u") or {}).items(), key=lambda kv: kv[1], default=(None, None))
    return dict(stage_W=stage, feed_W=feed, total_W=view.get("cost_W"), worst_limit=list(lim),
                state=(view.get("cell_row") or {}).get("state"))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("board")
    ap.add_argument("out")
    ap.add_argument("--facts", default="")
    ap.add_argument("--thermal-facts", action="store_true")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--pitch", type=float, default=None)
    ap.add_argument("--tag", default="")
    a = ap.parse_args(argv)
    here = Path(__file__).resolve().parent
    sys.path.insert(0, str(here))
    import stage_terms as ST
    from p2_stage import _compact
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.excite.evaluate import evaluate
    facts = None
    if a.facts:
        from haslam.intent.facts import facts_of
        facts = facts_of(json.loads(Path(a.facts).read_text()))
    b = load(a.board)
    cells = [s for s in build(b, facts=False).get("structures") or [] if s.get("kind") == "commutation_cell"]
    if a.thermal_facts:
        from search import evaluator_facts
        facts = evaluator_facts(a.board, b, cells, base=facts)
    kw = {}
    if facts:
        kw["intent"] = facts
    if a.seed is not None:
        kw["seed"] = a.seed
    if a.pitch is not None:
        kw["pitch"] = a.pitch
    t0 = time.time()
    rec = dict(board=a.board, tag=a.tag, seed=a.seed, pitch=a.pitch)
    try:
        ev = evaluate(a.board, drc=False, log=lambda *x: None, **kw)
        rec["cells"] = {c["id"]: _compact(ST.full_view(ev, c["id"])) for c in cells}
        rec["split"] = {cid: split(v) for cid, v in rec["cells"].items()}
        rec["evaluator_notes"] = (ev.get("notes") or [])[:20]
    except Exception as e:  # noqa: BLE001 - recorded: a measurement that failed is a result
        rec["error"] = f"{type(e).__name__}: {e}"[:400]
    rec["s"] = round(time.time() - t0, 1)
    Path(a.out).write_text(json.dumps(rec, indent=1, default=str))
    print(json.dumps(rec.get("split") or rec.get("error"), default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
