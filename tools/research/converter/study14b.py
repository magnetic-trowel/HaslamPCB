# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Two-rail M14b experiment. Repeat fresh search and audit every screened board."""
import argparse
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from kit13 import ROOT,read
from audit14 import prepare
from audit14b import models_for,summarize,replay
from search14 import search,verify,publish


def finish(out,workers):
    """Complete a staged search on its original, hash-checked boards."""
    models = models_for(out)
    records = [read(out/(k+'.json')) for k in read(out/'search.json')['names']]
    with ProcessPoolExecutor(workers) as pool:
        front = verify(out,pool,models,records)
    return publish(out,models,records,front)


def run(root,workers,target,seed):
    specs = read(ROOT/'rails14.json')
    for rail in ('industrial','core'):
        job = root/(rail+'-job')
        prepare(job,specs[rail])
        out = root/rail
        report = search(job,out,target=target,workers=workers,seed=seed)
        print(rail,report['recommendation'],flush=True)
        replay(out,workers)
        print(summarize(out)['fronts'],flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--workers',type=int,default=3)
    parser.add_argument('--layouts',type=int,default=200)
    parser.add_argument('--seed',type=int,default=2148800)
    args = parser.parse_args()
    run(args.root,args.workers,args.layouts,args.seed)
