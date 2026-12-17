# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent exhaustive comparisons, including all pruned boards."""
from pathlib import Path
from itertools import combinations
from collections import Counter
import sys
import csv
import numpy as np
from stress11 import AXES,PILOTS,read,write,jobs,decode,digest
from racestress11 import seeds,check_lines,replay_provider,race
from optimize11 import VIEWS,DIRECTIONS,options,envelope
from check11 import brute
from auditfab11 import extreme,signs
from decide11 import resolve,project


def reference(rows,q):
    values,flags = {},set()
    for i,r in rows:
        key = i,r['card'],r['vin']
        if key in values:
            raise ValueError('duplicate condition')
        flags.update(r['reasons'])
        x = dict(r)
        if not q.integrated:
            loop = r['loops'][q.key]
            if loop['crossings']!=1:
                flags.add('multiple crossings')
            if loop['phase_deg']<=0 or (loop['gain_dB'] is not None and loop['gain_dB']<=0):
                flags.add('nonpositive margin')
            x.update(loop)
        values[key] = {k:x[k] for k in DIRECTIONS if k in x}
    return dict(metrics=extreme(values),reasons=sorted(flags)),values


def subset(rows,n):
    # Each process shares the original four cards. Iterate proposals on both.
    return [(i,r) for i,r in rows if i<3 or (n>=0 and
            (r['card'].startswith('draw') or
             (r['card'].startswith('adapt') and int(r['card'][5:])<n)))]


def collect(out,archive,boards,plan):
    reference_rows,fast,prior = {},{},{i:{} for i in (-1,0,2,4,6)}
    errors,delta = ({k:[] for k in AXES} for _ in range(2))
    times = Counter()
    hashes = {}
    for j in boards:
        path,sha,_,d = j
        name = path.stem
        if digest(path)!=sha or name in hashes:
            raise ValueError('changed or duplicate board')
        hashes[name] = sha
        a,b = [seeds(archive,j,m) for m in ('adaptive','reference')]
        for i,s in enumerate(plan['stages']):
            r = read(out/f'{name}.{i}.sweep')
            cards = decode(s)[1]
            if r['stage']!=s or r['sha']!=sha or r['board']!=name:
                raise ValueError('wrong evidence')
            times.update(dict(common=r['common'],setup=r['setup'],direct=r['reference_s'],
                              fast=sum(x['seconds'] for x in r['fast'])))
            if len(r['reference'])!=3*len(cards):
                raise ValueError('wrong line count')
            for c,x in zip(cards,r['fast'],strict=True):
                y = [z for z in r['reference'] if z['card']==c.label]
                a.extend((i+3,t) for t in check_lines(x['points'],c,d))
                b.extend((i+3,t) for t in check_lines(y,c,d))
        for q in options(d):
            key = name+'/'+q.key
            fast[key] = envelope(a,q)
            reference_rows[key],y = reference(b,q)
            _,x = reference(a,q)
            if x.keys()!=y.keys() or fast[key]['reasons']!=reference_rows[key]['reasons']:
                raise ValueError('condition or feasibility mismatch')
            for n in prior:
                prior[n][key] = reference(subset(b,n),q)[0]
            for marker,point in y.items():
                for k in AXES:
                    if point.get(k) is None:
                        continue
                    errors[k].append(abs(point[k]-x[marker][k]))
                    # Compare the change against the first device draw of this build.
                    default = marker[0],'draw0',marker[2]
                    if default!=marker and y[default][k] is not None:
                        delta[k].append((x[marker][k]-x[default][k],point[k]-y[default][k]))
    return fast,reference_rows,prior,dict(seconds=dict(times),hashes=hashes,
             max_error={k:max(v,default=None) for k,v in errors.items()},
             condition_sign={k:signs(v) for k,v in delta.items()})


def exact(rows,axes):
    return brute({k:v['metrics'] for k,v in rows.items() if not v['reasons']},axes)


