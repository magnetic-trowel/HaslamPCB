# SPDX-License-Identifier: GPL-3.0-or-later
"""Run the frozen independent checker on each submitted branch. No model inputs."""
import argparse
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
import sys
import subprocess
import time

from fixtures8 import read,save


def tasks(kinds):
    records=read(Path("starts.json"))
    if "human" in kinds:
        for board in sorted({r["board"] for r in records.values()}):
            yield (board,"human",Path("data")/board/"human.kicad_pcb",None)
    for key,r in records.items():
        if "source" not in r:
            continue
        baseline=Path("starts")/key/"board.kicad_pcb"
        if "start" in kinds:
            yield (key,"start",baseline,None)
        for kind in kinds:
            if kind in ("human","start"):
                continue
            folder=Path("live")/key/kind
            yield (key,kind,folder/"board.kicad_pcb",baseline)


def issued(key,arm,group):
    """Resolve a completed immutable manifest. Do not grade retained inputs twice."""
    source=Path("starts")/key/group/"dispatch.json"
    if not source.exists():
        return None
    manifest=read(source)
    return arm in {r["branch"] for r in manifest.values()}


def verify(job,checker,dc_only):
    key,arm,path,baseline=job
    out=Path("checks")/key/arm
    out.mkdir(exist_ok=True,parents=True)
    cmd=[sys.executable,checker,key.split("-")[0],path,out]
    if baseline:
        row=read(path.with_name("outcome.json"))
        if not row.get("board_sha256"):
            save(out/"failed.json",{"reason":"editor could not produce a layout"})
            return "no layout"
        cmd.extend(["--parent",baseline])
    if dc_only:
        cmd.append("--dc-only")
    start=time.perf_counter()
    with (out/"verify.log").open("ab") as log:
        subprocess.run(cmd,stdout=log,stderr=log,check=True,timeout=2400)
    row=read(out/"stats.json")
    if row.get("status") not in (("dc","done") if dc_only else ("done",)):
        raise ValueError("incomplete independent verification")
    return ("clean" if row["clean"] else "flagged")+f" {time.perf_counter()-start:.2f}s"


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--checker",type=Path,default=Path("checker/cold8.py"))
    p.add_argument("--workers",type=int,default=3)
    p.add_argument("--dc-only",action="store_true")
    p.add_argument("--follow",action="store_true",help="wait for all listed jobs")
    p.add_argument("--issued",choices=("combined","corrected","fitted","shipped"),
                   help="verify only requested branches, leaving exact aliases on their first receipt")
    p.add_argument("--kinds",nargs="+",required=True)
    p.add_argument("--keys",nargs="+")
    p.add_argument("--retry",type=Path,help="retry only failed jobs from a previous grading log")
    args=p.parse_args()
    pending=[job for job in tasks(list(dict.fromkeys(args.kinds))) if not args.keys or job[0] in args.keys]
    if args.retry:
        failed={tuple(x[:2]) for x in (line.split() for line in args.retry.read_text().splitlines())
                if len(x)>2 and x[2]=="ERROR"}
        pending=[job for job in pending if job[:2] in failed]
    failures=[]
    with ThreadPoolExecutor(args.workers) as pool:
        active={}
        while pending or active:
            for task in list(active):
                if task.done():
                    job=active.pop(task)
                    try:
                        print(*job[:2],task.result(),flush=True)
                    except Exception as exc:
                        failures.append(job[:2])
                        print(*job[:2],"ERROR",type(exc).__name__,flush=True)
            for job in list(pending):
                if len(active)>=args.workers:
                    break
                key,arm,path,baseline=job
                if baseline and args.issued:
                    ready=issued(key,arm,args.issued)
                    if ready is None:
                        if args.follow:
                            continue
                        raise ValueError(f"missing dispatch for {key}")
                    if not ready:
                        pending.remove(job)
                        continue
                if baseline and not path.with_name("outcome.json").is_file():
                    if args.follow:
                        continue
                else:
                    active[pool.submit(verify,job,args.checker,args.dc_only)]=job
                pending.remove(job)
            if pending or active:
                time.sleep(.5)
    if failures:
        sys.exit(f"Verification failures {failures}")


if __name__=="__main__":
    main()
