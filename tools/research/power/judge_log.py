# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""PST17 judge log: every judged power-stage candidate (and the human board of each cell) as one dataset row:
rasterised per-layer copper of the stage window (KiCad's own fill) + part masks + scalar features -> judged targets.

    judge_log.py build OUT_DIR RUN_DIR [RUN_DIR ...] [--jobs 8] [--pitch 0.25] [--margin 3]
    judge_log.py table OUT_DIR            # print the dataset's size per group

Input: the P2 drivers' output (tools/research/power/p2_stage.py): per run dir `<board>.<mode>.jsonl` (one line per
candidate) and `<board>.<mode>/<cell>-<cand>.kicad_pcb` (each judged candidate). The human board is read from the
corpus (HASLAM_CORPUS). The last line of a (cell, cand) wins (re-run drivers append).

Output (OUT_DIR, not committed):
- `rows.jsonl`: one line per judged candidate: key (run, board, mode, cell, cand), group = run|board|cell (candidates
  of one group are judged against the same human board by the same evaluator, so their targets compare), human flag,
  `x` (scalar features, `features()`), `y` (targets, `targets()`), raster file and frame.
- `rasters/<key>.npz`: `copper` uint8 [layer, role, ny, nx] (roles ROLES: the cell's vin, sw, gnd, vout nets and every
  other net), `vias` uint8 [role, ny, nx], `parts` uint8 [2, ny, nx] (stage members' courtyards on the cell's layer and
  the opposite one), frame (x0, y0, pitch). One frame per (board, cell): the human stage region (haslam.stage.copper
  .region_of) grown by `margin`, so every candidate of a cell is rastered on the same pixels.
- `cells/<board>.json`: the brief's commutation cells of the human board (cached).

