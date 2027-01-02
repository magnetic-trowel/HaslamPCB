# SPDX-License-Identifier: GPL-3.0-or-later
"""Extra geometry contributed by each copper intervention on the same draft.

A copied file is not a separate choice. Count equivalence classes by
canonical saved copper, poses, contacts and project rules. Keep every
failed label charged. Never combine reference grids across drafts.
"""
from argparse import ArgumentParser
from collections import defaultdict,Counter
import csv
from itertools import combinations,product
from math import isfinite
from pathlib import Path

from compare14 import paired,support,contrasts,validated,planned
from edits14 import write

BASE={"R13":("r13-first","r13-forecast"),"R14-loss":("r14-first","r14-forecast"),
      "R14-quiet-joint":("r14-quiet","r14-joint")}
MODELS={"author":("astra-origin","astra-plain"),
        "subsets":("model-origin-projected","model-plain-projected"),
        "extensions":("model-origin-extended","model-plain-extended")}


def parts(rows):
    result={}
    for r in rows:
        if r["arm"] in result:
            raise ValueError("multiple editors assigned to a slot")
        result[r["arm"]]=r
    return result


def grouped(file,fn):
    result=defaultdict(list)
    with file.open(newline="") as f:
        for r in csv.DictReader(f):
            result[fn(r)].append(r)
    return dict(result)


def numbers(item,key=()):
    if isinstance(item,dict):
        for label,q in item.items():
            yield from numbers(q,key+(label,))
    elif type(item) in (int,float):
        if not isfinite(item):
            raise ValueError("nonfinite physical observation")
        yield "/".join(key),item


def deviations(a,b):
    x,y=(dict(numbers(paired(item))) for item in (a,b))
    largest=0.
    sample=None
    for k in sorted(set(x)&set(y)):
        if x[k]!=y[k]:
            delta=abs(x[k]-y[k])/max(abs(x[k]),abs(y[k]))
            if delta>largest:
                largest,sample=delta,k
    return len(set(x)^set(y)),largest,sample


def classify(options,geometry,observations):
    """Every realization of an order must agree, including serialized repeats."""
    keys=sorted({geometry[a] for a in options})
    grids={support(paired(r)) for r in options.values()}
    if (len(keys)<2 or len(grids)!=1 or None in grids or
            any(not paired(r).get("complete") for r in options.values())):
        return None
    cases={}
    for q in observations:
        a,b=q["left_arm"],q["right_arm"]
        if q["scope"]!="paired" or a not in options or b not in options:
            continue
        if a==b or frozenset([a,b]) in cases:
            raise ValueError("duplicate comparison")
        if geometry[a]==geometry[b]:
            if q["outcome"] in ("left-dominates","right-dominates"):
                raise ValueError("contradictory duplicate result")
            continue
        if not q.get("full"):
            return None
        loser={"left-dominates":geometry[b],"right-dominates":geometry[a]}.get(q["outcome"])
        if loser is None and q["outcome"] not in ("tradeoff","unresolved"):
            raise ValueError("unknown full comparison "+str(q["outcome"]))
        cases[frozenset([a,b])]=loser
    eliminated=set()
    for x,y in combinations(keys,2):
        lhs=[a for a in options if geometry[a]==x]
        rhs=[a for a in options if geometry[a]==y]
        decisions={cases[frozenset([a,b])] for a,b in product(lhs,rhs)}
        if len(decisions)!=1:
            return None
        eliminated.update(decisions-{None})
    return set(keys)-eliminated


