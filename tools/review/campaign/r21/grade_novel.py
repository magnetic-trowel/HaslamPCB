# SPDX-License-Identifier: GPL-3.0-or-later
"""Start novel probes while exact controls are still grading on the same support."""
from concurrent.futures import ProcessPoolExecutor, wait, FIRST_COMPLETED
from pathlib import Path
import sys
import time

import grade21
import dispatch12 as d
from dispatch12 import g,l,p


def run(work,study):
    parent={"edit-"+b:"both-"+b for b in grade21.BOARDS}[study]
    root=work/study
    prior=work/parent
    folder=work/"plan"
    if l.sha(folder/"fieldplan.json")!=grade21.PLAN or l.digest(g.pin(folder))!=grade21.HEADER:
        raise ValueError("wrong plan")
    for src in (root,prior):
        if not (src/"history/support/0000.json").is_file():
            raise ValueError("wait for support")
    if (root/"history/field").exists() or list(root.glob("fieldjobs-*.json")):
        raise ValueError("already dispatched")
    controls={r["job"] for _,r in g.frozen(prior,prior/"audit.json")}
    start=time.perf_counter()
    receipt=root/"warm-exclusive.json"
    if receipt.exists():
        raise ValueError("already started")
    stamp={k:l.sha(path) for k,path in dict(dispatch=d.__file__,probe=p.__file__,gates=g.__file__,
        warm=__file__,plan=folder/"fieldplan.json",manifest=root/"manifest.json",audit=root/"audit.json",
        controls=prior/"audit.json").items()}
    held,tasks=d.tasks(root,folder,())
    if held:
        raise ValueError("expected a fresh study")
    queue=[t for t in tasks if t[-1][-2]["job"] not in controls]
    if not queue or len(queue)>=len(tasks):
        raise ValueError("expected shared and novel work")
    pending={}
    done={}
    workers=2
    def log():
        g.save(receipt,dict(code=stamp,memory_mib=7168,workers=workers,jobs=done,elapsed_s=time.perf_counter()-start))
    print("novel",len(queue),"all",len(tasks),flush=True)
    log()
    with ProcessPoolExecutor(max_workers=workers,max_tasks_per_child=1) as pool:
        while pending or queue:
            while queue and len(pending)<workers:
                room=min(7168-sum(v for _,v in pending.values()),d.free()-4096)
                idx=next((k for k,t in enumerate(queue) if -t[1]<=room),None)
                if idx is None:
                    break
                _,neg,label,job=queue.pop(idx)
                pending[pool.submit(d.physical,job)]=(label,-neg)
            if not pending:
                if all(-item[1]>7168 for item in queue):
                    raise MemoryError("unserviceable pitch")
                time.sleep(10)
                continue
            for f in wait(pending,return_when=FIRST_COMPLETED)[0]:
                label,reserved=pending.pop(f)
                report=f.result()
                done[label]=dict(status="measured",predicted_mib=reserved,**report)
                log()
                print(len(done),label[:8],report["result"],flush=True)


if __name__=="__main__":
    run(Path(sys.argv[1]).resolve(),sys.argv[2])

