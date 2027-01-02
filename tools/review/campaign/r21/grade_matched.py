# SPDX-License-Identifier: GPL-3.0-or-later
"""Maximum common matched geometry. Selection can see only sealed topology and native status."""
import csv
from itertools import combinations
from pathlib import Path
import sys

import gates12 as g
import lock10 as l

HEADER="b6b445a3f1ed2e37d8a3c564aa84ff03f6215c3d4f0818d379b6e1a61435a6d5"


def select(root,source,digest,directory):
    if not __debug__:
        raise RuntimeError("checks required")
    if l.sha(source)!=digest:raise ValueError("wrong prior roster")
    board="camera"
    support=g.readpacket(root/"support"/(board+".json"))
    plan=g.pin(root.parent/"plan")
    ledger=g.frozen(root,root/"audit.json")
    if (l.digest(plan)!=HEADER or support["fieldplan"]!=HEADER or support["program"]!=l.sha(g.__file__)
            or support["lock"]!=l.digest([r for _,r in ledger])):
        raise ValueError("unbound screen")
    labels={(r["seed"],r["arm"]):r for _,r in ledger if r["arm"]!="human"}
    human,={r["job"] for _,r in ledger if r["arm"]=="human"}
    rows=l.read(source)
    if {(r["seed"],r["arm"]) for r in rows}!=set(labels) or len(rows)!=len(labels):
        raise ValueError("different label set")
    roster={}
    for item in rows:
        key=item["seed"],item["arm"]
        rec=labels[key]
        if (rec["lock"]["files"][l.PCB]!=item["sha256"] or l.sha(Path(item["file"]))!=item["sha256"]):
            raise ValueError("changed layout")
        recpt=g.readpacket(root/rec["job"]/"native.json")
        if recpt["job"]!=rec["job"]:raise ValueError("not the same file")
        if recpt["result"]["strict"]:roster[key]=rec["job"]
    trace={p["pitch"]:set(p["passed"]) for p in support["trace"]}
    # Use the largest subset of distinct passing jobs, then the most labels.
    # Ties follow the frozen pitch order. Neither loss nor a rank is visible.
    choices=[]
    for x,y in combinations(trace,2):
        eligible=trace[x]&trace[y]
        if human not in eligible:continue
        selected={key:job for key,job in roster.items() if job in eligible}
        choices.append(((len(set(selected.values())),len(selected)),(x,y),selected))
    _,grids,winners=max(choices,key=lambda item:item[0])
    if not winners:raise ValueError("no joint geometry")
    directory.mkdir(exist_ok=True)
    details=[]
    for key,r in labels.items():
        job=r["job"]
        valid=[p for p,passing in trace.items() if job in passing]
        joint=[p for p in valid if human in trace[p]]
        status=("selected" if key in winners else "native hold" if key not in roster else
                "no pair with original" if len(joint)<2 else "outside common support")
        details.append(dict(seed=key[0],arm=key[1],job=job,sha256=r["lock"]["files"][l.PCB],
                            status=status,valid_pitches=" ".join(map(str,valid)),
                            joint_with_human=" ".join(map(str,joint)),shared_grids=" ".join(map(str,grids))))
    subset=[r for r in rows if (r["seed"],r["arm"]) in winners]
    l.write(directory/"selected.json",subset)
    with (directory/"coverage.csv").open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=list(details[0]))
        w.writeheader()
        w.writerows(details)
    receipt=dict(program=l.sha(__file__),source=digest,fieldplan=HEADER,
                 support=l.sha(root/"support"/(board+".json")),grids=grids,labels=len(winners),
                 selected=l.sha(directory/"selected.json"),coverage=l.sha(directory/"coverage.csv"))
    g.save(directory/"receipt.json",receipt)
    print(receipt)


if __name__=="__main__":
    select(Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3],Path(sys.argv[4]))
