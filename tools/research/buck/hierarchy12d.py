# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Bounded-error hierarchical storage for the depth-one scalar Green operator."""
import numpy as np
from kernel12d import geometry_data,pairs


def compress(block,tolerance):
    """Fully pivoted adaptive cross approximation with a measured block residual."""
    m,n = block.shape
    cap = m*n//(m+n)
    residual = block.copy()
    norm = np.linalg.norm(block)
    left,right = [],[]
    for _ in range(cap):
        i,j = divmod(int(np.abs(residual).argmax()),n)
        if not residual[i,j]:
            break
        u = residual[:,j]/residual[i,j]
        v = residual[i].copy()
        left.append(u)
        right.append(v)
        residual -= u[:,None]*v
        if np.linalg.norm(residual)<=norm*tolerance:
            a,b = np.column_stack(left),np.stack(right)
            if np.linalg.norm(block-a @ b)<=norm*tolerance:
                return a,b
    return None


class Hierarchy:
    """Symmetric cluster tree. Only a leaf or an admissible tile is expanded at a time."""
    def __init__(self,mesh,cache=None,*,tolerance=1e-8,leaf=96):
        if not 0<tolerance<1 or leaf<2:
            raise ValueError('invalid hierarchy')
        n = len(mesh.xyz)
        self.shape = n,n
        self.blocks = []
        self.diag,args = geometry_data(mesh)
        self.nbytes = 0
        self.compressed = 0
        c = args[1]
        radii = np.linalg.norm(mesh.xyz-c[:,None],axis=2).max(1)+4*mesh.thickness
        old = np.full(n,-1,dtype=np.int64)

        def split(ids):
            axis = np.ptp(c[ids],axis=0).argmax()
            return np.array_split(ids[np.argsort(c[ids,axis])],2)

        def tile(a,b):
            g = np.empty((len(a),len(b)))
            pairs(g,a,b,a is b,old,np.empty((0,0)),*args)
            if a is b:
                np.fill_diagonal(g,self.diag[a])
            if not np.isfinite(g).all() or g.min()<=0:
                raise ArithmeticError('invalid panel interaction')
            return g

        def build(a,b):
            same = a is b
            low,high = c[a].min(0),c[a].max(0)
            u,v = c[b].min(0),c[b].max(0)
            gap = np.linalg.norm(np.maximum(0,np.maximum(low-v,u-high)))
            far = gap>max(2*(radii[a].max()+radii[b].max()),np.linalg.norm(high-low),np.linalg.norm(v-u))
            if far and max(len(a),len(b))<=4*leaf:
                block = tile(a,b)
                pair = compress(block,tolerance)
                if pair:
                    self.compressed += 1
                    self.blocks.append((a,b,*pair))
                    self.nbytes += sum(x.nbytes for x in pair)
                    return
            elif max(len(a),len(b))>leaf:
                if same:
                    i,j = split(a)
                    build(i,i)
                    build(i,j)
                    build(j,j)
                elif len(a)>=len(b):
                    for i in split(a):
                        build(i,b)
                else:
                    for j in split(b):
                        build(a,j)
                return
            else:
                block = tile(a,b)
            self.blocks.append((a,b,block,None))
            self.nbytes += block.nbytes

        ids = np.arange(n)
        build(ids,ids)
        if cache is not None:
            cache.update(faces=n,retained=0)

    def diagonal(self):
        return self.diag

    def __matmul__(self,w):
        out = np.zeros((len(self.diag),w.shape[1]))
        for a,b,u,v in self.blocks:
            out[a] += u @ w[b] if v is None else u @ (v @ w[b])
            if a is not b:
                out[b] += u.T @ w[a] if v is None else v.T @ (u.T @ w[a])
        return out
