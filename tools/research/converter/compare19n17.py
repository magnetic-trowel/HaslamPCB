# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Replay completed M19n.15/16 slots and new M19n.17 slots at common costs."""
from pathlib import Path
import sys,csv
from compare19n16 import read,compare,consistency,frontier,save,AXES
from compare19n15 import independent


def audit(work,receipts,base,prev,archive,baseline):
    out=work/"checked"
    arms=("old","new","m17")
    totals=compare(work,receipts,out,arms)
    with (out/"campaign.csv").open() as data:
        rows=list(csv.DictReader(data))
    if len(rows)!=48 or len({(r["run"],r["tag"]) for r in rows})!=48:
        raise ValueError("Expected three arms with two seeds, four hosts and two slots")
    for r in rows:
        tag=r["run"]+"-"+r["tag"]
        root=work/r["run"]
        if (root/"in.kicad_pcb").read_bytes()!=(work/("old-"+r["board"]+"-"+r["seed"])/"in.kicad_pcb").read_bytes():
            raise ValueError("different source board")
        if r["eligible"]=="True" and not (out/(tag+".axes.json")).exists():
            raise ValueError("missing measurement "+tag)
    result={}
    for name in ("buck5","buck6","boost5"):
        combined=frontier(base,prev,archive,out,name)
        prior=baseline["audit"][name]
        combined.update(before=prior["after"],projected_before=prior["projected_after"])
        combined["matched"]={}
        for limit in ("within_route_cpu","within_charged","within_wall"):
            points={r["run"]+"-"+r["tag"]:{k:[float(r[k])]*2 for k in AXES}
                    for r in rows if r["board"]==name and r[limit]=="True" and r["eligible"]=="True"}
            combined["matched"][limit]=independent(points) if points else []
        result[name]=combined
    save(out/"results.json",dict(totals=totals,audit=result,consistency=consistency(out)))
    print(totals)


if __name__=="__main__":
    audit(*map(Path,sys.argv[1:6]),read(Path(sys.argv[6])))
