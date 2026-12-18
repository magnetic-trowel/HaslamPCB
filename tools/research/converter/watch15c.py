# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Overlap blind replay and synthesis in separate workers on the same machine."""
from concurrent.futures import ProcessPoolExecutor,wait,FIRST_COMPLETED
from pathlib import Path
from time import sleep
import sys
from audit15b import replay


def stream(folder,workers):
    done = set()
    jobs = {}
    with ProcessPoolExecutor(workers) as pool:
        while True:
            finished = (folder/'result.json').exists()
            for p in sorted(folder.glob('b?????.json')):
                if len(jobs)>=workers:
                    break
                if p.stem in done or p.with_suffix('.cold').exists():
                    continue
                done.add(p.stem)
                jobs[pool.submit(replay,(folder,p.stem))] = p.stem
            if jobs:
                for future in wait(jobs,return_when=FIRST_COMPLETED).done:
                    name = jobs.pop(future)
                    try:
                        future.result()
                    except Exception as exc:
                        print('retry offline',name,str(exc)[:100],flush=True)
                if len(done)%10==0:
                    print(folder.name,len(done),flush=True)
            elif finished:
                return
            else:
                sleep(3)


if __name__=='__main__':
    for key in ('boost','crossing'):
        stream(Path(sys.argv[1])/key,int(sys.argv[2]))
