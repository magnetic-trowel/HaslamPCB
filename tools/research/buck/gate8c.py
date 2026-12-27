# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Multi-resolution review and independent reconstruction of the M7 limits."""
from pathlib import Path
import json
import numpy as np
from bench8c import LINES,TIERS,run,digest
from target8c import read,passive

# Absolute floors and relative tolerances for the two finest results.
ABS = np.array([0.,0.,.001,0.,0.,.00025,1.])
REL = np.array([.05,.05,.10,0.,.02,.05,0.])


def independently(item):
    """Reconstruct ratings and objectives without rules6.corner or aggregate."""
    if item['status']=='failed':
        return
    if len(item['points'])!=3 or {r['vin'] for r in item['points']}!=set(LINES):
        raise ValueError('missing corner')
    guards,objectives = [],[]
    for r in item['points']:
        m = r['metrics']
        vin = r['vin']
        temp = max(r['board_max_C'],*r['temperature_C'].values())
        if (abs(r['balance_W'])>=1e-4 or abs(r['thermal_W'])>=1e-8 or
                not 0<=r['residual_K']<.002 or not 0<r['duty']<1):
            raise ValueError('invalid balance or orbit')
        guards.extend([(m[4],.00005,.015),(m[3],.02,18.),(m[6],.005,2.4),(temp,.1,125.)])
        if len(r['capacitors'])!=6:
            raise ValueError('incomplete population')
        for i,c in enumerate(r['capacitors']):
            rms = m[7+i]
            output = i>=4
            line = np.abs(r['R_ohm'][i+2])
            offset = (line[0]+(0 if output else .045))*(5+m[0])/vin+line[-1]*5/3.32
            bound = (3.32 if output else vin)+offset+(rms+.005)/500000/c['C']
            guards += [(rms,.005,.5 if output else (.8 if i==0 else 1.2)),
                       (bound,.02,10. if output else 25.)]
        objectives.append([m[2]+sum(m[-8:]),m[4],temp])
    status = ('infeasible' if any(v-g>limit for v,g,limit in guards) else
              'unresolved' if any(v+g>limit for v,g,limit in guards) else 'feasible')
    if status!=item['status']:
        raise ArithmeticError('rating disagreement')
    np.testing.assert_allclose(item['values'],np.max(objectives,axis=0),rtol=1e-11)
    np.testing.assert_allclose(max(item['ratios'].values()),max((v+g)/l for v,g,l in guards))


def gate(first,last,a,b):
    """Require stable stresses at every line, even if the worst line moves."""
    if any(r['status']=='failed' for r in (first,last)):
        return 'unresolved',['solve']
    if first['status']==last['status']=='infeasible':
        return 'infeasible',['limits']
    flags = []
    if any(r['status']!='feasible' for r in (first,last)):
        flags.append('limit crossing')
    if a is None or b is None:
        flags.append('passive solve')
    else:
        flags.extend(k for k,error,limit in zip(
            ('R','L','pickup','area','loss','ripple','temperature'),abs(a-b),
            np.maximum(ABS,REL*abs(b)),strict=True) if error>limit)
    # Guard for the observed mesh shift on each line. A stable maximum
    # across the three lines can hide a change on an individual line.
    for v in LINES:
        x,y = [next(p for p in item['points'] if p['vin']==v) for item in (first,last)]
        from rules6 import corner,Limits
        from geometry7 import POP
        def utilization(p):
            checks = corner(p,POP,Limits())['checks']
            return np.array([(p['board_max_C']+.1)/125]+[
                checks[k]['interval'][1]/checks[k]['limit'] for k in sorted(checks)])
        if np.any(utilization(y)+abs(utilization(y)-utilization(x))>1):
            flags.append('stress uncertainty')
        def measurements(p):
            return np.array([p['onboard_W'],p['metrics'][4],max(p['board_max_C'],*p['temperature_C'].values())])
        change = abs(measurements(y)-measurements(x))
        if np.any(change>np.maximum(ABS[-3:],REL[-3:]*measurements(y))):
            flags.append('line sensitivity')
    return ('unresolved' if flags else 'stable'),sorted(set(flags))


def vector(r,item,field):
    if 'values' not in field or 'values' not in item:
        return None
    values = np.array([*field['values'],r['area'],*item['values']])
    if not np.isfinite(values).all() or min(values)<=0:
        raise ValueError('invalid objectives')
    return values


def review(out,r):
    path = out/(r['id']+'.field')
    data = json.loads(path.read_text())
    if data['id']!=r['id'] or data['sha256']!=r['sha256']:
        raise ValueError('changed field')
    items = {k:read(out,r,k) for k in TIERS if k in data}
    values = {k:vector(r,t,data[k]) for k,t in items.items()}
    for item in items.values():
        independently(item)
    last = 'deep' if 'deep' in items else 'check'
    prev = 'check' if last=='deep' else 'audit'
    status,flags = gate(items[prev],items[last],values[prev],values[last])
    return dict(status=status,flags=flags,tiers=items,fields=data,values=values,last=last)


def deepen(source,out,r):
    row = review(out,r)
    # Use the same finest level for every still-viable finalist, including
    # early passes. Retest near misses within five percent at either level.
    borderline = any(max(row['tiers'][k].get('ratios',{'failed':0}).values())<=1.05
                     for k in ('audit','check'))
    if row['last']=='deep' or (row['status']=='infeasible' and not borderline):
        return
    key,sha = r['id'],r['sha256']
    run(source,out,key,sha,['deep'])
    path = source/(key+'.kicad_pcb')
    data = row['fields']
    data['deep'] = passive(path,TIERS['deep'][0])
    if digest(path)!=sha:
        raise ValueError('changed deep board')
    (out/(key+'.field')).write_text(json.dumps(data,allow_nan=False))


if __name__=='__main__':
    import sys
    from concurrent.futures import ProcessPoolExecutor
    from target8c import controls,plan
    source,out = map(Path,sys.argv[1:3])
    rows = controls(source) if '--control' in sys.argv else plan(source,out)
    with ProcessPoolExecutor(2) as pool:
        jobs = [pool.submit(deepen,source,out,r) for r in rows]
        for job in jobs:
            job.result()
