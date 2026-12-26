# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M2 dense quasi-static surface PEEC, SI. Complex amplitudes are RMS."""
from dataclasses import dataclass
from typing import Protocol
from math import pi
import numpy as np
from scipy import sparse as sp, linalg
from scipy.spatial.distance import cdist
from scipy.sparse.csgraph import connected_components
from scipy.sparse.linalg import spsolve

from .surface_mesh import topology
from .panel_integrals import reserve

MU0 = 4e-7*pi
EPS0 = 8.8541878128e-12


from haslam.physics.diffusion import Unsupported


class Operator(Protocol):
    """Backend contract. A replacement consumes the very same surface and ports."""
    estimate: int
    delay_s: float
    resonance_floor_Hz: float | None
    def apply(self, x, *, transpose=False): ...
    def solve(self, positive, negative, amps=1.): ...


def _dot(a, b):
    return np.einsum('ij,ij->i', a, b)


def _potential(p, tri, normal):
    """Exact integral of 1/r on each source triangle at its receiver point.

    In-plane divergence theorem gives signed edge distances times line
    potentials, minus |height| times the unsigned solid angle.
    """
    a, b, c = (tri-p[:, None, :]).transpose(1, 0, 2)
    ra, rb, rc = (np.sqrt(_dot(x, x)) for x in (a, b, c))
    h = abs(_dot(a, normal))
    value = np.zeros_like(h)
    for u, v, r, s in ((a,b,ra,rb), (b,c,rb,rc), (c,a,rc,ra)):
        edge = v-u
        length = np.sqrt(_dot(edge, edge))
        signed = _dot(u, np.cross(edge, normal))/length
        value += 2*signed*np.arctanh(np.minimum(length/(r+s), 1-1e-15))
    den = ra*rb*rc + _dot(a, b)*rc + _dot(b, c)*ra + _dot(c, a)*rb
    return value - 2*h*np.arctan2(abs(_dot(a, np.cross(b, c))), den)


def geometry(mesh):
    xyz = mesh.xyz
    center = xyz.mean(axis=1)
    cross = np.cross(xyz[:,1]-xyz[:,0], xyz[:,2]-xyz[:,0])
    area = np.linalg.norm(cross, axis=1)/2
    if not np.isfinite(area).all() or np.any(area <= 0):
        raise ValueError("degenerate face")
    return center, area, cross/(2*area[:, None])


def kernel(mesh, geo, *, changed=None):
    """Panel averages. Exact source integration near, centroid expansion far."""
    center, area, normal = geo
    tri = mesh.xyz
    delta = tri-center[:, None, :]
    radius = np.linalg.norm(delta, axis=2).max(axis=1)
    cov = delta.transpose(0, 2, 1) @ delta/12
    trace = np.trace(cov, axis1=1, axis2=2)
    G = cdist(center, center)
    for start in range(0, len(center), 32):
        rows = slice(start, start+32)
        d = G[rows]
        near = d < 2*(radius[rows, None]+radius)
        far = ~near
        if changed is not None:
            active = changed[rows,None] | changed
            near &= active
            far &= active
            d[~active] = 1.  # overwritten by retained volume integrals
        i, j = np.nonzero(near)
        for k in range(0, len(i), 8192):
            a, b = i[k:k+8192]+start, j[k:k+8192]
            g = sum(_potential(center[a]+.5*delta[a, v], tri[b], normal[b]) for v in range(3))
            d[a-start, b] = g/(3*area[b])
        i, j = np.nonzero(far)
        for k in range(0, len(i), 8192):
            a, b = i[k:k+8192]+start, j[k:k+8192]
            r = d[a-start, b]
            direction = (center[a]-center[b])/r[:, None]
            moment = np.einsum('ij,ijk,ik->i', direction, cov[a]+cov[b], direction)
            d[a-start, b] = (1+(3*moment-trace[a]-trace[b])/(2*r*r))/r
    # For a triangle the autocorrelation on each sector of T-T falls as
    # (1-r)^2. Radial integration leaves the line potential of each side.
    lengths = np.linalg.norm(tri-np.roll(tri, 1, axis=1), axis=2)
    other = lengths.sum(axis=1, keepdims=True)-lengths
    np.fill_diagonal(G, (8/3)*(np.arctanh(lengths/other)/lengths).sum(axis=1))
    if not np.isfinite(G).all() or np.min(G) <= 0:
        raise ArithmeticError("invalid panel integral")
    return (G+G.T)/2


