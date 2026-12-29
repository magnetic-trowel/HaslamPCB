# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare sealed chosen submissions on matched physical supports.

Every row represents a submitted artifact. Missing or abandoned trials stay
in a separate frozen campaign ledger. No aggregate utility or target values.
"""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path

import lock10 as lock
from run10 import independent
import score10


def selected(report, arm):
    rows = {}
    for c in report["candidates"]:
        if c["chosen"] and c["arm"] == arm:
            k = c["board"], c["seed"]
            if k in rows:
                raise ValueError("ambiguous chosen submission")
            rows[k] = c
    if not rows:
        raise ValueError("no chosen records for "+arm)
    return rows


def deltas(left, right):
    """Median differences in original units, one result per common model."""
    out = {}
    for key in sorted(left.keys() & right.keys()):
        x, y = left[key], right[key]
        out[key] = {name:x[name]["median"] - y[name]["median"]
                    for name in sorted(x.keys() & y.keys())}
    return out


def counts(rows):
    out = dict(pairs=len(rows), both_clean=sum(q["both_clean"] for q in rows),
               outcomes=dict(Counter(q["outcome"] for q in rows)))
    for tag in ("direction", "subtotal"):
        keys = set().union(*(q[tag].keys() for q in rows))
        out[tag] = {name:dict(Counter(q[tag].get(name, "unavailable") for q in rows))
                    for name in sorted(keys)}
    return out


def compare_reports(left, right, challenger, baseline):
    a, b = selected(left, challenger), selected(right, baseline)
    rows = []
    for key in sorted(a.keys() & b.keys()):
        x, y = a[key], b[key]
        q = score10.compare(x, y)
        q.update(case=x["case"], jobs=[x["job"], y["job"]])
        if q["both_clean"] and not q.get("support_mismatch") and q["outcome"] != "same-artifact":
            q["median_delta"] = deltas(x["axes"], y["axes"])
            q["subtotal_delta"] = deltas(x["projection"], y["projection"])
        rows.append(q)
    if not rows:
        raise ValueError("no matched submissions")
    return dict(
        left=challenger, right=baseline, unmatched_left=sorted(a.keys()-b.keys()),
        unmatched_right=sorted(b.keys()-a.keys()),
        manifests=[q["manifest_sha256"] for q in (left, right)],
        score_sha256=lock.sha(score10.__file__), cohort_sha256=lock.sha(__file__),
        totals=counts(rows), pairs=rows,
        by_fixture={case:counts([q for q in rows if q["case"] == case])
                    for case in sorted({q["case"] for q in rows})})


if __name__ == "__main__":
    independent()
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("output", type=Path, help="sealed run containing the challenger")
    ap.add_argument("challenger")
    ap.add_argument("baseline")
    ap.add_argument("--against", type=Path, help="other sealed run containing the baseline")
    ap.add_argument("--write", required=True, type=Path)
    args = ap.parse_args()
    trial = score10.score(args.output)
    prior = score10.score(args.against) if args.against else trial
    report = compare_reports(trial, prior, args.challenger, args.baseline)
    lock.write(args.write, report)
    print(report["totals"])
