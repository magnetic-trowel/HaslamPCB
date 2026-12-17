# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Holdout generation using archived manufacturing controls to choose parents."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
import sys
from catalog9b import Choice
from corners11 import jobs
from optimize11 import collect
from check11 import brute
from buildstudy11 import worker
from searchfab11 import parents,search,job,child,source,read,write,BUILDS,VIEWS


def holdout(root,discrete,integrated,recheck=False):
    out = root/'children'
    out.mkdir(exist_ok=True)
    controls = {m:read(root/('lazy.'+m)) for m in ('fast','direct')}
    views = dict(thermal=VIEWS['thermal'])
    selected = [parents(v['archive'],views,dict(discrete=1,integrated=1),0)
                for v in controls.values()]
    if selected[0]!=selected[1] or len(selected[0])!=2:
        raise ValueError('parent disagreement')
    children = []
    for i,k in enumerate(selected[0]):
        base = source(out,discrete,integrated,k.split('/')[0])
        parent = controls['fast']['archive'][k]
        if base['sha']!=parent['sha']:
            raise ValueError('parent mismatch')
        d = Choice(**parent['choice'])
        c = (read(out/f'g00-{i}.child') if recheck else
             child((out,f'g00-{i}',k,base,d,950000+100*i)))
        if c['parent']!=k:
            raise ValueError('changed parents')
        if c.get('failed'):
            raise RuntimeError(c['errors'])
        children.append(job(out,c))
    tasks = [(out,j,i,'pair') for j in children for i in range(len(BUILDS))]
    if not recheck:
        with ProcessPoolExecutor(2) as pool:
            if any(pool.map(worker,tasks)):
                raise ValueError('child study failed')
    checks = {}
    for method,v in controls.items():
        r = search(children,views,initial=v['archive'],method=method,order=(1,0,2),
                   provider=lambda j,i:read(out/f'{j[0].stem}.{i}.pair'))
        checks[method] = dict(front=r['fronts']['thermal'],visited=r['visited'])
    all_rows = collect(root,jobs(discrete,integrated),'direct')[0] | collect(out,children,'direct')[0]
    exhaustive = brute({k:r['metrics'] for k,r in all_rows.items() if not r['reasons']},views['thermal'])
    if any(set(r['front'])!=exhaustive for r in checks.values()):
        raise ValueError('child front mismatch')
    write(out/'holdout.json',dict(parents=selected[0],checks=checks,release=False))
    print(selected[0],checks['fast']['visited'],[k for k in checks['fast']['front'] if k.startswith('g')])


if __name__=='__main__':
    holdout(*map(Path,sys.argv[1:4]),recheck='--recheck' in sys.argv)
