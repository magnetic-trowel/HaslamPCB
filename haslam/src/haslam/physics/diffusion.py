# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Volume PEEC magnetic diffusion, SI. RMS phasors, currents into positive ports.

The constraints map branch currents to injected currents. Null-space modes
describe eddies, including opposite currents on different copper faces.
"""
from dataclasses import dataclass
from functools import lru_cache
import numpy as np
from scipy import linalg
from scipy.special import erfc
class Unsupported(ValueError):
    """Geometry, excitation or band outside the validated sheet model."""


def reserve(grant, estimate):
    if type(grant) is not int or grant < estimate:
        raise MemoryError(f"dense workspace needs an estimated {estimate} bytes")


def symmetric(a):
    return (a+a.T)*.5


@dataclass
class Spectrum:
    R: np.ndarray                 # port DC resistance
    L: np.ndarray                 # instantaneous inductance
    tau: np.ndarray               # relaxation times in seconds
    g: np.ndarray                 # residue factors (sqrt ohms)
    band: float

    def impedance(self,f):
        f = np.asarray(f,float)
        if not np.isfinite(f).all() or np.any((f<0)|(f>self.band)):
            raise Unsupported("outside magnetic model band")
        s = 2j*np.pi*f[...,None,None]
        a = s*self.tau[:,None]
        return self.R+s*self.L+self.g.T @ (self.g*(a/(1+a)))

    def compact(self,order):
        return self.projection(order)[0]

    def projection(self,order):
        """Real multiport congruence at logarithmic positive shifts."""
        if type(order)!=int or order<1:
            raise ValueError("positive projection order required")
        if len(self.tau)<=order*len(self.R):
            return self,None
        shifts = np.r_[0.,np.geomspace(.25/self.tau.max(),4*np.pi*self.band,order-1)]
        snapshots = np.column_stack([self.g/(1+s*self.tau[:,None]) for s in shifts])
        q = linalg.orth(snapshots,rcond=1e-13)
        t,v = linalg.eigh(symmetric(q.T @ (self.tau[:,None]*q)))
        if np.any(t<=0):
            raise ArithmeticError("nonpassive relaxation")
        return Spectrum(self.R,self.L,t,v.T @ (q.T @ self.g),self.band),q @ v


@dataclass
class Field:
    ports: Spectrum
    dc: np.ndarray
    modes: np.ndarray
    resistance: np.ndarray

    def currents(self,f,amps):
        self.ports.impedance(f)
        a = 2j*np.pi*f*self.ports.tau
        return self.dc @ amps-self.modes @ ((a/(1+a))*(self.ports.g @ amps))


def reduce(R,L,D,P,band,grant):
    """Impose D i = P I. D must have independent rows (remove gauges)."""
    n = len(R)
    reserve(grant,(24<<20)+128*n*n)
    if not np.isfinite(band) or band<=0 or n==0 or not np.isfinite(P).all():
        raise ValueError("invalid field")
    if R.ndim==1:
        if not np.all(R>0):
            raise ValueError("invalid resistance")
        scale = np.sqrt(R)
        def whiten(x):
            return x/scale[:,None]
        A = D/scale
        H = L/scale[:,None]/scale
    else:
        root = linalg.cholesky(R)
        def whiten(x):
            return linalg.solve_triangular(root,x)
        A = linalg.solve_triangular(root,D.T,trans='T').T
        H = whiten(np.eye(n))
        H = H.T @ L @ H
    # Minimum-dissipation particular solution and orthogonal circulating modes.
    Q,T = linalg.qr(A.T,mode='full')
    k = len(D)
    if k>n or np.linalg.matrix_rank(T[:k])!=k:
        raise ValueError("dependent current constraints")
    F = Q[:,:k] @ linalg.solve_triangular(T[:k],P,trans='T')
    U = Q[:,k:]
    tau,V = linalg.eigh(symmetric(U.T @ H @ U))
    if np.any(tau<=0):
        raise Unsupported("indefinite magnetic diffusion")
    modes = U @ V
    link = modes.T @ (H @ F)
    g = link/tau[:,None]
    instant = symmetric(F.T @ H @ F-g.T @ link)
    linalg.cholesky(instant)
    model = Spectrum(F.T @ F,instant,tau,g,band)
    return Field(model,whiten(F),whiten(modes),R)


def cycle_field(R,L,D,P,band,grant):
    """Eliminate grounded incidence constraints via fundamental cycles.

    For the incremental prism path only. The dense QR control is independent.
    """
    n = D.shape[1]
    reserve(grant,(24<<20)+128*n*n)
    if not np.isfinite(band) or band<=0 or not np.isfinite(P).all():
        raise ValueError("invalid field")
    F,N = cycle_basis(D,P)
    if not N.shape[1]:
        return reduce(R,L,D,P,band,grant)
    return _cycle_spectrum(R,L,F,N,band)


def cycle_basis(D,P):
    """A particular current and sparse circulation basis for grounded incidence."""
    from scipy import sparse
    rows,n = D.shape
    # The deleted gauge in each connected component maps to a common
    # root. Parallel edges are distinct branches, including depth seams.
    A = sparse.csc_matrix(D)
    parent = list(range(rows+1))
    def root(i):
        while i!=parent[i]:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    tree,links = [],[]
    for j in range(n):
        lo,hi = A.indptr[j:j+2]
        if hi-lo not in (1,2) or abs(A.data[lo])!=1 or (hi-lo==2 and A.data[lo]!=-A.data[lo+1]):
            raise ValueError("expected grounded incidence")
        a = root(A.indices[lo])
        b = root(A.indices[lo+1] if hi-lo==2 else rows)
        if a!=b:
            tree.append(j)
            parent[a] = b
        else:
            links.append(j)
    if len(tree)!=rows:
        raise ValueError("dependent current constraints")
    lu = sparse.linalg.splu(A[:,tree])
    F = np.zeros((n,P.shape[1]))
    F[tree] = lu.solve(P)
    if not links:
        return F,sparse.csr_matrix((n,0))
    cycles = np.zeros((n,len(links)))
    cycles[links,np.arange(len(links))] = 1
    cycles[tree] = lu.solve(-A[:,links].toarray())
    N = sparse.csr_matrix(cycles)
    if (A @ N).nnz or not np.allclose(A @ F,P,rtol=0,atol=1e-13):
        raise ArithmeticError("invalid cycle basis")
    return F,N


def _cycle_spectrum(R,L,F,N,band):
    # Correct the tree solution to minimum dissipation. Diagonalize
    # magnetic energy in the resistance metric on circulating currents.
    NR = N.T @ R
    B = symmetric(NR @ N)
    F -= N @ linalg.solve(B,NR @ F,assume_a='pos')
    G = symmetric((N.T @ L) @ N)
    tau,V = linalg.eigh(G,B)
    if np.any(tau<=0):
        raise Unsupported("indefinite magnetic diffusion")
    modes = N @ V
    LF = L @ F
    link = modes.T @ LF
    g = link/tau[:,None]
    instant = symmetric(F.T @ LF-g.T @ link)
    linalg.cholesky(instant)
    model = Spectrum(symmetric(F.T @ R @ F),instant,tau,g,band)
    return Field(model,F,modes,R)


@dataclass(frozen=True)
class Bar:
    y: float
    z: float
    width: float
    thickness: float
    rho: float = 1.72e-8


def check_size(extent,band,eps_r):
    if not np.isfinite([eps_r,band,extent]).all() or eps_r<1 or band<=0:
        raise ValueError("invalid band or medium")
    if extent*np.sqrt(eps_r)*band/299792458>.05:
        raise Unsupported("propagation requires a distributed model")


def intervals(c,w,n,graded):
    a = np.linspace(0.,1.,n+1)
    if graded:
        a = .5-.5*np.cos(np.pi*a)
    return c+w*(a-.5)


def gaussian(edges,other,t):
    """Mean exp(-t²(x-x')²) over each interval pair, integrated analytically.

    Separate the linear asymptote to avoid subtracting large far-field
    primitives. Use extended Taylor terms for small scaled separations.
    """
    a,b = edges[:-1,None,None],edges[1:,None,None]
    c,d = other[None,:-1,None],other[None,1:,None]
    overlap = np.maximum(0.,np.minimum(b,d)-np.maximum(a,c))
    def tail(x):
        u = abs(x)*t
        return .5*(np.exp(-u*u)-np.sqrt(np.pi)*u*erfc(u))
    result = (np.sqrt(np.pi)*t*overlap+tail(b-c)+tail(a-d)-tail(a-c)-tail(b-d))
    result /= (b-a)*(d-c)*t**2
    h = .5*(b-a)*t
    k = .5*(d-c)*t
    q = .5*(a+b-c-d)*t
    small = (abs(q)+h+k)<.025
    second = (h*h+k*k)/3
    approx = 1-q*q-second+.5*(q**4+6*q*q*second+(h**4+k**4)/5+2*h*h*k*k/3)
    return np.where(small,approx,result)


@lru_cache(maxsize=8)
def quadrature(points):
    return np.polynomial.legendre.leggauss(points)


def bars(parts,length,pattern,ny,nz,*,band,grant,graded=True,eps_r=1.,points=160,
         assembly=False):
    """Finite parallel prisms with full end electrodes in a common local frame.

    Rows of pattern prescribe total bar currents per independent port ampere.
    The longitudinal basis is uniform along each prism. Both transverse
    coordinates are resolved. All filaments interact, including within a bar.
    """
    p = len(parts)
    pattern = np.asarray(pattern,float)
    if (not p or pattern.ndim!=2 or pattern.shape[0]!=p or not pattern.shape[1]
            or np.linalg.matrix_rank(pattern)!=pattern.shape[1] or not np.isfinite(length)
            or length<=0 or any(type(x)!=int or x<1 for x in (ny,nz,points))):
        raise ValueError("invalid prism assembly")
    n = p*ny*nz
    reserve(grant,(24<<20)+128*n*n+128*points*(ny*ny+nz*nz))
    limits,axes = [],[]
    for part in parts:
        if min(part.width,part.thickness,part.rho)<=0 or not np.isfinite(list(vars(part).values())).all():
            raise ValueError("invalid copper")
        y = intervals(part.y,part.width,ny,graded)
        z = intervals(part.z,part.thickness,nz,graded)
        for u,v in axes:
            if max(y[0],u[0])<min(y[-1],u[-1]) and max(z[0],v[0])<min(z[-1],v[-1]):
                raise ValueError("overlapping conductors")
        axes.append((y,z))
        limits.extend([(y[0],z[0]),(y[-1],z[-1])])
    extent = np.linalg.norm(np.r_[length,np.ptp(limits,axis=0)])
    check_size(extent,band,eps_r)
    area = np.concatenate([np.outer(np.diff(y),np.diff(z)).ravel() for y,z in axes])
    R = length*np.repeat([b.rho for b in parts],ny*nz)/area
    # 1/r = 2/sqrt(pi) integral exp(-t² r²) dt. Integrate on log t.
    smallest = min(np.diff(e).min() for pair in axes for e in pair)
    lo,hi = np.log(1e-10/extent),np.log(1e5/smallest)
    u,w = quadrature(points)
    t = np.exp(lo+(u+1)*(hi-lo)*.5)
    weight = 1e-7*length**2*(hi-lo)/np.sqrt(np.pi)*t*w
    weight *= gaussian(np.array([0.,length]),np.array([0.,length]),t).ravel()
    L = np.empty((n,n))
    integrate = gaussian
    if assembly:
        try:
            from .gaussian import integrate
        except ImportError:
            pass
    for i,(y,z) in enumerate(axes):
        for j,(a,b) in enumerate(axes[:i+1]):
            gy = integrate(y,a,t).reshape(ny**2,-1)
            gz = integrate(z,b,t).reshape(nz**2,-1)
            block = ((gy*weight) @ gz.T).reshape(ny,ny,nz,nz).transpose(0,2,1,3)
            ix,jx = slice(i*ny*nz,(i+1)*ny*nz),slice(j*ny*nz,(j+1)*ny*nz)
            L[ix,jx] = block.reshape(ny*nz,ny*nz)
            L[jx,ix] = L[ix,jx].T
    D = np.repeat(np.eye(p),ny*nz,axis=1)
    args = R,symmetric(L),D,pattern,band,grant
    if assembly:
        return args,[(y,z,length) for y,z in axes]
    return reduce(*args)


def buck(width=.0004):
    parts = [Bar(y,z,width if y==0 else .0004,18e-6)
             for y in (0.,.001) for z in (.0004,0.)]
    return parts,.004,np.array([[1.,0.],[-1.,0.],[0.,1.],[0.,-1.]])
