# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""M8c. Independent line-corner sweeps on immutable KiCad boards."""
from concurrent.futures import ProcessPoolExecutor,as_completed
import json
from pathlib import Path
from time import perf_counter
import numpy as np
from bench86 import Job,condition,load_mesh,load,digest,POP
from rules6 import Limits,corner,aggregate,upper

LINES = (13.,11.,15.)
# Electrical span, thermal pitch, nominal integration step in ns.
TIERS = {'screen':(.95,.40,None),'audit':(.80,.20,.10),
         'check':(.65,.16,.075),'deep':(.55,.125,.05)}


def population(source):
    manifest = json.loads((source/'manifest.json').read_text())
    rows = []
    for s in manifest['seeds']:
        for i,r in enumerate(json.loads((source/f'{s}.json').read_text())):
            if (r['index']!=i or r['seed']!=s or r['drc']['sha256']!=r['sha256']
                    or r['drc']['violations'] or r['drc']['unconnected']):
                raise ValueError('invalid source evidence')
            rows.append(r)
    if len(rows)!=400 or any(len({r[k] for r in rows})!=400 for k in ['id','sha256']):
        raise ValueError('incomplete population')
    return rows


def assess(points):
    if len(points)!=3 or {r['vin'] for r in points}!=set(LINES):
        raise ValueError('incomplete line sweep')
    lim = Limits()
    checks = []
    for r in points:
        c = corner(r,POP,lim)
        t = r['board_max_C']
        c['checks']['board_C'] = dict(value=t,limit=lim.peak_C,
            interval=[t-lim.guard_C,t+lim.guard_C],status=upper(t,lim.guard_C,lim.peak_C))
        c['peak_C'] = max(t,c['peak_C'])
        checks.append(c)
    summary = aggregate(checks,POP)
    worst = {k:max(c['checks'][k]['interval'][1]/c['checks'][k]['limit'] for c in checks)
             for k in checks[0]['checks']}
    return dict(status=summary['status'],ratios=worst,
                values=[summary['objectives'][0],max(r['metrics'][4] for r in points),
                        summary['objectives'][1]],witness=[summary['witness']['board_W'],
                        max(points,key=lambda r:r['metrics'][4])['vin'],summary['witness']['peak_C']])


def evaluate(path,tier,*,full=False):
    start = perf_counter()
    span,pitch,step = TIERS[tier]
    fast = tier=='screen'
    mesh = condition(load_mesh(path,span))
    job = Job(mesh,load(path).outline[0],fast,pitch)
    setup = perf_counter()-start
    rows = []
    for v in LINES:
        r = job.point(v,'screen',step=step,reuse=fast)
        if full:
            r = job.point(v,'full',initial=r['state'],step=.05,reuse=False)
        r.pop('state')
        rows.append(r)
    summary = assess(rows)
    return dict(summary,points=rows,seconds=perf_counter()-start,setup=setup,
                faces=len(mesh.xyz),nodes=job.thermal.shape[1])


def run(source,out,key,sha,tiers):
    path = source/(key+'.kicad_pcb')
    if digest(path)!=sha:
        raise ValueError('changed board')
    for tier in tiers:
        dest = out/(key+'.'+tier)
        if dest.exists():
            saved = json.loads(dest.read_text())
            if (saved['sha256']!=sha or saved['tier']!=tier or saved['id']!=key
                    or tuple(saved['settings'])!=TIERS[tier]):
                raise ValueError('stale evidence')
            if saved['status']!='failed':
                continue
        t = perf_counter()
        try:
            result = evaluate(path,tier)
        except (ArithmeticError,ValueError,MemoryError,RuntimeError) as exc:
            result = dict(status='failed',reason=type(exc).__name__+' '+str(exc)[:90],
                          seconds=perf_counter()-t)
        if digest(path)!=sha:
            raise ValueError('changed during solve')
        dest.write_text(json.dumps(dict(result,id=key,sha256=sha,tier=tier,
                                        settings=TIERS[tier]),allow_nan=False))
    return [tier for tier in tiers if json.loads((out/(key+'.'+tier)).read_text())['status']=='failed']


def sweep(source,out,rows,tiers=('screen','audit'),workers=3):
    out.mkdir(exist_ok=True,parents=True)
    t = perf_counter()
    with ProcessPoolExecutor(workers) as pool:
        jobs = {pool.submit(run,source,out,r['id'],r['sha256'],
                            tiers if i%2 else tiers[::-1]):r['id'] for i,r in enumerate(rows)}
        for i,f in enumerate(as_completed(jobs),1):
            errors = f.result()
            if errors:
                print('failed',jobs[f],errors,flush=True)
            if i%20==0:
                print(i,round(perf_counter()-t),flush=True)


if __name__=='__main__':
    import sys
    src,out = map(Path,sys.argv[1:])
    sweep(src,out,population(src))
