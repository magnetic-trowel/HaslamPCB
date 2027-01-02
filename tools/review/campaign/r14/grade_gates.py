# SPDX-License-Identifier: GPL-3.0-or-later
"""Incrementally bind scheduled saved boards, expose independently checked parents."""
import argparse
import csv
import subprocess
from pathlib import Path
import sys
import time

import grade14
import gates12
import lock10 as lock

AUTHOR_ARMS=frozenset(("raw","retry"))

def inspect(root, rows):
    for row,item in gates12.frozen(root/"audit", root/"audit/audit.json"):
        if row["arm"]=="human":
            continue
        native=lock.read(root/"audit"/item["job"]/"native.json")["result"]
        issues=native["issues"]
        rows.append(dict(board=row["board"],seed=row["seed"],arm=row["arm"],file=row["file"],
                         sha256=row["files"][lock.PCB],strict=native["strict"],
                         opens=native["original"]["opens"],errors=sum(native["original"]["errors"].values()),
                         mechanical=native["geometry"]["feasible_2d"],issues=";".join(issues)))


def collect(work):
    rows=[]
    for path in sorted((work/"batches").glob("*/done")):
        inspect(path.parent,rows)
    if rows:
        path=work/"gates.csv"
        tmp=path.with_suffix(".new")
        with tmp.open("w",newline="") as stream:
            w=csv.DictWriter(stream,fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
        tmp.replace(path)
    return rows


def batch(args):
    work,runs=args.work,args.runs
    refs=lock.read(work/"plan/humans.json")
    history=collect(work)
    old={r["file"]:r["sha256"] for r in history}
    rows=[]
    pending=0
    for ref in refs:
        board,seed=ref["board"],ref["seed"]
        folder=runs/f"{board}-{seed}"
        for arm in ("raw","fit","capacity","retry","hybrid","capacity2"):
            result=folder/arm/"result.json"
            if not result.is_file():
                pending+=not (folder/(arm+".skip")).exists()
                continue
            file=(result.parent/"board.kicad_pcb").resolve()
            if not file.is_file():
                continue
            if str(file) in old:
                if lock.sha(file)!=old[str(file)]:
                    raise ValueError("changed nomination")
                continue
            trial=lock.read(result)
            if trial.get("status")=="failed" and "sha256" not in trial:
                # A router can leave a partial PCB on failure. It is not
                # a bound submission. Retain the failed slot in yield.
                continue
            author=arm in AUTHOR_ARMS
            if (trial["arm"]!=("raw" if author else "layout") or trial["seed"]!=seed
                    or trial["name"]!=board or trial["source_intact"] is not True
                    or trial["sha256"]!=lock.sha(file)):
                raise ValueError("changed route or label")
            if not author and trial.get("planner_sha256")!=(
                    args.digest if arm in ("capacity","capacity2") else grade14.CONTROL):
                raise ValueError("unexpected treatment")
            stage="first" if arm in grade14.FIRST else "second"
            rows.append(dict(board=board,seed=seed,data=ref["data"],id=stage,stage="layout",
                             arm=arm,chosen=True,file=str(file),files=lock.hashes(lock.board_files(file))))
    if rows:
        lock.seal(rows)
        path=work/"batches"/lock.digest(rows)
        path.mkdir(parents=True,exist_ok=True)
        file=path/"batch.json"
        lock.write(file,rows)
        reuse=[]
        jobs={k["job"] for k in lock.seal(rows)["rows"]}
        for done in sorted((work/"batches").glob("*/done")):
            old_root=done.parent/"audit"
            if any((old_root/key/"native.json").exists() for key in jobs):
                reuse.extend(["--reuse",str(old_root)])
        subprocess.run([sys.executable,str(work/"ref12/run12.py"),"measure","--plan",str(work/"plan"),
                        "--manifest",str(file),"--sha256",lock.sha(file),"--stage","native",
                        "--out",str(path/"audit"),"--workers","2",*reuse],check=True)
        (path/"done").touch()
        history=collect(work)
    print("native",len(history),"eligible",sum(r["strict"] for r in history),"pending",pending,flush=True)
    return pending


if __name__=="__main__":
    cli=argparse.ArgumentParser()
    cli.add_argument("work", type=Path)
    cli.add_argument("runs", type=Path)
    cli.add_argument("digest")
    cli.add_argument("--cycles",type=int,default=1)
    args=cli.parse_args()
    for n in range(args.cycles):
        if not batch(args):
            break
        if n+1<args.cycles:
            time.sleep(25)
