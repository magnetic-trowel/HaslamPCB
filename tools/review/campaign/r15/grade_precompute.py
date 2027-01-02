# SPDX-License-Identifier: GPL-3.0-or-later
"""Fill each immutable DC packet once, before joint grid selection."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys
import time

import gates12 as gate
import run10


def precompute(work):
    active={}
    seen=set()
    with ProcessPoolExecutor(max_workers=2,max_tasks_per_child=1) as pool:
        while not (work/"primary-gates.csv").exists():
            for job in list(active):
                if active[job].done():
                    print("completed",active.pop(job).result(),flush=True)
            for done in sorted((work/"batches").glob("*/done")):
                if len(active)>=2:
                    break
                root=done.parent/"audit"
                for row,record in gate.frozen(root,root/"audit.json"):
                    job=record["job"]
                    if job in seen or (work/("both-"+row["board"])/"audit.json").exists():
                        continue
                    seen.add(job)
                    folder=root/job
                    if (folder/"dc.json").exists() or not gate.readpacket(folder/"native.json")["result"]["strict"]:
                        continue
                    active[job]=pool.submit(run10.job,row,record,root,"dc")
                    print("started",row["board"],job,flush=True)
                    if len(active)>=2:
                        break
            time.sleep(8)
        for f in active.values():
            print("completed",f.result(),flush=True)


if __name__=="__main__":
    precompute(Path(sys.argv[1]).resolve())
