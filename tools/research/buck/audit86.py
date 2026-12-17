# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Compare independent buck solves and replay uncertainty-aware ranking."""
from pathlib import Path
from collections import Counter
import csv
import json
import numpy as np
from geometry7 import digest
from audit84 import compare,direction,protect,frontier,oracle
from audit85 import metrics,FIELDS
from gallery85 import write


def population(source,out):
    rows = []
    for s in json.loads((source/'manifest.json').read_text())['seeds']:
        pair = json.loads((source/f'{s}.json').read_text())
        for i,r in enumerate(pair):
            b = json.loads((out/(r['id']+'.json')).read_text())
            if (b['id']!=r['id'] or r['index']!=i or r['seed']!=s or
                    b['sha256']!=r['sha256'] or digest(source/(r['id']+'.kicad_pcb'))!=r['sha256']):
                raise ValueError('stale pair')
            c = json.loads((out/(r['id']+'.current')).read_text())
            if c['id']!=r['id'] or c['sha256']!=r['sha256'] or c['faces'][1]<=c['faces'][0]:
                raise ValueError('invalid current refinement')
            b['current'] = c
            for k in ('fast','ref','current'):
                v = b[k]
                if (not np.isfinite(list(v['values'])+[v['thermal'],v['balance'],v['residual']]).all()
                        or v['residual']>.002 or abs(v['thermal'])>1e-8 or not 0<v['duty']<1):
                    raise ArithmeticError('invalid coupled solve')
            rows.append(dict(r,native=b))
    if len({r['sha256'] for r in rows})!=len(rows) or len(rows)!=400:
        raise ValueError('incomplete population')
    return rows


def report(source,out):
    rows = population(source,out)
    a = [r['native'] for r in rows]
    old = metrics(rows,'fine','cold')
    x,y,z = [np.column_stack((old[:,:4],[r[k]['values'] for r in a]))
             for k in ('fast','ref','current')]
    stats = dict(edits=Counter(r['kind'] for r in rows[::2]))
    for kind in stats['edits']:
        mask = [r['kind']==kind for r in rows]
        stats[kind] = direction(x[mask,4:],y[mask,4:])
    def summary(v):
        return np.percentile(v,[50,95,100],axis=0).tolist()
    stats['error'] = summary(abs(x[:,4:]-y[:,4:]))
    stats['crowding'] = summary(abs(y[:,4:]-z[:,4:]))
    stats['crowding_edits'] = direction(y[:,4:],z[:,4:])
    stats['combined'] = summary(abs(x[:,4:]-z[:,4:]))
    stats['prior_difference'] = summary(abs(old[:,4:]-y[:,4:]))
    prior = np.array([r['fast']['before'] for r in a])
    stats['before'] = summary(abs(prior-y[:,-1]))
    stats['improved'] = int((abs(x[:,-1]-y[:,-1])<abs(prior-y[:,-1])).sum())
    stats['ripple_guard'] = int((y[:,5]<=.01495).sum())
    stats['range'] = [y[:,4:].min(0).tolist(),y[:,4:].max(0).tolist()]
    mesh = np.array([r['mesh_s'] for r in a])
    fast,ref = [np.array([r[k]['seconds'] for r in a]) for k in ('fast','ref')]
    stats['speed'] = dict(fast=summary(fast),ref=summary(ref),faster=int((fast<ref).sum()),
                          totals=[fast.sum(),ref.sum(),mesh.sum()],
                          factor=(ref+mesh).sum()/(fast+mesh).sum())
    for k in ('fast','ref','current'):
        stats[k] = {field:summary(np.abs([r[k][field] for r in a]))
                    for field in ('initial','nodes','modes','residual','balance','thermal')}
    current = np.array([r['current']['seconds'] for r in a])
    prep = np.array([r['current']['prep'] for r in a])
    stats['speed']['current_total'] = float((current+prep+mesh).sum())
    for label,columns,truth_matrix in [('buck',slice(4,7),y),('all',slice(0,7),y),
                                      ('adapt_buck',slice(4,7),z),('adapt_all',slice(0,7),z)]:
        u,v = x[:,columns],truth_matrix[:,columns]
        stats[label] = compare(u,v)
        # Calibrate fractional temperature error on rise above ambient.
        screen,truth = u.copy(),v.copy()
        screen[:,-1] -= 25
        truth[:,-1] -= 25
        replay,keep = protect(screen,truth)
        cost = current if truth_matrix is z else ref
        screen_time = prep if truth_matrix is z else fast
        replay['seconds'] = float(mesh.sum()+screen_time.sum()+cost[sorted(keep)].sum())
        stats[label]['replay'] = replay
        if label=='all':
            retained = keep
    # Retain raw and audited membership separately. Never present the
    # approximate front as exact when any comparison fails.
    f,g,h = frontier(x),oracle(y),oracle(z)
    if g!=frontier(y) or f!=oracle(x) or h!=frontier(z):
        raise ArithmeticError('dominance mismatch')
    with (out/'buck-m8b6.csv').open('w',newline='') as file:
        writer = csv.writer(file,lineterminator='\n')
        keys = ['id','sha256','kind']
        writer.writerow(keys+FIELDS[:4]+['mesh_s','initial_C','refine','refine_current']+
                        [k+'_'+v for k in ('fast','ref','current') for v in FIELDS[4:]+['seconds','nodes','front']])
        for i,r in enumerate(rows):
            b = a[i]
            writer.writerow([r[k] for k in keys]+list(y[i,:4])+[mesh[i],prior[i],int(i in retained),int(i in keep)]+
                            [v for k,front in [('fast',f),('ref',g),('current',h)] for v in
                             [*b[k]['values'],b[k]['seconds'],b[k]['nodes'],int(i in front)]])
            r['fine']['buck'] = b['current']
    stats['current_guard'] = int((z[:,5]<=.01495).sum())
    write(out,rows=rows,version='M8b.6')
    (out/'report.json').write_text(json.dumps(stats,allow_nan=False,indent=2))
    return stats


if __name__=='__main__':
    import sys
    print(json.dumps(report(*map(Path,sys.argv[1:]))))
