# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""sprint_primary.py EXP...: the PLAN's primary (paired unconnected ratio, bootstrap over boards) and DRC guards."""
import os
import csv, json, random, sys
from collections import defaultdict, Counter
rows = []
for e in sys.argv[1:]:
    rows += list(csv.DictReader(open(os.path.expanduser(f"~/haslam-baselines/experiments/{e}/results.csv"))))
by = defaultdict(dict)
for r in rows:
    if r["method"] == "human" or r["status"] not in ("ok", ""): pass
    if r["method"] == "human": continue
    arm = "B" if r["method"].startswith("sn-") else "A"
    try: u = int(float(r["unconnected"])); er = int(float(r["errors"]))
    except Exception: continue
    t = json.loads(r["errors_by_type"]) if r.get("errors_by_type") else {}
    by[(r["board"], r["attempt"])][arm] = (u, er, t)
pairs = [(k, v["A"], v["B"]) for k, v in by.items() if "A" in v and "B" in v]
boards = sorted({k[0] for k, _, _ in pairs})
def ratio(sel):
    a = sum(x[1][0] for x in sel); b = sum(x[2][0] for x in sel)
    return (b + 0.5) / (a + 0.5)
random.seed(1); bs = []
pb = defaultdict(list)
for p in pairs: pb[p[0][0]].append(p)
for _ in range(4000):
    s = [x for b in (random.choice(boards) for _ in boards) for x in pb[b]]
    bs.append(ratio(s))
bs.sort()
A = sum(x[1][0] for x in pairs); B = sum(x[2][0] for x in pairs)
ea = sum(x[1][1] for x in pairs); eb = sum(x[2][1] for x in pairs)
ta, tb = Counter(), Counter()
for _, a, b in pairs: ta.update(a[2]); tb.update(b[2])
better = sum(1 for _, a, b in pairs if b[0] < a[0]); worse = sum(1 for _, a, b in pairs if b[0] > a[0])
print(f"pairs {len(pairs)} on {len(boards)} boards | unconnected {A} -> {B}, ratio {ratio(pairs):.3f} [{bs[100]:.3f}, {bs[3899]:.3f}] | "
      f"board-seeds better {better} worse {worse} | DRC errors {ea} -> {eb} ({100*(eb-ea)/max(ea,1):+.1f} %)")
for t in sorted(set(ta) | set(tb), key=lambda t: -max(ta[t], tb[t])):
    if max(ta[t], tb[t]) >= 30 or abs(ta[t] - tb[t]) >= 5:
        print(f"   {t}: {ta[t]} -> {tb[t]}")
