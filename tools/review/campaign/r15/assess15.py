# SPDX-License-Identifier: GPL-3.0-or-later
"""Apply the prior multi-method rules without treating model aliases as extra draws."""
from argparse import ArgumentParser
from collections import Counter
from itertools import product
from pathlib import Path
import csv

from blind15 import BOARDS, SEEDS, HERE
from compare14 import contrasts, eligible, reference, paired, support
from edits14 import validated, write
from options14 import read, stamp
from saved_verdict14 import direct, fields

METHODS={"Astra":("raw","retry"),"R14":("fit","hybrid"),"R15":("capacity","capacity2")}
GROUPS=dict(METHODS,human=("human",),as_saved=("human",))
RIVALS=("Astra","R14","human","as_saved")


def probes(b,folder=HERE,edition=15):
    source,=read(folder/f"sources{edition}.json")[b]["sources"]
    fixture,=[r for r in read(folder/f"terminals{edition}.json").values() if r["name"]==b]
    axes=["dc_W","max_drop_V","concentration_A_mm2","thermal_rise_K"]
    axes.extend("sense_V/"+k for k in fixture.get("sense",{}))
    for name in fixture["loops"]:
        axes.extend(q+"/"+name for q in ("loop_H","copper_mutual_H","loop_area_mm2","shared_ohm"))
    cap=[f'{k}/{source["net"]}' for k in ("world_F","source_F","to_reference_F","other_F")]
    cap.extend(f'victim_F/{source["net"]}/{v}' for v in source["victims"])
    return [("axes",k) for k in axes]+[("electric",k) for k in cap]


def leader(items,group,key):
    by_hash={}
    for r in items:
        by_hash.setdefault(r["artifact_sha"],[]).append(r)
    if len(by_hash)<2:
        return "unopposed" if items else "empty",[]
    # Every saved alternative and every designated method must be present.
    if any(not fields(x,group,key) for x in items):
        return "missing",[]
    wins=[]
    for h,same in by_hash.items():
        compare={direct(a,b,group,key) for a in same for b in items if b["artifact_sha"]!=h}
        if "missing" in compare:
            return "missing",[]
        if compare=={"lower"}:
            wins.append(same)
    if len(wins)>1:
        raise ValueError("contradictory dominance")
    return ("separated",wins[0]) if wins else ("unresolved",[])


def joint(x,y,keys):
    if not x or not y:
        return "no pair"
    def wins(a,b):
        return [u["arm"] for u in a if all(direct(u,v,g,k)=="lower" for v in b for g,k in keys)]
    z,w=wins(x,y),wins(y,x)
    if z and w:
        raise ValueError("mutually winning drawings")
    return "lower" if z else "higher" if w else "no joint win"


def trial(records,b,s,*,labels=None,current="R15",previous="R14"):
    methods={"Astra":METHODS["Astra"],previous:METHODS["R14"],current:METHODS["R15"]}
    groups=dict(methods,human=("human",),as_saved=("human",))
    catalog={a:[] for a in groups}
    for k,names in groups.items():
        for name in names:
            if (reference if k=="as_saved" else eligible)(records[name]):
                catalog[k].append(records[name])
    measured=[]
    board=dict(board=b,seed=s)
    labels=labels or probes(b)
    for rival in ("Astra",previous,"human","as_saved"):
        for row in contrasts(records,groups,[(current,rival)],board,labels,enforce=True):
            x,y=catalog[current],catalog[rival]
            g,k=row["group"],row["axis"]
            if x and y and not all(fields(v,g,k) for v in x+y):
                row["decision"]="missing"
            row["same_drawing_joint_loss"]=joint(x,y,[("axes","dc_W"),(g,k)])
            measured.append(row)
    chosen=[]
    for scope in ("generated","strict","as_saved"):
        options=[v for k in methods for v in catalog[k]]
        if scope!="generated":
            options+=catalog["human" if scope=="strict" else scope]
        for g,k in labels:
            status,offers=leader(options,g,k)
            selected={r["arm"] for r in offers}
            winners=" ".join(name for name,arms in groups.items() if name!="as_saved" and selected.intersection(arms))
            chosen.append(dict(board,scope=scope,group=g,axis=k,status=status,methods=winners,
                               winners=" ".join(sorted(selected)),drawings=len({v["artifact_sha"] for v in options})))
    return measured,chosen


def submissions(study,seeds=SEEDS):
    # The solver has no drawing to evaluate for a failed author opportunity.
    # Reconcile all missing rows with the independent, complete native ledger.
    records=list(validated(study/"judgments.json")["records"])
    b,={r["board"] for r in records}
    with (study.parent/"primary-gates.csv").open() as f:
        gate=[r for r in csv.DictReader(f) if r["board"]==b]
    required={(s,a) for s in seeds for arms in METHODS.values() for a in arms}
    for g in gate:
        s,a=int(g["seed"]),g["arm"]
        required.remove((s,a))
        matches=[r for r in records if r["seed"]==s and r["arm"]==a]
        if g["submission"]=="not submitted" and not g["sha256"] and not matches:
            case,={r["case"] for r in records if r["seed"]==s}
            records.append(dict(board=b,seed=s,case=case,arm=a,strict=False,file_sha=None))
        elif len(matches)!=1 or matches[0]["file_sha"]!=g["sha256"] or str(matches[0]["strict"])!=g["strict"]:
            raise ValueError("unmatched native gate")
    if required:
        raise ValueError("missing native outcomes")
    return records


def collect(grade,out,partial,*,boards=BOARDS,seeds=SEEDS,folder=HERE,edition=15):
    previous,current=f"R{edition-1}",f"R{edition}"
    measured,chosen,allgates=[],[],[]
    for b in boards:
        p=grade/("both-"+b)/"judgments.json"
        if not p.exists() and partial:
            continue
        cases=submissions(p.parent,seeds)
        if len({r["file_sha"] for r in cases if r["arm"]=="human"})!=1:
            raise ValueError("different references")
        for s in seeds:
            found=[r for r in cases if r["seed"]==s]
            by_arm={r["arm"]:r for r in found}
            if (len(by_arm)!=len(found) or set(by_arm)!={k for arms in GROUPS.values() for k in arms}
                    or any(v["board"]!=b for v in found) or len({v["case"] for v in found})!=1):
                raise ValueError("incomplete study")
            x,y=trial(by_arm,b,s,labels=probes(b,folder,edition),current=current,previous=previous)
            measured.extend(x)
            chosen.extend(y)
            for r in found:
                q=paired(r)
                allgates.append(dict(board=b,seed=s,arm=r["arm"],sha=r["file_sha"],
                                     strict=eligible(r),human_as_saved=reference(r),
                                     mechanical=r.get("mechanical"),complete=q.get("complete",False),
                                     grid=" ".join(map(str,support(q) or ())),referee=stamp(p)))
    if not measured:
        print("No sealed cohorts yet")
        return
    out.mkdir(parents=True)
    for k,v in (("axes",measured),("leaders",chosen),("gates",allgates)):
        write(out/(k+".csv"),v)
    for r in ("Astra",previous,"human","as_saved"):
        for k in ("dc_W","copper_mutual_H","loop_H","thermal_rise_K","victim_F"):
            subset=[q for q in measured if q["right"]==r and q["axis"].partition("/")[0]==k]
            print(r,k,dict(Counter(q["decision"] for q in subset)))
    print("strict",Counter(r["arm"] for r in allgates if r["strict"]))


if __name__=="__main__":
    p=ArgumentParser()
    p.add_argument("grade",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--partial",action="store_true")
    collect(**vars(p.parse_args()))
