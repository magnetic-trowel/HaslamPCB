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


def _leg(source, assembly, offset, *, radial=None):
    """Conductance square root and physical sheet and barrel moments."""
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
        if radial is not None:
            # An edge circulation exchanges current with an equipotential
            # contact at the midpoint of its boundary edge. Reconnect that
            # signed flux to the actual contact centroid on its own layer.
            ti,ei = np.nonzero(contact)
            if len(ti):
                start = origins[left[ti,ei]]
                end = np.c_[mid[ti,ei],np.full(len(ti),z[layer])]
                radial.append((np.repeat(start,2,axis=0),np.repeat(end,2,axis=0),
                               (total+rows[ti]).ravel(),jac[ti,ei].ravel()))
        values = jac.transpose(0,2,1).reshape(-1)
        parts.append(sparse.csr_matrix((values, np.repeat(indices,2,axis=0).ravel(), np.arange(0,6*n+1,3)),
                                       shape=(2*n,num)))
        centers = np.c_[tri.mean(axis=1),np.full(n,z[layer])]
        for axis in range(2):
            col = total+rows[:,axis]
            m = np.zeros((n,3))
            m[:,axis] = root
            xyz.append(centers)
            columns.append(col)
            vectors.append(m)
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
        arm(bottom, top, which, root)
        if radial is not None:
            radial.extend([(origins[ends[:,0]],bottom,which,root),
                           (top,origins[ends[:,1]],which,root)])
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


def _deposit(xyz, flow, cols, n, m, pitch, limit):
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
    radius2 = (_RADIUS*h)**2*np.sqrt(np.prod(1+((xy-origin)/(2*radii))**2,axis=1))
    return centers,radius2,b,currents,h


def _magnetic(centers,radius2,rows):
    """Positive inverse multiquadric kernel in nH. Scale the support with
    the local grid spacing, including in the remote parts of a pour.
    """
    kernel = cdist(centers[rows],centers,metric="sqeuclidean")
    kernel += .5*(radius2[rows,None]+radius2[None,:])
    np.sqrt(kernel,out=kernel)
    np.divide(.1,kernel,out=kernel)
    return kernel


def _aggregate(xyz, flow, cols, n, m, pitch, limit):
    centers,radius2,b,currents,h = _deposit(xyz,flow,cols,n,m,pitch,limit)
    return _magnetic(centers,radius2,slice(None)),b,currents,h


def _projected_energy(centers,radius2,j):
    """Galerkin energy for three Cartesian moment components per basis
    vector. A block of rows at a time avoids storing the fine N×N field.
    """
    n,_,dim = j.shape
    waves = j.reshape(n,3*dim)
    energy = np.zeros((dim,dim))
    for start in range(0,n,128):
        rows = slice(start,start+128)
        phi = _magnetic(centers,radius2,rows) @ waves
        energy += j[rows].reshape(-1,dim).T @ phi.reshape(-1,dim)
    return .5*(energy+energy.T)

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


def _circulations(s, alive, b, kernel, initial, local, order):
    """Loss-orthonormal eddy modes for independent current drives on one geometry."""
    # The gauge-fixed sheet normal matrix is symmetric positive definite.
    # Minimum degree on this sparsity pattern limits fill. Keep numerical
    # pivoting and the independent current-conservation check below.
    try:
        factor = linalg.splu((s.T @ s).tocsc(),permc_spec="MMD_AT_PLUS_A",
                             options={"SymmetricMode":True})
    except RuntimeError as exc:
        raise ValueError("singular circulation projection") from exc

    st,bt = s.T.tocsr(),b.T.tocsr()

    def induction(v):
        return kernel @ v

    def project(u):
        return (u - s @ factor.solve(st @ u))*alive

    # Grow a contiguous column basis so both orthogonalization passes
    # can use dense matrix-vector kernels without copying a strided slice.
    q = np.empty((len(local),order*len(initial)),order="F")
    residual = 0.
    flux, currents = [], []
    block = initial
    for _ in range(order):
        following = []
        for u in block:
            j = len(flux)
            step = project(u)
            scale = np.linalg.norm(u)
            for sweep in range(2):
                if j:
                    v = q[:,:j].T @ step
                    step -= q[:,:j] @ v
                if not sweep:
                    # A nearly dependent source can amplify projection
                    # error. Reproject *after* the first subtraction.
                    step = project(step)
            norm = float(np.linalg.norm(step))
            if norm <= 1e-10*scale:
                continue
            q[:,j] = step/norm
            residual = max(residual,float(np.max(np.abs(st @ q[:,j]))))
            currents.append((b @ q[:,j]).reshape(-1,3))
            field = induction(currents[-1])
            flux.append(field)
            following.append(bt @ field.ravel()+local*q[:,j])
        if not following:
            break
        block = following
    if not residual < 1.e-5:
        raise ValueError("unresolved circulation conservation")
    basis = q[:,:len(flux)]
    return residual, basis, currents, flux


