# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched process and component study on archived M11 designs."""
import sys
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor
from time import perf_counter
from corners11 import jobs,write,digest
from fab11 import Fabricated,BUILDS


def worker(task):
    out,j,index,mode = task
    path,sha,stack,d = j
    if digest(path)!=sha:
        raise ValueError('changed PCB')
    t = perf_counter()
    try:
        domain = Fabricated(path,d,BUILDS[index])
        model = domain.thermal()
        setup = perf_counter()-t
        if mode=='geometry':
            return
        from coupled11 import compare
        result = compare(domain,model,d,BUILDS[index],mode)
        if digest(path)!=sha:
            raise ValueError('board changed')
        result.update(sha=sha,setup=setup,board=path.stem,index=index,release=False)
        write(out/f'{path.stem}.{index}.{mode}',result)
        print(path.stem,index,round(perf_counter()-t,2),flush=True)
    except Exception as e:
        print('FAILED',path.stem,index,type(e).__name__,str(e)[:150],flush=True)
        return path.stem,index


if __name__=='__main__':
    out,discrete,integrated = map(Path,sys.argv[1:4])
    mode = sys.argv[4]
    if mode not in ('geometry','fast','pair','direct'):
        raise ValueError('invalid mode')
    out.mkdir(exist_ok=True)
    tasks = [(out,j,i,mode) for j in jobs(discrete,integrated) for i in range(len(BUILDS))]
    if '--retry' in sys.argv:
        tasks = [t for t in tasks if not (out/f'{t[1][0].stem}.{t[2]}.{mode}').exists()]
    with ProcessPoolExecutor(4) as pool:
        failures = list(filter(None,pool.map(worker,tasks)))
    if failures:
        raise RuntimeError(failures)
