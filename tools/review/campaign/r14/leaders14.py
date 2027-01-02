# SPDX-License-Identifier: GPL-3.0-or-later
"""Name actual layouts achieving separated minima. Never combine their values.

Include every strictly qualified physical option from both attempts.
One version includes only strict human references. A second displays
how the comparison changes with mechanically feasible, as-saved originals.
This is descriptive. A preferred direction on one axis is not a Pareto
decision. Candidate identity is the independent referee's artifact digest.
"""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path

from compare14 import (SMALL,LARGE,SEEDS,PRIMARY,paired,support,eligible,reference,
                       envelope,direction,required_models,planned,validated,write,check_circuit,common_volumes)

ARMS=[name for pair in PRIMARY.values() for name in pair]+["human"]
AXES={"dc_W","concentration_A_mm2","loop_H","max_drop_V","copper_mutual_H",
      "sense_V","thermal_rise_K","victim_F","world_F","loop_area_mm2","shared_ohm"}


def rank(records,group,key):
    aliases={}
    measures={}
    method=required_models(group,key)
    grids={support(paired(r)) for r in records}
    for r in records:
        h=r["artifact_sha"]
        aliases.setdefault(h,[]).append(r["arm"])
        entry=envelope([r],group,key)
        if h in measures and measures[h]!=entry:
            raise ValueError("same geometry has inconsistent measures")
        measures[h]=entry
    result=dict(physical_options=len(aliases),status="held",leader="",artifact="",
                possible_labels="",representative="",low=None,high=None,
                meshes_mm="",unique_method="",complete=False)
    if len(aliases)<2:
        result["status"]="unopposed" if aliases else "no layout"
        return result
    if (None in grids or len(grids)!=1 or not common_volumes(records,group,key)
            or any(not method<=set(v) for v in measures.values())
            or len({tuple(sorted(v)) for v in measures.values()})!=1):
        return result
    for m in next(iter(measures.values())):
        if len({v[m][-1] for v in measures.values()})!=1:
            return result
    result.update(meshes_mm=" ".join(map(str,next(iter(grids)))),
                  complete=all(paired(r).get("complete",False) for r in records))
    best=[]
    for h,entry in measures.items():
        signs={direction(entry,other) for a,other in measures.items() if h!=a}
        if "higher" not in signs:
            best.append(h)
        if signs=={"lower"}:
            model="peec" if "peec" in entry else "panel" if group=="electric" else "steady"
            methods={a for a,v in PRIMARY.items() if set(v)&set(aliases[h])}
            if "human" in aliases[h]:
                methods.add("human")
            result.update(status="separated",leader=" ".join(aliases[h]),artifact=h,
                          representative=model,low=entry[model][0],high=entry[model][2],
                          unique_method=next(iter(methods)) if len(methods)==1 else "shared")
    if not best or result["artifact"] and best!=[result["artifact"]]:
        raise ValueError("invalid ordering")
    result["possible_labels"]=" / ".join(" ".join(aliases[h]) for h in best)
    if not result["artifact"]:
        result["status"]="unresolved"
    return result


def collect(folder,board):
    report=validated(folder/"judgments.json")
    trial=check_circuit(report,board,ARMS,folder.parent.parent/"runner",folder.parent.parent/"lead")
    declarations=[m for m in sorted(planned(board)) if m[1].partition("/")[0] in AXES]
    for seed in SEEDS:
        options=[trial.get((seed,a)) for a in ARMS]
        for scenario in ("strict","as_saved"):
            actual=[r for r in options if eligible(r) or scenario=="as_saved" and reference(r)]
            for group,key in declarations:
                yield dict(board=board,seed=seed,scope=scenario,axis=key,**rank(actual,group,key))


def main(work,out,partial):
    data=[]
    for b in sorted(SMALL)+sorted(LARGE):
        folder=work/("both-"+b)
        if partial and not (folder/"judgments.json").exists():
            continue
        data.extend(collect(folder,b))
    write(out,data)
    for a in sorted(AXES):
        print(a,dict(Counter(v["unique_method"] or v["status"] for v in data
              if v["scope"]=="strict" and v["axis"].partition("/")[0]==a)))


if __name__=="__main__":
    ap=ArgumentParser()
    ap.add_argument("work",type=Path)
    ap.add_argument("out",type=Path)
    ap.add_argument("--partial",action="store_true")
    main(**vars(ap.parse_args()))
