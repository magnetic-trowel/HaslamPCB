# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Counterbalanced, within-worker replay. The input is identical for every arm."""
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from sys import argv
from time import perf_counter
import numpy as np
from campaign18g import register,timed,read,save,ports,PARTS,require
from project18h import extract_ports
from reuse18i import extract
from board15 import file_hash


def pair(job):
    n,path,b,batch,reverse = job
    require(file_hash(path)==b['layout']['sha'],'geometry changed')
    drives = ports(PARTS[b['template']['part']])
    order = [0,3] if n%2==0 else [3,0]
    if n<batch:
        # Include the intermediate implementations on one full batch.
        order = [0,1,3,2]
        order = order[n%4:]+order[:n%4]
    if reverse:
        order.reverse()
    results = {}
    for stage in order:
        start = perf_counter()
        f = extract(path,drives,stage,n//batch) if stage else extract_ports(path,drives)
        results[str(stage)] = dict(seconds=perf_counter()-start,
            delta_R=float(abs(f['R']-b['R']).max()),delta_L=float(abs(f['L']-b['L']).max()),
            reuse=f.get('reuse'))
    return path.stem,results


def bench(root,workers,batches=4,*,reverse=False):
    base = root/'control'
    ledger = read(base/'ledger.json')
    batch = 4*len(read(base/'input.json')['screen'])
    jobs = [(i,base/b['board'],b,batch,reverse) for i,b in enumerate(ledger.values())
            if 'board' in b and i<batch*batches]
    def run():
        with ProcessPoolExecutor(workers,initializer=register) as pool:
            return dict(pool.map(pair,jobs))
    data,clock = timed(run)
    def summary(rows,stage):
        times = np.array([x[str(stage)]['seconds'] for x in rows])
        return dict(total_s=float(sum(times)),median_s=float(np.median(times)),
                    p95_s=float(np.quantile(times,.95)))
    rows = list(data.values())
    subset = [x for x in rows if '1' in x]
    paired = [summary(rows,s) for s in (0,3)]
    result = dict(clock=clock,count=len(rows),paired=paired,workers=workers,
        faster=sum(x['3']['seconds']<x['0']['seconds'] for x in rows),
        pilot_count=len(subset),pilot=[summary(subset,s) for s in range(4)],
        max_delta={k:max(y[k] for x in rows for y in x.values()) for k in ['delta_R','delta_L']})
    print(result,flush=True)
    suffix = '-reverse' if reverse else ''
    save(root/f'timing{suffix}.json',result)
    save(root/f'pairs{suffix}.json',data)


if __name__=='__main__':
    bench(Path(argv[1]),int(argv[2]),reverse='reverse' in argv)
