# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import os
_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..', '..'))  # repository root
"""report.compare: the verdict of a secondary metric ignores its Holm-corrected p."""
import sys
sys.path.insert(0, os.path.join(_ROOT, "bench/src"))
from haslambench import report
def r(ad, bid, clean, comp):
    return dict(adapter=ad, kind="route", id=bid, split="A", attempt=0, status="ok", repo=bid,
                score=dict(valid=True, clean=clean, completion=comp, errors=0 if clean else 1, track_length_mm=10, vias=1, start_unconnected=5))
rows = []
for i in range(40):
    a_clean = i < 10                      # A clean on 10
    b_clean = i < 9 or 10 <= i < 18       # B loses 1, gains 8  -> McNemar b=1,c=8: p = 0.0391; cpk same (k=1)
    rows += [r("A", f"b{i}", a_clean, 1.0 if a_clean else 0.8), r("B", f"b{i}", b_clean, 1.0 if b_clean else (0.8 if i != 9 else 0.8))]
# make completion differ a little so its p is modest
for i in range(17, 40):
    pass
res = report.compare(rows, "A", "B")
for m, t in res["tests"].items():
    print(m, "p", t["p"], "p_holm", t["p_holm"], "verdict:", t["verdict"])
print(report.compare_markdown(res).splitlines()[4:9])
