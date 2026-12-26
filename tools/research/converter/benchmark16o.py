# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Post-search scoring only. All runs in a block share physical scales and targets."""
from collections import Counter,defaultdict
from pathlib import Path
import sys
import numpy as np
from scipy.stats import qmc
from joint16 import digest,vector,read,save,require,file_hash
from audit14b import brute
from noise16i import AXES
import study16o


def curve(values,times,targets,limit):
    """Time to first attainment per target. Future jobs cannot earn early credit."""
    t = np.full(len(targets),np.inf)
    for i in np.argsort(times,kind='stable'):
        if times[i]>limit:
            continue
        free = np.flatnonzero(np.isinf(t))
        for a,x in enumerate(values[i]):
            free = free[targets[free,a]>=x]
        t[free] = times[i]
    return t


def summary(t,count,limit):
    require(count>0,'empty reference volume')
    checkpoints = [.25,.5,.75,1.]
    ordered = np.sort(t[np.isfinite(t)])
    return dict(coverage=[float((t<=limit*f).sum()/count) for f in checkpoints],
                area=float(np.maximum(0.,1-t/limit).sum()/count),
                time_s={str(f):float(ordered[int(np.ceil(count*f))-1]) if len(ordered)>=count*f else None
                        for f in (.5,.75,.9)})


def measure(runs,log_pickup,reference,points):
    pooled = {r['name']+'/'+x['key']:x['v'] for r in runs for x in r['rows'] if x['eligible']}
    require(pooled,'no valid controls')
    front = set(brute(pooled,len(AXES)))
    vals = np.array(list(pooled.values()),dtype=float)
    noise = AXES.index('noise_V')
    if log_pickup:
        require(np.all(vals[:,noise]>0),'nonpositive pickup')
        vals[:,noise] = np.log(vals[:,noise])
    span = np.ptp(vals,axis=0)
    scaled = (vals-vals.min(axis=0))/np.where(span,span,1.)
    lookup = dict(zip(pooled,scaled))
    target = points*reference
    union = [lookup[k] for k in sorted(front)]
    count = int(np.isfinite(curve(union,np.zeros(len(union)),target,1.)).sum())
    for r in runs:
        eligible = [x for x in r['rows'] if x['eligible']]
        for published in (False,True):
            rows = [x for x in eligible if not published or x['published']]
            keys = [r['name']+'/'+x['key'] for x in rows]
            t = curve([lookup[k] for k in keys],[x['t'] for x in rows],target,r['limit_s'])
            result = summary(t,count,r['limit_s'])
            if published:
                # The final publication set is unknown until the search ends.
                if log_pickup and reference==1.1:
                    r['published_coverage'] = result['coverage'][-1]
            else:
                r['pooled_points'] = len(front.intersection(keys))
                r['scores'][('log' if log_pickup else 'linear')+str(reference)] = result
    return dict(pooled_points=len(front),samples=count,minimum=vals.min(axis=0).tolist(),
                maximum=vals.max(axis=0).tolist())


