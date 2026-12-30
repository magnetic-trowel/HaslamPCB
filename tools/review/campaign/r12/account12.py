# SPDX-License-Identifier: GPL-3.0-or-later
"""Audit native denominators and model costs separately from solver judgments.

The output has only board codes, numeric counters, decisions and digests.
Attach no author identities, CAD, prompts, absolute paths or design files.
"""
from argparse import ArgumentParser
from collections import Counter, defaultdict
from hashlib import sha256
from math import isfinite
from pathlib import Path
from statistics import median
import json

from outcomes12 import boardsign,read


def sha(p):
    return sha256(p.read_bytes()).hexdigest()


def load_native(folder, row):
    obj=read(folder/row["job"]/"native.json")
    digest=obj.pop("sha256")
    if (obj["job"]!=row["job"] or
            sha256(json.dumps(obj,sort_keys=True,separators=(",",":")).encode()).hexdigest()!=digest):
        raise ValueError("receipt mismatch")
    v=obj["result"]
    orig,refill=v["original"],v["saved"]
    flags=dict(entered=True,
               submitted_open=bool(orig["opens"]),submitted_error=bool(orig["errors"]),
               physical_hold=not v["geometry"]["feasible_2d"],
               refill_open=bool(refill["opens"]),refill_error=bool(refill["errors"]),
               fill_changed=bool(v["changed_fill_mm2"]),issue=bool(v["issues"]))
    if v["strict"] and (not v["submitted_clean"] or any(x for k,x in flags.items() if k!="entered")):
        raise ValueError("inconsistent gate")
    return dict(board=row["board"],seed=row["seed"],arm=row["arm"],slot=row["id"],
                chosen=row["chosen"],sha=row["lock"]["files"][".kicad_pcb"],submitted=v["submitted_clean"],
                strict=v["strict"],**flags),digest


def matched(rows, trials, arm, peer):
    """Aggregate signs within board before testing across boards."""
    def index(key):
        return {(r["board"],r["seed"]) for r in rows if r["chosen"] and r["strict"] and r["arm"]==key}
    a,b=index(arm),index(peer)
    if not (a|b)<=trials:
        raise ValueError("unfrozen sample")
    scores=Counter()
    for case in trials:
        scores[case[0]]+=int(case in a)-int(case in b)
    return dict(left_only=sorted(a-b),right_only=sorted(b-a),both=len(a&b),neither=len(trials-a-b),
                circuit_sign=boardsign(scores.values()))


def totals(rows):
    return {k:sum(int(r[k]) for r in rows) for k in ("entered","submitted","strict","submitted_open",
            "submitted_error","physical_hold","refill_open","refill_error","fill_changed","issue")}


def group(rows,trials,arms,peer,free):
    if any((r["board"],r["seed"]) not in trials or r["arm"] not in arms for r in rows):
        raise ValueError("unknown arm or circuit")
    details={}
    for arm in arms:
        menu=[r for r in rows if r["arm"]==arm]
        selected=[r for r in menu if r["chosen"]]
        if len({(v["board"],v["seed"]) for v in selected})!=len(selected):
            raise ValueError("multiple decisions")
        samples={}
        for label,lo,hi in (("overall",0,10**9),("small",0,14),("medium",15,25),("large",26,10**9)):
            eligible=lambda x:lo<=free[x]<=hi
            tests={t for t in trials if eligible(t[0])}
            any_ok={(r["board"],r["seed"]) for r in menu if eligible(r["board"]) and r["strict"]}
            stats=totals([r for r in selected if eligible(r["board"])])
            samples[label]=dict(scheduled=len(tests),any_strict=len(any_ok),**stats)
        details[arm]=dict(menu=totals(menu),selected=samples)
        if arm!=peer:
            details[arm]["against_"+peer]=matched(rows,trials,arm,peer)
    return details


def charged(t):
    """Use gross tokens, count cache hits only once and never add internal reasoning twice."""
    result={}
    for k in ("input_tokens","cached_input_tokens","output_tokens","reasoning_output_tokens"):
        if not isfinite(t[k]) or t[k]<0 or int(t[k])!=t[k]:
            raise ValueError("bad usage")
        result[k]=int(t[k])
    if (result["input_tokens"]<result["cached_input_tokens"] or
            result["output_tokens"]<result["reasoning_output_tokens"]):
        raise ValueError("invalid token decomposition")
    gross=result["input_tokens"]+result["output_tokens"]
    if any(k in t and t[k]!=gross for k in ("gross_tokens","total_tokens")):
        raise ValueError("inconsistent receipt")
    return dict(result,gross=gross,model_s=round(t["model_s"] if "model_s" in t else t["wall_s"],3))


