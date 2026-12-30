# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare held proposals on matched supports, including a thermal sensitivity.

No decision code. A missing original axis remains missing. Export model ranges
for each physical tradeoff. Keep supplemental comparisons out of the primary
results, even when a supplemental thermal run closes an energy balance.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
from math import isfinite
from pathlib import Path
from statistics import median
import csv
import json

from evidence12 import EXPERIMENTS, PROBES, compare_fields, identity, pool, supported
from outcomes12 import PRIMARY, coherent, outcome, read, relation


def packet(path):
    data=read(path)
    digest=data.pop("sha256")
    if sha256(json.dumps(data,separators=(",",":"),sort_keys=True).encode()).hexdigest()!=digest:
        raise ValueError("unverified report")
    return data


def key(r):
    return (*identity(r),r["arm"],r["id"])


def bind(block,heat):
    if (heat["precedence"]!="supplemental only" or block["manifest"]!=heat["primary"]
            or block["fieldplan"]!=heat["fieldplan"]):
        raise ValueError("different board or support plan")
    rows={key(r):r for r in block["records"]}
    if len(rows)!=len(block["records"]) or len(heat["records"])!=len(rows):
        raise ValueError("incomplete or duplicate supplement")
    result={}
    for item in heat["records"]:
        row=rows.pop(key(item))
        if (any(row.get(k)!=item.get(k) for k in ("job","strict","chosen","submitted_human"))
                or row["artifact_sha"]!=item["artifact"]
                or row["measurements"].keys()!=item["scopes"].keys()):
            raise ValueError("different artifact")
        sides={}
        for name,current in item["scopes"].items():
            original=row["measurements"][name]
            if (current["pitches"]!=original["probe_mm"] or current["original_missing"]!=original["missing"]
                    or current["original_complete"]!=original["complete"]
                    or current["original_thermal"]!=original["axes"].get("thermal_rise_K")):
                raise ValueError("changed thermal scope")
            value=current["secondary"]
            if value is None:
                continue
            if (len(set(current["pitches"]))!=2 or
                    not all(isfinite(value[f]) for f in ("low","median","high")) or
                    not value["low"]<=value["median"]<=value["high"]):
                raise ValueError("invalid temperature interval")
            sides[name]=value
        if result.setdefault(row["job"],sides)!=sides:
            raise ValueError("alias mismatch")
    return result


def inspect_pair(a,b,scope,sensitivity):
    label,_,_=outcome(a,b,scope)
    evidence,_=compare_fields(a,b,scope)
    obs=dict(complete=label,evidence=evidence)
    if evidence not in ("electrical-only","complete"):
        return obs,{}
    u,v=(x["measurements"][scope] for x in (a,b))
    effects={}
    for table in ("axes","extra","electric"):
        for name in sorted(u[table].keys()|v[table].keys()):
            axis=name if table=="extra" else name.split("/")[0]
            if axis not in PROBES:
                continue
            x,y=(t[table].get(name,{}) for t in (u,v))
            sign=coherent(x,y)
            if table=="electric" and set(x)!={"panel","coverage"}:
                sign="unavailable"
            effects[name]=(axis,sign,x,y)
    # Zero current, no vias and no recorded vias are different observations.
    for part in ("via","plan_area_mm2","floating_islands"):
        x,y=(sum(row[part] for row in item["inventory"].values()) for item in (a,b))
        obs[part]=[x,y]
    side=[sensitivity.get(k["job"],{}).get(scope) for k in (a,b)]
    if all(side):
        x,y=({"area":z} for z in side)
        effects["cut_cell_K"]=("cut_cell_K",coherent(x,y),x,y)
    obs["secondary"]="unavailable"
    if "cut_cell_K" in effects:
        # Check the same electrical keys with an independent area-based
        # heat interval. Never graft a supplemental axis onto a primary row.
        axes={k:v[1] for k,v in effects.items() if v[0] in PRIMARY and v[0]!="thermal_rise_K"}
        if set(PRIMARY)-{"thermal_rise_K"}<={k.split("/")[0] for k in axes}:
            obs["secondary"]=relation(dict(axes,cut_cell_K=effects["cut_cell_K"][1]))
    return obs,effects


