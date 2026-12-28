# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Replay saved model routes alongside automatic proposals using the public CLI.

Use the complete cohort, including native failures. Preflight only requires
an identical start and the bytes of the saved model output. Never consult
grader results or pick a model answer on the basis of measured scores.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
import os
from pathlib import Path

from driver8 import BOARD, files, inputs, plans, run_one
from fixtures8 import read, save, sha


def candidates(jobs):
    result = {}
    for key, info in jobs.items():
        inputs(key,info)
        path = Path("live")/key/"ordinary"/BOARD
        record = read(path.with_name("outcome.json"))
        if (record["key"],record["arm"],record["parent"])!=(key,"ordinary","start"):
            raise ValueError(f"{key} has no matched editor attempt")
        if not record.get("board_sha256"):
            result[key] = None
            continue
        source = files(path)
        if source[".kicad_pcb"]!=record["board_sha256"]:
            raise ValueError(f"saved revision mismatch for {key}")
        result[key] = (path,source)
    return result


def run(out, exe, cli, script, workers):
    if any(not p.is_absolute() or not os.access(p,os.X_OK) for p in (exe,cli)):
        raise ValueError("supply absolute paths to trusted local executables")
    if workers<1 or not script.is_absolute() or not script.is_file():
        raise ValueError("supply positive workers and an absolute path to the trusted host")
    jobs = plans()
    peer = candidates(jobs)
    package, = exe.parent.parent.glob("lib/python*/site-packages/haslam_review-*.dist-info/RECORD")
    out.mkdir(parents=True)
    local = out/"review_trials.py"
    local.write_bytes(script.read_bytes())
    save(out/"plan.json",dict(schema="haslam.benchmark.peer/1",keys=list(jobs),
         starts_sha256=sha(Path("starts.json")),host_sha256=sha(local),
         record_sha256=sha(package),host_next=True,workers=workers,
         driver_sha256=sha(Path(__file__).with_name("driver8.py")),
         worker_priority=os.getpriority(os.PRIO_PROCESS,0),
         candidates={k:v[1] if v else None for k,v in peer.items()}))

    def task(key):
        run_one(key,jobs[key],out/key,exe,cli,short=True,peer=peer)

    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(task,jobs))


if __name__=="__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("python",type=Path)
    p.add_argument("cli",type=Path)
    p.add_argument("out",type=Path)
    p.add_argument("--script",type=Path,required=True)
    p.add_argument("--workers",type=int,default=1)
    args = p.parse_args()
    run(args.out,args.python,args.cli,args.script,args.workers)
