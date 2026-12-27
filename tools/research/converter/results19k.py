# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Paired validation and mesh refinement, outside both search budgets."""
from audit19k import R,ROOT,validate,json,sys,Pool,np
from trial19i import front
from broadband19k import run as sweep
from pathlib import Path

HOSTS=range(48120,48348)
AXES=('watts','rise','mutual')


def read(p):
    return json.loads(p.read_text())


def rows(hosts=HOSTS,arms="jk"):
    pairs=[]
    for seed in hosts:
        if not all((R/str(seed)/arm/'verified.json').exists() for arm in arms):
            continue
        pair=[]
        for arm in arms:
            folder=R/str(seed)/arm
            r=read(folder/'score.json')
            r['arm']=arm
            r['prediction']=r['values'][r['pick']][:3]
            for k in ('verified','fine','spectrum','necks'):
                if (folder/(k+'.json')).exists():
                    r[k]=read(folder/(k+'.json'))
            v=r['verified']
            r['valid']=not (v['errors'] or v['opens'] or v['parity'])
            pair.append(r)
        pairs.append(pair)
    return pairs


def shortlist(pairs,offset=48120):
    # Fixed periodic sample plus extremes and contenders within the
    # discrepancy of the current top pair on each objective.
    ids={a['seed'] for a,b in pairs if (a['seed']-offset)%13==0}
    for arm in range(2):
        group=[p[arm] for p in pairs if p[arm]['valid'] and p[arm]['pick']]
        for metric in (*AXES,'peak'):
            best=sorted(group,key=lambda x:x['verified'][metric])
            ids.update(r['seed'] for r in best[:2])
            if best and all('fine' in r for r in best[:2]):
                uncertainty=max(abs(r['verified'][metric]-r['fine'][metric]) for r in best[:2])
                bound=min(r['fine'][metric] for r in best[:2])+uncertainty
                ids.update(r['seed'] for r in best if r['verified'][metric]<=bound)
    clean=[b for a,b in pairs if b['valid'] and b['pick'] and a['valid'] and
           all(b['verified'][k]<a['verified'][k] for k in AXES)]
    ids.update(r['seed'] for r in sorted(clean,key=lambda r:r['verified']['watts'])[:4])
    return sorted(ids)


def leaders(pairs):
    paired=[(a,b) for a,b in pairs if b['pick'] and b['valid'] and 'fine' in b]
    out={k:min((b for a,b in paired),key=lambda x:x['fine'][k]) for k in (*AXES,'peak')}
    better=[b for a,b in paired if a['valid'] and all(b['fine'][k]<a['fine'][k] for k in AXES)]
    swept=[r for _,r in paired if 'spectrum' in r]
    if swept:
        out['pickup']=min(swept,key=lambda r:max(m['pickup_uv'] for m in r['spectrum']['modes']))
    if better:
        out['paired']=min(better,key=lambda r:r['fine']['watts'])
    return out


def summarize(pairs,arms="jk"):
    stats={}
    for index,arm in enumerate(arms):
        allrows=[p[index] for p in pairs]
        ok=[r for r in allrows if r['valid']]
        attempts=[a for r in allrows for a in r['moves']]
        s=dict(hosts=len(pairs),valid=len(ok),new=sum(bool(r['pick']) for r in ok),
               alternates=sum(len(r['values'])-1 for r in allrows),
               cpu=np.mean([r['elapsed'] for r in allrows]),rss=max(r['rss'] for r in allrows)/1024,
               mean_rotated=np.mean([len(r.get('rotations',{})) for r in ok]),
               mean_polygons=np.mean([r.get('polygons',0) for r in ok]),
               failures=sum('failure' in a for a in attempts),attempts=len(attempts),
               failed_cpu=sum(a['cpu'] for a in attempts if 'failure' in a)/len(pairs))
        for metric in (*AXES,'peak'):
            v=[r['verified'][metric] for r in ok]
            s[metric]=dict(mean=np.mean(v),median=np.median(v))
        s['sense_mv']=np.median([r['verified']['kelvin_mv'] for r in ok],axis=0).tolist()
        s['balance']=max(r['verified']['balance'] for r in ok)
        s['rel_error']=np.median([abs(r['prediction'][0]/r['verified']['watts']-1) for r in ok])
        s['profile']={k:sum(a.get(k,0.) for a in attempts)/len(pairs) for k in ('placement','routing','field','pours','grow')}
        necks=[r['necks']['narrow_mm'] for r in ok if 'necks' in r]
        if necks:
            s['neck_mm']=np.mean(necks)
            s['neck_count']=len(necks)
        stats[arm]=s
    match=[p for p in pairs if all(r['valid'] for r in p)]
    fine=[p for p in match if all('fine' in r for r in p)]
    def array(p,key):
        return np.asarray([r['prediction'] if key=='prediction' else [r[key][k] for k in AXES] for r in p])
    for j,k in enumerate(AXES):
        x,y=np.array([array(p,'verified')[:,j] for p in match]).T
        delta=x-y
        predicted=np.array([array(p,'prediction')[:,j] for p in match])
        distinct=np.abs(delta)>1e-10
        stream=np.array([p[0]['seed']%3 for p in match])
        stats[k]=dict(wins=int(sum(delta>1e-10)),ties=int(sum(~distinct)),distinct=int(sum(distinct)),
                      correct=int(sum(distinct&(delta*(predicted[:,0]-predicted[:,1])>0))),
                      savings=1-y.mean()/x.mean(),
                      streams=[float(1-y[stream==i].mean()/x[stream==i].mean()) for i in range(3)])
    for scope,subset in [('all',match),('fine',fine)]:
        ref=retained=direct=0
        for p in subset:
            truth=set(front(array(p,'fine' if scope=='fine' else 'verified')))
            ref+=len(truth)
            retained+=len(truth.intersection(front(array(p,'prediction'))))
            direct+=len(truth.intersection(front(array(p,'verified'))))
        stats[scope]=dict(hosts=len(subset),front=ref,screen=retained,direct=direct)
    if fine:
        for k in ('watts','mutual'):
            err=[abs(r['verified'][k]-r['fine'][k]) for p in fine for r in p]
            rel=[abs(r['verified'][k]/r['fine'][k]-1) for p in fine for r in p]
            stats['fine'][k]=[np.median(err),np.max(err),np.median(rel),np.max(rel)]
    return stats


def refine(args):
    seed,m,ac=args
    result=validate((seed,m,.3))
    if ac:
        sweep((seed,m))
    return result


if __name__=='__main__':
    with Pool(int(sys.argv[1])) as pool:
        for turn in range(2):
            ids=shortlist(rows())
            for result in pool.imap_unordered(refine,[(i,m,True) for i in ids for m in 'jk']):
                print(result,flush=True)
