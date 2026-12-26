# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Repeat solved spreads with a fixed magnetic budget, including all line points."""
from concurrent.futures import ProcessPoolExecutor
from time import perf_counter,sleep
from pathlib import Path
import sys
from kit13 import read,save
from board15 import file_hash,require,GEOSException
from broad15b import extract,simulate
from switch15 import metrics


def evaluate(task,*,retry=False,plane=False):
    root,name,grant = task
    dest = root/(name+('.plane' if plane else '.retrymesh' if retry else '.adaptive'))
    r = read(root/(name+'.json'))
    path = root/(name+'.kicad_pcb')
    require(r['sha']==file_hash(path),'changed board')
    if dest.exists():
        require(read(dest)['sha']==r['sha'] and read(dest)['grant']==grant,'changed experiment')
        return
    t = perf_counter()
    result = dict(sha=r['sha'],grant=grant)
    try:
        f = extract(path,r['model'],span=3.5*(2**.5 if retry else 1),adaptive=True,grant=grant,repair_seams=True,
                    resolved_mm=1.5 if plane else 0.)
        result.update(history=f['mesh_history'],faces=f['faces'])
        rows = simulate(r['model'],f,[1.25,1.],retry_transition=True)
        result.update(metrics=metrics(rows),copper_W=max(x['copper_W'] for x in rows),
                      diagnostic=any(x.get('transition_unresolved') for x in rows))
    except (ArithmeticError,ValueError,MemoryError,RuntimeError,GEOSException) as exc:
        result['failure'] = str(exc)[:100]
    save(dest,dict(**result,seconds=perf_counter()-t))


def backtrack(task):
    evaluate(task,retry=True)


def plane_only(task):
    evaluate(task,plane=True)


def recover(folder,names,workers):
    jobs = [(folder,n,4<<30) for n in names
            if read(folder/(n+'.adaptive')).get('failure')=='nonpositive diffusion time']
    with ProcessPoolExecutor(workers) as pool:
        list(pool.map(backtrack,jobs))
        second = [job for job in jobs if read(folder/(job[1]+'.retrymesh')).get('failure')=='nonpositive diffusion time']
        list(pool.map(plane_only,second))


if __name__=='__main__':
    root = Path(sys.argv[1])
    with ProcessPoolExecutor(int(sys.argv[2])) as pool:
        while True:
            finished = (root/'result.json').exists()
            names = [p.stem for p in sorted(root.glob('b?????.json'))
                     if not p.with_suffix('.adaptive').exists() and 'spread_mm' in read(p)]
            for j,_ in enumerate(pool.map(evaluate,[(root,n,4<<30) for n in names]),1):
                if j%25==0:
                    print('adaptive',j,flush=True)
            if finished:
                break
            sleep(2)
