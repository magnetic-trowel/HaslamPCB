# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Adaptive electrothermal screening and selective uniform-mesh verification."""
from pathlib import Path
import math
import sys
from adaptfab11 import compare,samples,jobs,write,digest,manifest,options,geometry
from coupled11 import Coupled,sweep
from optimize11 import VIEWS,points,envelope,DIRECTIONS
from decide11 import project,resolve


def evaluate(j,processes,cards,pitch,fraction):
    """The screening path never assembles the uniform fine reference."""
    samples_by_mode = {'coarse':[],'adaptive':[]}
    stats = []
    for i,p in enumerate(processes):
        b = compare(j,p,cards,pitch=pitch,fraction=fraction,reference=False)
        for mode,rows in samples_by_mode.items():
            rows.extend((i,r) for r in points(b,j[-1],mode,cards))
        stats.append(dict(common=b['common'],**{m:{k:b[m][k] for k in ('nodes','seconds')}
                                                for m in samples_by_mode}))
    return [{j[0].stem+'/'+q.key:envelope(rows,q) for q in options(j[-1])}
            for rows in samples_by_mode.values()],stats


def verify_board(j,processes,cards,pitch):
    """Rebuild from the PCB. Independent QR, KKT, cotangent and uniform grid."""
    rows = []
    for i,p in enumerate(processes):
        b,a = geometry(j,p)
        solver = Coupled(b,b.thermal(True,pitch),j[-1],a,True)
        rows.extend((i,r) for r in sweep(solver,cards))
    if digest(j[0])!=j[1]:
        raise ValueError('changed board')
    return {j[0].stem+'/'+q.key:envelope(rows,q) for q in options(j[-1])}


def changes(a,b,targets):
    """Numerical budgets apply to envelope movement, never to design quality."""
    if a.keys()!=b.keys() or set(targets)-DIRECTIONS.keys() or any(
            not math.isfinite(v) or v<0 for v in targets.values()):
        raise ValueError('invalid resolution request')
    pending = {}
    for key in a:
        for axis,limit in targets.items():
            x,y = a[key]['metrics'].get(axis),b[key]['metrics'].get(axis)
            if x is None or y is None or abs(x-y)>limit:
                pending.setdefault(key,[]).append(axis)
    return pending


def search(boards,processes,cards,views,*,pitch=.6,fraction=.9,targets=None,finer=(),pilots=()):
    """Use common draws across boards. Report any remaining numerical issues."""
    tasks,coarse,adaptive,timing = {},{},{},{}
    targets = targets or {}
    changes({}, {}, targets)
    levels = (pitch,*finer)
    if (finer and not targets) or any(not 0<q<p for p,q in zip(levels,levels[1:])):
        raise ValueError('finer pitches must decrease and require numerical targets')
    if not views or not processes or not cards:
        raise ValueError('empty study')
    for j in boards:
        name = j[0].stem
        if name in tasks:
            raise ValueError('nonunique board name')
        tasks[name] = j
        (base,local),timing[name] = evaluate(j,processes,cards,pitch,fraction)
        coarse.update(base)
        adaptive.update(local)
    if not tasks:
        raise ValueError('empty population')
    def verify(name):
        return verify_board(tasks[name],processes,cards,pitch)
    pilots = sorted(set(pilots))
    final,review = resolve(coarse,adaptive,views,verify,pilots=pilots)
    requested = {k.split('/')[0] for k in changes(coarse,adaptive,targets)}
    checked = set().union(*review.values())
    for name in sorted(requested-checked):
        final.update(verify(name))
    unresolved = changes(adaptive,final,targets)
    history = {}
    # A check on the same nominal pitch does not establish spatial convergence.
    # Follow new entrants if reranking after a finer solve changes the front.
    while finer:
        leaders = {k.split('/')[0] for axes in views.values() for k in project(final,axes)['front']}
        pending = (leaders|requested|checked)-history.keys()
        if not pending:
            break
        for name in sorted(pending):
            history[name] = []
            prev = {k:v for k,v in final.items() if k.split('/')[0]==name}
            for spacing in finer:
                current = verify_board(tasks[name],processes,cards,spacing)
                delta = changes(prev,current,targets)
                history[name].append(dict(pitch=spacing,outside=delta,
                                          metrics={k:r['metrics'] for k,r in current.items()}))
                for key in prev:
                    unresolved.pop(key,None)
                unresolved.update(delta)
                final.update(current)
                if not delta:
                    break
                prev = current
    return dict(selection={k:project(final,axes) for k,axes in views.items()},views=views,
                samples=manifest(processes,cards),hashes={k:j[1] for k,j in tasks.items()},
                pitch=pitch,fraction=fraction,timing=timing,review=review,targets=targets,
                pilots=pilots,verified=sorted(requested|checked|set(history)),history=history,
                unresolved=unresolved,records=final,release=False)


if __name__=='__main__':
    out,discrete,integrated = map(Path,sys.argv[1:4])
    out.mkdir(exist_ok=True)
    write(out/'selection.json',search(jobs(discrete,integrated),*samples(),VIEWS))
