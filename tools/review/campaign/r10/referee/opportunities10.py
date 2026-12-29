# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Account for submitted choices separately from generation and selection.

The finite set consists only of submitted, verified, matched, complete artifacts.
Missing attempts, infeasible boards and absent reference arms stay visible. A
front here means that the observed supports could not rule out its members.
"""
from __future__ import annotations

import argparse
from collections import defaultdict
from itertools import combinations
from pathlib import Path

import ballot10
import lock10 as lock
from run10 import independent
import score10


def partition(rows):
    """Do not count aliases as new physical designs or opportunities."""
    eligible = {}
    selected = set()
    for q in rows:
        if not q["strict"] or q["missing"] or not q["axes"]:
            continue
        key = q["artifact_sha256"]
        if key in eligible:
            prior = eligible[key]
            if any(prior.get(k) != q.get(k)
                   for k in ("fv_pitches_mm", "field_support", "axes", "projection")):
                raise ValueError("inconsistent physical evidence for identical artifacts")
        else:
            eligible[key] = q
        if q["chosen"]:
            selected.add(key)
    return eligible, selected


def evidence(pool, chosen):
    """Find uneliminated submissions and separate incomparability from overlap."""
    dominated = defaultdict(list)
    uncertain = defaultdict(list)
    mixed = defaultdict(list)
    for i,j in combinations(sorted(pool),2):
        q = score10.compare(pool[i],pool[j])
        outcome = q["outcome"]
        if outcome == "left-dominates":
            dominated[j].append(i)
        elif outcome == "right-dominates":
            dominated[i].append(j)
        elif outcome == "tradeoff" and {"higher","lower"} <= set(q["direction"].values()):
            mixed[i].append(j)
            mixed[j].append(i)
        elif outcome in ("tradeoff","unresolved","incomplete"):
            # Reversals across assumptions are not proof of an all-scenario gain.
            uncertain[i].append(j)
            uncertain[j].append(i)
        elif outcome != "equal":
            raise ValueError("unexpected comparison between distinct artifacts")
    front = set(pool) - set(dominated)
    return dict(
        offered=sorted(pool), selected=sorted(chosen), dominated_by=dict(dominated),
        unresolved_with=dict(uncertain), opposing_axes_with=dict(mixed),
        not_ruled_out=sorted(front), no_unresolved_peer=sorted(front-set(uncertain)),
        preserved_artifacts=sorted(front & chosen),
        omitted_artifacts=sorted(front - chosen),
        selected_dominated=sorted(chosen - front))


def receipt(rows, baseline):
    pool, chosen = partition(rows)
    discarded = [
        dict(id=q["id"],job=q["job"],arm=q["arm"],chosen=q["chosen"],
             strict=q["strict"],missing=q["missing"])
        for q in rows if not q["strict"] or q["missing"] or not q["axes"]]
    axes = set().union(*(q["axes"] for q in rows))
    status = "available"
    if baseline is None:
        status = "absent"
    elif not baseline["strict"]:
        status = "ineligible"
    elif baseline["missing"] or not baseline["axes"]:
        status = "incomplete"
    if baseline is not None:
        axes.update(baseline["axes"])
    table = {}
    for axis in sorted(axes):
        row = dict(unavailable=[], lower=[], selected_lower=[], higher=[], same=[],
                   equal=[], overlap=[], reversal=[], lower_than_selection=[])
        for artifact,r in pool.items():
            if status == "available":
                compare = score10.compare(r,baseline)
                tag = ("same" if compare["outcome"] == "same-artifact"
                       else compare["direction"].get(axis,"unavailable"))
                row[tag].append(artifact)
                if tag == "lower" and artifact in chosen:
                    row["selected_lower"].append(artifact)
            if artifact not in chosen and chosen and all(
                    score10.compare(r,pool[s])["direction"].get(axis) == "lower"
                    for s in chosen):
                row["lower_than_selection"].append(artifact)
        table[axis] = {k:sorted(v) for k,v in row.items()}
    return dict(labels=len(rows), picked_labels=sum(q["chosen"] for q in rows),
                discarded=discarded, reference=status,
                submitted_artifacts=len({q["artifact_sha256"] for q in rows}),
                axes=table, front=evidence(pool,chosen))


def audit(report, manifest, reference):
    ballots = ballot10.paired(report,manifest)
    rooms = defaultdict(dict)
    for (board,seed,arm),rows in ballots.items():
        if sum(r["chosen"] for r in rows)>1:
            raise ValueError("multiple chosen submissions")
        rooms[board,seed][arm] = rows
    if not any(reference in room for room in rooms.values()):
        raise ValueError("absent reference arm")
    records = []
    for (board,seed),room in sorted(rooms.items()):
        baseline = next((r for r in room.get(reference,[]) if r["chosen"]),None)
        rows = [r for arm in sorted(room) for r in room[arm]]
        family = {arm:receipt(group,baseline) for arm,group in sorted(room.items())}
        pooled = receipt(rows,baseline)
        records.append(dict(board=board,seed=seed,case=rows[0]["case"],
                            by_arm=family,pooled=pooled))
    return dict(reference=reference,manifest_sha256=report["manifest_sha256"],
                scorer_sha256=lock.sha(score10.__file__), audit_sha256=lock.sha(__file__),
                cases=records)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("primary",type=Path)
    ap.add_argument("reference")
    ap.add_argument("output",type=Path)
    args = ap.parse_args()
    independent()
    result = audit(score10.score(args.primary),lock.read(args.primary/"manifest.json"),
                   args.reference)
    lock.write(args.output,result)
    for c in result["cases"]:
        q = c["pooled"]
        f = q["front"]
        print(c["board"],c["seed"],q["labels"],q["submitted_artifacts"],len(f["offered"]),
              len(f["not_ruled_out"]),len(f["preserved_artifacts"]),len(f["selected_dominated"]))
