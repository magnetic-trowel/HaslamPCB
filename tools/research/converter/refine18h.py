# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Conforming bisection using exact endpoint keys and the reference split templates."""
import numpy as np
from numba import njit
from mesh2 import Mesh,_edges


@njit(cache=True)
def key(a,b):
    p = (a[0],a[1],a[2])
    q = (b[0],b[1],b[2])
    return (p,q) if p<q else (q,p)


@njit(cache=True)
def cuts(xyz,indices):
    # Intern split edges once. Preserve coincident edges at barrel tees.
    selected = {key(xyz[i,(j+1)%3],xyz[i,(j+2)%3]):True for i,j in indices}
    sides = np.zeros((len(xyz),3),np.bool_)
    for i in range(len(xyz)):
        for j in range(3):
            sides[i,j] = key(xyz[i,(j+1)%3],xyz[i,(j+2)%3]) in selected
    return sides


class FastMesh(Mesh):
    def refine(self,marked,*,longest=False,project=False):
        if not longest or not len(marked) or (project and len(marked)!=1):
            return super().refine(marked,longest=longest,project=project)
        # Retain the reference norm and tie order on almost equilateral faces.
        indices = np.array([(i,max(range(3),key=lambda j:
            np.linalg.norm(self.xyz[i,(j+1)%3]-self.xyz[i,(j+2)%3]))) for i in marked])
        selected = cuts(self.xyz,indices)
        counts = selected.sum(axis=1)
        parent = np.repeat(np.arange(len(counts)),counts+1)
        result = self.xyz[parent]
        offsets = (counts+1).cumsum()-counts-1
        if project:
            i,j = indices[0]
            a,b = _edges(self.xyz[i])[j]
            c = self.xyz[i,j]
            frac = (c-a)@(b-a)/((b-a)@(b-a))
            if not 0<frac<1:
                raise ArithmeticError('outside projection')
            foot = a+frac*(b-a)
        for k in np.flatnonzero(counts):
            n = counts[k]
            j = 0 if n==3 else next(i for i in range(3) if selected[k,i]==(n==1))
            tri = self.xyz[k]
            a,b,c = tri[j],tri[(j+1)%3],tri[(j+2)%3]
            start = offsets[k]
            if n==1:
                x = foot if project else (b+c)/2
                result[start:start+2] = ((a,b,x),(a,x,c))
            else:
                y,z = (a+c)/2,(a+b)/2
                if n==3:
                    x = (b+c)/2
                    result[start:start+4] = ((a,z,y),(z,b,x),(y,x,c),(x,y,z))
                elif np.linalg.norm(b-y)<np.linalg.norm(c-z):
                    result[start:start+3] = ((a,z,y),(z,b,y),(b,c,y))
                else:
                    result[start:start+3] = ((a,z,y),(z,b,c),(y,z,c))
        return FastMesh(result,self.sheet[parent],self.thickness[parent],self.electrodes,
                        tuple(self.pads[i] for i in parent),tuple(self.nets[i] for i in parent))
