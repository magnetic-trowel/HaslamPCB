# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit previously selected policies on the checker, with no feedback to selection.

The editor and reference DC paths share a sheet kernel. These comparisons
test end-to-end geometry, transport, final measures and decisions. The
standalone Cartesian FV study tests the numerical method independently.
"""
import argparse
from itertools import combinations
from pathlib import Path
import math
from statistics import median

from fixtures8 import read,save
from outcomes8 import csv_file,load,score
from haslam.review.trade import interval,direction

DC=("probe_W","drop_V")
SWITCH=("area_mm2","overlap_mm2","plate_pF")
FIELD=("max_L_loop_nH","worst_loss.copper","worst_loss.copper_ac","worst_loss.loop_ac",
       "worst_loss.swnode","worst_pickup.peak","worst_overshoot.peak","worst_temp.junction")


def within(a,b,axes,point):
    """Independent component-wise partial order. Equal non-point ranges can overlap."""
    strict=False
    for k in axes:
        x,y=(a[k][-1],b[k][-1]) if point else (max(a[k]),min(b[k]))
        if not math.isfinite(x) or not math.isfinite(y) or x>y:
            return False
        strict |= x<y
    return strict


def frontier(rows,axes,point):
    if not axes or not all(all(r.get(k) for k in axes) for r in rows.values()):
        raise ValueError("insufficient comparable objectives")
    return sorted(n for n,r in rows.items() if not any(
        within(other,r,axes,point) for k,other in rows.items() if k!=n))


def scopes(verified):
    """Match observer identities and excitation between every pair in the group."""
    axes=set.intersection(*(set(v["sample"]) for v in verified.values()))
    requested=set.union(*(set(v["sample"]) for v in verified.values()))
    for x,y in combinations(verified.values(),2):
        d=score(x,y)
        if not d or any(d[k]=="unavailable" for k in DC):
            raise ValueError("mismatched DC comparison")
        axes.difference_update(k for k in FIELD if d.get(k,"unavailable")=="unavailable")
    if not set(DC)<=axes:
        raise ValueError("missing probes")
    rail=sorted(a for a in axes if a.startswith(("loss_W/","drop_V/")))
    extended=sorted(set((*SWITCH,*FIELD)) & axes)
    missing=sorted(requested-axes)
    return dict(total=list(DC),rails=rail,extended=[*rail,*extended]),missing


def check(key,decision,measures,partial):
    candidates=list(dict.fromkeys(("start",*decision["attempts"])))
    cold={n:load(key,n) for n in candidates}
    if any(not r or (r["raw"] and r["raw"]["status"]!="done") for r in cold.values()):
        if not partial:
            raise ValueError("incomplete verification on "+key)
        return
    verified={n:r for n,r in cold.items() if not r["failure"]}
    if "start" not in verified:
        raise ValueError("unusable parent")
    kept=set(decision["retained"])
    preserved=kept | set(decision["unresolved"]) | {"start"}
    samples={}
    notes={}
    for n in candidates:
        r=read(measures/key/(n+".json"))
        if r["key"]!=key or r["arm"]!=n:
            raise ValueError("different reviewer record")
        if "record" in r:
            if cold[n]["raw"]["input_sha256"]!=r["record"]["board_sha256"]:
                raise ValueError("changed reviewer input")
            samples[n]=r["record"]
        if n not in verified or n not in samples or n in decision["unresolved"]:
            continue
        notes[n]=samples[n]
    axes,missing=scopes(verified)
    values={n:r["sample"] for n,r in verified.items()}
    row=dict(key=key,tried=len(candidates)-1,feasible=len(verified),
             picked=decision["branch"],kept=len(kept),recoverable=len(preserved),
             unresolved=len(decision["unresolved"]),missing=missing,
             common_axes=axes,absent_from_review=sorted(set(verified)-preserved),fronts={})
    for label,metrics in axes.items():
        if not metrics:
            continue
        for mode in ("sampled","fine"):
            front=frontier(values,metrics,mode=="fine")
            row["fronts"][label+"_"+mode]=dict(front=front,missing=sorted(set(front)-preserved),
                retained=sorted(set(front)&kept),selected=decision["branch"] in front)
    agreement=[]
    for n,record in notes.items():
        for k,expected in values[n].items():
            m="max_drop_V" if k=="drop_V" else k
            if m not in record["samples"]:
                continue
            actual=record["samples"][m]
            if len(actual)!=len(expected):
                raise ValueError("different sample lengths")
            nonzero=[abs(v-w)/abs(w) for v,w in zip(actual,expected) if w]
            gaps=[abs(v-w) for v,w in zip(actual,expected)]
            x=dict(key=key,arm=n,axis=k,max_error=max(gaps),max_relative_error=max(nonzero,default=None))
            if n!="start" and "start" in notes:
                ref=notes["start"]["samples"]
                if m in ref:
                    pairs=(interval(record,m),interval(notes["start"],m))
                    x["editor"]=direction(*pairs)
                    x["verified"]=direction(expected,values["start"][k])
                    x["fine_increase"]=actual[-1]>ref[m][-1]
                    x["fine_decrease"]=actual[-1]<ref[m][-1]
            agreement.append(x)
    return row,agreement


def tally(items):
    errors=[r["max_error"] for r in items]
    rel=[r["max_relative_error"] for r in items if r["max_relative_error"] is not None]
    pairs=[(r["editor"],r["verified"]) for r in items if r.get("editor") in ("lower","higher")]
    confirmed=[a==b for a,b in pairs if b in ("lower","higher")]
    return dict(observations=len(items),strict_editor=len(pairs),strict_matched=len(confirmed),agree=sum(confirmed),
                opposite=len(confirmed)-sum(confirmed),max_absolute=max(errors,default=None),
                max_relative=max(rel,default=None),median_relative=median(rel) if rel else None)


def summarize(groups,observations):
    result=dict(starts=len(groups),attempts=sum(g["tried"] for g in groups),
                eligible_including_inputs=sum(g["feasible"] for g in groups),
                unresolved=sum(g["unresolved"] for g in groups),fronts={},measurements={})
    for name in sorted({k for g in groups for k in g["fronts"]}):
        rows=[g["fronts"][name] for g in groups if name in g["fronts"]]
        result["fronts"][name]=dict(starts=len(rows),references=sum(len(x["front"]) for x in rows),
               lost=sum(len(x["missing"]) for x in rows),on_menu=sum(len(x["retained"]) for x in rows),
               pick_on_front=sum(x["selected"] for x in rows))
    for axis in (*DC,"drop_V/","loss_W/",*SWITCH):
        sample=[o for o in observations if (o["axis"].startswith(axis) if axis.endswith("/") else o["axis"]==axis)]
        result["measurements"][axis]=tally(sample)
    result["extended_with_field"]=sum(bool(set(g["common_axes"]["extended"])&set(FIELD)) for g in groups)
    result["extended_with_switching_loop"]=sum("max_L_loop_nH" in g["common_axes"]["extended"] for g in groups)
    return result


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("policy")
    p.add_argument("output",type=Path)
    p.add_argument("--choices",type=Path,default=Path("policies.json"))
    p.add_argument("--measures",type=Path,default=Path("reviewed"))
    p.add_argument("--partial",action="store_true")
    a=p.parse_args()
    groups=[]
    evidence=[]
    for key,policies in read(a.choices).items():
        r=check(key,policies[a.policy],a.measures,a.partial)
        if r:
            groups.append(r[0])
            evidence.extend(r[1])
    totals=summarize(groups,evidence)
    a.output.mkdir(parents=True,exist_ok=True)
    save(a.output/"scope.json",groups)
    save(a.output/"audit.json",totals)
    csv_file(a.output/"differences.csv",evidence)
    print(a.policy,totals["starts"],totals["fronts"],totals["measurements"]["probe_W"])
