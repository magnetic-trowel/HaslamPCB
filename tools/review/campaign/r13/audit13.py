# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit directions in a portable report against an independent R12-style grade."""
import argparse
from collections import Counter
import json
from pathlib import Path

COLUMNS = {
    "dc_uW": ("dc_W","peec",1e6),
    "drop_uV": ("max_drop_V","peec",1e6),
    "j_eff_A_mm2": ("concentration_A_mm2","peec",1),
    "drive_copper_nH": ("loop_H","peec",1e9),
    "loop_mm2": ("loop_area_mm2","peec",1),
    "sense_uV": ("sense_V","peec",1e6),
    "shared_uohm": ("shared_ohm","peec",1e6),
    "board_K": ("thermal_rise_K","steady",1),
}


def direction(after,before):
    if after[1]<before[0]:
        return "down"
    if after[0]>before[1]:
        return "up"
    return "overlap"


def metric(local):
    for name,axis in local["measurements"].items():
        base,sep,suffix = name.partition("/")
        if base not in COLUMNS:
            continue
        label,model,scale = COLUMNS[base]
        yield name,axis,local["order"],"axes",label+sep+suffix,model,scale
    charge = local["charge"]
    for net,test in charge["sources"].items():
        for k,v in test["axes"].items():
            if k.startswith("victim_pF/"):
                name = "victim_F/"+net+"/"+k.split("/",1)[1]
                yield name,v,charge["order"],"electric",name,"panel",1e12


def compare(local,grade):
    if local["holds"] or local["status"]!="screen_only":
        raise ValueError("incomplete local evidence")
    records = {row["file_sha"]:row for row in grade["records"] if row["strict"]}
    refs = {k:records[sha] for k,sha in local["board_sha256"].items()}
    if len({(r["board"],r["seed"]) for r in refs.values()})!=1:
        raise ValueError("need a matched circuit and start")
    baseline = local["baseline"]
    result = []
    for name,values,order,group,key,model,scale in metric(local):
        observed = dict(zip(order,values,strict=True))
        ref = {label:r["measurements"]["paired"] for label,r in refs.items()}
        grids = {tuple(r["probe_mm"]) for r in ref.values()}
        for label in refs:
            if label==baseline:
                continue
            data = dict(candidate=label,axis=name,status="missing")
            result.append(data)
            if len(grids)!=1 or not all(observed.get(k) for k in (label,baseline)):
                continue
            spans = [ref[k][group].get(key,{}).get(model) for k in (label,baseline)]
            if not all(spans):
                continue
            other = [[s["low"]*scale,s["high"]*scale] for s in spans]
            local_dir = direction(observed[label],observed[baseline])
            ref_dir = direction(*other)
            data.update(local=local_dir,reference=ref_dir,
                        status="reference_overlap" if ref_dir=="overlap" else
                        "local_overlap" if local_dir=="overlap" else
                        "agree" if local_dir==ref_dir else "reverse")
    return result


if __name__=="__main__":
    ap = argparse.ArgumentParser()
    for name in ("portable","grade","out"):
        ap.add_argument(name,type=Path)
    args = ap.parse_args()
    rows = compare(json.loads(args.portable.read_bytes()),json.loads(args.grade.read_bytes()))
    with args.out.open("x") as fp:
        json.dump(rows,fp,sort_keys=True,indent=1)
    print(Counter(r["status"] for r in rows))
    for row in rows:
        if row["status"]!="agree":
            print(row["candidate"],row["axis"],row["status"])
