# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare two installations on sealed saved outputs. No layout is changed."""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from itertools import combinations
from math import isfinite
from pathlib import Path
from statistics import median
import json

from evidence12 import compare_fields
from front12 import sensitivity
from outcomes12 import coherent, read, relation
from screen12 import sha, summarize


def readback(folder, grade, required):
    packet=read(folder/"calibration.json")
    if packet["binding"]!=sha(grade):
        raise ValueError("different independent grade")
    measured={}
    for f in folder.glob("*/fast.json"):
        d=f.parent
        if read(d/"locked.json")!={"measurement":sha(f)}:
            raise ValueError("changed measurement")
        meta=read(f)
        spec=read(d/"spec.json")
        if (sha(d/"spec.json")!=meta["spec"] or sha(d/"output.json")!=meta["hash"]
                or spec["checks"]!=read(d/"checks.json") or spec["loads"]!=read(d/"loads.json")):
            raise ValueError("changed inputs or report")
        item=spec["file"]
        if item in measured or item not in required:
            raise ValueError("duplicate or unexpected artifact")
        report=read(d/"output.json")
        if report.get("board_sha256")!=item or meta["returncode"] not in (0,1):
            raise ValueError("unreadable decision")
        c=report["connectivity"]
        hold=bool(c["split_nets"] or c["possible_shorts"] or c["refill_required"])
        if hold != bool(meta.get("objection")):
            raise ValueError("gate disagreement")
        if ({} if hold else summarize(report)["values"])!=meta["values"]:
            raise ValueError("unreproducible screen")
        measured[item]=(spec,meta)
    if set(measured)!=required:
        raise ValueError("incomplete matched panel")
    return measured


def direction(a,b,name):
    if name not in a or name not in b:
        return "unavailable"
    return coherent({"screen":a[name]},{"screen":b[name]})


def policy(screen,keys):
    """Keep incomplete rows. No overlap is a tie, no proxy substitutes for L."""
    live=set(screen)
    counts=Counter()
    for i,j in combinations(sorted(screen),2):
        result=relation({k:direction(screen[i],screen[j],k) for k in keys})
        counts[result]+=1
        if result=="left-dominates":
            live.discard(j)
        if result=="right-dominates":
            live.discard(i)
    return live,counts


def fronts(groups,scope,measured):
    totals=Counter()
    for group in groups.values():
        choices,front,_=sensitivity(group,scope)
        if len(choices)<2:
            continue
        rows={r["artifact_sha"]:r for r in group if r["artifact_sha"] in choices}
        axes={frozenset(r["measurements"][scope]["axes"]) for r in rows.values()}
        if len(axes)!=1:
            raise ValueError("unmatched field keys")
        keys,=axes
        compact={k:measured[r["file_sha"]][1]["values"] for k,r in rows.items()}
        other={k for k in keys if not k.startswith("loop_H/")}
        for kind,requested in (("legacy",other),("full",keys)):
            live,counts=policy(compact,requested)
            totals.update({kind+"_"+key:value for key,value in counts.items()})
            totals[kind+"_retained"]+=len(live)
            totals[kind+"_missed"]+=len(front["primary"]-live)
            totals[kind+"_missed_exposure"]+=len(front["electric"]-live)
        totals.update(starts=1,points=len(choices),primary=len(front["primary"]),
                      exposure=len(front["electric"]))
    return totals


def paired(groups,scope,measured,arm,control):
    sectors=Counter()
    by_axis=defaultdict(Counter)
    for group in groups.values():
        def pick(label):
            selected=[r for r in group if r["arm"]==label and r["chosen"]]
            if len(selected)>1:
                raise ValueError("ambiguous nomination")
            return selected[0] if selected else None
        a,b=pick(arm),pick(control)
        state,observed=compare_fields(a,b,scope)
        sectors[state]+=1
        if not observed:
            continue
        x,y=[measured[r["file_sha"]][1]["values"] for r in (a,b)]
        primary=[s for axis,s,_ in observed if axis=="loop_H"]
        keys={k for k in a["measurements"][scope]["axes"] if k.startswith("loop_H/")}
        if len(keys)!=1 or len(primary)!=1:
            raise ValueError("expected exactly one registered drive")
        label,=keys
        sign,=primary
        by_axis[sign][direction(x,y,label)]+=1
    return dict(starts=sectors,drive=by_axis)


def analyze(grade,old,new,study):
    rows=[r for r in read(grade)["records"] if r["arm"]!="human"]
    groups=defaultdict(list)
    for r in rows:
        groups[r["board"],r["seed"]].append(r)
    needed={r["file_sha"] for r in rows if r["strict"]}
    left,right=[readback(f,grade,needed) for f in (old,new)]
    checks=Counter()
    ratios=[]
    for item in sorted(needed):
        s,a=left[item]
        t,b=right[item]
        if any(s[k]!=t[k] for k in ("file","project","loads","checks","pitch")):
            raise ValueError("different operating state")
        if a["returncode"]!=b["returncode"] or a.get("objection")!=b.get("objection"):
            raise ValueError("different gate")
        same={k:v for k,v in b["values"].items() if not k.startswith("loop_H/")}
        if a["values"]!=same:
            raise ValueError("non-drive measurement changed")
        checks["unchanged_other_axes"]+=1
        checks["objections"]+=bool(a.get("objection"))
        checks["drive"]+=any(k.startswith("loop_H/") for k in b["values"])
        ratios.append(b["cpu_s"]/a["cpu_s"])
    performance={}
    for name,measure in (("old",left),("new",right)):
        wheels={s["wheel"] for s,_ in measure.values()}
        if len(wheels)!=1:
            raise ValueError("mixed releases")
        events=[v for _,v in measure.values()]
        for k in ("seconds","cpu_s","peak_kib"):
            if not all(isfinite(e[k]) and e[k]>0 for e in events):
                raise ValueError("invalid resource observation")
        performance[name]=dict(wheel=wheels.pop(),cpu_s=sum(v["cpu_s"] for v in events),
            median_wall_s=median(v["seconds"] for v in events),peak_KiB=max(v["peak_kib"] for v in events))
    arms={"placement":("r12","unaided"),"direct":("hybrid","native")}[study]
    return dict(study=study,checks=checks,grade=sha(grade),performance=performance,
        paired_cpu_ratio=median(ratios),
        nominations={s:paired(groups,s,right,*arms) for s in ("nominal","nominated")},
        shadow={s:fronts(groups,s,right) for s in ("nominal","all")},
        scope="Retrospective projections of a measured common panel. Missing or disputed axes cannot dominate. "
              "The legacy projection omits drive inductance. No new designs or nominations.")


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("study",choices=("placement","direct"))
    for argument in ("grade","old","new","dest"):
        parser.add_argument(argument,type=Path)
    args=parser.parse_args()
    score=analyze(args.grade,args.old,args.new,args.study)
    with args.dest.open("x",encoding="utf8") as stream:
        json.dump(score,stream,sort_keys=True,indent=2,allow_nan=False)
        stream.write("\n")
