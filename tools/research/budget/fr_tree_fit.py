#!/usr/bin/env python3
# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fit a Freerouting work unit with tree work (haslam.route.freerouting FR_STEP_SHARE_TREE, FR_TREE_S) from
calibration runs: RUNS/<board>/{work,free}/freerouting.log and board.result.json, the log of a fork build that
prints "CAL pass items ms steps tree_nodes fill" every 50 connections (a calibration-only line, not in the fork),
work: work mode (bounded first pass), free: no work budget. Segments of one pass are fitted, as seconds less
FR_FILL_S x fill, to
    A  r' x work_scale(pins) x steps                 (main's form)
    B  r x work_scale(pins) x steps + tau x nodes    (FR_STEP_SHARE_TREE = r / RATES["fr_work"], FR_TREE_S = tau)
    C  a x steps + tau x nodes
and printed with each board's actual / model per mode.

    fr_tree_fit.py RUNS
"""
import glob, json, os, re, sys
import numpy as np
C = sys.argv[1] if len(sys.argv) > 1 else "runs"
FILL = 2.7e-4
def scale(p): return min(3.0, max(0.05, (p / 430.0) ** 1.43))
def pins_of(d):
    for f in glob.glob(d + "/*.result.json") + glob.glob(d + "/board.result.json"):
        try: return json.load(open(f))["board_statistics"]["items"]["pin_count"]
        except Exception: pass
    return None
rows = []
for b in sorted(os.listdir(C)):
    for mode in ("work", "free"):
        d = f"{C}/{b}/{mode}"
        log = d + "/freerouting.log"
        if not os.path.exists(log): continue
        pins = pins_of(d)
        if pins is None:
            m = re.search(r"(\d+) pins", open(log, errors="replace").read()); pins = int(m.group(1)) if m else None
        cal = [tuple(map(int, l.split()[1:7])) for l in open(log, errors="replace") if l.startswith("CAL ")]
        for a, c in zip(cal, cal[1:]):
            if a[0] != c[0]: continue          # same pass only
            dt = (c[2] - a[2]) / 1000.0
            rows.append((b, mode, a[0], pins, c[3] - a[3], c[4] - a[4], c[5] - a[5], dt))
print(len(rows), "segments from", len({r[0] for r in rows}), "boards")
rows = [r for r in rows if r[3]]   # a pin count (the run's result file)
print(len(rows), "segments with a pin count from", len({r[0] for r in rows}), "boards")

rows=[r for r in rows if r[4]>=0 and r[5]>=0 and r[6]>=0 and r[7]>0]
print(len(rows),"segments after dropping counter resets")
def fit(cols, name):
    X=np.array([[c(r) for c in cols] for r in rows],float); y=np.array([r[7]-FILL*r[6] for r in rows])
    coef,*_=np.linalg.lstsq(X,y,rcond=None)
    pred=X@coef
    print(f"{name}: coef {['%.3g'%c for c in coef]}  pooled R2 {1-((y-pred)**2).sum()/((y-y.mean())**2).sum():.3f}")
    out=[]
    for b in sorted({r[0] for r in rows}):
        for mode in ("work","free"):
            idx=[i for i,r in enumerate(rows) if r[0]==b and r[1]==mode]
            if idx: out.append(f"   {b[:30]:30} {mode:4} pins {rows[idx[0]][3]:5} segs {len(idx):3} actual {y[idx].sum():6.0f}s model {pred[idx].sum():6.0f}s ratio {y[idx].sum()/max(pred[idx].sum(),1e-9):.2f}")
    return coef, out
c1,o1=fit([lambda r: scale(r[3])*r[4]], "A steps*scale only (main's form)")
c2,o2=fit([lambda r: scale(r[3])*r[4], lambda r: r[5]], "B steps*scale + tree")
c3,o3=fit([lambda r: r[4], lambda r: r[5]], "C steps + tree (no scale)")
print("\n".join(o1)); print("---B"); print("\n".join(o2)); print("---C"); print("\n".join(o3))
