# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Local Dirichlet corrections to the parent's Maxwell matrix."""
from collections import defaultdict
from time import perf_counter
import numpy as np
from scipy import sparse
import shapely as sh
from noise16i import EPS
from surface16k import patches
from evolve16d import shapes


def retain(path,bounds,pitch):
    def store(K,voltage,faces,half,names,C):
        n = len(names)
        interior = K[n:,n:].tocsr()
        np.savez(path.with_suffix('.local.npz'),bounds=bounds,h=pitch,names=names,C=C,
                 p=interior.indptr,j=interior.indices,w=interior.data,V=voltage,
                 faces=np.asarray(faces)-n,half=half)
    return store


def correction(A,V,edges,halo=1):
    """Energy derivative and a local Schur correction. Potentials V have
    one column per driven terminal. Clamp exterior changes to zero.
    """
    i,j,w = edges
    u = np.unique(np.r_[i,j[j>=0]])
    for _ in range(halo):
        u = np.union1d(u,A[u].indices)
    if len(u)>4096:
        raise ValueError('nonlocal edit')
    terminals = V.shape[1]
    # A negative id -(k+1) denotes a terminal of prescribed potential.
    u = u[u>=0]
    if not len(u):
        return np.zeros((terminals,terminals)),0
    ids = np.r_[i,j]
    rows = np.flatnonzero(ids>=0)
    cols = rows%len(i)
    signs = np.where(rows<len(i),1.,-1.)
    incidence = sparse.csr_matrix((signs,(np.searchsorted(u,ids[rows]),cols)),shape=(len(u),len(i)))
    dv = V[i]-V[j.clip(min=0)]
    fixed = j<0
    dv[fixed] += V[0]-np.eye(terminals)[-1-j[fixed]]
    rhs = incidence @ (w[:,None]*dv)
    frozen = dv.T @ (w[:,None]*dv)
    block = A[u][:,u]+incidence.multiply(w) @ incidence.T
    x = sparse.linalg.splu(block.tocsc(),diag_pivot_thresh=0.).solve(rhs)
    if not np.isfinite(x).all() or abs(block @ x-rhs).max()>1.e-8:
        raise ArithmeticError('local residual')
    return EPS*(frozen-rhs.T @ x),len(u)


class Local:
    def __init__(self,path):
        with np.load(path.with_suffix('.local.npz'),allow_pickle=False) as s:
            self.V,self.C,self.faces,self.half = (s[k] for k in ('V','C','faces','half'))
            self.A = sparse.csr_matrix((s['w'],s['j'],s['p']),shape=(len(self.V),)*2)
            self.h = float(s['h'])
            self.x,self.y = s['bounds'][:2]
            self.names = list(s['names'])
        self.shape = self.faces.shape[-2:]

    def links(self,edits):
        pieces = []
        h = self.h
        ny,nx = self.shape
        for (net,layer),g,sign in edits:
            if g.is_empty or net not in self.names:
                continue
            a,b,c,d = g.bounds
            if a<self.x or b<self.y or c>self.x+nx*h or d>self.y+ny*h:
                raise ValueError('edit outside parent')
            j,i,f = patches(g.wkb,self.x,self.y,h,nx,ny)
            core,air = self.faces[layer,:,j,i].T
            terminal = np.full(len(i),-1-self.names.index(net))
            t = self.half[j,i]
            df = f*sign
            pieces.extend([(core,terminal,df*h*h/t),(air,terminal,df*h),
                           (core,air,-df*h*h/(t+h))])
        if not pieces:
            return None
        return tuple(np.concatenate(x) for x in zip(*pieces))

    def delta(self,edits,halo=1):
        links = self.links(edits)
        if links is None:
            return np.zeros_like(self.C),0
        return correction(self.A,self.V,links,halo)


def geometry(p,pos,angles,tracks):
    # Index by immutable primitives. Match unchanged shapes before doing
    # polygon booleans. Keep the previous fill until KiCad refills the child.
    groups = defaultdict(dict)
    for t in tracks:
        groups[t.net,t.layer][t] = t
    for k,part in p.items():
        for net,g,pt in shapes(part,pos[k],angles.get(k,0)):
            groups[net,0][g.wkb] = g
    return groups


