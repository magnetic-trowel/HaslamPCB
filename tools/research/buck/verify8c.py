# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Component-card audit on immutable hot routing networks, never a board release."""
import json
from pathlib import Path
from time import perf_counter
import numpy as np
from real8c import simulate,Corner
from bench8c import population,run,LINES
from target8c import read
from audit8c import skyline,match

AXES = ('loss_W','ripple_V','cap_A')
FAST,FULL,FINE = 128,512,1024
HIGH = Corner(fs=400e3,l_scale=.8,c_in=.9,c_out=.8,tempco=-.0015,
              qrr=8.2e-9,ac_excess=.0855,core=.024,iq=.006,rds=.0064,qg=17e-9,dcr=.0315)
LOW = Corner(fs=600e3,l_scale=1.2,c_in=1.1,c_out=1.2,tempco=.001,
             qrr=0,ac_excess=0,core=0)


def point(item,n,reference,c=Corner(),**options):
    if item['status']=='failed':
        raise ValueError('missing routing solution')
    if sorted(r['vin'] for r in item['points'])!=sorted(LINES):
        raise ValueError('missing line')
    try:
        points = [simulate(r,c,n,reference,**options) for r in item['points']]
    except ValueError as exc:
        if str(exc)!='outside capacitor temperature rating':
            raise
        return dict(blocked=str(exc))
    worst = {k:max(v[k] for v in points) for k in (*AXES,'wide_V','peak_A','fc_Hz')}
    for k in ('phase_deg','gain_dB'):
        worst[k] = min(v[k] if v[k] is not None else -1 for v in points)
    worst['pass_limits'] = bool(worst['ripple_V']<=.015 and worst['peak_A']<=2.4 and
        worst['phase_deg']>=45 and worst['gain_dB']>=6 and worst['fc_Hz']<=c.fs/10
        and all(v['crossings']==1 for v in points))
    return dict(worst,points=points)


def eligible(rows):
    return {k:[v[a] for a in AXES] for k,v in rows.items() if v.get('pass_limits')}


def selection(rows):
    # Conservative ripple shortlist. No use of the reference results.
    return {k for k,r in rows.items() if r.get('ripple_V',0)<=.018}


def targets(rows):
    return skyline(eligible(rows))|{k for k,r in rows.items()
                                   if abs(r.get('ripple_V',1)-.015)<=.0015}


def compare(rows,a,b):
    if len(rows)%2 or any(x['seed']!=y['seed'] for x,y in zip(rows[::2],rows[1::2])):
        raise ValueError('mispaired population')
    ids = sorted(k for k in a if 'blocked' not in a[k] and 'blocked' not in b[k])
    pairs = [(r['id'],s['id']) for r,s in zip(rows[::2],rows[1::2])
             if r['id'] in ids and s['id'] in ids]
    stats = {}
    for name in (*AXES,'wide_V','phase_deg','peak_A'):
        delta = [abs(a[k][name]/b[k][name]-1) for k in ids]
        def direction(table):
            return np.sign([table[j][name]-table[i][name] for i,j in pairs])
        stats[name] = dict(relative_p50_p95_max=np.percentile(delta,[50,95,100]).tolist(),
                           correct=int(sum(direction(a)==direction(b))))
    chosen = selection(a)
    return dict(valid=len(ids),pairs=len(pairs),errors=stats,selected=len(chosen),
                changes=[k for k in a if a[k].get('pass_limits')!=b[k].get('pass_limits')],
                raw=match(eligible(a),eligible(b)),
                rescored=match(eligible({k:b[k] for k in chosen}),eligible(b)),
                missed=sorted(set(eligible(b))-chosen))


def sweep(source,out):
    rows = population(source)
    samples = {tier:{r['id']:read(out,r,tier) for r in rows} for tier in ('screen','audit')}
    ids = list(samples['screen'])
    result,seconds = {},{}
    for name,tier,n,ref in [('fast','screen',FAST,False),('cached','audit',FAST,False),
                            ('full','audit',FULL,True)]:
        point(samples[tier][ids[0]],n,ref)
        start = perf_counter()
        result[name] = {k:point(samples[tier][k],n,ref) for k in ids}
        seconds[name] = perf_counter()-start
        print(name,seconds[name],len(eligible(result[name])),flush=True)
    summary = {k:compare(rows,result[k],result['full']) for k in ('fast','cached')}
    checks = targets(result['full'])|targets(result['fast'])|targets(result['cached'])
    summary.update(seconds=seconds,targets=sorted(checks),front=sorted(skyline(eligible(result['full']))))
    (out/'components.json').write_text(json.dumps(dict(summary=summary,records=result),allow_nan=False))
    print(summary['front'],len(checks),flush=True)
    return summary


def refine(source,out):
    # Do not race the numerical-control workers on shared cache files.
    from concurrent.futures import ProcessPoolExecutor
    checks = json.loads((out/'components.json').read_text())['summary']['targets']
    with ProcessPoolExecutor(2) as pool:
        jobs = [pool.submit(run,source,out,r['id'],r['sha256'],['check','deep'])
                for r in population(source) if r['id'] in checks]
        for job in jobs:
            if job.result():
                raise ArithmeticError('incomplete refinement')


if __name__=='__main__':
    import sys
    source,out = map(Path,sys.argv[1:3])
    if '--refine' in sys.argv:
        refine(source,out)
    else:
        sweep(source,out)
