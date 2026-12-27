# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Validation only. Never send held-out field measurements back into search."""
from audit19j import R,ROOT,METHODS
from trial19i import front
from metrics19j import job
import json,sys
from multiprocessing import Pool
import numpy as np


def read(path):
    return json.loads(path.read_text())


def load_rows(require=True):
    rows=[]
    for seed in range(37020,37248):
        for method in METHODS:
            folder=R/str(seed)/method
            if not (folder/'score.json').exists():
                continue
            row=read(folder/'score.json')
            for filename in ('audit','necks','fine'):
                f=folder/(filename+'.json')
                if f.exists():
                    row[filename]=read(f)
                elif require and filename!='fine':
                    raise ValueError(f'missing {f}')
            if 'audit' in row:
                a=row['audit']
                row['valid']=not(a['errors'] or a['opens'] or a['parity'])
                row['screen']=row['values'][row['pick']]
                rows.append(row)
    return rows


def shortlist(rows):
    # Use the same refinement policy on all arms. Compare the top two
    # and any whose distance is within the mesh discrepancy of that pair.
    seeds=set()
    for m in METHODS:
        group=[r for r in rows if r['method']==m and r['valid']]
        for metric in ('watts','peak','rise','mutual'):
            def value(r):
                return r['screen'][2] if metric=='mutual' else r['audit'][metric]
            order=sorted(group,key=value)
            seeds.update(r['seed'] for r in order[:2])
            refined=[r for r in order[:2] if 'fine' in r]
            if len(refined)==2:
                bound=max(abs(r['fine'][metric]-value(r)) for r in refined)
                cutoff=min(r['fine'][metric] for r in refined)+bound
                seeds.update(r['seed'] for r in order if value(r)<=cutoff)
    for r in balanced(rows,False)[:4]:
        seeds.add(r['seed'])
    return sorted(seeds)


def balanced(rows,fine):
    groups={}
    for r in rows:
        if r['valid'] and (not fine or 'fine' in r):
            groups.setdefault(r['seed'],{})[r['method']]=r
    def value(r):
        return r['fine']['mutual'] if fine else r['screen'][2]
    return sorted([g['j'] for g in groups.values() if len(g)==4 and
                   value(g['j'])<=min(value(g[m]) for m in 'ghi')],
                  key=lambda r:r['fine' if fine else 'audit']['watts'])


def select(rows):
    choices=[r for r in rows if r['method']=='j' and r['valid'] and 'fine' in r]
    winners={}
    for name in ('watts','peak','rise','mutual'):
        winners[name]=min(choices,key=lambda r:r['fine'][name])
    if balanced(rows,True):
        winners["matched_noise"]=balanced(rows,True)[0]
    return winners


def compare(rows):
    table={}
    for m in METHODS:
        group=[r for r in rows if r['method']==m]
        ok=[r for r in group if r['valid']]
        actions=[a for r in group for a in r['moves']]
        d=dict(valid=len(ok),hosts=len(group),added=sum(len(r['values'])-1 for r in group),
               attempts=len(actions),late=sum(bool(a.get('late')) for a in actions),
               cpu=np.mean([r['elapsed'] for r in group]),rss=max(r['rss'] for r in group)/1024,
               expanded=sum(r.get('expanded',0)>0 for r in group),failures=sum('failure' in a for a in actions))
        for metric in ('watts','peak','rise'):
            d[metric]=np.mean([r['audit'][metric] for r in ok])
        d['mutual']=np.median([r['screen'][2] for r in ok])
        for metric in ('narrow_mm','harmonic_mm','fraction','watts'):
            d['neck_'+metric]=np.mean([r['necks'][metric] for r in ok])
        d['screen_error']=np.median([abs(r['screen'][0]/r['audit']['watts']-1) for r in ok])
        d['balance']=max(r['audit']['balance'] for r in ok)
        d['profile']={k:sum(a.get(k,0.) for a in actions)/len(group) for k in ['placement','routing','field','grow']}
        d['profile']['failed_cpu']=sum(a['cpu'] for a in actions if 'failure' in a)/len(group)
        table[m]=d
    groups={r['seed']:{} for r in rows}
    for r in rows:
        if r['valid']:
            groups[r['seed']][r['method']]=r
    for m in 'ghi':
        pairs=[(g[m],g['j']) for g in groups.values() if m in g and 'j' in g]
        x,y=np.array([[a['audit']['watts'],b['audit']['watts']] for a,b in pairs]).T
        d=x-y
        pred=np.array([a['screen'][0]-b['screen'][0] for a,b in pairs])
        stream=np.array([a['seed']%3 for a,b in pairs])
        table['j_vs_'+m]=dict(pairs=len(pairs),wins=int(sum(d>1e-8)),ties=int(sum(abs(d)<=1e-8)),
                relative=1-y.mean()/x.mean(),directions=int(sum((abs(d)>1e-8)&(pred*d>0))),
                distinct=int(sum(abs(d)>1e-8)),stream_savings=[float(1-y[stream==k].mean()/x[stream==k].mean()) for k in range(3)])
    ref=kept=coarse=checked=0
    for group in groups.values():
        if len(group)!=4 or not all('fine' in r for r in group.values()):
            continue
        checked+=1
        truth=front([[r['fine'][k] for k in ('watts','rise','mutual')] for r in group.values()])
        screen=front([r['screen'] for r in group.values()])
        direct=front([[r['audit']['watts'],r['audit']['rise'],r['screen'][2]] for r in group.values()])
        ref+=len(truth)
        kept+=len(set(truth)&set(screen))
        coarse+=len(set(truth)&set(direct))
    fine=[r for r in rows if 'fine' in r and r['valid']]
    table['refinement']=dict(hosts=checked,entries=ref,screen=kept,direct=coarse,n=len(fine))
    if fine:
        error=[abs(r['audit']['watts']/r['fine']['watts']-1) for r in fine]
        table['refinement'].update(median=np.median(error),worst=max(error))
    return table


if __name__=='__main__':
    with Pool(int(sys.argv[1])) as pool:
        for iteration in range(2):
            for seed in pool.imap_unordered(job,[(i,True) for i in shortlist(load_rows())]):
                print(iteration,seed,flush=True)
