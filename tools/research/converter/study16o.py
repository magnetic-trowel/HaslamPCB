# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Paired, counterbalanced wall-clock benchmark for packaged module search."""
import sys
from pathlib import Path
from study16d import timed
from joint16 import search,save,read,require
from stage15 import SPECS

ARMS = {'l':(8,'legacy'),'m':(9,'legacy'),'n':(10,'legacy'),
        'starts':(9,'starts'),'o':(9,'adaptive')}
SEEDS = (314159,271828,161803)
LIMIT = dict(boost=65,crossing=90)
WORKERS = 3
PROBLEMS = dict(boost=(5.85,9.45,1.13),crossing=(8.55,15.35,1.57))


def spec(rail):
    low,high,amps = PROBLEMS[rail]
    return dict(SPECS[rail],vin_V=[low,high],current_out_A=amps,
                load_cases=[[v,.76*amps] for v in (low,high)])


def manifest():
    jobs = {}
    for i,seed in enumerate(SEEDS):
        for j,rail in enumerate(LIMIT):
            arms = list(ARMS)
            offset = (2*i+j)%len(arms)
            order = arms[offset:]+arms[:offset]
            if (i+j)%2:
                order.reverse()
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
    run(Path(sys.argv[1]),sys.argv[2:])
