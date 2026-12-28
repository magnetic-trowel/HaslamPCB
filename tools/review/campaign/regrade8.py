# SPDX-License-Identifier: GPL-3.0-or-later
"""Independently recheck every saved CLI copy after a model change.

A later program may issue different physical edits for the same design.
Do not reuse a reference by arm, ID, filename or the previous winner.
The optional --follow consumes only complete per-start receipts of one
in-progress acquisition. Its final aggregate still needs all participants.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
from time import sleep

from driver8 import BOARD, files, plans, summarize
from fixtures8 import read,save,sha


def collect(host,key,job):
    folder=host/key
    row=summarize(key,job,folder)
    if row["status"].endswith("_error"):
        raise ValueError("driver failure on "+key)
    if row["selected"]:
        report=read(folder/"trials/comparison.json")
        ids={k for k,r in row["rows"].items() if r["status"]=="checked"}
        if (set(report["records"])!=ids or report["recommended"]!=row["selected"]
                or any(report["records"][k]["board_sha256"]!=row["rows"][k]["files"][".kicad_pcb"]
                       for k in ids)):
            raise ValueError("unmatched comparison on "+key)
    return row


def verify(source,parent,target,board):
    target.mkdir(parents=True,exist_ok=True)
    cmd=[sys.executable,"checker/cold8.py",board,source,target,"--parent",parent]
    with (target/"cold.log").open("ab") as log:
        subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=2400,check=True)
    raw=read(target/"stats.json")
    if (raw["status"]!="done" or raw.get("error") or raw["board"]!=board
            or raw["input_files"]!=files(source) or raw["parent_files"]!=files(parent)
            or raw["input_sha256"]!=sha(source) or raw["drc_sha256"]!=sha(target/"drc.json")
            or raw["audit_sha256"]!=sha(target/"audit.json")
            or {**raw["project_sha256"],".kicad_pcb":raw["refilled_sha256"]}!=files(target/BOARD)):
        raise ValueError("mismatched independent sample on "+str(target))
    print(target,raw["status"],raw["clean"],round(raw["elapsed"],2),flush=True)
    return sha(target/"stats.json")


def check(host,out,workers,follow):
    jobs=plans()
    plan=read(host/"plan.json")
    if (plan["keys"]!=list(jobs) or plan["starts_sha256"]!=sha(Path("starts.json"))
            or sha(host/"review_trials.py")!=plan["host_sha256"]):
        raise ValueError("changed input plan or driver")
    records,work={},{}
    with ThreadPoolExecutor(workers) as pool:
        for key,job in jobs.items():
            if follow:
                while not (host/key/"receipt.json").exists():
                    sleep(3)
            record=records[key]=collect(host,key,job)
            for name,r in record["rows"].items():
                if r["status"]=="checked":
                    target=out/key/name
                    work[(key,name)]=pool.submit(verify,host/key/"trials"/name/BOARD,
                                                Path("starts")/key/BOARD,target,job["board"])
    for (key,name),task in work.items():
        records[key]["rows"][name]["verification_sha256"]=task.result()
    if any(r["receipt_sha256"]!=sha(host/k/"receipt.json") for k,r in records.items()):
        raise ValueError("driver changed during verification")
    save(out/"checks.json",dict(records=records,plan=sha(host/"plan.json")))


def match(host,out):
    from driver8 import compare_geometry,geometry
    from native_match8 import same_rules
    grade=read(out/"checks.json")
    if grade["plan"]!=sha(host/"plan.json") or grade["records"].keys()!=plans().keys():
        raise ValueError("incomplete or different plan")
    failures=[]
    data={}
    for key,job in plans().items():
        fresh=collect(host,key,job)
        record=grade["records"][key]
        if any(fresh.get(k)!=record.get(k) for k in ("receipt_sha256","status","selected","alternative")):
            raise ValueError("changed driver decision")
        rows={}
        for name,r in fresh["rows"].items():
            if r["status"]!="checked":
                continue
            target=out/key/name
            raw=read(target/"stats.json")
            source=host/key/"trials"/name/BOARD
            ref=target/BOARD
            if (record["rows"][name]["verification_sha256"]!=sha(target/"stats.json")
                    or raw["input_files"]!=files(source) or raw["parent_files"]!=files(Path("starts")/key/BOARD)
                    or {**raw["project_sha256"],".kicad_pcb":raw["refilled_sha256"]}!=files(ref)):
                raise ValueError("different independent reference")
            diff=compare_geometry(geometry(source),geometry(ref))
            item=dict(source="separate",checked_sha256=sha(ref),same_rules=same_rules(source,ref,raw["input_files"]),
                      **{k:v["differences"] for k,v in diff.items()})
            if item["solids"] or item["edges"] or not item["same_rules"] or not raw["clean"]:
                failures.append(key+"/"+name)
            rows[name]=dict(original_sha256=sha(source),used=item)
        data[key]=dict(status=record["status"],selected=record["selected"],
                       alternative=record.get("alternative"),rows=rows)
    save(out/"matched.json",dict(records=data,failures=failures,audit=sha(out/"checks.json")))
    if failures:
        raise ValueError("unverified physical copies "+str(failures))
    print("matched",len(data),sum(len(x["rows"]) for x in data.values()))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("host",type=Path)
    p.add_argument("out",type=Path)
    sub=p.add_subparsers(dest="cmd",required=True)
    c=sub.add_parser("check")
    c.add_argument("--workers",type=int,default=1)
    c.add_argument("--follow",action="store_true")
    sub.add_parser("match")
    args=vars(p.parse_args())
    (check if args.pop("cmd")=="check" else match)(**args)
