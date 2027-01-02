# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit the impact of sharing charge grids across archived placement menus.

Use the frozen development archive, never new holdouts for method selection.
This reader is independent of the production comparator.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
import csv
from hashlib import sha256
from itertools import combinations
from math import isfinite
import json
from pathlib import Path
from statistics import median

import numpy as np


def read(path):
    return json.loads(path.read_bytes())


def save(path,rows):
    with path.open("x",newline="",encoding="utf-8") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)


def relation(a,b):
    return "lower" if a[1]<b[0] else "higher" if b[1]<a[0] else "overlap"


def compare(a,b):
    x=relation((a["low"],a["high"]),(b["low"],b["high"]))
    y=relation((a["ref_low"],a["ref_high"]),(b["ref_low"],b["ref_high"]))
    answer=("neither" if x==y=="overlap" else "agree" if x==y else
            "reference only" if x=="overlap" else "screen only" if y=="overlap" else "opposite")
    return dict(local=x,reference=y,comparison=answer)


def gather(shelf,directory,methods):
    catalog=read(shelf/"catalog.json")
    direct=read(shelf/"reference.json")
    groups=defaultdict(dict)
    for n,(key,r) in enumerate(catalog.items()):
        if n!=r["index"] or sha256(Path(r["path"]).read_bytes()).hexdigest()!=key:
            raise ValueError("different case order or copper")
        groups[r["board"]][n]=r["spec"]
    if len(catalog)!=45 or set(map(int,direct))!=set(range(45)):
        raise ValueError("not the sealed earlier archive")
    fields=[]
    calls=[]
    for name,items in sorted(groups.items()):
        spec=next(iter(items.values()))
        if any(test!=spec for test in items.values()):
            raise ValueError("unmatched fields")
        names=["source_pF",*["victim_pF/"+v for v in spec["victims"]],"reference_pF","world_pF"]
        for method in methods:
            doc=read(directory/(name+"-"+method+".json"))
            if (method,spec["net"])!=(doc["method"],doc["net"]):
                raise ValueError("different method or electrode")
            table=doc.get("table",[])
            row=dict(circuit=name,mode=method,layouts=len(items),held=bool(doc.get("hold")),
                     seconds=None,panels=None,mm=None,invalid=None)
            calls.append(row)
            if row["held"]:
                continue
            if set(map(lambda r:int(r["label"]),table))!=set(items):
                raise ValueError("missing layout")
            for level in range(3):
                grid={(r["pitch_mm"],*r["origin"]) for r in table if r["level"]==level}
                if len(grid)!=1:
                    raise ValueError("incompatible registration")
            row.update(seconds=doc["build"]+sum(r["seconds"] for r in table),mm=table[-1]["pitch_mm"],
                       panels=max(r["panels"] for r in table),invalid=sum(bool(r["invalid"]) for r in table))
            for n in items:
                samples=[r for r in table if int(r["label"])==n]
                if sorted(r["level"] for r in samples)!=[0,1,2]:
                    raise ValueError("different grid coverage")
                ref=direct[str(n)]
                for j,probe in enumerate(names):
                    if ref["invalid"] or not ref["results"] or any(probe in r["invalid"] for r in samples):
                        continue
                    if any(len(r["value"])!=len(names) for r in ref["results"]):
                        raise ValueError("lost receiver")
                    full=[r["value"][j] for r in ref["results"]]
                    # The field archive uses fF. The client uses pF.
                    local=[1e3*v for r in samples for v in r["values"][probe]]
                    if any(not isfinite(f) or f<=0 for f in full+local):
                        raise ValueError("invalid integrated charge")
                    fields.append(dict(circuit=name,mode=method,index=n,probe=probe,
                        low=min(local),centre=median(local),high=max(local),
                        ref_low=min(full),ref_centre=median(full),ref_high=max(full),
                        gap_fF=abs(median(local)-median(full)),
                        discrepancy_pct=100*abs(median(local)/median(full)-1)))
    return calls,fields


def evidence(fields):
    blocks=defaultdict(list)
    for r in fields:
        blocks[r["circuit"],r["mode"],r["probe"]].append(r)
    for (circuit,mode,probe),d in sorted(blocks.items()):
        for a,b in combinations(d,2):
            yield dict(circuit=circuit,mode=mode,probe=probe,left=a["index"],right=b["index"],**compare(a,b))


def analyze(folder,methods):
    calls,fields=gather(folder[0],folder[1],methods)
    comparisons=list(evidence(fields))
    out=folder[2]
    out.mkdir()
    save(out/"cases.csv",calls)
    save(out/"fields.csv",fields)
    save(out/"pairs.csv",comparisons)
    for mode in methods:
        active=[v for v in calls if v["mode"]==mode]
        c=Counter(q["comparison"] for q in comparisons if q["mode"]==mode)
        print(mode,"held",sum(v["layouts"] for v in active if v["held"]),
              "CPU",round(sum(v["seconds"] or 0 for v in active)),dict(c))
        for group in ("victim","source","reference","world"):
            x=[v["discrepancy_pct"] for v in fields if v["mode"]==mode and v["probe"].startswith(group)]
            if x:
                print(group,len(x),*np.percentile(x,[50,90,100]).round(2))


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path,nargs=3,help="archive, registration runs, fresh output")
    p.add_argument("methods",nargs="+")
    analyze(**vars(p.parse_args()))
