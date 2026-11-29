# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Paired per board and seed comparison of two methods in haslamres results.csv files.
   paired.py A_ID B_ID results.csv [results.csv ...]
Prints: n pairs; clean A/B and +/- boards; unconnected and errors sums; physics_total, worst_rail_mohm and cell-module
u: mean of B-A, bootstrap 95 % CI over boards, wins/losses."""
import csv, json, random, sys, math
from collections import defaultdict
A, B = sys.argv[1], sys.argv[2]
rows = []
for f in sys.argv[3:]:
    rows += list(csv.DictReader(open(f)))
by = defaultdict(dict)
for r in rows:
    m = r['method_id']
    if m.startswith(A) or m.startswith(B):
        by[(r['board'], r['attempt'])]['A' if m.startswith(A) else 'B'] = r
pairs = [(k, v['A'], v['B']) for k, v in by.items() if 'A' in v and 'B' in v]
def num(x):
    try:
        v = float(x); return v if math.isfinite(v) else None
    except (TypeError, ValueError):
        return None
import os
EV = os.environ.get('PHYS_EVAL')
def cells(r, kind='cell:'):
    ev = EV or r.get('evaluator_physics')
    p = os.path.join(os.environ.get("HASLAM_RESULTS", os.path.expanduser("~/haslam-baselines")), f"boards/{r['board']}/runs/{r['run']}/evals/{ev}.json")
    try:
        m = json.load(open(p))['physics']['modules']
    except (OSError, ValueError, KeyError, TypeError):
        return None
    us = [min(5.0, v['u']) for k, v in m.items() if k.startswith(kind) and isinstance(v, dict) and isinstance(v.get('u'), (int, float))]
    return sum(us) if us else None
def stat(name, f):
    d = defaultdict(list)
    for (b, _), a, bb in pairs:
        x, y = f(a), f(bb)
        if x is not None and y is not None:
            d[b].append(y - x)
    boards = list(d)
    if not boards:
        print(f"{name:18s} no pairs"); return
    per = [sum(v) / len(v) for v in d.values()]
    mean = sum(per) / len(per)
    rng = random.Random(1); bs = []
    for _ in range(2000):
        s = [per[rng.randrange(len(per))] for _ in per]; bs.append(sum(s) / len(s))
    bs.sort()
    w = sum(1 for p in per if p < -1e-9); l = sum(1 for p in per if p > 1e-9)
    print(f"{name:18s} boards {len(per):3d}  mean B-A {mean:+9.4f}  95% CI [{bs[50]:+.4f}, {bs[1949]:+.4f}]  B lower on {w}, higher on {l}")
cl = [(a['clean'] == 'True', b['clean'] == 'True') for _, a, b in pairs]
print(f"pairs {len(pairs)} on {len({k[0] for k, _, _ in pairs})} boards; clean A {sum(x for x, _ in cl)} B {sum(y for _, y in cl)}; "
      f"B+ {sum(1 for x, y in cl if y and not x)} B- {sum(1 for x, y in cl if x and not y)}")
for k in ('unconnected', 'errors'):
    print(f"{k:12s} sum A {sum(num(a[k]) or 0 for _, a, _ in pairs):.0f}  B {sum(num(b[k]) or 0 for _, _, b in pairs):.0f}")
stat('physics_total', lambda r: num(r['physics_total']))
stat('worst_rail_mohm', lambda r: num(r['worst_rail_mohm']))
stat('cells sum u', cells)
stat('decaps sum u', lambda r: cells(r, 'decap:'))
stat('cpu_s', lambda r: num(r['cpu_s']))
