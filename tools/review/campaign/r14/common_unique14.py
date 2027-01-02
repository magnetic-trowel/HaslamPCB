# SPDX-License-Identifier: GPL-3.0-or-later
"""Group identical editor proposals before counting common return checks."""
from argparse import ArgumentParser
from collections import defaultdict, Counter
import csv
from pathlib import Path

from common_audit14 import answer
from compare14 import write


def ordered(r,k):
    return r[k] if r[k] not in ("higher","lower") else (
        "higher" if r[k]=="lower" else "lower")


def groups(pairs,twins):
    """File duplicates are removed upstream. Fold normalized edit duplicates here."""
    alias={}
    for t in twins:
        a,b=t["first"],t["other"]
        if ((t["case"],b) in alias or a==b or int(t["unmatched_values"])):
            raise ValueError("invalid copper equivalence")
        alias[t["case"],b]=a
    uses=set()
    lookup=defaultdict(list)
    drawings={}
    for r in pairs:
        kind,c=r["kind"],r["case"]
        if r["status"]!=answer(r["peec"],r["fv"]) or kind not in ("edit","both"):
            raise ValueError("invalid direction")
        a,b=r["left"],r["right"]
        for label,key in ((a,"first_file"),(b,"second_file")):
            if drawings.setdefault((kind,c,label),r[key])!=r[key]:
                raise ValueError("two files with the same label")
        if kind=="edit":
            if (c,a) in alias:
                uses.add((c,a))
                a=alias[c,a]
            if (c,b) in alias:
                uses.add((c,b))
                b=alias[c,b]
        if a==b:
            if r["status"] in ("agree","opposite","FV only","PEEC only"):
                raise ValueError("copies show a separated change")
            continue
        if a>b:
            a,b=b,a
            r=dict(r,peec=ordered(r,"peec"),fv=ordered(r,"fv"))
        lookup[kind,c,a,b].append(r)
    if set(alias)!=uses:
        raise ValueError("unknown copper alias")
    rows=[]
    for (kind,case,left,right),copies in sorted(lookup.items()):
        board,seed=next(iter({(r["board"],r["seed"]) for r in copies}))
        if any((r["board"],r["seed"])!=(board,seed) for r in copies):
            raise ValueError("different experiments")
        vals={(r["peec"],r["fv"],r["same_grid"]) for r in copies}
        if len(vals)!=1:
            raise ValueError("inconsistent repeated direction")
        (peec,fv,same),=vals
        rows.append(dict(kind=kind,case=case,board=board,seed=seed,left=left,right=right,
                         copies=len(copies),same_grid=same,peec=peec,fv=fv,status=answer(peec,fv)))
    return rows


def run(folder):
    def read(file):
        with (folder/file).open(newline="") as f:
            return list(csv.DictReader(f))
    rows=groups(read("common/cohort.csv"),read("edits/repeats.csv"))
    for kind in ("both","edit"):
        section=[x for x in rows if x["kind"]==kind]
        print(kind,len(section),dict(Counter(r["status"] for r in section)))
        for board in sorted({x["board"] for x in section}):
            print(board,dict(Counter(r["status"] for r in section if r["board"]==board)))
        print("identical pitch",dict(Counter(r["status"] for r in section if r["same_grid"]=="True")))
    out=folder/"common/geometry.csv"
    write(out,rows)


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("folder",type=Path)
    run(**vars(p.parse_args()))
