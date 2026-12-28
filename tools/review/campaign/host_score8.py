# SPDX-License-Identifier: GPL-3.0-or-later
"""Score installed host choices on exactly matched cold copper.

Use native_match8 first in a KiCad Python process. Then run this program
without it, from the private campaign. Neither stage chooses a different
branch using the cold grades.
"""
import argparse
from collections import Counter
from pathlib import Path
from statistics import median

from decision8 import comparison
from fixtures8 import read,save,sha
from finish_score8 import coverage,effects,summarize
from outcomes8 import load,observed,csv_file,score


def evidence(key,name,item,host,special):
    chosen=item["used"]
    actual=host/key/"trials"/name/"board.kicad_pcb"
    if not chosen or chosen["solids"] or chosen["edges"] or not chosen["same_rules"]:
        raise ValueError("unmatched geometry")
    if sha(actual)!=item["original_sha256"]:
        raise ValueError("changed CLI geometry")
    if chosen["source"]=="direct":
        data=load(key,item["branch"])
    elif chosen["source"]=="separate":
        p=special/key/name
        raw=read(p/"stats.json")
        if (raw["input_sha256"]!=sha(actual) or raw["refilled_sha256"]!=sha(p/"board.kicad_pcb")
                or raw["drc_sha256"]!=sha(p/"drc.json") or raw["audit_sha256"]!=sha(p/"audit.json")
                or not raw["clean"] or raw["errors"] or raw["opens"] or raw["contract_issues"]):
            raise ValueError("unmatched recheck")
        data=dict(raw=raw,sample=observed(raw,read(p/"audit.json")))
    else:
        raise ValueError("unknown source")
    if (not data or not data["sample"] or data["raw"]["status"]!="done"
            or data["raw"]["refilled_sha256"]!=chosen["checked_sha256"]):
        raise ValueError("missing or incomplete cold grade "+key+"/"+name)
    return data


def evaluate(host,special,match,out,audit=None):
    receipts=read(match)
    proof=audit or host/"audit.json"
    if receipts["failures"] or receipts["audit"]!=sha(proof):
        raise ValueError("unverified trials or changed host")
    meta=read(proof)
    if set(receipts["records"])!=set(meta["records"]):
        raise ValueError("unmatched host cases")
    pairs=[]
    front={}
    errors=[]
    withheld=[]
    n=0
    for key,record in receipts["records"].items():
        info=meta["records"][key]
        board=info["board"]
        if any(record[k]!=info.get(k) for k in ("selected","alternative","status")):
            raise ValueError("changed host decision")
        if not record["selected"]:
            continue
        path=host/key/"trials"/"comparison.json"
        if sha(path)!=info["files"]["trials/comparison.json"]:
            raise ValueError("inconsistent host portfolio")
        decision=read(path)
        verified={k:evidence(key,k,row,host,special) for k,row in record["rows"].items()}
        if set(verified)!=set(decision["records"]) or decision["recommended"]!=record["selected"]:
            raise ValueError("different retained candidates")
        start=verified["input"]
        front[key]=coverage(verified,decision["frontier"],decision["unresolved"])
        base=decision["records"]["input"]["samples"]
        for k,recheck in verified.items():
            result=decision["records"][k]["samples"]
            if decision["records"][k]["board_sha256"]!=record["rows"][k]["original_sha256"]:
                raise ValueError("unbound board")
            if k in decision["unresolved"]:
                if k in {record["selected"],"input"}:
                    raise ValueError("selection used an unresolved measurement")
                # Keep the independent observations in the frontier above.
                # There is no reliable editor prediction to score here.
                withheld.append(dict(key=key,choice=k,reasons=decision["unresolved"][k]))
                continue
            directions=comparison(base,result)
            cold=score(recheck,start)
            for metric,axis in (("probe_W","probe_W"),("max_drop_V","drop_V")):
                a,b=result[metric][-1],recheck["sample"][axis][-1]
                errors.append(dict(key=key,choice=k,metric=metric,editor=a,reference=b,
                    abs_pct=100*abs(a/b-1) if b else None,editor_direction=directions[metric],
                    cold_direction=cold[axis]))
        other=record["alternative"]
        main=record["selected"]
        n+=1
        for label,k in (("default",main),("alternate",other)):
            if k is None:
                continue
            for name,ref in (("input",start),("human",load(board,"human"))):
                pairs.append(effects(key,"host",label+"-"+name,verified[k],ref))
        if other is not None:
            pairs.append(effects(key,"host","alternate-default",verified[other],verified[main]))
    summary=dict(statuses=dict(Counter(r["status"] for r in receipts["records"].values())),compared=n)
    if withheld:
        summary["withheld_predictions"]=withheld
    for label in sorted({x["comparison"] for x in pairs}):
        summary[label]=summarize([r for r in pairs if r["comparison"]==label])
    for metric in ("probe_W","max_drop_V"):
        data=[r for r in errors if r["metric"]==metric and r["abs_pct"] is not None]
        values=[r["abs_pct"] for r in data]
        summary[metric]=dict(n=len(values),median_abs_pct=median(values),max_abs_pct=max(values),
            transitions=dict(Counter(r["editor_direction"]+" to "+r["cold_direction"] for r in data
                                     if r["choice"]!="input")))
    out.mkdir(parents=True)
    csv_file(out/"directions.csv",errors)
    csv_file(out/"effects.csv",pairs)
    save(out/"front.json",front)
    save(out/"summary.json",summary)
    for name,section in summary.items():
        if name in ("probe_W","max_drop_V","statuses","compared","withheld_predictions"):
            print(name,section)
        else:
            print(name,section["complete"],section["total"],section["both"])


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    for name in ("host","special","match","out"):
        p.add_argument(name,type=Path)
    p.add_argument("--audit",type=Path,help="independent receipt file from regrade8.py")
    evaluate(**vars(p.parse_args()))
