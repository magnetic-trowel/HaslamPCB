# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""One independently netlisted transient per saved layout, stratified by line and stress."""
from concurrent.futures import ThreadPoolExecutor
from itertools import combinations
from collections import Counter
from pathlib import Path
from time import perf_counter
import sys
from kit13 import read,save
from spice15 import check
from catalog13 import require
from board15 import file_hash


def measure(job):
    out,name,index,resolution = job
    board = read(out/(name+'.json'))
    require(file_hash(out/(name+'.kicad_pcb'))==board['sha'],'changed layout')
    direct = read(out/(name+'.cold'))
    if 'R' in direct:
        board.update(R=direct['R'],L=direct['L'])
    rows = direct['rows']
    r = rows[index%len(rows)]
    sample = check(board,r,resolution)
    control = dict(r,conduction_W=r['loss_W']-r['edge_W']-r.get('ac_increment_W',0))
    return dict(board=name,current_A=r.get('current_A',board['model']['io']),mode=r['mode'],vin=r['vin'],stress=r['stress'],kind=board['model']['kind'],
                sample=sample,reference={k:control[k] for k in sample})


def sweep(out,workers,resolution):
    start = perf_counter()
    names = read(out/'result.json')['names']
    with ThreadPoolExecutor(workers) as pool:
        rows = list(pool.map(measure,[(out,n,i,resolution) for i,n in enumerate(names)]))
    from math import isfinite
    if not rows or not all(isfinite(x['sample'][k]-x['reference'][k]) for x in rows for k in x['sample']):
        raise ValueError('empty or nonfinite SPICE sweep')
    errors = {k:max(abs(x['sample'][k]-x['reference'][k]) for x in rows) for k in rows[0]['sample']}
    order = {}
    for k in ('conduction_W','ripple_V','peak_A'):
        same = changed = 0
        for a,b in combinations(rows,2):
            if (a['vin'],a['stress'],a['current_A'])!=(b['vin'],b['stress'],b['current_A']):
                continue
            if (a['sample'][k]-b['sample'][k])*(a['reference'][k]-b['reference'][k])>0:
                same += 1
            else:
                changed += 1
        order[k] = dict(same=same,changed=changed)
    from audit15 import population_stamp
    result = dict(replay_stamp=population_stamp(out),max_abs=errors,order=order,count=len(rows),seconds=perf_counter()-start,
                  modes=Counter(x['mode'] for x in rows),resolution=resolution,rows=rows)
    save(out/'sweep.json',result)
    print(out.name,errors,order,flush=True)


if __name__=='__main__':
    sweep(Path(sys.argv[1]),int(sys.argv[2]),int(sys.argv[3]))
