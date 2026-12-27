# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Blind sequential replay against 256 independently solved material/part combinations."""
from pathlib import Path
from dataclasses import asdict
import json
import sys
import numpy as np
from explore11 import Explorer
from stress11 import PILOTS,PART,FAB,AXES,active,parameters,score,samples,jobs,read,write
from sample11 import manifest

BUDGETS = (8,16,32,64)


def trajectory(inputs,bounds,axes,observe,order,adaptive,seed):
    """No oracle calls on unselected rows. Reuse initial measurements across policies."""
    model = Explorer(bounds,seed)
    available = dict(enumerate(inputs))
    visited = []
    for n in range(max(BUDGETS)):
        if n<min(BUDGETS) or not adaptive:
            i = order[n]
        else:
            j = n-min(BUDGETS)
            axis = list(axes)[(j%(len(axes)+1))%len(axes)]
            row,_ = model.propose(axis,pool=list(available.values()),active=axes[axis],
                                   coverage=j%(len(axes)+1)==len(axes))
            i = next(k for k,x in available.items() if x==row)
        model.observe(available.pop(i),observe(i))
        visited.append(int(i))
    return visited


def holdout(archive,boards,out,repeats=8):
    processes,cards = samples(91107,4,64)
    if read(archive/'holdout.json')!=json.loads(json.dumps(manifest(processes,cards))):
        raise ValueError('unexpected draw set')
    bounds = {'fab_'+k:v for k,v in FAB.items()}|PART
    inputs = [{'fab_'+k:v for k,v in asdict(p).items()}|parameters(c) for p in processes for c in cards]
    records = []
    for name in PILOTS:
        d = boards[name][-1]
        data = []
        for j in range(len(processes)):
            r = read(archive/f'{name}.{j}.hold')
            if (r['sha']!=boards[name][1] or r['index']!=j or
                any([(p['card'],p['vin']) for p in r[m]['points']]!=[(c.label,15) for c in cards]
                    for m in ('adaptive','reference'))):
                raise ValueError('holdout mismatch')
            data.extend(zip(r['adaptive']['points'],r['reference']['points'],strict=True))
        def observe(i):
            return score([data[i][0]])
        keys = AXES[:4] if d.integrated else AXES
        axes = {k:active(d,k)|{'fab_'+s for s in FAB} for k in keys}
        for seed in range(repeats):
            order = np.random.default_rng(seed).permutation(len(inputs))
            for adaptive in (False,True):
                path = trajectory(inputs,bounds,axes,observe,order,adaptive,seed)
                # Only the independent uniform/KKT results enter reported gaps.
                y = [score([x[1]]) for x in data]
                for axis in axes:
                    values = np.array([r[axis] for r in y])
                    if not np.ptp(values):
                        continue
                    best = np.maximum.accumulate(values[path])
                    for n in BUDGETS:
                        gap = values.max()-best[n-1]
                        records.append(dict(board=name,seed=seed,adaptive=adaptive,n=n,axis=axis,
                                            gap=gap,relative=gap/np.ptp(values)))
    summary = []
    for n in BUDGETS:
        for adaptive in (False,True):
            v = [r['relative'] for r in records if r['n']==n and r['adaptive']==adaptive]
            summary.append(dict(n=n,adaptive=adaptive,mean=np.mean(v),max=max(v),hits=v.count(0.),count=len(v)))
    write(out/'blind.json',dict(summary=summary,rows=records))
    print(summary)


if __name__=='__main__':
    out,archive,discrete,integrated = map(Path,sys.argv[1:5])
    holdout(archive,{j[0].stem:j for j in jobs(discrete,integrated)},out)
