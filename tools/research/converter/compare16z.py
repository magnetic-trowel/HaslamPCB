# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Cold replay across matched policies, including interior and ablation samples."""
from pathlib import Path
from itertools import combinations
from collections import Counter
import sys
import numpy as np
from compare16y import summarize,point,brute,read,save,require,run,replay,prune,objectives
from report16y import report


VERSIONS = ('12','13')


def sample(root,cases,hosts=(0,1,6,7)):
    jobs = {}
    def add(d,k,reason):
        jobs.setdefault((d,k),[]).append(reason)
    candidates = {}
    for n,(name,case) in enumerate(cases.items()):
        for v,arm in case['arms'].items():
            d = root/(name+'-'+v)
            j = read(d/'race.json')
            bank = j['bank']
            for i,(axis,k) in enumerate(arm['leaders'].items()):
                idx = (j['rail'],v,axis)
                val = point(bank[k])[int(axis=='noise')]
                candidates[idx] = min((val,d,k),candidates.get(idx,(float('inf'),d,k)))
                if n in hosts:
                    add(d,k,'endpoint')
            if n in hosts:
                interior = [k for k in bank if k not in arm['leaders'].values() and k not in j['keys']]
                if interior:
                    add(d,min(interior,key=lambda k:abs(bank[k]['elapsed']-j['limit']/2)),'midpoint')
            if n<2 and case['compromise']['arm']==v:
                add(d,case['compromise']['key'],'balanced')
            for t in j['trials']:
                if t['status']=='screened' and (t.get('removed') or t['pool']=='launch'):
                    idx = ('ablation',t['mode'])
                    candidates.setdefault(idx,(0,d,t['key']))
    for _,d,k in candidates.values():
        add(d,k,'extreme or removal')
    save(root/'sample.json',[dict(case=d.name,key=k,reasons=r) for (d,k),r in jobs.items()])
    return list(jobs)


def audit(root,jobs):
    errors = []
    counts = Counter()
    for name in sorted({d.name.rsplit('-',1)[0] for d,_ in jobs}):
        fast,full = {},{}
        for d,k in jobs:
            if d.name.rsplit('-',1)[0]!=name:
                continue
            record = read(d/'race.json')['bank'][k]
            x = read(d/(k+'.direct'))
            key = x['sha']
            fast[key] = objectives(record['fast'],record['resources'])
            full[key] = objectives(x['full'],record['resources'])
            errors.append(abs(np.subtract(fast[key],full[key])))
        if len(fast)<2:
            continue
        counts['compared_hosts'] += 1
        for i,j in combinations(fast,2):
            a = np.sign(np.subtract(fast[i],fast[j]))
            b = np.sign(np.subtract(full[i],full[j]))
            counts['matches'] += int((a==b).sum())
            counts['total'] += len(a)
            for col,axis in [(0,'loss'),(4,'pickup')]:
                counts[axis+'_matches'] += int(a[col]==b[col])
            counts['pairs'] += 1
        proj = lambda m:{k:[v[0],v[4]] for k,v in m.items()}
        ref = brute(proj(full))
        screen = set(prune(proj(fast)))
        counts['hits'] += len(ref & screen)
        counts['direct_front'] += len(ref)
        counts['screen_front'] += len(screen)
        counts['all_axis_hits'] += len(brute(full)&set(prune(fast)))
        counts['all_axis_direct'] += len(brute(full))
    result = dict(samples=len(errors),max_errors=np.max(errors,axis=0).tolist(),**counts)
    print(result)
    save(root/'audit.json',result)


def stats(root,cases,versions=VERSIONS):
    result = {}
    for v in versions:
        entries = [case['arms'][v] for case in cases.values()]
        trials = [t for name in cases for t in read(root/(name+'-'+v)/'race.json')['trials']]
        accepted = [t for t in trials if t['status']=='screened']
        times = [a['clock']['wall_s'] for a in entries]
        result[v] = dict(attempts=len(trials),screened=len(accepted),
            solved_hosts=sum(a['edits']>0 for a in entries),wall_s=sum(times),
            per_min=60*len(accepted)/sum(times),peak_MiB=max(a['clock']['peak_RSS_MiB'] or 0 for a in entries),
            profile_s={f:sum(t.get(f,0) for t in trials) for f in ('field_s','build_s','seconds')},
            edits=Counter(t['pool'] for t in accepted),removed=Counter(t['mode'] for t in accepted if t.get('removed')),
            restored=sum(bool(t.get('restored')) for t in accepted),
            records_saved=sum(t.get('strokes_before',0)-t.get('strokes_after',0) for t in accepted),
            pooled_hits=sum(a['front'] for a in entries),
            mean={f:np.mean([a['curve'][-1][f] for a in entries]) for f in ('coverage','loss','noise')})
    print(result)
    return result


if __name__=='__main__':
    root = Path(sys.argv[1])
    r,_ = summarize(root,arms=VERSIONS)
    save(root/'summary.json',stats(root,r['cases']))
    jobs = sample(root,r['cases'])
    run(replay,jobs,int(sys.argv[2]))
    audit(root,jobs)
    report(root,VERSIONS,sampled=True)