def _reduce(s, alive, b, kernel, sources, dc, local, order):
    """Block Krylov projection. The drive fields share one conductor operator.

    Each column is a separate unit-step experiment. All start with the
    same least-loss sheet current. Project both source fluxes into the
    current-conserving subspace before generating successive moments.
    """
    bt = b.T.tocsr()
    fields = [kernel @ x for x in sources]
    stored = float(np.dot(local*dc,dc))
    bases = [float(np.vdot(x,f))+stored for x,f in zip(sources,fields,strict=True)]
    if not all(math.isfinite(v) and v>0 for v in bases):
        raise ValueError("non-positive drive energy")
    initial = [bt @ f.ravel()+local*dc for f in fields]
    residual,basis,currents,flux = _circulations(s, alive, b, kernel, initial, local, order)
    if not flux:
        return bases, residual, basis, None, None, None
    g = np.einsum("ijk,ljk->il",currents,flux)
    g += (basis.T*local[None,:]) @ basis
    eig, rot = np.linalg.eigh(.5*(g+g.T))
    if not np.all(eig > 0):
        raise ValueError("non-passive reduced loop")
    coupling = [np.einsum("ij,i->j",basis,f) @ rot for f in initial]
    return bases, residual, basis, rot, eig, coupling


def _port(base,eig,coupling):
    magnetic_min = float(base - np.sum(coupling**2/eig))
    if magnetic_min < -1.e-9*base:
        raise ValueError("negative magnetic energy in loop reduction")
    return dict(dc_nH=base,coupling=coupling.tolist(),high_frequency_nH=magnetic_min)


def reduce_loop(assemblies, moments, pitch, *, passive=(), order=12, limit=960):
    """Treat contact-to-contact fields as a sensitivity, independently of pad drive."""
    n = 0
    bounds = [0]
    data = []
    radial = []
    for name, assembly in assemblies:
        item = _leg(name, assembly, n, radial=radial)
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
    k,b,closed,h = _aggregate(np.vstack(points)[valid], np.vstack(vectors)[valid],
                              np.concatenate(columns)[valid],n,moments,pitch,limit)
    # Ideal electrodes impose pad currents. Only the sheet and via
    # conductors radiate in the nominal board response. The separate
    # closed drive adds straight pin links and fixed radial pad flux.
    board = (b @ dc).reshape(-1,3)
    bases,residual,basis,rot,eig,couplings = _reduce(
        s,alive,b,k,[board,closed],dc,_near(assemblies,h),order)
    model = dict(order=basis.shape[1],dc_nH=bases[0],straight_links=dict(dc_nH=bases[1]),
                 patches=len(k),patch_mm=h,kcl_residual=residual,
                 passive_nets=list(passive),local_model="Ideal electrodes, continuous normal flux, triangle self correction")
    from . import harmonics
    model["area"] = harmonics.project(moments, points, vectors, columns, radial, basis, rot)
    if rot is None:
        model["barrels"] = _barrels(assemblies,bounds,alive,dc,None)
        return model
    overlap = np.linalg.norm(basis.T @ dc)
    model["dc_overlap"] = float(overlap/np.linalg.norm(dc)) if dc.any() else 0.
    if model["dc_overlap"] > 1.e-6:
        raise ValueError("unresolved transport/circulation orthogonality")
    leg_weights = []
    for start,end in zip(bounds,bounds[1:]):
        leg = basis[start:end,:]
        leg_weights.append((rot.T @ (leg.T @ leg) @ rot).tolist())
    model.update(_port(bases[0],eig,couplings[0]))
    model.update(straight_links=_port(bases[1],eig,couplings[1]),
                 eigen_ns=eig.tolist(),legs=leg_weights,
                 barrels=_barrels(assemblies,bounds,alive,dc,(basis,rot)))
    return model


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


def amplitudes(model, f, n, factors):
    """Circulating currents per ampere of ordered drive for harmonic indices n."""
    omega = (2*np.pi*1e-9*f*n)[:, None]
    z = 1j*omega*np.asarray(model["eigen_ns"])[None, :]+factors[:, None]
    return -1j*omega*np.asarray(model["coupling"])[None, :]/z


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
    n = np.arange(1, len(harmonic_energy)+1)
    coupling = np.asarray(model["coupling"])
    a = amplitudes(model, f, n, factors)
    if currents is not None:
        currents.extend(_currents(model.get("barrels",()),harmonic_energy,a))
    weighted = a*np.sqrt(harmonic_energy*factors.real)[:,None]
    gram = (weighted.T.conj() @ weighted).real
    terms = np.einsum("ij,kij->k",gram,model["legs"])
    if not (np.all(np.isfinite(terms)) and np.all(terms >= -1e-14)
            and math.isclose(float(terms.sum()), float(np.trace(gram)), abs_tol=1.e-14, rel_tol=1e-8)):
        raise ValueError("inconsistent projected AC dissipation")
    return np.maximum(terms,0.).tolist(), float(model["dc_nH"] + a[0].real @ coupling)
