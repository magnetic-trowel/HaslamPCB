# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Compare complete scored prefixes. Independent route and frontier witnesses."""
from pathlib import Path
import csv
import sys
from itertools import combinations
from statistics import median
from compare19n16 import AXES,read,save
from compare19n19 import challenge

ARMS=("m19","m20")


def candidates(work,arm,board,seed,count=2):
    name=f"{arm}-{board}-{seed}"
    r=read(work/"receipts"/(name+".run.json"))
    if (arm,board,seed)!=(r["arm"],r["board"],r["seed"]):
        raise ValueError("mislabelled search")
    rows=[]
    for slot in r["slots"]:
        key=name+"-"+slot["tag"]
        out=work/"checked"
        check=read(out/(key+".check.json"))
        row=dict(run=name,arm=arm,board=board,seed=seed,tag=slot["tag"],
                 start="warm" if r["parent"] else "cold",
                 operator=slot["local"].get("proposal",{}).get("mode","growth" if slot["local"] else "global"),
                 cpu=slot["cpu"],wall=slot["wall"],route_cpu=slot["routing"],score_cpu=slot["score"],
                 **{k:check.get(k) for k in ("mechanical","errors","opens","retained","eligible")})
        if row["eligible"]:
            if row["errors"] or row["opens"] or not row["mechanical"] or not row["retained"]:
                raise ValueError("invalid clean receipt")
            axes=read(out/(key+".axes.json"))
            audit=read(out/(key+".0.24.audit.json"))
            if not audit["clean"]:
                raise ValueError("audit mismatch")
            probe=read(out/(key+".probe.json"))
            for a in AXES:
                if axes[-1][a]!=probe["values"][a][1]:
                    raise ValueError("different coarse endpoint")
                row[a]=axes[-1][a]
                row["fine."+a]=probe["values"][a][-1]
        rows.append(row)
    times=[0.]+[row["cpu"] for row in rows]
    if (len(rows)!=count or len({row["tag"] for row in rows})!=count or
            any(not a<b for a,b in zip(times,times[1:])) or not times[-1]<=r["cpu"]):
        raise ValueError("incomplete campaign")
    return r,rows


def sensitivity(rows):
    result={}
    for a in AXES:
        clean=[r for r in rows if r["eligible"]]
        pairs=[(x[a]-y[a])*(x["fine."+a]-y["fine."+a]) for x,y in combinations(clean,2)
               if x["board"]==y["board"]]
        delta=[abs(x[a]-x["fine."+a])/x["fine."+a] for x in clean if x["fine."+a]]
        result[a]=dict(relative=median(delta) if delta else None,agree=sum(x>0 for x in pairs),
                       ties=pairs.count(0),reverse=sum(x<0 for x in pairs))
    return result


def compare(work,boards,seeds,*,count=2):
    rows=[]
    totals={}
    run={}
    for board in boards:
        for seed in seeds:
            pair=[candidates(work,arm,board,seed,count) for arm in ARMS]
            for key in ("parent","inputs"):
                if pair[0][0][key]!=pair[1][0][key]:
                    raise ValueError("unmatched "+key)
            for r,results in pair:
                for row in results:
                    row["within_route_cpu"]=row["cpu"]<=min(p["cpu"] for p,_ in pair)
                    row["within_wall"]=row["wall"]<=min(p["wall"] for p,_ in pair)
                    rows.append(row)
                run[results[0]["run"]]=r
    for arm in ARMS:
        group=[r for r in rows if r["arm"]==arm]
        for start in ("cold","warm","all"):
            selected=[r for r in group if start=="all" or r["start"]==start]
            def count(predicate):
                return len({r["run"] for r in selected if r["eligible"] and predicate(r)})
            keys={r["run"] for r in selected}
            totals[arm+"-"+start]=dict(searches=len(keys),slots=len(selected),
                searches_ok=count(lambda r:True),cpu_matched=count(lambda r:r["within_route_cpu"]),
                wall_matched=count(lambda r:r["within_wall"]),
                fixed_cpu={str(t):count(lambda r:r["cpu"]<=t) for t in (300,600,900,1200)},
                cpu=sum(run[k]["cpu"] for k in keys),wall=sum(run[k]["wall"] for k in keys),
                eligible=sum(r["eligible"] for r in selected),clean_2d=sum(bool(r["mechanical"]) for r in selected),
                retained=sum(r["retained"] for r in selected),open_slots=sum(bool(r["opens"]) for r in selected),
                measured=sensitivity(selected))
    folder=work/"checked"
    with (folder/"campaign.csv").open("w",newline="") as f:
        writer=csv.DictWriter(f,fieldnames=list(dict.fromkeys(k for r in rows for k in r)))
        writer.writeheader()
        writer.writerows(rows)
    challenge(folder)
    results=read(folder/"challenge.json")
    if any(v.get("missed") for b in results.values() for v in b.values()):
        raise ValueError("lost a fine mesh alternative")
    save(folder/"results.json",dict(totals=totals,boards=boards,seeds=seeds))
    return totals


if __name__=="__main__":
    work=Path(sys.argv[1])
    boards=sorted(p.parent.name for p in (work/"sources").glob("*/dispatch.json"))
    print(compare(work,boards,[int(x) for x in sys.argv[2:]]))
