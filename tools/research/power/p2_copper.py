# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""P2 (copper only) of docs/topics/architecture/power-stage-synthesis.md: on a human board, re-draw each
commutation cell's stage copper (haslam.stage.copper) over a parameter grid, keep candidates that DRC no worse
than the human board, and score every candidate and the human board with the same evaluator.

    p2_copper.py OUT.jsonl BOARD [--cells cell:buck:U1,...] [--grid default|small]

PYTHONPATH = this checkout's haslam/src; KiCad env. One JSON line per (cell, candidate) plus one for the human
board: DRC counts, the cell's hotloop row (L, R, overshoot) and its loss terms (typ, worst), seconds.
The stage cost (PST2, layout watts) is loss.loop + loss.loop_ac + loss.copper_ac + loss.swnode at the typical
point; the overshoot limit is the worst corner against its bound. Picking the best candidate is the report's job.
"""
import argparse
import itertools
import json
import os
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path

CORPUS = Path(os.environ.get("HASLAM_CORPUS", Path.home() / "haslam-boards"))
COST = ("loss.loop", "loss.loop_ac", "loss.copper_ac", "loss.swnode")
TERMS = COST + ("overshoot.peak", "loss.copper", "drop.rail")
GRIDS = {
    "default": dict(margin=(0.5, 1.5), sw_scale=(1.0, 2.0), n_vias=(4, 12), bias=(0.0, 1.0, -1.0)),
    "small": dict(margin=(1.0,), sw_scale=(1.0,), n_vias=(8,), bias=(0.0,)),
}


def drc_counts(path, out_json):
    from haslam.route import drc
    rep = drc.run(path, out_json)
    by = {}
    for v in rep.get("violations") or []:
        if v.get("severity") == "error":
            by[v.get("type")] = by.get(v.get("type"), 0) + 1
    return dict(unconnected=len(rep.get("unconnected_items") or []), errors=by)


def cell_obs(ev, cell_id):
    row = next((r for r in ev.get("cells") or [] if r.get("source") == cell_id), None)
    terms = {}
    for o in ev.get("observations") or []:
        if o.get("id") not in TERMS:
            continue
        sc = o.get("scope") or {}
        owner = sc.get("from_struct") or sc.get("struct")
        if o["id"] in COST + ("overshoot.peak",) and owner != cell_id:
            continue
        terms.setdefault(o["id"], []).append(dict(typ=o.get("typ"), worst=o.get("worst"), bound=o.get("bound"),
                                                  open=bool(o.get("open")), owner=owner))
    keep = ("state", "why", "L_loop_nH", "R_loop_mohm", "overshoot_V")
    return dict(cell_row={k: (row or {}).get(k) for k in keep}, terms=terms)


def stage_cost(terms):
    tot, ok = 0.0, True
    for t in COST:
        for o in terms.get(t) or []:
            if o.get("open") or o.get("typ") is None:
                ok = False
            else:
                tot += o["typ"]
    return tot if ok else None


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("board")
    ap.add_argument("--cells", default="")
    ap.add_argument("--grid", default="default")
    a = ap.parse_args(argv)
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.excite.evaluate import evaluate
    from haslam.stage.copper import synthesize, stage_info, region_of, _net_pads
    tmp = Path(os.environ.get("HASLAMQ_SCRATCH") or tempfile.mkdtemp())
    done = set()
    if os.path.exists(a.out):
        for line in open(a.out):
            r = json.loads(line)
            if "error" not in r:
                done.add((r.get("cell"), r.get("cand")))
    src = tmp / "human.kicad_pcb"
    shutil.copy2(CORPUS / "boards" / a.board / "board.kicad_pcb", src)
    b = load(src)
    br = build(b, facts=False)
    cells = [s for s in br.get("structures") or [] if s.get("kind") == "commutation_cell"]
    if a.cells:
        want = set(a.cells.split(","))
        cells = [c for c in cells if c["id"] in want]
    fh = open(a.out, "a")

    def emit(rec):
        fh.write(json.dumps(rec, default=str) + "\n")
        fh.flush()

    t0 = time.time()
    human_ev = None
    try:
        hd = drc_counts(src, tmp / "human.drc.json")
        human_ev = evaluate(str(src), scope="losses", drc=str(tmp / "human.drc.json"), log=lambda *x: None)
        for c in cells:
            if (c["id"], "human") in done:
                continue
            o = cell_obs(human_ev, c["id"])
            emit(dict(board=a.board, cell=c["id"], cand="human", drc=hd, cost_W=stage_cost(o["terms"]), **o,
                      s=round(time.time() - t0, 1)))
    except Exception as e:  # noqa: BLE001
        emit(dict(board=a.board, cell=None, cand="human", error=f"{type(e).__name__}: {e}"[:300],
                  tb=traceback.format_exc()[-800:]))
        return 1
    g = GRIDS[a.grid]
    for c in cells:
        info = stage_info(b, c)
        sw_pads = _net_pads(b, info, info["sw"], region_of(b, info, 2.0))
        sw0 = min([min(pp.bounds[2] - pp.bounds[0], pp.bounds[3] - pp.bounds[1]) for _f, _p, pp in sw_pads] or [1.0])
        for k, (m, s, n, bias) in enumerate(itertools.product(g["margin"], g["sw_scale"], g["n_vias"], g["bias"])):
            cand = f"m{m}-s{s}-v{n}-b{bias}"
            if (c["id"], cand) in done:
                continue
            rec = dict(board=a.board, cell=c["id"], cand=cand)
            t1 = time.time()
            try:
                dst = tmp / f"{c['id'].replace(':', '_')}-{k}.kicad_pcb"
                w = {info["gnd"]: bias, info["vin"]: -bias} if bias else {}
                rec["synth"] = synthesize(src, dst, c, margin=m, sw_width=sw0 * s, n_vias=n, weights=w, board=b)
                rec["drc"] = d = drc_counts(dst, tmp / "cand.drc.json")
                new_err = {t: v - hd["errors"].get(t, 0) for t, v in d["errors"].items() if v > hd["errors"].get(t, 0)}
                rec["drc_new"] = dict(unconnected=d["unconnected"] - hd["unconnected"], errors=new_err)
                rec["drc_ok"] = d["unconnected"] <= hd["unconnected"] and not new_err
                ev = evaluate(str(dst), scope="losses", drc=str(tmp / "cand.drc.json"), log=lambda *x: None)
                rec.update(cell_obs(ev, c["id"]))
                rec["cost_W"] = stage_cost(rec["terms"])
                dst.unlink(missing_ok=True)
            except Exception as e:  # noqa: BLE001
                rec["error"] = f"{type(e).__name__}: {e}"[:300]
                rec["tb"] = traceback.format_exc()[-800:]
            rec["s"] = round(time.time() - t1, 1)
            emit(rec)
    return 0


if __name__ == "__main__":
    sys.exit(main())
