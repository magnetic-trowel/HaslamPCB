# SPDX-License-Identifier: GPL-3.0-or-later
"""Publish via, pour, current and peak temperature evidence on matched copper."""
from argparse import ArgumentParser
import csv
from pathlib import Path

from edits14 import validated, write
from compare14 import paired, reference, support


def physical(r):
    q=paired(r)
    if not support(q):
        return {}
    row={}
    def interval(which,metric,key,scale=1.,model="peec"):
        m=q.get(which,{}).get(metric,{}).get(model)
        if m and m["count"]>=2:
            for x in ("low","median","high"):
                row[key+"_"+x]=m[x]*scale
    interval("axes","dc_W","dc_uW",1e6)
    interval("axes","concentration_A_mm2","loss_weighted_j_A_mm2")
    interval("axes","thermal_rise_K","primary_rise_K",model="steady")
    interval("extra","copper/maximum_A_mm2","peak_sheet_j_A_mm2")
    interval("extra","copper/via_W","via_uW",1e6)
    interval("extra","copper/via_peak_A","via_A")
    interval("extra","copper/via_peak_A_mm2","via_j_A_mm2")
    for item in ("fill_only","nonfill","off_center"):
        interval("extra","portion_W/"+item,item+"_uW",1e6)
    return row


def shared_heat(r,thermal):
    h=thermal.get((r["board"],str(r["seed"]),r["arm"]))
    if not h:
        return {}
    if h["artifact"]!=r["artifact_sha"]:
        raise ValueError("thermal designation belongs to another board")
    if h["eligible"]!="True" or not (h["low"] and h["high"]):
        return {}
    if tuple(sorted(map(float,(h["pitch1"],h["pitch2"]))))!=support(paired(r)):
        raise ValueError("auxiliary thermal support mismatch")
    return {"aux_split":h["split"],**{
        "aux_rise_K_"+x:float(h[x]) for x in ("low","median","high","grid_span","contact_span") if h[x]}}


def collect(study):
    heat={}
    if (study/"heat.csv").is_file():
        with (study/"heat.csv").open(newline="") as f:
            for h in csv.DictReader(f):
                key=h["board"],h["seed"],h["arm"]
                if key in heat:
                    raise ValueError("duplicate auxiliary thermal row")
                heat[key]=h
    report=validated(study/"judgments.json")
    for r in report["records"]:
        if not (r["strict"] or reference(r)):
            continue
        p=paired(r)
        copper=list((r.get("inventory") or {}).values())
        inventory={}
        if copper:
            inventory=dict(vias=sum(n["via"] for n in copper),
                           plan_area_mm2=sum(n["plan_area_mm2"] for n in copper),
                           floating_islands=sum(n["floating_islands"] for n in copper))
        yield dict(study=study.name,board=r["board"],arm=r["arm"],seed=r["seed"],
                   artifact_sha=r["artifact_sha"],strict=r["strict"],
                   complete=p.get("complete",False),grids=" ".join(map(str,p.get("probe_mm") or [])),
                   **inventory,**physical(r),**shared_heat(r,heat))


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("out",type=Path)
    p.add_argument("studies",nargs="+",type=Path)
    args=p.parse_args()
    rows=[r for directory in args.studies for r in collect(directory)]
    write(args.out,rows)
    print(len(rows),"labels",len({v["artifact_sha"] for v in rows}),"artifacts")
