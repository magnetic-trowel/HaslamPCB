# SPDX-License-Identifier: GPL-3.0-or-later
"""Check pairs of physical objectives on actual saved designs, without scoring."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from itertools import combinations
from pathlib import Path

from charge_front14 import probes,models
from compare14 import (PRIMARY,SMALL,LARGE,SEEDS,eligible,reference,validated,write,
                       paired,common_volumes,support)


def better(a,b):
    if a.keys()!=b.keys() or not a:
        raise ValueError("unpaired measurement")
    return all(a[k][1]<b[k][0] for k in a)


def leaders(x,y,axes):
    """Do not splice a minimum loss from one layout onto a different layout."""
    return {k for k,a in x.items() if all(better(a[m],b[m]) for m in axes for b in y.values())}


def classify(x,y,axes):
    if not x or not y:
        return "no pair",set()
    if any(not v.get(m) for group in (x,y) for v in group.values() for m in axes):
        return "missing",set()
    if x.keys()==y.keys():
        return "same",set()
    for side,first,second in [("left",x,y),("right",y,x)]:
        result=leaders(first,second,axes)
        if result:
            return side,result
        if all(leaders(first,second,[m]) for m in axes):
            return side+" separate copies",set()
    if (any(leaders(x,y,[m]) for m in axes) and any(leaders(y,x,[m]) for m in axes)):
        return "crossed",set()
    return "unresolved",set()


def headings(row,keys):
    return {q:models(paired(row),*q) for q in keys}


def abbreviate(group):
    marks={k[1].split("/")[0] for k in group}
    if len(marks)!=len(group):
        raise ValueError("use separate names for multiple probes on the same axis")
    return "+".join(sorted(marks))


def evaluate(doc,board,seed):
    eligible_rows={v["arm"]:v for v in doc["records"] if v["seed"]==seed}
    if len(eligible_rows)!=sum(r["seed"]==seed for r in doc["records"]):
        raise ValueError("duplicate participant")
    raw,risk=probes(board)
    keys=[("axes",k) for k in raw]+[("electric",k) for k in risk]
    abbreviate(keys)
    sides={n:[eligible_rows[key] for key in v if eligible(eligible_rows.get(key))]
                 for n,v in PRIMARY.items()}
    human=eligible_rows["human"]
    sides.update(human=[human] if eligible(human) else [],
                 as_saved=[human] if eligible(human) or reference(human) else [])
    physical={}
    for v in sides.values():
        for row in v:
            if row["board"]!=board:
                raise ValueError("incorrect case")
            readings=headings(row,keys)
            if physical.setdefault(row["artifact_sha"],readings)!=readings:
                raise ValueError("conflicting alias")
    for l,r in (("R14","Astra"),("R14","R13"),("R13","Astra"),
                *((m,h) for m in PRIMARY for h in ("human","as_saved"))):
        layouts=sides[l]+sides[r]
        grids={support(paired(x)) for x in layouts}
        stable=len(grids)==1 and None not in grids
        is_comparable={m:stable and common_volumes(layouts,*m) for m in keys}
        x,y=({z["artifact_sha"]:physical[z["artifact_sha"]] for z in sides[m]} for m in (l,r))
        for first,second in combinations(keys,2):
            metrics=[first,second]
            if x and y and not all(is_comparable[m] for m in metrics):
                status,winners="missing",set()
            else:
                status,winners=classify(x,y,metrics)
            yield dict(board=board,scale="simple" if board in SMALL else "complex",seed=seed,
                 left=l,right=r,left_drawings=len(x),right_drawings=len(y),
                 first=first[1],second=second[1],axis_pair=abbreviate(metrics),
                 outcome=status,proof=" ".join(sorted(winners)),
                 witnesses=" ".join(sorted({z["arm"] for z in layouts if z["artifact_sha"] in winners})))


def summarize(out):
    by=defaultdict(Counter)
    for row in out:
        for scale in (row["scale"],"all"):
            by[scale,row["left"],row["right"],row["axis_pair"]][row["outcome"]]+=1
    order=("left","right","left separate copies","right separate copies",
           "crossed","same","unresolved","missing","no pair")
    for (scale,l,r,axis),votes in sorted(by.items()):
        if votes.keys()-set(order):
            raise ValueError("unknown comparison")
        yield dict(scale=scale,left=l,right=r,axis_pair=axis,starts=sum(votes.values()),
                   **{"result_"+k.replace(" ","_"):votes[k] for k in order})


def main(grade,out,partial):
    data=[]
    for b in sorted(SMALL|LARGE):
        p=grade/("both-"+b)/"judgments.json"
        if partial and not p.is_file():
            continue
        d=validated(p)
        for seed in SEEDS:
            data.extend(evaluate(d,b,seed))
    stat=list(summarize(data))
    out.mkdir()
    write(out/"paired.csv",data)
    write(out/"counts.csv",stat)
    for r in stat:
        if r["scale"]=="all" and r["left"]=="R14" and r["axis_pair"] in (
               "dc_W+loop_H","dc_W+victim_F","copper_mutual_H+dc_W","dc_W+max_drop_V"):
            print(r["axis_pair"],r["right"],{k[7:]:v for k,v in r.items() if k.startswith("result_") and v})


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("grade",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--partial",action="store_true")
    main(**vars(p.parse_args()))
