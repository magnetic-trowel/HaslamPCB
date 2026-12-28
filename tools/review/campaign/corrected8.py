# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay measurement-dependent treatments after correcting transverse flux.

Keep all initial responses and geometry. Reuse editor observations only
when an edit is identical on the identical parent.
"""
import argparse
from collections import Counter
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import json
import time

from advice8 import advisor, emit, BRIEF, END, short
from apply8 import prepare_native, submit
from fixtures8 import read, save, sha
from haslam.review.__main__ import inspect
from haslam.review.assist import intent, build
from haslam.review.dc import Snapshot
from haslam.review.guide import analyze
from haslam.review.summary import digest

ADVICE = {"flux":"traces","tested":"experiments"}
METHODS = ("joint","distribution","follow","sided","redistribute","reverse","focused","guarded","inside","spine")


def measure(key):
    start=Path("starts")/key
    data=Path("data")/key.split("-")[0]
    path=start/"board.kicad_pcb"
    dest=start/"corrected"
    dest.mkdir(exist_ok=True)
    if (dest/"timing.json").exists():
        return
    loads=read(data/"loads.json")
    roles=read(data/"roles.json")
    checks=read(data/"checks.json")
    checks.update(compact_nets=roles["compact"],preserve_nets=roles["preserve_nets"])
    before=read(start/"report.json")
    if before["board_sha256"]!=sha(path):
        raise ValueError("board changed")
    t=time.perf_counter()
    snap=Snapshot(path)
    report=inspect(snap,loads,pitch=.5,sections=True,refine=True)
    for name in ("board_sha256","fill_inputs_sha256","loads_sha256","design_sha256"):
        if report[name]!=before[name]:
            raise ValueError("mismatched input "+name)
    for net,r in report["results"].items():
        other=before["results"][net]
        if "error" in r and r.get("error")==other.get("error"):
            print(key,net,"still unavailable",r["error"],flush=True)
            continue
        for metric in ("loss_W","drop_V"):
            for a,b in ((r,other),(r["refinement"],other["refinement"])):
                if a.get("error")!=b.get("error") or a.get(metric)!=b.get(metric):
                    raise ValueError("changed primary result")
    t1=time.perf_counter()
    policy=intent(snap,loads,checks)
    guide=analyze(snap,report,experiments=6,compact=roles["compact"],fixed=roles["preserve_nets"])
    t2=time.perf_counter()
    report["checks_sha256"]=digest(checks)
    report["assist"]=build(snap,report,loads,policy,pitch=.5,loops=checks.get("loops"))
    t3=time.perf_counter()
    if report["assist"].get("errors"):
        print(key,report["assist"]["errors"])
    save(dest/"report.json",report)
    save(dest/"guide.json",guide)
    save(dest/"timing.json",dict(measure_s=t1-t,what_if_s=t2-t1,assist_s=t3-t2))
    print(key,round(t3-t,2),len(report["assist"]["variants"]),flush=True)


def messages(keys, folder):
    jobs={}
    for key in keys:
        root=Path("starts")/key
        geom=read(root/"inputs.json")
        for name,arm in ADVICE.items():
            jobs[key+"-"+name]=BRIEF+short(geom)+"\n"+advisor(key,arm,root/"corrected")+END
    emit(folder,jobs)
    print("Saved",len(jobs),"corrected briefs")


def plan(key):
    p=Path("starts")/key/"corrected"
    report=read(p/"report.json")
    edits={v["kind"]:prepare_native(v["edit"]) for v in report["assist"]["variants"]}
    rows={}
    for name in METHODS:
        original=Path("live")/key/name
        edit=edits.get(name,{})
        branch="v2"+name
        if not original.joinpath("decision.json").is_file():
            raise ValueError(f"initial branch unfinished {original}")
        if not edit:
            rows[name]=dict(branch="start",status="no_proposal")
        elif digest(edit)==digest(read(original/"decision.json")):
            rows[name]=dict(branch=name,status="identical")
        else:
            rows[name]=dict(branch=branch,edit=edit,status="changed")
    save(p/"dispatch.json",rows)
    return rows


def dispatch(job):
    key,name,branch,edit=job
    outcome=submit(key,branch,edit)
    print(key,name,branch,outcome.get("editor_error",outcome.get("errors")),flush=True)


def run():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--measure",action="store_true")
    p.add_argument("--briefs",type=Path)
    p.add_argument("--apply",nargs="+",choices=METHODS)
    p.add_argument("--workers",type=int,default=1)
    a=p.parse_args()
    inputs={k:r for k,r in read(Path("starts.json")).items() if r.get("source")}
    with ProcessPoolExecutor(a.workers) as pool:
        if a.measure:
            list(pool.map(measure,inputs))
        if a.briefs:
            if any(r["group"] not in {"development","transfer","confirmation"} or
                   not r["source"].startswith("checks/") for r in inputs.values()):
                raise ValueError("only R7 inputs permitted")
            messages(inputs,a.briefs)
        if a.apply:
            jobs=[]
            for key in inputs:
                for name,r in plan(key).items():
                    if name in a.apply and r["status"]=="changed":
                        jobs.append((key,name,r["branch"],r["edit"]))
            print("Changed requests",Counter(x[1] for x in jobs),flush=True)
            list(pool.map(dispatch,jobs))


if __name__=="__main__":
    run()