def costs(fit,direct,edit,closure,items):
    raw=[fit["unique_calls"],direct["physical"],closure["unique_sessions"]]
    unique={a:dict(charged(t),sessions=int(t[k])) for a,t,k in zip(
        ("placement","direct","editor"),raw,("model_calls","sessions","count"),strict=True)}
    rows={}
    for a,t in fit["totals"].items():
        rows["placement/"+a]=dict(charged(t),peak_MiB=t["peak_stage_mib"],serial_s=t["workflow_s"],
                median_s=t["median_s"],unreported_tokens=t["unreported_tokens"],
                unreported_time=t["unreported_time"],invalid_calls=t["invalid_calls"])
    for a,table in direct["arms"].items():
        t={k:v["sum"] for k,v in table.items()}
        rows["direct/"+a]=dict(charged(t),peak_MiB=table["peak_stage_MiB"]["max"],
                serial_s=round(t["serial_s"],3),median_s=round(table["serial_s"]["median"],3))
    for a,t in edit["accounts"].items():
        seconds=[v["model"]["wall_s"]+v["proposals"]["wall_s"]+v["validation"]["wall_s"]
                 for v in items if v["arm"]==a]
        if abs(sum(seconds)-t["wall_s"]-t["proposals_wall_s"]-t["validation_wall_s"])>1.e-6:
            raise ValueError("different edit charges")
        rows["editor/"+a]=dict(charged(t),peak_MiB=None,serial_s=round(sum(seconds),3),
                               median_s=round(median(seconds),3))
    return dict(unique=unique,summed={k:round(sum(r[k] for r in unique.values()),3)
                                    for k in unique["placement"]},arms=rows)


def audit(lead,pen,e,ref):
    draft=lead/"routed12"
    ledger=e/"abcdef-final"
    paths=dict(placement=lead/"cost12.json",direct=pen/"fees.json",editor=e/"abcdef-charges.json",
               closure=ledger/"closure.json",cases=ledger/"costs.json",lock=draft/"sealed.json",
               drawings=pen/"attempts.json",shared=ledger/"digests.json")
    for name,h in read(paths["lock"]).items():
        if sha(draft/name)!=h:
            raise ValueError("changed candidate file")
    for name,h in read(paths["shared"]).items():
        if sha(ledger/(name+".json"))!=h:
            raise ValueError("changed editor file")
    bound={k:sha(f) for k,f in paths.items()}
    fees=costs(*(read(paths[k]) for k in ("placement","direct","editor","closure","cases")))
    jobs={}
    def panel(name):
        f=ref/name/"manifest.json"
        bound[name]=sha(f)
        lines=[]
        for row in read(f)["rows"]:
            meta,digest=load_native(ref/name,row)
            if digest!=jobs.setdefault(row["job"],digest):
                raise ValueError("job with different native results")
            lines.append(meta)
        return lines

    records=dict(placement=panel("routed"),direct=panel("drawings"),
                 editor=[r for label in "abcdef" for r in panel("edit"+label)])
    stages=panel("routeall")
    names=dict(placement=("unaided","seat","rerank","r11","r12","automatic","human"),
               direct=("native","hybrid","hybridblind","hybrid1","literal1","human"),
               editor=("control","guided","hybrid","deterministic"))
    summaries={}
    parents=read(draft/"parents.json")
    for study,arms in names.items():
        pins=read(lead/("direct/fixtures" if study=="direct" else "selection")/"pins.json")
        trials=({(name,v["seed"]) for name,v in parents.items()} if study=="editor" else
                {(name,i) for name,v in pins.items() for i in v["seeds"]})
        summaries[study]=group(records[study],trials,arms,arms[0],{k:v["movable"] for k,v in pins.items()})
    scheduled=read(draft/"runs.json")
    checks={(r["board"],r["seed"],r["slot"]):r for r in stages}
    if len(checks)!=len(stages):
        raise ValueError("multiple outputs")
    statuses,details=defaultdict(Counter),defaultdict(list)
    for name,row in scheduled.items():
        name,seed=name.rsplit("-",1)
        for slot,v in row.items():
            label=v["status"]
            if v.get("failure"):
                label+="/"+v["failed_stage"]+"/"+v["failure"]
            statuses[slot][label]+=1
            r=checks.pop((name,int(seed),slot),None)
            if (r and r["sha"])!=v.get("sha256"):
                raise ValueError("missing or stale attempt")
            if r:
                details[slot].append(r)
    if checks:
        raise ValueError("unscheduled trial")
    drawing={}
    for arm in ("native","hybrid"):
        trials=[r for r in read(paths["drawings"]) if r["arm"]==arm]
        outputs=[r for r in records["direct"] if r["arm"]==arm]
        if Counter(r["pcb_sha256"] for r in trials if r["compiled"])!=Counter(r["sha"] for r in outputs):
            raise ValueError("lost direct output")
        drawing[arm]=dict(attempts=Counter(t["state"] for t in trials),**totals(outputs))
    payload=dict(version=1,bindings=bound,native_receipts=sha256(
        json.dumps(jobs,sort_keys=True).encode()).hexdigest(),jobs=len(jobs),costs=fees,
        slots={key:dict(gates=totals(details[key]),status=counts) for key,counts in statuses.items()},
        placement_attempts=totals(stages),direct_attempts=drawing,groups=summaries,
        policies={k:[{i:t for i,t in r.items() if i!="sha"} for r in vals if r["chosen"]]
                  for k,vals in records.items()})
    return payload


if __name__=="__main__":
    p=ArgumentParser(description=__doc__)
    for k in ("lead","pen","editor","referee","output"):
        p.add_argument(k,type=Path)
    args=p.parse_args()
    summary=audit(args.lead,args.pen,args.editor,args.referee)
    with args.output.open("x",encoding="utf-8") as sink:
        json.dump(summary,sink,allow_nan=False,indent=2,sort_keys=True)
        sink.write("\n")
    print(sha(args.output),summary["costs"]["summed"])
