# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Signed magnetic screening of alternative return corridors.

Use terminal polygons only to propose copper. Every admitted child goes
through refill and the complete routed field solve including the return.
"""
import math
from functools import lru_cache
import numpy as np
import shapely as sh
from . import commutation, loop_response


@lru_cache(maxsize=16)
def quadrature(order):
    return np.polynomial.legendre.leggauss(order)


def mutual(source, victim, order=8):
    """Neumann mutual in nH for disjoint closed filament polygons in mm."""
    # Integrate the victim analytically, using one Gaussian rule along
    # the source. Split near the closest approach to each victim segment.
    x,w=quadrature(order)
    a=np.asarray(source,float)
    b=np.asarray(victim,float)
    u=np.roll(a,-1,axis=0)-a
    v=np.roll(b,-1,axis=0)-b
    length=np.linalg.norm(v,axis=1)
    unit=v/np.where(length>0,length,1)[:,None]
    dot=u @ unit.T
    pairs=np.nonzero(dot)
    i,j=pairs
    if not len(i):
        return 0.,0.
    start=a[i]-b[j]
    tangent=u[i]
    axis=unit[j]
    scale=dot[pairs]
    def proj(r):
        return np.einsum("ij,ij->i",r,axis)
    base=proj(start)
    transverse=start-base[:,None]*axis
    normal=tangent-scale[:,None]*axis
    def closest(p,d):
        norm=np.einsum("ij,ij->i",d,d)
        return -np.einsum("ij,ij->i",p,d)/np.where(norm>0,norm,1)
    cuts=np.stack([np.zeros_like(scale),closest(transverse,normal),
                   closest(start,tangent),closest(start-v[j],tangent),
                   np.ones_like(scale)],axis=1)
    cuts=np.sort(cuts.clip(0,1),axis=1)
    half=np.diff(cuts,axis=1)/2
    # Concentrate nodes toward both ends of each subinterval.
    t=cuts[:,:-1,None]+half[:,:,None]*(1+np.sin(x*np.pi/2))
    s=base[:,None,None]+scale[:,None,None]*t
    h=np.linalg.norm(transverse[:,None,None,:]+normal[:,None,None,:]*t[...,None],axis=-1)
    if not np.isfinite(h).all() or np.any(h==0):
        raise ValueError("invalid filament separation")
    value=np.arcsinh(s/h)+np.arcsinh((length[j,None,None]-s)/h)
    parts=.1*scale*np.einsum("ijk,ij,k->i",value,half,w*np.cos(x*np.pi/2)*np.pi/2)
    return math.fsum(parts),math.fsum(abs(parts))


def proposals(board,cells,mode):
    """Choose a reference corridor through one side of a sensitive loop.

    Approximate its return on the other face. Bracket return spread and
    quadrature order so a single zero cannot win the proposal screen.
    """
    from .integrate import board_inside
    if mode not in ('balance','shield','robust'):
        raise ValueError(mode)
    if len(board.stackup.copper)!=2 or len({c['nets']['gnd'] for c in cells})!=1:
        return [],[]
    pins=loop_response.centers(board)
    h=sum(board.stackup.gaps)
    if h<=0:
        raise ValueError("invalid stack")
    zones=[]
    proof=[]
    inside=board_inside(board)
    for c in cells:
        loops=commutation.cycles(board,c)
        ground=c['nets']['gnd']
        for net in sorted(c.get('sensitive',())):
            for ref in c['roles']['controller']:
                if (ref,net) not in pins or (ref,ground) not in pins or not loops:
                    continue
                # Close at the remote divider's local reference when available.
                for other,n in sorted(pins,key=str):
                    if n!=net or other==ref:
                        continue
                    a,b=pins[ref,net],pins[other,n]
                    g=pins[ref,ground]
                    end=pins.get((other,ground),b)
                    delta=end-g
                    if np.linalg.norm(delta)<1e-6:
                        continue
                    normal=delta[::-1]*[1,-1]/np.linalg.norm(delta)
                    def trial(offset):
                        mid=(g+end)/2+normal*offset
                        scores=[]
                        for loop in loops:
                            source=np.array([[*pins[p],0.] for p in loop])
                            for depth in (h/2,h):
                                # Finite separation models distinct coplanar wires
                                # in this proposal surrogate only.
                                z=board.stackup.cu_thickness[0]
                                path=[[*a,z],[*b,z],[*end,depth],[*mid,depth],[*g,depth]]
                                low,_=mutual(source,path,24)
                                high,total=mutual(source,path,48)
                                scores.append(total if mode=='shield' else abs(high)+abs(high-low))
                                if mode=='robust':
                                    # Stress return centroid drift on both sides,
                                    # independently of dielectric spacing.
                                    for drift in (-h/4,h/4):
                                        for dz in (.9,1.1):
                                            altered=np.asarray(path)
                                            altered[3,:2]+=normal*drift
                                            altered[2:,2]*=dz
                                            perturbed,_=mutual(source,altered,48)
                                            scores.append(abs(perturbed))
                        return max(scores),mid
                    choices=[(*trial(i*h/2),i) for i in (0,-1,1,-2,2,-4,4)]
                    if mode=="robust":
                        center=min(choices,key=lambda v:v[0])[2]
                        choices.extend((*trial(i*h/2),i) for i in (center-.5,center+.5))
                    score,mid,i=min(choices,key=lambda v:v[0])
                    proof.append(dict(net=net,ends=[ref,other],mode=mode,baseline=choices[0][0],
                                      screen=score,offset_mm=i*h/2))
                    zones.append(sh.LineString([g,mid,end]).buffer(h/2))
    if not zones:
        return [],proof
    regions=[]
    for layer in board.stackup.copper:
        keep=sh.union_all([z.outline for z in board.zones if layer in z.layers and z.net!=ground and z.priority>0])
        area=sh.union_all(zones).intersection(inside).difference(keep.buffer(.21))
        for g in sh.get_parts(area.simplify(.01)):
            if g.geom_type=="Polygon" and not g.buffer(-.13).is_empty:
                regions.append(dict(net=ground,layer=layer,outline=list(g.exterior.coords),
                                    holes=[list(h.coords) for h in g.interiors]))
    return regions,proof
