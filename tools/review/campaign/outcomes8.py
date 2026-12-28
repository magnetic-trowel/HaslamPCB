# SPDX-License-Identifier: GPL-3.0-or-later
"""Score already-frozen editing decisions. This code never proposes an edit."""
import argparse
from collections import Counter, defaultdict
import csv
from functools import lru_cache
import json
import math
from pathlib import Path
import random
from statistics import mean, median

from fixtures8 import read, save, sha
import cold8

MODEL=("ordinary","rule","rails","traces","experiments","flux","tested")
PHYSICAL=("probe_W","drop_V","area_mm2","overlap_mm2","plate_pF","max_L_loop_nH",
          "worst_loss.copper","worst_loss.copper_ac","worst_loss.loop_ac","worst_loss.swnode","worst_pickup.peak",
          "worst_overshoot.peak","worst_temp.junction")


def csv_file(path,rows):
    cols=list(dict.fromkeys(k for row in rows for k in row))
    with path.open("w",newline="",encoding="utf-8") as f:
        writer=csv.DictWriter(f,fieldnames=cols)
        writer.writeheader()
        writer.writerows(rows)


def sense(a,b):
    if not a or not b:
        return "unavailable"
    return cold8._compare(a,b)


def observed(r, audit):
    """Never interpret a failed solve, nominal grid or missing observer as zero."""
    out={}
    if cold8.pair(r,r).get("unavailable"):
        return out
    dc=[r["dc"][str(h)] for h in cold8.DC]
    out["probe_W"]=[g["sum_probe_loss_W"] for g in dc]
    out["drop_V"]=[max(n["drop_V"] for n in g["nets"].values()) for g in dc]
    for net in r["distinct_mesh"]:
        for k in ("loss_W","drop_V"):
            out[k+"/"+net]=[g["nets"][net][k] for g in dc]
    exposed=audit.get("switch",{}).get("compact",{})
    for m in ("area_mm2","plate_pF","overlap_mm2"):
        if exposed and all(cold8._finite(v[m]) for v in exposed.values()):
            out[m]=[math.fsum(v[m] for v in exposed.values())]
    if r["status"]!="done":
        return out
    fields=cold8.field_status(r["excitation"])
    if not fields["excitation_sha256"]:
        return out
    spectra=[r["excitation"][str(h)] for h in cold8.FIELD]
    if fields["distinct_loop_mesh"]:
        out["max_L_loop_nH"]=[max(c["L_loop_nH"] for c in ev["cells"]) for ev in spectra]
    for k in PHYSICAL:
        if k.startswith("worst_"):
            readings=[cold8.observe(x,k[6:]) for x in spectra]
            if all(readings) and readings[0][0]==readings[1][0]:
                out[k]=[v[1] for v in readings]
    return out


def score(a,b):
    if not (a and b):
        return {}
    aa,bb=a["raw"],b["raw"]
    result=cold8.pair(aa,bb)
    if result.get("unavailable"):
        return {}
    for k in ("area_mm2","overlap_mm2","plate_pF"):
        result[k]=sense(a["sample"].get(k),b["sample"].get(k))
    def envelope(d):
        terms=[v for k,v in d["sample"].items() if k.startswith("loss_W/")]
        return [math.fsum(op(v) for v in terms) for op in (min,max)] if terms else None
    result["envelope_W"]=sense(envelope(a),envelope(b))
    # Include the switching-loop term when frozen excitation and observer
    # identities match at both meshes. Do not treat inductor ripple as this term.
    if aa["status"]==bb["status"]=="done" and not result.get("field_unavailable"):
        key="loss.loop_ac"
        readings=[cold8.observe(r["excitation"][str(h)],key) for r in (aa,bb) for h in cold8.FIELD]
        if all(readings) and all(r[0]==readings[0][0] for r in readings):
            result["worst_"+key]=sense([v[1] for v in readings[:2]],[v[1] for v in readings[2:]])
    return result


