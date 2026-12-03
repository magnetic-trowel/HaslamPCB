# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M3 A/B: stage watts and routing guards of treatment arms against a control, paired per board and seed.

    m3_compare.py --scores 'DIR/*.jsonl' --results EXP/results.csv --control 85993b60 --arm NAME=METHOD_PREFIX ...

--scores: stage_scoreboard.py lines (one evaluator, the stated-load facts) of the control's and the arms' runs;
--results: haslamres exp report's results.csv (routing: clean, unconnected, errors, errors_by_type, cpu_s).
Per arm against the control:
- stage watts: per (board, seed, cell) closed in both, log(arm cost_W / control cost_W); geometric mean ratio with a
  95 % bootstrap CI over boards (cells and seeds of a board resampled together); cells open in the arm but closed in
  the control (and the reverse) counted apart; limit u worse than the control's (any limit, beyond 0) counted;
- routing: cp1 (clean share, seed 0), cpk (any seed clean), unconnected and DRC errors summed, errors by type,
  CPU-h; paired differences per board and seed with a 95 % bootstrap CI over boards.
Prints a markdown table; the gate is applied by the reader against PLAN.md (no thresholds here).
"""
import argparse
import csv
import glob
import json
import math
import random
import sys
from collections import defaultdict


def boot(per_board, n=2000, seed=0):
    """Mean of per-board values and its 95 % bootstrap CI (boards resampled)."""
    vals = [v for v in per_board.values() if v is not None]
    if not vals:
        return None, None, None
    rng = random.Random(seed)
    m = sum(vals) / len(vals)
    bs = sorted(sum(rng.choice(vals) for _ in vals) / len(vals) for _ in range(n))
    return m, bs[int(0.025 * n)], bs[int(0.975 * n) - 1]


def load_scores(pattern):
    out = {}
    for f in glob.glob(pattern):
        for line in open(f):
            r = json.loads(line)
            if r.get("error"):
                continue
            out[(r["board"], str(r["arm"]), str(r["attempt"]))] = r.get("cells") or {}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--scores", required=True)
    ap.add_argument("--results", required=True)
    ap.add_argument("--control", required=True, help="method id prefix of the control")
    ap.add_argument("--arm", action="append", required=True, help="NAME=METHOD_PREFIX")
    a = ap.parse_args(argv)
    sc = load_scores(a.scores)
    rows = list(csv.DictReader(open(a.results)))

    def runs(prefix):
        return {(r["board"], r["attempt"]): r for r in rows if r["method_id"].startswith(prefix)}

    def cells(prefix):
        return {(b, at): c for (b, arm, at), c in sc.items() if arm.split(":")[0].startswith(prefix)}

    ctl_r, ctl_c = runs(a.control), cells(a.control)
    print("| arm | stage watts ratio (geo mean, 95 % CI) | cells | open: arm only / control only | limits worse | "
          "cp1 | cpk | unconnected | DRC errors | d unconnected / run (CI) | d errors / run (CI) | CPU-h |")
    print("|---|---|---|---|---|---|---|---|---|---|---|---|")
    for spec in [("control", a.control)] + [tuple(x.split("=", 1)) for x in a.arm]:
        name, pre = spec
        ar, ac = runs(pre), cells(pre)
        lr, n, open_a, open_c, worse = defaultdict(list), 0, 0, 0, 0
        for key, cc in ctl_c.items():
            ca = ac.get(key)
            if ca is None:
                continue
            for cid, v in cc.items():
                w = ca.get(cid) or {}
                wc, wa = v.get("cost_W"), w.get("cost_W")
                if wc is None and wa is not None:
                    open_c += 1
                elif wa is None and wc is not None:
                    open_a += 1
                elif wa and wc:
                    lr[key[0]].append(math.log(wa / wc))
                    n += 1
                    lu, lc = w.get("limit_u") or {}, v.get("limit_u") or {}
                    worse += any(lu.get(k, 0) > lc.get(k, 0) for k in lc)
        m, lo, hi = boot({b: sum(x) / len(x) for b, x in lr.items()})
        geo = f"{math.exp(m):.3f} [{math.exp(lo):.3f}, {math.exp(hi):.3f}]" if m is not None else "—"
        du, de = defaultdict(list), defaultdict(list)
        for key, r in ar.items():
            c = ctl_r.get(key)
            if c:
                du[key[0]].append(float(r["unconnected"] or 0) - float(c["unconnected"] or 0))
                de[key[0]].append(float(r["errors"] or 0) - float(c["errors"] or 0))
        fu = boot({b: sum(x) / len(x) for b, x in du.items()})
        fe = boot({b: sum(x) / len(x) for b, x in de.items()})
        clean0 = [r["clean"] == "True" for (b, at), r in ar.items() if at == "0"]
        anyc = defaultdict(bool)
        for (b, at), r in ar.items():
            anyc[b] |= r["clean"] == "True"
        fmt = lambda t: f"{t[0]:+.2f} [{t[1]:+.2f}, {t[2]:+.2f}]" if t[0] is not None else "—"
        print(f"| {name} | {geo} | {n} | {open_a} / {open_c} | {worse} | "
              f"{sum(clean0) / max(1, len(clean0)):.3f} | {sum(anyc.values()) / max(1, len(anyc)):.3f} | "
              f"{sum(float(r['unconnected'] or 0) for r in ar.values()):.0f} | "
              f"{sum(float(r['errors'] or 0) for r in ar.values()):.0f} | {fmt(fu)} | {fmt(fe)} | "
              f"{sum(float(r['cpu_s'] or 0) for r in ar.values()) / 3600:.1f} |")
    print("\nDRC errors by type (summed over runs):")
    for spec in [("control", a.control)] + [tuple(x.split("=", 1)) for x in a.arm]:
        tot = defaultdict(int)
        for r in runs(spec[1]).values():
            for k, v in (json.loads(r["errors_by_type"]) if r.get("errors_by_type", "").startswith("{") else {}).items():
                tot[k] += int(v)
        print(f"- {spec[0]}: " + ", ".join(f"{k} {v}" for k, v in sorted(tot.items())) if tot else f"- {spec[0]}: none")
    return 0


if __name__ == "__main__":
    sys.exit(main())
