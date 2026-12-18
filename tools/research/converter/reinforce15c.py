# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Constant-width-ceiling reinforcement of a saved population, independent DC audit."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from time import perf_counter
import sys
import numpy as np
from board15 import emit,SubprocessError,GEOSException
from package15b import parts
from route15c import reinforce
from compare15c import dc
from kit13 import read,save


def measure(job):
    root,dest,rail,n = job
    folder = root/rail
    saved = read(folder/(n+'.json'))
    m = saved['model']
    record = dict(rail=rail,name=n,kind=m['kind'],stack=saved['stack'],width=saved['width'],
                  pour=saved['pour'],original_s=saved['route_s'])
    path = dest/(rail+n+'.kicad_pcb')
    try:
        p = parts(m)
        t = perf_counter()
        lines = reinforce(folder/(n+'.kicad_pcb'),saved,p,saved['width'])
        record['grow_s'] = perf_counter()-t
        emit(path,p,saved['pos'],saved['stack'],lines,saved['pour'])
        record['route_s'] = perf_counter()-t
        record['new'] = dc(path,m)
        # Reference extraction comes from the unreduced circulation basis.
        ref = read(folder/(n+'.cold'))
        if ref['sha']!=saved['sha']:
            raise RuntimeError('stale reference')
        R = np.array(ref['R'])
        ratio = m['vo']/min(m['lines'])
        on = np.array([ratio,1.,ratio,0.,ratio])
        off = on.copy()
        off[3] = ratio
        record['old'] = 1000*((ratio-1)*(on @ R @ on)+off @ R @ off)/ratio
    except (ArithmeticError,ValueError,GEOSException,SubprocessError,MemoryError) as e:
        record['failure'] = str(e)[:90]
    save(dest/(rail+n+'.json'),record)
    return record


if __name__=='__main__':
    root,dest = map(Path,sys.argv[1:3])
    dest.mkdir(parents=True,exist_ok=True)
    jobs = []
    for rail in ('boost','crossing'):
        for i,n in enumerate(read(root/rail/'result.json')['names']):
            if not (dest/(rail+n+'.json')).exists():
                jobs.append((i,rail,n))
    with ProcessPoolExecutor(int(sys.argv[3])) as pool:
        for i,x in enumerate(pool.map(measure,[(root,dest,k,n) for _,k,n in sorted(jobs)])):
            if i%20==0:
                print(i,x,flush=True)
