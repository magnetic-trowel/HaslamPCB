# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Interleave the two hot paths on identical generated copper, with warmup."""
from time import perf_counter,process_time
from sys import argv
from pathlib import Path
import numpy as np
from kit13 import read,save
from cell18d import ports,field
from pair18d import field as flyfield,evaluate_board
from score18 import Project
from catalog13 import require


def sample(label,n,run):
    rows = []
    for i in [-1,*range(n)]:
        fn = run(max(i,0))
        row = {}
        vals = []
        for fast in (i%2==0,i%2!=0):
            cpu = process_time()
            t = perf_counter()
            v = fn(fast)
            row['fast' if fast else 'original'] = [perf_counter()-t,process_time()-cpu]
            vals.append(v)
        np.testing.assert_allclose(*vals,rtol=1e-11,atol=1e-15)
        if i>=0:
            row['delta'] = float(np.max(np.abs(vals[0]-vals[1])))
            rows.append(row)
    sums = {k:np.sum([r[k] for r in rows],axis=0).tolist() for k in ('original','fast')}
    print(label,sums,flush=True)
    return dict(samples=rows,seconds=sums)


def run(root):
    base = root/'cell'
    paths = list(read(base/'ledger.json').values())
    paths = [x for x in paths if 'board' in x][:8]
    def buck(i):
        b = paths[i]
        def calc(fast):
            f = field(base/b['board'],False,ports(b['part']),electrical_only=fast)
            return np.r_[f['R'],f['L']]
        return calc
    result = dict(electrical=sample('buck',len(paths),buck))
    base = root/'stepup'
    plans = read(base/'winding-plans.json')
    boards = read(base/'winding.json')
    keys = sorted([k for k,b in boards.items() if 'layout' in b],
                  key=lambda k:-len(boards[k]['alternatives']))[:6]
    def fly(i):
        key = keys[i]
        b = boards[key]
        plan = plans[key[0]]
        model = next(iter(plan['jobs'].values()))['model']
        f = flyfield(base/b['board'],model,b['units'],key[0] in 'tuvw',
                     0 if plan.get('ep') else b['series'],False)
        def calc(fast):
            proj = Project(f,False) if fast else None
            result = []
            for tag in b['alternatives']:
                x = plan['choices'][tag]
                a = evaluate_board(plan['jobs'][x['part']],[x['design']],b['layout'],f,projection=proj)['0']
                result.extend(a['metrics'].values() if 'metrics' in a else [-1.])
            require(result,'no choices')
            return np.array(result)
        return calc
    result['project'] = sample('flyback',len(keys),fly)
    save(root/'benchmark.json',result)


if __name__=='__main__':
    run(Path(argv[1]))
