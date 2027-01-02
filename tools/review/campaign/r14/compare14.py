# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched summaries, keeping the grades and each physical alternative separate.

A per-axis best interval is a retrospective limit on what that method
produced. It does not describe one PCB achieving every best measurement.
Never replace the independent Pareto decision with this calculation.
"""
from argparse import ArgumentParser
from collections import Counter
from math import isfinite
from pathlib import Path

from registered14 import submitted
from options14 import ARMS, SEEDS, read, stamp
from edits14 import summary, write, validated

HUMAN = "human"
SMALL = {"sockets","lights","scan","gain"}
LARGE = {"register","rails","clip","chime"}
PRIMARY = {"Astra":("raw","retry"),"R13":("fit","hybrid"),"R14":("capacity","capacity2")}
MORE = ("instruct","both","autonomous","alternate","raw","fit","capacity","capacity2")
PHYSICAL = ("axes","electric")


def paired(r):
    return r.get("measurements",{}).get("paired",{})


def eligible(r):
    return bool(r and r.get("strict"))


def reference(r):
    return bool(r and r["arm"]==HUMAN and r.get("submitted_clean") and r.get("mechanical"))


def status(r, allow_reference):
    return eligible(r) or allow_reference and reference(r)


def support(q):
    grid=tuple(sorted(q.get("probe_mm") or []))
    if len(set(grid))<2 or not all(isfinite(v) and v>0 for v in grid):
        return None
    return grid


def envelope(rows,group,key):
    """Resolve each method with its own units, meshes and contact support."""
    if not rows:
        return {}
    candidates=[paired(r).get(group,{}).get(key,{}) for r in rows]
    names=set(candidates[0])
    if not names or any(set(c)!=names for c in candidates):
        return {}
    result={}
    for name in sorted(names):
        options=[c[name] for c in candidates]
        counts={v["count"] for v in options}
        if min(counts)<2 or len(counts)>1:
            return {}
        for v in options:
            if (not all(isfinite(v[f]) for f in ("low","median","high"))
                    or not v["low"]<=v["median"]<=v["high"]):
                raise ValueError("invalid interval")
        result[name]=[min(v[f] for v in options) for f in ("low","median","high")]+[min(counts)]
    return result


def direction(a,b):
    if not a or set(a)!=set(b):
        return "missing"
    votes=set()
    for key in a:
        lo,_,hi,num=a[key]
        x,_,y,n=b[key]
        if num!=n:
            return "missing"
        votes.add("lower" if hi<x else "higher" if lo>y else "overlap")
    return next(iter(votes)) if len(votes)==1 else "mixed"


def planned(board):
    """Every declared probe contributes a row even on a total numerical hold."""
    folder=Path(__file__).resolve().parent
    config,=[v for v in read(folder/"terminals14.json").values() if v["name"]==board]
    sources=read(folder/"sources14.json")[board]["sources"]
    keys={"dc_W","max_drop_V","concentration_A_mm2","thermal_rise_K"}
    keys.update("sense_V/"+v for v in config["sense"])
    for loop in config["loops"]:
        keys.update(label+"/"+loop for label in
                    ("loop_H","loop_area_mm2","copper_mutual_H","shared_ohm"))
    fields={("axes",k) for k in keys}
    for row in sources:
        net=row["net"]
        fields.update(("electric",name+"/"+net) for name in
                      ("other_F","source_F","to_reference_F","victims_F","world_F"))
        fields.update(("electric","victim_F/"+net+"/"+v) for v in row["victims"])
    return fields


def required_models(section,axis):
    if section=="electric":
        return {"panel"}
    if axis=="thermal_rise_K":
        return {"steady"}
    if axis.partition("/")[0] in ("dc_W","max_drop_V","sense_V"):
        return {"peec","wall","land","overlay_land","overlay_wall"}
    return {"peec"}


def common_volumes(records,group,key):
    """Paired PEEC pitches alone do not imply matched electrode grids."""
    if "wall" not in required_models(group,key):
        return True
    meshes={tuple(sorted(v.get("fv_mm") or [])) for v in records}
    return len(meshes)==1 and support(dict(probe_mm=next(iter(meshes)))) is not None


def contrasts(records, groups, comparisons, case, fields, enforce=False):
    for left,right in comparisons:
        x=[records[k] for k in groups[left] if eligible(records[k])]
        y=[records[k] for k in groups[right] if status(records[k],right=="as_saved")]
        common=dict(case,left=left,right=right,n_left=len(x),n_right=len(y))
        # Empty portfolios, unmeasured members or different support must
        # never win on an available subset of their opportunities.
        grids={support(paired(r)) for r in x+y}
        comparable=bool(x and y) and len(grids)==1 and None not in grids
        same=comparable and {r["artifact_sha"] for r in x}=={r["artifact_sha"] for r in y}
        complete=comparable and all(paired(r).get("complete") for r in x+y)
        for group,key in fields:
            a,b=[envelope(r,group,key) if comparable else {} for r in (x,y)]
            vote=direction(a,b)
            if enforce and (not required_models(group,key)<=set(a) or not required_models(group,key)<=set(b)
                            or not common_volumes(x+y,group,key)):
                vote="missing"
            if not x or not y:
                vote="no pair"
            elif same and vote!="missing":
                if a!=b:
                    raise ValueError("inconsistent readings of the same copper")
                vote="same"
            kind="peec" if "peec" in a else "panel" if group=="electric" else "steady"
            def one(side):
                return side.get(kind,[None,None,None])[:3]
            l,m,h=one(a)
            i,j,k=one(b)
            yield dict(common,group=group,axis=key,decision=vote,fully_measured=complete,
                       methods=" ".join(a) if a.keys()==b.keys() else "",
                       shown=kind,left_low=l,left_mid=m,left_high=h,right_low=i,right_mid=j,right_high=k)


def definitions(phase):
    if phase=="independent":
        groups={k:(k,) for k in MORE}
        groups.update(revise=("capacity","capacity2"),second_option=("capacity","alternate"))
        compare=[("instruct","raw"),("both","instruct"),("both","capacity"),
                 ("capacity","autonomous"),("capacity2","alternate"),("revise","second_option")]
    else:
        groups={k:(v if phase=="both" else (v[int(phase=="second")],)) for k,v in PRIMARY.items()}
        groups.update(human=(HUMAN,),as_saved=(HUMAN,))
        compare=[("R14","Astra"),("R14","R13"),("R13","Astra")]
        compare+=[(a,b) for a in PRIMARY for b in ("human","as_saved")]
    return groups,compare

def check_circuit(d,board,expected,runner,work):
    indexed={}
    for r in d["records"]:
        a,s=r["arm"],r["seed"]
        if (r["board"]!=board or a not in expected or s not in SEEDS or (s,a) in indexed):
            raise ValueError("wrong, extra or duplicate trial")
        indexed[s,a]=r
    if len({indexed[s,HUMAN]["artifact_sha"] for s in SEEDS})!=1:
        raise ValueError("different human references")
    for s in SEEDS:
        for a in expected:
            if a==HUMAN:
                continue
            root=runner if a in ARMS else work/"supp"
            f=root/"runs"/f"{board}-{s}"/a
            pcb=f/"board.kicad_pcb"
            r=indexed.get((s,a))
            if (not (f/"result.json").is_file() and not f.with_suffix(".skip").is_file()
                    or submitted(f)!=(r is not None) or r and stamp(pcb)!=r["file_sha"]):
                raise ValueError(f"missing or stale trial {board} {s} {a}")
    return indexed


def collect(root,board,phase,totals):
    d=validated(root/"judgments.json")
    groups,compare=definitions(phase)
    arms=sorted({arm for g in groups.values() for arm in g}|{HUMAN})
    data=check_circuit(d,board,arms,root.parent.parent/"runner",root.parent.parent/"lead")
    fields=planned(board)
    unknown={(g,k) for r in data.values() for g in PHYSICAL for k in paired(r).get(g,{})}-fields
    if unknown:
        raise ValueError(f"unregistered probe {unknown}")
    for s in SEEDS:
        r={k:data.get((s,k)) for k in arms}
        case=dict(phase=phase,board=board,scale="simple" if board in SMALL else "complex",seed=s)
        front=d["pareto"][f"{board}-{s}/paired"]
        for a in arms:
            v=r[a] or {}
            q=paired(v)
            eligible_front=v.get("strict") and q.get("complete")
            artifact=v.get("artifact_sha")
            p="held"
            if a==HUMAN:
                p="reference"
            elif eligible_front:
                if artifact in front["surviving"]:
                    p="survives"
                elif artifact in front["dominated"]:
                    p="dominated"
                else:
                    p="unclassified"
            totals["trials"].append(dict(case,arm=a,artifact_sha=artifact,pcb_sha=v.get("file_sha"),
                  submitted=bool(v),submitted_clean=v.get("submitted_clean"),mechanical=v.get("mechanical"),
                  strict=eligible(v),refilled_different=v.get("changed_fill"),front=p,
                  support_mm=" ".join(map(str,q.get("probe_mm") or [])),
                  **summary(v)))
        for name,members in groups.items():
            valid=[r[a] for a in members if status(r[a],name=="as_saved")]
            totals["success"].append(dict(case,method=name,slots=len(members),
                     submitted=sum(bool(r[a]) for a in members),valid=len(valid),any_pass=bool(valid),
                     distinct=len({x["artifact_sha"] for x in valid}),
                     any_supported=any(paired(x).get("complete") for x in valid),
                     all_supported=bool(valid) and all(paired(x).get("complete") for x in valid)))
        totals["axes"].extend(contrasts(r,groups,compare,case,sorted(fields),enforce=True))
        for c in d["comparisons"]:
            if c["scope"]!="paired" or c["seed"]!=s:
                continue
            totals["pairs"].append(dict(case,left=c["left_arm"],right=c["right_arm"],
                      same=c.get("same"),full=c.get("full"),human_as_saved=c.get("human_diag"),
                      outcome=c.get("outcome")))


def main(grade,out,phases,partial):
    dest={k:[] for k in ("trials","success","axes","pairs")}
    for phase in phases:
        for b in sorted(SMALL|LARGE):
            p=grade/(phase+"-"+b)
            if not (p/"judgments.json").is_file() and partial:
                continue
            collect(p,b,phase,dest)
    out.mkdir(parents=True,exist_ok=True)
    for name,rows in dest.items():
        if not rows and partial:
            continue
        write(out/(name+".csv"),rows)
    for phase in phases:
        s=[x for x in dest["success"] if x["phase"]==phase]
        print(phase,len(s),"opportunities",dict(Counter(x["method"] for x in s if x["any_pass"])))
        for a,b in definitions(phase)[1]:
            if a!="R14" and phase!="independent":
                continue
            c=Counter(x["decision"] for x in dest["axes"] if x["phase"]==phase and
                      x["left"]==a and x["right"]==b and x["axis"]=="dc_W")
            print("dc",a,b,dict(c))


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("grade",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("phases",nargs="+",choices=["first","second","both","independent"])
    p.add_argument("--partial",action="store_true")
    main(**vars(p.parse_args()))
