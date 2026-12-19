# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Hold boundary currents fixed and compare cycle updates to grounded nodal solutions."""
from pathlib import Path
from time import perf_counter
import sys
import numpy as np
from scipy.sparse import csr_matrix
from scipy.sparse.csgraph import connected_components
from scipy.sparse.linalg import splu
from joint16 import parts,read,save,require
from evolve16d import Return,obstacles,tracks_of,load
from network16n import network


def check(model,rng):
    nodes = dict.fromkeys(k for edge in model.edges for k in edge)
    lookup = {k:i for i,k in enumerate(nodes)}
    ends = [lookup[k] for edge in model.edges for k in edge]
    m = len(model.edges)
    B = csr_matrix((np.tile([1.,-1.],m),(ends,np.repeat(np.arange(m),2))),shape=(len(nodes),m))
    graph = B @ B.T
    count,labels = connected_components(graph,directed=False)
    keep = np.ones(len(nodes),dtype=bool)
    keep[np.unique(labels,return_index=True)[1]] = False
    B = B[keep]
    require(B.shape[0]+model.Z.shape[1]==m,'incomplete cycle basis')
    r0,q = model.r0,model.q
    current = B @ q
    emf = r0[:,None]*q
    def reference(r):
        Y = B.multiply(1/r).tocsr()
        p = splu((Y @ B.T).tocsc()).solve(current-Y @ emf)
        i = (B.T @ p+emf)/r[:,None]
        value = i.T @ (r[:,None]*i)-2*i.T @ emf+q.T @ emf
        return i,float((value*model.mean).sum())
    results = []
    for scale in (.02,.10,.35):
        # Use positive resistance changes equivalent to local track aspect
        # ratio edits. No claim that a particular perturbation clears DRC.
        r = r0.copy()
        idx = rng.choice(m,max(1,m//8),replace=False)
        r[idx] *= rng.uniform(1-scale,1+scale,len(idx))
        t = perf_counter()
        v,s,j = model.update(r)
        fast = perf_counter()-t
        t = perf_counter()
        i,w = reference(r)
        direct = perf_counter()-t
        u = rng.uniform(-1,1,m)*r
        h = 1e-4
        slope = s @ u
        errors = []
        for factor in (1.,.25,.0625):
            step = h*factor
            diff = (reference(r+step*u)[1]-reference(r-step*u)[1])/(2*step)
            errors.append(float(abs(diff-slope)/max(1.,abs(slope))))
        frozen = float(np.sum(((q*(r-r0)[:,None]).T @ q)*model.mean))
        results.append(dict(scale=scale,cycle_s=fast,nodal_s=direct,current=float(abs(i-j).max()),
                 energy=abs(v-w),kcl=float(abs(B @ j-current).max(initial=0.)),
                 gradient_errors=errors,delta=w,frozen=frozen,max_shift=float(abs(i-q).max())))
    return results


def replay(root):
    rng = np.random.default_rng(236519)
    rows = []
    for d in sorted(root.glob('n-*')):
        if not d.is_dir():
            continue
        for k,r in read(d/'joint.json')['records'].items():
            if r['status']!='verified':
                continue
            name = r['layout']
            board = load(d/(name+'.kicad_pcb'))
            route = read(d/(name+'.route'))
            vs = [(v.x,v.y,v.net) for v in board.vias]
            plane = Return(**route['distribution_bus']) if route['pour'] else None
            pads = obstacles(parts(r['model']),route['pos'],route.get('angles',{}),vs,plane)
            model = network(tracks_of(board),vs,plane,r['intent'],{},pads)
            require(model is not None,'missing moments')
            rows.append(dict(stage=d.name,id=k,cycles=model.Z.shape[1],runs=check(model,rng)))
    save(root/'nodal.json',rows)
    print(len(rows),'assignments')


def detour_check(root):
    """Separate DRC exercise on completed parent poses, excluded from timing."""
    from evolve16d import refine
    out = root/'detour-check'
    out.mkdir(exist_ok=True)
    checks = []
    for d in sorted(root.glob('n-*')):
        if not d.is_dir():
            continue
        for name,item in read(d/'ledger.json').items():
            if (item.get('mutation') or {}).get('method')!='descent':
                continue
            r = read(d/(name+'.route'))
            parent = r['parent']
            base = read(d/(parent+'.route'))
            base.update(descent=r['descent'],graph_step=1,relax=10,intent=r['intent'])
            try:
                g = refine(out/(d.name+name+'.kicad_pcb'),d/(parent+'.kicad_pcb'),base,r['model'],
                           'descent',r['seed'],r['intent']['heat'],set(),r['width'])
                move = g['mutation']
                checks.append(dict(stage=d.name,name=name,replaced=move['work'].get('replaced',0),
                                   via_change=move['via_change']))
            except (ArithmeticError,ValueError):
                checks.append(dict(stage=d.name,name=name,rejected=True))
    save(root/'detours.json',checks)


if __name__=='__main__':
    replay(Path(sys.argv[1]))
    detour_check(Path(sys.argv[1]))
