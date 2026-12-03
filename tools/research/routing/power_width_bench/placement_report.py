# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Report of the haslam-placed arms (place_arm.py) on the power width bench: per arm x board, against a baseline arm.

    placement_report.py [--results DIR] [--seeds 1,2,3] [--portfolio hp+rwrz:1-6] > REPORT.md

Per run (metrics.json, placement.json, repair.json): neck mm, physics width fails (width_check's default verdict),
unrouted, DRC errors, hot loops (the brief's commutation cells and decap loops, pad-centre mm) and wall time.
Hot loop ratio: the run's loops over the bench hand placement's (`loops_before`); after power_repair the repaired
board's loops (repair.json `end`) over the placed board's (`ref_loops`) too. Pairings: hp vs the same router on the
hand placement; hpa, +rep vs hp with the same router (same board and seed). Rule (fixed before the run): an arm that
loses completion, adds DRC errors or lengthens a hot loop > 20 % is worse whatever its width.
Portfolio: for ARM and seeds A-B, per board the seed whose run is best by (unrouted, DRC errors, physics fails, neck
mm), against the single-seed runs (seeds in --seeds).
"""
from __future__ import annotations

import argparse
import ast
import json
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
BOARDS = ("buck_tssop", "dense_cross", "ldo_sot23", "obd_u301")
PAIRS = {"hp+rwrz": "rails_whole+rwr+z", "hp+ndce": "nd_corridor_end",
         "hpa+rwrz": "hp+rwrz", "hpa+ndce": "hp+ndce",
         "hp+rwrz+rep": "hp+rwrz", "hp+ndce+rep": "hp+ndce", "hpa+rwrz+rep": "hpa+rwrz"}


def _d(v):
    if isinstance(v, dict):
        return v
    try:
        return ast.literal_eval(v) if isinstance(v, str) else {}
    except (ValueError, SyntaxError):
        return {}


def run(d):
    m = json.loads((d / "metrics.json").read_text())
    if m.get("status") != "ok":
        return dict(status=m.get("status"))
    wc = m.get("width_check") or {}
    out = dict(status="ok", neck=float(m.get("neck_mm_total") or 0.0), fails=len(wc.get("fail") or []),
               unrouted=m.get("unrouted") or 0, errors=m.get("n_errors") or 0, wall=m.get("wall_s"))
    pj = d / "placement.json"
    if pj.exists():
        p = json.loads(pj.read_text())
        before = p.get("loops_before") or {}
        loops = dict(p.get("loops_after") or {})
        rj = d / "repair.json"
        rep = None
        if rj.exists():
            r = json.loads(rj.read_text())
            end = _d(r.get("end")).get("loops") or {}
            ref = r.get("ref_loops") or {}
            rep = max([end[k] / ref[k] for k in end if ref.get(k)] or [1.0])
            out["repair_kept"] = r.get("kept")
            for k, v in end.items():
                if k in loops:
                    loops[k] = v
        out["loop_vs_hand"] = max([loops[k] / before[k] for k in loops if before.get(k)] or [None]) \
            if before else None
        out["loop_repair"] = rep
        out["loops"] = loops
        out["moved_mm"] = p.get("displacement_mm")
    return out


def load(res, seeds):
    data = defaultdict(dict)            # (arm, board) -> {seed: run}
    for d in sorted(Path(res).glob("*/*/s*")):
        if not (d / "metrics.json").exists():
            continue
        arm, board, seed = d.parent.parent.name, d.parent.name, int(d.name[1:])
        data[(arm, board)][seed] = run(d)
    return data


def mean(xs):
    xs = [x for x in xs if x is not None]
    return sum(xs) / len(xs) if xs else None


def f(x, d=1):
    return "-" if x is None else f"{x:.{d}f}"


def key(r):
    return (r["unrouted"], r["errors"], r["fails"], r["neck"])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", default=str(HERE / "results"))
    ap.add_argument("--seeds", default="1,2,3")
    ap.add_argument("--portfolio", default="hp+rwrz:1-6")
    a = ap.parse_args(argv)
    seeds = [int(s) for s in a.seeds.split(",")]
    data = load(a.results, seeds)
    arms = sorted({k[0] for k in data}, key=lambda x: (x.startswith("h"), x))
    out = ["# Haslam-placed arms on the power width bench", "",
           f"Seeds {a.seeds}; neck mm and physics width fails are means over the seeds that finished (n).", "",
           "| arm | board | n | neck mm | phys fails | unrouted | DRC errors | hot loop max / hand | after repair | wall s |",
           "|---|---|---|---|---|---|---|---|---|---|"]
    for arm in arms:
        for b in BOARDS:
            rs = [data[(arm, b)].get(s) for s in seeds]
            ok = [r for r in rs if r and r.get("status") == "ok"]
            if not rs or not any(rs):
                continue
            out.append(f"| {arm} | {b} | {len(ok)}/{len(seeds)} | {f(mean([r['neck'] for r in ok]))} | "
                       f"{f(mean([r['fails'] for r in ok]))} | {sum(r['unrouted'] for r in ok)} | "
                       f"{sum(r['errors'] for r in ok)} | {f(max([r.get('loop_vs_hand') or 0 for r in ok] or [0]), 2) if any(r.get('loop_vs_hand') for r in ok) else '-'} | "
                       f"{f(max([r.get('loop_repair') or 0 for r in ok] or [0]), 2) if any(r.get('loop_repair') for r in ok) else '-'} | "
                       f"{f(mean([r['wall'] for r in ok]), 0)} |")
    out += ["", "## Paired (same board and seed): arm - baseline", "",
            "| arm | baseline | pairs | Δ neck mm (mean) | better / worse (0.5 mm band) | Δ phys fails | Δ unrouted | Δ DRC errors | hot loop > 1.2 x | verdict by the rule |",
            "|---|---|---|---|---|---|---|---|---|---|"]
    for arm, base in PAIRS.items():
        pairs = []
        for b in BOARDS:
            for s in seeds:
                x, y = data.get((arm, b), {}).get(s), data.get((base, b), {}).get(s)
                if x and y and x.get("status") == "ok" and y.get("status") == "ok":
                    pairs.append((b, s, x, y))
        if not pairs:
            continue
        dn = [x["neck"] - y["neck"] for _b, _s, x, y in pairs]
        better = sum(1 for d in dn if d < -0.5)
        worse = sum(1 for d in dn if d > 0.5)
        dfail = sum(x["fails"] - y["fails"] for *_, x, y in pairs)
        dun = sum(x["unrouted"] - y["unrouted"] for *_, x, y in pairs)
        derr = sum(x["errors"] - y["errors"] for *_, x, y in pairs)
        # hot loops: the arm's loops against its baseline's (hand placement: loop_vs_hand; else the ratio of the
        # two runs' loops on the same cells)
        hot = 0
        for _b, _s, x, y in pairs:
            lx, ly = x.get("loops") or {}, y.get("loops") or {}
            if ly:
                hot += any(ly.get(k) and lx[k] / ly[k] > 1.2 for k in lx)
            elif x.get("loop_vs_hand"):
                hot += x["loop_vs_hand"] > 1.2
        worse_rule = dun > 0 or derr > 0 or hot > 0
        verdict = "worse (rule)" if worse_rule else ("better" if better > worse and sum(dn) < 0 else
                                                      "worse" if worse > better and sum(dn) > 0 else "undecided")
        out.append(f"| {arm} | {base} | {len(pairs)} | {mean(dn):+.1f} | {better} / {worse} | {dfail:+d} | {dun:+d} | "
                   f"{derr:+d} | {hot} | {verdict} |")
    arm, rng = a.portfolio.split(":")
    lo, hi = (int(x) for x in rng.split("-"))
    out += ["", f"## Seed portfolio: {arm}, placement seeds {lo}-{hi}, best routed result per board", "",
            "| board | seeds run | best seed | best: unrouted, DRC, phys fails, neck mm | single seed (seeds in --seeds): mean neck, fails | worst single seed neck | hot loop max / hand of the best |",
            "|---|---|---|---|---|---|---|"]
    for b in BOARDS:
        rs = {s: r for s, r in data.get((arm, b), {}).items() if lo <= s <= hi and r.get("status") == "ok"}
        if not rs:
            continue
        s_best = min(rs, key=lambda s: key(rs[s]))
        r = rs[s_best]
        single = [rs[s] for s in seeds if s in rs]
        out.append(f"| {b} | {len(rs)} | {s_best} | {r['unrouted']}, {r['errors']}, {r['fails']}, {f(r['neck'])} | "
                   f"{f(mean([x['neck'] for x in single]))}, {f(mean([x['fails'] for x in single]))} | "
                   f"{f(max([x['neck'] for x in single] or [0]))} | {f(r.get('loop_vs_hand'), 2)} |")
    print("\n".join(out))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
