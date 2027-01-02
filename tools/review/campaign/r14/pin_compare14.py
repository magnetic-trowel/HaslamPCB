# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare two contact hypotheses with the unchanged sensitivity referee.

Never replace a missing primary measurement. Compare each unordered
artifact pair once within a study. Require co-occurrence on one start.
"""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from itertools import combinations
from math import isfinite
from pathlib import Path

from copper14 import collect
from edits14 import write
from options14 import read


def interval(xs):
    if not xs:
        return None
    if len(xs)!=2 or not all(isfinite(x) for x in xs):
        raise ValueError("missing or invalid mesh level")
    return [min(xs),max(xs)]


def sign(a,b):
    if a is None or b is None:
        return "missing"
    return "lower" if a[1]<b[0] else "higher" if b[1]<a[0] else "overlap"


def compare(reference,local):
    if "missing" in (reference,local):
        return "missing"
    if reference==local:
        return "neither" if local=="overlap" else "agree"
    if reference=="overlap":
        return "screen_only"
    return "reference_only" if local=="overlap" else "opposite"


def probe(row):
    if row["issues"]:
        return dict(area=None,equal=None,union=None)
    a=interval(row["area_K"])
    e=interval(row["equal_pin_K"])
    if (a is None or e is None or len(set(row["meshes"]))!=2 or
            not 0<=row["max_defect"]<=1.e-6):
        raise ValueError("invalid sealed sensitivity")
    return dict(area=a,equal=e,union=[min(a[0],e[0]),max(a[1],e[1])])


def grade(path,study):
    sha=read(study/"judgments.json")["sha256"]
    jobs={}
    cohorts=defaultdict(set)
    for item in collect(study):
        h=item["artifact_sha"]
        row=read(path/study.name/(h+".json"))
        if ((row["artifact"],row["study"],row["board"],row["report"])!=
             (h,study.name,item["board"],sha) or row["version"]!="0.12.2"):
            raise ValueError("wrong portable job")
        record={k:row[k] for k in ["study","board","artifact","report","version","wall_s","cpu_s",
                                     "max_kib","issues"]}
        record.update(max_defect=row.get("max_defect"),fine_nodes=row.get("fine_nodes"),
                      grids=item.get("grids",""))
        for key in ("primary","aux"):
            lo=key+"_rise_K_low"
            hi=key+"_rise_K_high"
            if (hi in item)!=(lo in item):
                raise ValueError("incomplete referee reading")
            record[key]=interval([item[lo],item[hi]]) if lo in item else None
        record.update(probe(row))
        if h in jobs and jobs[h]!=record:
            raise ValueError("same artifact has inconsistent thermal reading")
        jobs[h]=record
        cohorts[item["seed"]].add(h)
    seen=set()
    results=[]
    for seed,ctx in sorted(cohorts.items()):
        for a,b in combinations(sorted(ctx),2):
            if (a,b) in seen:
                continue
            seen.add((a,b))
            x,y=jobs[a],jobs[b]
            same=len(set(x["grids"].split()))>=2 and x["grids"]==y["grids"]
            for source in ("primary","aux"):
                ref=sign(x[source],y[source]) if same else "missing"
                for kind in ("area","equal","union"):
                    portable=sign(x[kind],y[kind])
                    results.append(dict(study=study.name,board=x["board"],first_pair_seed=seed,
                                   a=a,b=b,referee=source,model=kind,reference=ref,screen=portable,
                                   verdict=compare(ref,portable)))
    return list(jobs.values()),results


def main(path,out,studies):
    jobs=[]
    data=[]
    if len({s.name for s in studies})!=len(studies):
        raise ValueError("duplicate study")
    for s in studies:
        items,rows=grade(path,s)
        jobs+=items
        data+=rows
    for item in jobs:
        for k in ("primary","aux","area","equal","union"):
            v=item.pop(k) or [None,None]
            item[k+"_min_K"],item[k+"_max_K"]=v
    out.mkdir(exist_ok=False)
    write(out/"artifacts.csv",jobs)
    write(out/"decisions.csv",data)
    print(len(jobs),"saved layouts",sum(not q["issues"] for q in jobs),"screened")
    for k in ("primary","aux"):
        for m in ("area","equal","union"):
            print(k,m,dict(Counter(r["verdict"] for r in data if r["referee"]==k and r["model"]==m)))


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("path",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("studies",nargs="+",type=Path)
    main(**vars(p.parse_args()))
