# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Cadence and fixed-overhead sensitivity on matched buck copper."""
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from pathlib import Path
from sys import argv
from collections import Counter
import numpy as np
from kit13 import read, save
from supply18c import ADI, card, device
from run18c import normalize
from buck18c import AXES_C, devices, layout, state, evaluate, field, drives, DRIVES, require, prune, timed
from guards18c import measure

DD = ('LTC3409EDD#PBF','LTC3409AEDD#PBF')
# LPS3015 family, max DCR and 10% saturation current, Coilcraft table.
COILS = {2.2:(.110,2.),3.3:(.130,1.4),4.7:(.200,1.1)}


def bom(part,v,u):
    a = card(part)['params']
    ref = a['reference_V']['typ']
    top = round(180000*(v/ref-1),-2)
    p = devices(ADI,top,True)
    if part in DD:
        p['U1'] = device(part,'FB GND VIN VIN GND SW VIN GND GND'.split(),[3.7,3.1])
        p['C3']['value'] = '10pF'
    coil = f'LPS3015-{round(u*10)}2MRC'
    p['L1'].update(package=coil,value=coil)
    return p,top


def ports(part):
    if part==ADI:
        return drives(part)
    mapping = {'U1.1':'U1.3','U1.2':'U1.9','U1.5':'U1.6'}
    return [[tuple(mapping.get(t,t) for t in edge) for edge in group] for group in DRIVES]


@lru_cache(1024)
def reference(part,v,amp,top,ref):
    return state(part,v,amp,top,np.zeros((4,4)),option=dict(uH=ref,dcr=COILS[ref][0]))


def options(spec,part,top,u):
    a = card(part)['params']
    lo,hi = spec['vin_V']
    require(a['vin_V']['min']<lo and hi<=a['vin_V']['max'] and
            spec['rated_W']/spec['vout_V']<=a['output_limit_A']['max'],'outside rating')
    require(any(s['count'] for s in card(part)['stock']),'no stock')
    ref = 4.7 if part==ADI else 2.2
    out = {}
    for v in (lo,(lo+hi)/2,hi):
        for x in spec['profile']:
            power = x['power_W']
            base = reference(part,v,power/spec['vout_V'],top,ref)
            out[v,power] = dict(uH=u,dcr=COILS[u][0],reference=base)
    return dict(spec,options=out)


def score(s,b,f,part,u):
    p,top = bom(part,s['vout_V'],u)
    m,rows = evaluate(options(s,part,top,u),part,top,b,f)
    require(m['margin_V']>=0 and max(x['peak'] for x in rows)<COILS[u][1],'supply or saturation')
    m['trip_margin_A'] = min(r['headroom_A'] for r in rows)
    for key in ('event_only_W','wake_only_W'):
        m[key] = max(sum((r['loss_W']-r['extra_W']+r['packet'][key])*r['fraction']
                         for r in rows if r['input_V']==v) for v in (*s['vin_V'],sum(s['vin_V'])/2))
    return dict(part=part,uH=u,top_ohm=top,metrics=m,states=rows)


def routed(task):
    path,s,part,seed,parent = task
    p,_ = bom(part,s['vout_V'],4.7 if part==ADI else 2.2)
    failures = []
    for retry in range(3):
        try:
            k = seed+retry*1000003
            pour = dict(net='GND',radius=8) if k%2 else None
            b = layout(path,k,0,parent if not retry else None,devices=p,pour=pour)
            b['quality'] = measure(path,{'VIN','GND','SW','OUT'},bool(pour))
            f = field(path,False,ports(part),electrical_only=True)
        except (ValueError,ArithmeticError) as exc:
            failures.append(str(exc))
            continue
        result = {}
        for chip in ([ADI] if part==ADI else DD):
            for u in COILS:
                try:
                    result[chip+str(u)] = score(s,b,f,chip,u)
                except (ValueError,ArithmeticError) as exc:
                    result[chip+str(u)] = dict(reason=str(exc))
        return dict(layout=b,board=path.name,part=part,alternatives=result,retries=failures)
    return dict(reason=failures[-1],retries=failures)


def run(base,s,count,workers,seed):
    base.mkdir(parents=True,exist_ok=False)
    save(base/'input.json',dict(spec=s,count=count,seed=seed))
    ledger,scores = {},{}
    with ProcessPoolExecutor(workers) as pool:
        for start in range(0,count,8):
            batch = []
            eligible = {k:v for k,v in scores.items() if ledger[k.split(':')[0]]['alternatives'][
                k.split(':')[1]]['metrics']['trip_margin_A']>=0}
            front = sorted(prune(eligible),key=eligible.get) if eligible else []
            for i in range(start,min(count,start+8)):
                for prefix,part in [('A',ADI),('B',DD[0])]:
                    parents = [key.split(':')[0] for key in front if key.startswith(prefix)]
                    parent = ledger[parents[i%len(parents)]]['layout']['pos'] if parents and i%3==1 else None
                    batch.append((base/f'{prefix}{i:04d}.kicad_pcb',s,part,seed+i,parent))
            for task,b in zip(batch,pool.map(routed,batch)):
                k = task[0].stem
                ledger[k] = b
                for tag,x in b.get('alternatives',{}).items():
                    if 'metrics' in x:
                        scores[k+':'+tag] = [x['metrics'][a] for a in AXES_C]
            print(start,len(scores),Counter(b['reason'] for b in ledger.values() if 'reason' in b),flush=True)
    save(base/'ledger.json',ledger)
    require(scores,'no feasible layouts')
    save(base/'summary.json',dict(front=sorted(prune(scores),key=scores.get),release=False))


if __name__=='__main__':
    s = normalize(read(Path(__file__).with_name('cell18b.json')))
    out = Path(argv[1])
    _,clock = timed(lambda:run(out,s,*map(int,argv[2:])))
    save(out/'clock.json',clock)
