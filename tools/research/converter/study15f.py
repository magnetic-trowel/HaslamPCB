# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Blind numerical replay of the first M15e adaptive mesh for every solved spread."""
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
import sys
from time import perf_counter
from kit13 import read,save
from board15 import require,file_hash
from package15b import drives
from broad15b import extract,simulate,BAND
from switch15 import metrics
from field12d import project
from kernel12d import magnetic
from energy15f import preflight,guard,corrected


def trial(task):
    folder,out,n = task
    dest = out/(n+'.json')
    r = read(folder/(n+'.json'))
    before = read(folder/(n+'.adaptive'))
    path = folder/(n+'.kicad_pcb')
    require(file_hash(path)==r['sha']==before['sha'],'stale control')
    if dest.exists():
        require(read(dest)['sha']==r['sha'],'stale trial')
        return
    expected = before.get('failure')
    require(expected in (None,'nonpositive diffusion time'),'unexpected baseline')
    result = dict(name=n,sha=r['sha'],failed=bool(expected))
    def kernel(mesh,cache):
        result.update({k:v for k,v in preflight(mesh).items() if k not in ('triangles_mm','nets')})
        start = perf_counter()
        g = magnetic(mesh)
        result['kernel_s'] = perf_counter()-start
        def compare(h,mass):
            t = perf_counter()
            try:
                guard(h,mass)
                result['old_guard'] = 'pass'
            except ArithmeticError as exc:
                result['old_guard'] = str(exc)
            result['old_guard_s'] = perf_counter()-t
        def replay(g,check):
            project(mesh,drives(r['model']['kind']),4.2,{},band=BAND,grant=4<<30,
                    kernel=lambda *_:g,energy_check=check)
        t = perf_counter()
        try:
            replay(g,compare)
            result['baseline'] = 'pass'
        except ArithmeticError as exc:
            result['baseline'] = str(exc)
        result['baseline_s'] = perf_counter()-t
        require(result['baseline']==(expected or 'pass'),'original spectrum changed')
        if expected:
            narrow = {}
            trial_g = g.copy()
            try:
                corrected(mesh,trial_g,narrow,8,.75)
                replay(trial_g,guard)
                narrow['status'] = 'pass'
            except ArithmeticError as exc:
                narrow['status'] = str(exc)
            del trial_g
            result['narrow'] = narrow
        corrected(mesh,g,result,10,.45)
        return g
    try:
        f = extract(path,r['model'],span=3.5,repair_seams=True,adaptive=True,
                    assembly=dict(kernel=kernel,energy_check=guard))
        result.update(status='pass',faces=f['faces'],cycles=f['cycles'],modes=f['modes'])
        result['metrics'] = metrics(simulate(r['model'],f,[1.25,1.],retry_transition=True))
    except (ArithmeticError,MemoryError) as exc:
        result['error'] = str(exc)
        result.setdefault('status','rejected')
    require('old_guard' in result,'incomplete diagnostic')
    save(dest,result)


if __name__=='__main__':
    folder,out = map(Path,sys.argv[1:3])
    out.mkdir(exist_ok=True,parents=True)
    paths = sorted(folder.glob('b?????.adaptive'),key=lambda p:('failure' not in read(p),p.stem))
    with ProcessPoolExecutor(int(sys.argv[3])) as pool:
        for i,_ in enumerate(pool.map(trial,[(folder,out,p.stem) for p in paths]),1):
            if i%10==0:
                print(i,flush=True)
