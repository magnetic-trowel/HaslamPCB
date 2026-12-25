# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import os
_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))  # repository root
import sys, math, random, types, importlib.util, os
sys.path.insert(0, os.path.join(_ROOT, "bench/src"))
sys.path.insert(0, os.path.join(_ROOT, "tools/haslamres"))
sys.path.insert(0, os.path.join(_ROOT, "tools/haslamq"))
import numpy as np
rng = random.Random(3)

# --- copper_totals arc length vs exact circle parametrisation
from haslam.joint.scorecard import copper_totals, Scorecard, accept, physics_guard, physics_total, U_CAP
worst = 0
for _ in range(2000):
    cx, cy, r = rng.uniform(-5, 5), rng.uniform(-5, 5), rng.uniform(0.2, 30)
    a0 = rng.uniform(0, 2 * math.pi); sweep = rng.uniform(0.02, 2 * math.pi - 0.02) * rng.choice([1, -1])
    pt = lambda a: (cx + r * math.cos(a), cy + r * math.sin(a))
    t = types.SimpleNamespace(start=pt(a0), mid=pt(a0 + sweep / 2), end=pt(a0 + sweep))
    got, _ = copper_totals(types.SimpleNamespace(tracks=[t], vias=[]))
    worst = max(worst, abs(got - r * abs(sweep)) / (r * abs(sweep)))
print("copper_totals arc length vs r*theta: max rel err", worst)

# --- accept(): thresholds and doc contradiction
def card(u, e, pe=0, mods=None, method="recheck"):
    return Scorecard(placement_errors=pe, unconnected=u, errors=e, modules=mods or {}, method=method)
print("accept 7 open/4 err -> 5 open/14 err:", accept(card(7, 4), card(5, 14)), "| physics_guard (doc table's rule):", physics_guard(card(7, 4), card(5, 14)))
print("physics_total cap:", physics_total({"a": 9.0, "b": 2.0, "c": None, "d": -1}), "expect 5+2+3+0=10")
for p0, p1 in ((10.0, 9.951), (10.0, 9.949), (0.5, 0.4951), (0.5, 0.4949), (10.0, 10.051)):
    print(f" accept equal rank physics {p0}->{p1}:", accept(card(1, 0, mods={"m": p0 / 2, "n": p0 / 2}), card(1, 0, mods={"m": p1 / 2, "n": p1 / 2}))[0],
          "threshold", 0.005 * max(1, p0))
print(" accept missing module priced:", accept(card(1, 0, mods={"m": 4.6}), card(1, 0, mods={"m": None})), "(doc joint-loop.md says 3 -> would read as better)")

# --- restart.py pieces
spec = importlib.util.spec_from_file_location("restart", os.path.join(_ROOT, "tools/haslamres/restart.py"))
R = importlib.util.module_from_spec(spec); spec.loader.exec_module(R)


def decided(b, n, margin):
    """Whether the second board is kept over the first (score_decides, until best_scored compared all boards together)."""
    return R.best_scored([b, n], margin) == 1


