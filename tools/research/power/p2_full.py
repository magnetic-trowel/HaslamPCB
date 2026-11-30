# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""P2-full of docs/topics/architecture/power-stage-synthesis.md: on a human board, search each commutation cell's
member poses and copper together (haslam.stage.poses + haslam.stage.copper), the anchor IC fixed.

    p2_full.py OUT.jsonl BOARD [--cells ID,...] [--top 4] [--copper default|small]

Per cell: pose candidates (human poses included) x copper settings -> board written through pcbnew -> KiCad DRC no
worse than the human board -> fast copper-aware quote (haslam.excite.cellquote, L and R at f_sw) -> the `top`
candidates by quoted layout watts (1/2 L I_pk^2 f + I_rms^2 R at the cell's operating point) and the human board are
scored by the full evaluator (scope losses). One JSON line per candidate: poses moved (mm), synth record, DRC,
quote, and for the judged ones the cell row and loss terms as p2_copper.py writes them.
"""
import argparse
import json
import math
import os
import shutil
import sys
import tempfile
import time
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from p2_copper import CORPUS, cell_obs, drc_counts, stage_cost  # noqa: E402

COPPER = {"default": [dict(margin=1.0, sw_scale=1.0, n_vias=8, bias=0.0), dict(margin=1.5, sw_scale=2.0, n_vias=12,
                                                                                   bias=1.0)],
          "small": [dict(margin=1.0, sw_scale=1.0, n_vias=8, bias=0.0)]}


def quote_watts(rows, cell):
    """Layout watts from a cell quote row and the cell's operating point (I, f_sw); None if not computable."""
    r = next((x for x in rows if x.get("source") == cell["id"]), None)
    if r is None or r.get("state") != "ok" or r.get("L_nH") is None:
        return None, r
    ex = cell.get("excite") or {}
    I, f = ex.get("I") or 1.0, ex.get("f_sw_Hz") or 1e6
    return 0.5 * r["L_nH"] * 1e-9 * I * I * f + (I * I * 0.25) * (r.get("R_mohm") or 0) * 1e-3, r


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("board")
    ap.add_argument("--cells", default="")
    ap.add_argument("--top", type=int, default=4)
    ap.add_argument("--copper", default="default")
    a = ap.parse_args(argv)
    from haslam.board import pcbnew_io
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.excite.cellquote import quote_cells
    from haslam.excite.evaluate import evaluate
    from haslam.stage.copper import _net_pads, region_of, stage_info, synthesize
    from haslam.stage.poses import candidates
    tmp = Path(os.environ.get("HASLAMQ_SCRATCH") or tempfile.mkdtemp())
    fh = open(a.out, "a")

    def emit(rec):
        fh.write(json.dumps(rec, default=str) + "\n")
        fh.flush()

    src = tmp / "human.kicad_pcb"
    shutil.copy2(CORPUS / "boards" / a.board / "board.kicad_pcb", src)
    b = load(src)
    br = build(b, facts=False)
    cells = [s for s in br.get("structures") or [] if s.get("kind") == "commutation_cell"]
    if a.cells:
        cells = [c for c in cells if c["id"] in set(a.cells.split(","))]
    t0 = time.time()
    hd = drc_counts(src, tmp / "human.drc.json")
    hq = quote_cells(str(src), drc=str(tmp / "human.drc.json"), log=lambda *x: None)
    hev = evaluate(str(src), scope="losses", drc=str(tmp / "human.drc.json"), log=lambda *x: None)
    for c in cells:
        w, qr = quote_watts(hq, c)
        o = cell_obs(hev, c["id"])
        emit(dict(board=a.board, cell=c["id"], cand="human", drc=hd, quote_W=w, quote=qr, judged=True,
                  cost_W=stage_cost(o["terms"]), **o, s=round(time.time() - t0, 1)))
    by = {fp.uuid: fp for fp in b.footprints}
    for c in cells:
        info = stage_info(b, c)
        t1 = time.time()
        try:
            cands = candidates(b, c, info)
        except Exception as e:  # noqa: BLE001
            emit(dict(board=a.board, cell=c["id"], cand="poses", error=f"{type(e).__name__}: {e}"[:300],
                      tb=traceback.format_exc()[-800:]))
            continue
        pose_s = round(time.time() - t1, 1)
        recs = []
        for i, poses in enumerate(cands):
            moved = {by[u].ref: round(math.hypot(p[0] - by[u].x, p[1] - by[u].y), 2) for u, p in poses.items()
                     if abs(p[0] - by[u].x) > 1e-6 or abs(p[1] - by[u].y) > 1e-6 or p[2] != by[u].rot}
            pb = tmp / f"p{i}.kicad_pcb"
            try:
                if moved:
                    pcbnew_io.write_poses(src, pb, {u: p for u, p in poses.items()})
                else:
                    shutil.copy2(src, pb)
                bp = load(pb)
                infop = stage_info(bp, c)
                sw_pads = _net_pads(bp, infop, infop["sw"], region_of(bp, infop, 2.0))
                sw0 = min([min(pp.bounds[2] - pp.bounds[0], pp.bounds[3] - pp.bounds[1]) for _f, _p, pp in sw_pads]
                          or [1.0])
            except Exception as e:  # noqa: BLE001
                emit(dict(board=a.board, cell=c["id"], cand=f"p{i}", moved=moved, error=f"{type(e).__name__}: {e}"[:300],
                          tb=traceback.format_exc()[-800:]))
                continue
            for j, cp in enumerate(COPPER[a.copper]):
                cand = f"p{i}-c{j}"
                rec = dict(board=a.board, cell=c["id"], cand=cand, moved=moved, pose_s=pose_s, copper=cp)
                t2 = time.time()
                try:
                    dst = tmp / f"{cand}.kicad_pcb"
                    wts = {infop["gnd"]: cp["bias"], infop["vin"]: -cp["bias"]} if cp["bias"] else {}
                    rec["synth"] = synthesize(pb, dst, c, margin=cp["margin"], sw_width=sw0 * cp["sw_scale"],
                                              n_vias=cp["n_vias"], weights=wts, board=bp)
                    rec["drc"] = d = drc_counts(dst, tmp / f"{cand}.drc.json")
                    new_err = {t: v - hd["errors"].get(t, 0) for t, v in d["errors"].items()
                               if v > hd["errors"].get(t, 0)}
                    rec["drc_new"] = dict(unconnected=d["unconnected"] - hd["unconnected"], errors=new_err)
                    rec["drc_ok"] = d["unconnected"] <= hd["unconnected"] and not new_err
                    if rec["drc_ok"]:
                        q = quote_cells(str(dst), drc=str(tmp / f"{cand}.drc.json"), log=lambda *x: None, only=[c["id"]])
                        rec["quote_W"], rec["quote"] = quote_watts(q, c)
                except Exception as e:  # noqa: BLE001
                    rec["error"] = f"{type(e).__name__}: {e}"[:300]
                    rec["tb"] = traceback.format_exc()[-800:]
                rec["s"] = round(time.time() - t2, 1)
                recs.append((rec, tmp / f"{cand}.kicad_pcb", tmp / f"{cand}.drc.json"))
        ranked = sorted([r for r in recs if r[0].get("quote_W") is not None], key=lambda r: r[0]["quote_W"])
        judge = {id(r[0]) for r in ranked[:a.top]}
        for rec, dst, drcp in recs:
            if id(rec) in judge:
                t3 = time.time()
                try:
                    ev = evaluate(str(dst), scope="losses", drc=str(drcp), log=lambda *x: None)
                    rec.update(cell_obs(ev, c["id"]))
                    rec["cost_W"] = stage_cost(rec["terms"])
                    rec["judged"] = True
                    keep = Path(a.out).with_suffix("") / f"{c['id'].replace(':', '_')}-{rec['cand']}.kicad_pcb"
                    keep.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(dst, keep)
                except Exception as e:  # noqa: BLE001
                    rec["judge_error"] = f"{type(e).__name__}: {e}"[:300]
                    rec["tb"] = traceback.format_exc()[-800:]
                rec["judge_s"] = round(time.time() - t3, 1)
            emit(rec)
    return 0


if __name__ == "__main__":
    sys.exit(main())
