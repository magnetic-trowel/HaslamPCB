# SPDX-License-Identifier: GPL-3.0-or-later
"""Report switch-area changes from actual proposals and independent grades.

Run after regrade8.py check/match and host_score8. Do not select an edit
by looking at the independent grade. Keep the original card, the issued
siblings, and all missing observations. The derivative controls reuse the
same non-switch *request*. A native refill may change other nets.
"""
import argparse
from collections import Counter
from pathlib import Path
from statistics import median

from driver8 import BOARD, plans
from finish_score8 import effects, summarize
from fixtures8 import read,save,sha
from fresh_report8 import caption, marks
from host_score8 import evidence
from outcomes8 import csv_file, load, score
from regrade8 import collect


def unchanged(edit, compact):
    """Canonical non-compact portion of an issued request."""
    geo = edit.get("geometry",{})
    return {"tracks":edit.get("tracks",{}),
            **{"add_"+k:[p for p in geo.get(k,()) if p["net"] not in compact]
               for k in ("tracks","pours","vias")}}


def verified(host,ind,key,job,frozen,match):
    src = host/key
    receipt = collect(host,key,job)
    if receipt["receipt_sha256"]!=frozen["receipt_sha256"] or (
            receipt["selected"]!=match["selected"] or receipt["alternative"]!=match["alternative"]):
        raise ValueError("receipt differs from graded decision")
    request = read(src/"request.json")
    card = read(src/"next.json")
    report = read(src/"trials/comparison.json")
    if set(report["records"])!=match["rows"].keys():
        raise ValueError("different comparison panel")
    checked = {}
    for name, rec in match["rows"].items():
        if frozen["rows"][name]["verification_sha256"]!=sha(ind/key/name/"stats.json"):
            raise ValueError("changed independent grade")
        checked[name] = evidence(key,name,rec,host,ind)
    return request,card,report,checked,receipt


def labels(request,card,receipt):
    """Bind the offered options before inspecting either set of measurements."""
    rows = receipt["rows"]
    ids = {item["id"]:key for key,item in rows.items() if key!="input"}
    if len(ids)!=len(rows)-1 or ids[card["trial"]["id"]]!="trial-01":
        raise ValueError("invalid primary ID or duplicate trials")
    proposals = {r["id"]:r for r in request["assist"]["variants"]}
    first = proposals[card["trial"]["id"]]
    compact = request["assist"]["policy"]["compact_nets"]
    result = dict(full="trial-01")
    for flag,name in (("without_compact_additions","guard"),("limited_compact_additions","middle")):
        if flag in card["trial"]:
            result[name] = ids[card["trial"][flag]["id"]]
    for uid,key in ids.items():
        item = proposals[uid]
        if item["kind"].startswith("switch-"):
            if (item["derived_from"]!=first["kind"] or
                    unchanged(item["edit"],compact)!=unchanged(first["edit"],compact)):
                raise ValueError("non-switch edit changed between controls")
            result[item["kind"][7:]] = key
    return result


def paint(out,host,key,job,report,checked,names,human):
    from render import render
    items=[]
    if human and human["sample"]:
        items.append(dict(label="Human",path=str(Path("checks")/job["board"]/"human"/BOARD),
                          caption=caption(human)))
    for label,title in (("input","Routed input"),("held","No switch addition"),
                        ("middle","Limited switch copper"),("full","Full proposal")):
        choice = names.get(label)
        if choice not in checked:
            continue
        item = dict(checked[choice],trial=choice)
        meta = marks(item,checked["input"],report) if choice!="input" else {}
        items.append(dict(label=title,path=str(host/key/"trials"/choice/BOARD),
                          caption=caption(item,meta)))
    title = read(Path("data")/job["board"]/"brief.json")["title"]
    render(dict(board=key+"-switch",title=title,items=items),out)