print("score_decides margin 0.05 on cellquote log score:")
s0 = 4 * (math.log(5) + math.log(10)); s1 = s0 + 4 * math.log(0.85)
print(f"  4 cells L 5 nH R 10 mOhm = {s0:.3f}; all L -15 % = {s1:.3f}: decided {decided([s0],[s1],0.05)} (abs diff {s0-s1:.3f}; --tiebreak-margin 0.1 would decide)")
s0 = math.log(1.0) + math.log(1.02); s1 = math.log(1.0) + math.log(1.019)
print(f"  1 cell L 1 nH R 1.02 mOhm = {s0:.4f}; R -0.1 % = {s1:.4f}: decided {decided([round(s0,4)],[round(s1,4)],0.05)}")
# same boards, score in other units (L in pH): differences identical, decision flips
a, b = math.log(0.8) + math.log(1.2), math.log(0.8 * 0.93) + math.log(1.2)
print(f"  nH/mOhm units {a:.4f} -> {b:.4f}: {decided([a],[b],0.05)}; same boards in pH/uOhm: {decided([a+2*math.log(1000)],[b+2*math.log(1000)],0.05)}")
print("resume lanes round(resume*parallel), resume=0.5:", {p: round(0.5 * p) for p in range(1, 9)})
for wall, par, scr in ((900, 4, 60), (300, 4, 120), (3600, 8, 60), (100, 1, 60)):
    bud, n0 = R.rung_plan(wall, par, scr)
    used = sum(b * max(1, n0 // 2 ** r) for r, b in enumerate(bud))
    print(f"  rung_plan wall {wall} par {par} screen {scr}: budgets {bud} n0 {n0}; slot-s if all run {used} of {par*wall}")
print("board_rank float/ints:", R.RANK.board_rank(0, 0, 0), R.RANK.board_rank(3, 0, 0) < R.RANK.board_rank(2, 50, 0), R.RANK.board_rank(0, 0, 1) > R.RANK.board_rank(99, 99, 0))

# --- haslamres: method_timeout, quantile, paired_table, tier_guard
import haslamres as H
m = dict(recipe=dict(params=dict(timeout_s=900, timeout_scale="sqrt-fp40")))
for fp in (10, 40, 41, 160, 1000, 40000, None):
    exp = min(4 * 3600, 900 * math.sqrt(max(1.0, (fp or 0) / 40)))
    print(f"  method_timeout fp={fp}: {H.method_timeout(m, dict(footprints=fp))} expect {exp:.1f}")
xs = list(range(1, 11))
print("haslamres._q(1..10, .9) =", H._q(xs, 0.9), "| numpy nearest-rank(lower)", np.percentile(xs, 90, method="lower"), "inverted_cdf", np.percentile(xs, 90, method="inverted_cdf"), "linear", np.percentile(xs, 90))
from haslamqlib.cpu import quantile, burst_fits
print("haslamq quantile([1,2],.5) =", quantile([1, 2], 0.5), " quantile(1..10,.9)=", quantile(xs, 0.9))
from haslamqlib.leases import pooled_headroom, MEM_BINS
# equicorrelated variance formula check vs explicit covariance
prof = [1 / MEM_BINS] * MEM_BINS
jobs = [("o", 1000.0 * (i + 1), 0.0, prof) for i in range(4)]
sd = []
for _, e, rss, p in jobs:
    g = [e * (k + 1) / MEM_BINS for k in range(MEM_BINS)]; mu = sum(g) / MEM_BINS
    sd.append((sum(x * x for x in g) / MEM_BINS - mu * mu) ** .5)
rho = 0.5; C = np.array([[sd[i] * sd[j] * (1 if i == j else rho) for j in range(4)] for i in range(4)])
mu = sum(e * (MEM_BINS + 1) / 2 / MEM_BINS for _, e, _, _ in jobs)
print("pooled_headroom", pooled_headroom(jobs, 2.0, rho)[0], "explicit mean+2sd", mu + 2 * math.sqrt(C.sum()))

# paired_table on synthetic rows: 3 boards k=2
def row(method, board, att, clean, comp=1.0, status="ok"):
    return dict(method=method, board=board, attempt=att, clean=clean, completion=comp, status=status, unconnected=0 if clean else 3, errors_by_type="{}")
rows = []
data = {"b1": ([1, 1], [0, 0]), "b2": ([0, 1], [1, 1]), "b3": ([0, 0], [0, 1]), "b4": ([1, 0], [1, 0])}
for b, (a_, b_) in data.items():
    for i, c in enumerate(a_): rows.append(row("A", b, i, bool(c), 1.0 if c else 0.5))
    for i, c in enumerate(b_): rows.append(row("B", b, i, bool(c), 1.0 if c else 0.5))
out = H.paired_table(rows, "A", ["A", "B"], {})
print([l for l in out if l.startswith("| B |")][0])
print("  expect cp1_mean A 0.5 B 0.5; cp1 A 0.5 (b1,b4) B 0.5 (b2,b4), +1/-1; cpk A .75 B .75")

# tier_guard arithmetic with stubbed prices
H.board_prices = lambda boards, costs: ({b: costs[b] for b in boards}, {}, (lambda b: (0.0, False)))
costs = {f"b{i}": 0.3 for i in range(70)}
try:
    print("tier_guard 70 boards x 2 runs x 0.3 =", H.tier_guard("sprint", {b: 2 for b in costs}, "t", costs=costs))
except SystemExit as e:
    print("refused:", str(e)[:120])
print("tier_guard 60 x 2 x 0.3:", H.tier_guard("sprint", {f"b{i}": 2 for i in range(60)}, "t", costs=costs))
costs["b0"] = 0.51
try:
    H.tier_guard("sprint", {"b0": 1}, "t", costs=costs)
except SystemExit as e:
    print("board over 0.5 refused:", str(e)[:90])
import watchdog
jobs = [dict(state="ok", started=1, cpu_s=3600, lost_cpu_s=0)] * 3 + [dict(state="running", started=1, cpu_s=1800, lost_cpu_s=0)] + [dict(state="queued", started=None, cpu_s=0, lost_cpu_s=0)] * 6
print("watchdog.project:", watchdog.project(jobs), "expect spent 3.5, projected 3.5+0.5+6=10")
