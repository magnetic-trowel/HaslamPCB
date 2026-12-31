# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent readback for matched, identically saved route comparisons.

The original public gate is immutable. An electrostatic sign failure never
gets credit for a complete prediction, a win or a Pareto decision. Inspect
its remaining paired observations separately to locate forecast failures.
"""
from argparse import ArgumentParser
from collections import Counter
import csv
from hashlib import sha256
import json
from math import isfinite
from pathlib import Path
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"r13"))
from audit13 import COLUMNS, direction


def read(path):
    return json.loads(path.read_bytes())


def axes(local, sources):
    order=local["order"]
    for name,seq in local["measurements"].items():
        head,sep,suffix=name.partition("/")
        if head in COLUMNS:
            label,model,scale=COLUMNS[head]
            yield name,dict(zip(order,seq,strict=True)),"axes",label+sep+suffix,model,scale
    fields=local.get("charge",{})
    for request in sources["sources"]:
        net=request["net"]
        table=fields.get("sources",{}).get(net,{}).get("axes",{})
        for axis,ref in [("source_pF","source_F/"+net),("world_pF","world_F/"+net),
                         *(("victim_pF/"+v,"victim_F/"+net+"/"+v) for v in request.get("victims",[]))]:
            measured=dict(zip(fields.get("order",[]),table[axis],strict=True)) if axis in table else {}
            yield ref,measured,"electric",ref,"panel",1e12


def _direction(a,b):
    if not all(len(x)==2 and all(isfinite(z) for z in x) and x[0]<=x[1] for x in (a,b)):
        raise ValueError("not a finite interval")
    return direction(a,b)


def inspect(local,grade,sources):
    if local["status"] not in ("screen_only","held") or bool(local["holds"])!=(local["status"]=="held"):
        raise ValueError("inconsistent public gate")
    order=local["order"]
    if len(set(order))!=len(order) or set(order)!=set(local["board_sha256"]):
        raise ValueError("incomplete comparison")
    control=local["baseline"]
    refs={}
    for label,file in local["board_sha256"].items():
        row,=[v for v in grade["records"] if v["arm"]==label and v["file_sha"]==file and v["strict"]]
        refs[label]=row
    cohort={(r["board"],r["seed"]) for r in refs.values()}
    if len(cohort)!=1 or control not in refs:
        raise ValueError("different board, starting case or parent")
    board,seed=next(iter(cohort))
    held=set(local["holds"])
    paired={k:v["measurements"].get("paired",{}) for k,v in refs.items()}
    from compare14 import support
    grids={support(x) for x in paired.values()}
    supported=len(grids)==1 and None not in grids
    seen=set()
    for axis,measured,section,key,method,factor in axes(local,sources):
        for k in order:
            if k==control:
                continue
            token=(axis,refs[k]["artifact_sha"])
            kind=("unchanged" if token[1]==refs[control]["artifact_sha"] else
                  "repeat" if token in seen else "distinct")
            seen.add(token)
            item=dict(board=board,seed=seed,candidate=k,sha256=refs[k]["file_sha"],
                      kind=kind,artifact=token[1],
                      axis=axis,method=method,screen=local["status"],
                      complete=all(paired[e].get("complete",False) for e in (control,k)),
                      local="",reference="",decision="missing",midpoint_error_pct="")
            values=[measured.get(name) for name in (k,control)]
            if not (held-{"charge"}) and all(values):
                item["local"]=_direction(*values)
            spans=[paired[name].get(section,{}).get(key,{}).get(method) for name in (k,control)]
            if supported and all(v and v["count"]>=2 for v in spans):
                reference=[[v["low"]*factor,v["high"]*factor] for v in spans]
                item["reference"]=_direction(*reference)
                if item["local"]:
                    ref=spans[0]["median"]*factor
                    if ref:
                        item["midpoint_error_pct"]=100*abs(sum(values[0])/2-ref)/abs(ref)
                    item["decision"]=("reference_overlap" if item["reference"]=="overlap" else
                                      "local_overlap" if item["local"]=="overlap" else
                                      "agree" if item["local"]==item["reference"] else "reverse")
            item["diagnostic"]=item["decision"]
            if held:
                item["decision"]="held"
            elif not item["complete"]:
                item["decision"]="incomplete"
            elif kind!="distinct":
                item["decision"]=kind
            yield item


def study(directory,grade):
    local=read(directory/"screen.json")
    portfolio=read(directory/"bound.json")
    for name,path in portfolio["boards"].items():
        p=Path(path)
        if sha256((directory/p).read_bytes()).hexdigest()!=local["board_sha256"].get(name):
            raise ValueError("changed route")
    return list(inspect(local,read(grade/"judgments.json"),read(directory/"charge.json")))


if __name__=="__main__":
    ap=ArgumentParser()
    for key in ("portable","reference","output"):
        ap.add_argument(key,type=Path)
    args=ap.parse_args()
    table=study(args.portable,args.reference)
    if not table:
        raise ValueError("no matched records")
    with args.output.open("x",newline="") as f:
        writer=csv.DictWriter(f,list(table[0]),lineterminator="\n")
        writer.writeheader()
        writer.writerows(table)
    print(table[0]["board"],table[0]["screen"],Counter(t["decision"] for t in table))