Targets (y, all at the typical point): cost_W, the PST2 cell cost terms, L_loop_nH, R_loop_mohm, overshoot_V, and
log10 of each limit u (overshoot, pickup, cable_cm, temp.junction, radiated where judged). Features never use a
target (the quote is the fast model's, recorded before the full evaluator ran).
"""
from __future__ import annotations

import argparse
import glob
import json
import math
import os
import sys
import traceback
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

CORPUS = Path(os.environ.get("HASLAM_CORPUS", Path.home() / "haslam-boards"))
ROLES = ("vin", "sw", "gnd", "vout", "other")
COST_TERMS = ("loss.loop", "loss.loop_ac", "loss.copper_ac", "loss.swnode")
LIMITS = ("overshoot.rating", "overshoot", "pickup", "cable_cm", "temp.junction", "radiated", "supply")
COPPER_KEYS = ("margin", "sw_scale", "n_vias", "bias")


# ----------------------------------------------------------------------------- discovery
def discover(run_dirs):
    """[record]: the last line per (run, board, mode, cell, cand) of every judged candidate and human view."""
    out = {}
    for rd in run_dirs:
        run = Path(rd).name
        for f in sorted(glob.glob(os.path.join(rd, "*.jsonl"))):
            stem = Path(f).name[:-len(".jsonl")]
            board, mode = stem.rsplit(".", 1)
            for line in open(f):
                try:
                    r = json.loads(line)
                except ValueError:
                    continue
                cand = r.get("cand")
                if cand == "human":
                    if r.get("cost_W") is None:
                        continue
                    path = str(CORPUS / "boards" / board / "board.kicad_pcb")
                elif r.get("drc_ok") and r.get("cost_W") is not None:
                    path = os.path.join(rd, stem, f"{r['cell'].replace(':', '_')}-{cand}.kicad_pcb")
                else:
                    continue
                if not os.path.exists(path):
                    continue
                key = (run, board, mode, r["cell"], cand)
                out[key] = dict(r, run=run, mode=mode, path=path)
    return [dict(v, key="|".join(k)) for k, v in sorted(out.items())]


def group_of(rec):
    return f"{rec['run']}|{rec['board']}|{rec['cell']}"


# ----------------------------------------------------------------------------- targets and features
def _log10(v):
    return math.log10(v) if v is not None and v > 0 else None


def targets(rec):
    """{name: value} of the judged terms (None where not judged)."""
    row = rec.get("cell_row") or {}
    ov = row.get("overshoot_V")
    y = dict(cost_W=rec.get("cost_W"), L_loop_nH=row.get("L_loop_nH"), R_loop_mohm=row.get("R_loop_mohm"),
             overshoot_V=ov.get("typ") if isinstance(ov, dict) else ov)
    ct = rec.get("cost_terms") or {}
    for t in COST_TERMS:
        vs = ct.get(t)
        y[t] = sum(vs) if vs else None
    lu = rec.get("limit_u") or {}
    for k in LIMITS:
        y[f"log_u.{k}"] = _log10(lu.get(k))
    return y


def scalar_features(rec, roles_of_net):
    """Features known before the full judge: the cell quote, copper parameters, part moves, synth record."""
    q = rec.get("quote") or {}
    cp = rec.get("copper") or {}
    syn = rec.get("synth") or {}
    moved = rec.get("moved") or {}
    x = dict(quote_L_nH=q.get("L_nH") if q.get("state") == "ok" else None,
             quote_R_mohm=q.get("R_mohm") if q.get("state") == "ok" else None)
    x["log_quote_L"], x["log_quote_R"] = _log10(x["quote_L_nH"]), _log10(x["quote_R_mohm"])
    for k in COPPER_KEYS:
        x[f"cp.{k}"] = cp.get(k)
    x["moved_sum_mm"] = float(sum(moved.values())) if rec.get("cand") != "human" else 0.0
    x["moved_n"] = float(len(moved))
    x["moved_max_mm"] = float(max(moved.values())) if moved else 0.0
    x["synth.region_mm2"] = syn.get("region_mm2")
    x["synth.vias_added"] = (syn.get("added") or {}).get("vias")
    x["synth.tracks_removed"] = (syn.get("removed") or {}).get("tracks")
    x["synth.forced_vias"] = syn.get("forced_vias")
    x["synth.kept_human"] = 1.0 if rec.get("synth_first") else 0.0
    for role in ROLES[:4]:
        x[f"synth.area.{role}"] = None
    for net, a in (syn.get("area_mm2") or {}).items():
        role = roles_of_net.get(net)
        if role and role != "other":
            x[f"synth.area.{role}"] = a
    return x


def raster_features(R, pitch, layers, cell_layer):
    """Copper areas and overlaps from the raster (mm2, counts)."""
    a = pitch * pitch
    x = {}
    cu, vias, parts = R["copper"], R["vias"], R["parts"]
    li = layers.index(cell_layer) if cell_layer in layers else 0
    for k, role in enumerate(ROLES):
        x[f"ras.area.own.{role}"] = float(cu[li, k].sum() * a)
        x[f"ras.area.other_layers.{role}"] = float(sum(cu[j, k].sum() for j in range(len(layers)) if j != li) * a)
        x[f"ras.vias.{role}"] = float(vias[k].sum() * a)
    sw = cu[li, 1].astype(bool)
    under = np.zeros_like(sw)
    for j in range(len(layers)):
        if j != li:
            under |= cu[j, 2].astype(bool)
    x["ras.gnd_under_sw"] = float((sw & under).sum() * a)
    x["ras.gnd_under_parts"] = float((parts[0].astype(bool) & under).sum() * a)
    x["ras.parts_own"] = float(parts[0].sum() * a)
    # loop compactness: distance between the vin and gnd copper centroids on the cell's layer
    def cen(m):
        ys, xs = np.nonzero(m)
        return (xs.mean() * pitch, ys.mean() * pitch) if len(xs) else None
    cv, cg, cs = cen(cu[li, 0]), cen(cu[li, 2]), cen(cu[li, 1])
    x["ras.d_vin_gnd_mm"] = math.dist(cv, cg) if cv and cg else None
    x["ras.d_sw_gnd_mm"] = math.dist(cs, cg) if cs and cg else None
    return x


# ----------------------------------------------------------------------------- rasters
def _cell_dicts(board_id, cache_dir):
    """{cell id: cell dict} of the human board's brief (cached)."""
    p = Path(cache_dir) / f"{board_id}.json"
    if p.exists():
        return json.loads(p.read_text())
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    b = load(CORPUS / "boards" / board_id / "board.kicad_pcb")
    br = build(b, facts=False)
    cells = {s["id"]: s for s in br.get("structures") or [] if s.get("kind") == "commutation_cell"}
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(cells, default=str))
    return cells