def skin_ratio(t, rho, f):
    """Symmetric slab internal impedance divided by DC sheet resistance."""
    h = t*np.sqrt(1j*2*pi*f*MU0/rho)/2
    return h/np.tanh(h) if f else np.ones_like(t)


def _mass(B, arms, variance, weights):
    local = (arms @ arms.transpose(0, 2, 1)+variance[:, None, None])*weights[:, None, None]
    k = np.arange(3*len(local)).reshape(-1, 3)
    A = sp.coo_matrix((local.ravel(), (np.repeat(k, 3), np.tile(k, (1, 3)).ravel())),
                      shape=(3*len(local),)*2)
    return (B.T @ A.tocsr() @ B).tocsr()


def _flux(B, G, arms, variance):
    # Project the constant part of each RT0 basis. Retain the leading
    # within-face variance of the linear part as a local correction.
    H = np.zeros((B.shape[1],)*2)
    for axis in range(3):
        W = sum(sp.diags(arms[:, k, axis]) @ B[k::3] for k in range(3))
        H += W.T @ (G @ W)
    divergence = B[::3]+B[1::3]+B[2::3]
    H += (divergence.T @ sp.diags(G.diagonal()*variance) @ divergence).toarray()
    return (H+H.T)*(MU0/(8*pi))


def _volume_self(mesh, geo, *, surfaces=False):
    """Exact radial integral for a pair of identical triangles at depth d.
    Average over azimuth and the triangular distribution of depth differences.
    """
    tri = mesh.xyz
    u, w = np.polynomial.legendre.leggauss(48)
    z, wz = np.polynomial.legendre.leggauss(10)
    z = (z+1)/2
    result = np.zeros(len(tri))
    for i in range(3):
        # At height zero the angular integrand is proportional to 1/r.
        # asinh coordinates resolve long thin triangles.
        start = tri[:, i-1]-tri[:, i]
        edge = tri[:, i-2]-tri[:, i-1]
        length = np.linalg.norm(edge, axis=1)
        height = 2*geo[1]/length
        a = _dot(start, edge)/length
        lo, hi = np.arcsinh(a/height), np.arcsinh((a+length)/height)
        half = (hi-lo)/2
        r = height[:, None]*np.cosh(lo[:, None]+half[:, None]*(u+1))
        # Opposite surface currents have one fixed separation.
        for d, weight in ([(1.,1.)] if surfaces else zip(z, wz*(1-z))):
            h = mesh.thickness[:, None]*d/r
            s = np.hypot(1., h)
            radial = (s-2*h*h*s+2*h**3)/3 - h + h*h*np.arcsinh(1/h)
            result += 4*weight*half/length*(radial @ w)
    return result


def _volume(mesh, geo, G, *, changed=None):
    """Finite thickness magnetic average. Separate from the charge operator."""
    center, area, normal = geo
    tri = mesh.xyz
    delta = tri-center[:, None, :]
    radius = np.linalg.norm(delta, axis=2).max(axis=1)
    t = mesh.thickness
    out = G.copy()
    # Sample both depths on nearby, distinct faces, including folded shells.
    u, w = np.polynomial.legendre.leggauss(2)
    for start in range(0, len(center), 32):
        rows = slice(start, start+32)
        near = cdist(center[rows], center) < (radius[rows, None]+radius+4*(t[rows, None]+t))
        if changed is not None:
            near &= changed[rows,None] | changed
        i, j = np.nonzero(near)
        i += start
        keep = i != j
        i, j = i[keep], j[keep]
        for k in range(0, len(i), 8192):
            a, b = i[k:k+8192], j[k:k+8192]
            val = 0.
            for du, wu in zip(u, w):
                for dv, wv in zip(u, w):
                    offset = .5*(normal[a]*(du*t[a,None])-normal[b]*(dv*t[b,None]))
                    for v in range(3):
                        val += wu*wv*_potential(center[a]+offset+.5*delta[a,v], tri[b], normal[b])
            out[a,b] = val/(12*area[b])
    if changed is None:
        np.fill_diagonal(out, _volume_self(mesh, geo))
    elif changed.any():
        from dataclasses import replace
        subset = replace(mesh,xyz=tri[changed],thickness=t[changed])
        out[changed,changed] = _volume_self(subset,geometry(subset))
    return (out+out.T)/2


