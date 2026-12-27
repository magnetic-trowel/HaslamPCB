# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Closed current moments for proposal scoring, never a substitute for extraction."""
import numpy as np


def cross(a,b):
    return a[...,0]*b[...,1]-a[...,1]*b[...,0]


def centers(board):
    pins={}
    for f in board.footprints:
        for p in f.pads:
            pins.setdefault((f.ref,p.net),{})[p.number]=(p.x,p.y)
    return {k:np.mean(list(v.values()),axis=0) for k,v in pins.items()}


def response(board,branches,cycles):
    """Combine signed forward/return flux, closing inside devices at pin centroids."""
    pins=centers(board)
    lookup={(b["a"],b["b"],b["net"]):b for b in branches}
    result=[]
    for cycle in cycles:
        area=np.zeros(3)
        residual=np.zeros(3)
        slopes=[]
        for (a,n),(b,m) in zip(cycle,cycle[1:]+cycle[:1]):
            start,end=pins[a,n],pins[b,m]
            if a==b:
                area[2]+=cross(start,end)/2
                continue
            branch=lookup[a,b,n]
            area+=branch["moment"]
            residual+=np.array(branch["span"])-np.r_[end-start,0.]
            length=np.linalg.norm(end-start)
            slopes.append(branch["self_ohm"]/max(length,1e-9))
        if not np.isfinite(area).all() or np.linalg.norm(residual)>1e-5:
            raise ValueError("unclosed commutation current")
        pts=np.array([pins[k] for k in cycle])
        polygon=cross(pts,np.roll(pts,-1,axis=0)).sum()/2
        result.append(dict(area_mm2=float(np.linalg.norm(area)),offset=float(area[2]-polygon),
                           vertical=float(np.linalg.norm(area[:2])),closure_mm=float(np.linalg.norm(residual)),
                           slopes=slopes))
    return result


def gradient(points):
    """Derivative of oriented area w.r.t. each pin's planar displacement."""
    delta=np.roll(points,-1,axis=0)-np.roll(points,1,axis=0)
    return np.column_stack((delta[:,1],-delta[:,0]))/2


def trial_cost(points,cycle,model):
    # The exact quadratic correction covers simultaneous rotation of adjacent pins.
    base=points[0]
    shift=points-base
    signed=(cross(base,np.roll(base,-1,axis=0)).sum()/2+model["offset"]
            +np.einsum("ijk,jk->i",shift,gradient(base))
            +cross(shift,np.roll(shift,-1,axis=1)).sum(axis=1)/2)
    length=np.linalg.norm(points-np.roll(points,-1,axis=1),axis=2)
    ids=[i for i,(a,n) in enumerate(cycle) if a!=cycle[(i+1)%len(cycle)][0]]
    slopes=np.asarray(model["slopes"])
    return (np.sqrt(np.hypot(signed,model["vertical"]))+
            length[:,ids] @ slopes/max(float(slopes.sum()),1e-15))
