# SPDX-License-Identifier: GPL-3.0-or-later
"""Per-attempt model and local cost accounting. Independent grading is additional."""
from argparse import ArgumentParser
from collections import Counter
from pathlib import Path
from statistics import median

from decide12 import PAIRS
from experiment9 import read,save,sha

CALLS = {"unaided":["common","retry"],"rerank":["common","retry"],
         "r11":["common","coach"],"r12":["common","coach"],"automatic":[],"seat":["common"]}
USAGE = ("input_tokens","cached_input_tokens","output_tokens","reasoning_output_tokens")


def charge(budget,record,share):
    budget["model_calls"] += share
    if record.get("duration") is None:
        budget["unreported_time"] += share
    else:
        budget["model_s"] += record["duration"]*share
    data = record.get("usage")
    if not data or any(k not in data for k in ("input_tokens","output_tokens")):
        budget["unreported_tokens"] += share
    for k in USAGE:
        if data and data.get(k) is not None:
            budget[k] += data[k]*share
    if record.get("failed") or record.get("failure") or record.get("invalid_response"):
        budget["invalid_calls"] += share


def stage(budget,peaks,r,slot,arm):
    # Includes canonical execution costs even for a reused trial. Record
    # duplicated work so actual worker seconds can be reconciled separately.
    peaks.append(r.get("peak_stage_rss_KiB",0))
    budget["charged_local_s"] += r.get("total_s",0)
    budget["shared_s"] += r.get("shared_s",0)
    stages = r.get("stages",{})
    budget["native_route_s"] += stages.get("route",{}).get("wall_s",0)
    budget["placement_s"] += sum(stages.get(k,{}).get("wall_s",0) for k in ("layout","stage","native"))
    grading = stages.get("measure",{}).get("wall_s",0)
    # Only the first assisted route screen enters the next layout prompt.
    # All final selections have their own separately charged comparison.
    if arm not in ("r11","r12") or slot!="fit":
        budget["instrumentation_s"] += grading


def audit(root,spool):
    jobs = read(root/"common/inputs.json")
    votes = read(root/"routed12/selections.json")
    records = read(root/"routed12/runs.json")
    roles = read(root/"roles/roles.json")
    repeats = Counter(j["board"] for j in jobs.values())
    seen = {}
    rows = []
    for key,job in jobs.items():
        for arm,slots in PAIRS.items():
            pick = votes[key+"-"+arm]
            budget,peaks = Counter(),[pick.get("comparison_peak_kib",0)]
            budget["comparison_s"] += pick.get("comparison_s",0)
            for slot in slots:
                r = records[key][slot]
                p = root/"runs"/key/slot
                if sha(p/"result.json" if (p/"result.json").exists() else p.with_suffix(".skip"))!=r["receipt"]:
                    raise ValueError("changed slot")
                stage(budget,peaks,r,slot,arm)
            for name in CALLS[arm]:
                receipt = read(root/name/"jobs"/key/"session.json")
                f = spool/name/"queue"/(key+".1.json")
                if receipt["response"]!=sha(f) or receipt["question"]!=sha(f.with_suffix(".in")):
                    raise ValueError("changed session")
                charge(budget,receipt,1)
                seen[(name,key)] = receipt
            if arm in ("r11","r12","rerank"):
                item = roles[job["board"]]
                f = spool/"roles/queue"/(job["board"]+".1.json")
                if item["response"]!=sha(f) or item["prompt"]!=sha(f.with_suffix(".in")):
                    raise ValueError("stale designer")
                fraction = 1/repeats[job["board"]]
                charge(budget,item,fraction)
                budget["brief_s"] += item["task_s"]*fraction
                peaks.append(item["peak_rss_kib"])
                seen["roles",job["board"]] = item
            if arm=="unaided" and pick["eligible"]>1:
                r = dict(duration=pick.get("seconds"),usage=pick.get("usage"),
                         invalid_response=pick.get("invalid_response",False))
                charge(budget,r,1)
                seen["ballot",key] = r
            budget["gross_tokens"] = budget["input_tokens"]+budget["output_tokens"]
            total = sum(budget[k] for k in ("model_s","charged_local_s","brief_s","comparison_s"))
            budget["serial_s"] = total
            budget["workflow_s"] = total-budget["instrumentation_s"]
            rows.append(dict(key=key,board=job["board"],arm=arm,seed=job["seed"],**budget,
                             peak_stage_mib=max(peaks)/1024,candidates=pick["eligible"],choice=pick["choice"]))
    unique = Counter()
    for record in seen.values():
        charge(unique,record,1)
    unique["gross_tokens"] = unique["input_tokens"]+unique["output_tokens"]
    totals = {}
    for arm in PAIRS:
        items = [r for r in rows if r["arm"]==arm]
        stats = totals[arm] = {k:round(sum(r.get(k,0) for r in items),3) for k in
                (*USAGE,"model_calls","model_s","gross_tokens","charged_local_s","shared_s",
                 "unreported_tokens","unreported_time","invalid_calls","native_route_s","placement_s",
                 "comparison_s","brief_s","instrumentation_s","serial_s","workflow_s")}
        stats.update(n=len(items),routed=sum(bool(r["candidates"]) for r in items),
                     nominated=sum(bool(r["choice"]) for r in items),
                     median_s=round(median(r["workflow_s"] for r in items),2),
                     peak_stage_mib=round(max(r["peak_stage_mib"] for r in items),2))
    return dict(totals=totals,trials=rows,unique_calls=unique,
                limitations="Serial costs, not campaign wall time. Model memory and human labor unknown. "
                "Peak is worker high water, not concurrent RSS. Driver startup and independent grades separate. "
                "Gross includes cached input, output already includes reasoning. Shared work charged to both.")


if __name__=="__main__":
    p = ArgumentParser(description=__doc__)
    p.add_argument("root",type=Path)
    p.add_argument("spool",type=Path)
    a = p.parse_args()
    save(a.root/"cost12.json",audit(a.root,a.spool))