def workspace(n, e, v, ac):
    # Dense assembly plus factor, bounded kernel tiles, and sparse topology.
    return (16 << 20) + 4096*(e+v+n) + (96*(e+v)**2+64*n*n if ac else 32*(e+v)**2)


def maxwell(mesh, *, grant, eps_r=1.):
    """Independent unit-voltage drives. Equal net labels explicitly tie sheets
    for this electrostatic experiment only. Infinity is the voltage reference.
    """
    if not np.isfinite(eps_r) or eps_r < 1:
        raise ValueError("invalid dielectric")
    n = len(mesh.xyz)
    reserve(grant, (16 << 20)+128*n*n+4096*n)
    names = tuple(dict.fromkeys(mesh.nets))
    A = np.equal.outer(mesh.nets, names).astype(float)
    G = kernel(mesh, geometry(mesh))
    q = linalg.solve(G, A, assume_a='pos')*(4*pi*EPS0*eps_r)
    C = A.T @ q
    if np.linalg.eigvalsh(C)[0] <= 0 or np.linalg.norm(C-C.T) > 1e-10*np.linalg.norm(C):
        raise ArithmeticError("electrostatic energy or reciprocity")
    return names, C, q


@dataclass
class Response:
    voltage: dict
    current: np.ndarray
    charge: np.ndarray
    sheet_A_m: np.ndarray
    heat_W: np.ndarray
    residual: float
    kcl_A: float
    balance_W: float


