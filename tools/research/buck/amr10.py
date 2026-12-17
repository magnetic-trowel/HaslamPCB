# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Local refinement of conforming single-depth magnetic sheets and barrels."""
from dataclasses import dataclass
import numpy as np
from scipy import sparse
from scipy.sparse.linalg import splu
from prism import constraints,extrude
from field2 import _mass
from diffusion import cycle_field
from bench86 import condition

GRANT = 2<<30


def predictor(mesh,drives,band,grant,eps_r):
    """Sparse mixed DC solve for all port excitations. No magnetic matrix."""
    B,D,P,_,arms,var,area,*_ = constraints(mesh,drives,1,band,grant,eps_r)
    mass = _mass(B,arms,var,mesh.sheet/area)
    incidence = sparse.csr_matrix(D)
    system = sparse.bmat([[mass,incidence.T],[incidence,None]],format='csc')
    i = splu(system).solve(np.vstack([np.zeros((mass.shape[0],len(drives))),P]))[:mass.shape[0]]
    return B,arms,area,i


def indicators(mesh,B,arms,area,currents):
    """Equal opportunity for every unit port and frequency, including weak ports."""
    n = len(area)
    flux = (B @ currents).reshape(n,3,-1)
    current = np.einsum('ijk,ijl->ikl',arms,flux)/area[:,None,None]
    heat = (mesh.sheet*area)[:,None]*np.sum(abs(current)**2,axis=1)
    edges = mesh.xyz-np.roll(mesh.xyz,1,axis=1)
    size = np.linalg.norm(edges,axis=2).max(axis=1)
    altitude = 2*area/size
    # Match edges globally, including the three-way seams at via walls.
    ids = np.unique(mesh.xyz.reshape(-1,3),axis=0,return_inverse=True)[1].reshape(n,3)
    keys = (np.minimum(ids,np.roll(ids,1,axis=1))*(3*n)+
            np.maximum(ids,np.roll(ids,1,axis=1))).ravel()
    order = np.argsort(keys,kind='stable')
    e = order[keys[order]==keys[np.roll(order,1)]]
    prev = np.roll(order,1)[keys[order]==keys[np.roll(order,1)]]
    a,b = e//3,prev//3
    jump = np.zeros_like(heat)
    delta = np.einsum('ik,ikj->ij',edges.reshape(-1,3)[e],current[a]-current[b])
    err = abs(delta)**2*np.maximum(mesh.sheet[a],mesh.sheet[b])[:,None]
    np.add.at(jump,a,err)
    np.add.at(jump,b,err)
    pads = np.array(mesh.pads)>=0
    contact = np.zeros(n,bool)
    contact[a[pads[b]]] = True
    contact[b[pads[a]]] = True
    # Boundary electrodes have no pad face. Their incident flux columns
    # occur once, as do branches at multi-way barrel junctions.
    if any(e.shape.geom_type=='LineString' for e in mesh.electrodes):
        col = B.tocsc()
        singleton = np.flatnonzero(np.diff(col.indptr)==1)
        contact[col.indices[col.indptr[singleton]]//3] = True
    fold = np.ptp(mesh.xyz[:,:,2],axis=1)>0
    # A large aspect ratio is informative only where current flows.
    narrow = np.maximum(size/altitude-2,0)
    def normalized(x):
        return np.max(x/np.maximum(x.sum(axis=0),np.finfo(float).tiny),axis=1)
    features = np.column_stack([normalized(heat*(contact|fold)[:,None]),
                                normalized(heat*np.log1p(narrow[:,None])),
                                normalized(heat),normalized(jump)])
    features[pads] = 0
    if not np.isfinite(features).all():
        raise ArithmeticError('nonfinite indicator')
    return features,size


def split(mesh,fields,limit):
    features,size = indicators(mesh,*fields)
    score = features.max(axis=1)*size
    # Each shared edge can add up to three children at a barrel seam.
    if limit<=len(score):
        raise MemoryError('adaptive face limit')
    count = min((limit-len(score))//3,np.count_nonzero(score))
    if not count:
        raise MemoryError('no refinement budget')
    marked = np.argsort(-score,kind='stable')[:count]
    child = condition(mesh.refine(marked,longest=True))
    if len(child.xyz)>limit:
        raise MemoryError('adaptive face limit')
    return child,np.bincount(features[marked].argmax(axis=1),minlength=4).tolist()


@dataclass
class Result:
    field: object
    mesh: object
    history: list
    status: str


def adaptive(mesh,drives,frequencies,*,band,eps_r=4.2,grant=GRANT,rtol=None,
             levels=1,face_limit=4000,fraction=.18,observe=None):
    """One sparse predictor then optional AC corrections. A budget is not convergence."""
    freq = np.asarray(frequencies,float)
    if (freq.ndim!=1 or not freq.size or not np.isfinite(freq).all() or freq.min()<0 or
        freq.max()>band or not 0<fraction<=1 or type(levels)!=int or levels<1 or
        type(face_limit)!=int or not np.isfinite([band,eps_r]).all() or
        (rtol is not None and not 0<rtol<1)):
        raise ValueError('invalid refinement settings')
    mesh = condition(mesh)
    if len(mesh.xyz)>=face_limit:
        raise MemoryError('adaptive face limit')
    history = []
    fields = predictor(mesh,drives,band,grant,eps_r)
    cache = {} if levels>1 else None
    last = None
    for level in range(levels):
        n = len(mesh.xyz)
        limit = min(face_limit,n+max(3,int(n*fraction)))
        if limit<n+3:
            break
        mesh,marks = split(mesh,fields,limit)
        args,meta = extrude(mesh,drives,1,band=band,eps_r=eps_r,grant=grant,assembly=True,cache=cache)
        model = cycle_field(*args)
        z = model.ports.impedance(freq)
        drift = components = None
        if last is not None:
            def change(x,y):
                denom = np.maximum(np.linalg.norm(x,axis=(1,2)),np.finfo(float).tiny)
                return float(max(np.linalg.norm(x-y,axis=(1,2))/denom))
            drift = change(z,last)
            components = max(change(z.real,last.real),change(z.imag,last.imag))
        history.append(dict(before=n,faces=len(mesh.xyz),marks=marks,drift=drift,components=components))
        if observe is not None:
            observe(level,mesh,model.ports)
        if rtol is not None and len(history)>=3 and max(components,history[-2]['components'])<=rtol:
            return Result(model,mesh,history,'stable')
        if level+1<levels and face_limit<len(mesh.xyz)+3:
            break
        if level+1<levels:
            _,_,B,_,_,arms,_,area,*_ = meta
            amps = np.eye(len(drives))
            samples = np.column_stack([model.dc]+[np.column_stack([model.currents(f,u) for u in amps])
                                                   for f in freq if f>0])
            fields = B,arms,area,samples
            last = z
            del args,meta,model
    if not history:
        raise MemoryError('adaptive face limit')
    return Result(model,mesh,history,'budget')
