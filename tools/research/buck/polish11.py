# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Local clock refinement after the global scan. Never used as a dominance bound."""
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from pathlib import Path
from time import perf_counter
import sys
from adaptive11 import merge
from clock11 import Board,grid,write
from replay11 import population,read


def neighbors(rows,axes,den,step):
    labels = set()
    for row in rows:
        for axis,(_,_,label) in row['robust']['drivers'].items():
            if axis not in axes or label=='nominal':
                continue
            if '-' in label:
                f,bits = label.split('-')
                i,n = map(int,f.split('/'))
                if den%n:
                    raise ValueError('non-nested grid')
                j = i*(den//n)
            else:
                j,bits = int(label[0])*den,label[1:]
            for x in (j-step,j+step):
                if 0<x<den:
                    labels.add(f'{x}/{den}-{bits}')
    return labels


def polish(rows,board,base,levels,axes):
    if levels<1 or not axes:
        raise ValueError('specify depth and objectives')
    den = base*(2**levels)
    domain = grid(den)
    visited = {k for k in domain if '/' in k and int(k.split('/')[0])%(2**levels)==0}
    result = deepcopy(rows)
    steps = []
    for level in reversed(range(levels)):
        while True:
            keys = neighbors(result,axes,den,2**level)-visited
            if not keys:
                break
            steps.append(sorted(keys))
            visited.update(keys)
            merge(result,board.batch([domain[k] for k in steps[-1]]))
    # Crossover interpolation on the log-frequency mesh can have several
    # extrema. Cover the whole clock slice of each limiting component card.
    if 'fc_Hz' in axes:
        while True:
            cards = {r['robust']['drivers']['fc_Hz'][2][-4:] for r in result
                     if 'fc_Hz' in r['robust']['drivers'] and r['robust']['drivers']['fc_Hz'][2]!='nominal'}
            keys = {k for k in domain if '/' in k and k[-4:] in cards}-visited
            if not keys:
                break
            steps.append(sorted(keys))
            visited.update(keys)
            merge(result,board.batch([domain[k] for k in steps[-1]]))
    return result,steps


def run(task):
    out,j,base,levels = task
    name = j[0].stem
    lazy = read(out/(name+'.lazy'))
    if lazy['sha']!=j[1] or not lazy['complete'] or any(r['cases']!=9*len(grid(base)) for r in lazy['rows']):
        raise ValueError('complete scan required')
    t = perf_counter()
    rows,steps = polish(lazy['rows'],Board(j,False),base,levels,{'ripple_V','fc_Hz'})
    write(out/(name+'.local'),dict(rows=rows,steps=steps,seconds=perf_counter()-t,
                                  sha=j[1],divisions=base*(2**levels)))


if __name__=='__main__':
    out,discrete,integrated = map(Path,sys.argv[1:4])
    boards = population(out,discrete,integrated)
    base = read(out/'seed.json')['divisions']
    with ProcessPoolExecutor(4) as pool:
        list(pool.map(run,[(out,boards[k],base,2) for k in ('i00-000-0','i00-000-1','p00-0','p07-1')]))
