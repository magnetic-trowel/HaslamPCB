# SPDX-License-Identifier: GPL-3.0-or-later
"""Post-lock Pareto sensitivity on identical eligible sets, preserving inconclusive pairs."""
from argparse import ArgumentParser
from collections import defaultdict,Counter
from hashlib import sha256
from itertools import combinations
from pathlib import Path
import csv
import json
from math import isfinite

from effects12 import packet
from evidence12 import EXPERIMENTS,identity,pool
from outcomes12 import ELECTRIC,PRIMARY,coherent,disposition,in_scope,outcome,read,relation


STRESS=("copper/maximum_A_mm2","copper/via_peak_A_mm2")


def eligible(row,scope):
    if row["arm"]=="human" or not in_scope(row,scope):
        return False
    s=row["measurements"][scope]
    tests={k:v for k,v in s["electric"].items() if k.split("/",1)[0] in ELECTRIC}
    if (s["electric_gaps"] or not set(ELECTRIC)<={k.split("/",1)[0] for k in tests}
            or not set(PRIMARY)<={k.split("/",1)[0] for k in s["axes"]}
            or any(set(samples)!={"coverage","panel"} for samples in tests.values())
            or not set(STRESS)<=s["extra"].keys()):
        return False
    for values in (*s["axes"].values(),*tests.values(),*(s["extra"][k] for k in STRESS)):
        if not values:
            return False
        for sample in values.values():
            seq=[sample[k] for k in ("low","median","high")]
            if not all(isfinite(t) for t in seq) or not 0<=seq[0]<=seq[1]<=seq[2]:
                raise ValueError("broken matched magnitude interval")
    return True


def sensitivity(rows,scope):
    """Condition on the same artifacts for all objective sets. Never fill missing heat."""
    choices={}
    for r in rows:
        if r["arm"]=="human":
            continue
        alias=choices.setdefault(r["artifact_sha"],r)
        if (r["strict"]!=alias["strict"] or r["case"]!=alias["case"] or
                r["measurements"].get(scope)!=alias["measurements"].get(scope)):
            raise ValueError("one artifact has different observations")
    usable={k:r for k,r in choices.items() if eligible(r,scope)}
    front={name:set(usable) for name in ("primary","electric","stress")}
    tallies={name:Counter() for name in front}
    for i,j in combinations(sorted(usable),2):
        a,b=usable[i],usable[j]
        base,data,pickup=outcome(a,b,scope)
        charge={k:v for k,v in pickup.items() if k.split("/",1)[0] in ELECTRIC}
        local={k:coherent(a["measurements"][scope]["extra"][k],b["measurements"][scope]["extra"][k])
               for k in STRESS}
        verdicts=dict(primary=base,electric=relation(data|charge),stress=relation(data|charge|local))
        for name,result in verdicts.items():
            if result in ("missing","held","same-artifact","no-pair"):
                raise ValueError("mismatched comparison support")
            if result=="left-dominates":
                front[name].discard(j)
            if result=="right-dominates":
                front[name].discard(i)
            key="dominance" if result.endswith("-dominates") else result
            tallies[name][key]+=1
    if disposition(list(usable.values()),scope)[0]!=front["primary"]:
        raise ValueError("inconsistent primary frontier")
    return set(usable),front,tallies


def points(rows):
    return {x["artifact_sha"] for x in rows}


def witnesses(rows,comparable,scope):
    """An axis winner must separate across every matched model against every peer."""
    if len(comparable)<2:
        return {}
    by={}
    for row in rows:
        key=row["artifact_sha"]
        if key not in comparable:
            continue
        m=row["measurements"][scope]
        by[key]={**m["axes"],**{k:v for k,v in m["electric"].items() if k.split("/")[0] in ELECTRIC},
                 **{k:m["extra"][k] for k in STRESS}}
    if len({frozenset(k) for k in by.values()})!=1:
        raise ValueError("different axes in same study")
    result={}
    for name in next(iter(by.values())):
        one=[k for k,p in by.items() if all(k==j or coherent(p[name],q[name])=="lower"
                                          for j,q in by.items())]
        if len(one)>1:
            raise ValueError("ambiguous best")
        if one:
            result[name]=one[0]
    return result