class Dense:
    """At one frequency, [R+jωL, -Dᵀ; D, Y+jωC] [i,v] = [0, i_ext]."""

    def __init__(self, mesh, frequency, *, grant, eps_r=1., loads=(), edge_s=None, sparse_dc=False):
        if not (np.isfinite([frequency, eps_r]).all() and frequency >= 0 and eps_r >= 1):
            raise ValueError("invalid medium or frequency")
        if edge_s is not None and (not np.isfinite(edge_s) or edge_s <= 0):
            raise ValueError("invalid edge")
        n = len(mesh.xyz)
        reserve(grant, 4096*n)
        self.mesh = mesh
        self.names = [p.name for p in mesh.electrodes]
        B, D, nodes = topology(mesh)
        v, e = D.shape
        self.estimate = workspace(n, e, v, frequency > 0)
        reserve(grant, self.estimate)
        self.B, self.D, self.e, self.nodes = B, D, e, nodes
        center, area, normal = geo = geometry(mesh)
        self.area = area
        self.arms = (center[:, None, :]-mesh.xyz)/2
        self.variance = np.sum(self.arms**2, axis=(1, 2))/12
        extent = np.ptp(mesh.xyz.reshape(-1, 3), axis=0)
        self.delay_s = np.linalg.norm(extent)*np.sqrt(eps_r)/299792458
        self.resonance_floor_Hz = None
        band = max(frequency, .35/edge_s if edge_s else 0.)
        if band*self.delay_s > .05:
            raise Unsupported("electrical size requires distributed verification")
        t = mesh.thickness
        rho = mesh.sheet*t
        if np.any(t*np.sqrt(pi*MU0*band/rho) > 1):
            raise Unsupported("asymmetric through-thickness proximity unresolved")
        self.f = frequency
        self.w = 2*pi*frequency
        self.Zsheet = mesh.sheet*skin_ratio(t, rho, frequency)
        # The static volume kernel below already includes the internal
        # magnetic energy. Use the dissipative part of the skin model only.
        Z = _mass(B, self.arms, self.variance, self.Zsheet.real/area)
        Y = (sp.csr_matrix((v,v)) if sparse_dc and not frequency and not loads else
             np.zeros((v, v), dtype=complex if frequency else float))
        self.loads = []
        for plus, minus, resistance in loads:
            if plus == minus or not np.isfinite(resistance) or resistance <= 0:
                raise ValueError("need a positive load between different ports")
            i, j = self.names.index(plus), self.names.index(minus)
            Y[i,i] += 1/resistance
            Y[j,j] += 1/resistance
            Y[i,j] -= 1/resistance
            Y[j,i] -= 1/resistance
            self.loads.append((i, j, resistance))
        self.gauges = []
        if frequency:
            G = kernel(mesh, geo)
            self.L = _flux(B, _volume(mesh, geo, G), self.arms, self.variance)
            try:
                linalg.cholesky(self.L)
            except linalg.LinAlgError as exc:
                raise Unsupported("nonpositive current kernel, refine geometry") from exc
            Z = Z.toarray()+1j*self.w*self.L
            # Potential unknowns share ideal pad faces. KCL seam nodes have no charge.
            A = np.zeros((n, v))
            A[np.arange(n), nodes] = 1
            try:
                self.qmap = linalg.solve(G, A, assume_a='pos')*(4*pi*EPS0*eps_r)
            except linalg.LinAlgError as exc:
                raise ArithmeticError("charge kernel lost positive definiteness") from exc
            C = A.T @ self.qmap
            # In a connected graph of m nodes lambda_2(DD^T) >= 4/m^2
            # by bounding a zero-mean potential's variance by its range.
            # On the nonconstant modes this bounds the first lossless LC
            # resonance from below. Use the zero-frequency internal energy.
            _, component = connected_components(abs(D) @ abs(D).T)
            largest = np.bincount(component).max()
            lc = np.linalg.norm(self.L, np.inf)*np.linalg.norm(C, np.inf)
            self.resonance_floor_Hz = 1/(pi*largest*np.sqrt(lc))
            if band > self.resonance_floor_Hz/3:
                raise Unsupported("cannot exclude an in-band distributed resonance")
            Y += 1j*self.w*C
            self.matrix = np.block([[Z, -D.T.toarray()], [D.toarray(), Y]])
        else:
            graph = (abs(D) @ abs(D).T + sp.csr_matrix(abs(Y)))
            _, self.component = connected_components(graph)
            self.gauges = np.unique(self.component, return_index=True)[1]
            self.matrix = sp.bmat([[Z, -D.T], [D, sp.csr_matrix(Y)]], format='csr')
        self._factor = None

    def apply(self, x, *, transpose=False):
        return (self.matrix.T if transpose else self.matrix) @ x

    def solve(self, positive, negative, amps=1.):
        if positive == negative or not np.isfinite(amps) or (not self.f and np.iscomplexobj(amps)):
            raise ValueError("invalid drive")
        i, j = self.names.index(positive), self.names.index(negative)
        rhs = np.zeros(self.matrix.shape[0], dtype=self.matrix.dtype)
        rhs[self.e+i], rhs[self.e+j] = amps, -amps
        if self.f:
            if self._factor is None:
                self._factor = linalg.lu_factor(self.matrix)
            x = linalg.lu_solve(self._factor, rhs)
        else:
            if self.component[i] != self.component[j]:
                raise ValueError("open DC circuit")
            keep = np.ones(len(rhs), bool)
            keep[self.e+self.gauges] = False
            x = np.zeros_like(rhs)
            x[keep] = spsolve(self.matrix[keep][:, keep], rhs[keep])
        residual = self.apply(x)-rhs
        current, v = x[:self.e], x[self.e:]
        q = self.qmap @ v if self.f else np.zeros(len(self.area))
        local = (self.B @ current).reshape(-1, 3)
        J = np.einsum('ni,nij->nj', local, self.arms)/self.area[:, None]
        heat = self.Zsheet.real*(self.area*np.sum(abs(J)**2, axis=1)
                                 + self.variance*abs(local.sum(axis=1))**2/self.area)
        delivered = sum(abs(v[a]-v[b])**2/R for a, b, R in self.loads)
        balance = ((v[i]-v[j])*np.conj(amps)).real - delivered - heat.sum()
        error = np.max(abs(residual))
        if not np.isfinite(error) or error > 1e-8*max(1., abs(amps)):
            raise ArithmeticError("field residual unresolved")
        return Response(dict(zip(self.names, v)), current, q, J, heat,
                        error, np.max(abs(residual[self.e:])), balance)
