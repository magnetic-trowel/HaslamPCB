# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Frozen port excitations, incremental cycle currents on the routed network."""
import numpy as np
from collections import defaultdict
from scipy.linalg import solve
from math import dist


def loops(edges):
    """Fundamental cycle basis, with signs aligned to track orientation."""
    tree = defaultdict(list)
    basis = []
    roots = {}
    def root(k):
        roots.setdefault(k,k)
        while roots[k]!=k:
            k = roots[k]
        return k
    for i,(a,b) in enumerate(edges):
        left,right = root(a),root(b)
        if left!=right:
            roots[left] = right
            tree[a].append((b,i,1))
            tree[b].append((a,i,-1))
            continue
        # Close a -> b with the unique tree path b -> a.
        seen = {b:None}
        pending = [b]
        while a not in seen:
            v = pending.pop()
            for w,j,sign in tree[v]:
                if w not in seen:
                    pending.append(w)
                    seen[w] = (v,j,sign)
        col = np.zeros(len(edges))
        col[i] = 1.
        while a!=b:
            a,j,sign = seen[a]
            col[j] = sign
        basis.append(col)
    return np.stack(basis,axis=1) if basis else np.empty((len(edges),0))


class Response:
    """Solve the change in KVL with a fixed divergence and parent field residual.

    The linear forcing preserves the measured current at zero displacement.
    Differentiate minimized coenergy by stationarity. Acyclic sections retain
    their parent current. Unknown sections never close a cycle.
    """
    def __init__(self,r0,ports,moments,basis):
        self.r0 = np.asarray(r0)
        self.q = np.asarray(ports)
        self.M = np.asarray(moments)
        self.Z = basis
        self.mean = self.M.mean(axis=0)

    def update(self,r):
        delta = r-self.r0
        q = self.q
        if self.Z.shape[1]:
            z = self.Z
            q = q-z @ solve(z.T @ (r[:,None]*z),z.T @ (delta[:,None]*q),assume_a='pos')
        change = (self.q*delta[:,None]).T @ q
        cost = np.sum(change*self.mean)
        # Average all supplied port moments, preserving anticorrelations.
        square = np.einsum('ij,jk,ik->i',q,self.mean,q)
        return float(cost),np.maximum(square,0.),q


def network(ts,vs,bus,intent,calls,lands=()):
    data = intent.get('port_sections')
    if not data or len(data['ports'])!=len(ts):
        return
    holes = {(n,x,y) for x,y,n in vs}
    plane = set()
    if bus:
        plane = {(bus.net,*q) for q in bus.sites.values()}
    # Collapse contacts only on the top layer, except plated through vias.
    # A plane stitch takes precedence over a pad it also touches.
    pads = defaultdict(list)
    for i,(g,z,n,_) in enumerate(lands):
        if z==0:
            pads[n].append((i,g))
    def node(t,q):
        k = (t.net,*q)
        if k in plane:
            return (t.net,'plane')
        if pads[t.net] and (not t.layer or k in holes):
            from shapely import Point
            point = Point(q)
            for i,g in pads[t.net]:
                if g.covers(point):
                    return (t.net,'pad',i)
        return (k,None if k in holes else t.layer)
    edges = [(node(t,t.a),node(t,t.b)) if ok else (('a',i),('b',i))
             for i,(t,ok) in enumerate(zip(ts,data['covered']))]
    basis = loops(edges)
    calls['cycles'] = basis.shape[1]
    result = Response([dist(t.a,t.b)/t.width for t in ts],data['ports'],data['moments'],basis)
    result.edges = edges
    return result


def gradient(x,edges,incidence,width,model):
    d = edges+incidence @ x
    lengths = np.maximum(np.linalg.norm(d,axis=1),1e-8)
    change,squares,_ = model.update(lengths/width)
    return change,incidence.T @ (d*(squares/(width*lengths))[:,None])
