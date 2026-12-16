# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Reconstruct topology from serialized KiCad copper and audit M8b.4."""
from collections import defaultdict,Counter
import csv
import json
from pathlib import Path
import numpy as np
from geometry7 import load,digest
from bench83 import candidates,frontier,oracle
from layout84 import signature,placement,Routed


def reconstruct(path):
    b = load(path)
    graph = defaultdict(set)
    def link(p,q):
        if p==q or q in graph[p]:
            raise ValueError('duplicate edge')
        graph[p].add(q)
        graph[q].add(p)
    for t in b.tracks:
        link((*t.start,t.layer),(*t.end,t.layer))
    for v in b.vias:
        link((v.x,v.y,'F.Cu'),(v.x,v.y,'B.Cu'))
    labels = {(p.x,p.y,'F.Cu'):f.ref+'.'+p.number for f in b.footprints for p in f.pads}
    # Recompute edge cuts by deletion and flood fill. Also canonicalize
    # rooted trees with all capacitor designators collapsed by role.
    def side(p,q):
        seen,work = {q},[p]
        while work:
            v = work.pop()
            if v in seen:
                raise ValueError('cycle')
            seen.add(v)
            work.extend(graph[v]-seen)
        return tuple(sorted(labels[k] for k in seen-{q} if k in labels))
    cuts = set()
    for p in graph:
        for q in graph[p]:
            if p<q:
                left,right = side(p,q),side(q,p)
                if not left or not right:
                    raise ValueError('dangling copper')
                if not left[0].startswith(('J3','J4')):
                    cuts.add(min(left,right))
    def shape(p,parent):
        children = sorted(shape(q,p) for q in graph[p]-{parent})
        name = labels.get(p,'')
        if not name and len(children)==1:
            return children[0]
        if name.startswith('C'):
            name = 'C'
        return name,tuple(children)
    roots = {v:k for k,v in labels.items()}
    return signature(sorted(cuts)),signature([shape(roots[r],None) for r in ('J1.1','J1.2','J2.1')])


def records(root):
    manifest = json.loads((root/'manifest.json').read_text())
    rows = []
    for s in manifest['seeds']:
        a,b = json.loads((root/f'{s}.json').read_text())
        for j,r in enumerate((a,b)):
            path = root/(r['id']+'.kicad_pcb')
            board = Routed(r['sites'],r['traces'],r['widths'],r['vias'])
            if (r['seed']!=s or r['index']!=j or r['sha256']!=digest(path)
                    or board.render()!=path.read_text() or r['placement']!=placement(board.sites)
                    or r['drc']['sha256']!=r['sha256'] or r['drc']['violations']
                    or r['drc']['unconnected']):
                raise ValueError('stale board record')
            topo,r['anonymous'] = reconstruct(path)
            if topo!=r['topology']:
                raise ValueError('tree mismatch')
            rows.append(r)
        if (any(a[k]!=b[k] for k in ('sites','vias','traces','topology','edit')) or
                np.flatnonzero(np.subtract(a['widths'],b['widths'])).tolist()!=[a['edit']]):
            raise ValueError('invalid pair')
    for k in ('placement','topology','sha256'):
        if len({r[k] for r in rows})!=len(rows)//(1 if k=='sha256' else 2):
            raise ValueError('duplicate '+k)
    return rows


