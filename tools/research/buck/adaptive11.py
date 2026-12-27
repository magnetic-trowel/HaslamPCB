# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Lazy minimax selection. Only completed envelopes can certify dominance."""
from copy import deepcopy
from math import isfinite
from time import perf_counter
from pareto10 import prune
from clock11 import Board,grid,digest

SENSE = dict(loss_W='min',ripple_V='min',wide_V='min',peak_A='min',efficiency='max',
             max_C='min',cu_C='min',copper_W='min',
             headroom_A='max',phase_deg='max',gain_dB='max',fc_Hz='max',partial_USD='min')
POWER = dict(loss_W='min',ripple_V='min')
VIEWS = dict(power=POWER,protection=dict(POWER,headroom_A='max'),loop=dict(POWER,phase_deg='max',gain_dB='max'))


def vector(row,axes):
    if not axes or any(SENSE.get(k)!=v or v not in ('min','max') for k,v in axes.items()):
        raise ValueError('objective must follow its adverse envelope')
    m = dict(row['robust']['metrics'],partial_USD=row['partial_USD'])
    if any(m.get(k) is not None and not isfinite(m[k]) for k in axes):
        raise ValueError('nonfinite objective')
    if row['reasons'] or any(m.get(k) is None for k in axes):
        return None
    return [m[k] if v=='min' else -m[k] for k,v in axes.items()]


def fronts(archive,views):
    result = {}
    for name,axes in views.items():
        vectors = {k:v for k,row in archive.items() if (v:=vector(row,axes)) is not None}
        result[name] = {k:vectors[k] for k in sorted(prune(vectors))}
    return result


def dominated(rows,incumbents,views):
    """One strict witness per applicable view and option, or continue the board."""
    if not views:
        raise ValueError('no objectives')
    proof = {}
    for row in rows:
        witnesses = {}
        for name,axes in views.items():
            v = vector(row,axes)
            if v is None:
                continue
            for key,b in incumbents[name].items():
                if all(a<=x for a,x in zip(b,v,strict=True)) and b!=v:
                    witnesses[name] = key
                    break
            else:
                return None
        proof[row['key']] = witnesses
    return proof


def merge(rows,extra):
    """Missing measurements propagate. Extreme values keep their own witness."""
    for r,e in zip(rows,extra,strict=True):
        if r['key']!=e['key']:
            raise ValueError('mismatched options')
        r['cases'] += e['cases']
        r['reasons'] = sorted(set(r['reasons']+e['reasons']))
        old,new = r['robust'],e['robust']
        old['flags'] = sorted(set(old['flags']+new['flags']))
        for k,x in new['metrics'].items():
            y = old['metrics'][k]
            if x is None or y is None:
                old['metrics'][k] = None
                old['drivers'].pop(k,None)
            elif (x>y if SENSE[k]=='min' else x<y):
                old['metrics'][k] = x
                old['drivers'][k] = new['drivers'][k]


def refine(rows,remaining,divisions,views):
    """Bisect next to active extrema first, then cover untouched intervals."""
    axes = set().union(*views.values())
    targets = set()
    for r in rows:
        for k,(_,_,label) in r['robust']['drivers'].items():
            if k not in axes or label=='nominal':
                continue
            if '-' in label:
                frac,bits = label.split('-')
                j = int(frac.split('/')[0])
            else:
                j,bits = int(label[0])*divisions,label[1:]
            targets.add((j,bits))
    for step in (divisions>>i for i in range(1,divisions.bit_length())):
        focus = {f'{j+s}/{divisions}-{bits}' for j,bits in targets for s in (-step,step)}
        if focus & remaining:
            return sorted(focus & remaining)
    return sorted(remaining)


def screen(task):
    job,initial,incumbents,views,divisions = task
    start = perf_counter()
    path,sha,_,_ = job
    if digest(path)!=sha:
        raise ValueError('changed board')
    domain = grid(divisions)
    base = [s for k,s in domain.items() if '/' not in k]
    remaining = {k for k in domain if '/' in k}
    board = None
    if initial is None:
        board = Board(job,False)
        rows = board.batch(base)
    else:
        rows = deepcopy(initial)
    steps = []
    proof = None
    while remaining:
        proof = dominated(rows,incumbents,views)
        if proof is not None:
            break
        keys = refine(rows,remaining,divisions,views)
        steps.append(keys)
        if board is None:
            board = Board(job,False)
        merge(rows,board.batch([domain[k] for k in keys]))
        remaining.difference_update(keys)
    if digest(path)!=sha:
        raise ValueError('changed board')
    return dict(id=path.stem,sha=sha,rows=rows,steps=steps,proof=proof,
                complete=not remaining,seconds=perf_counter()-start)