def frame_of(board, cell, margin, pitch):
    """(x0, y0, nx, ny, pitch): the stage region's bounding box grown by `margin`."""
    from haslam.stage.copper import region_of, stage_info
    R = region_of(board, stage_info(board, cell), margin)
    x0, y0, x1, y1 = R.bounds
    nx, ny = int(math.ceil((x1 - x0) / pitch)), int(math.ceil((y1 - y0) / pitch))
    return (x0, y0, nx, ny, pitch)


def raster(path, cell, frame, fills=None):
    """Rasters of the board at `path` in `frame` (see the module doc) and the layer list."""
    from shapely import box, contains_xy
    from shapely.geometry import Point
    from haslam.board.kicad_file import load
    from haslam.board import transform
    from haslam.route.critical_recheck import fills_of, pad_poly
    from haslam.stage.copper import _track_geom, stage_info
    b = load(path)
    info = stage_info(b, cell)
    layers = list(b.stackup.copper) if b.stackup else ["F.Cu", "B.Cu"]
    x0, y0, nx, ny, h = frame
    W = box(x0, y0, x0 + nx * h, y0 + ny * h)
    xs = x0 + (np.arange(nx) + 0.5) * h
    ys = y0 + (np.arange(ny) + 0.5) * h
    X, Y = np.meshgrid(xs, ys)
    X, Y = X.ravel(), Y.ravel()
    role = {info["vin"]: 0, info["sw"]: 1, info["gnd"]: 2, info["vout"]: 3}
    role.pop(None, None)
    geoms = {}                                  # (layer, role) -> [geom]

    def add(layer, net, g):
        if layer in layers and g is not None and not g.is_empty and g.intersects(W):
            geoms.setdefault((layers.index(layer), role.get(net, 4)), []).append(g.intersection(W))
    fills = fills_of(path) if fills is None else fills
    for net, by_layer in fills.items():
        for l, polys in by_layer.items():
            for g in polys:
                add(l, net, g)
    for t in b.tracks:
        add(t.layer, t.net, _track_geom(t))
    for fp in b.footprints:
        for p in fp.pads:
            if not p.net:
                continue
            for l in p.layers or []:
                if l in layers:
                    try:
                        add(l, p.net, pad_poly(fp, p, l))
                    except Exception:  # noqa: BLE001 - an odd padstack: its pad is left out of the raster
                        pass
    cu = np.zeros((len(layers), len(ROLES), ny, nx), np.uint8)
    from shapely.ops import unary_union
    for (li, ri), gs in geoms.items():
        cu[li, ri] = contains_xy(unary_union(gs), X, Y).reshape(ny, nx)
    vias = np.zeros((len(ROLES), ny, nx), np.uint8)
    vg = {}
    for v in b.vias:
        g = Point(v.x, v.y).buffer(max(v.size / 2, h / 2))
        if g.intersects(W):
            vg.setdefault(role.get(v.net, 4), []).append(g)
    for ri, gs in vg.items():
        vias[ri] = contains_xy(unary_union(gs), X, Y).reshape(ny, nx)
    parts = np.zeros((2, ny, nx), np.uint8)
    own = []
    opp = []
    for fp in info["fps"]:
        c = transform.courtyard(fp, which="extent")
        polys = list(c) if c else [pad_poly(fp, p) for p in fp.pads]
        (own if fp.side == ("F" if info["layer"] == "F.Cu" else "B") else opp).extend(polys)
    for k, gs in enumerate((own, opp)):
        if gs:
            parts[k] = contains_xy(unary_union(gs), X, Y).reshape(ny, nx)
    roles_of_net = {n: ROLES[r] for n, r in role.items()}
    return dict(copper=cu, vias=vias, parts=parts), layers, info["layer"], roles_of_net


