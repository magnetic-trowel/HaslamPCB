# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Verify paired search outcomes and replay the archive against all clean offspring."""
from pathlib import Path
from statistics import median
import sys,csv,json
from compare19n15 import independent,read
from haslam.stage import promotion
from haslam.stage.population import save

AXES=("loss.copper","loop_nH","pickup.peak")


def stamp(result):
    return sorted((x["subject"],x["name"],str(x["typ"])) for x in result["ledger"]
                  if x["name"] in ("I_A","V_V","f_sw_Hz","t_i_s","C_sw_F"))


def frontier(base,prev,archive,out,board):
    hist=read(base/board/"final.json")
    boxes=dict(hist["bounds"])
    points={k:v[-1] for k,v in hist["samples"].items()}
    for f in (prev/board).glob("*.verified.json"):
        tag=f.name[:-len(".verified.json")]
        levels=read(f)["samples"]
        boxes[tag]=promotion.box(levels)
        points[tag]=levels[-1]
    reference=stamp(read(base/board/"human.dense.json"))
    def add(f,tag):
        data=read(f)
        for h in (.32,.24):
            x=read(f.parent/(f.name[:-len(".axes.json")]+f".{h}.audit.json"))
            if not x["clean"] or stamp(x)!=reference:
                raise ValueError("audit mismatch "+tag)
        boxes[tag]=promotion.box(data)
        points[tag]=data[-1]
    for f in archive.glob("*-"+board+"-*.axes.json"):
        add(f,"archive-"+f.name.split(".")[0])
    def projected():
        return independent({k:{x:[r[x],r[x]] for x in AXES} for k,r in points.items()})
    before=independent(boxes)
    initial=projected()
    for f in out.glob("*-"+board+"-*.axes.json"):
        add(f,f.name.split(".")[0])
    exact=independent({k:{x:[v,v] for x,v in r.items()} for k,r in points.items()})
    final=independent(boxes)
    assert set(exact)<=set(final)
    assert final==sorted(k for k,b in boxes.items() if not any(promotion.dominates(a,b) for a in boxes.values()))
    return dict(before=before,after=final,exact=exact,projected_before=initial,projected_after=projected())


def consistency(out):
    """Within-board comparisons only. Count reversals, ties and fine-grid changes."""
    from itertools import combinations
    result={}
    for axis in AXES:
        signs=[]
        drift=[]
        separated=0
        for family in sorted({p.name.split("-")[1] for p in out.glob("*.axes.json")}):
            rows=[[r[axis] for r in read(p)] for p in out.glob("*-"+family+"-*.axes.json")]
            bands=[(b-abs(b-a),b+abs(b-a)) for a,b in rows]
            separated+=sum(b<c or d<a for (a,b),(c,d) in combinations(bands,2))
            drift.extend(abs(a-b)/b for a,b in rows if b)
            signs.extend((a-c)*(b-d) for (a,b),(c,d) in combinations(rows,2))
        result[axis]=dict(agree=sum(v>0 for v in signs),reversed=sum(v<0 for v in signs),
                          separated=separated,ties=signs.count(0),median_delta=median(drift) if drift else None)
    return result


def compare(work,records,out,arms=("old","new")):
    rows=[]
    runs={}
    for receipt in sorted(records.glob("*.run.json")):
        name=receipt.name.split(".")[0]
        run=read(receipt)
        root=work/name
        start=(root/"in.kicad_pcb").stat().st_mtime
        run["charged"]=run["route_cpu"]=0.
        for slot in run["slots"]:
            tag=slot["tag"]
            lines=(root/tag/"log").read_text().splitlines()
            log=json.loads(next(l for l in reversed(lines) if l.startswith("[haslam.budget] ")).split(" ",1)[1])
            run["charged"]+=log["charged_s"]
            span=log["ledger"][""]
            run["route_cpu"]+=span["cpu"]+span["child_cpu"]
            entry=read(out/(name+"-"+tag+".check.json"))
            fitness=root/tag/"fitness.json"
            finished=fitness if fitness.exists() else root/tag/"member.json"
            row=dict(run=name,board=run["board"],seed=run["seed"],arm=run["arm"],
                     route_s=slot["wall"],charged=run["charged"],route_cpu=run["route_cpu"],elapsed_s=finished.stat().st_mtime-start,
                     **{k:entry.get(k) for k in ("tag","retained","eligible","mechanical","errors","opens")})
            if entry["eligible"]:
                row.update({k:entry["axes"][-1][k] for k in AXES})
            rows.append(row)
        runs[name]=run
    if not runs or any(len(run["slots"])!=2 for run in runs.values()):
        raise ValueError("incomplete paired run")
    totals={}
    for arm in arms:
        jobs={k:v for k,v in runs.items() if v["arm"]==arm}
        counts=[]
        for k,v in jobs.items():
            peers=[runs[a+"-"+v["board"]+"-"+str(v["seed"])] for a in arms]
            # Compare completed score receipts before the same elapsed cutoff.
            end=min(j["wall"] for j in peers)
            group=[r for r in rows if r["run"]==k]
            for field in ("charged","route_cpu"):
                limit=min(j[field] for j in peers)
                for r in group:
                    r["within_"+field]=r[field]<=limit
            for row in group:
                row["within_wall"]=row["elapsed_s"]<=end
            counts.append(dict(matched_cpu=any(r["eligible"] and r["within_route_cpu"] for r in group),
                matched_work=any(r["eligible"] and r["within_charged"] for r in group),complete=len(group),clean=sum(r["eligible"] for r in group),
                retained=sum(r["retained"] for r in group),paired_s=end,
                paired=any(r["eligible"] and r["elapsed_s"]<=end for r in group)))
        totals[arm]=dict(matched_cpu=sum(v["matched_cpu"] for v in counts),
                         matched_work=sum(v["matched_work"] for v in counts),
                         charged=sum(r["charged"] for r in jobs.values()),
                         route_cpu=sum(r["route_cpu"] for r in jobs.values()),cpu=sum(r["cpu"] for r in jobs.values()),wall=sum(r["wall"] for r in jobs.values()),
                         slots=sum(v["complete"] for v in counts),clean=sum(v["clean"] for v in counts),
                         retained=sum(v["retained"] for v in counts),jobs=len(jobs),
                         success=sum(bool(v["clean"]) for v in counts),matched=sum(v["paired"] for v in counts))
    with (out/"campaign.csv").open("w",newline="") as file:
        w=csv.DictWriter(file,sorted(rows[0].keys()-set(AXES))+list(AXES))
        w.writeheader()
        w.writerows(rows)
    return totals


if __name__=="__main__":
    work,records,base,prev,archive=map(Path,sys.argv[1:])
    out=work/"checked"
    totals=compare(work,records,out)
    audit={name:frontier(base,prev,archive,out,name) for name in ("buck5","buck6","boost5")}
    save(out/"results.json",dict(totals=totals,audit=audit,consistency=consistency(out)))
    print(totals)
