# SPDX-License-Identifier: GPL-3.0-or-later
"""Regrade complete delivery chains on a fixed start set after selections lock.

Keep the original strict multi-objective result, separate independent-method
directions, and report sign changes even for absolute-value objectives.
"""
from collections import Counter,defaultdict
from itertools import combinations
from statistics import median
from pathlib import Path
from argparse import ArgumentParser

import lock10 as lock
import run10
import score10


PHYSICAL=("dc_W","max_drop_V","concentration_A_mm2","thermal_rise_K","sense_V",
          "loop_H","loop_area_mm2","copper_mutual_H","shared_ohm")
SIGNED=("sense_V","copper_mutual_H","shared_ohm")
DIRECT=("dc_W","max_drop_V","sense_V")
CONTACTS={"land","wall","overlay_land","overlay_wall"}


def tag(name):
    return name.split("/",1)[0]


def voltage_sign(values):
    if not values:
        return None
    if min(values)>0:
        return 1
    if max(values)<0:
        return -1
    return 0


def signs(field):
    rows=defaultdict(list)
    for grid in (field or {}).get("grids",[]):
        t=grid.get("terminal")
        if not t:
            return {}
        for k,v in t["dc"]["sense_V"].items():
            rows["sense_V/"+k].append(v)
        for k,x in t["loops"].items():
            if "coupling" in x:
                for name in SIGNED[1:]:
                    rows[name+"/"+k].append(x["coupling"][name])
    return {k:voltage_sign(v) for k,v in rows.items()
            if len(v)==len(field["grids"]) and len(v)>1}


def polarity(a,b):
    if a is None or b is None:
        return "absent"
    if 0 in (a,b):
        return "uncertain"
    return "consistent" if a==b else "reversed"


def measure(a,b,key):
    """Separate matched PEEC grids from directions corroborated by both FV contacts."""
    if not (a and b and a["strict"] and b["strict"]):
        return dict(agreement="unavailable")
    x,y=a["axes"].get(key,{}),b["axes"].get(key,{})
    if not a.get("field_support") or a["field_support"]!=b.get("field_support"):
        return dict(agreement="unavailable")
    model="steady" if tag(key)=="thermal_rise_K" else "peec"
    if model not in x or model not in y:
        return dict(agreement="unavailable")
    u,v=x[model],y[model]
    same=(a["artifact_sha256"]==b["artifact_sha256"])
    result=dict(field="same" if same else score10.direction(u,v),
                delta=u["median"]-v["median"],left=u,right=v)
    if v["median"]:
        result["percent"]=100*result["delta"]/v["median"]
    if tag(key) in DIRECT:
        if (not a.get("fv_pitches_mm") or a["fv_pitches_mm"]!=b.get("fv_pitches_mm")
                or not CONTACTS<=x.keys() or not CONTACTS<=y.keys()):
            result["agreement"]="unavailable"
        else:
            result["agreement"]="same" if same else score10.compare_axis(x,y)
            result["fv"]={m:dict(direction="same" if same else score10.direction(x[m],y[m]),
                                 delta=x[m]["median"]-y[m]["median"]) for m in sorted(CONTACTS)}
    else:
        result["agreement"]=result["field"]
    if tag(key) in SIGNED:
        result["polarity"]=polarity(a["polarity"].get(key),b["polarity"].get(key))
    return result


def compare(a,b):
    if not a or not b:
        state="missing-left" if b else "missing-right" if a else "missing-both"
        return dict(strict=state,guarded=state,axes={})
    strict=score10.compare(a,b)["outcome"]
    keys=a["axes"].keys()|b["axes"].keys()
    axes={k:measure(a,b,k) for k in sorted(keys) if tag(k) in PHYSICAL}
    guarded=strict
    if strict in ("left-dominates","right-dominates"):
        if any(t.get("polarity","consistent")!="consistent" or t["agreement"]=="unavailable"
               for t in axes.values()):
            guarded="unresolved"
    return dict(strict=strict,guarded=guarded,axes=axes)


def summarize(trials):
    """Weights for aggregate paired differences remain explicit by board and seed."""
    group=defaultdict(list)
    for key,t in trials.items():
        for name,v in t["axes"].items():
            group[tag(name)].append((key,v))
    result={}
    for name,samples in sorted(group.items()):
        row=result[name]=dict(n=len(samples))
        for family in ("agreement","field","polarity"):
            if any(family in v for _,v in samples):
                row[family]=dict(Counter(v.get(family,"unavailable") for _,v in samples))
        if name not in DIRECT and name not in ("loop_H","thermal_rise_K","concentration_A_mm2"):
            continue
        for field in ("delta","percent"):
            data=[(x[field],k) for k,x in samples if field in x]
            if not data:
                continue
            row[field]=dict(n=len(data),median=median(z[0] for z in data),
                            best=min(data),worst=max(data))
    for name in DIRECT:
        if name not in result:
            continue
        samples=group[name]
        for c in sorted(CONTACTS):
            data=[x["fv"][c] for k,x in samples if "fv" in x]
            if data:
                result[name][c]=dict(median_delta=median(t["delta"] for t in data),
                                      direction=dict(Counter(t["direction"] for t in data)))
    return dict(starts=len(trials),strict=dict(Counter(q["strict"] for q in trials.values())),
                guarded=dict(Counter(q["guarded"] for q in trials.values())),axes=result)


