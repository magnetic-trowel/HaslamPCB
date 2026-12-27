# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Assemble in circulation coordinates. No branch-square inductance or global QR."""
from time import perf_counter
import numpy as np
from scipy import linalg,sparse as sp
from .diffusion import cycle_basis,Spectrum,symmetric
from .surface_field import _mass
from .prism import constraints
from .magnetic_kernel import magnetic
from .energy import guard,EnergyError
from .heat_sources import prism_factors


def update_factor(b,prior=None):
    """Reuse an unchanged leading Cholesky block. Border it using the Schur complement."""
    k = 0
    if prior is not None:
        old,root = prior
        n = min(len(b),len(old))
        changed = np.nonzero(np.any(old[:n,:n]!=b[:n,:n],axis=1))[0]
        # Off-diagonal changes to a new column do not invalidate earlier pivots.
        if len(changed):
            i,j = np.nonzero(np.tril(old[:n,:n]!=b[:n,:n]))
            k = int(i[0]) if len(i) else n
        else:
            k = n
    if not k:
        return linalg.cholesky(b,lower=True),0
    factor = np.zeros_like(b)
    factor[:k,:k] = root[:k,:k]
    if k<len(b):
        border = linalg.solve_triangular(factor[:k,:k],b[:k,k:],lower=True).T
        factor[k:,:k] = border
        factor[k:,k:] = linalg.cholesky(b[k:,k:]-border @ border.T,lower=True)
    return factor,k


def project(mesh,drives,er,cache,prior=None,order=8,*,band=78e6,grant=4<<30,kernel=magnetic,energy_check=guard,observe=None):
    start = perf_counter()
    B,D,P,normal,arms,var,area,z0,z1 = constraints(mesh,drives,1,band,grant,er,cache)
    avg = sp.diags(.5*mesh.thickness) @ (z0+z1)
    slope = sp.diags(mesh.thickness/np.sqrt(12)) @ (z0-z1)
    scale = mesh.sheet/area
    geo = mesh,1,B,avg,slope,arms,var,scale,normal
    F,N = cycle_basis(D,P)
    if not N.shape[1] or avg.shape[1]:
        raise ValueError('expected single-depth prism with circulation modes')
    basis = sp.hstack([sp.csr_matrix(F),N],format='csr')
    p = P.shape[1]
    J = B @ basis
    mass = (basis.T @ _mass(B,arms,var,scale) @ basis).toarray()
    stats = dict(basis_s=perf_counter()-start,branches=len(F),cycles=N.shape[1])
    t = perf_counter()
    g = kernel(mesh,cache)
    stats['integrals_s'] = perf_counter()-t
    t = perf_counter()
    divergence = J[::3]+J[1::3]+J[2::3]
    h = (divergence.T @ sp.diags(g.diagonal()*var) @ divergence).toarray()
    for axis in range(3):
        w = sum(sp.diags(arms[:,k,axis]) @ J[k::3] for k in range(3))
        w.eliminate_zeros()
        if w.nnz:
            h += w.T @ (g @ w)
    h = symmetric(h)*1e-7
    stats['assembly_s'] = perf_counter()-t
    t = perf_counter()
    stats['energy'] = energy_check(h,mass)
    stats['energy_s'] = perf_counter()-t
    t = perf_counter()
    b = symmetric(mass[p:,p:])
    root,k = update_factor(b,prior)
    stats.update(reused_pivots=k,factor_s=perf_counter()-t)
    correction = linalg.cho_solve((root,True),-mass[p:,:p])
    dc = F+N @ correction
    resistance = symmetric(mass[:p,:p]+mass[:p,p:] @ correction)
    linalg.cholesky(resistance)
    # Whiten the inductive form using the same factor as the DC solve.
    t = perf_counter()
    white,info = linalg.lapack.dsygst(h[p:,p:],root,lower=1)
    if info:
        raise ArithmeticError('cycle whitening failed')
    tau,v = linalg.eigh(white,lower=True,driver='evd')
    if not np.isfinite(tau).all() or np.any(tau<=0):
        raise EnergyError('nonpositive diffusion time')
    stats['tau_min_s'] = float(tau[0])
    v = linalg.solve_triangular(root,v,lower=True,trans='T')
    link = h[p:,:p]+h[p:,p:] @ correction
    port = h[:p,:p]+h[:p,p:] @ correction+correction.T @ link
    mutual = v.T @ link
    residue = mutual/tau[:,None]
    instant = symmetric(port-residue.T @ mutual)
    linalg.cholesky(instant)
    full = Spectrum(resistance,instant,tau,residue,band)
    model,q = full.projection(order)
    modes = N @ (v if q is None else v @ q)
    stats['projection_s'] = perf_counter()-t
    if observe is not None:
        observe(B,arms,area,dc,modes,model)
    sources = prism_factors(geo,model,np.column_stack((dc,-modes)),scale[None,:])
    return sources,(b,root),stats
