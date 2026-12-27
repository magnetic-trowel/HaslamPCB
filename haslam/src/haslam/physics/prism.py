# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Conforming triangular prism extension for M2 sheets and polygonal barrels.

Magnetoquasistatic branch model. Full-depth ideal electrodes, insulating
outer faces, equal fractional-depth connections at folds and barrel seams.
"""
from dataclasses import replace
import numpy as np
from scipy import sparse as sp
from scipy.sparse.csgraph import connected_components
from .diffusion import check_size, reduce, symmetric
from .surface_field import geometry, kernel, _volume, _volume_self, _mass
from .panel_integrals import reserve
from .surface_mesh import topology


def interactions(mesh,normal,depth,cache=None):
    n = len(normal)
    dz = mesh.thickness/depth
    layers = (np.arange(depth)-(depth-1)/2)[:,None,None]*normal*dz[:,None]
    xyz = (mesh.xyz[None]+layers[:,:,None,:]).reshape(-1,3,3)
    slab = replace(mesh,xyz=xyz,thickness=np.tile(dz,depth))
    geo = geometry(slab)
    # Only the scalar magnetic integrals are independent of topology.
    # Match ordered triangles exactly, including foil thickness and depth.
    changed = None
    ids = np.arange(n)
    if cache is not None:
        keys = [(depth,tri.tobytes(),float(t)) for tri,t in zip(mesh.xyz,mesh.thickness)]
        prior = cache.get('indices',{})
        old = np.array([prior.get(k,-1) for k in keys])
        same = np.flatnonzero(old>=0)
        cache['faces'] = n
        cache['retained'] = len(same)
        if len(prior)==n and np.array_equal(old,ids):
            return cache['matrix']
        if len(same):
            ids = np.flatnonzero(old<0)
            changed = np.tile(old<0,depth)
    G = _volume(slab,geo,kernel(slab,geo,changed=changed),changed=changed)
    if changed is not None:
        prev = cache['matrix']
        ix = np.flatnonzero(~changed)
        src = (old[same]+np.arange(depth)[:,None]*(len(prev)//depth)).ravel()
        for j in range(0,len(ix),64):
            G[np.ix_(ix[j:j+64],ix)] = prev[np.ix_(src[j:j+64],src)]
    if depth>1 and len(ids):
        # For coincident footprints, recover the exact depth average from
        # the self energies S(k) of k contiguous slices. Their second
        # difference is twice the mutual integral at separation k.
        subset = replace(mesh,xyz=mesh.xyz[ids],thickness=mesh.thickness[ids])
        flat = geometry(subset)
        before,now = np.zeros(len(ids)),G.diagonal()[ids]
        for k in range(1,depth):
            after = (k+1)**2*_volume_self(replace(subset,thickness=dz[ids]*(k+1)),flat)
            mutual = (after-2*now+before)/2
            for l in range(depth-k):
                i = ids+l*n
                G[i,i+k*n] = G[i+k*n,i] = mutual
            before,now = now,after
    if cache is not None:
        cache.update(indices={k:i for i,k in enumerate(keys)},matrix=G)
    return G


def resistance(B,arms,var,weights,avg,slope):
    """Temperature-dependent prism mass with fixed geometry and topology."""
    w = sp.diags(weights.ravel())
    rz = avg.T @ w @ avg+slope.T @ w @ slope
    rt = [_mass(B,arms,var,layer) for layer in weights]
    return sp.block_diag((*rt,rz)).toarray()


def constraints(mesh,drives,depth,band,grant,eps_r=1.,cache=None):
    if type(depth)!=int or depth<1 or not drives:
        raise ValueError("invalid prism request")
    n = len(mesh.xyz)
    reserve(grant,8192*n)
    B,D,nodes = topology(mesh)
    names = [p.name for p in mesh.electrodes]
    p = len(names)
    v,e = D.shape
    ids = np.flatnonzero(np.asarray(mesh.pads)<0)
    nz = (depth-1)*len(ids)
    dof = depth*e+nz
    retained = cache['matrix'].nbytes if cache is not None and 'matrix' in cache else 0
    reserve(grant,(64<<20)+176*dof*dof+48*(depth*n)**2+retained)
    extent = np.linalg.norm(np.ptp(mesh.xyz.reshape(-1,3),axis=0))+mesh.thickness.max()
    check_size(extent,band,eps_r)
    center,area,normal = geometry(mesh)
    # Planar triangle winding need not be globally consistent. Barrel
    # winding is already consistent in the M2 shell generator.
    normal[normal[:,2]<0] *= -1
    arms = (center[:,None]-mesh.xyz)/2
    var = np.sum(arms**2,axis=(1,2))/12
    # Stack internal nodes while retaining a single node per electrode.
    port = sp.hstack([D[:p]]*depth)
    inner = sp.kron(sp.eye(depth),D[p:])
    end = sp.coo_matrix((np.ones(len(ids)),(ids,np.arange(len(ids)))),shape=(n,len(ids)))
    z0 = sp.kron(sp.eye(depth,depth-1),end)
    z1 = sp.kron(sp.eye(depth,depth-1,k=-1),end)
    inject = sp.coo_matrix((np.ones(n),(nodes,np.arange(n))),shape=(v,n)).tocsr()[p:]
    vertical = sp.kron(sp.eye(depth),inject) @ (z0-z1)
    incidence = sp.bmat([[port,None],[inner,vertical]],format='csr')
    _,labels = connected_components(abs(incidence) @ abs(incidence).T)
    P = np.zeros((len(labels),len(drives)))
    for col,drive in enumerate(drives):
        for a,b in drive:
            P[names.index(a),col] += 1
            P[names.index(b),col] -= 1
        if np.any(np.bincount(labels,weights=P[:,col])):
            raise ValueError("open magnetic port")
    if np.linalg.matrix_rank(P)<len(drives):
        raise ValueError("dependent ports")
    keep = np.ones(len(labels),bool)
    keep[np.unique(labels,return_index=True)[1]] = False
    return B,incidence[keep].toarray(),P[keep],normal,arms,var,area,z0,z1


def extrude(mesh,drives,depth,*,band,grant,eps_r=1.,assembly=False,cache=None):
    """Each drive is a list of signed terminal pairs forming one port mode.

    E.g. [[('A0','A1'),('B1','B0')]] for a differential pair. The ordering
    of tangential fluxes is depth-major, followed by normal face fluxes.
    """
    base = constraints(mesh,drives,depth,band,grant,eps_r,cache)
    B,D,P,normal,arms,var,area,z0,z1 = base
    n = len(mesh.xyz)
    dz = mesh.thickness/depth
    # RT0 in the plane, linear normal current between the two face fluxes.
    # Their dot product vanishes pointwise in a prism.
    dzall = np.tile(dz,depth)
    avg = sp.diags(.5*dzall) @ (z0+z1)
    slope = sp.diags(dzall/np.sqrt(12)) @ (z0-z1)
    scale = mesh.sheet*depth/area
    R = resistance(B,arms,var,np.broadcast_to(scale,(depth,n)),avg,slope)
    G = interactions(mesh,normal,depth,cache)
    L = np.zeros_like(R)
    for axis in range(3):
        tang = sum(sp.diags(arms[:,k,axis]) @ B[k::3] for k in range(3))
        W = sp.hstack([sp.kron(sp.eye(depth),tang),
                       sp.diags(np.tile(normal[:,axis],depth)) @ avg],format='csr')
        L += W.T @ (G @ W)
    divergence = sp.kron(sp.eye(depth),B[::3]+B[1::3]+B[2::3])
    diag = G.diagonal()
    lt = divergence.T @ sp.diags(diag*np.tile(var,depth)) @ divergence
    ln = slope.T @ sp.diags(diag) @ slope
    L += sp.block_diag((lt,ln)).toarray()
    args = R,1e-7*symmetric(L),D,P,band,grant
    if assembly:
        return args,(mesh,depth,B,avg,slope,arms,var,scale,normal)
    return reduce(*args)
