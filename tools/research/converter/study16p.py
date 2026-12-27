# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Paired, counterbalanced wall-clock benchmark for packaged module search."""
import sys
from pathlib import Path
from study16d import timed
from joint16 import search,save,read,require
from stage15 import SPECS

ARMS = {'l':(8,'legacy'),'m':(9,'legacy'),'n':(10,'legacy'),
        'starts':(9,'starts'),'o':(9,'adaptive'),'hybrid':(8,'hybrid')}
SEEDS = (481019,481037,481049)
LIMIT = dict(boost=60,crossing=80)
WORKERS = 3
PROBLEMS = dict(boost=(5.95,9.15,1.12),crossing=(8.65,15.45,1.58))


def spec(rail):
    low,high,amps = PROBLEMS[rail]
    return dict(SPECS[rail],vin_V=[low,high],current_out_A=amps,
                load_cases=[[v,.77*amps] for v in (low,high)])


def pilot(root):
    root.mkdir(parents=True,exist_ok=True)
    from hybrid16p import Hybrid
    previous = Hybrid.prototype
    try:
        Hybrid.prototype = True
        run_pilot(root)
    finally:
        Hybrid.prototype = previous


def run_pilot(root):
    for rail in LIMIT:
        d = root/rail
        r,p = timed(lambda:search(dict(SPECS[rail],load_cases=[[v,SPECS[rail]['current_out_A']*.75] for v in SPECS[rail]['vin_V']]),d,seed=470011,budget=100,workers=3,
                            variants=4,relax=8,evaluation='hybrid',seconds=52))
        save(d/'timing.json',p)
        print(rail,len(r['records']),len(r['front']),flush=True)


def manifest():
    jobs = {}
    for i,seed in enumerate(SEEDS):
        for j,rail in enumerate(LIMIT):
            arms = list(ARMS)
            offset = (2*i+j)%len(arms)
            order = arms[offset:]+arms[:offset]
            for arm in order:
                level,policy = ARMS[arm]
                jobs[f'{rail}-{seed}-{arm}'] = dict(arm=arm,rail=rail,spec=spec(rail),
                    options=dict(seed=seed,batch=WORKERS,workers=WORKERS,seconds=LIMIT[rail],
                                 budget=256,variants=4,relax=level,evaluation=policy))
    return jobs


def run(root,names):
    root.mkdir(parents=True,exist_ok=True)
    jobs = manifest()
    path = root/'manifest.json'
    if path.exists():
        require(read(path)==jobs,'incompatible study directory')
    else:
        save(path,jobs)
    for name in names or jobs:
        d = root/name
        job = jobs[name]
        if (d/'timing.json').exists():
            require((d/'joint.json').exists(),'incomplete run')
            continue
        require(not d.exists(),'partial run requires a fresh directory')
        print('starting',name,flush=True)
        options = job['options'].copy()
        result,profile = timed(lambda:search(job['spec'],d,**options))
        save(d/'timing.json',dict(profile,limit_s=options['seconds']))
        print('finished',name,len(result['records']),len(result['front']),profile,flush=True)


if __name__=='__main__':
    if sys.argv[2:]==['pilot']:
        pilot(Path(sys.argv[1]))
    else:
        run(Path(sys.argv[1]),sys.argv[2:])
