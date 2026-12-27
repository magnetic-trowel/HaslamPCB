# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Compare matched search prefixes, retaining the entire historical archive."""
import csv,sys
from pathlib import Path
from compare19n16 import AXES,compare,consistency,frontier,read,save,promotion
from compare19n15 import independent
from collect19n17 import collect

def report(work,prior,receipts,base,prev,archive,*,arms=("m17","m18")):
    merged=work/"merged"
    sources=[(a,prior,prior/"receipts") for a in arms[:-1]]
    if len(arms)==2:
        sources.append(("m17",work,receipts))
    collect(merged,[*sources,(arms[-1],work,receipts)])
    out=merged/"checked"
    totals=compare(merged,merged/"receipts",out,arms)
    with (out/"campaign.csv").open() as data:
        rows=list(csv.DictReader(data))
    if len(rows)!=24*len(arms) or len({(r["run"],r["tag"]) for r in rows})!=24*len(arms):
        raise ValueError("incomplete comparison")
    for r in rows:
        roots=[merged/(a+"-"+r["board"]+"-"+r["seed"]) for a in arms]
        for file in ("in.kicad_pcb","plane.kicad_pcb","dispatch.json"):
            if len({(root/file).read_bytes() for root in roots})!=1:
                raise ValueError("different inputs "+file)
        if r["eligible"]=="True" and not (out/(r["run"]+"-"+r["tag"]+".axes.json")).exists():
            raise ValueError("missing independent measurement")
    for arm,summary in totals.items():
        attempts=[r for r in rows if r["arm"]==arm]
        summary["feasible_2d"]=sum(r["mechanical"]=="True" for r in attempts)
        summary["prefix"]={}
        for limit in ("within_route_cpu","within_charged","within_wall"):
            done=[r for r in attempts if r[limit]=="True"]
            summary["prefix"][limit]=dict(slots=len(done),retained=sum(r["retained"]=="True" for r in done),
                eligible=sum(r["eligible"]=="True" for r in done),
                successful=len({r["run"] for r in done if r["eligible"]=="True"}))
    results={}
    for board in sorted({r["board"] for r in rows}):
        if board in ("buck5","buck6","boost5"):
            for arm in ("old","new"):
                for pattern in ("*.axes.json","*.audit.json"):
                    for f in (prior/"checked").glob(arm+"-"+board+"-"+pattern):
                        (out/f.name).symlink_to(f.resolve())
            before=frontier(base,prev,archive,prior/"checked",board)
            data=frontier(base,prev,archive,out,board)
            data.update(before=before["after"],projected_before=before["projected_after"])
        else:
            levels={f.name.split(".")[0]:read(f) for f in out.glob("*-"+board+"-*.axes.json")}
            def front(keys,axes=None,exact=False):
                intervals={}
                for k in keys:
                    last=levels[k][-1]
                    intervals[k]=({x:[last[x]]*2 for x in (axes or last)} if exact else promotion.box(levels[k]))
                return independent(intervals) if intervals else []
            old=[k for k in levels if not k.startswith(arms[-1]+"-")]
            data=dict(before=front(old),after=front(levels),exact=front(levels,exact=True),
                      projected_before=front(old,AXES,True),projected_after=front(levels,AXES,True))
            assert set(data["exact"])<=set(data["after"])
        data["matched"]={}
        for limit in ("within_route_cpu","within_charged","within_wall"):
            pts={r["run"]+"-"+r["tag"]:{k:[float(r[k])]*2 for k in AXES}
                 for r in rows if r["board"]==board and r[limit]=="True" and r["eligible"]=="True"}
            data["matched"][limit]=independent(pts) if pts else []
        results[board]=data
    save(out/"results.json",dict(totals=totals,audit=results,consistency=consistency(work/"checked")))
    print(totals)

if __name__=="__main__":
    report(*map(Path,sys.argv[1:]))
