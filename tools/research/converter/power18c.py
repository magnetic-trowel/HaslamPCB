# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Search individual capacitors, primary-side flyback regulation and host geometry."""
from concurrent.futures import ProcessPoolExecutor
from collections import Counter
from pathlib import Path
from random import Random
from subprocess import SubprocessError
import numpy as np
from kit13 import save,read
from provider18 import MODEL,prune,require
from supply18c import FLY,select,card
from bank18b import reference,windings,tuning
from score18 import Project,evaluate,AXES
from assembly18c import components,field,route

OBJECTIVES = list(AXES)+['excursion_V','bank_units','neck_mm','max_share']


def prepare(spec,*,model_only=False):
    choice = select(spec)
    require(FLY in choice['candidates'],'no supported primary-side flyback')
    m = reference(read(MODEL),'LT8302')
    p = card(FLY)['params']
    m['controller'].update(iq_mA=p['active_uA']['typ']*.001,ron_ohm=p['high_side_mohm']['typ']*.001,
        max_peak_A=p['current_limit_A']['typ'],min_peak_A=p['burst_peak_A']['typ'])
    m['feedback']['sense_mA'] = 0.
    m['clock_kHz'] = [p['clock_kHz']['typ']]
    m['sleep_uA'] = p['quiescent_uA']['typ']
    m['basis'] = 'LT8302 electrical envelope. Internal compensation unknown. C1210 derating assumed.'
    j = dict(request=spec,model=m,selection=choice)
    if model_only:
        return j
    options = {}
    for w in windings(m):
        for n in (2,3,4):
            ds = []
            for z in m['clamps_V']:
                if z<=spec['vout_V']+.4:
                    continue
                cap = dict(m['capacitors'],output_uF=n*100*(.35 if spec['vout_V']>8 else .65),
                           output_esr_ohm=.008/n)
                d = dict(cap=cap,units=n,winding=w,clock_Hz=m['clock_kHz'][0]*1000,clamp_V=z)
                try:
                    d['control'] = tuning(j,d)
                except ValueError:
                    continue
                ds.append(d)
            if ds:
                options[f"{w['construction']}/{n}"] = ds
    require(options,'no controllable winding')
    return j,options


def evaluate_board(j,ds,b,f,direct=False,*,projection=None):
    proj = projection or Project(f,direct)
    results = {}
    for i,d in enumerate(ds):
        cap = dict(d['cap'],output_esr_ohm=.008*float(f['weights']@f['weights']))
        try:
            m,rows = evaluate(j,dict(d,cap=cap),proj,b['area_mm2'],steps=40 if direct else 10)
        except ValueError as exc:
            results[str(i)] = dict(reason=str(exc))
            continue
        m.update(max_share=float(abs(f['weights']).max()),neck_mm=b['quality']['neck_mm'])
        results[str(i)] = dict(metrics=m,rows=rows)
    return results


def work(task):
    path,seed,j,key,ds,parent = task
    n = ds[0]['units']
    rng = Random(seed)
    center = rng.choice([38,39,40,41,42])
    host = j['request'].get('host') or dict(
        seam=[[center-1,10],[center,18],[center,52],[center+1,60]],
        keepouts=[[[18,12],[24,12],[19,18]],[[55,58],[62,52],[62,58]]],
        ports=dict(J1=[14,rng.randint(23,47)],J2=[66,rng.randint(22,48)]))
    gap = j['request'].get('corridor_mm',4.)
    p = components(n,j['request']['vout_V'],ds[0]['winding']['construction'])
    try:
        b = route(path,p,host,gap,seed,rng.choice([.6,1.,1.6,2.2,3.]),parent,seed%3!=0)
        f = field(path,j['model'],n)
        solved = evaluate_board(j,ds,b,f)
        return dict(board=path.name,key=key,host=host,gap=gap,layout=b,weights=f['weights'].tolist(),
                    alternatives={i:{k:v for k,v in s.items() if k!='rows'} for i,s in solved.items()})
    except (ValueError,ArithmeticError,MemoryError,SubprocessError) as exc:
        return dict(reason=str(exc)[:150])


def search(out,spec,count,workers,seed):
    j,options = prepare(spec)
    out.mkdir(parents=True,exist_ok=False)
    save(out/'input.json',dict(job=j,options=options,seed=seed,count=count))
    ledger,scores = {},{}
    keys = list(options)
    with ProcessPoolExecutor(workers) as pool:
        for offset in range(0,count,8):
            tasks = []
            front = sorted(prune(scores))
            for i in range(offset,min(count,offset+8)):
                key,parent = keys[i%len(keys)],None
                if front and i%2:
                    best = min(front,key=lambda k:scores[k][(i//2)%len(OBJECTIVES)])
                    elite = ledger[best.split(':')[0]]
                    parent = elite['layout']['pos']
                    if i%4==1:
                        key = elite['key']
                tasks.append((out/f'h{i:04d}.kicad_pcb',seed+i,j,key,options[key],parent))
            for task,b in zip(tasks,pool.map(work,tasks)):
                tag = task[0].stem
                ledger[tag] = b
                for i,x in b.get('alternatives',{}).items():
                    if 'metrics' in x:
                        scores[tag+':'+i] = [x['metrics'][a] for a in OBJECTIVES]
            save(out/'ledger.json',ledger)
    result = dict(front=sorted(prune(scores),key=lambda k:scores[k]),assignments=len(scores),
                  axes=OBJECTIVES,failures=Counter(x['reason'] for x in ledger.values() if 'reason' in x),
                  rejected=Counter(x['reason'] for b in ledger.values() for x in b.get('alternatives',{}).values()
                                   if 'reason' in x),release=False)
    save(out/'summary.json',result)
    return result