def analyze(case,slots,files,grade,partial):
    schedule,submitted=parts(slots),parts(files)
    families=dict(BASE)
    if "astra-origin" in schedule:
        families.update(MODELS)
    if set(schedule)!={a for names in families.values() for a in names}:
        raise ValueError("missing scheduled charge")
    parent=submitted["parent"]
    geometry={a:r["geometry"] for a,r in submitted.items()}
    if not all(geometry.values()) or set(submitted)!={"parent"}|{a for a,r in schedule.items() if r["sha256"]}:
        raise ValueError("different set of filed designs")
    for arm,r in schedule.items():
        if ((r["sha256"] and submitted[arm]["sha256"]!=r["sha256"]) or
                (r["board"],r["seed"])!=(parent["board"],parent["seed"])):
            raise ValueError("incompatible gate or parent")
    header=dict(case=case,board=parent["board"],seed=parent["seed"],editor="author" in families)
    report=grade/("edit-"+case)/"judgments.json"
    options={"parent":None,**{a:None for a,v in schedule.items() if v["strict"]=="True"}}
    table=[]
    twins=[]
    front=None
    state="unopposed" if len(options)==1 else "pending"
    if report.exists():
        r=validated(report)
        all_rows=parts(v for v in r["records"] if v["arm"]!="human")
        if set(all_rows)!=set(submitted):
            raise ValueError("wrong reference roster")
        for a,v in all_rows.items():
            if (v["file_sha"]!=submitted[a]["sha256"] or bool(v["strict"])!=(a in options)
                    or (v["board"],str(v["seed"]))!=(parent["board"],parent["seed"])):
                raise ValueError("grade disagrees with filing or native checks")
        options={a:all_rows[a] for a in options}
        for a,b in combinations(sorted(options),2):
            if geometry[a]==geometry[b]:
                missing,change,where=deviations(options[a],options[b])
                twins.append(dict(header,first=a,other=b,unmatched_values=missing,
                                  peak_relative_change=change,field=where))
        if len(options)>1:
            front=classify(options,geometry,r["comparisons"])
            state="held" if front is None else "complete"
        table.extend(contrasts(all_rows,{k:(k,) for k in all_rows},
                               [(a,"parent") for a in options if a!="parent" and
                                geometry[a]!=geometry["parent"]],header,
                               sorted(planned(parent["board"])),enforce=True))
    elif not partial and len(submitted)>1:
        raise ValueError("missing field group "+case)
    original=geometry["parent"]
    sets={family:{geometry[a] for a in names if a in options}-{original}
          for family,names in families.items()}
    sets["R14"]=sets["R14-loss"]|sets["R14-quiet-joint"]
    marginal=[]
    for family,geometries in sets.items():
        names=(families["R14-loss"]+families["R14-quiet-joint"] if family=="R14" else families[family])
        other={geometry[a] for a in options if a not in names}
        single=geometries-other
        marginal.append(dict(header,family=family,scheduled=len(names),
                        submitted=sum(a in submitted for a in names),valid=sum(a in options for a in names),
                        distinct_changes=len(geometries),exclusive_changes=len(single),
                        status=state,all_options=len({geometry[a] for a in options}),
                        front_size=len(front) if front is not None else None,
                        on_front=len(front&geometries) if front is not None else None,
                        exclusive_on_front=len(front&single) if front is not None else None,
                        parent_survived=original in front if front is not None else None))
    return marginal,table,twins


def main(gates,trials,grade,out,partial):
    roles=grouped(gates,lambda r:r["group"].removeprefix("edit-"))
    records=grouped(trials,lambda r:r["case"])
    if set(records)!=set(roles):
        raise ValueError("incomplete controls")
    data,signs,replicates=[],[],[]
    for case in sorted(roles):
        m,s,d=analyze(case,roles[case],records[case],grade,partial)
        data+=m
        signs+=s
        replicates+=d
    out.mkdir(exist_ok=False)
    for filename,rows in [("marginal",data),("directions",signs),("repeats",replicates)]:
        if rows:
            write(out/(filename+".csv"),rows)
    for arm in [*BASE,"R14",*MODELS]:
        rows=[r for r in data if r["family"]==arm]
        print(arm,dict(Counter(r["status"] for r in rows)),
              *(sum(r[k] or 0 for r in rows) for k in
                ("scheduled","valid","distinct_changes","exclusive_changes","on_front","exclusive_on_front")))


if __name__=="__main__":
    p=ArgumentParser()
    for field in ("gates","trials","grade","out"):
        p.add_argument(field,type=Path)
    p.add_argument("--partial",action="store_true")
    main(**vars(p.parse_args()))