def collect(d,job):
    j = read(d/'joint.json')
    clock = read(d/'timing.json')
    options = job['options']
    limit = options['seconds']
    policy = read(d/'policy.json')
    brief = read(d/'input.json')
    require(brief['seed']==options['seed'] and brief['spec']==job['spec'],'wrong problem')
    require(tuple(j['axes'])==tuple(AXES) and limit==clock['limit_s'] and
            all(policy[a]==options[a] for a in ('workers','variants','relax','evaluation','batch')),
            'inconsistent resources or policy')
    trace = read(d/'timeline.json')
    ledger = read(d/'ledger.json')
    jobs = trace['completed']
    require(all(x['finish']<=limit for x in jobs) and all(x['finish']>limit for x in trace['late'])
            and len(jobs)+len(trace['late'])==trace['submitted'],'deadline violation')
    by_key = {x['name']+'-'+x['model'][:12]:x for x in jobs}
    require(len(by_key)==len(jobs),'duplicate job')
    rows = []
    for k,r in j['records'].items():
        x = by_key[k]
        ref = read(d/(k+'.reference'))
        require(ref['model']==digest(r['model'])==x['model'] and ref['sha']==file_hash(d/(k+'.kicad_pcb')),
                'control mismatch')
        layout = ledger[r['layout']]
        rows.append(dict(key=k,t=x['finish'],duration=x['duration'],operator=x['strategy'],
                         stack=layout['stack'],pour=layout['pour'],status=r['status'],
                         parent=layout.get('parent'),mutation=(layout.get('mutation') or {}).get('method'),
                         action=x.get('decision',{}).get('action',x['strategy']),
                         layout=r['layout'],copper=ledger[r['layout']]['copper'],model=x['model'],
                         controller=r['model']['card']['mpn'],cases=ref['cases'],
                         eligible=ref['flags']==[],error=ref.get('error'),online=r['status']=='verified',published=k in j['front'],
                         v=vector(ref['fine'],AXES) if ref['fine'] is not None else None))
    vals = {x['key']:x['v'] for x in rows if x['eligible']}
    exact = set(brute(vals,len(AXES)))
    missed = sorted(exact-set(j['front']))
    events = Counter()
    for x in jobs:
        events[x.get('decision',{}).get('action',x['strategy'])] += 1
    return dict(name=d.name,arm=job['arm'],seed=options['seed'],rail=job['rail'],**clock,
                completed=len(rows),eligible=len(vals),late=len(trace['late']),jobs=len(jobs),
                actions=events,failures=len(jobs)-len(rows),layouts=len({x['copper'] for x in rows}),
                first_s=min((x['t'] for x in rows if x['eligible']),default=None),
                cases=sum(x['cases'] for x in rows),fine_front=len(exact),missed=missed,
                flag_changes=sum(x['eligible']!=x['online'] for x in rows),
                invalid_publications=sum(x['published'] and not x['eligible'] for x in rows),
                best=dict(zip(AXES,map(min,zip(*vals.values())))) if vals else {},
                scores={},rows=rows)


def report(root,study=study16o):
    jobs = read(root/'manifest.json')
    require(jobs==study.manifest(),'benchmark manifest mismatch')
    runs = [collect(root/k,v) for k,v in jobs.items()]
    points = qmc.Sobol(len(AXES),seed=314167,scramble=True).random_base2(17)
    scales = {}
    for rail in study.LIMIT:
        block = [r for r in runs if r['rail']==rail]
        for log,ref in [(True,1.5),(False,1.1),(True,1.1)]:
            scales[rail+str(log)+str(ref)] = measure(block,log,ref,points)
    summary_rows = {}
    for rail in study.LIMIT:
        for arm in study.ARMS:
            group = [r for r in runs if r['arm']==arm and r['rail']==rail]
            require({r['seed'] for r in group}==set(study.SEEDS),'missing paired seed')
            entry = {a:sum(r[a] for r in group) for a in
                     ('completed','eligible','layouts','cases','fine_front','pooled_points','failures','flag_changes','invalid_publications')}
            entry.update(peak_MiB=max(r['peak_RSS_MiB'] for r in group),
                         missed=sum(len(r['missed']) for r in group),
                         published=float(np.mean([r['published_coverage'] for r in group])))
            for key in group[0]['scores']:
                score = [r['scores'][key] for r in group]
                entry[key]=dict(area=float(np.mean([x['area'] for x in score])),
                                curve=np.mean([x['coverage'] for x in score],axis=0).tolist())
            summary_rows[rail+'-'+arm] = entry
    allrows = [x for r in runs for x in r['rows']]
    result = dict(axes=AXES,scales=scales,summary=summary_rows,runs=runs,
                  distinct=len({(x['copper'],x['model']) for x in allrows}),
                  copper=len({x['copper'] for x in allrows}))
    save(root/'scores.json',result)
    print(len(allrows),result['distinct'],result['copper'])


if __name__=='__main__':
    if sys.argv[2:]==['--hybrid']:
        import study16p
        report(Path(sys.argv[1]),study16p)
    else:
        require(len(sys.argv)==2,'expected study directory and optional --hybrid')
        report(Path(sys.argv[1]))