# ----------------------------------------------------------------------------- build
def _one(args):
    rec, cell, frame, out_dir = args
    fn = Path(out_dir) / "rasters" / (rec["key"].replace("|", "__").replace(":", "_") + ".npz")
    try:
        if fn.exists():
            z = np.load(fn, allow_pickle=False)
            R = dict(copper=z["copper"], vias=z["vias"], parts=z["parts"])
            layers, cell_layer = list(z["layers"]), str(z["cell_layer"])
            roles_of_net = json.loads(str(z["roles"]))
        else:
            R, layers, cell_layer, roles_of_net = raster(rec["path"], cell, frame)
            np.savez_compressed(fn, frame=np.array(frame, float), layers=np.array(layers), cell_layer=cell_layer,
                                roles=json.dumps(roles_of_net), **R)
        x = scalar_features(rec, roles_of_net)
        x.update(raster_features(R, frame[4], layers, cell_layer))
        return dict(key=rec["key"], group=group_of(rec), run=rec["run"], board=rec["board"], mode=rec["mode"],
                    cell=rec["cell"], cand=rec["cand"], human=rec["cand"] == "human", eligible=rec.get("eligible"),
                    copper=rec.get("copper"), moved=rec.get("moved"), raster=str(fn), frame=list(frame), layers=layers, x=x, y=targets(rec))
    except Exception as e:  # noqa: BLE001
        return dict(key=rec["key"], error=f"{type(e).__name__}: {e}"[:300], tb=traceback.format_exc()[-600:])


def build(out_dir, run_dirs, jobs=8, pitch=0.25, margin=3.0, log=print):
    from haslam.board.kicad_file import load
    out_dir = Path(out_dir)
    (out_dir / "rasters").mkdir(parents=True, exist_ok=True)
    recs = discover(run_dirs)
    log(f"{len(recs)} records ({sum(r['cand'] == 'human' for r in recs)} human views)")
    frames, tasks = {}, []
    for rec in recs:
        cells = _cell_dicts(rec["board"], out_dir / "cells")
        cell = cells.get(rec["cell"])
        if cell is None:
            log(f"skip {rec['key']}: cell not in the human brief")
            continue
        fk = (rec["board"], rec["cell"])
        if fk not in frames:
            frames[fk] = frame_of(load(CORPUS / "boards" / rec["board"] / "board.kicad_pcb"), cell, margin, pitch)
        tasks.append((rec, cell, frames[fk], str(out_dir)))
    rows, bad = [], []
    with ProcessPoolExecutor(max_workers=jobs) as ex:
        for r in ex.map(_one, tasks):
            (bad if "error" in r else rows).append(r)
    with open(out_dir / "rows.jsonl", "w") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    with open(out_dir / "errors.jsonl", "w") as fh:
        for r in bad:
            fh.write(json.dumps(r) + "\n")
    log(f"{len(rows)} rows, {len(bad)} errors -> {out_dir}")
    return rows


def load_rows(out_dir, judged_only=False):
    rows = [json.loads(l) for l in open(Path(out_dir) / "rows.jsonl")]
    return [r for r in rows if not (judged_only and r["human"])]


def main(argv=None):
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    b = sp.add_parser("build")
    b.add_argument("out")
    b.add_argument("runs", nargs="+")
    b.add_argument("--jobs", type=int, default=8)
    b.add_argument("--pitch", type=float, default=0.25)
    b.add_argument("--margin", type=float, default=3.0)
    t = sp.add_parser("table")
    t.add_argument("out")
    a = ap.parse_args(argv)
    if a.cmd == "build":
        build(a.out, a.runs, a.jobs, a.pitch, a.margin)
    else:
        from collections import Counter
        rows = load_rows(a.out)
        c = Counter((r["group"], r["human"]) for r in rows)
        for (g, h), n in sorted(c.items()):
            print(f"{n:4d} {'human' if h else 'cand '} {g}")
        print(f"{len(rows)} rows, {sum(not r['human'] for r in rows)} candidates, "
              f"{len({r['board'] for r in rows})} boards, {len({r['group'] for r in rows})} groups")
    return 0


if __name__ == "__main__":
    sys.exit(main())
