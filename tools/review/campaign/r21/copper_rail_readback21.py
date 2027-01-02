# SPDX-License-Identifier: GPL-3.0-or-later
"""Check supply, ground and remaining loss at each common support, using only public CSVs."""
from argparse import ArgumentParser
from collections import defaultdict
import csv
from math import fsum, isclose, isfinite
from pathlib import Path

from copper_roles21 import BOARDS, PARENTS, SEEDS

FV = ("land","wall","overlay_land","overlay_wall")
LANES = (("primary","peec"),) + tuple((k,m) for k in ("primary","refined") for m in FV)
SIDES = ("before","after")
KINDS = ("supply","return","other","total")


def check(test, detail):
    if not test:
        raise ValueError(detail)


def close(x,y):
    return isfinite(x) and isfinite(y) and isclose(x,y,rel_tol=1e-9,abs_tol=1e-12)


def table(folder,name):
    with (folder/("copper-"+name+".csv")).open(encoding="utf-8",newline="") as f:
        return list(csv.DictReader(f))


def collapse(rows,field,local,loads):
    """Keep all support points paired. Average no two models together."""
    check(rows and field["unit"]=="uW", "no matched rail sample or wrong units")
    model=rows[0]["method"]
    phases=defaultdict(dict)
    for row in rows:
        pitch=float(row["pitch_mm"])
        check(isfinite(pitch) and pitch>0,"invalid pitch")
        key=pitch,row["phase_x"],row["phase_y"]
        q=phases[key]
        net=row["net"]
        check(net and net not in q and len(row["load_sha256"])==64,"bad or duplicate rail record")
        q[net]=row
        check(row["role"]==("return" if net=="GND" else "supply" if net==local else "other"),
              "incorrect endpoint role")
        token=row["load_sha256"],float(row["positive_A"])
        check(loads.setdefault(net,token)==token and isfinite(token[1]) and token[1]>0,"changed current")
        for side in SIDES:
            check(row[side+"_job"]==field[side+"_job"] and row[side+"_file"]==field[side+"_file"]
                  and len(row[side+"_packet"])==64,"different physical candidate or packet")
            check(all(isfinite(float(row[side+k])) and float(row[side+k])>=0 for k in
                      ("_max_kcl","_max_energy","_uW","_total_uW")),"invalid numerical result")
            if model=="peec":
                check(row[side+"_contact"]=="peec" and len(row[side+"_mesh"])==64
                      and key[1:]==("",""),"missing PEEC geometry")
            else:
                expected=model.removeprefix("overlay_")
                check(row[side+"_contact"] in {"land",expected} and
                      row[side+"_quantized"] in ({"True","False"} if model.startswith("overlay_") else {"False"})
                      and all(0<=float(p)<1 for p in key[1:]),"different contact model or phase")
        check(close(float(row["after_uW"])-float(row["before_uW"]),float(row["delta_uW"])),
              "incorrect per-net change")
    pitches={key[0] for key in phases}
    check(len(pitches)==2 and len(phases)==(2 if model=="peec" else 4)
          and len({key[1:] for key in phases})==(1 if model=="peec" else 2),"mixed grid support")
    points={}
    for key,group in phases.items():
        check(set(group)==set(loads) and {local,"GND"}<=set(group),"dropped active net")
        samples={}
        for side in SIDES:
            check(all(len({r[side+suffix] for r in group.values()})==1
                      for suffix in ("_total_uW","_packet","_mesh","_max_kcl","_max_energy")),"mixed sample")
            values={kind:fsum(float(r[side+"_uW"]) for r in group.values() if r["role"]==kind)
                    for kind in KINDS[:-1]}
            values["total"]=float(next(iter(group.values()))[side+"_total_uW"])
            check(close(fsum(values[k] for k in KINDS[:-1]),values["total"]), "invalid partition")
            samples[side]=values
        points[key]=samples
    if rows[0]["study"]=="primary" and rows[0]["scope"]!="all":
        for side in SIDES:
            loss=[point[side]["total"] for point in points.values()]
            for name,v in (("low",min(loss)),("high",max(loss))):
                ref=field[f"{model}_{side}_{name}"]
                if ref:
                    check(close(float(ref),v),"published primary envelope mismatch")
    return points


def effect(start,end):
    """A within-grid sign is descriptive. Direction requires separate envelopes."""
    lo,hi=min(end)-max(start),max(end)-min(start)
    vote="lower" if hi<0 else "higher" if lo>0 else "overlap"
    changes=[b-a for a,b in zip(start,end,strict=True)]
    return vote,lo,hi,min(changes),max(changes)


def numerics(out,points):
    for kind in KINDS:
        first,last=[[r[s][kind] for r in points.values()] for s in SIDES]
        vote,lo,hi,a,b=effect(first,last)
        out[kind+"_direction"]=vote
        out[kind+"_low_uW"], out[kind+"_high_uW"]=lo,hi
        out[kind+"_paired_low_uW"],out[kind+"_paired_high_uW"]=a,b
    # Signed return penalty per unit of supply saving. Avoid ratios when
    # the supply envelopes overlap, even if every paired point is lower.
    if out["supply_direction"]=="lower":
        offsets=[]
        for p in points.values():
            x,y=p["before"],p["after"]
            offsets.append(100*(y["return"]-x["return"])/(x["supply"]-y["supply"]))
        out["offset_pct_low"]=min(offsets)
        out["offset_pct_high"]=max(offsets)


def derive(folder):
    roster={(r["board"],r["seed"],r["arm"]):r for r in table(folder,"trials")}
    fields={(r["board"],r["seed"],r["before"]):r for r in table(folder,"fields")
            if r["axis"]=="dc_W" and r["after"]==r["before"]+"local"}
    data=defaultdict(list)
    for row in table(folder,"rails"):
        data[row["board"],row["seed"],row["family"],row["study"],row["method"]].append(row)
    for board in BOARDS:
        for seed in map(str,SEEDS):
            for parent in PARENTS:
                field=fields[board,seed,parent]
                child=roster[board,seed,parent+"local"]
                paired=child["usable"]=="True" and roster[board,seed,parent]["usable"]=="True"
                nets=child["local_net"]
                loads={}
                instances={}
                for study,method in LANES:
                    rows=data.pop((board,seed,parent,study,method),[])
                    out=dict(board=board,seed=seed,family=parent,study=study,method=method,
                             supply=nets,job_before=field["before_job"],job_after=field["after_job"],
                             status="missing" if paired else "no pair",
                             sample_count=0,primary_decision=field["independent"])
                    if rows:
                        check(paired,"held intervention has a rail measurement")
                        points=collapse(rows,field,nets,loads)
                        if study=="refined":
                            other=instances.get(("primary",method))
                            if other:
                                common=set(points)&set(other)
                                check(len(common)==2 and all(other[k]==points[k] for k in common),
                                      "shared fine samples changed")
                        instances[study,method]=points
                        check(len({r["scope"] for r in rows})==1,"mixed measurement scope")
                        out.update(status="complete",sample_count=len(points),scope=rows[0]["scope"],
                                   pitches_mm=" ".join(map(str,sorted({k[0] for k in points}))))
                        numerics(out,points)
                    yield out
    check(not data,"unexpected measurement")


def verify(folder):
    rows=list(derive(folder))
    public=table(folder,"returns")
    columns=set().union(*(set(row) for row in rows))
    check(public==[{k:str(row.get(k,"")) for k in columns} for row in rows],"changed summary")
    print("Verified",len(public),"method assignments and",sum(int(x["sample_count"]) for x in public),
          "paired mesh and phase rows")


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    verify(parser.parse_args().folder)
