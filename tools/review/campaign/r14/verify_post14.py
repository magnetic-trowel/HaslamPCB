# SPDX-License-Identifier: GPL-3.0-or-later
"""Reconstruct each routed loss comparison directly from the referee intervals.

No imports from either reviewer or the campaign's comparison code. Use
the files staged by post_edit14.py and the prior normalized-copper map.
"""
from argparse import ArgumentParser
from collections import Counter
import csv
import json
from math import isfinite
from pathlib import Path


def rows(path):
    with path.open(newline="",encoding="utf8") as f:
        return list(csv.DictReader(f))


def compare(one,two):
    """Strictly separated in the same direction for every matched method."""
    raw=[r["measurements"]["paired"] for r in (one,two)]
    for grids in ((q.get("probe_mm") for q in raw),(r.get("fv_mm") for r in (one,two))):
        a,b=(sorted(g or ()) for g in grids)
        if a!=b or len(set(a))<2 or not all(isfinite(v) and v>0 for v in a):
            return "missing"
    win,loss,touch=0,0,0
    for model,n in [("peec",2),("land",4),("wall",4),("overlay_land",4),("overlay_wall",4)]:
        a,b=(v.get("axes",{}).get("dc_W",{}).get(model) for v in raw)
        if not a or not b or a["count"]!=n or b["count"]!=n:
            return "missing"
        for z in (a,b):
            if not 0<=z["low"]<=z["median"]<=z["high"] or not isfinite(z["high"]):
                raise ValueError("invalid copper loss")
        if a["high"]<b["low"]:
            win+=1
        elif a["low"]>b["high"]:
            loss+=1
        else:
            touch+=1
    return "lower" if win==5 else "higher" if loss==5 else "overlap" if touch==5 else "mixed"


def audit(grade,studies,pairs,replicates):
    cases=json.loads(studies.read_bytes())
    table=rows(pairs)
    twins=rows(replicates)
    results=Counter()
    if (len(cases)!=27 or len(table)!=54 or
            {(x["case"],x["policy"]) for x in table}!={
             (q["study"],k) for q in cases for k in ("default","readback")}):
        raise ValueError("changed enrollment")
    for c in cases:
        key=c["study"]
        path=grade/("edit-"+key)/"judgments.json"
        arms={}
        if path.exists():
            for item in json.loads(path.read_bytes())["records"]:
                if (item["arm"] in arms or item["board"]!=c["board"] or
                        str(item["seed"])!=str(c["seed"])):
                    raise ValueError("inconsistent cohort")
                arms[item["arm"]]=item
        for row in (x for x in table if x["case"]==key):
            if not arms:
                if row["outcome"]!="no edit" or row["selected"]:
                    raise ValueError("scored a missing edit")
                results["no edit"]+=1
                continue
            t=arms["parent"]
            h=arms["human"]
            scope=("strict" if h["strict"] else "as saved only" if
                   h["submitted_clean"] and h["mechanical"] else "no pair")
            if (not t["strict"] or row["original"]!=scope or
                    row["original_sha"]!=h["file_sha"] or
                    not row["parent_sha"]==t["file_sha"]==c["sha256"]):
                raise ValueError("wrong parent or reference")
            before=compare(t,h) if scope!="no pair" else "no pair"
            if before!=row["before"]:
                raise ValueError("different baseline")
            arm=row["selected"]
            if not arm:
                if row["policy"]=="default" or row["outcome"]!="abstained":
                    raise ValueError("unaccounted missing proposal")
                results["abstained"]+=1
                continue
            v=arms[arm]
            if v["file_sha"]!=row["selected_sha"] or not v["strict"]:
                raise ValueError("different or uncertified edit")
            if arm.startswith("r14-"):
                alias=arm.replace("r14-","r13-")
                match,=[r for r in twins if r["case"]==key and r["other"]==arm]
                if match["first"]!=alias or not arms[alias]["strict"]:
                    raise ValueError("alias does not bind")
                if compare(v,t)!=compare(arms[alias],t):
                    raise ValueError("same geometry with a different decision")
                results["shared operation"]+=1
            after=compare(v,h) if scope!="no pair" else "no pair"
            change=compare(v,t)
            if row["vs_parent"]!=change or row["after"]!=after:
                raise ValueError("different decision")
            if ((before,after)==("higher","lower"))!=(row["outcome"]=="recovered"):
                raise ValueError("incorrect reversal")
            if row["outcome"]=="recovered":
                results[(scope,row["policy"],c["board"])]+=1
            results[row["policy"],change]+=1
    print(dict(results))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for name in ("grade","studies","pairs","replicates"):
        p.add_argument(name,type=Path)
    audit(**vars(p.parse_args()))