@lru_cache(maxsize=None)
def load(key,arm):
    p=Path("checks")/key/arm
    if not (p/"stats.json").exists():
        if (p/"failed.json").exists():
            return dict(raw={},sample={},failure="editor")
        return None
    raw=read(p/"stats.json")
    if raw.get("status") not in ("done","dc"):
        return None
    if raw.get("error"):
        raise ValueError(f"failed verification in {p}")
    if arm=="human":
        parent=Path("data")/key/"human.kicad_pcb"
    elif arm=="start":
        parent=Path("starts")/key/"board.kicad_pcb"
    else:
        parent=Path("live")/key/arm/"board.kicad_pcb"
    for path,expected in ((p/"board.kicad_pcb",raw["refilled_sha256"]),
                          (p/"drc.json",raw["drc_sha256"]),(parent,raw["input_sha256"])):
        if sha(path)!=expected:
            raise ValueError(f"changed revision {path}")
    def sidecars(board):
        return {ext:sha(board.with_suffix(ext)) for ext in (".kicad_pro",".kicad_dru")
                if board.with_suffix(ext).exists()}
    if (sidecars(p/"board.kicad_pcb")!=raw["project_sha256"]
            or sidecars(parent)!={s:h for s,h in raw["input_files"].items() if s!=".kicad_pcb"}):
        raise ValueError(f"changed settings or new sidecar for {p}")
    if raw.get("parent_files") and raw["parent_files"][".kicad_pcb"]!=sha(Path("starts")/key/"board.kicad_pcb"):
        raise ValueError("was checked against a different draft")
    if raw.get("parent_files") and sidecars(Path("starts")/key/"board.kicad_pcb")!={
            s:h for s,h in raw["parent_files"].items() if s!=".kicad_pcb"}:
        raise ValueError(f"changed parent sidecar {p}")
    if sha(p/"audit.json")!=raw["audit_sha256"]:
        raise ValueError(f"changed audit record {p}")
    audit=read(p/"audit.json")
    samples=observed(raw,audit)
    if raw["clean"] and (raw["errors"] or raw["opens"] or raw["contract_issues"]):
        raise ValueError(f"inconsistent eligibility {p}")
    failure="rejected" if not raw["clean"] else "mesh" if not samples else ""
    return dict(raw=raw,sample=samples,failure=failure)


def gain(a,b):
    return 100*(1-a["sample"]["probe_W"][-1]/b["sample"]["probe_W"][-1])


def row(key,arm,branch,*,record,primary,extra=None):
    """On failure the realized score retains the original board. Never select from the hidden scores."""
    s=load(key,"start")
    h=load(record["board"],"human")
    choice=load(key,branch) if branch!="invalid" else dict(raw={},sample={},failure="invalid")
    if choice is None or not s or not primary or h is None:
        return None
    if s["failure"]:
        raise ValueError("ineligible baseline")
    if not choice["failure"] and not score(choice,s):
        raise ValueError(f"{key}/{branch}: incompatible verifier or circuit")
    actual=s if choice["failure"] else choice
    ordinary=s if primary["failure"] else primary
    raw=choice["raw"]
    r=dict(key=key,board=record["board"],seed=record["seed"],group=record["group"],
           arm=arm,branch=branch,feasible=bool(raw.get("clean")),eligible=not choice["failure"],
           failure=choice["failure"],opens=raw.get("opens"),native_errors=raw.get("errors"),
           contract_issues=len(raw.get("contract_issues",[])),seconds_verify=raw.get("elapsed"),
           checked_field=bool(raw.get("excitation") and raw.get("status")=="done"),
           saved_pct=gain(actual,s),ordinary_pct=gain(actual,ordinary),
           realized_branch="start" if choice["failure"] else branch)
    r.update(kept_input=r["realized_branch"]=="start",complete=all(
        not item["raw"] or item["raw"]["status"]=="done" for item in (choice,s,h,primary)))
    if extra:
        r.update(extra)
    if not choice["failure"]:
        r["eligible_saved_pct"]=gain(choice,s)
    for name in PHYSICAL:
        values=actual["sample"].get(name)
        if values:
            r[name]=values[-1]
            if len(values)>1:
                r[name+"_coarse"]=values[0]
    for label,ref in (("base",s),("ordinary",ordinary),("human",h)):
        observed=score(actual,ref)
        if observed:
            r[label+"_gain_pct"]=gain(actual,ref)
        if observed.get("per_net"):
            differences=[m for net in observed["per_net"].values() for m in net.values()]
            r[label+"_worse_net"]=int("higher" in differences)
            r[label+"_better_net"]=int("lower" in differences)
        for name in (*PHYSICAL,"envelope_W"):
            r[label+"_"+name]=observed.get(name,"unavailable")
    return r


def interval(pairs,samples=5000):
    """Equal family weights. Resample families including all their seeds."""
    groups=defaultdict(list)
    for key,x in pairs:
        if x is not None:
            groups[key].append(x)
    if not groups:
        return None
    v=[mean(xs) for xs in groups.values()]
    rng=random.Random(80613)
    boot=sorted(mean(rng.choices(v,k=len(v))) for _ in range(samples))
    return dict(boards=len(v),mean=mean(v),low=boot[int(samples*.025)],high=boot[int(samples*.975)])


def summarize(rows):
    if not rows:
        return {}
    result=dict(n=len(rows),eligible=sum(r["eligible"] for r in rows),feasible=sum(r["feasible"] for r in rows),
                complete=sum(r["complete"] for r in rows),kept_input=sum(r["kept_input"] for r in rows),
                failed=dict(Counter(r["failure"] for r in rows if r["failure"])),
                median_saved_pct=median(r["saved_pct"] for r in rows),mean_saved_pct=mean(r["saved_pct"] for r in rows))
    for k in ("eligible_saved_pct","ordinary_pct","seconds_verify","model_s","editor_s","review_s",
              "tokens","attempts","submitted","editor_failures","cached_input_tokens","uncached_tokens"):
        xs=[r[k] for r in rows if r.get(k) is not None]
        if xs:
            result["median_"+k]=median(xs)
            result["sum_"+k]=sum(xs)
    for name in ("base","ordinary","human"):
        for k in (*PHYSICAL,"envelope_W"):
            field=name+"_"+k
            result[field]=dict(Counter(r[field] for r in rows))
        result[name+"_worse_net"]=sum(r.get(name+"_worse_net",0) for r in rows)
    return result


