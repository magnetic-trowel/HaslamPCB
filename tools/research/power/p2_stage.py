# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""P2 of docs/topics/architecture/power-stage-synthesis.md on a human board: per commutation cell, candidate stages
(member poses x copper settings) re-drawn by haslam.stage, judged by the evaluators against the human board.

    p2_stage.py OUT.jsonl BOARD [--poses human|search] [--copper grid|pair|one] [--cells ID,...] [--wideband 4]

--poses human: copper only (P2-copper); search: member poses searched with the copper (P2-full, haslam.stage.poses;
the human poses are one candidate). Every candidate is written (poses through pcbnew), DRC'd (KiCad; kept only if
no worse than the human board: unconnected not higher, no error type more often), and every DRC-clean candidate is
scored by the full evaluator (haslam.excite.evaluate, full scope). The `wideband` best eligible candidates by
layout watts, and the human board, are also scored by haslam.excite.wideband (radiated loop emission against CISPR
32 B, victim pickup with the switch node's voltage edge). The choice (stage_terms.choose): lowest layout watts with
no limit worse than max(1, human). The cell quote (haslam.excite.cellquote) is recorded for every candidate as a
diagnostic of the fast model across placements, never used to choose.

One JSON line per candidate (and per human cell): moved parts (mm), synth record, DRC, quote, the full view (cell
row, cost terms, limits, board terms), cost_W, limit u, wideband view; then one 'choice' line per cell.
"""
import argparse
import itertools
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
import stage_terms as ST  # noqa: E402

CORPUS = Path(os.environ.get("HASLAM_CORPUS", Path.home() / "haslam-boards"))
COPPER = {
    "grid": [dict(margin=m, sw_scale=s, n_vias=n, bias=b) for m, s, n, b in
             itertools.product((0.5, 1.5), (1.0, 2.0), (4, 12), (0.0, 1.0, -1.0))],
    "pair": [dict(margin=1.0, sw_scale=1.0, n_vias=8, bias=0.0), dict(margin=1.5, sw_scale=2.0, n_vias=12, bias=1.0)],
    "one": [dict(margin=1.0, sw_scale=1.0, n_vias=8, bias=0.0)],
}


PROJECT_SRC = []      # the corpus board's project files (.kicad_pro, .kicad_dru), copied beside every board we write


def with_project(path):
    """Copy the source board's project files beside `path` (same stem), so KiCad's DRC and haslam's rule reader use the
    board's own rules (net classes, clearances, edge clearance) and not KiCad's defaults."""
    for f in PROJECT_SRC:
        dst = Path(path).with_suffix(Path(f).suffix)
        if not dst.exists():
            shutil.copy2(f, dst)
    return path


def set_project(board_id):
    PROJECT_SRC[:] = [str(p) for p in (CORPUS / "boards" / board_id).glob("board.kicad_[pd][rr][ou]")]


def drc_counts(path, out_json):
    with_project(path)
    from haslam.route import drc
    rep = drc.run(path, out_json)
    by = {}
    for v in rep.get("violations") or []:
        if v.get("severity") == "error":
            by[v.get("type")] = by.get(v.get("type"), 0) + 1
    nets = set()
    for u in rep.get("unconnected_items") or []:
        for it in u.get("items") or []:
            d = it.get("description") or ""
            if "[" in d and "]" in d:
                nets.add(d[d.index("[") + 1:d.index("]")])
    return dict(unconnected=len(rep.get("unconnected_items") or []), errors=by, unconnected_nets=sorted(nets))


def _compact(view):
    return dict(cell_row=view["cell_row"], cost_W=ST.cost_W(view), limit_u=ST.limit_u(view),
                split_W=ST.cost_split(view), bus_V=view.get("bus_V"), k_dev=ST.K_DEV, cost_W_range=ST.cost_range(view),
                cost_terms={k: [n["typ"] for n in v] for k, v in view["cost_terms"].items()},
                board_terms={k: [dict(typ=n["typ"], u=n["u_worst"]) for n in v] for k, v in view["board"].items()},
                limits={k: [dict(u=n["u_worst"], typ=n["typ"], label=n["label"]) for n in v]
                        for k, v in view["limits"].items()},
                wideband=view.get("wideband"))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("board")
    ap.add_argument("--poses", default="search", choices=("human", "search"))
    ap.add_argument("--copper", default="pair", choices=sorted(COPPER))
    ap.add_argument("--cells", default="")
    ap.add_argument("--wideband", type=int, default=4, help="eligible finalists wanted after the wideband evaluator")
    ap.add_argument("--wideband-max", type=int, default=12, help="most candidates sent to the wideband evaluator")
    ap.add_argument("--human-from", default="", help="the scoreboard's JSONL for this board: its human views are used "
                    "instead of scoring the human board again (same evaluator code required)")
    a = ap.parse_args(argv)
    from haslam.board import pcbnew_io
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    from haslam.excite import wideband as WB
    from haslam.excite.cellquote import quote_cells
    from haslam.excite.evaluate import evaluate
    from haslam.stage.copper import _net_pads, region_of, stage_info, synthesize
    from haslam.stage.poses import candidates
    tmp = Path(os.environ.get("HASLAMQ_SCRATCH") or tempfile.mkdtemp())
    keep_dir = Path(a.out).with_suffix("")
    keep_dir.mkdir(parents=True, exist_ok=True)
    fh = open(a.out, "a")

    def emit(rec):
        fh.write(json.dumps(rec, default=str) + "\n")
        fh.flush()

    def quote(path, drc, cid):
        try:
            rows = quote_cells(str(path), drc=str(drc), log=lambda *x: None, only=[cid])
            r = next((x for x in rows if ST._is_cell(x.get("source"), cid)), None)
            return {k: (r or {}).get(k) for k in ("state", "L_nH", "R_mohm", "seconds")}
        except Exception as e:  # noqa: BLE001
            return dict(error=f"{type(e).__name__}: {e}"[:200])

    src = tmp / "human.kicad_pcb"
    # KiCad's own reader and writer bring the corpus board to the current file format (haslam's board writer edits
    # only KiCad 10 files); geometry and nets are unchanged
    pcbnew_io.resave(str(CORPUS / "boards" / a.board / "board.kicad_pcb"), str(src))
    set_project(a.board)
    with_project(src)
    b = load(src)
    br = build(b, facts=False)
    cells = [s for s in br.get("structures") or [] if s.get("kind") == "commutation_cell"]
    if a.cells:
        cells = [c for c in cells if c["id"] in set(a.cells.split(","))]
    t0 = time.time()
    hdrc = tmp / "human.drc.json"
    hd = drc_counts(src, hdrc)
    hviews = {}
    stored = None
    if a.human_from and os.path.exists(a.human_from):
        for line in open(a.human_from):
            r = json.loads(line)
            if r.get("arm") == "human" and "error" not in r and r.get("cells"):
                stored = r["cells"]
    if stored is not None and all(c["id"] in stored for c in cells):
        for c in cells:
            v = dict(stored[c["id"]])
            if "board" in v and "board_terms" not in v:       # views stored before the key was renamed
                v["board_terms"] = v.pop("board")
            hviews[c["id"]] = v
            emit(dict(board=a.board, cell=c["id"], cand="human", drc=hd, from_scoreboard=a.human_from,
                      **v, s=round(time.time() - t0, 1)))
    else:
        hev = evaluate(str(src), drc=str(hdrc), log=lambda *x: None)
        hwb = WB.evaluate(str(src), log=lambda *x: None) if a.wideband else None
        for c in cells:
            v = ST.full_view(hev, c["id"])
            if hwb is not None:
                v["wideband"] = ST.wideband_view(hwb, c["id"])
            hviews[c["id"]] = v
            emit(dict(board=a.board, cell=c["id"], cand="human", drc=hd, quote=quote(src, hdrc, c["id"]),
                      **_compact(v), s=round(time.time() - t0, 1)))
    from haslam.route.critical_recheck import fills_of
    hfills = fills_of(str(src))
    by = {fp.uuid: fp for fp in b.footprints}
    for c in cells:
        info = stage_info(b, c)
        t1 = time.time()
        try:
            pose_sets = candidates(b, c, info, fills=hfills) if a.poses == "search" else [dict()]
        except Exception as e:  # noqa: BLE001
            emit(dict(board=a.board, cell=c["id"], cand="poses", error=f"{type(e).__name__}: {e}"[:300],
                      tb=traceback.format_exc()[-800:]))
            continue
        pose_s = round(time.time() - t1, 1)
        judged = []
        for i, poses in enumerate(pose_sets):
            moved = {by[u].ref: round(math.hypot(p[0] - by[u].x, p[1] - by[u].y), 2) for u, p in poses.items()
                     if abs(p[0] - by[u].x) > 1e-6 or abs(p[1] - by[u].y) > 1e-6 or p[2] != by[u].rot}
            pb = tmp / f"p{i}.kicad_pcb"
            try:
                if moved:
                    pcbnew_io.write_poses(src, pb, dict(poses))
                    with_project(pb)
                else:
                    shutil.copy2(src, pb)
                bp = load(pb)
                infop = stage_info(bp, c)
                sw_pads = _net_pads(bp, infop, infop["sw"], region_of(bp, infop, 2.0))
                sw0 = min([min(pp.bounds[2] - pp.bounds[0], pp.bounds[3] - pp.bounds[1]) for _f, _p, pp in sw_pads]
                          or [1.0])
            except Exception as e:  # noqa: BLE001
                emit(dict(board=a.board, cell=c["id"], cand=f"p{i}", moved=moved,
                          error=f"{type(e).__name__}: {e}"[:300], tb=traceback.format_exc()[-800:]))
                continue
            for j, cp in enumerate(COPPER[a.copper]):
                cand = f"p{i}-c{j}"
                rec = dict(board=a.board, cell=c["id"], cand=cand, moved=moved, pose_s=pose_s, copper=cp)
                t2 = time.time()
                dst, drcp = tmp / f"{cand}.kicad_pcb", tmp / f"{cand}.drc.json"
                with_project(dst)
                try:
                    wts = {infop["gnd"]: cp["bias"], infop["vin"]: -cp["bias"]} if cp["bias"] else {}
                    rec["synth"] = synthesize(pb, dst, c, margin=cp["margin"], sw_width=sw0 * cp["sw_scale"],
                                              n_vias=cp["n_vias"], weights=wts, board=bp)
                    rec["drc"] = d = drc_counts(dst, drcp)
                    lost = [n for n in d.get("unconnected_nets") or [] if n in infop["nets"]]
                    if d["unconnected"] > hd["unconnected"] and lost:
                        # connectivity fallback: keep the human copper of the stage nets left open, pours on top
                        rec["synth_first"] = dict(rec["synth"], drc=d)
                        rec["synth"] = synthesize(pb, dst, c, margin=cp["margin"], sw_width=sw0 * cp["sw_scale"],
                                                  n_vias=cp["n_vias"], weights=wts, board=bp, keep_nets=lost)
                        rec["drc"] = d = drc_counts(dst, drcp)
                    new_err = {t: v - hd["errors"].get(t, 0) for t, v in d["errors"].items()
                               if v > hd["errors"].get(t, 0)}
                    rec["drc_new"] = dict(unconnected=d["unconnected"] - hd["unconnected"], errors=new_err)
                    rec["drc_ok"] = d["unconnected"] <= hd["unconnected"] and not new_err
                    if rec["drc_ok"]:
                        rec["quote"] = quote(dst, drcp, c["id"])
                        ev = evaluate(str(dst), drc=str(drcp), log=lambda *x: None)
                        v = ST.full_view(ev, c["id"])
                        rec.update(_compact(v))
                        shutil.copy2(dst, keep_dir / f"{c['id'].replace(':', '_')}-{cand}.kicad_pcb")
                        judged.append((cand, v, rec, dst))
                except Exception as e:  # noqa: BLE001
                    rec["error"] = f"{type(e).__name__}: {e}"[:300]
                    rec["tb"] = traceback.format_exc()[-800:]
                rec["s"] = round(time.time() - t2, 1)
                if not rec.get("drc_ok") or "error" in rec:
                    emit(rec)
        # finalists: eligible on the full evaluator's limits, lowest layout watts first; each is also scored by the
        # wideband evaluator (radiated emission, edge pickup), in that order, until `wideband` of them stay eligible
        # or `wideband_max` have been tried (a low-watt stage can radiate more: the cheapest is not always eligible)
        pool = sorted([j for j in judged if ST.cost_W(j[1]) is not None and ST.eligible(j[1], hviews[c["id"]])[0]],
                      key=lambda j: ST.cost_W(j[1]))
        fin, n_ok = set(), 0
        for cand, v, rec, dst in pool:
            if not a.wideband or n_ok >= a.wideband or len(fin) >= a.wideband_max:
                break
            fin.add(cand)
            t3 = time.time()
            try:
                res = WB.evaluate(str(keep_dir / f"{c['id'].replace(':', '_')}-{cand}.kicad_pcb"), log=lambda *x: None)
                v["wideband"] = ST.wideband_view(res, c["id"])
                rec.update(_compact(v))
                n_ok += int(ST.eligible(v, hviews[c["id"]])[0])
            except Exception as e:  # noqa: BLE001
                rec["wideband_error"] = f"{type(e).__name__}: {e}"[:300]
            rec["wideband_s"] = round(time.time() - t3, 1)
        for cand, v, rec, dst in judged:
            ok, bad = ST.eligible(v, hviews[c["id"]])
            rec["eligible"], rec["breaches"] = ok, bad
            emit(rec)
        scored = [(cand, v) for cand, v, _r, _d in judged if (cand in fin) or not a.wideband]
        best = ST.choose(scored, hviews[c["id"]])
        emit(dict(board=a.board, cell=c["id"], cand="choice", choice=best[0] if best else None,
                  cost_W=best[1] if best else None, human_cost_W=ST.cost_W(hviews[c["id"]]),
                  ratio=(best[1] / ST.cost_W(hviews[c["id"]])) if best and ST.cost_W(hviews[c["id"]]) else None,
                  n_candidates=len(pose_sets) * len(COPPER[a.copper]), n_judged=len(judged), n_final=len(fin)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
