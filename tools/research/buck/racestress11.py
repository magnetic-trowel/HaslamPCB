# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Select against the union of the original draws and common pilot challenges."""
from collections import Counter
from functools import lru_cache
from pathlib import Path
from dataclasses import asdict
import json
import sys
from time import perf_counter
from stress11 import Stage,decode,jobs,digest,samples,write,read
from optimize11 import options,envelope,points,VIEWS,DIRECTIONS
from adaptive11 import dominated,fronts
from catalog9b import records,build


def seeds(archive,j,method):
    path,sha,_,d = j
    processes,cards = samples()
    rows = []
    for i,p in enumerate(processes):
        r = read(archive/f'{path.stem}.{i}.scan')
        if (r['board']!=path.stem or r['index']!=i or r['sha']!=sha or r['choice']!=asdict(d) or
                r['process']!=asdict(p) or r['pitch']!=.6 or r['fraction']!=.9 or
                r['cards']!=json.loads(json.dumps([asdict(c) for c in cards]))):
            raise ValueError('wrong seed evidence')
        rows.extend((i,v) for v in points(r,d,method,cards))
    return rows


@lru_cache(maxsize=256)
def price(q):
    return records(build(q))['partial_USD']


def variants(j,rows):
    def summarize(q):
        r = envelope(rows,q)
        return dict(key=q.key,choice=r['choice'],reasons=r['reasons'],
                    robust=dict(metrics=r['metrics'],drivers=r['drivers']),
                    partial_USD=price(q),sha=j[1])
    return [summarize(q) for q in options(j[-1])]


def check_lines(rows,c,d):
    expected = set() if d.integrated else {q.key for q in options(d)}
    if (sorted(r['vin'] for r in rows)!=[11,13,15] or
            any(r['card']!=c.label or set(r['loops'])!=expected for r in rows)):
        raise ValueError('incomplete line sweep')
    return rows


def schedule(plan,completed,axes,stage):
    """Prioritize frequent active constraints, keeping each extraction together."""
    counts = Counter()
    for r in completed.values():
        if not r['reasons'] and r['choice']['stage']==stage:
            for k,(p,label,*_) in r['robust']['drivers'].items():
                if k in axes:
                    counts[p,label] += 1
    order = {}
    for i,s in enumerate(plan['stages'],3):
        def priority(v):
            label = v['label']
            return counts[i,label],label.startswith('adapt')
        order[i] = [v['label'] for v in sorted(s['devices'],key=priority,reverse=True)]
    return sorted(order,key=lambda i:sum(counts[i,k] for k in order[i]),reverse=True),order


def replay_provider(out,j,i,stage):
    data = read(out/f'{j[0].stem}.{i}.sweep')
    if data['sha']!=j[1] or data['stage']!=stage or data['board']!=j[0].stem:
        raise ValueError('changed challenge inputs')
    table = {x['points'][0]['card']:x for x in data['fast']}
    if len(table)!=len(stage['devices']):
        raise ValueError('incomplete challenge')
    return data['common']+data['setup'],lambda c:table[c.label]


def live_provider(out,j,i,stage):
    start = perf_counter()
    p,cards = decode(stage)
    model = Stage(j,p,cards[:4])
    def solve(c):
        t = perf_counter()
        data = model.solve(c)
        return dict(points=data,seconds=perf_counter()-t)
    return perf_counter()-start,solve


def race(boards,plan,archive,views,*,provider=live_provider,out=None):
    if not views or not all(views.values()) or not plan['stages']:
        raise ValueError('empty search')
    for stage in plan['stages']:
        labels = [v['label'] for v in stage['devices']]
        if len(labels)<4 or len(set(labels))!=len(labels):
            raise ValueError('invalid challenge set')
    axes = set().union(*views.values())
    if any(DIRECTIONS.get(k)!=v for a in views.values() for k,v in a.items()):
        raise ValueError('invalid adverse direction')
    boards = list(boards)
    if not boards or len({j[0].stem for j in boards})!=len(boards):
        raise ValueError('empty or duplicate board set')
    initial,base = {},{}
    for j in boards:
        name = j[0].stem
        if digest(j[0])!=j[1] or plan['pilots'].get(name,j[1])!=j[1]:
            raise ValueError('stale PCB')
        initial[name] = seeds(archive,j,'adaptive')
        for r in variants(j,initial[name]):
            base[name+'/'+r['key']] = r
    first = {k.split('/')[0] for view in fronts(base,views).values() for k in view}
    boards.sort(key=lambda j:j[0].stem not in first)
    done,proofs,visited = {},{},{}
    cost = 0.
    for j in boards:
        name = j[0].stem
        visited[name] = []
        current = initial[name]
        incumbent = fronts(done,views)
        stages,order = schedule(plan,done,axes,j[-1].stage)
        todo = [(i,label) for i in stages for label in order[i]]
        variants_now = variants(j,current)
        previous = None
        for i,label in todo:
            proof = dominated(variants_now,incumbent,views)
            if proof is not None:
                proofs[name] = proof
                break
            if i!=previous:
                s = plan['stages'][i-3]
                cards = {c.label:c for c in decode(s)[1]}
                setup,solve = provider(out,j,i-3,s)
                cost += setup
                previous = i
            c = cards[label]
            data = solve(c)
            cost += data['seconds']
            current.extend((i,r) for r in check_lines(data['points'],c,j[-1]))
            visited[name].append([i,label])
            variants_now = variants(j,current)
        else:
            done.update({name+'/'+r['key']:r for r in variants_now})
        if digest(j[0])!=j[1]:
            raise ValueError('board changed')
    return dict(fronts={k:sorted(v) for k,v in fronts(done,views).items()},archive=done,
                proof=proofs,visited=visited,solver_seconds=cost,release=False)


if __name__=='__main__':
    out,archive,discrete,integrated = map(Path,sys.argv[1:5])
    write(out/'selection.json',race(jobs(discrete,integrated),read(out/'plan.json'),archive,VIEWS))