def direction(x,y,all_pairs=False):
    if all_pairs:
        i,j = np.triu_indices(len(x)//2,1)
        i,j = 2*i,2*j
    else:
        i = np.arange(0,len(x),2)
        j = i+1
    a,b = (z[j]/z[i]-1 for z in (x,y))
    def counts(mask):
        return [(int(g),int(n)) for g,n in zip(((a*b>0)&mask).sum(0),mask.sum(0))]
    return dict(signal=counts(abs(b)>1e-8),material=counts(abs(b)>.01),
                predicted=counts(abs(a)>.04))


def compare(x,y):
    front,truth = frontier(x),oracle(y)
    error = abs(x/y-1)
    return dict(maximum=error.max(0).tolist(),p95=np.quantile(error,.95,axis=0).tolist(),
                edits=direction(x,y),placements=direction(x,y,True),
                front=len(front),reference=len(truth),shared=len(front&truth))


def protect(x,y):
    # The first quarter of complete families calibrate. Never split siblings.
    split = 2*(len(x)//8)
    bound = 1.25*np.max(abs(y[:split]/x[:split]-1),axis=0)
    keep = sorted(candidates(x[split:],bound))
    truth = oracle(y[split:])
    reduced = {keep[i] for i in frontier(y[split:][keep])}
    active = list(range(split))+[k+split for k in keep]
    final = {active[i] for i in frontier(y[active])}
    return dict(bound=bound.tolist(),holdout=len(y)-split,kept=len(keep),
                expected=len(truth),recovered=len(reduced&truth),extra=len(reduced-truth),
                lost=sorted(oracle(y)-final),false=sorted(final-oracle(y))),set(active)


def metrics(rows,label,method):
    return np.array([r[label][method]+[r['area']] for r in rows])


def timing(rows,label):
    def series(key):
        return np.array([r[label][key] for r in rows])
    ref,fast,mesh = map(series,('cold_s','seconds','mesh_s'))
    a,b = ref[1::2],fast[1::2]
    return dict(cold_median=np.median(a),trial_median=np.median(b),
                speedup=a.sum()/b.sum(),faster=int((b<a).sum()),
                pairs=(ref+mesh).sum()/(fast+mesh).sum(),
                totals=[ref.sum(),fast.sum(),mesh.sum()],
                retained=np.median([r[label]['retained']/r[label]['faces'] for r in rows[1::2]]))


def report(root):
    rows = records(root)
    start = rows[::2]
    stats = dict(families=len(start),anonymous=len({r['anonymous'] for r in start}),
                 vias=Counter(len(r['vias']) for r in start),
                 widths=Counter(w for r in rows for w in r['widths']),
                 edits=Counter(r['traces'][r['edit']][2] for r in start),
                 sites={k:[len({tuple(r['sites'][k][:2]) for r in start}),
                           len({tuple(r['sites'][k][2:]) for r in start})]
                        for k in start[0]['sites']})
    fronts = {}
    for label in ('base','fine'):
        x,y = [metrics(rows,label,k) for k in ('trial','cold')]
        fronts[label] = oracle(y)
        stats[label] = dict(compare(x,y),timing=timing(rows,label),
                            terminal=max(r[label]['max_error'] for r in rows))
        if frontier(x)!=fronts[label]:
            raise ArithmeticError('same mesh frontier changed')
    x,y = metrics(rows,'base','trial'),metrics(rows,'fine','cold')
    stats['resolution'] = compare(x,y)
    stats['protected'],active = protect(x,y)
    with (root/'buck-m8b4.csv').open('w',newline='') as f:
        out = csv.writer(f,lineterminator='\n')
        keys = ['id','sha256','placement','topology','anonymous','edit','area']
        fields = ['triangles','cold_s','seconds','mesh_s','max_error']
        out.writerow(keys+['vias','runs','edit_net','edit_mm','protected']+
            [k+'_'+v for k in fronts for v in fields+['R_ohm','L_H','pickup_V','front']])
        for i,r in enumerate(rows):
            j = r['edit']
            out.writerow([r[k] for k in keys]+[len(r['vias']),len(r['traces']),r['traces'][j][2],
                         r['widths'][j],int(i in active)]+[v for k in fronts for v in
                         [*[r[k][field] for field in fields],*r[k]['cold'],int(i in fronts[k])]])
    (root/'report.json').write_text(json.dumps(stats,allow_nan=False,indent=2))
    print(json.dumps(stats))
    return rows


if __name__=='__main__':
    import sys
    report(Path(sys.argv[1]))
