# SPDX-License-Identifier: GPL-3.0-or-later
"""Rejoin supplemental trials. Bind positions, outer wires and unchanged via inventory."""
import csv
import json
import sys
from collections import Counter
from pathlib import Path

from haslam.review.dc import Snapshot
from select19 import stamp,read,save,check


def identity(b):
    return (sorted((f.uuid,f.x,f.y,f.side,f.rot) for f in b.footprints),
            sorted((t.uuid,t.net,t.layer,t.width,t.start,t.end) for t in b.tracks))


def vias(b):
    return Counter((v.x,v.y,v.net,v.drill,v.size) for v in b.vias)


def verify(folder,board):
    entries=[]
    for seed in (37217,81533):
        p=folder/board/str(seed)
        status=read(p/"status.json")
        trial=read(p/"trial.json")
        old=folder.parents[1]/"runner/runs"/f"{board}-{seed}/fit/board.kicad_pcb"
        new=p/"batch/plane/board.kicad_pcb"
        check(stamp(old)==trial["parent"] and stamp(new)==status["saved"])
        before,after=Snapshot(old),Snapshot(new)
        check(identity(before.board)==identity(after.board))
        diff=vias(after.board)-vias(before.board)
        check(not vias(before.board)-vias(after.board))
        check(diff.total()==status["via_count"] and all(k[2]==trial["rail"] for k in diff))
        check(status["connected_island"])
        native=read(p/"refill.json")
        check(not native["unconnected_items"] and not any(x["severity"]=="error" for x in native["violations"]))
        for arm,f in [("fit",old),("supply",new)]:
            entries.append(dict(board=board,seed=seed,arm=arm,file=str(f),sha256=stamp(f)))
    save(folder/(board+".json"),entries)


def delta(study,packet):
    raw=read(study/"judgments.json")["records"]
    for item in read(packet):
        m,=[r for r in raw if (r["seed"],r["arm"])==(item["seed"],item["arm"])]
        check(m["strict"] and m["file_sha"]==item["sha256"])
    if study.parent.name=="holes":
        # The mechanical diagnostic has common generated-only support.
        # No human comparison is possible on this grid.
        rows=[]
        for r in raw:
            if r["arm"] not in ("fit","supply"):
                continue
            q=r["measurements"]["all"]
            check(q["complete"] and q["probe_mm"])
            for group in ("axes","electric"):
                for k,methods in q[group].items():
                    for method,axis in methods.items():
                        rows.append(dict(board=r["board"],seed=str(r["seed"]),arm=r["arm"],
                            strict=str(r["strict"]),pitches_mm=" ".join(map(str,q["probe_mm"])),
                            key=k,method=method,**axis))
    else:
        rows=list(csv.DictReader((study/"intervals.csv").open()))
    for r in read(packet):
        if r["arm"]!="supply":
            continue
        board,seed=r["board"],str(r["seed"])
        control,=[x for x in read(packet) if str(x["seed"])==seed and x["arm"]=="fit"]
        index={}
        for x in rows:
            if x["board"]!=board or x["seed"]!=seed or x["arm"] not in ("fit","supply"):
                continue
            key=x["key"],x["method"]
            sub=index.setdefault(key,{})
            check(x["arm"] not in sub)
            sub[x["arm"]]=x
        for key,cases in index.items():
            a,b=cases.get("fit",{}),cases.get("supply",{})
            direction="no pair"
            if (a and b and a["strict"]==b["strict"]=="True" and a["pitches_mm"]==b["pitches_mm"]):
                direction="lower" if float(b["high"])<float(a["low"]) else (
                    "higher" if float(a["high"])<float(b["low"]) else "overlap")
            yield dict(study=study.name,board=board,seed=seed,parent=control["sha256"],
                       candidate=r["sha256"],axis=key[0],method=key[1],decision=direction,
                       **{p+"_"+k:v.get(k) for p,v in cases.items()
                          for k in ("low","median","high","pitches_mm")})


if __name__=="__main__":
    folder,output=map(Path,sys.argv[1:3])
    records=[]
    for case in sys.argv[3:]:
        board,path=case.split("=",1)
        verify(folder,board)
        records.extend(delta(Path(path),folder/(board+".json")))
    with output.open("x",newline="") as out:
        w=csv.DictWriter(out,fieldnames=list(dict.fromkeys(key for row in records for key in row)))
        w.writeheader()
        w.writerows(records)