def evaluate(host,ind,out,images):
    jobs = plans()
    proof = read(ind/"checks.json")
    match = read(ind/"matched.json")
    if (match["audit"]!=sha(ind/"checks.json") or proof["plan"]!=sha(host/"plan.json")
            or proof["records"].keys()!=jobs.keys() or match["records"].keys()!=jobs.keys()
            or match["failures"]):
        raise ValueError("unverified population")
    out.mkdir(parents=True)
    pairs, results, errors = [], [], []
    for key,job in jobs.items():
        request,card,report,checked,receipt = verified(
            host,ind,key,job,proof["records"][key],match["records"][key])
        if not card["trial"].get("compact_additions"):
            continue
        names = dict(labels(request,card,receipt),input="input")
        human = load(job["board"],"human")
        item = dict(key=key,primary=report["recommended"],alternative=receipt["alternative"],
                    offered="middle" in names)
        results.append(item)
        pool = {"human":human, **{k:checked.get(v) for k,v in names.items()}}
        if "middle" in names:
            item["method"] = receipt["rows"][names["middle"]]["kind"]
            item["on_front"] = names["middle"] in report["frontier"]
        for choice in ("input","full","guard","middle","held","follow","bridge"):
            status = receipt["rows"][names[choice]]["status"] if choice in names else "missing"
            item[choice+"_status"] = status
            if pool.get(choice):
                sample = pool[choice]["sample"]
                for m in ("probe_W","drop_V","area_mm2","plate_pF"):
                    if m in sample:
                        item[choice+"_"+m] = sample[m][-1]
        for a,b in (("middle","input"),("middle","guard"),("middle","full"),("middle","human"),
                    ("middle","held"),("bridge","follow"),("held","guard"),("held","input"),
                    ("held","human"),("full","input"),("full","human")):
            pairs.append(effects(key,"switch",a+"-"+b,pool.get(a),pool.get(b)))
        if all(pool.get(k) for k in ("middle","input","full")):
            best = pool["full"]
            mid = pool["middle"]
            for base in ("input","held"):
                if pool.get(base) and score(best,pool[base]).get("probe_W")=="lower":
                    start = item[base+"_probe_W"]
                    item["fraction_saved_vs_"+base] = (start-item["middle_probe_W"])/(start-item["full_probe_W"])
            if score(best,pool["input"]).get("area_mm2")=="higher":
                start = item["input_area_mm2"]
                item["area_fraction"] = (item["middle_area_mm2"]-start)/(item["full_area_mm2"]-start)
            estimate = card["trial"]["limited_compact_additions"]
            actual = item["middle_probe_W"]
            if actual:
                errors.append(100*abs(estimate["estimated_total_uW"]*1e-6/actual-1))
            if pool.get("follow") and pool.get("bridge"):
                other = "follow" if names["middle"]==names["bridge"] else "bridge"
                item["screen_vs_other"] = score(mid,pool[other]).get("probe_W","unavailable")
        if key in images:
            paint(out,host,key,job,report,checked,names,human)
    stats = dict(total=len(jobs),switching=len(results),middle=sum(r["offered"] for r in results),
                 selection=Counter(r.get("method","missing") for r in results),
                 screen=Counter(r.get("screen_vs_other","missing") for r in results),
                 retained=sum(bool(r.get("on_front")) for r in results))
    for label in ("area_fraction","fraction_saved_vs_input","fraction_saved_vs_held","error_pct"):
        samples = errors if label=="error_pct" else [r[label] for r in results if label in r]
        if samples:
            stats[label] = dict(n=len(samples),median=median(samples),low=min(samples),high=max(samples))
    stats["comparisons"] = {}
    for group in sorted({r["comparison"] for r in pairs}):
        summary = summarize([r for r in pairs if r["comparison"]==group])
        stats["comparisons"][group] = summary
        print(group,summary["both"],summary["complete"])
    print({k:v for k,v in stats.items() if k!="comparisons"})
    csv_file(out/"effects.csv",pairs)
    csv_file(out/"results.csv",results)
    save(out/"summary.json",stats)


if __name__=="__main__":
    parser=argparse.ArgumentParser(description=__doc__)
    for field in ("host","ind","out"):
        parser.add_argument(field,type=Path)
    parser.add_argument("--images",nargs="*",default=[])
    evaluate(**vars(parser.parse_args()))
