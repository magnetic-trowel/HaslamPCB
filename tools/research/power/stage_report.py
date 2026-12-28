# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Converter scoreboard report (PST6): pair every cell of an arm with the same cell of a reference arm (default: the
human layout) from stage_scoreboard.py output, and give per-cell ratios and board-level ratios with bootstrap CIs.

    stage_report.py OUT_DIR_OR_JSONL... [--ref human] [--arm 85993b60] [--json report.json]

Rules (PST6): one evaluator for both arms (the files must come from one stage_scoreboard code version); a cell open
in one arm only ranks worst for that arm (ratio inf or 0) and is counted, never dropped; terms are compared at their
worst corner (the hard-limit view) and typical point; hard-limit breaches (overshoot above its bound) are counted.
"""
import argparse
import glob
import json
import math
import os
import random
import sys

PRIMARY = ("L_loop_nH", "R_loop_mohm")
TERMS = ("loss.loop", "loss.loop_ac", "loss.copper_ac", "loss.swnode")
LIMITS = ("overshoot.rating", "overshoot", "temp.junction", "pickup", "supply", "radiated", "cable_cm")


def load(paths):
    rows = []
    for p in paths:
        fs = sorted(glob.glob(os.path.join(p, "*.jsonl"))) if os.path.isdir(p) else [p]
        for f in fs:
            for line in open(f):
                r = json.loads(line)
                if "error" not in r:
                    rows.append(r)
    return rows


def _ratio(a, b, open_a, open_b):
    if open_a and open_b:
        return None
    if open_b:
        return math.inf
    if open_a:
        return 0.0
    if a is None or b is None or a <= 0:
        return None
    return b / a


def _median(xs):
    xs = sorted(xs)
    return xs[len(xs) // 2] if xs else None


def _geo_ci(ratios, n=2000, seed=1):
    """Geometric-mean ratio with a bootstrap 95 % interval (infinities clipped at the finite max x 10)."""
    fin = [r for r in ratios if r is not None and 0 < r < math.inf]
    if not fin:
        return None
    hi, lo = max(fin) * 10, min(fin) / 10
    lg = [math.log(min(max(r, lo), hi)) for r in ratios if r is not None]
    rnd = random.Random(seed)
    bs = sorted(sum(rnd.choice(lg) for _ in lg) / len(lg) for _ in range(n))
    return dict(n=len(lg), gmean=round(math.exp(sum(lg) / len(lg)), 3), lo=round(math.exp(bs[int(0.025 * n)]), 3),
                hi=round(math.exp(bs[int(0.975 * n)]), 3))


def _open(v):
    return (v.get("cell_row") or {}).get("state") not in ("ok",)


def report(rows, ref="human", arm="85993b60"):
    by = {}
    for r in rows:
        by.setdefault(r["board"], {}).setdefault(r["arm"], []).append(r)
    cells, boards = [], []
    for board, arms in sorted(by.items()):
        if ref not in arms or arm not in arms:
            continue
        A = arms[ref][0].get("cells") or {}
        for rb in arms[arm]:
            B = rb.get("cells") or {}
            sa = sb = 0.0
            oa = ob = False
            for cid, x in A.items():
                y = B.get(cid)
                if y is None:
                    cells.append(dict(board=board, attempt=rb["attempt"], cell=cid, missing=True))
                    continue
                o1, o2 = _open(x), _open(y)
                row = dict(board=board, attempt=rb["attempt"], cell=cid, open_ref=o1, open_arm=o2)
                for k in PRIMARY:
                    row[k] = _ratio((x.get("cell_row") or {}).get(k), (y.get("cell_row") or {}).get(k), o1, o2)
                row["cost_W"] = _ratio(x.get("cost_W"), y.get("cost_W"), o1 or x.get("cost_W") is None,
                                       o2 or y.get("cost_W") is None)
                for t in TERMS:
                    ta, tb = (x.get("cost_terms") or {}).get(t), (y.get("cost_terms") or {}).get(t)
                    if ta and tb and None not in ta and None not in tb:
                        row[t] = _ratio(sum(ta), sum(tb), o1, o2)
                for k in LIMITS:
                    ua, ub = (x.get("limit_u") or {}).get(k), (y.get("limit_u") or {}).get(k)
                    row[f"u.{k}"] = (ua, ub)
                cells.append(row)
                oa |= o1 or x.get("cost_W") is None
                ob |= o2 or y.get("cost_W") is None
                sa += x.get("cost_W") or 0.0
                sb += y.get("cost_W") or 0.0
            boards.append(dict(board=board, attempt=rb["attempt"], cost_W=_ratio(sa, sb, oa, ob)))
    summ = dict(cells=len(cells), boards=len({b["board"] for b in boards}),
                open_ref_only=sum(1 for c in cells if c.get("open_ref") and not c.get("open_arm")),
                open_arm_only=sum(1 for c in cells if c.get("open_arm") and not c.get("open_ref")),
                missing=sum(1 for c in cells if c.get("missing")))
    for k in PRIMARY + ("cost_W",) + TERMS:
        v = [c[k] for c in cells if c.get(k) is not None]
        summ[f"cell_median.{k}"] = _median(v)
        summ[f"cell_over2x.{k}"] = sum(1 for x in v if x > 2)
        summ[f"cell_n.{k}"] = len(v)
    for k in LIMITS:
        pairs = [c[f"u.{k}"] for c in cells if c.get(f"u.{k}") and None not in c[f"u.{k}"]]
        summ[f"limit.{k}"] = dict(n=len(pairs), ref_over1=sum(1 for a, _ in pairs if a > 1),
                                  arm_over1=sum(1 for _, b in pairs if b > 1),
                                  arm_worse=sum(1 for a, b in pairs if b > max(1.0, a)))
    summ["board.cost_W"] = _geo_ci([b["cost_W"] for b in boards])
    return dict(summary=summ, cells=cells, boards=boards)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("paths", nargs="+")
    ap.add_argument("--ref", default="human")
    ap.add_argument("--arm", default="85993b60")
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    rep = report(load(a.paths), a.ref, a.arm)
    for k, v in rep["summary"].items():
        print(f"{k}: {v}")
    if a.json:
        json.dump(rep, open(a.json, "w"), indent=1, default=str)


if __name__ == "__main__":
    sys.exit(main())
