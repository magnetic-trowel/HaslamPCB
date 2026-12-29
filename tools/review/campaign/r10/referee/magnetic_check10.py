# SPDX-License-Identifier: GPL-3.0-or-later
"""Conductor-only transfer and closure sensitivity against sealed independent fields.

Exclude no eligible layout based on its prediction. Count overlapping or
reversed-polarity predictions and references separately. Repeated policy
labels for a single project and excitation do not create new observations.
"""
from argparse import ArgumentParser
from collections import Counter,defaultdict
from itertools import combinations
import math
from pathlib import Path
from statistics import median

import lock10 as lock
import run10

TERMS=("mutual_nH","copper_partial_nH")


def reference(root,*,include_empty=False):
    run10.independent()
    manifest=lock.read(root/"manifest.json")
    if lock.digest(manifest["rows"])!=manifest["manifest_sha256"]:
        raise ValueError("changed cohort")
    requests,values={},{}
    groups=defaultdict(set)
    codes={s:run10.fingerprint(s) for s in ("native","field")}
    clean=set()
    for rec in manifest["rows"]:
        key=rec["job"]
        if lock.digest(rec["lock"])!=key:
            raise ValueError("unbound job")
        if key not in clean:
            path=root/key
            native=run10.read_cached(path,codes["native"],key,"native")
            if not native["strict"]:
                continue
            clean.add(key)
            field=run10.read_cached(path,codes["field"],key,"field")
            if not field or len({g["pitch_mm"] for g in field["grids"]})<2:
                raise ValueError("missing independent field support")
            loops={n:s for n,s in field["inputs"]["loops"].items() if "receiver" in s}
            if not loops:
                continue
            board,_,_=run10.native_sources(path,native)
            requests[key]=dict(path=str(board),sha256=native["saved_sha256"],loops=loops)
            if include_empty:
                # native_sources just checked the sealed refill, project, rules
                # and independent editor snapshot. Never infer a zero from a
                # missing polygon in the lightweight reader or a DRC status.
                editor=lock.read(path/"native"/"islands.json")[1]
                empty=[dict(id=z["uuid"],net=z["net"],layer=z["layer"])
                       for z in editor["zones"] if z["polygons_nm"]==[]]
                if empty:
                    requests[key]["native_empty"]=empty
            for n in loops:
                values[key,n]=[1.e9*g["terminal"]["loops"][n]["coupling"]["copper_mutual_H"]
                               for g in field["grids"]]
        if key in requests:
            groups[rec["board"],rec["case"],rec["seed"]].add(key)
    return dict(manifest=manifest["manifest_sha256"],qualified=len(clean),requests=requests),values,groups


def direction(x,y):
    if min(map(abs,x))>max(map(abs,y)):
        return "higher"
    if max(map(abs,x))<min(map(abs,y)):
        return "lower"
    return "overlap"


def sign(x):
    return 1 if min(x)>0 else -1 if max(x)<0 else 0


def samples(row,term):
    fine=row.get("refinement",{})
    pair=(row,fine)
    if any("error" in s or term not in s for s in pair):
        return None
    estimates=[s[term] for s in pair]
    envelope=[v for s in pair for v in s.get("kernel_intervals",{}).get(term,[s[term]])]
    if not all(math.isfinite(x) for x in estimates+envelope):
        raise ValueError("invalid screen")
    limited=bool(fine.get("same_node_counts") or fine.get("unrefined_legs") or row.get("unverified_links"))
    return estimates,envelope,limited


def summarize(term,rows,values,groups):
    observed={}
    counts=Counter()
    err=[]
    for (key,n),truth in values.items():
        info=samples(rows[key]["rows"][n],term)
        if not info:
            counts["unsupported"]+=1
            continue
        estimate,envelope,limited=info
        x,y=median(estimate),median(truth)
        err.append((abs(x-y),abs(abs(x)-abs(y)),abs(y)))
        product=sign(envelope)*sign(truth)
        counts["opposite_sign" if product<0 else "same_sign" if product>0 else "uncertain_sign"]+=1
        if limited:
            counts["unrefined_or_unverified"]+=1
        observed[key,n]=(envelope,limited)
    pairs=Counter()
    seen=set()
    for group,keys in groups.items():
        for a,b in combinations(sorted(keys),2):
            for n in rows[a]["rows"]:
                if (a,b,n) in seen:
                    continue
                seen.add((a,b,n))
                x,y=values[a,n],values[b,n]
                ref=direction(x,y)
                if not sign(x) or sign(x)!=sign(y):
                    pairs["reference_sign_change_or_uncertain"]+=1
                    continue
                if (a,n) not in observed or (b,n) not in observed:
                    pairs["unsupported"]+=1
                    continue
                (s,p),(t,q)=observed[a,n],observed[b,n]
                if p or q:
                    pairs["unrefined_or_unverified"]+=1
                    continue
                if not sign(s) or sign(s)!=sign(t):
                    pairs["prediction_sign_change_or_uncertain"]+=1
                    continue
                d=direction(s,t)
                if ref=="overlap":
                    pairs["reference_overlap" if d=="overlap" else "overconfident"]+=1
                else:
                    pairs["correct" if d==ref else "held" if d=="overlap" else "reversed"]+=1
    return dict(predicted=len(err),diagnostics=dict(counts),pairs=dict(pairs),
                median_absolute_signed_error_pH=median(x*1000 for x,_,_ in err) if err else None,
                median_absolute_magnitude_error_pH=median(x*1000 for _,x,_ in err) if err else None,
                magnitude_L1_relative=math.fsum(x for _,x,_ in err)/math.fsum(x for _,_,x in err)
                if any(x for _,_,x in err) else None)


def grade(data,values,groups,out,expected):
    rows={}
    tag=None
    for key,spec in data["requests"].items():
        row=lock.read(out/(key+".json"))
        if (row.pop("sha256")!=lock.digest(row) or row["job"]!=key or row["tag"]["plan"]!=expected
                or row["rows"].keys()!=spec["loops"].keys() or tag and row["tag"]!=tag):
            raise ValueError("different screen or fixture")
        tag=row["tag"]
        rows[key]=row
    return dict(manifest=data["manifest"],qualified=data["qualified"],cases=len(groups),
                layouts=len(rows),measurements=len(values),tag=tag,
                worker_analysis_s=math.fsum(r["analysis_s"] for r in rows.values()),
                worker_load_s=math.fsum(r["load_s"] for r in rows.values()),
                maximum_worker_rss_KiB=max((r["rss_KiB"] for r in rows.values()),default=None),
                methods={term:summarize(term,rows,values,groups) for term in TERMS})


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("plan",type=Path)
    p.add_argument("--expected")
    p.add_argument("--include-empty",action="store_true")
    p.add_argument("--screen",type=Path)
    p.add_argument("--out",type=Path)
    a=p.parse_args()
    data,values,groups=reference(a.root,include_empty=a.include_empty)
    if a.expected and a.screen and a.out:
        if lock.sha(a.plan)!=a.expected or lock.read(a.plan)!=data:
            raise ValueError("different geometry")
        report=grade(data,values,groups,a.screen,a.expected)
        lock.write(a.out,report)
        print(report["measurements"],report["methods"])
    elif a.plan.exists() or a.expected or a.screen or a.out:
        p.error("supply the locked plan, hash, screen and output, or a new plan path")
    else:
        lock.write(a.plan,data)
        print("requested",len(data["requests"]),"of",data["qualified"],lock.sha(a.plan))
