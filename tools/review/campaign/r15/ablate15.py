# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate the suggested relocation from what the editor actually produced."""
from pathlib import Path
from argparse import ArgumentParser
from collections import Counter
from math import isfinite
import csv

from assess15 import BOARDS, SEEDS, eligible, reference, direct, validated, submissions, read, probes, write, METHODS


def heat(study, rows):
    with (study/"heat.csv").open() as f:
        samples=list(csv.DictReader(f))
    for r in rows:
        if not (eligible(r) or reference(r)):
            continue
        h,=[v for v in samples if v["arm"]==r["arm"] and v["board"]==r["board"]
            and int(v["seed"])==r["seed"] and v["artifact"]==r["artifact_sha"]]
        if h["eligible"]=="True" and h["low"] and h["high"]:
            values=tuple(float(h[k]) for k in ("pitch1","pitch2","low","high"))
            if (not all(map(isfinite,values)) or min(values[:2])<=0 or values[0]==values[1]
                    or values[2]>values[3]):
                raise ValueError("bad sensitivity interval")
            r["aux"]=values


def thermal(x,y):
    items=x+y
    if not x or not y:
        return "no pair"
    if any("aux" not in r for r in items) or len({r["aux"][:2] for r in items})!=1:
        return "missing"
    def least(rows,i):
        return min(r["aux"][i] for r in rows)
    return ("lower" if least(x,3)<least(y,2) else "higher" if least(x,2)>least(y,3)
            else "overlap")


def records(folder,seed,seeds=SEEDS):
    cohort=submissions(folder,seeds) if folder.name.startswith("both-") else validated(folder/"judgments.json")["records"]
    rows=[r for r in cohort if r["seed"]==seed]
    heat(folder,rows)
    if len({r["arm"] for r in rows})!=len(rows):
        raise ValueError("duplicate arm")
    return {r["arm"]:r for r in rows}


def compare(root,b,s):
    p=records(root/"grade"/("both-"+b),s)
    q=records(root/"grade"/("independent-"+b),s)
    first=p["capacity"]
    if (not eligible(first) or any(first[k]!=q["capacity"][k]
            for k in ("file_sha","artifact_sha","case","strict"))):
        raise ValueError("mismatched parent")
    folder=root/"runner"/"runs"/f"{b}-{s}"/"capacity"
    proposed=read(folder/"plan.json")["exit_plan"]["advice"]
    if read(folder/"decision.json")["id"]!=proposed["relative_to"]:
        raise ValueError("wrong proposal baseline")
    alt=q["alternate"]
    revised=p["capacity2"]
    common=dict(board=b,seed=s)
    for method,after,before in (("auto",alt,q["capacity"]),("author",revised,first),
                                ("author_vs_auto",revised,alt)):
        ok=eligible(after) and eligible(before)
        for group,k in probes(b)+[("aux","heat_sensitivity")]:
            forecast=""
            if method=="auto" and k=="copper_mutual_H/transient":
                forecast=proposed["receiver_change"]["transient"]["chord_only"]
            verdict=("no pair" if not ok else thermal([after],[before]) if group=="aux"
                     else direct(after,before,group,k))
            yield dict(common,method=method,axis=k,forecast=forecast,decision=verdict)
    for rival in ("Astra","R14","as_saved"):
        x=[p[a] for a in METHODS["R15"] if eligible(p[a])]
        y=([p["human"]] if reference(p["human"]) else []) if rival=="as_saved" else [
            p[a] for a in METHODS[rival] if eligible(p[a])]
        yield dict(common,method="R15_vs_"+rival,axis="heat_sensitivity",forecast="",decision=thermal(x,y))


if __name__=="__main__":
    parser=ArgumentParser()
    parser.add_argument("root",type=Path)
    parser.add_argument("out",type=Path)
    args=parser.parse_args()
    data=[v for b in BOARDS for s in SEEDS for v in compare(args.root,b,s)]
    write(args.out,data)
    for method in sorted({v["method"] for v in data}):
        for key in ("dc_W","copper_mutual_H","loop_H","victim_F","heat_sensitivity"):
            ct=Counter(v["decision"] for v in data if v["method"]==method and v["axis"].split("/")[0]==key)
            if ct:
                print(method,key,dict(ct))
