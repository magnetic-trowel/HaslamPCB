# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Add heat spreading after routing without changing any power escape or via."""
from dataclasses import replace
from time import perf_counter
from kit13 import read,save
from board15 import GEOSException,SubprocessError,Return,file_hash,load,emit,nets_for,require
from package15b import parts


def geometry(source,r):
    require(file_hash(source)==r['sha'],'stale layout')
    board = load(source)
    p = parts(r['model'])
    code = {n:i for i,n in enumerate(sorted(nets_for(p)),1)}
    def grid(x):
        return round((x-11)*10,5)
    tracks = []
    for t in board.tracks:
        require(t.mid is None,'unsupported arc')
        tracks.append((*map(grid,t.start),*map(grid,t.end),('F.Cu','B.Cu').index(t.layer),code[t.net],t.width))
    require(all(v.size==.6 and v.drill==.3 and v.type=='through' for v in board.vias),'via type')
    return p,(tracks,[(grid(v.x),grid(v.y),code[v.net]) for v in board.vias])


def wings(bus,extent):
    require(extent>0,'invalid spread')

    x,y = zip(*bus.outline)
    # Retain the guaranteed core while allowing clearances in the outer wings.
    lo,hi = max(11,min(y)-extent),min(59,max(y)+extent)
    outline = [(min(x),lo),(max(x),lo),(max(x),hi),(min(x),hi)]
    return replace(bus,outline=outline)


def grow(path,source,r,extent):
    p,lines = geometry(source,r)
    bus = Return(**r['distribution_bus'])
    spread = wings(bus,extent)
    meta = dict(net=bus.net,style='spread',extent=extent)
    result = emit(path,p,r['pos'],r['stack'],lines,meta,bus=bus,spread=spread)
    require(result['fills_mm2']>r['fills_mm2'],'no gain in area')
    after = geometry(path,dict(r,sha=result['sha']))[1]
    require(all(sorted(a)==sorted(b) for a,b in zip(lines,after)),'wiring changed')
    return dict(**result,pour=meta,distribution_bus=r['distribution_bus'])


def trial(task,adaptive=False):
    """Refill around existing routes. Each trial gets its own immutable geometry."""
    folder,parent,index,generation,extent,_ = task
    name = f'b{index:05}'
    r = read(folder/(parent+'.json'))
    start = perf_counter()
    try:
        g = grow(folder/(name+'.kicad_pcb'),folder/(parent+'.kicad_pcb'),r,extent)
        # Preserve the original pitch for modest spreads. For large areas,
        # budget interior elements in proportion to filled area / pitch^2.
        span = max(1.5,round((g['fills_mm2']/190)**.5,1))
        record = {key:r[key] for key in ('model','compensation','stack','width','seed')}
        record.update(name=name,generation=generation,parent=parent,spread_mm=extent,
                      span_mm=3.5 if adaptive else span,adaptive=adaptive,failures=[],route_s=perf_counter()-start,repair_seams=True,**g)
        save(folder/(name+'.route'),record)
        return record
    except SubprocessError:
        save(folder/(name+'.failed'),dict(errors=['KiCad DRC execution failed'],seconds=perf_counter()-start))
        return None
    except (ArithmeticError,ValueError,GEOSException,MemoryError) as exc:
        save(folder/(name+'.failed'),dict(errors=[str(exc)[:140]],seconds=perf_counter()-start))
        return None

def extend(task):
    from pipeline15b import solve
    r = trial(task)
    if r:
        return solve((task[0],r['name'],task[-1]))


def proposals(pool,parents,offset,generation,levels):
    from pipeline15b import summarize
    known = {n:pool[n]['metrics'] for n in summarize(pool)['protection']}
    for j,n in enumerate(parents):
        yield n,offset+j,generation,levels[j%len(levels)],known


def mutations(pool,parents):
    # Traverse selected parents once per extent, including their original trunks.
    spreads = {}
    for r in pool.values():
        if 'spread_mm' in r:
            spreads.setdefault(r['parent'],set()).add(r['spread_mm'])
    roots = dict.fromkeys(pool[n]['parent'] if 'spread_mm' in pool[n] else n for n in parents)
    for level in (48.,6.,16.,3.):
        for n in roots:
            if 'distribution_bus' in pool[n] and level not in spreads.get(n,()):
                yield n,level
