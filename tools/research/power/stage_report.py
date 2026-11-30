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
TERMS = ("loss.loop_ac", "loss.loop", "loss.copper_ac", "loss.swnode", "overshoot.peak")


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


def _cell_terms(rec, cell):
    """{term: (typ, worst, open)} of one cell, summed over its observations of that term."""
    out = {}
    for tid, obs in ((rec.get("terms") or {}).get(cell) or {}).items():
        typ = sum(o["typ"] for o in obs if o.get("typ") is not None) if any(o.get("typ") is not None for o in obs) else None
        wor = sum(o["worst"] for o in obs if o.get("worst") is not None) if any(o.get("worst") is not None for o in obs) else None
        out[tid] = (typ, wor, any(o.get("open") for o in obs))
    return out


def cell_table(rec):
    """{cell source: dict(state, L, R, terms)}"""
    t = {}
    for c in rec.get("cells") or []:
        src = c["source"]
        t[src] = dict(state=c["state"], L_loop_nH=c.get("L_loop_nH"), R_loop_mohm=c.get("R_loop_mohm"),
                      ov=(c.get("overshoot_V") or {}).get("worst"), terms=_cell_terms(rec, src))
    return t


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
    """Geometric-mean ratio over boards with a bootstrap 95 % interval (infinities clipped at the finite max x 10)."""
    fin = [r for r in ratios if r is not None and 0 < r < math.inf]
    if not fin:
        return None
    hi = max(fin) * 10
    lo = min(fin) / 10
    xs = [min(max(r, lo), hi) for r in ratios if r is not None]
    lg = [math.log(x) for x in xs]
    rnd = random.Random(seed)
    m = sum(lg) / len(lg)
    bs = sorted(sum(rnd.choice(lg) for _ in lg) / len(lg) for _ in range(n))
    return dict(n=len(lg), gmean=round(math.exp(m), 3), lo=round(math.exp(bs[int(0.025 * n)]), 3),
                hi=round(math.exp(bs[int(0.975 * n)]), 3))


def report(rows, ref="human", arm="85993b60"):
    by = {}
    for r in rows:
        by.setdefault(r["board"], {}).setdefault(r["arm"], []).append(r)
    cells, boards = [], []
    for board, arms in sorted(by.items()):
        if ref not in arms or arm not in arms:
            continue
        A = cell_table(arms[ref][0])
        for rb in arms[arm]:
            B = cell_table(rb)
            bsum = {t: [0.0, 0.0, False, False] for t in TERMS}
            for src, x in A.items():
                y = B.get(src)
                if y is None:
                    cells.append(dict(board=board, attempt=rb["attempt"], cell=src, missing=True))
                    continue
                oa = x["state"] not in ("ok",)
                ob = y["state"] not in ("ok",)
                row = dict(board=board, attempt=rb["attempt"], cell=src, state_ref=x["state"], state_arm=y["state"])
                for k in PRIMARY:
                    row[k] = _ratio(x[k], y[k], oa, ob)
                for t in TERMS:
                    ta, tb = x["terms"].get(t), y["terms"].get(t)
                    if ta is None or tb is None:
                        continue
                    o1, o2 = oa or ta[2], ob or tb[2]
                    row[t] = _ratio(ta[1], tb[1], o1, o2)
                    if ta[1] is not None:
                        bsum[t][0] += ta[1]
                    if tb[1] is not None:
                        bsum[t][1] += tb[1]
                    bsum[t][2] |= o1
                    bsum[t][3] |= o2
                    if t == "overshoot.peak":
                        bound = None
                        for o in ((rb.get("terms") or {}).get(src) or {}).get(t, []):
                            bound = o.get("bound") if o.get("bound") is not None else bound
                        row["over_bound_arm"] = bool(bound is not None and tb[1] is not None and tb[1] > bound)
                cells.append(row)
            boards.append(dict(board=board, attempt=rb["attempt"],
                               **{t: _ratio(v[0], v[1], v[2], v[3]) for t, v in bsum.items()}))
    summ = dict(cells=len(cells), boards=len({b["board"] for b in boards}),
                open_ref_only=sum(1 for c in cells if c.get("L_loop_nH") == 0.0),
                open_arm_only=sum(1 for c in cells if c.get("L_loop_nH") == math.inf),
                missing=sum(1 for c in cells if c.get("missing")),
                over_bound_arm=sum(1 for c in cells if c.get("over_bound_arm")))
    for k in PRIMARY + TERMS:
        v = [c[k] for c in cells if c.get(k) is not None]
        summ[f"cell_median.{k}"] = _median(v)
        summ[f"cell_over2x.{k}"] = sum(1 for x in v if x > 2)
    for t in TERMS:
        summ[f"board.{t}"] = _geo_ci([b[t] for b in boards])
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
