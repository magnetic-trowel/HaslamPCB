# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Does a placement-only room plan (haslam.place.cutflow) say where routing runs short?

Stored-data test, no routing. For each stored place-and-route run (output board + KiCad's routing DRC report):
  plan      cut demand from the dual route of the placement alone (copper not read);
  reality   cut demand from the board's routed tracks (cutflow.measured);
  outcome   the nets KiCad reports unconnected.
Per run it records
  A  net level: is a net left open? features: MST length, pins, overfull cuts on its planned path, worst planned
     utilization on its path; AUC within the run, and AUC against length-matched closed nets (+-25 %);
  B  cut level: does the plan's utilization pick the cuts the routed copper saturates (demand >= capacity)?
     controls: capacity alone (narrow gaps), Spearman of planned and routed demand;
  C  share of open and of closed nets whose planned path crosses an overfull cut.

Usage: roomplan_localize.py RESULTS_ROOT METHOD_ID8 OUT.jsonl [--jobs N] [--max-pads 1500] [--model edge]
       roomplan_localize.py --report OUT.jsonl
"""
from __future__ import annotations

import argparse
import concurrent.futures as cf
import glob
import gzip
import json
import os
import re
import statistics
import sys
import tempfile

import numpy as np


def auc(pos, neg):
    """P(pos > neg) + 0.5 P(tie); None when either side is empty."""
    if not len(pos) or not len(neg):
        return None
    pos, neg = np.asarray(pos, float), np.asarray(neg, float)
    allv = np.concatenate([pos, neg])
    order = allv.argsort(kind="mergesort")
    ranks = np.empty(len(allv))
    sv = allv[order]
    i = 0
    while i < len(sv):
        j = i
        while j + 1 < len(sv) and sv[j + 1] == sv[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2 + 1
        i = j + 1
    return float((ranks[:len(pos)].sum() - len(pos) * (len(pos) + 1) / 2) / (len(pos) * len(neg)))


def spearman(x, y):
    if len(x) < 5:
        return None
    rx, ry = np.argsort(np.argsort(x)), np.argsort(np.argsort(y))
    if rx.std() == 0 or ry.std() == 0:
        return None
    return float(np.corrcoef(rx, ry)[0, 1])


NET = re.compile(r"\[([^\]]*)\]")


def one(item):
    run, max_pads, model = item
    from haslam.board.kicad_file import load
    from haslam.place import cutflow
    out = dict(run=run, board=run.split("/boards/")[1].split("/")[0])
    try:
        rep = glob.glob(run + "/evals/*.routing-drc.json.gz")
        if not rep:
            return dict(out, skip="no report")
        drc = json.load(gzip.open(sorted(rep)[-1]))
        with tempfile.NamedTemporaryFile(suffix=".kicad_pcb") as tf:
            tf.write(gzip.open(run + "/output.kicad_pcb.gz").read())
            tf.flush()
            bd = load(tf.name, rules=True)
        g = cutflow.build(bd, model=model)
        if g is None:
            return dict(out, skip="no graph")
        if g.npad > max_pads:
            return dict(out, skip="pads", npad=g.npad)
        r = cutflow.route(g)
        m = cutflow.measured(bd, model=model)
        open_nets = set()
        nopen = 0
        for u in drc.get("unconnected_items", []):
            nopen += 1
            for it in u.get("items", []):
                mm = NET.search(it.get("description", ""))
                if mm:
                    open_nets.add(mm.group(1))
        dem, cap, paths = r["demand"], r["capacity"], r["paths"]
        over = dem > cap
        util = np.where(cap > 0, dem / np.maximum(cap, 1), np.where(dem > 0, 9.0, 0.0))
        V = g.V
        nets = {}
        for ci, (a, b) in enumerate(g.conns):
            n = g.conn_nets[ci]
            d = nets.setdefault(n, dict(len=0.0, pins=set(), nover=0, umax=0.0))
            d["len"] += float(np.hypot(*(V[a] - V[b])))
            d["pins"] |= {a, b}
            es = paths[ci]
            if es is not None and len(es):
                d["nover"] += int(over[es].sum())
                d["umax"] = max(d["umax"], float(util[es].max()))
        rows = [(n in open_nets, d["len"], len(d["pins"]), d["nover"], d["umax"]) for n, d in nets.items()]
        op = [x for x in rows if x[0]]
        cl = [x for x in rows if not x[0]]
        out.update(npad=g.npad, nsig=len(g.signal_layers), nopen=nopen, open_nets=len(open_nets),
                   open_planned=len(op), closed_planned=len(cl), ovfK=r["ovfK"], ovf_meas=m["ovf"],
                   open_zone=len(open_nets & g.zone_nets))
        feats = dict(len=1, pins=2, nover=3, umax=4)
        for k, i in feats.items():
            out["auc_" + k] = auc([x[i] for x in op], [x[i] for x in cl])
        # length-matched: each open net against closed nets within +-25 % of its MST length
        for k in ("nover", "umax"):
            i = feats[k]
            w = t = 0.0
            for x in op:
                for y in cl:
                    if 0.75 * x[1] <= y[1] <= 1.25 * x[1]:
                        t += 1
                        w += 1.0 if x[i] > y[i] else 0.5 if x[i] == y[i] else 0.0
            out["mauc_" + k] = w / t if t else None
            out["mpairs"] = t
        out["open_cross_over"] = sum(1 for x in op if x[3] > 0)
        out["closed_cross_over"] = sum(1 for x in cl if x[3] > 0)
        # cut level: plan against routed copper
        md = m["demand"]
        fin = cap > 0
        sat = (md >= cap) & (md > 0)
        used = (md > 0) | (dem > 0)
        out["ncut"] = int(len(cap))
        out["sat"] = int(sat.sum())
        out["auc_cut_plan"] = auc(util[sat], util[~sat & used])
        out["auc_cut_cap"] = auc(-cap[sat], -cap[~sat & used])
        out["rho_demand"] = spearman(dem[used], md[used])
        # of the cuts the plan calls overfull, how many does the copper saturate; and the reverse
        out["plan_over"] = int(over.sum())
        out["plan_over_sat"] = int((over & sat).sum())
        return out
    except Exception as e:  # noqa: BLE001 - a stored board that does not load is reported, not fatal
        return dict(out, skip=f"error: {type(e).__name__}: {e}"[:200])


def boot(vals, n=2000, seed=0):
    rng = np.random.default_rng(seed)
    v = np.asarray(vals, float)
    if not len(v):
        return (None, None, None)
    meds = [np.median(rng.choice(v, len(v))) for _ in range(n)]
    return float(np.median(v)), float(np.percentile(meds, 2.5)), float(np.percentile(meds, 97.5))


def report(path):
    rows = [json.loads(x) for x in open(path)]
    ok = [r for r in rows if "skip" not in r]
    print(f"runs {len(rows)}, measured {len(ok)}, skipped {len(rows) - len(ok)}")
    byb = {}
    for r in ok:
        byb.setdefault(r["board"], []).append(r)

    def per_board(key, cond=lambda r: True):
        vals = []
        for b, rs in byb.items():
            v = [r[key] for r in rs if r.get(key) is not None and cond(r)]
            if v:
                vals.append(statistics.mean(v))
        return vals

    has = lambda r: r["open_planned"] >= 3 and r["closed_planned"] >= 10   # noqa: E731
    print("\nA. net left open? within-run AUC, mean per board, median over boards [95 % board bootstrap], n boards")
    for k in ("auc_len", "auc_pins", "auc_nover", "auc_umax", "mauc_nover", "mauc_umax"):
        v = per_board(k, has)
        print(f"  {k:12s} {'%.3f [%.3f, %.3f]' % boot(v) if v else '-'}  n={len(v)}")
    for nm, c in (("2 layers", lambda r: has(r) and r["nsig"] <= 2), (">2 layers", lambda r: has(r) and r["nsig"] > 2)):
        for k in ("auc_len", "auc_umax", "mauc_umax"):
            v = per_board(k, c)
            print(f"  {nm:9s} {k:10s} {'%.3f [%.3f, %.3f]' % boot(v) if v else '-'}  n={len(v)}")
    print("\nB. which cuts does the routed copper saturate? within-run, per board")
    for k in ("auc_cut_plan", "auc_cut_cap", "rho_demand"):
        v = per_board(k)
        print(f"  {k:12s} {'%.3f [%.3f, %.3f]' % boot(v) if v else '-'}  n={len(v)}")
    po = sum(r["plan_over"] for r in ok)
    ps = sum(r["plan_over_sat"] for r in ok)
    sat = sum(r["sat"] for r in ok)
    print(f"  plan-overfull cuts {po}, of them saturated by copper {ps} ({ps / max(po, 1):.1%}); saturated cuts {sat},"
          f" of them plan-overfull {ps / max(sat, 1):.1%}")
    print("\nC. nets whose planned path crosses an overfull cut")
    a = sum(r["open_cross_over"] for r in ok)
    b = sum(r["open_planned"] for r in ok)
    c = sum(r["closed_cross_over"] for r in ok)
    d = sum(r["closed_planned"] for r in ok)
    print(f"  open nets {a}/{b} = {a / max(b, 1):.1%}; closed nets {c}/{d} = {c / max(d, 1):.1%}")
    oz = sum(r["open_zone"] for r in ok)
    on = sum(r["open_nets"] for r in ok)
    print(f"  open nets that are zone nets (not planned): {oz}/{on}")
    wo = [r for r in ok if r["nopen"] > 0]
    print(f"  runs with opens {len(wo)}/{len(ok)}; of them plan overflow 0: {sum(1 for r in wo if r['ovfK'] == 0)}")
    cl = [r for r in ok if r["nopen"] == 0]
    print(f"  clean runs {len(cl)}; of them plan overflow > 0: {sum(1 for r in cl if r['ovfK'] > 0)}")
    print(f"  routed copper over capacity (measured overflow > 0): {sum(1 for r in ok if r['ovf_meas'] > 0)}/{len(ok)} runs")


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("args", nargs="*")
    ap.add_argument("--report")
    ap.add_argument("--jobs", type=int, default=8)
    ap.add_argument("--max-pads", type=int, default=1500)
    ap.add_argument("--model", default="edge")
    a = ap.parse_args(argv)
    if a.report:
        return report(a.report)
    root, mid, outp = a.args
    runs = sorted(glob.glob(f"{root}/boards/*/runs/*.{mid}.a*"))
    with open(outp, "w") as f, cf.ProcessPoolExecutor(a.jobs) as ex:
        for r in ex.map(one, [(r, a.max_pads, a.model) for r in runs], chunksize=2):
            f.write(json.dumps(r) + "\n")
            f.flush()
    report(outp)


if __name__ == "__main__":
    sys.exit(main())
