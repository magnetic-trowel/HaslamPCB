# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Grade the public saved-candidate comparison after independent KiCad matching.

The choices come from the actual short decision. The cold backend's inputs,
native eligibility and material and mesh coverage are verified separately.
Neither the answer nor the selectable panel uses the cold scores.
"""
import argparse
from collections import Counter
from pathlib import Path
from statistics import mean, median

from decision8 import comparison
from driver8 import BOARD, evidence_files, plans
from finish_score8 import coverage, effects, summarize
from fixtures8 import read, save, sha
from host_score8 import evidence
from outcomes8 import csv_file, gain, interval, load, score


def panel(key, peer, ref, cold, log, record, expected):
    """Only reuse a solve when the independent checks match the exact pair."""
    folder = peer/key
    receipt = read(folder/"receipt.json")
    if (sha(folder/"receipt.json")!=log["receipt_sha256"] or
            receipt["files"]!=evidence_files(folder) or
            sha(ref/key/"receipt.json")!=log["reference_sha256"]):
        raise ValueError("unbound host evidence")
    path = folder/"trials/comparison.json"
    result = read(path)
    public = log["public"]
    if (sha(path)!=public["comparison_sha256"] or result["recommended"]!=public["selected"]
            or public["selected"]!=receipt["selected"] or result["baseline"]!="input"):
        raise ValueError("unbound public comparison")
    eligible = {k for k,r in log["rows"].items() if r["status"]=="checked"}
    if eligible!=result["records"].keys() or eligible-{"candidate"}!=record["rows"].keys():
        raise ValueError("different eligible panel")
    verified = {}
    for name, item in result["records"].items():
        row = log["rows"][name]
        board = folder/"trials"/name/BOARD
        if (row["regrade"] or not all(row[f"same_{field}"] for field in
                ("objects","contacts","copper","locks","rules","native","status"))
                or row["board_sha256"]!=sha(board) or item["board_sha256"]!=sha(board)):
            raise ValueError(f"requires separate recheck for {key}/{name}")
        if name=="candidate":
            data = load(key,"ordinary")
            if (not data or not data["sample"] or data["raw"]["status"]!="done"
                    or not data["raw"]["clean"] or data["raw"]["refilled_sha256"]!=row["reference_sha256"]
                    or data["raw"]["input_files"]!=receipt["candidate"]):
                raise ValueError("ineligible supplied revision")
        else:
            match = record["rows"][name]
            if (match["original_sha256"]!=row["reference_sha256"] or
                    expected["rows"][name]["verification_sha256"]!=sha(cold/key/name/"stats.json")):
                raise ValueError("different automatic revision")
            data = evidence(key,name,match,ref,cold)
        verified[name] = data
    return verified,result


def evaluate(peer, ref, cold, out, images):
    check = read(peer/"peer-check.json")
    match = read(cold/"matched.json")
    audit = read(cold/"checks.json")
    jobs = plans()
    if (check["plans"]!=[sha(root/"plan.json") for root in (ref,peer)]
            or check["summary"]["pending"] or check["summary"]["regrade"] or match["failures"]
            or match["audit"]!=sha(cold/"checks.json") or audit["plan"]!=sha(ref/"plan.json")
            or any(rec["records"].keys()!=jobs.keys() for rec in (audit,match,check))):
        raise ValueError("incomplete verification or mismatched population")
    out.mkdir(parents=True)
    comparison_rows, decisions, directions = [], [], []
    front, improvement = {}, []
    for key, job in jobs.items():
        log = check["records"][key]
        record = match["records"][key]
        board = job["board"]
        if log["status"]=="blocked":
            if record["selected"] or log["rows"]:
                raise ValueError("unmatched blocked case")
            improvement.append((board,0))
            decisions.append(dict(key=key,status="blocked",saved_pct=0,delta_pp=0))
            continue
        pool,report = panel(key,peer,ref,cold,log,record,audit["records"][key])
        selected, other = (log["public"][name] for name in ("selected","alternative"))
        chosen, initial, auto = pool[selected],pool["input"],pool[record["selected"]]
        human = load(board,"human")
        front[key] = coverage(pool, report["frontier"], report["unresolved"])
        for label, first, second in (
                ("default-input",chosen,initial), ("default-automatic",chosen,auto),
                ("default-human",chosen,human), ("automatic-human",auto,human),
                ("automatic-input",auto,initial), ("candidate-automatic",pool.get("candidate"),auto),
                ("default-candidate",chosen,pool.get("candidate")),
                ("alternate-default",pool.get(other),chosen), ("alternate-human",pool.get(other),human),
                ("alternate-input",pool.get(other),initial)):
            comparison_rows.append(effects(key,"peer",label,first,second))
        for label, item in pool.items():
            if label=="input":
                continue
            data = report["records"]
            predicted = comparison(data["input"]["samples"],data[label]["samples"])
            truth = score(item,initial)
            for metric,axis in (("probe_W","probe_W"),("max_drop_V","drop_V")):
                fine = item["sample"][axis][-1]
                pred = data[label]["samples"][metric][-1]
                directions.append(dict(key=key,label=label,metric=metric,measured=pred,reference=fine,
                    direction=predicted[metric],cold=truth[axis],abs_pct=100*abs(pred/fine-1) if fine else None))
        saved = gain(chosen,initial)
        delta = saved-gain(auto,initial)
        improvement.append((board,delta))
        def value(obj,metric):
            return obj["sample"][metric][-1]
        decisions.append(dict(key=key,status=log["status"],primary=selected,alternative=other,
             supplied=log["rows"].get("candidate",{}).get("status","missing"),
             reviewed=record["selected"],saved_pct=saved,delta_pp=delta,
             primary_W=value(chosen,"probe_W"),primary_V=value(chosen,"drop_V"),
             vs_auto_uW=1e6*(value(auto,"probe_W")-value(chosen,"probe_W")),
             vs_auto_uV=1e6*(value(auto,"drop_V")-value(chosen,"drop_V")),
             new_land_flags=sorted(set(report["records"][selected]["land_warnings"])-
                                   set(report["records"]["input"]["land_warnings"]))))
        if key in images:
            illustration(out,key,board,peer,pool,human,report,record["selected"],other)
    groups = sorted({p["comparison"] for p in comparison_rows})
    report = {g:summarize([p for p in comparison_rows if p["comparison"]==g]) for g in groups}
    for group, stats in report.items():
        print(group,stats["complete"],stats["total"],stats["both"])
    cold_numbers = {}
    for metric in ("probe_W","max_drop_V"):
        subset = [r for r in directions if r["metric"]==metric and r["abs_pct"] is not None]
        cold_numbers[metric] = dict(n=len(subset),median_abs_pct=median(r["abs_pct"] for r in subset),
            max_abs_pct=max(r["abs_pct"] for r in subset),
            transitions=Counter(r["direction"]+" to "+r["cold"] for r in subset))
    effort = dict(primary=Counter(row.get("primary","blocked") for row in decisions),
                  alternate=Counter(row.get("alternative") or "none" for row in decisions),
                  supplied=Counter(row.get("supplied","blocked") for row in decisions),
                  mean_saved_pct=mean(row["saved_pct"] for row in decisions),
                  mean_delta_pp=mean(v for k,v in improvement),families=interval(improvement))
    print(effort)
    print(cold_numbers)
    csv_file(out/"directions.csv",directions)
    csv_file(out/"effects.csv",comparison_rows)
    csv_file(out/"choices.csv",decisions)
    save(out/"front.json",front)
    save(out/"summary.json",dict(report,all=effort,accuracy=cold_numbers))


def illustration(out,key,board,peer,pool,human,report,automatic,other):
    from render import render
    from fresh_report8 import caption, marks
    items = []
    labels = {"input":"Input","candidate":"Model route",automatic:"Automatic"}
    if other:
        labels.setdefault(other,"Alternative")
    if human and human["sample"]:
        items.append(dict(path=str(Path("checks")/board/"human"/BOARD),label="Human",
                          caption=caption(human)))
    for name,label in labels.items():
        if name not in pool:
            continue
        if name==report["recommended"]:
            label+="  /  selected"
        data = dict(pool[name],trial=name)
        flags = marks(data,pool["input"],report) if name!="input" else {}
        items.append(dict(path=str(peer/key/"trials"/name/BOARD),label=label,caption=caption(data,flags)))
    title = read(Path("data")/board/"brief.json")["title"]
    render(dict(board=key+"-peer",title=title,items=items),out)


if __name__=="__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("peer","ref","cold","out"):
        parser.add_argument(arg,type=Path)
    parser.add_argument("--images",nargs="*",default=[])
    evaluate(**vars(parser.parse_args()))
