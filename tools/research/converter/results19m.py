# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Paired, censored CPU checkpoints and independently recomputed dominance."""
from bench19m import HOSTS,BUDGETS,eligible,R,ROOT,np,json,sys,Pool
from results19k import read
from trial19k import front
from audit19m import validate
from reference19m import verify
from pathlib import Path
import time


def load():
    study={}
    for i in HOSTS:
        if not eligible(i):
            continue
        study[i]={}
        for arm in 'lm':
            folder=R/str(i)/arm
            if not (folder/'history.json').exists():
                continue
            r=read(folder/'history.json')
            study[i][arm]=r
            r['points']={}
            for pick in set(r['selected'].values())-{0}:
                d=folder/str(pick)
                p=read(d/'score.json')
                p.pop('modes')
                r['points'][pick]=p
                for key in ('opening','verified','fine','loop','refined'):
                    if (d/(key+'.json')).exists():
                        p[key]=read(d/(key+'.json'))
                v=p.get('verified')
                p['valid']=bool(p.get('opening') and v and not any(v[k] for k in ('errors','opens','parity')))
    return study


def selected(study,cap,strict=False):
    groups={m:{} for m in 'lm'}
    for i,arms in study.items():
        for m,r in arms.items():
            n=r['selected'][str(cap)]
            if not n:
                continue
            pt=r['points'][n]
            if strict and not {'verified','opening'}<=pt.keys():
                raise RuntimeError((i,m,n,'missing independent solve'))
            if pt['valid']:
                groups[m][i]=pt
    return groups


def pairs(groups):
    return [(groups['l'][i],groups['m'][i]) for i in sorted(set(groups['l'])&set(groups['m']))]


def objectives(r,kind):
    if kind=='screen':
        return r['prediction'][:3]
    return [r[kind][k] for k in ('watts','rise','mutual')]


def compare(points,ref='verified'):
    if not points:
        return {}
    predicted=np.array([[objectives(r,'screen') for r in pair] for pair in points])
    x=np.array([[objectives(r,ref) for r in pair] for pair in points])
    direct=np.array([[objectives(r,'verified') for r in pair] for pair in points])
    def mask(x):
        delta=x[:,0]-x[:,1]
        return np.c_[~((delta>=0).all(1)&(delta>0).any(1)),~((delta<=0).all(1)&(delta<0).any(1))]
    truth=mask(x)
    # Cross-check vectorized dominance against the independent search code.
    for i,pair in enumerate(x):
        if list(np.flatnonzero(truth[i]))!=front(pair):
            raise ArithmeticError('dominance mismatch')
    delta=x[:,0]-x[:,1]
    distinct=abs(delta)>1e-10
    agreement=distinct&(delta*(predicted[:,0]-predicted[:,1])>0)
    streams=np.array([a['seed']%3 for a,b in points])
    stats=dict(n=len(points),axes=['W','K','nH'],mean=x.mean(0).tolist(),median=np.median(x,axis=0).tolist(),
           wins=(delta>1e-10).sum(0).tolist(),distinct=distinct.sum(0).tolist(),correct=agreement.sum(0).tolist(),
           savings=(1-x[:,1].mean(0)/x[:,0].mean(0)).tolist(),loss_error=np.median(abs(predicted[:,:,0]/x[:,:,0]-1),0).tolist(),
           front=int(truth.sum()),screen=int((mask(predicted)&truth).sum()),direct=int((mask(direct)&truth).sum()),
           streams=[float(1-x[streams==k,1,0].mean()/x[streams==k,0,0].mean()) for k in range(3) if np.any(streams==k)])
    if ref=='fine':
        stats['median_change']=np.median(abs(x-direct),axis=(0,1)).tolist()
        stats['max_change']=np.max(abs(x-direct),axis=(0,1)).tolist()
    if all('loop' in r for pair in points for r in pair):
        z=np.array([[[r['loop'][j] for j in ('pickup','ac','gate')] for r in pair] for pair in points])
        full=mask(np.concatenate((x,z),2))
        scored=np.array([[r['prediction'][:6] for r in pair]for pair in points])
        stats['loop']=dict(axes=['uV','W','nH'],median=np.median(z,axis=0).tolist(),
               wins=(z[:,1]<z[:,0]).sum(0).tolist(),front=int(full.sum()),
               screen=int((mask(scored)&full).sum()),three=int((mask(direct)&full).sum()),
               pickup_error=np.median(abs(scored[:,:,4]/z[:,:,0]-1),0).tolist())
    return stats


def summary(study):
    table={}
    for cap in BUDGETS:
        groups=selected(study,cap,True)
        points=pairs(groups)
        table[cap]=dict(valid=[len(g) for g in groups.values()],
            completed=[sum(bool(ar[m]['selected'][str(cap)]) for ar in study.values()) for m in 'lm'],
            alternatives=[sum(sum('id' in a and a['end']<=cap for a in ar[m]['moves']) for ar in study.values()) for m in 'lm'],
            comparison=compare(points))
    for m in 'lm':
        rows=[ar[m] for ar in study.values()]
        moves=[a for r in rows for a in r['moves']]
        table[m]=dict(cpu=np.mean([r['elapsed'] for r in rows]),rss=max(r['rss'] for r in rows)/1024,
             profile={k:sum(a.get(k,0.) for a in moves)/len(rows) for k in ('placement','routing','field','pours')},
             hits={k:np.sum([a['cache'][k] for a in moves if k in a.get('cache',{})],0).tolist() for k in ('polygon','port')},
             failures=sum('failure'in a for a in moves))
    return table


def stratified(study):
    # Include every seed residue in equally spaced contiguous blocks.
    return [p for p in pairs(selected(study,24)) if (p[0]['seed']-HOSTS.start)%12<3]


def sample(study):
    ps=pairs(selected(study,24))
    ids={a['seed'] for a,b in stratified(study)}
    for j in (0,1):
        for axis in ('watts','rise','peak','mutual'):
            ids.update(p[j]['seed'] for p in sorted(ps,key=lambda p:p[j]['verified'][axis])[:2])
        ids.update(p[j]['seed'] for p in sorted(ps,key=lambda p:p[j]['prediction'][4])[:3])
    return [pair for pair in ps if pair[0]['seed'] in ids]


def refine(job):
    seed,arm,pick=job
    result=validate((seed,arm+'/'+str(pick),.3))
    return result,verify((*job,False))


def refine_pairs(study,n):
    with Pool(n) as pool:
        for x in pool.imap_unordered(refine,[(r['seed'],r['arm'],r['pick']) for pair in sample(study) for r in pair]):
            print(x,flush=True)


if __name__=='__main__':
    study=load()
    if sys.argv[1]=='verify':
        refine_pairs(study,int(sys.argv[2]))
    elif sys.argv[1]=='report':
        table=summary(study)
        table['refinement']=compare(sample(study),'fine')
        print(json.dumps(table))
    else:
        print(len(study))
        for cap in BUDGETS:
            g=selected(study,cap)
            p=pairs(g)
            print(cap,[len(q) for q in g.values()],len(p),compare(p).get('savings'))