def paired(cases,choices,left,right):
    rows={k:compare(choices.get((k,left)),choices.get((k,right))) for k in cases}
    circuits=sorted({c[0] for c in cases.values()})
    seeds=sorted({c[1] for c in cases.values()})
    def subset(index,v,exclude=False):
        sample={k:z for k,z in rows.items() if (cases[k][index]==v)!=exclude}
        totals=summarize(sample)
        dc=totals["axes"].get("dc_W",{})
        return dict(n=len(sample),dc=dc.get("agreement",{}),field=dc.get("field",{}),
                    median_dc_percent=dc.get("percent",{}).get("median"),strict=totals["guarded"])
    return dict(left=left,right=right,summary=summarize(rows),cases=rows,
                by_board={b:subset(0,b) for b in circuits},by_seed={s:subset(1,s) for s in seeds},
                leave_one_out={b:subset(0,b,True) for b in circuits})

def frontier(rows):
    """Certified dominance only. Offer count itself is never evidence of a win."""
    eligible={r["artifact_sha256"]:r for r in rows if r["strict"]}
    losers=set()
    for a,b in combinations(eligible.values(),2):
        relation=compare(a,b)["guarded"]
        if relation=="left-dominates":
            losers.add(b["artifact_sha256"])
        elif relation=="right-dominates":
            losers.add(a["artifact_sha256"])
    return set(eligible)-losers


def study(report,baseline,pairs):
    arms=defaultdict(list)
    groups=defaultdict(list)
    selected={}
    cases={}
    for row in report["candidates"]:
        arm=row["arm"]
        key=f'{row["board"]}-{row["seed"]}'
        if cases.setdefault(key,(row["board"],row["seed"]))!=(row["board"],row["seed"]):
            raise ValueError("invalid start")
        groups[key].append(row)
        if row["chosen"]:
            if (key,arm) in selected:
                raise ValueError("duplicate selection")
            selected[key,arm]=row
            arms[arm].append(row)
    if set(cases)!=set(baseline):
        raise ValueError("starts differ from the predeclared set")
    if set(a for pair in pairs for a in pair)-arms.keys():
        raise ValueError("unknown arm")
    coverage={}
    offers=defaultdict(Counter)
    for key,group in groups.items():
        preserved=frontier(group)
        for name in {r["arm"] for r in group}:
            made={r["artifact_sha256"] for r in group if r["arm"]==name and r["strict"]}
            stats=offers[name]
            stats["menus"]+=1
            stats["distinct"]+=len(made)
            stats["on_possible_front"]+=len(preserved & made)
            stats["with_possible_option"]+=bool(preserved & made)
            pick=selected.get((key,name))
            if pick:
                stats["selected_possible"]+=pick["artifact_sha256"] in preserved
                stats["selected_dominated"]+=pick["strict"] and pick["artifact_sha256"] not in preserved
    for name,items in sorted(arms.items()):
        ok=[r for r in items if r["strict"]]
        counts=Counter()
        for r in ok:
            counts.update({tag(key) for key in r["axes"] if "peec" in r["axes"][key]
                           or "steady" in r["axes"][key]})
        coverage[name]=dict(starts=len(cases),selected=len(items),strict=len(ok),
               opens=sum(bool(r["opens"]) for r in items),errors=sum(bool(r["errors"]) for r in items),
               complete=sum(not r["missing"] for r in ok),
               independent_dc=sum(CONTACTS|{"peec"}<=r["axes"].get("dc_W",{}).keys() for r in ok),
               missing=dict(Counter(k for r in ok for k in r["missing"])),coverage=dict(counts),
               opportunities=dict(offers[name]))
    return dict(schema="haslam.review.delivery-scores/1",manifest=report["manifest_sha256"],
                coverage=coverage,comparisons={a+"-vs-"+b:paired(cases,selected,a,b) for a,b in pairs})


def evaluate(root,expected):
    run10.independent()
    case=lock.read(root/"manifest.json")
    if case["manifest_sha256"]!=expected or lock.digest(case["rows"])!=expected:
        raise ValueError("different manifest")
    report=score10.score(root)
    stamps={}
    for row in report["candidates"]:
        job=row["job"]
        if job not in stamps:
            field=run10.read_cached(root/job,run10.fingerprint("field"),job,"field")
            stamps[job]=signs(field)
        row["polarity"]=stamps[job]
    return report


if __name__=="__main__":
    ap=ArgumentParser(description=__doc__)
    for p in ("root","costs","output"):
        ap.add_argument(p,type=Path)
    ap.add_argument("--manifest",required=True)
    ap.add_argument("--pair",action="append",nargs=2,required=True)
    args=ap.parse_args()
    baseline=lock.read(args.costs)["cases"]["literal"]
    results=study(evaluate(args.root,args.manifest),baseline,args.pair)
    lock.write(args.output,results)
    for name,v in results["comparisons"].items():
        e=v["summary"]
        z=e["axes"]["dc_W"]
        print(name,e["guarded"],z["agreement"],z.get("percent",{}).get("median"))
