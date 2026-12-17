# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exhaustive remeshing audit. Keep mesh drift separate from solver drift."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from loops10 import sample,field,write,digest
from auditloops10 import read,metrics
from pareto10 import shortlist


def select(rows,layers,method='screen'):
    result = set()
    for kind in {k.split('-')[0] for k in rows}:
        v = {k:metrics(r,method) for k,r in rows.items() if k.startswith(kind+'-')}
        result.update(shortlist(v,layers))
    return result


def refine(job):
    out,k,span,*mode = job
    screen = bool(mode and mode[0]=='screen')
    kind,i,_ = k.split('-')
    try:
        path = out/(k+'.kicad_pcb')
        sha = digest(path)
        result = dict(field(path,sample(kind,int(i))[3],screen,span),sha=sha)
        if digest(path)!=sha:
            raise ValueError('board changed during solve')
        write(out/(k+f'.{span:g}'+('.fast' if screen else '.ref')),result)
    except (ArithmeticError,RuntimeError,ValueError,MemoryError) as e:
        print(k,str(e)[:100],flush=True)


if __name__=='__main__':
    import sys
    out = Path(sys.argv[1])
    rows = read(out,int(sys.argv[2]))
    mode = sys.argv[4:] or ['full']
    if mode[0]=='adaptive':
        import json
        for key,row in rows.items():
            result = json.loads((out/(key+'.1.1.amr')).read_text())
            if row['sha']!=result['sha']:
                raise ValueError('stale adaptive screen')
            row['amr'] = result
        selected = select(rows,int(mode[1]),'amr')
    else:
        selected = select(rows,int(mode[0])) if mode[0].isdigit() else rows
    with ProcessPoolExecutor(2) as pool:
        list(pool.map(refine,[(out,k,float(sys.argv[3]),*mode) for k in sorted(selected)]))
