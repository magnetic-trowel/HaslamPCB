# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Cold live sequential selection without access to the precomputed outcomes."""
import sys
from time import perf_counter
from pathlib import Path
from dataclasses import asdict
import numpy as np
from pool11 import trajectory,PILOTS,PART,FAB,AXES,active,parameters,score,samples,jobs,read,write
from adaptfab11 import Coupled,geometry,local_mesh,run_points,digest


def live(j,seed,adaptive):
    procs,cards = samples(91107,4,64)
    bounds = {'fab_'+k:v for k,v in FAB.items()}|PART
    inputs = [{'fab_'+k:v for k,v in asdict(p).items()}|parameters(c) for p in procs for c in cards]
    keys = AXES[:4] if j[-1].integrated else AXES
    axes = {k:active(j[-1],k)|{'fab_'+s for s in FAB} for k in keys}
    models,seen = {},{}
    def observe(i):
        k,c = divmod(i,len(cards))
        if i in seen:
            raise ValueError('repeat')
        initial = None
        if k not in models:
            b,a = geometry(j,procs[k])
            solver = Coupled(b,b.thermal(),j[-1],a)
            _,initial,fields = run_points(solver,[cards[c]],lines=(15,))
            solver.thermal = local_mesh(solver.thermal,fields,.6,.9)
            models[k] = solver
        result = run_points(models[k],[cards[c]],initial,lines=(15,))[0]
        seen[i] = score(result['points'])
        return seen[i]
    order = np.random.default_rng(seed).permutation(len(inputs))
    start = perf_counter()
    if adaptive:
        path = trajectory(inputs,bounds,axes,observe,order,True,seed)
    else:
        path = list(map(int,order))
        for i in path:
            observe(i)
    elapsed = perf_counter()-start
    if digest(j[0])!=j[1]:
        raise ValueError('board changed')
    return dict(seconds=elapsed,path=path,builds=len(models))


def timing(out,archive,boards,seed=0):
    stats = {}
    for index,k in enumerate(PILOTS):
        data = {}
        for adaptive in (bool(index),not bool(index)):
            data['adaptive' if adaptive else 'exhaustive'] = live(boards[k],seed,adaptive)
        # Score discovery with the independent uniform thermal/KKT holdout.
        truth = []
        for i in range(4):
            r = read(archive/f'{k}.{i}.hold')
            if r['sha']!=boards[k][1] or r['index']!=i:
                raise ValueError('stale reference')
            truth.extend(score([x]) for x in r['reference']['points'])
        data['gap'] = {axis:max(v[axis] for v in truth)-max(truth[i][axis] for i in data['adaptive']['path'])
                       for axis in truth[0]}
        stats[k] = data
        print(k,data['adaptive']['seconds'],data['exhaustive']['seconds'],data['gap'],flush=True)
    write(out/'timepool.json',stats)


if __name__=='__main__':
    out,archive,discrete,integrated = map(Path,sys.argv[1:5])
    timing(out,archive,{j[0].stem:j for j in jobs(discrete,integrated)})