def summarize(records):
    details,counts=defaultdict(list),defaultdict(Counter)
    outcomes,usage,conv=Counter(),Counter(),Counter()
    trace=[]
    for event,values in records:
        outcomes[event["complete"]]+=1
        usage[event["evidence"]]+=1
        conv[event.get("secondary","unavailable")]+=1
        signed={}
        for name,(axis,verdict,x,y) in values.items():
            counts[axis][verdict]+=1
            signed[name]=verdict
            if verdict=="unavailable":
                continue
            for model in sorted(x):
                lhs,rhs=x[model],y[model]
                details[axis,model].append((lhs["median"],rhs["median"]))
        trace.append(dict(event,signs=signed))
    measures=defaultdict(dict)
    for (axis,model),entries in details.items():
        means=[100*(x-y)/y for x,y in entries if y>0]
        measures[axis][model]=dict(n=len(entries),positive_denominator=len(means),
            median_change_pct=median(means) if means else None,median_delta=median(x-y for x,y in entries))
    return dict(scheduled=len(records),main=outcomes,available=usage,sensitivity=conv,
                directions=counts,descriptive=measures,starts=trace)

def write_csv(out,event,measurements):
    for metric,(_,verdict,x,y) in measurements.items():
        for model in sorted(x.keys()&y.keys()):
            a,b=x[model],y[model]
            data=[a[k] for k in ("low","median","high")]+[b[k] for k in ("low","median","high")]
            if not all(isfinite(i) for i in data) or not (data[0]<=data[1]<=data[2] and data[3]<=data[4]<=data[5]):
                raise ValueError("invalid model interval")
            out.writerow([*event,metric,model,verdict,*data])


def report(study,primary,secondary,pins,parents,out,*,partial=False):
    observations={}
    if len(primary)!=len(secondary):
        raise ValueError("incomplete secondary group")
    for grade,heat in zip(primary,secondary,strict=True):
        for job,data in bind(grade,heat).items():
            if observations.setdefault(job,data)!=data:
                raise ValueError("mismatched receipt")
    table,pending=pool(study,primary,pins,parents,partial=partial)
    arms=EXPERIMENTS[study]
    games=defaultdict(dict)
    for r in table["records"]:
        if r["chosen"]:
            games[identity(r)][r["arm"]]=r
    result={}
    out.writerow(("left","right","scope","board","seed","axis","model","all_models",
                  "left_low","left_median","left_high","right_low","right_median","right_high"))
    for left,right in combinations(arms,2):
        if left!=arms[0] and right not in (arms[-1],"control","native","unaided"):
            continue
        summaries=result[left+"-"+right]={}
        for scope in (("nominal","paired") if right=="human" else ("nominal","nominated","all")):
            records=[]
            for ident,choices in sorted(games.items()):
                a,b=choices.get(left),choices.get(right)
                z,values=inspect_pair(a,b,scope,observations)
                z.update(board=ident[0],seed=ident[1],movable=pins[ident[0]]["movable"])
                write_csv(out,(left,right,scope,*ident),values)
                records.append((z,values))
            summaries[scope]=summarize(records)
    return dict(study=study,pending=sorted(pending),pairs=result,
        scope="Decision and test panel fixed. Exclude identical, unqualified, unresolved electrical or "
              "unmatched artifacts from differences. Primary and supplemental relations are separate. "
              "Original thermal failure never earns primary credit. Axis directions use strict separation "
              "across all like models. Count probes, not independent boards. Per-model median paired changes "
              "also include overlapping ranges. A smaller via count or area is not a quality score.")


def main():
    p=ArgumentParser(description=__doc__)
    p.add_argument("study",choices=EXPERIMENTS)
    for item in ("pins","assay","area","dest"):
        p.add_argument(item,type=Path)
    p.add_argument("groups",nargs="+")
    p.add_argument("--parents",type=Path)
    p.add_argument("--partial",action="store_true")
    args=p.parse_args()
    primary=[args.assay/name/"judgments.json" for name in args.groups]
    secondary=[args.area/(name+"-balance.json") for name in args.groups]
    paths=[args.pins,*primary,*secondary]+([args.parents] if args.parents else [])
    with args.dest.with_suffix(".csv").open("x",encoding="utf-8",newline="") as f:
        notes=report(args.study,list(map(packet,primary)),list(map(packet,secondary)),
                     read(args.pins),read(args.parents) if args.parents else None,
                     csv.writer(f,lineterminator="\n"),partial=args.partial)
    notes["bindings"]=[sha256(path.read_bytes()).hexdigest() for path in paths]
    with args.dest.with_suffix(".json").open("x",encoding="utf-8") as f:
        json.dump(notes,f,sort_keys=True,allow_nan=False,indent=2)
        f.write("\n")


if __name__=="__main__":
    main()
