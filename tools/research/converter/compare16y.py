# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Anytime loss, noise, exact two-axis coverage and paired sample replay."""
from collections import Counter
from pathlib import Path
from itertools import combinations
import csv,sys
import numpy as np
from attach16r import group,read,save,require,prune
from study16x import run
from joint16 import export
from flow16x import objectives
from compare16x import brute

ARMS = ('10','11','12')


def point(x,mode='fast'):
    m = x[mode]['metrics']
    return m.get('cycle_loss_W',m['loss_W']),m['noise_V']


def area(points,ref):
    """Union area of rectangles to the common (worse, worse) reference corner."""
    y = ref[1]
    result = 0.
    for a,b in sorted(points):
        if a<ref[0] and b<y:
            result += (ref[0]-a)*(y-b)
            y = b
    return result


def progress(bank,ref,total,limit):
    events = sorted((x['elapsed'],k,point(x)) for k,x in bank.items())
    points = []
    curve = []
    for t,k,p in events:
        points.append(p)
        curve.append(dict(t=t,key=k,loss=min(x for x,y in points),noise=min(y for x,y in points),
                          coverage=area(points,ref)/total if total else 1.))
    return curve


def summarize(root,partial=False,arms=ARMS):
    plan = read(root/'plan.json')
    limit = plan['limit']
    result = dict(limit=limit,cases={})
    checks = []
    for j in plan['jobs']:
        name = j['name']
        if partial and any(not (root/(name+'-'+v)/'race.json').exists() for v in arms):
            continue
        data = {v:read(root/(name+'-'+v)/'race.json') for v in arms}
        require(all(x['host']==j['host'] and x['keys']==j['keys'] and x['limit']==limit for x in data.values()),'different start')
        banks = {v:j0['bank'] for v,j0 in data.items()}
        common = [k for k in j['keys'] if k in banks[arms[0]]]
        require(common and all(set(j['keys'])&bank.keys()==set(common) for bank in banks.values()),
                'unequal admitted starts')
        pooled = {point(x) for bank in banks.values() for x in bank.values()}
        ref = tuple(np.max(list(pooled),axis=0))
        total = area(pooled,ref)
        frontier = brute({p:p for p in pooled})
        baseline = area([point(banks[arms[0]][k]) for k in common],ref)
        case = dict(common=common,ref=ref,front=len(frontier),native=baseline/total if total else 1.,arms={})
        from attach16r import recommend
        balanced = recommend({p:list(p) for p in sorted(frontier)})
        v,k = next((v,k) for v,b in banks.items() for k,x in b.items() if point(x)==balanced)
        case['compromise'] = dict(arm=v,key=k)
        checks.append((root/(name+'-'+v),k))
        result['cases'][name] = case
        for v,bank in banks.items():
            r = data[v]
            curve = progress(bank,ref,total,limit)
            trials = r['trials']
            snapshot = {}
            for t in sorted({min(limit,n) for n in (60,105,180,240,360,limit)}):
                current = [x for x in curve if x['t']<=t]
                if current:
                    snapshot[str(int(t))] = current[-1]
            top = {axis:min(bank,key=lambda k:point(bank[k])[i]) for i,axis in enumerate(('loss','noise'))}
            end = curve[-1]
            times = {metric:next(x['t'] for x in curve if x[metric]==end[metric]) for metric in ('loss','noise','coverage')}
            native_time = max(bank[k]['elapsed'] for k in common)
            gain = end['coverage']-case['native']
            reach = next((x['t'] for x in curve if x['t']>=native_time and x['coverage']>=end['coverage']-.01*gain),native_time)
            arm = dict(setup=r['setup'],clock=r['clock'],edits=sum(t['status']=='screened' for t in trials),attempts=len(trials),
                       status=Counter(x.get('status','failed') for x in trials),curve=curve,checkpoints=snapshot,
                       last=times,reach99=reach,leaders=top,front=len(frontier.intersection(map(point,bank.values()))))
            case['arms'][v] = arm
            keys = set(top.values())
            # A time-stratified interior sample distinguishes ranking precision
            # from merely reproducing the endpoints of the search.
            if v=='12' or v=='13':
                interior = [k for k in bank if k not in keys and k not in j['keys']]
                if interior:
                    keys.add(min(interior,key=lambda k:abs(bank[k]['elapsed']-limit/2)))
            checks.extend((root/(name+'-'+v),k) for k in sorted(keys))
    if not partial:
        save(root/'curves.json',result)
    return result,list(dict.fromkeys(checks))


def replay(job):
    d,k = job
    path = d/(k+'.direct')
    if not path.exists():
        r = read(d/'race.json')
        board = export(d,k)
        row, = group(d,[k],r['sites'],[r['host']],audit=True,all_modes=True,only_full=True,accelerate=False)['rows']
        require(row['pose']==r['bank'][k]['pose'] and not row['full']['flags'],'failed cold confirmation')
        save(path,dict(row,board=board['board'],sha=board['sha']))
    return d.name,k


def audit(root,checks):
    errors = []
    pairs = matches = hits = count = 0
    for folder in sorted({d for d,k in checks}):
        r = read(folder/'race.json')
        fast,full = {},{}
        for d,k in checks:
            if folder!=d:
                continue
            record = r['bank'][k]
            x = read(d/(k+'.direct'))
            fast[k] = objectives(record['fast'],record['resources'])
            full[k] = objectives(x['full'],record['resources'])
            errors.append(abs(np.subtract(fast[k],full[k])))
        for i,j in combinations(fast,2):
            a = np.sign(np.subtract(fast[i],fast[j]))
            b = np.sign(np.subtract(full[i],full[j]))
            matches += int((a==b).sum())
            pairs += len(a)
        proj = lambda m:{k:[v[0],v[4]] for k,v in m.items()}
        front = brute(proj(full))
        hits += len(front & prune(proj(fast)))
        count += len(front)
    evidence = dict(samples=len(errors),max_errors=np.max(errors,axis=0).tolist(),
                    signs=matches,total=pairs,front=count,hits=hits)
    save(root/'audit.json',evidence)
    print(evidence)


if __name__=='__main__':
    root = Path(sys.argv[1])
    result,jobs = summarize(root)
    run(replay,jobs,int(sys.argv[2]))
    audit(root,jobs)
