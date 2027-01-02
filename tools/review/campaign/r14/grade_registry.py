# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep scheduled, withheld, failed, held and measured outcomes distinct."""
import argparse
import csv
from pathlib import Path
import gates12
import lock10 as lock

LABELS=("raw","fit","capacity","retry","hybrid","capacity2")
EDIT=("r13-first","r13-forecast","r14-first","r14-forecast","r14-joint","r14-quiet")
BLIND=("astra-origin","astra-plain","model-origin-projected","model-origin-extended",
       "model-plain-projected","model-plain-extended")


def index(root):
    if not (root/"history/native/0000.json").is_file():
        raise ValueError("await native receipts for "+root.name)
    result={}
    for row,r in gates12.frozen(root,root/"audit.json"):
        if row["arm"] in ("human","parent"):
            continue
        key=(row["board"],row["seed"],row["arm"])
        if key in result:
            raise ValueError("duplicate nomination")
        result[key]=(row["files"][lock.PCB],root/r["job"]/"native.json")
    return result


def outcome(group,key,sha,receipts,state):
    board,seed,arm=key
    data=dict(group=group,board=board,seed=seed,arm=arm,sha256=sha,submission=state)
    if not sha:
        if key in receipts:
            raise ValueError("saved board absent from ledger")
        return data
    expected,path=receipts.pop(key)
    if expected!=sha:
        raise ValueError("inconsistent copper hashes")
    native=gates12.readpacket(path)["result"]
    data.update(strict=native["strict"],mechanical=native["geometry"]["feasible_2d"],
                changed_fill=bool(native["changed_fill_mm2"]),issues=";".join(native["issues"]))
    for stage in ("original","refill"):
        data[stage+"_errors"]=sum(native[stage]["errors"].values())
        data[stage+"_opens"]=native[stage]["opens"]
    return data


def primary(root):
    receipts={}
    for done in sorted((root/"batches").glob("*/done")):
        items=index(done.parent/"audit")
        if receipts.keys()&items.keys():
            raise ValueError("reused label")
        receipts.update(items)
    for h in lock.read(root/"plan/humans.json"):
        d=root.parent/"runner"/"runs"/f"{h['board']}-{h['seed']}"
        for arm in LABELS:
            key=(h["board"],h["seed"],arm)
            path=d/arm/"result.json"
            if not path.exists() and (d/(arm+".skip")).exists():
                yield outcome("primary",key,None,receipts,"no drawing")
                continue
            row=lock.read(path)
            pcb=d/arm/"board.kicad_pcb"
            if row["status"]=="failed" and "sha256" not in row:
                state="failed "+str(row.get("failed_stage",""))
                sha=None
            elif not pcb.exists():
                sha=None
                state="not submitted"
            else:
                sha=row["sha256"]
                if sha!=lock.sha(pcb):
                    raise ValueError("changed nomination")
                state="submitted"
            yield outcome("primary",key,sha,receipts,state)
    if receipts:
        raise ValueError("unscheduled primary layout")


def controls(root):
    lead=root.parent/"lead"
    for control in lock.read(lead/"controls.json"):
        name=control["study"]
        case="edit-"+name
        manifest=lead/"queued"/(name+".json")
        items=lock.read(manifest) if manifest.exists() else []
        offers={}
        for r in items:
            if (r["board"],r["seed"],r["parent_arm"],r["parent_sha256"])!=(
                    control["board"],control["seed"],control["arm"],control["sha256"]):
                raise ValueError("different control")
            if r["arm"] in offers:
                raise ValueError("duplicate offer")
            offers[r["arm"]]=r["sha256"]
        receipts=index(root/case) if items else {}
        for arm in EDIT+(BLIND if control["editor"] else ()):
            key=control["board"],control["seed"],arm
            sha=offers.pop(arm,None)
            yield outcome(case,key,sha,receipts,"submitted" if sha else "no submission")
        if receipts or offers:
            raise ValueError("unexpected intervention")


def ablation(root,feedback=False):
    table=root.parent/"lead"/("feedback-cost.csv" if feedback else "ablation-cost.csv")
    with table.open() as f:
        rows=list(csv.DictReader(f))
    controls=("capacity",) if feedback else ("raw","fit","capacity","capacity2")
    extras=("base1","base2","hint1","hint2") if feedback else ("instruct","both","autonomous","alternate")
    enrolled={(h["board"],h["seed"]) for h in lock.read(root/"plan/humans.json")}
    pairs={(r["board"],int(r["seed"])) for r in rows}
    expected={(b,s,a) for b,s in pairs for a in controls+extras}
    if not pairs<=enrolled or (len(pairs)!=16 if feedback else pairs!=enrolled):
        raise ValueError("wrong ablation starts")
    original={(r["board"],r["seed"],r["arm"]):r["sha256"] for r in primary(root)}
    cases={}
    seen=set()
    for r in rows:
        key=r["board"],int(r["seed"]),r["arm"]
        if key in seen:
            raise ValueError("extra ablation attempt")
        seen.add(key)
        if r["arm"] in controls and original[key]!=(r["sha256"] or None):
            raise ValueError("control differs from the primary trial")
        name=("independent-feedback-" if feedback else "independent-")+r["board"]
        if name not in cases:
            cases[name]=index(root/name)
        yield outcome(name,key,r["sha256"],cases[name],
                      "submitted" if r["sha256"] else "no submission")
    if seen!=expected or any(cases.values()):
        raise ValueError("unmatched ablation receipt")


def pose_controls(root,arm):
    base=root.parent/"runner"/"host"
    with (base/(arm+"-cost.csv")).open() as f:
        rows=list(csv.DictReader(f))
    expected={(r["board"],r["seed"],arm) for r in lock.read(root/"plan/humans.json")
              if arm=="host" or r["board"] in ("sockets","rails","register")}
    cases={}
    for r in rows:
        key=r["board"],int(r["seed"]),r["arm"]
        expected.remove(key)
        name="independent-"+arm+"-"+r["board"]
        if name not in cases:
            path=base/(arm+"-"+r["board"]+".json")
            cases[name]=index(root/name) if lock.read(path) else {}
        yield outcome(name,key,r["sha256"],cases[name],
                      "submitted" if r["sha256"] else "no submission")
    if expected or any(cases.values()):
        raise ValueError("incomplete host control ledger")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("work",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("study",choices=["primary","controls","ablation","feedback","host","pour"])
    args=p.parse_args()
    if args.study in ("host","pour"):
        data=list(pose_controls(args.work,args.study))
    else:
        data=list({"primary":primary,"controls":controls,"ablation":ablation,"feedback":lambda r:ablation(r,True)}[args.study](args.work))
    fields=["group","board","seed","arm","sha256","submission","strict","mechanical","changed_fill",
            "original_opens","original_errors","refill_opens","refill_errors","issues"]
    with args.out.open("w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=fields)
        w.writeheader()
        w.writerows(data)
    print(len(data),"scheduled",sum(bool(x["sha256"])for x in data),"bound",
          sum(bool(x.get("strict")) for x in data),"strict")
