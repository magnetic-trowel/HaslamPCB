# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Partial inductances of closed, signed current paths. Length in mm, output in nH."""
import numpy as np
from numba import njit
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import splu
import shapely as sh


@njit(cache=True)
def mutual(a,b):
    value=0.
    for i in range(len(a)):
        for j in range(len(b)):
            d=.04
            v=0.
            for k in range(3):
                d+=(a[i,k]-b[j,k])**2
                v+=a[i,k+3]*b[j,k+3]
            value+=v/np.sqrt(d)
    return .1*value


def segments(a,b,amps,step=.8):
    a,b=np.atleast_2d(a),np.atleast_2d(b)
    delta=b-a
    n=np.maximum(1,np.ceil(np.linalg.norm(delta,axis=1)/step).astype(int))
    idx=np.arange(len(n)).repeat(n)
    factor=np.arange(len(idx))-(np.cumsum(n)-n)[idx]+.5
    v=delta[idx]/n[idx,None]
    return np.c_[a[idx]+v*factor[:,None],v*np.atleast_1d(amps)[idx,None]]


class ReturnSheet:
    """Uniform finite-volume plane with insulated perimeter and antenna holes."""
    def __init__(self,region,z,thickness,pitch=2.):
        from scipy.spatial import cKDTree
        self.z=z
        x,y,u,v=region.bounds
        xy=np.mgrid[x+pitch/2:u:pitch,y+pitch/2:v:pitch].transpose(1,2,0)
        mask=sh.contains_xy(region,*np.moveaxis(xy,2,0))
        ids=np.full(mask.shape,-1)
        ids[mask]=np.arange(mask.sum())
        self.xy=xy[mask]
        self.tree=cKDTree(self.xy)
        edges=np.vstack([np.c_[ids[:-1].ravel(),ids[1:].ravel()],np.c_[ids[:,:-1].ravel(),ids[:,1:].ravel()]])
        i,j=edges[edges.min(1)>=0].T
        self.i,self.j=i,j
        self.g=thickness/1.724e-5
        lap=coo_matrix((np.repeat([self.g,-self.g],2*len(i)),(np.r_[i,j,i,j],np.r_[i,j,j,i])),shape=(len(self.xy),)*2)
        self.solve=splu(lap.tocsc()[:-1,:-1]).solve

    def port(self,points,amps):
        ids=self.tree.query(points[:,:2])[1]
        rhs=np.bincount(ids,weights=amps,minlength=len(self.xy))
        v=np.r_[self.solve(rhs[:-1]),0.]
        flow=(v[self.i]-v[self.j])*self.g
        d=self.xy[self.j]-self.xy[self.i]
        mid=(self.xy[self.j]+self.xy[self.i])/2
        vec=np.c_[mid,np.full(len(d),self.z),d*flow[:,None],np.zeros(len(d))]
        land=np.c_[points[:,:2],np.full(len(points),self.z)]
        link=np.c_[self.xy[ids],land[:,2]]
        return np.vstack([vec,segments(points,land,amps),segments(land,link,amps)]),v


def compact(a,cell):
    """Combine moments within cells without mixing layers or losing signed current."""
    key=np.floor(a[:,:2]/cell).astype(int)
    z=np.round(a[:,2],5)
    bins,inv=np.unique(np.c_[key,z],axis=0,return_inverse=True)
    amp=np.zeros((len(bins),3))
    np.add.at(amp,inv,a[:,3:])
    return np.c_[(bins[:,:2]+.5)*cell,bins[:,2],amp]
