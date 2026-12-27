# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Evolve actual placements and widths using completed robust envelopes."""
from dataclasses import asdict
from pathlib import Path
from time import perf_counter
from concurrent.futures import ProcessPoolExecutor
import json
import sys
from clock11 import Choice,build,digest,write,exhaustive
from adaptive11 import vector,fronts
from seeds11 import advance
from pareto10 import diversify
from evolve10 import mutate,recover,render,inspect
from pour10 import corridor,fill,route


def parents(archive,views,count,offset):
    """Rotate objective sets, then select distinct boards by layer and crowding."""
    result = []
    for stage,n in count.items():
        subset = {k:r for k,r in archive.items() if r['choice']['stage']==stage}
        for j in range(n):
            for shift in range(len(views)):
                axes = list(views.values())[(offset+j+shift)%len(views)]
                v = {k:x for k,r in subset.items() if (x:=vector(r,axes)) is not None}
                if v:
                    selected = diversify(v,{k:k for k in v},1)[0]
                    result.append(selected)
                    def family(k):
                        name = k.split('/')[0]
                        return name if name.startswith('g') else name.rsplit('-',1)[0]
                    subset = {k:r for k,r in subset.items() if family(k)!=family(selected)}
                    break
            else:
                break
    return result


def source(out,discrete,integrated,name):
    if name.startswith('g'):
        return json.loads((out/(name+'.child')).read_text())
    root = integrated if name.startswith('i') else discrete
    base = json.loads((root/(name.rsplit('-',1)[0]+'.json')).read_text())
    side = next(v for v in base.get('pair',base.get('rows')) if v['id']==name)
    return dict(pos=base['pos'],stack=base['stack'],width=side.get('width',base.get('width')),
                half=side.get('half'),sha=side.get('sha',side.get('sha256')))


def child(task):
    out,name,parent,base,d,seed = task
    start = perf_counter()
    path = out/(name+'.kicad_pcb')
    parts,stack = build(d),base['stack']
    errors = []
    for trial in range(36):
        t = seed+trial
        width = round(max(.32,min(1.1,base['width']+(-.12,.12)[t%2])),3)
        half = None
        try:
            pos = mutate(parts,base['pos'],t) if trial<18 else base['pos']
            if d.integrated:
                routes = recover(parts,pos,t,width,errors)
                if routes is None:
                    continue
                tracks,vias = routes
                path.write_text(render(parts,pos,stack,tracks,vias))
                warnings = inspect(path,parts,stack)
            else:
                half = (2.7,3.1,3.5)[t%3]
                first = errors[-1].split()[1] if errors and errors[-1].startswith('unrouted ') else None
                tracks,vias = route(parts,pos,t,width,first,reserve=bool(t%2),plane=corridor(pos,3.6))
                _,warnings = fill(path,d,(pos,tracks,vias),half,stack)
        except ValueError as e:
            errors.append(str(e)[:180])
            continue
        data = dict(id=name,parent=parent,parent_sha=base['sha'],seed=t,pos=pos,width=width,
                    stack=stack,half=half,choice=asdict(d),sha=digest(path),warnings=warnings,
                    errors=errors,seconds=perf_counter()-start)
        write(out/(name+'.child'),data)
        return data
    return dict(id=name,parent=parent,errors=errors,failed=True)


def job(out,data):
    return out/(data['id']+'.kicad_pcb'),data['sha'],data['stack'],Choice(**data['choice'])


def breed(out,discrete,integrated,generations=2):
    seed = json.loads((out/'seed.json').read_text())
    archive = {}
    for name in seed['ids']:
        item = json.loads((out/(name+'.lazy')).read_text())
        if item['sha']!=source(out,discrete,integrated,name)['sha']:
            raise ValueError('stale seed')
        if item['complete']:
            archive.update({name+'/'+r['key']:r for r in item['rows']})
    history = []
    with ProcessPoolExecutor(4) as pool:
        for g in range(generations):
            start = perf_counter()
            selected = parents(archive,seed['views'],dict(discrete=4,integrated=2),g)
            if not selected:
                raise ValueError('no eligible parents')
            tasks = [(out,f'g{g:02d}-{i}',k,source(out,discrete,integrated,k.split('/')[0]),
                      Choice(**archive[k]['choice']),910000+10000*g+100*i) for i,k in enumerate(selected)]
            children = list(pool.map(child,tasks))
            batch = [(job(out,c),None) for c in children if not c.get('failed')]
            advance(out,pool,archive,batch,seed['views'],seed['divisions'])
            history.append(dict(parents=selected,ids=[j[0].stem for j,_ in batch],
                                failed=[c for c in children if c.get('failed')],wall=perf_counter()-start))
            write(out/'generations.json',history)
    write(out/'selection.json',dict(views=seed['views'],divisions=seed['divisions'],
          fronts={name:sorted(points) for name,points in fronts(archive,seed['views']).items()},
          release=False))


def control(out):
    history = json.loads((out/'generations.json').read_text())
    div = json.loads((out/'seed.json').read_text())['divisions']
    with ProcessPoolExecutor(4) as pool:
        list(pool.map(exhaustive,[(out,job(out,json.loads((out/(name+'.child')).read_text())),div)
                                  for g in history for name in g['ids']]))


if __name__=='__main__':
    if '--control' in sys.argv:
        control(Path(sys.argv[1]))
    else:
        breed(*map(Path,sys.argv[1:4]))
