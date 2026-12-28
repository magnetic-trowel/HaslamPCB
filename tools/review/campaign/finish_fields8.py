# SPDX-License-Identifier: GPL-3.0-or-later
"""Extend the frozen finish8 trials on private copies without changing selections.

Run from a fresh directory. Use the frozen full backend for PYTHONPATH,
configure the same single-threaded environment as placement8.py, and run
    python finish_fields8.py run FINISH_ROOT runs
    python finish_fields8.py run FINISH_ROOT posthoc

These are independent estimates. No solver data enters the proposals.
"""
import argparse
from pathlib import Path
import shutil
import subprocess
import sys

from fixtures8 import read,save,sha

BOARD="board.kicad_pcb"
ARMS=("stock","joint")


def jobs(base):
    manifest=read(base/"frozen.json")
    primary=read(base/"comparison.json")
    if any(primary[k]!=manifest[k] for k in ("client","index")) or (
            set(manifest["jobs"])!=set(primary["rows"])):
        raise ValueError("incomplete or mismatched first selection")
    for key in sorted(manifest["jobs"]):
        for arm in ARMS:
            parent=base/"control"/key/arm
            data=read(parent/"stats.json")
            if (sha(parent/"stats.json")!=manifest["jobs"][key]["controls"][arm]["sha256"]
                    or sha(parent/BOARD)!=data["input_sha256"]):
                raise ValueError("changed input")
            yield key,arm,parent/BOARD,data


def init(root):
    for p in ("cad.py","checker/cold8.py","checker/verify.py"):
        path=Path(p)
        if not path.exists():
            path.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(root/p,path)
        if sha(root/p)!=sha(path):
            raise ValueError("changed verifier")
    if not Path("data").is_dir():
        shutil.copytree(root/"data","data")


def same_checkpoint(a,b):
    fields=("sources","input_files","parent_files","refilled_sha256","drc_sha256",
            "project_sha256","contract_sha256","opens","errors","clean","dc","distinct_mesh")
    if any(a[k]!=b[k] for k in fields):
        raise ValueError("field result has different geometry, DC or operating case")


def run(base,cohort):
    base=base.resolve()
    init(base)
    frozen=sha(base/"comparison.json")
    results={}
    for key,arm,parent,control in jobs(base):
        source=base/cohort/key/arm
        outcome=read(source/"result.json")
        stage=source/"trial"/BOARD
        original=source/"verified"
        target=Path(cohort)/key/arm
        label=key+"/"+arm
        if outcome.get("native_clean") is not True:
            if outcome.get("status") not in ("withheld","no_second","rejected","ineligible_parent"):
                raise ValueError("incomplete native check on "+label)
            results[label]=dict(unavailable=outcome["status"])
            continue
        source_hash=sha(original/"stats.json")
        before=read(original/"stats.json")
        if (before["input_sha256"]!=sha(stage) or before["parent_files"]!=control["input_files"]
                or before["sources"]!=control["sources"] or before["status"]!="dc"
                or not before["clean"] or sha(original/"audit.json")!=before["audit_sha256"]
                or sha(original/BOARD)!=before["refilled_sha256"]):
            raise ValueError("unbound independent DC checkpoint")
        if not target.exists():
            shutil.copytree(original,target)
        same_checkpoint(before,read(target/"stats.json"))
        cmd=[sys.executable,"checker/cold8.py",control["board"],stage,target,"--parent",parent]
        with (target/"verify.log").open("ab") as log:
            subprocess.run(cmd,stdout=log,stderr=subprocess.STDOUT,timeout=2400,check=True)
        state=read(target/"stats.json")
        same_checkpoint(before,state)
        if (state["status"]!="done" or state.get("error") or sha(target/"audit.json")!=state["audit_sha256"]
                or sha(original/"stats.json")!=source_hash):
            raise ValueError("incomplete field result")
        field=read(target/"audit.json")["field"]
        results[label]=dict(sha256=sha(target/"stats.json"),selection=sha(source/"result.json"),
                            dc=sha(original/"stats.json"),issues=field["issues"])
        print(cohort,key,arm,round(state["elapsed"]-before["elapsed"],2),field["issues"],flush=True)
    if sha(base/"comparison.json")!=frozen:
        raise ValueError("changed primary choices")
    save(Path(cohort+".json"),dict(primary=frozen,rows=results))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="action",required=True)
    verify=sub.add_parser("run")
    verify.add_argument("root",type=Path)
    verify.add_argument("cohort",choices=("runs","posthoc"))
    a=p.parse_args()
    run(a.root,a.cohort)