def changes(old,new):
    for key in old.keys()|new.keys():
        before,after = old.get(key,{}),new.get(key,{})
        if before.keys()==after.keys():
            continue
        def polygon(v):
            return v.line().buffer(v.width/2,quad_segs=6) if hasattr(v,'line') else v
        a = sh.union_all([polygon(v) for v in before.values()])
        b = sh.union_all([polygon(v) for v in after.values()])
        yield key,b-a,1.
        yield key,a-b,-1.


def screen(source,p,pos,angles,tracks,intent,base,ctx):
    field = Local(source)
    old = geometry(p,pos,angles,tracks)
    calls = ctx['calls']
    terms = []
    for key,w in intent.get('sensitivity',{}).items():
        i,j = map(field.names.index,key.split('/'))
        if field.C[i,j]<0:
            terms.append((i,j,w/field.C[i,j]))
    def predict(ts,xy,rotation):
        t = perf_counter()
        hint = base(ts,xy,rotation)
        try:
            delta,size = field.delta(changes(old,geometry(p,xy,rotation,ts)))
            hint['geometry_V'] = hint['noise_V']
            hint['noise_V'] = float(sum(w*delta[i,j] for i,j,w in terms))
            calls['local_solves'] += 1
            calls['local_nodes'] += size
            calls['parent_nodes'] += len(field.V)
        except (ValueError,ArithmeticError,RuntimeError,sh.errors.GEOSException):
            calls['fallback'] += 1
        calls['local_s'] += perf_counter()-t
        return hint
    def rank(k,poses):
        # Prescreen the pad footprints only. The short list is rerouted
        # before a second local solve considers the actual escapes.
        from itertools import islice
        rows = list(islice(poses,24))
        if not rows:
            return rows
        old_lands = list(shapes(p[k],pos[k],angles.get(k,0)))
        def score(row):
            t = perf_counter()
            edits = [((net,0),g,s) for lands,s in ((old_lands,-1.),(row[2],1.)) for net,g,_ in lands]
            try:
                delta,size = field.delta(edits)
                calls['pad_trials'] += 1
                return float(sum(w*delta[i,j] for i,j,w in terms))
            except (ArithmeticError,ValueError,RuntimeError):
                calls['pad_fallback'] += 1
                return float('inf')
            finally:
                calls['pad_s'] += perf_counter()-t
        # Keep the best geometric pose even if the linearized model
        # favors a less compact orientation.
        return [rows[0],*sorted(rows[1:],key=score)]
    ctx['rank_poses'] = rank
    return predict


def joint(p,pos,angles,ts,vs,bus,r,protected,ctx,predict,limit):
    """Alternate coupled blocker displacement and support placement.
    Preserve intermediate states so the last iteration cannot undo a win.
    """
    from cluster16h import coordinated
    from evolve16d import obstacles,allocate
    from guide16l import tighten
    from relax16f2 import relax
    from catalog13 import require
    demand = r['intent']
    mode = r.get('target',0)
    states = []
    changed = set()
    ctx['method'] = 'tighten'
    def consider(xy,rot,edges,holes,plane,moved):
        if edges==ts and xy==pos and holes==vs:
            return
        hint = predict(edges,xy,rot)
        costs = hint['noise_V'],hint['weighted_squares']
        if mode==1:
            costs = costs[::-1]
        states.append((costs,(xy,rot,edges,holes,plane,sorted(moved))))
    xy,edges,holes,plane,moved = coordinated(p,pos,angles,ts,vs,bus,ctx,limit,protected)
    changed.update(moved)
    def relax_state():
        obs = obstacles(p,xy,rot,holes,plane)
        bent = relax(edges,obs,holes,ctx,protected)
        return allocate(bent,obs,holes,demand['loads'],demand.get('heat',[]),limit,.25,protected,ctx)
    rot = angles
    edges = relax_state()
    consider(xy,rot,edges,holes,plane,changed)
    xy,rot,edges,holes,keys = tighten(p,xy,rot,edges,holes,plane,demand,protected,ctx,predict,mode)
    changed.update(keys)
    if keys:
        consider(xy,rot,edges,holes,plane,changed)
        consider(xy,rot,relax_state(),holes,plane,changed)
    require(states,'no joint change')
    ctx['calls']['joint_states'] += len(states)
    index = min(range(len(states)),key=lambda i:states[i][0])
    ctx['calls']['chosen_state'] = index
    return states[index][1]
