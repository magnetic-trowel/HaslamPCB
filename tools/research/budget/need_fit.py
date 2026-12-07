# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fit each stage's natural need (the work it does when it stops on its own, not on its budget) against board size.

  need_fit.py PROFILE.json [--arm t4] [--q 0.95]

PROFILE.json: stage_profile.py's rows. Only runs where the stage stopped by itself count (the placer on its planned
moves, Freerouting on STAGNATION or COMPLETED, the repair rounds on anything but the clock), from the arm with the
largest budget (default t4: 4x the staged budget, where 2 of 153 router runs still hit their budget). Model: log need
= log a + b log size, least squares; the budget is the need at quantile q of the residuals (default 0.95: the stage's
need is covered on 95 % of boards of that size), so a stage that has converged stops early and only the slowest 5 %
reach the ceiling. Prints the haslam.budget.NEEDS rows."""
import argparse, json, math

STAGES = {  # stage: (size feature, seconds column, the run stopped by itself)
    "place": ("fps", "place_s", lambda r: r["anneal"] != "clock"),
    "router": ("pads", "router_s", lambda r: r["ar"] in ("STAGNATION", "COMPLETED")),
    "repair": ("pads", "repair_s", lambda r: r["repair"] != "time"),
}


def fit(pts, q):
    n = len(pts)
    mx, my = sum(x for x, _ in pts) / n, sum(y for _, y in pts) / n
    b = sum((x - mx) * (y - my) for x, y in pts) / sum((x - mx) ** 2 for x, _ in pts)
    a = my - b * mx
    res = sorted(y - (a + b * x) for x, y in pts)
    r2 = 1 - sum(e * e for e in res) / sum((y - my) ** 2 for _, y in pts)
    return dict(n=n, coef=math.exp(a), exp=b, r2=r2, q_log=res[min(n - 1, int(q * n))])


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("profile"), ap.add_argument("--arm", default="t4"), ap.add_argument("--q", type=float, default=0.95)
    a = ap.parse_args(argv)
    rows = [r for r in json.load(open(a.profile)) if r["arm"] == a.arm]
    for r in rows:
        r["repair_s"] = (r["route_s"] or 0) - (r["router_s"] or 0)
    for stage, (feat, col, natural) in STAGES.items():
        pts = [(math.log(r[feat]), math.log(r[col])) for r in rows if natural(r) and r.get(feat) and (r.get(col) or 0) > 0]
        f = fit(pts, a.q)
        print(f'    "{stage}": ({f["coef"]:.4g}, "{ {"fps": "footprints"}.get(feat, feat)}", {f["exp"]:.3f}, '
              f'{math.exp(f["q_log"]):.3f}),   # n {f["n"]}, R2 {f["r2"]:.2f}')


if __name__ == "__main__":
    main()
