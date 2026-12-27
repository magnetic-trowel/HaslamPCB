# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Add width-only variants of the finalists without replacing their parents."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from time import perf_counter
import sys
from kit13 import read,save
from stage15 import WIDTHS
from package15b import parts
from board15 import Return,emit,SubprocessError,GEOSException
from route15c import reinforce
from catalog13 import require


def candidate(task):
    from pipeline15b import solve
    out,parent,index,generation,limit = task
    start = perf_counter()
    name = f'b{index:05}'
    r = read(out/(parent+'.json'))
    p = parts(r['model'])
    try:
        lines = reinforce(out/(parent+'.kicad_pcb'),r,p,limit)
        bus = Return(**r['distribution_bus']) if r.get('distribution_bus') and r['pour'] else None
        from spread15e import wings
        spread = wings(bus,r['spread_mm']) if 'spread_mm' in r else None
        geometry = emit(out/(name+'.kicad_pcb'),p,r['pos'],r['stack'],lines,r['pour'],bus=bus,spread=spread)
        if spread:
            geometry.update(spread_mm=r['spread_mm'],span_mm=r['span_mm'],adaptive=r.get('adaptive',False),
                            resolved_mm=r.get('resolved_mm',0.))
        if 'distribution_bus' in r:
            geometry['distribution_bus'] = r['distribution_bus']
        record = {key:r[key] for key in ('model','compensation','stack','pour','seed')}
        record.update(name=name,parent=parent,generation=generation,width=limit,failures=[],
                      route_s=perf_counter()-start,repair_seams=r.get('repair_seams',False),reinforced=True,**geometry)
        save(out/(name+'.route'),record)
    except (ArithmeticError,ValueError,GEOSException,SubprocessError,MemoryError) as exc:
        save(out/(name+'.failed'),dict(errors=[str(exc)[:140]],seconds=perf_counter()-start))
        return None
    return solve((out,name,{}))


def polish(out,workers):
    from pipeline15b import publish,summarize
    t = perf_counter()
    result = read(out/'result.json')
    require('reinforcement' not in result,'already reinforced')
    h = read(out/'input.json')
    require(h['routing'].get('incremental'),'requires package evolution with incremental routing')
    limit = max(h['routing']['widths'] or WIDTHS)
    parents = sorted(set(result['fronts']['protection']) | set(result['operating_fronts']['protection']))
    pool = {n:read(out/(n+'.json')) for n in result['names']}
    seen = {r['copper'] for r in pool.values()}
    gen = len(result['history'])
    jobs = [(out,n,result['attempts']+j,gen,limit) for j,n in enumerate(parents)]
    added = []
    with ProcessPoolExecutor(workers) as executor:
        for r in executor.map(candidate,jobs):
            if r and r['copper'] not in seen:
                pool[r['name']] = r
                added.append(r['name'])
                seen.add(r['copper'])
    result['attempts'] += len(jobs)
    result['history'].append(dict(generation=gen,unique=len(pool),attempts=result['attempts']))
    result['reinforcement'] = dict(parents=parents,added=added,limit_mm=limit,
            original=result['recommendation'],seconds=perf_counter()-t)
    winner = max((r for r in pool.values() if not r['witness']),key=lambda r:r['metrics']['efficiency'])
    result.update(names=list(pool),fronts=summarize(pool),winner=winner['name'],metrics=winner['metrics'])
    if added:
        result['seconds'] += result['control_and_export_s']+result['reinforcement']['seconds']
        save(out/'result.json',result)
        return publish(out)
    result['seconds'] += result['reinforcement']['seconds']
    save(out/'result.json',result)
    return result


if __name__=='__main__':
    for root in sys.argv[2:]:
        print(polish(Path(root),int(sys.argv[1]))['reinforcement'])
