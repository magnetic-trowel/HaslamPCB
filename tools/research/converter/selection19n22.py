# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Replay parent eligibility and recommendation stability on M19n.20 exports.

Run with the directory containing matched.csv and *.axes.json. Original
0.14 and 0.10 results are withheld from selection. This measures eligibility
on the pooled archive, not which parents a limited campaign actually visited.
"""
from collections import defaultdict, Counter
import csv
import json
from pathlib import Path
import sys

from haslam.stage import allocation, selection


def old(records):
    """M19n.20 common-axis range score on the complete nondominated archive."""
    keys = set.intersection(*(set(r["axes"]) for r in records))
    span = {k:(min(r["axes"][k] for r in records),max(r["axes"][k] for r in records)) for k in sorted(keys)}
    def score(r):
        regret = [(r["axes"][k]-a)/(b-a) for k,(a,b) in span.items() if b>a]
        return max(regret,default=0),sum(regret),r["tag"]
    return min(records,key=score)["tag"]


def archive(records):
    def dominates(x,y):
        return x.keys()==y.keys() and x!=y and all(x[k]<=y[k] for k in x)
    return [r for r in records if not any(dominates(q["axes"],r["axes"]) for q in records)]


def review(folder):
    boards = defaultdict(list)
    held = {}
    with (folder/"matched.csv").open(newline="",encoding="utf8") as f:
        for row in csv.DictReader(f):
            name = row["layout"]
            if name in held or Path(name).name!=name:
                raise ValueError(name)
            axes = json.loads((folder/(name+".axes.json")).read_text())[-1]
            boards[row["board"]].append(dict(tag=name,axes=axes))
            held[name] = row
    totals = Counter()
    results = {}
    for board,records in boards.items():
        front = archive(records)
        report = selection.report(front)
        totals.update(entries=len(records),archived=len(front),nonwinners=len(front)-1)
        pools = report["groups"]
        primary = set(pools["balanced"]["projected"])
        union = set()
        picks = {}
        for turn,(label,pool) in enumerate(pools.items()):
            tags = pool["projected"]
            totals[label]+=len(tags)
            union.update(tags)
            # Advance only the projection clock, without claiming new measured gains.
            history = front+[dict(tag=f"missing-{i}",parent="unknown") for i in range(turn)]
            selected,_ = allocation.choose(front,history,["probe"])
            if selected["selection"]["projection"]!=label or selected["tag"] not in tags:
                raise ValueError("allocation departed from the projected pool")
            picks[label] = selected["tag"]
        if union!={r["tag"] for r in front}:
            raise ValueError("unreachable parent")
        for column in ("front_014","front_010_in_subset"):
            fine = {r["tag"] for r in records if held[r["tag"]][column]=="True"}
            totals[column]+=len(fine)
            totals[column+"_primary"]+=len(fine&primary)
            totals[column+"_union"]+=len(fine&union)
        for label,pick in (("old",old),("new",lambda rs:selection.representative(rs)["tag"])):
            winner = pick(front)
            totals[label+"_reversals"]+=sum(pick([r for r in front if r!=drop])!=winner
                                           for drop in front if drop["tag"]!=winner)
        results[board] = dict(selection=report,previous=old(front),probe_picks=picks)
    return dict(totals=totals,boards=results)


if __name__=="__main__":
    print(json.dumps(review(Path(sys.argv[1])),allow_nan=False,indent=2))
