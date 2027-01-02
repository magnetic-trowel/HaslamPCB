# SPDX-License-Identifier: GPL-3.0-or-later
"""Separate preselected revision, portfolio opportunity and actual inspection order."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from results18 import BOARDS,SEEDS,HERE,probes,records,eligible,reference,verify,direct,write,validated,read
from assess15 import contrasts,leader,fields,stamp


GROUPS={"R17":["fit","hybrid","r17combined","r17balanced"],
        "R18":["fit","capacity2","r18combined","r18balanced"],
        "Astra":["retry"],"as_saved":["human"]}


def cohort(root,b,s):
    main=records(root/("both-"+b),s,SEEDS)
    extra=validated(root/("edit-"+b)/"judgments.json")["records"]
    candidates={v["arm"]:v for v in extra if v["seed"]==s}
    def match(old,new):
        for k,value in old.items():
            if not value.get("file_sha"):
                continue
            if k not in new or any(value[field]!=new[k][field] for field in
                                  ("file_sha","artifact_sha","case","strict")):
                raise ValueError(f"unmatched {b} {s} {k}")
    match({k:main[k] for k in ("fit","hybrid","capacity2","human") if eligible(main[k])},candidates)
    pool=root/("independent-pooled-"+b)
    rows={**main,**candidates}
    if pool.exists():
        roster=validated(pool/"judgments.json")["records"]
        updated={r["arm"]:r for r in roster if r["seed"]==s}
        match({k:v for k,v in rows.items() if k not in ("raw","capacity") and
               (eligible(v) or reference(v))},updated)
        rows.update(updated)
    if len({v["case"] for v in rows.values()})!=1:
        raise ValueError("incompatible operating points")
    return {k:rows.get(k) for names in GROUPS.values() for k in names}


def menus(grade,b,s):
    d=cohort(grade,b,s)
    for rival in ("R17","Astra","as_saved"):
        for item in contrasts(d,GROUPS,[("R18",rival)],dict(board=b,seed=s),probes(b,HERE,18),True):
            section,key=item["group"],item["axis"]
            left=[d[k] for k in GROUPS["R18"] if eligible(d[k])]
            right=[d[k] for k in GROUPS[rival] if (reference if rival=="as_saved" else eligible)(d[k])]
            if left and right and not all(fields(r,section,key) for r in left+right):
                item["decision"]="missing"
            if item["decision"] in ("lower","higher"):
                verify(section,key,*( (left,right) if item["decision"]=="lower" else (right,left)))
            yield item


def review(root,b,s):
    directory=root/"copper/portfolios"
    name=f"{b}-{s}"
    f=directory/name
    seal=read(f/"seal.json")
    if (stamp(f/"seal.json")!=read(directory/"seals.json")[name] or
            any(stamp(f/(k+".json"))!=h for k,h in seal["hashes"].items())):
        raise ValueError("modified prospective choice")
    d=cohort(root/"grade",b,s)
    brief=read(f/"handoff.json") if "handoff" in seal["hashes"] and seal["state"] in ("held","screen_only") else {}
    queue=brief.get("inspection_queue",{})
    first=queue.get("first")
    selected=set(queue.get("alternatives",{}))|{first}
    if first and seal["state"]!="screen_only":
        raise ValueError("selected on hold")
    active={}
    if brief:
        raw=read(f/"report.json")
        if raw["board_sha256"]!={k:d[k]["file_sha"] for k in raw["order"] if eligible(d[k])}:
            raise ValueError("unmatched portfolio")
        active={k:d[k] for k in raw["order"]}
    for section,key in probes(b,HERE,18):
        winner,items=leader(list(active.values()),section,key)
        names={v["arm"] for v in items}
        for opponent in ("fit","retry","human"):
            other=d[opponent]
            ok=eligible(other) or reference(other)
            sign=direct(d[first],other,section,key) if first and ok else "no pair"
            if sign in ("lower","higher"):
                x,y=(d[first],other) if sign=="lower" else (other,d[first])
                verify(section,key,[x],[y])
            yield dict(board=b,seed=s,state=seal["state"],first=first,opponent=opponent,axis=key,
                       decision=sign,winner=winner,leaders=" ".join(sorted(names)),inspected=bool(names&selected),
                       retained=bool(names.intersection(queue.get("retain",[]))),
                       held=not first,choices=len(active))


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--queue",action="store_true")
    a=p.parse_args()
    if a.queue:
        data=[r for b in BOARDS for s in SEEDS for r in review(a.root,b,s)]
        write(a.out/"selection.csv",data)
        print([(r["board"],r["seed"],r["state"],r["first"]) for r in data if r["axis"]=="dc_W" and r["opponent"]=="fit"])
    else:
        data=[r for b in BOARDS for s in SEEDS for r in menus(a.root/"grade",b,s)]
        write(a.out/"menus.csv",data)
        for name in ("R17","Astra","as_saved"):
            for key in ("dc_W","loop_H","copper_mutual_H","victim_F","thermal_rise_K"):
                print(name,key,Counter(r["decision"] for r in data if r["right"]==name and r["axis"].partition("/")[0]==key))
