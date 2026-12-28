# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Passive lateral-current correction on the reviewer's actual sheet mesh.

Use unit-loss coordinates q, for which ||q||² is conductor loss. The DC
solution minimizes loss subject to S.T q = I. All allowed AC departures
are in its null space. Project magnetic forcing into that space, then
reduce by symmetric Krylov projection. No inverse of a dense field matrix.
"""
import math

import numpy as np
from scipy import sparse
from scipy.sparse import linalg
from scipy.spatial.distance import cdist

from haslam.materials import RHO_CU_OHM_MM


_RADIUS = .32


def _triangle_self(tri):
    """Mean 1/r for pairs drawn uniformly from the same flat triangle.

    At separation u the overlap area falls as (1-u/u_max)². Integrate
    radially over the six triangles of the difference polygon, then along
    each outer side. The result is scale-covariant and accounts for skinny
    elements. Lengths in mm, result in reciprocal mm.
    """
    length = np.linalg.norm(tri-np.roll(tri,1,axis=1),axis=2)
    ratio = length/(length.sum(axis=1)[:,None]-length)
    return 8/3*(np.arctanh(np.minimum(np.nextafter(1.,0.),ratio))/length).sum(axis=1)


def _near(assemblies,h):
    """Restore missing intra-element field energy after bilinear projection.

    The four nodal weights of a uniform random offset give mean products
    4/9 at zero, 4/9 at one grid step and 1/9 at sqrt(2) steps. Subtract
    that mean deposited self term on a uniform grid. Keep the residual
    nonnegative for passivity. Inter-element fields still use the smoothed
    kernel, so this is a local correction, not an error bound.
    """
    cic = ((4/9)/_RADIUS+(4/9)/math.hypot(1,_RADIUS)+(1/9)/math.sqrt(2+_RADIUS**2))/h
    items = []
    for _,(_,(_,_,blocks,barrels,*_),_) in assemblies:
        for _,_,area,_,tri,_,t,_ in blocks:
            correction = area*np.maximum(0.,_triangle_self(tri)-cic)
            items.append(np.repeat(.1*t*correction/RHO_CU_OHM_MM,2))
        if barrels:
            items.append(np.zeros(len(barrels)))
    return np.concatenate(items)


def _leg(source, assembly, offset):
    """Conductance square root and vector moments, including pad and barrel flux."""
    origins, (nodes, _, blocks, barrels, _, _, z), voltage = assembly
    parts, xyz, vectors, columns = [], [], [], []
    total = offset
    dc = []

    def arm(start, end, col, weights):
        xyz.append((start+end)*.5)
        vectors.append((end-start)*weights[:,None])
        columns.append(col)

    # Crouzeix-Raviart test space. Continuity of normal current at each
    # interior edge eliminates unresolved cell circulations. Use one
    # potential per edge midpoint,
    # with electrode-boundary edges identified by their common contact.
    num = len(nodes)
    for ix, _, area, grad, tri, layer, t, _ in blocks:
        n = len(ix)
        if not n:
            continue
        # Assemble by the *physical* edge endpoints before idealizing pads.
        edges = np.stack((np.roll(tri,1,axis=1),np.roll(tri,-1,axis=1)),axis=2)
        mid = edges.mean(axis=2)
        key = mid.reshape(-1,2)
        order = np.lexsort((key[:,1],key[:,0]))
        first = np.r_[True,np.any(key[order[1:]]!=key[order[:-1]],axis=1)]
        edge = np.empty(len(order),np.int32)
        edge[order] = np.cumsum(first)-1
        counts = np.bincount(edge)[edge].reshape(n,3)
        if counts.max()>2:
            raise ValueError("nonmanifold sheet edge")
        e = edge.reshape(n,3)
        left,right = np.roll(ix,1,axis=1),np.roll(ix,-1,axis=1)
        contact = (left==right)&(left<len(nodes))&(counts==1)
        active = np.ones(first.sum(),dtype=np.int32)
        active[e[contact]]=0
        labels = np.cumsum(active)-1+num
        indices = np.where(contact,left,labels[e])
        num += int(active.sum())
        root = np.sqrt(area*(t/RHO_CU_OHM_MM))
        # The primal DC gradient is admissible in the edge test space.
        # This makes every circulation orthogonal to the DC current in
        # loss coordinates, even at a current-carrying pad boundary.
        dc.append((-np.einsum("ni,nij->nj",voltage[ix],grad)*root[:,None]).ravel())
        jac = 2*grad*root[:,None,None]
        rows = np.arange(2*n).reshape(n,2)
        values = jac.transpose(0,2,1).reshape(-1)
        parts.append(sparse.csr_matrix((values, np.repeat(indices,2,axis=0).ravel(), np.arange(0,6*n+1,3)),
                                       shape=(2*n,num)))
        centers = np.c_[tri.mean(axis=1),np.full(n,z[layer])]
        i,j = np.nonzero(contact)
        a,b = origins[indices[i,j]], np.c_[mid[i,j],np.full(len(i),z[layer])]
        for axis in range(2):
            col = total+rows[:,axis]
            m = np.zeros((n,3))
            m[:,axis] = root
            xyz.append(centers)
            columns.append(col)
            vectors.append(m)
            arm(a,b,col[i],jac[i,j,axis])
        total += 2*n
    for part in parts:
        part.resize((part.shape[0],num))
    if barrels:
        ends = np.array([(a,b) for a,b,*_ in barrels])
        root = np.array([math.sqrt(A/(L*RHO_CU_OHM_MM)) for _,_,A,L,*_ in barrels])
        parts.append(sparse.csr_matrix(((root[:,None]*[1,-1]).ravel(),ends.ravel(),
                                         np.arange(0,len(ends)*2+1,2)),shape=(len(ends),num)))
        dc.append((voltage[ends[:,0]]-voltage[ends[:,1]])*root)
        bottom = np.array([[x,y,z[l]] for _,_,_,_,x,y,l in barrels])
        top = bottom.copy()
        top[:,2] += [row[3] for row in barrels]
        which = total+np.arange(len(barrels))
        arm(origins[ends[:,0]], bottom, which, root)
        arm(bottom, top, which, root)
        arm(top, origins[ends[:,1]], which, root)
        total += len(barrels)
    s = sparse.vstack(parts, format="csr")
    # Only the connected component driven by this leg. Undriven isolated
    # metal cannot be grounded by a Dirichlet boundary on every contact.
    _, labels = sparse.csgraph.connected_components(s.T @ s, directed=False)
    ref = nodes[source]
    live = labels == labels[ref]
    used = s[:,live].getnnz(axis=1)>0
    current = np.concatenate(dc)
    if np.linalg.norm(current[~used]) > 1e-6*np.linalg.norm(current):
        raise ValueError("active contacts unresolved on the edge mesh")
    live[ref] = False
    return s[:,live], used, np.vstack(xyz), np.vstack(vectors), np.concatenate(columns), current, total


def _aggregate(xyz, flow, cols, n, m, pitch, limit):
    """Bilinear source and test weights. Zero net moment is preserved exactly.

    A piecewise-constant magnetic potential can drive non-physical vortices
    at cell boundaries. Use the same continuous hat functions in deposition
    and interpolation, even through the layer of a narrow branch.
    """
    points = np.vstack((xyz,m[:,:3]))
    h = pitch
    strength = np.linalg.norm(m[:,3:], axis=1)
    origin = np.average(m[:,:2], axis=0, weights=strength)
    radii = np.maximum(pitch, np.sqrt(np.average((m[:,:2]-origin)**2, axis=0, weights=strength)))
    # Uniform near the active patches with smooth growth into the remote
    # return. Evaluate interpolation weights in physical space.
    u = (points[:,:2]-origin)/(2*radii)
    grid = (2*radii)*np.arcsinh(u)
    levels, zi = np.unique(points[:,2], return_inverse=True)
    for _ in range(24):
        ij = np.floor(grid/h).astype(np.int64)
        left = ij.min(axis=0)
        stride, height = ij.max(axis=0)-left+2
        if len(levels)>16:
            levels, zi = np.unique(np.round(points[:,2]/h)*h,return_inverse=True)
        code = ij[:,0]-left[0]+stride*(ij[:,1]-left[1]+height*zi)
        keys = np.unique((np.unique(code)[:,None]+[0,1,stride,stride+1]).ravel())
        if len(keys)<=limit:
            break
        h *= max(1.06, math.sqrt(len(keys)/limit))
    else:
        raise ValueError("magnetic patch budget exhausted")

    def physical(indices):
        return origin+(2*radii)*np.sinh((indices*h)/(2*radii))

    xy = physical(np.column_stack((keys%stride, keys//stride%height))+left)
    centers = np.c_[xy,levels[keys//(stride*height)]]
    low, high = physical(ij),physical(ij+1)
    x,y = np.clip((points[:,:2]-low)/(high-low),0.,1.).T
    b = sparse.csr_matrix((len(keys)*3,n))
    currents = np.zeros((len(keys),3))
    nz = flow.nonzero()
    values = flow[nz]
    for j,w in ((0,(1-x)*(1-y)), (1,x*(1-y)), (stride,(1-x)*y), (stride+1,x*y)):
        index = np.searchsorted(keys, code+j)
        r = index[:len(xyz)][nz[0]]*3+nz[1]
        b += sparse.coo_matrix((values*w[nz[0]],(r,cols[nz[0]])),shape=b.shape).tocsr()
        v = w[len(xyz):,None]*m[:,3:]
        for d in range(3):
            currents[:,d] += np.bincount(index[len(xyz):],weights=v[:,d],minlength=len(keys))
    # Positive inverse multiquadric kernel. Scale the support with the
    # local grid spacing, not the size of a distant pour. Units are nH.
    kernel = cdist(centers,centers,metric="sqeuclidean")
    radius2 = (_RADIUS*h)**2*np.sqrt(np.prod(1+((xy-origin)/(2*radii))**2,axis=1))
    kernel += .5*(radius2[:,None]+radius2[None,:])
    np.sqrt(kernel,out=kernel)
    np.divide(.1,kernel,out=kernel)
    return kernel, b, currents, h

def _barrels(assemblies, bounds, alive, dc, modes):
    """Map only physical barrel rows of the energy basis back to amperes."""
    rows = []
    for i, (_, (_, mesh, _)) in enumerate(assemblies):
        pieces = mesh[3]
        # _leg appends one row per barrel after all in-plane components.
        for j, (_, _, area, length, x, y, layer) in enumerate(pieces):
            k = bounds[i+1] - len(pieces) + j
            if not alive[k]:
                continue
            root = math.sqrt(area/(length*RHO_CU_OHM_MM))
            signals = [float(dc[k]*root)]
            if modes is not None:
                basis, rotation = modes
                signals.extend(((basis[k] @ rotation)*root).tolist())
            rows.append((i,x,y,layer,signals))
    return rows


def reduce_loop(assemblies, moments, pitch, *, passive=(), order=12, limit=960):
    """Make a passive rational one-port. Return the dissipation partition per leg."""
    n = 0
    bounds = [0]
    data = []
    for name, assembly in assemblies:
        item = _leg(name, assembly, n)
        data.append(item[:-1])
        n = item[-1]
        bounds.append(n)
    mats, used, points, vectors, columns, shapes = zip(*data)
    dc = np.concatenate(shapes)
    if passive:
        dc[bounds[-1-len(passive)]:] = 0.
    s = sparse.block_diag(mats,format="csr")
    alive = np.concatenate(used)
    valid = alive[np.concatenate(columns)]
    k,b,current,h = _aggregate(np.vstack(points)[valid], np.vstack(vectors)[valid],
                               np.concatenate(columns)[valid],n,moments,pitch,limit)
    try:
        factor = linalg.splu((s.T @ s).tocsc())
    except RuntimeError as exc:
        raise ValueError("singular circulation projection") from exc

    def induction(currents):
        return np.einsum("ij,jk->ik", k,currents)

    def apply(u):
        delta = u - s  @  factor.solve(s.T @ u)
        return delta*alive

    field = induction(current)
    local = _near(assemblies,h)
    base = float(np.vdot(current,field)+np.dot(local*dc,dc))
    q = np.empty((n,order))
    flux, currents = [], []
    initial = b.T @ field.ravel()+local*dc
    scale = float(np.linalg.norm(initial))
    residual = 0.
    for j in range(order):
        step = apply(initial if not j else b.T @ field.ravel()+local*q[:,j-1])
        size = float(np.linalg.norm(step))
        for sweep in range(2):
            if j:
                v = np.einsum("ij,i->j",q[:,:j],step)
                step -= np.einsum("ij,j->i",q[:,:j],v)
            if not sweep:
                # Orthogonalizing against approximate vectors can amplify
                # spurious normal flux at every step. Project again *after*
                # the subtraction, reusing the factors of the same mesh.
                step = apply(step)
        norm = float(np.linalg.norm(step))
        if norm <= 1e-10*(size if j else scale):
            break
        q[:,j] = step/norm
        residual = max(residual,float(np.max(np.abs(s.T @ q[:,j]))))
        currents.append((b @ q[:,j]).reshape(-1,3))
        field = induction(currents[-1])
        flux.append(field)
    model = dict(order=len(flux), dc_nH=base, patches=len(k), patch_mm=h, kcl_residual=residual,
                 passive_nets=list(passive),local_model="continuous normal flux, triangle self correction")
    if not flux:
        model["barrels"] = _barrels(assemblies,bounds,alive,dc,None)
        return model
    if not math.isfinite(base) or not base > 0 or not residual < 1.e-5:
        raise ValueError("unresolved circulation conservation")
    g = np.einsum("ijk,ljk->il",currents,flux)
    basis = q[:,:len(flux)]
    overlap = np.linalg.norm(basis.T @ dc)
    model["dc_overlap"] = float(overlap/np.linalg.norm(dc)) if dc.any() else 0.
    if model["dc_overlap"] > 1.e-6:
        raise ValueError("unresolved transport/circulation orthogonality")
    g += (basis.T*local[None,:]) @ basis
    eig, rot = np.linalg.eigh(.5*(g+g.T))
    if not np.all(eig > 0):
        raise ValueError("non-passive reduced loop")
    coupling = np.einsum("ij,i->j",q[:,:len(flux)],initial) @ rot
    magnetic_min = float(base - np.sum(coupling**2/eig))
    if magnetic_min < -1.e-9*base:
        raise ValueError("negative magnetic energy in loop reduction")
    leg_weights = []
    for start, end in zip(bounds,bounds[1:]):
        leg = q[start:end,:len(flux)]
        leg_weights.append((rot.T @ (leg.T @ leg) @ rot).tolist())
    return dict(model, eigen_ns=eig.tolist(), coupling=coupling.tolist(), legs=leg_weights,
                barrels=_barrels(assemblies,bounds,alive,dc,(basis,rot)),
                high_frequency_nH=magnetic_min)


def _currents(barrels, energy, modes):
    """AC RMS per unit step over the resolved harmonics, including phase.

    The physical current is the linear combination *before* squaring.
    Keep the real transport/circulation cross term at each conductor.
    A thin QR avoids a large frequency by via array and cancellation in
    the squared response of nearly idle parallel paths.
    """
    if not barrels:
        return []
    coefficients = np.asarray([row[-1] for row in barrels])
    waves = np.column_stack((np.ones(len(energy)),modes))
    weighted = waves*np.sqrt(energy[:,None])
    factor = np.linalg.qr(np.vstack((weighted.real,weighted.imag)),mode="r")
    rms = np.linalg.norm(factor @ coefficients.T,axis=0)
    if not np.isfinite(rms).all():
        raise ValueError("nonfinite via current")
    return [(*row[:-1],float(a)) for row,a in zip(barrels,rms,strict=True)]


def redistribution(model, f, harmonic_energy, factors, *, currents=None):
    """Dissipation above the least-loss transport current, for unit step.

    Project the thickness correction onto a common effective sheet factor.
    Lateral loss is a positive quadratic form in the conductor mode amplitudes.
    Return the energy independently for each leg and the external part of
    the terminal inductance at the carrier (excludes series slab reactance).
    """
    if not model["order"]:
        if currents is not None:
            currents.extend(_currents(model.get("barrels",()),harmonic_energy,
                                      np.empty((len(harmonic_energy),0))))
        return [], model["dc_nH"]
    lam = np.array(model["eigen_ns"])
    n = np.arange(1, len(harmonic_energy)+1)
    omega = (2*np.pi*1e-9*f*n)[:,None]
    z = 1j*omega*lam[None,:]+factors[:,None]
    coupling = np.asarray(model["coupling"])
    a = -1j*omega*coupling[None,:]/z
    if currents is not None:
        currents.extend(_currents(model.get("barrels",()),harmonic_energy,a))
    weighted = a*np.sqrt(harmonic_energy*factors.real)[:,None]
    gram = (weighted.T.conj() @ weighted).real
    terms = np.einsum("ij,kij->k",gram,model["legs"])
    if not (np.all(np.isfinite(terms)) and np.all(terms >= -1e-14)
            and math.isclose(float(terms.sum()), float(np.trace(gram)), abs_tol=1.e-14, rel_tol=1e-8)):
        raise ValueError("inconsistent projected AC dissipation")
    return np.maximum(terms,0.).tolist(), float(model["dc_nH"] + a[0].real @ coupling)
