# SPDX-License-Identifier: GPL-3.0-or-later
"""Partition unsupported cohorts by exact pre-existing common human grid pairs."""
from itertools import combinations
from pathlib import Path
import csv
import sys

import grade21
import gates12 as g
import lock10 as l


def slices(root,dest):
    work=root.parent
    plan=g.pin(work/"plan")
    if l.digest(plan)!=grade21.HEADER:raise ValueError("plan")
    board=root.name.split("-")[-1]
    ledger=g.frozen(root,root/"audit.json")
    proof=root/"support"/(board+".json")
    q=g.readpacket(proof)
    if (q["program"]!=l.sha(g.__file__) or q["fieldplan"]!=grade21.HEADER or
            q["lock"]!=l.digest([rec for _,rec in ledger])):
        raise ValueError("incompatible support")
    human,={rec["job"] for _,rec in ledger if rec["arm"]=="human"}
    trace={t["pitch"]:set(t["passed"]) for t in q["trace"] if human in t["passed"]}
    native={}
    choices={}
    artifacts={}
    for row,rec in ledger:
        job=rec["job"]
        if job==human:continue
        gate=g.readpacket(root/job/"native.json")
        if gate["job"]!=job or l.sha(Path(row["file"]))!=rec["lock"]["files"][l.PCB]:
            raise ValueError("unbound native or layout")
        native[job]=gate["result"]["strict"]
        seg=artifacts.setdefault(job,[])
        seg.append(dict(board=board,seed=row["seed"],arm=row["arm"],file=row["file"],sha256=row["files"][l.PCB]))
    remaining={j for j,v in native.items() if v}
    dest.mkdir(exist_ok=True)
    groups=[]
    while remaining:
        options=[]
        for a,b in combinations(trace,2):
            group=trace[a]&trace[b]&remaining
            if group:options.append((len(group),a,b,group))
        if not options:break
        _,a,b,group=max(options,key=lambda r:r[0])
        labels=sorted((x for j in group for x in artifacts[j]),key=lambda r:(r["seed"],r["arm"]))
        idx=len(groups)+1
        path=dest/f"group{idx}.json"
        l.write(path,labels)
        groups.append(dict(group=idx,pair=[a,b],sha256=l.sha(path),jobs=len(group),labels=len(labels)))
        for j in group:choices[j]=(idx,f"{a} {b}")
        remaining-=group
    rows=[]
    for job,entries in artifacts.items():
        for r in entries:
            idx,pair=choices.get(job,("",""))
            rows.append(dict(board=board,seed=r["seed"],arm=r["arm"],job=job,sha256=r["sha256"],
                             group=idx,pair=pair,status="selected" if idx else "no common pair" if native[job] else "native hold"))
    with (dest/"coverage.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    g.save(dest/"registration.json",dict(program=l.sha(__file__),plan=grade21.HEADER,
        support=l.sha(proof),groups=groups,coverage=l.sha(dest/"coverage.csv")))
    print(groups)


if __name__=="__main__":
    slices(Path(sys.argv[1]).resolve(),Path(sys.argv[2]))

