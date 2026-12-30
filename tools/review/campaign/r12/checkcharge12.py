# SPDX-License-Identifier: GPL-3.0-or-later
"""Compare the frozen one-volt test to two independent representations."""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from pathlib import Path
from statistics import median
import json

from account12 import sha
from effects12 import packet
from outcomes12 import coherent,read


def axes(spec):
    for entry in spec["sources"]:
        net=entry["net"]
        yield net,"source_pF","source_F/"+net
        yield net,"world_pF","world_F/"+net
        if entry.get("reference"):
            yield net,"reference_pF","to_reference_F/"+net
        for victim in entry.get("victims",[]):
            yield net,"victim_pF/"+victim,"victim_F/"+net+"/"+victim


def compare(a,b,scope,data,sources):
    if (not a["strict"] or not b["strict"] or a["job"]==b["job"]
            or any(a[k]!=b[k] for k in ("case","board","seed"))):
        raise ValueError("not a qualified pair")
    x,y=[r["measurements"].get(scope) for r in (a,b)]
    ready=x and y and len(set(x["probe_mm"]))==2 and x["probe_mm"]==y["probe_mm"]
    if ready:
        for p in x["probe_mm"]:
            fresh,old=[s["fields"][str(p)] for s in (a,b)]
            if any(fresh[k]!=old[k] for k in ("shape","window")):
                raise ValueError("different electric supports")
    notes=[]
    for net,field,key in axes(sources):
        actual=data.get("tests",{}).get(net,{}).get("axes",{}).get(field)
        if actual:
            fast=coherent({"s":actual["after"]},{"s":actual["before"]})
            if fast!=actual["direction"] and not (fast=="equal" and actual["direction"]=="overlap"):
                raise ValueError("inconsistent decision")
        else:
            fast="unavailable"
        sign="missing-grid"
        refs={}
        if ready:
            u,v=(z["electric"].get(key,{}) for z in (x,y))
            sign="unavailable"
            if set(u)==set(v)=={"panel","coverage"}:
                sign=coherent(u,v)
                for model in sorted(u):
                    refs[model]=[u[model]["median"]*1.e12,v[model]["median"]*1.e12]
        resolved={"lower","higher"}
        if sign in resolved:
            verdict=("agreed" if fast==sign else "reversed" if fast in resolved else
                     "screen-unavailable" if not actual else "screen-overlap")
        elif sign in ("unavailable","missing-grid"):
            verdict="no-reference"
        else:
            verdict="reference-unresolved"
        notes.append(dict(axis=field.split("/")[0],key=key,reference=sign,fast=fast,decision=verdict,
                          model_pF=refs,screen_pF=[actual[c]["median"] for c in ("after","before")] if actual else []))
    return notes


def summary(rows):
    stats=defaultdict(Counter)
    fast=defaultdict(Counter)
    ref=defaultdict(Counter)
    values=defaultdict(dict)
    for entry in rows:
        for note in entry["notes"]:
            name=note["axis"]
            stats[name][note["decision"]]+=1
            fast[name][note["fast"]]+=1
            ref[name][note["reference"]]+=1
            if not note["screen_pF"]:
                continue
            for model,observed in note["model_pF"].items():
                for j,prediction,actual in zip((entry["after"],entry["before"]),note["screen_pF"],observed,strict=True):
                    # Portable meshes depend on the paired geometry. Do not
                    # present a board repeated in multiple arms as independent.
                    values[name,model][entry["after"],entry["before"],j,note["key"]]=prediction,actual
    errors=defaultdict(dict)
    for (axis,model),data in values.items():
        relative=[abs(lhs-rhs)/abs(rhs) for lhs,rhs in data.values() if rhs]
        errors[axis][model]=dict(n=len(data),median_abs_pF=median(abs(x-y) for x,y in data.values()),
             nonzero=len(relative),relative_median=median(relative) if relative else None)
    return dict(pairs=len(rows),decision=stats,screen=fast,full=ref,errors=errors)


def load_pairs(root):
    timing=read(root/"timing.json")
    if sha(root/"plan.json")!=timing["plan"]:
        raise ValueError("changed plan")
    plan=read(root/"plan.json")
    by_digest={}
    for pair,info in timing["records"].items():
        if info.get("invalid"):
            by_digest[pair]={}
        else:
            path=root/pair/"screen.json"
            if sha(path)!=info["report"]:
                raise ValueError("stale measurement")
            by_digest[pair]=read(path)
    return plan,timing,by_digest


def assess(root,referee):
    plan,timing,by_digest=load_pairs(root)
    tests=plan["pairs"]
    available=sorted({t["group"] for t in tests})
    primary={}
    binding={}
    for name in available:
        f=referee/name/"judgments.json"
        group=packet(f)
        binding[name]=sha(f)
        primary[name]={(r["job"],r["seed"]):r for r in group["records"]}
    result={}
    for scope in ("nominal","nominated","all"):
        details=[]
        for t in tests:
            if t["status"]!="test":
                continue
            ids=t["after"]+"-"+t["before"]
            a,b=[primary[t["group"]][t[k],t["seed"]] for k in ("after","before")]
            obs=by_digest[ids]
            if obs and (obs["board_sha256"]!=a["file_sha"] or obs["before_sha256"]!=b["file_sha"]):
                raise ValueError("different artifacts")
            source="pencil_sources" if t["group"]=="drawings" else "sources"
            notes=compare(a,b,scope,obs,plan["inputs"][source][t["board"]])
            details.append(dict(t,notes=notes))
        if set(by_digest)!={d["after"]+"-"+d["before"] for d in details}:
            raise ValueError("missing pair")
        unique={d["after"]+"-"+d["before"]:d for d in details}
        by_slice={k:summary([r for r in unique.values() if fn(r)]) for k,fn in {
            "all":lambda r:True, "development":lambda r:r["pilot"],"other":lambda r:not r["pilot"],
            "placement":lambda r:r["group"]=="routed","direct":lambda r:r["group"]=="drawings",
            "shared":lambda r:r["group"].startswith("edit")}.items()}
        result[scope]=dict(groups=by_slice,records=details)
    jobs=list(timing["records"].values())
    return dict(results=result,manifest=timing["plan"],wheel=plan["wheel"],binding=binding,
                status=Counter(t["status"] for t in tests),runs=len(jobs),exit=Counter(r["exit"] for r in jobs),
                elapsed_s=timing["seconds"],cpu_s=sum(r["cpu_s"] for r in jobs),
                median_s=median(r["seconds"] for r in jobs) if jobs else None,
                peak_MiB=max((r["peak_KiB"]/1024 for r in jobs),default=None),
                scope="Supplement only. Unique artifact pairs. All named probes count, regardless of "
                      "direction. Nominal and topology-selected paired supports must be reported separately.")


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for arg in ("records","referee","output"):
        p.add_argument(arg,type=Path)
    a=p.parse_args()
    result=assess(a.records,a.referee)
    with a.output.open("x",encoding="utf-8") as f:
        json.dump(result,f,indent=1,allow_nan=False,sort_keys=True)
        f.write("\n")
