# SPDX-License-Identifier: GPL-3.0-or-later
"""Conditional second routing slot. The lock step has no access to field grades."""
from argparse import ArgumentParser
from collections import Counter
from hashlib import sha256
from pathlib import Path
from statistics import median
import json

from outcomes12 import audit, read


STARTS={"reset_literal":("unaided","raw","retry"),"reset_fit":("r12","fit","hybrid")}


def digest(p):
    return sha256(p.read_bytes()).hexdigest()


def eligible(r):
    return bool(r.get("errors")=={} and r.get("opens")==0 and r.get("sha256"))


def choose(origin,first,auto,note):
    _,slot,second=STARTS[origin]
    if eligible(first):
        if note["choice"] not in (None,slot,second):
            raise ValueError("not the recorded nomination")
        return second,note["choice"]
    return "auto","auto" if eligible(auto) else None


def save(p,r):
    with p.open("x",encoding="utf-8") as f:
        json.dump(r,f,allow_nan=False,sort_keys=True)
    print(digest(p))


def lock(root):
    from cost12 import stage,charge
    base=root/"routed12"
    proof=read(base/"sealed.json")
    for name,h in proof.items():
        if digest(base/name)!=h:
            raise ValueError("mutated sealed inputs")
    results=read(base/"runs.json")
    notes=read(base/"selections.json")
    cost=read(root/"cost12.json")
    records={(r["arm"],r["key"]):r for r in cost["trials"]}
    jobs=read(root/"common/inputs.json")
    roles=read(root/"roles/roles.json")
    repeats=Counter(j["board"] for j in jobs.values())
    observations=[]
    if results.keys()!=jobs.keys():
        raise ValueError("missing opportunity")
    for k,b in jobs.items():
        for policy,(control,first,second) in STARTS.items():
            note=notes[k+"-"+control]
            slots=results[k]
            follow,choice=choose(policy,slots[first],slots["auto"],note)
            parent=records[control,k]
            if parent["choice"]!=note["choice"]:
                raise ValueError("unmatched decisions")
            if follow==second:
                fees={i:v for i,v in parent.items() if isinstance(v,(float,int)) and i!="seed"}
            else:
                fees=Counter()
                peaks=[]
                initial=read(root/"common/jobs"/k/"session.json")
                charge(fees,initial,1)
                if control=="r12":
                    # The designer brief was collected up front for both seeds.
                    item=roles[b["board"]]
                    fraction=1/repeats[b["board"]]
                    charge(fees,item,fraction)
                    peaks.append(item["peak_rss_kib"])
                    fees["brief_s"]+=item["task_s"]*fraction
                for trial in (first,follow):
                    # No metric or route feedback sent to the author on this branch.
                    stage(fees,peaks,slots[trial],trial,"automatic")
                fees["serial_s"]=fees["charged_local_s"]+fees["model_s"]+fees["brief_s"]
                fees["workflow_s"]=fees["serial_s"]-fees["instrumentation_s"]
                fees["gross_tokens"]=fees["input_tokens"]+fees["output_tokens"]
                fees["peak_stage_mib"]=max(peaks)/1024
            legal=[s for s in (first,follow) if eligible(slots[s])]
            if choice and choice not in legal:
                raise ValueError("nominated ineligible artwork")
            observations.append(dict(board=b["board"],seed=b["seed"],arm=policy,
                second=follow,replaced=follow=="auto",choice=choice,charges=fees,
                eligible={s:slots[s]["sha256"] for s in legal}))
    return dict(rows=observations,bindings={k:digest(p) for k,p in dict(
        self=Path(__file__),receipts=base/"sealed.json",cost=root/"cost12.json").items()})


def apply(grade,locked):
    # No nominees are changed in the actual experiment. Align the same
    # artifact in the original rescue-free, fixed-support report.
    selected={}
    for q in grade["records"]:
        if q["arm"]=="human":
            continue
        key=q["board"],q["seed"],q["id"]
        old=selected.setdefault(key,q)
        if any(old[t]!=q[t] for t in ("artifact_sha","strict","file_sha","case")):
            raise ValueError("inconsistent examination of shared artwork")
    rows=list(grade["records"])
    for n in locked["rows"]:
        for slot,h in n["eligible"].items():
            source=selected[n["board"],n["seed"],slot]
            if h!=source["file_sha"]:
                raise ValueError("changed proposal")
            rows.append(dict(source,arm=n["arm"],chosen=slot==n["choice"]))
    return dict(grade,records=rows)


def evaluate(grade,pins,locked):
    if locked["bindings"]["self"]!=digest(Path(__file__)):
        raise ValueError("decision implementation changed")
    keys={(b,s,j) for b,f in pins.items() for s in f["seeds"] for j in STARTS}
    if keys!={(r["board"],r["seed"],r["arm"]) for r in locked["rows"]} or len(keys)!=len(locked["rows"]):
        raise ValueError("missing or repeated replay")
    merged=apply(grade,locked)
    r=audit(merged,pins,[*STARTS,"r12","unaided","automatic"])
    for group in r["summaries"].values():
        for pair in group["pairs"].values():
            pair.pop("nominated",None)
        for totals in group["totals"].values():
            totals.pop("supplementary",None)
    r.pop("starts")
    for variant in STARTS:
        changes=[n for n in locked["rows"] if n["arm"]==variant and n["replaced"]]
        items=[n["charges"] for n in locked["rows"] if n["arm"]==variant]
        r[variant]=dict(switched=len(changes),offered=sum(bool(n["choice"]) for n in changes),
            median_workflow_s=median(i["workflow_s"] for i in items),
            peak_stage_mib=max(i["peak_stage_mib"] for i in items),
            totals={k:sum(i.get(k,0) for i in items) for k in ("gross_tokens","input_tokens",
                "cached_input_tokens","output_tokens","reasoning_output_tokens","model_s",
                "model_calls","workflow_s","unreported_tokens","unreported_time","invalid_calls")})
    return r


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="op",required=True)
    branch=sub.add_parser("lock")
    branch.add_argument("root",type=Path)
    branch.add_argument("output",type=Path)
    stats=sub.add_parser("report")
    for name in ("grade","pins","lock","output"):
        stats.add_argument(name,type=Path)
    stats.add_argument("sealed_sha")
    a=p.parse_args()
    if a.op=="lock":
        save(a.output,lock(a.root))
    else:
        if digest(a.lock)!=a.sealed_sha:
            raise ValueError("different policy lock")
        result=evaluate(read(a.grade),read(a.pins),read(a.lock))
        save(a.output,dict(result,bindings=[a.sealed_sha,digest(a.grade),digest(a.pins)]))
