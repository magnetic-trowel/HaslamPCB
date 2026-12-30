# SPDX-License-Identifier: GPL-3.0-or-later
"""Pool frozen panels, resolve aliases and keep missing axes visible.

Use one blank experiment or one direct drawing experiment, or an ordered
list of disjoint shared-draft groups. Supports, candidates and nominations
must already be locked. Never choose a winner or change any gate here.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
from itertools import combinations
import json
from math import isfinite
from pathlib import Path
from statistics import median

from outcomes12 import PRIMARY, audit, coherent, read


EXPERIMENTS = {
    "placement": ("r12","r11","unaided","seat","automatic","rerank","human"),
    "direct": ("hybrid","hybridblind","native","hybrid1","literal1","human"),
    "editor": ("guided","hybrid","deterministic","control","parent"),
}
EXTRA = ("copper/maximum_A_mm2","copper/via_W","copper/via_peak_A","copper/via_peak_A_mm2",
         "portion_W/nonfill","portion_W/fill_only","portion_W/overlap","portion_W/off_center")
PROBES = (*PRIMARY,"source_F","victim_F","world_F",*EXTRA)


def identity(row):
    return row["board"],row["seed"]


def pool(study,blocks,pins,parents=None,*,partial=False):
    """Detect mixed experiments, stale parent routing, repeated or missing groups."""
    arms = EXPERIMENTS[study]
    edit = study=="editor"
    if edit != (parents is not None):
        raise ValueError("shared drafts require their own admission ledger")
    enrolled = ({(k,r["seed"]) for k,r in parents.items()} if edit else
                {(k,s) for k,row in pins.items() for s in row["seeds"]})
    appeared,records,pareto=set(),[],{}
    if not edit and len(blocks)!=1:
        raise ValueError("one adjudication expected")
    for block in blocks:
        games = defaultdict(list)
        for r in block["records"]:
            key=identity(r)
            if key not in enrolled or r["arm"] not in arms or r["arm"]=="parent":
                raise ValueError("unregistered board, start or policy")
            games[key].append(r)
        if not games or appeared.intersection(games):
            raise ValueError("empty or repeated group")
        appeared.update(games)
        for (name,seed),group in games.items():
            if len({(r["arm"],r["id"]) for r in group})!=len(group):
                raise ValueError("duplicate attempt")
            if len({r["case"] for r in group})!=1:
                raise ValueError("different cases")
            chosen = [r["arm"] for r in group if r["chosen"]]
            if len(chosen)!=len(set(chosen)):
                raise ValueError("multiple choices")
            records.extend(group)
            if edit:
                initial = [r for r in group if r["id"]=="input"]
                if (set(chosen)!=set(arms[:-1]) or {r["arm"] for r in initial}!=set(chosen)
                        or len({(r["job"],r["artifact_sha"],r["strict"]) for r in initial})!=1
                        or initial[0]["file_sha"]!=parents[name]["files"][".kicad_pcb"]):
                    raise ValueError("mismatched input or editor nomination")
                records.append(dict(initial[0],arm="parent",chosen=True))
            elif "human" not in chosen:
                raise ValueError("missing reference")
        if pareto.keys() & block["pareto"].keys():
            raise ValueError("duplicate comparison")
        pareto.update(block["pareto"])
    if not partial and appeared!=enrolled:
        raise ValueError("incomplete campaign")
    return dict(records=records,pareto=pareto),enrolled-appeared


def status(row):
    flags = []
    for part in ("submitted","refill"):
        v=row[part]
        if v["errors"]:
            flags.append(part+"_errors")
        if v["opens"]:
            flags.append(part+"_opens")
    if not row["mechanical"]:
        flags.append("physical")
    if row["changed_fill"]:
        flags.append("fill_changed")
    if row["issues"]:
        flags.append("other_checks")
    if not row["strict"] and not flags:
        flags.append("other_hold")
    return flags


def supported(row):
    return row.get("submitted_human",False) if row["arm"]=="human" else row["strict"]


def compare_fields(a,b,scope):
    """Retain paired observations when a separate thermal solve is unavailable."""
    if not (a and b):
        return "no-pair",[]
    if identity(a)!=identity(b) or a["case"]!=b["case"]:
        raise ValueError("different probes")
    if not all(supported(r) for r in (a,b)):
        return "held",[]
    if a["artifact_sha"]==b["artifact_sha"]:
        return "same-artifact",[]
    if not all(r["fv_complete"] for r in (a,b)):
        return "missing-fv",[]
    if a["fv_mm"]!=b["fv_mm"]:
        raise ValueError("incompatible FV")
    u,v=(r["measurements"].get(scope) for r in (a,b))
    if not u or not v or len(set(u["probe_mm"]))!=2 or u["probe_mm"]!=v["probe_mm"]:
        return "missing-fields",[]
    for t in u["probe_mm"]:
        x,y=(r["fields"][str(t)] for r in (a,b))
        if any(x[k]!=y[k] for k in ("shape","window")):
            raise ValueError("mismatched field support")
    if not all(r["complete"] or set(r["missing"])=={"thermal"} for r in (u,v)):
        return "incomplete",[]
    names = lambda r:{z.split("/")[0] for z in r["axes"]}
    if (set(PRIMARY)-{"thermal_rise_K"}) - (names(u)&names(v)):
        return "missing-electrical",[]
    complete=all(r["complete"] for r in (u,v))
    data = []
    for table in ("axes","electric","extra"):
        for key in sorted(u[table].keys()|v[table].keys()):
            axis=key if table=="extra" else key.split("/")[0]
            if axis not in PROBES:
                continue
            x,y=u[table].get(key),v[table].get(key)
            if table=="electric" and (not all(model in (x or {}) and model in (y or {})
                                               for model in ("panel","coverage"))):
                sign="unavailable"
            else:
                sign=coherent(x,y)
            stats={}
            if sign!="unavailable":
                for model in x:
                    left,right=x[model]["median"],y[model]["median"]
                    if not isfinite(left) or not isfinite(right):
                        raise ValueError("invalid medians")
                    stats[model]=(left,right)
            data.append((axis,sign,stats))
    return ("complete" if complete else "electrical-only"),data


def diagnosis(games,left,right,scope):
    """Each effect is descriptive. Keep methods disaggregated and identical files out."""
    coverage=Counter()
    signs=defaultdict(Counter)
    changes=defaultdict(list)
    for key,by_arm in games.items():
        a,b=by_arm.get(left),by_arm.get(right)
        label,values=compare_fields(a,b,scope)
        coverage[label]+=1
        for axis,direction,observations in values:
            signs[axis][direction]+=1
            for model,pair in observations.items():
                changes[axis,model].append(pair)
    effect=defaultdict(dict)
    for (axis,model),values in changes.items():
        ratios=[100*(x-y)/y for x,y in values if y>0]
        effect[axis][model]=dict(n=len(values),positive_denominator=len(ratios),
            median_delta=median(x-y for x,y in values),
            median_change_pct=median(ratios) if ratios else None)
    return dict(coverage=coverage,probes=signs,effect=effect)


def evaluate(study,blocks,pins,parents=None,*,partial=False):
    grade,waiting=pool(study,blocks,pins,parents,partial=partial)
    arms=EXPERIMENTS[study]
    main=audit(grade,pins,list(arms),single=study=="editor")
    games={(m["board"],m["seed"]):{} for m in main["starts"]}
    gate,observed,keep=defaultdict(Counter),Counter(),Counter()
    for row in grade["records"]:
        if not row["chosen"]:
            continue
        label=row["arm"]
        games[identity(row)][label]=row
        observed[label]+=1
        gate[label].update(status(row))
    if study=="editor":
        for m in games.values():
            for arm in arms[:-1]:
                if m[arm]["artifact_sha"]==m["parent"]["artifact_sha"]:
                    keep[arm]+=1
    flags={k:dict(selected=observed[k],unsubmitted=len(games)-observed[k],holds=gate[k],
                  input_unchanged=keep[k] if study=="editor" else None) for k in arms}
    diagnostics={}
    for l,r in combinations(arms,2):
        diagnostics[l+"-"+r]={s:diagnosis(games,l,r,s)
            for s in ("nominal","paired" if r=="human" else "nominated")}
    return dict(schema="r12.evidence/1",study=study,remaining=sorted(waiting),
        gates=flags,paired=diagnostics,**main,
        interpretation="Denominators include unsubmitted starts. Holds overlap. Human gate counts repeat "
        "one reference per seed. Physical comparisons to humans use their qualified as-saved copper. "
        "Paired diagnostics require both eligible, different files, complete FV and either complete "
        "measurements or only a missing thermal solve. They never feed the frontier. Directions are "
        "by matched probe across all available identical models. Relative summaries include all paired "
        "per-model medians with positive right denominator, including overlaps and repeated starts.")


def cli():
    p=ArgumentParser(description=__doc__)
    p.add_argument("study",choices=EXPERIMENTS)
    p.add_argument("pins",type=Path)
    p.add_argument("destination",type=Path)
    p.add_argument("grades",type=Path,nargs="+")
    p.add_argument("--parents",type=Path)
    p.add_argument("--partial",action="store_true",help="report incomplete editing groups separately")
    a=p.parse_args()
    if a.partial and a.study!="editor":
        p.error("partial only applies to editing experiments")
    files=[a.pins,*a.grades]+([a.parents] if a.parents else [])
    results=evaluate(a.study,[read(g) for g in a.grades],read(a.pins),
                     read(a.parents) if a.parents else None,partial=a.partial)
    results["proof"]=[sha256(f.read_bytes()).hexdigest() for f in files]
    with a.destination.open("x",encoding="utf-8") as stream:
        json.dump(results,stream,sort_keys=True,allow_nan=False,indent=2)
    print(a.study,len(results["remaining"]),"pending",sha256(a.destination.read_bytes()).hexdigest())


if __name__=="__main__":
    cli()