def collect(arms,*,partial=False,policies_path=None):
    starts=read(Path("starts.json"))
    delegated=read(Path("delegation.json")) if Path("delegation.json").exists() else {}
    picked=read(Path("selections.json")) if Path("selections.json").exists() else {}
    policies=read(Path("policies.json")) if Path("policies.json").exists() else {}
    if policies_path is not None:
        policies=read(policies_path)
        if set(policies)!={k for k,v in starts.items() if v.get("source")}:
            raise ValueError("policy file describes a different set of starts")
    records=[]
    for key,spec in starts.items():
        if not spec.get("source"):
            continue
        primary=load(key,"ordinary") if spec["group"]!="external" else load(key,"start")
        for arm in arms:
            alias=delegated.get(key+"-"+arm) or picked.get(key,{}).get(arm) or policies.get(key,{}).get(arm)
            if policies_path is not None and arm in policies[key]:
                alias=policies[key][arm]
            branch=alias["branch"] if alias else arm
            raw_model=None
            if arm in ("fit","fit-flux","fit-tested"):
                dispatch=Path("starts")/key/"fitted"/"dispatch.json"
                if not dispatch.exists() and partial:
                    continue
                data=read(dispatch)[arm]
                branch,raw_model=data["branch"],data["source"]
            if arm in ("paired","balanced","reinforced","default"):
                dispatch=Path("starts")/key/"combined"/"dispatch.json"
                if not dispatch.exists() and partial:
                    continue
                branch=read(dispatch)[arm]["branch"]
            if arm.startswith("v2"):
                dispatch=Path("starts")/key/"corrected"/"dispatch.json"
                if dispatch.exists():
                    branch=read(dispatch)[arm[2:]]["branch"]
            d=Path("live")/key/branch
            outcome=read(d/"outcome.json") if (d/"outcome.json").exists() else {}
            cost=alias.get("cost",{}) if alias else outcome.get("cost",{})
            if raw_model:
                cost=read(d.parent/raw_model/"outcome.json")["cost"]
            if arm.startswith("guard-"):
                cost=read(d.parent/arm[6:]/"outcome.json")["cost"]
            extra={k:cost.get(k) for k in ("input_tokens","output_tokens","cached_input_tokens","model_s")}
            tested=alias.get("attempts") if alias else None
            requested=tested if tested is not None else ([branch] if outcome else [])
            receipts=[read(d.parent/k/"outcome.json") for k in requested]
            extra.update(editor_s=cost.get("editor_s",outcome.get("editor_s")),review_s=cost.get("review_s"),
                         apply_s=outcome.get("apply_s"),issued=int(bool(outcome.get("action"))),
                         attempts=len(requested),submitted=sum(bool(x.get("action")) for x in receipts),
                         editor_failures=sum(not x.get("clear") for x in receipts))
            if alias and "unavailable" in alias:
                extra.update(no_proposal=len(alias["unavailable"]),model_calls=len(alias["models"]))
            if cost.get("input_tokens") is not None:
                extra["tokens"]=cost["input_tokens"]+cost["output_tokens"]
                extra["uncached_tokens"]=extra["tokens"]-cost.get("cached_input_tokens",0)
            entry=row(key,arm,branch,record=spec,primary=primary,extra=extra)
            if entry and (partial or entry["complete"]):
                records.append(entry)
            elif not partial:
                raise ValueError(f"incomplete {key}/{arm}/{branch}")
    return records


def run():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--arms",nargs="+",required=True)
    p.add_argument("--output",type=Path,required=True)
    p.add_argument("--partial",action="store_true")
    p.add_argument("--policies",type=Path,help="frozen replacement choices on the same candidate set")
    args=p.parse_args()
    records=collect(args.arms,partial=args.partial,policies_path=args.policies)
    args.output.mkdir(parents=True,exist_ok=True)
    csv_file(args.output/"outcomes.csv",records)
    baseline={r["key"]:r["saved_pct"] for r in records if r["arm"]=="ordinary"}
    result={}
    for name in args.arms:
        group=[r for r in records if r["arm"]==name]
        result[name]=d=summarize(group)
        if not group:
            continue
        keep=[r for r in group if r["group"]!="development"]
        d["held"]=summarize(keep)
        for source,sub in ((group,d),(keep,d["held"])):
            if baseline:
                sub["paired_vs_ordinary_pp"]=interval([(r["board"],r["saved_pct"]-baseline[r["key"]])
                                                        for r in source if r["key"] in baseline])
        print(name,d["n"],d["eligible"],round(d["median_saved_pct"],2),round(d["mean_saved_pct"],2),
              d["base_probe_W"],d["ordinary_probe_W"],d["human_probe_W"])
    save(args.output/"outcomes.json",result)


if __name__=="__main__":
    run()