def export(out,report,fast,truth,prior):
    with (out/'buck-m11-exploration.csv').open('w',newline='') as f:
        w = csv.writer(f,lineterminator='\n')
        w.writerow(['candidate','sha256','pilot','release','reasons','fronts','new_card_batches',
                    *[label+'_'+k for label in ('initial','new_builds','adaptive','reference','screen') for k in AXES],
                    *['screen_driver_'+k for k in AXES]])
        for k,v in truth.items():
            name = k.split('/')[0]
            w.writerow([k,report['hashes'][name],name in PILOTS,False,'|'.join(v['reasons']),
                        '|'.join(n for n,r in report['views'].items() if k in r['reference']),
                        report['visited'][name],
                        *[s[k]['metrics'].get(axis) for s in (prior[-1],prior[0],prior[6],truth,fast) for axis in AXES],
                        *['/'.join(map(str,fast[k]['drivers'].get(axis,()))) for axis in AXES]])


def audit(out,archive,boards):
    plan = read(out/'plan.json')
    boards = list(boards)
    a,b,prior,r = collect(out,archive,boards,plan)
    def verify(name):
        return {k:v for k,v in b.items() if k.split('/')[0]==name}
    pilots = [k for k in plan['pilots'] if k in r['hashes']]
    checked,todo = resolve(a,a,VIEWS,verify,pilots=pilots)
    r['review'] = sorted(set().union(*todo.values()))
    run = race(boards,plan,archive,VIEWS,provider=replay_provider,out=out)
    r['visited'] = {k:len(v) for k,v in run['visited'].items()}
    r['skipped_builds'] = sum(len(plan['stages'])-len({i for i,label in v}) for v in run['visited'].values())
    r['replay_s'] = run['solver_seconds']
    r['views'] = {}
    for name,axes in VIEWS.items():
        target = exact(b,axes)
        screen = set(project(a,axes)['front'])
        if set(run['fronts'][name])!=screen:
            raise ValueError('race changed fast frontier')
        one = race(boards,plan,archive,{name:axes},provider=replay_provider,out=out)
        if set(one['fronts'][name])!=screen:
            raise ValueError('single objective set race mismatch')
        entry = dict(reference=sorted(target),missed=sorted(target-screen),extra=sorted(screen-target))
        entry['visited'] = sum(map(len,one['visited'].values()))
        entry['solver_seconds'] = one['solver_seconds']
        for n,rows in prior.items():
            v = exact(rows,axes)
            entry[str(n)] = [len(v),len(target-v),len(v-target)]
        chk = set(project(checked,axes)['front'])
        entry['checked'] = [len(target-chk),len(chk-target)]
        r['views'][name] = entry
        print(name,len(target),len(target-screen),len(screen-target),entry['checked'],
              [entry[str(i)] for i in prior])
    r['sign'],r['gap'],r['shift'] = {},{},{}
    for axis in AXES:
        ids = [k for k,v in b.items() if v['metrics'].get(axis) is not None]
        def values(rows):
            return {k:rows[k]['metrics'][axis] for k in ids}
        y,x = values(b),values(a)
        r['sign'][axis] = signs([(x[i]-x[j],y[i]-y[j]) for i,j in combinations(ids,2)])
        r['gap'][axis] = {}
        for n,rows in prior.items():
            z = values(rows)
            g = np.array([abs(z[k]-y[k]) for k in ids])
            r['gap'][axis][str(n)] = [float(g.mean()),float(g.max()),int((g==0).sum())]
        z,u = values(prior[0]),values(prior[6])
        r['shift'][axis] = max(abs(u[k]-z[k]) for k in ids)
    if any(k not in r['hashes'] for k in plan['pilots']):
        raise ValueError('missing pilot')
    r['evaluations'] = len(a)*(36+3*sum(len(s['devices']) for s in plan['stages']))
    r['eligible'] = sum(not row['reasons'] for row in b.values())
    r['proposals'] = {s['reason']['axis']:[round(x['observed']-x['incumbent'],12)
                       for x in s['history']] for s in plan['stages']}
    export(out,r,a,b,prior)
    write(out/'audit.json',r)
    print(r['sign'],r['seconds'],r['replay_s'],sum(r['visited'].values()),r['skipped_builds'])
    if any(any(v['checked']) for v in r['views'].values()):
        raise ValueError('unresolved frontier')


if __name__=='__main__':
    out,archive,discrete,integrated = map(Path,sys.argv[1:5])
    audit(out,archive,jobs(discrete,integrated))
