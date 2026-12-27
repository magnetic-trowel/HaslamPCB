# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Screen every layout, then pay for convergence only on plausible candidates."""
from concurrent.futures import ProcessPoolExecutor,as_completed
from time import perf_counter
from pathlib import Path
import json
from bench8c import population,run
from target8c import queued,target,read
from gate8c import review,deepen

# Numerical regression case and a prior ripple crossover pair. These
# controls must be rechecked regardless of their current ranking.
SENTINELS = {'v0125-0','v0144-0','v0144-1'}


def selected(out,r):
    return r['id'] in SENTINELS or queued(read(out,r,'screen'))


def candidate(source,out,r):
    key = r['id']
    run(source,out,key,r['sha256'],['screen'])
    if not selected(out,r):
        return key,'screened out'
    target(source,out,key,r['sha256'])
    deepen(source,out,r)
    return key,review(out,r)['status']


def search(source,out,workers=3):
    start = perf_counter()
    out.mkdir(parents=True,exist_ok=True)
    rows = population(source)
    result = {}
    with ProcessPoolExecutor(workers) as pool:
        jobs = [pool.submit(candidate,source,out,r) for r in rows]
        for j,job in enumerate(as_completed(jobs),1):
            key,status = job.result()
            result[key] = status
            if j%20==0:
                print(j,round(perf_counter()-start),flush=True)
    (out/'search.json').write_text(json.dumps(result,sort_keys=True))


if __name__=='__main__':
    import sys
    search(*map(Path,sys.argv[1:]))
