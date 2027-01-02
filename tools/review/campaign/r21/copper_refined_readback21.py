# SPDX-License-Identifier: GPL-3.0-or-later
"""Check contact-refinement DC comparisons without a solver or any private data."""
from argparse import ArgumentParser
from collections import Counter
import csv
import math
from pathlib import Path

from copper_roles21 import BOARDS, COMPARISONS, MENU_PAIRS, POOLS, SEEDS
from copper_readback21 import (check_leader, common_witnesses, compare, index,
                               joined, relative_loss, require)
from copper_rail_readback21 import FV, close, table

MODELS=("peec",*FV)


def levels(value):
    q=tuple(sorted(map(float,value.split())))
    require(len(q)==2 and 0<q[0]<q[1] and math.isfinite(q[1]),"need two distinct meshes")
    return q


def sample(row,target,*,contact_only=False):
    require((row["job"],row["saved"],row["physical"],row["eligible"])==
            (target["job"],target["saved"],target["physical"],target["usable"]),
            "changed comparison identity")
    require((row["status"]=="ineligible")==(row["eligible"]!="True"),"wrong eligibility")
    if row["status"]!="complete" and not (contact_only and row["status"]=="missing paired PEEC" and row.get("contact_mm")):
        require(row["status"] in {"ineligible","missing original FV","missing refinement",
                "missing paired PEEC","incomplete refined FV"},"unknown missing-support label")
        return None
    for k in ("primary_receipt","refinement_key","contact_receipt","load_sha256"):
        require(len(row[k])==64,"missing binding")
    require(row["source"]==("as saved" if row["arm"]=="human" else "native"),"wrong contact source")
    if not contact_only:
        hashes=row["peec_receipts"].split()
        require(len(set(hashes))==2 and all(len(p)==64 for p in hashes),"missing paired receipt")
        peec=levels(row["paired_mm"])
    primary,fv=[levels(row[k+"_mm"]) for k in ("primary","contact")]
    phases=tuple(sorted(tuple(map(float,p.split(","))) for p in row["phases"].split()))
    require(len(set(phases))==2 and all(len(p)==2 and all(0<=z<1 for z in p) for p in phases),
            "wrong FV phases")
    require(primary[0]==fv[0]<fv[1]<primary[1],"the original fine mesh must be reused")
    bands=[]
    for name in (FV if contact_only else MODELS):
        lo,hi=[float(row[name+k+"_uW"]) for k in ("_low","_high")]
        require(0<=lo<=hi and math.isfinite(hi) and int(row[name+"_samples"])==(2 if name=="peec" else 4),
                "missing samples or bad refined interval")
        bands.append((lo,hi))
    if contact_only:
        return (fv,phases,row["load_sha256"]),tuple(bands)
    require(row["scope"] in ({"paired"} if row["arm"]=="human" else {"paired","all"}),
            "wrong human comparison scope")
    return (peec,fv,phases,row["load_sha256"],row["scope"]),tuple(bands)


def outcome(members,obs,ids):
    if not members:
        return "empty",[]
    if not joined([obs[n] for n in members]):
        return "missing",[]
    if len({ids[n] for n in members})==1:
        return "unopposed",[]
    names=[n for n in members if compare(obs,ids,[n],[k for k in members if ids[k]!=ids[n]])=="lower"]
    return ("separated",names) if names else ("unresolved",[])


