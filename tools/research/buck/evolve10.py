# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Seed, select, mutate, and independently audit two-layer buck layouts."""
from concurrent.futures import ProcessPoolExecutor,as_completed
from dataclasses import asdict
from pathlib import Path
from random import Random
from time import perf_counter
from hashlib import sha256
import json
import numpy as np
from catalog9b import Choice,build
from search9b import evaluate,fixtures,write
from feedback9b import extract,inspect
from diffusion import cycle_field,reduce
from place10 import place,mutate
from maze10 import route,render

BAND = 78e6
AXES = ('loss_W','filtered_V','length_mm','vias')
STAGES = ('integrated','discrete')


def score(path,d,fast,*,span=None):
    start = perf_counter()
    field = extract(path,d,span or (2.0 if fast else 1.5),band=BAND,solver=cycle_field if fast else reduce)
    setup = perf_counter()-start
    cases = [dict(id=b['id'],points=[dict(p,**field) for p in b['points']]) for b in fixtures()]
    result = evaluate(d,build(d),cases,80 if fast else 128,not fast)
    return dict(seconds=perf_counter()-start,setup=setup,modes=len(field['routing'][1].tau),
                **{k:result[k] for k in ('loss_W','filtered_V','wide_V','peak_A','reasons')})


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def recover(parts,pos,t,wide,errors,robust=True):
    first = None
    for attempt in range(4):
        reserve = robust and attempt%2==1
        step = attempt//2 if robust else attempt
        try:
            return route(parts,pos,t+step*10000000,wide,first,reserve=reserve)
        except ValueError as e:
            if not str(e).startswith('unrouted '):
                raise
            errors.append(str(e))
            if not robust or reserve:
                first = str(e).split()[1]
    return None


def family(out,d,stage,generation,index,parent,robust):
    start = perf_counter()
    name = f'{stage[0]}{generation:02d}-{index:03d}'
    dest = out/(name+'.json')
    parts = build(d)
    seed = 1000000*(1+STAGES.index(stage))+10000*generation+index*100
    rng = Random(seed)
    stack = ('thin' if index%4==0 else 'standard') if not parent else parent['stack']
    wide = rng.choice([.55,.65,.75,.85])
    narrow = rng.choice([.32,.4,.48])
    errors = []
    for trial in range(18):
        t = seed+trial
        try:
            pos = mutate(parts,parent['pos'],t) if parent else place(parts,t)
        except ValueError as e:
            if str(e) not in ('no legal mutation','no legal placement'):
                raise
            errors.append(str(e))
            continue
        routed = recover(parts,pos,t,wide,errors,robust)
        if not routed:
            continue
        tracks,vias = routed
        rows = []
        try:
            for side,width in enumerate((narrow,wide)):
                key = name+f'-{side}'
                path = out/(key+'.kicad_pcb')
                traces = [(*item[:-1],min(width,item[-1])) for item in tracks]
                path.write_text(render(parts,pos,stack,traces,vias))
                warnings = inspect(path,parts,stack)
                length = sum(abs(x-u)+abs(y-v) for x,y,u,v,*_ in traces)/10
                rows.append(dict(id=key,sha256=digest(path),width=width,library_warnings=warnings,
                                 length_mm=length,vias=len(vias),segments=len(traces)))
            for side in (trial%2,1-trial%2):
                r = rows[side]
                r['screen'] = score(out/(r['id']+'.kicad_pcb'),d,True)
        except (ValueError,MemoryError,ArithmeticError,RuntimeError) as e:
            errors.append(type(e).__name__+' '+str(e)[:110])
            continue
        result = dict(id=name,seed=t,generation=generation,choice=asdict(d),stack=stack,
                      parent=parent['id'] if parent else None,pos=pos,rows=rows,errors=errors,
                      seconds=perf_counter()-start)
        write(dest,result)
        return result
    raise RuntimeError((name,errors[-6:]))


def select(pool,count):
    # Penalties are screen-only. Keep multiple parents and one representative
    # per placement so a narrow/wide sibling pair cannot crowd out both slots.
    candidates = {}
    for item in pool:
        for r in item['rows']:
            v = r['screen']
            penalty = max(0,v['filtered_V']/.015-1)+len(set(v['reasons'])-{'filtered ripple'})
            candidates[r['id']] = [v['loss_W'],v['filtered_V'],r['length_mm'],r['vias'],penalty]
    keys = sorted(candidates)
    values = np.array([candidates[k] for k in keys])
    ranks = np.argsort(np.argsort(values[:,:4],axis=0,kind='stable'),axis=0,kind='stable')/len(keys)
    weights = [[.45,.4,.1,.05],[.7,.2,.05,.05],[.2,.7,.05,.05],[.2,.2,.3,.3]]
    selected = []
    while len(selected)<count:
        cost = ranks @ weights[len(selected)%len(weights)]+values[:,-1]
        i = next(i for i in np.argsort(cost) if keys[i][:-2] not in selected)
        selected.append(keys[i][:-2])
    return [next(r for r in pool if r['id']==k) for k in selected]


def inputs(root):
    report = json.loads((root/'search.json').read_text())
    result = {}
    for stage in STAGES:
        options = []
        for k in report['fronts'][stage]:
            data = json.loads((root/k/'circuit.json').read_text())
            d = Choice(**data['choice'])
            if d.key!=k or d.stage!=stage or data['parts']!=json.loads(json.dumps(build(d))):
                raise ValueError('M9 circuit mismatch')
            options.append(d)
        if not options:
            raise ValueError('empty architecture')
        result[stage] = options
    return result


def evolve(root,out,count=20,generations=3,workers=3,robust=True):
    if count<4 or generations<1 or count>99:
        raise ValueError('invalid population')
    out.mkdir(parents=True,exist_ok=True)
    options = inputs(root)
    config = dict(count=count,generations=generations,options={s:[d.key for d in ds] for s,ds in options.items()})
    manifest = out/'run.json'
    if robust:
        config['passive_retry'] = True
    if manifest.exists() and json.loads(manifest.read_text())!=config:
        raise ValueError('incompatible run')
    write(manifest,config)
    families = {s:[] for s in STAGES}
    with ProcessPoolExecutor(workers) as executor:
        for g in range(generations):
            jobs = []
            for stage in STAGES:
                parents = select(families[stage],count//3) if g else []
                for i in range(count):
                    # One in five slots remains independent exploration.
                    parent = parents[(i-1)%len(parents)] if parents and i%5 else None
                    choices = options[stage]
                    d = Choice(**parent['choice']) if parent else choices[(i+g)%len(choices)]
                    path = out/f'{stage[0]}{g:02d}-{i:03d}.json'
                    if path.exists():
                        item = json.loads(path.read_text())
                        if (item['choice']!=asdict(d) or item['parent']!=(parent and parent['id']) or
                            any(digest(out/(r['id']+'.kicad_pcb'))!=r['sha256'] for r in item['rows'])):
                            raise ValueError('stale family')
                        families[stage].append(item)
                    else:
                        jobs.append(executor.submit(family,out,d,stage,g,i,parent,robust))
            for task in as_completed(jobs):
                item = task.result()
                families[item['choice']['stage']].append(item)
                print(item['id'],len(item['errors']),round(item['seconds'],1),flush=True)
    return families


if __name__=='__main__':
    import sys
    evolve(*map(Path,sys.argv[1:3]),robust='--control' not in sys.argv)
