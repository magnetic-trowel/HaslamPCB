# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate the effects of proposal generation and choice among saved alternatives.

Condition on submitted files. Attempts that never produced an artifact belong
to the independent experiment ledger. No aggregate weighting or bonus for
offering additional candidates. The baseline is the frozen selection.
"""
from __future__ import annotations

import argparse
from collections import Counter, defaultdict
from pathlib import Path

import lock10 as lock
from run10 import independent
import score10


def paired(report, manifest):
    """Ensure a matched edit has one common original PCB and rule set."""
    immutable = manifest["rows"]
    if report["manifest_sha256"] != manifest["manifest_sha256"] or (
            lock.digest(immutable) != manifest["manifest_sha256"]):
        raise ValueError("changed sealed input")
    cases = {}
    grouped = defaultdict(list)
    for ref, row in zip(immutable, report["candidates"], strict=True):
        if any(row[k] != v for k,v in ref.items() if k != "lock"):
            raise ValueError("changed label or order")
        key = row["board"],row["seed"]
        recipe = ref["lock"]
        context = row["case"],recipe["stage"],recipe.get("before")
        if cases.setdefault(key,context) != context:
            raise ValueError("unmatched fixture, stage or before-image")
        grouped[key+(row["arm"],)].append(row)
    return grouped


def compare(a, b):
    if b is None:
        return dict(outcome="absent", direction={}, subtotal={})
    q = score10.compare(a,b)
    return {key:q[key] for key in ("outcome","direction","subtotal")}


def axis_status(key, tag, chosen, others, baseline):
    """One categorical observation per ballot and metric against a frozen pick."""
    if baseline is None:
        return "missing-baseline"
    if not baseline["strict"]:
        return "ineligible-baseline"
    if chosen is None:
        return "missing-selection"

    def sign(c):
        if not c["strict"]:
            return "ineligible"
        result = c["against_baseline"]
        if result["outcome"] == "same-artifact":
            return "same"
        return result[tag].get(key,"unsupported")

    current = sign(chosen)
    alternates = {sign(c) for c in others}
    if current == "lower":
        return "selected-lower"
    if "lower" in alternates:
        if current in ("ineligible","unsupported","unavailable"):
            return "alternative-lower-selection-unavailable"
        return "alternative-lower"
    if current in ("ineligible","unsupported","unavailable"):
        return "selection-unavailable"
    if alternates & {"unsupported","unavailable"}:
        return "alternative-unavailable"
    return "no-separated-improvement"


def audit(report, manifest, baseline):
    groups = paired(report, manifest)
    picks = {}
    for key, rows in groups.items():
        for q in rows:
            if q["chosen"]:
                if key in picks:
                    raise ValueError("multiple selections")
                picks[key] = q
    if not any(k[2] == baseline for k in picks):
        raise ValueError("baseline absent")
    ballots = []
    for (board,seed,arm),rows in sorted(groups.items()):
        chosen = picks.get((board,seed,arm))
        ref = picks.get((board,seed,baseline))
        offers = []
        for r in rows:
            item = {k:r[k] for k in ("id","job","chosen","strict","missing")}
            item["against_baseline"] = compare(r,ref)
            item["against_selection"] = compare(r,chosen)
            offers.append(item)
        selected = next((q for q in offers if q["chosen"]),None)
        others = [q for q in offers if not q["chosen"]]
        row = dict(board=board, seed=seed, arm=arm, case=rows[0]["case"], offers=offers,
                   baseline_job=ref["job"] if ref else None,
                   unique_artifacts=len({q["artifact_sha256"] for q in rows}),
                   alternatives=[q["against_selection"]["outcome"] for q in others])
        for section,tag in (("axes","direction"),("projection","subtotal")):
            names = set().union(*(q[section] for q in rows))
            if ref:
                names.update(ref[section])
            row[tag] = {k:axis_status(k,tag,selected,others,ref) for k in sorted(names)}
        ballots.append(row)
    return dict(manifest_sha256=report["manifest_sha256"], baseline=baseline,
                scorer_sha256=lock.sha(score10.__file__), audit_sha256=lock.sha(__file__),
                ballots=ballots)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("primary", type=Path)
    ap.add_argument("baseline")
    ap.add_argument("output", type=Path)
    args = ap.parse_args()
    independent()
    data = audit(score10.score(args.primary), lock.read(args.primary/"manifest.json"), args.baseline)
    lock.write(args.output,data)
    for arm in sorted({x["arm"] for x in data["ballots"]}):
        selected = [x for x in data["ballots"] if x["arm"] == arm]
        print(arm,len(selected),"ballots",dict(Counter(v for x in selected for v in x["alternatives"])))