def accounting(rows,arms,scope,notes=None):
    comparable,fronts,relations=sensitivity(rows,scope)
    pool_size=len(comparable)
    indicators={}
    best=witnesses(rows,comparable,scope)
    winners={}
    for arm in arms:
        mine=[r for r in rows if r["arm"]==arm]
        designs=points(mine)
        choice=points([r for r in mine if r["chosen"]])
        if len(choice)>1:
            raise ValueError("ambiguous nominee")
        options=None
        if notes is not None and arm!="unaided":
            lead,seed=identity(rows[0])
            entry=notes[lead+"-"+str(seed)+"-"+arm]
            ids={z["id"]:z for z in mine}
            if (len(ids)!=len(mine) or len(ids)!=entry["eligible"] or
                    {z["id"] for z in mine if z["chosen"]}!=({entry["choice"]} if entry["choice"] else set())):
                raise ValueError("menu mismatch")
            options=points([ids[k] for k in entry["frontier"]])
        witnesses_by_axis=defaultdict(Counter)
        for name,point in best.items():
            axis=name if name in STRESS else name.split("/")[0]
            measures=witnesses_by_axis[axis]
            measures.update(tests=1,generated=point in designs,chosen=point in choice)
            if options is not None:
                measures.update(shortlisted=point in options)
        winners[arm]=witnesses_by_axis
        for name,front in fronts.items():
            # A solitary observation supplies no comparative ranking.
            if pool_size<2:
                continue
            indicators[arm,name]=dict(pooled_points=len(front),reached_points=len(designs&front),
                   picked=bool(choice&front),picked_dominated=bool((choice&comparable)-front),
                   presented=(len(options&front) if options is not None else None),
                   complete_choices=len(designs&comparable),
                   multiple_comparable=len(designs&comparable)>=2,
                   missing_decision=not (choice&comparable))
    return dict(usable=pool_size,winners=winners,strict=len(points([r for r in rows if r["strict"]])),
                front={k:len(v) for k,v in fronts.items()},relations=relations),indicators


def compile_study(study,table,choices=None):
    arms=[k for k in EXPERIMENTS[study] if k!="human"]
    games=defaultdict(list)
    for r in table["records"]:
        panel=games[identity(r)]
        if r["arm"]!="human":
            panel.append(r)
    details=[]
    for level in ("nominal","all"):
        for (board,seed),panel in sorted(games.items()):
            row,arms_data=accounting(panel,arms,level,choices if panel else None)
            details.append(dict(board=board,seed=seed,support=level,**row,
                      arms={n:{a:v for (a,k),v in arms_data.items() if k==n} for n in row["front"]}))
    return details


def write_best(rows,study,writer):
    writer.writerow(("study","grid","arm","axis","strict_minima","generated","chosen","shortlisted"))
    totals=defaultdict(Counter)
    for case in rows:
        for arm,axes in case["winners"].items():
            for name,values in axes.items():
                totals[case["support"],arm,name].update(values)
    for (level,arm,axis),v in sorted(totals.items()):
        writer.writerow([study,level,arm,axis,v["tests"],v["generated"],v["chosen"],v.get("shortlisted","")])


def write_tables(rows,study,writer):
    for scope in ("nominal","all"):
        active=[r for r in rows if r["support"]==scope]
        paired=[r for r in active if r["usable"]>1]
        circuits=len({r["board"] for r in paired})
        for name in ("primary","electric","stress"):
            t=Counter()
            for r in paired:
                t.update(r["relations"][name])
            if sum(t.values())!=sum(r["usable"]*(r["usable"]-1)//2 for r in paired):
                raise ValueError("pair accounting mismatch")
            for a in EXPERIMENTS[study]:
                if a=="human":
                    continue
                by=[r["arms"][name][a] for r in paired]
                def total(k):
                    return sum(v[k] for v in by)
                counts=[total(k) for k in ("pooled_points","reached_points","picked","picked_dominated",
                                          "missing_decision","multiple_comparable")]
                if sum(counts[2:5])!=len(paired):
                    raise ValueError("choice accounting mismatch")
                writer.writerow([study,scope,name,a,len(active),len(paired),circuits,
                         sum(r["usable"] for r in paired),*counts,
                         total("presented") if by and by[0]["presented"] is not None else "",
                         *[t[k] for k in ("dominance","tradeoff","unresolved","equal")]])


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    p.add_argument("study",choices=EXPERIMENTS)
    for k in ("pins","dest"):
        p.add_argument(k,type=Path)
    p.add_argument("grades",type=Path,nargs="+")
    p.add_argument("--parents",type=Path)
    p.add_argument("--choices",type=Path)
    a=p.parse_args()
    if (a.study=="placement")!=bool(a.choices):
        raise ValueError("placement requires original choices")
    table,missing=pool(a.study,list(map(packet,a.grades)),read(a.pins),read(a.parents) if a.parents else None)
    result=compile_study(a.study,table,read(a.choices) if a.choices else None)
    if missing:
        raise ValueError("incomplete panel")
    with a.dest.with_suffix(".csv").open("x",encoding="utf8",newline="") as f:
        writer=csv.writer(f,lineterminator="\n")
        writer.writerow(("study","grid","axes","arm","starts_with_records","comparable_starts","circuits",
              "comparable_artifacts","survivors","generated_survivors","selected_survivor",
              "selected_dominated","no_qualified_choice","arm_has_multiple","shortlisted_survivors",
              "dominance_pairs","tradeoff_pairs","overlap_pairs","equal_pairs"))
        write_tables(result,a.study,writer)
    with a.dest.with_suffix(".leaders.csv").open("x",encoding="utf8",newline="") as stream:
        write_best(result,a.study,csv.writer(stream,lineterminator="\n"))
    sources=[path for path in (a.pins,*a.grades,a.parents,a.choices) if path]
    with a.dest.with_suffix(".json").open("x",encoding="utf8") as out:
        json.dump(dict(study=a.study,starts=result,inputs=[sha256(v.read_bytes()).hexdigest()
              for v in sources]),out,sort_keys=True,indent=1,allow_nan=False)
        out.write("\n")