def derive(folder,*,contact_only=False):
    cases={(b,str(s)) for b in BOARDS for s in SEEDS}
    keys={(b,s,arm) for b,s in cases for arm in POOLS["all"]}
    rows=index(table(folder,"refined-loss"),keys,("board","seed","arm"))
    trials=index(table(folder,"trials"),keys,("board","seed","arm"))
    fields={(r["board"],r["seed"],r["before"],r["after"]):r
            for r in table(folder,"fields") if r["axis"]=="dc_W"}
    source={(r["board"],r["seed"],r["left"],r["right"]):r
            for r in table(folder,"menus") if r["axis"]=="dc_W"}
    parents={(r["board"],r["seed"],r["group"]):r
             for r in table(folder,"leaders") if r["axis"]=="dc_W"}
    results=dict(pairs=[],leaders=[],menus=[])
    for board,seed in sorted(cases):
        scope=dict(board=board,seed=seed,model="FV only" if contact_only else "PEEC and FV")
        obs={}
        ids={}
        for name in POOLS["all"]:
            key=board,seed,name
            row=rows[key]
            obs[name]=sample(row,trials[key],contact_only=contact_only)
            if row["eligible"]=="True":
                ids[name]=row["physical"]
        options={g:[n for n in names if n in ids] for g,names in POOLS.items()}
        for old,new in COMPARISONS:
            primary=fields[board,seed,old,new]
            for side,name in (("before",old),("after",new)):
                v=obs[name]
                if v is None or contact_only:
                    continue
                source_mesh=primary[side+"_paired_mm"]
                if source_mesh and v[0][-1]=="paired":
                    require(levels(source_mesh)==v[0][0],"changed field meshes")
                for k,n in zip(("low","high"),v[1][0],strict=True):
                    ref=primary["peec_"+side+"_"+k]
                    if ref and v[0][-1]=="paired":
                        require(close(float(ref),n),"changed PEEC interval")
            sign=compare(obs,ids,[new] if new in ids else [],[old] if old in ids else [])
            bounds=relative_loss(obs[old],obs[new]) if sign not in {"no pair","missing","same"} else ("","")
            results["pairs"].append(dict(**scope,before=old,after=new,
                       before_job=primary["before_job"],after_job=primary["after_job"],
                       primary=primary["independent"],supplemental=sign,
                       dc_change_pct_low=bounds[0],dc_change_pct_high=bounds[1]))
        for group,arms in options.items():
            state,won=outcome(arms,obs,ids)
            distinct=len({ids[n] for n in arms})
            name,mode=(("", "absent") if not arms else
                       (won[0],"leader") if won else
                       (arms[0],"sole option") if distinct==1 else
                       (next((n for n in arms if n.endswith("combined")),arms[0]),"example"))
            summary=dict(**scope,group=group,eligible=len(arms),distinct=distinct,
                         status=state,leaders=" ".join(won),illustration=name,display=mode,
                         primary=parents[board,seed,group]["status"])
            check_leader(summary,arms,obs,ids)
            results["leaders"].append(summary)
        for g,h in MENU_PAIRS:
            left,right=options[g],options[h]
            primary=source[board,seed,g,h]
            vote=compare(obs,ids,left,right)
            same,labels=common_witnesses(obs,ids,left,right)
            results["menus"].append(dict(**scope,left=g,right=h,
                       left_distinct=primary["left_distinct"],right_distinct=primary["right_distinct"],
                       shared=primary["shared"],primary=primary["independent"],supplemental=vote,
                       same_drawing=same,witnesses=" ".join(labels)))
    return results


def crosscheck(folder,path):
    """Compare the separately generated grader export, without relaxing missing rows."""
    expected={}
    for r in table(folder,"refined-loss"):
        if r["status"]=="complete" or (r["status"]=="missing paired PEEC" and r.get("contact_mm")):
            for model in (MODELS if r["status"]=="complete" else FV):
                expected["edit-"+r["board"],r["seed"],r["arm"],model]=r
    found=set()
    with path.open(encoding="utf-8",newline="") as f:
        for entry in csv.DictReader(f):
            key=entry["study"],entry["seed"],entry["arm"],entry["method"]
            if key not in expected or entry["group"]!="axes" or entry["key"]!="dc_W":
                continue
            r=expected[key]
            require(key not in found and entry["scope"]==r["scope"] and entry["job"]==r["job"] and
                    entry["pcb_sha256"]==r["saved"] and entry["contact_sha256"]==r["contact_receipt"]
                    and (r["status"]!="complete" or levels(entry["pitches_mm"])==levels(r["paired_mm"]))
                    and levels(entry["fv_mm"])==levels(r["contact_mm"]),"different graded contact support")
            for k in ("low","high"):
                require(close(1.e6*float(entry[k]),float(r[entry["method"]+"_"+k+"_uW"])),
                        "different signed DC range")
            found.add(key)
    require(found==set(expected),"missing independent contact intervals")
    print(len(found),"method intervals agree with the independent contact export")


def verify(folder,*,contact_only=False):
    out=derive(folder,contact_only=contact_only)
    stage="contact-only" if contact_only else "refined"
    for name,data in out.items():
        public=table(folder,stage+"-"+name)
        require(public==[{k:str(v) if v is not None else "" for k,v in row.items()} for row in data],
                "changed refined "+name)
    counts=Counter(x["supplemental"] for x in out["pairs"] if x["before"]+"local"==x["after"])
    print(stage,"DC",dict(counts),"across all assigned local interventions")


if __name__=="__main__":
    parser=ArgumentParser(description=__doc__)
    parser.add_argument("folder",type=Path)
    parser.add_argument("--contacts",type=Path,help="independent contact-intervals.csv")
    args=parser.parse_args()
    verify(args.folder)
    verify(args.folder,contact_only=True)
    if args.contacts:
        crosscheck(args.folder,args.contacts)
