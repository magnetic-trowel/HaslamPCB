# SPDX-License-Identifier: GPL-3.0-or-later
"""Overlap unique child FV jobs with the primary lane. No solver/rule changes."""
from concurrent.futures import ProcessPoolExecutor,wait,FIRST_COMPLETED
from pathlib import Path
import sys
import time
import cProfile
import pstats

import grade21
import run10
import dc10
import gates12 as g
import lock10 as l
import dispatch12 as dispatch


def measure(row,record,root,profile):
    if not profile:return run10.job(row,record,root,"dc")
    timer=cProfile.Profile()
    result=timer.runcall(run10.job,row,record,root,"dc")
    with (root/"fv-profile.txt").open("w") as f:
        pstats.Stats(timer,stream=f).strip_dirs().sort_stats("cumtime").print_stats(45)
        pstats.Stats(timer,stream=f).strip_dirs().sort_stats("tottime").print_stats(25)
    return dict(result,profiled=True)


def run(work,board):
    root=work/("edit-"+board)
    parent=work/("both-"+board)
    if (l.sha(work/"plan/fieldplan.json")!=grade21.PLAN or
            l.digest(g.pin(work/"plan"))!=grade21.HEADER):raise ValueError("plan")
    if (root/"history/fv").exists() or (root/"dc-timing.json").exists():
        raise ValueError("already dispatched")
    if not (root/"history/native/0000.json").exists():raise ValueError("native pending")
    seen={rec["job"] for _,rec in g.frozen(parent,parent/"audit.json")}
    todo=[]
    for row,rec in g.frozen(root,root/"audit.json"):
        job=rec["job"]
        if job in seen:continue
        seen.add(job)
        old=g.readpacket(root/job/"native.json")
        if old["job"]!=job:raise ValueError("wrong input")
        if not old["result"]["strict"]:continue
        if (root/job/"dc.json").exists():raise ValueError("unexpected cached solution")
        todo.append((row,rec))
    header=dict(receiver=l.sha(root/"audit.json"),parent=l.sha(parent/"audit.json"),
                script=l.sha(__file__),run=l.sha(run10.__file__),dc=l.sha(dc10.__file__))
    active={}
    done={}
    start=time.perf_counter()
    receipt=root/"prefill.json"
    def save():
        g.save(receipt,dict(binding=header,elapsed_s=time.perf_counter()-start,jobs=done))
    if receipt.exists():raise ValueError("previous run")
    print("new",len(todo),"strict FV jobs",flush=True)
    save()
    with ProcessPoolExecutor(max_workers=4,max_tasks_per_child=1) as pool:
        while todo or active:
            while todo and len(active)<4 and dispatch.free()>=5700+450*len(active):
                row,rec=todo.pop(0)
                active[pool.submit(measure,row,rec,root,not active and not done)]=rec["job"]
            if not active:
                time.sleep(10)
                continue
            for f in wait(active,timeout=8,return_when=FIRST_COMPLETED)[0]:
                job=active.pop(f)
                verdict=f.result()
                if g.readpacket(root/job/"dc.json")["job"]!=job:raise ValueError("unbound DC")
                done[job]=dict(**verdict,packet=l.sha(root/job/"dc.json"))
                print(job[:10],verdict["seconds"],flush=True)
                save()


if __name__=="__main__":
    run(Path(sys.argv[1]).resolve(),sys.argv[2])
