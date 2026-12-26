# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Passive terminal projection of the M2 mixed current and potential system."""
from dataclasses import dataclass
from math import pi
import numpy as np
from scipy import sparse as sp, linalg
from scipy.sparse.csgraph import connected_components
from scipy.sparse.linalg import splu, LinearOperator, eigsh
from .accelerated_panels import Panels
from .surface_field import geometry, _mass, MU0, EPS0, Unsupported
from .surface_mesh import topology
from .panel_integrals import reserve


def _sym(x):
    return (x+x.T)*.5


def _basis(x):
    # Normalize independent columns before dropping numerical dependencies.
    norms = np.linalg.norm(x,axis=0)
    keep = norms>1e-13
    return linalg.orth(x[:,keep]/norms[keep],rcond=1e-9)


def _inverse(action,diag,b):
    """Batched diagonal-preconditioned CG. Stop each RHS separately."""
    x = np.zeros_like(b)
    r = b.copy()
    d = r/diag[:,None]
    rho = (r*d).sum(0)
    target = np.linalg.norm(b,axis=0)*1e-9
    for it in range(301):
        j = np.flatnonzero(np.linalg.norm(r,axis=0)>target)
        if not len(j):
            return x,it
        g = action(d[:,j])
        den = (d[:,j]*g).sum(0)
        if not np.all(den>0):
            raise Unsupported("charge projection lost positivity")
        alpha = rho[j]/den
        x[:,j] += d[:,j]*alpha
        r[:,j] -= g*alpha
        z = r[:,j]/diag[:,None]
        new = (r[:,j]*z).sum(0)
        d[:,j] = z+d[:,j]*(new/rho[j])
        rho[j] = new
    raise ArithmeticError("charge residual unresolved")


@dataclass
class Solution:
    voltage: dict
    copper: dict
    balance: float
    residual: float


@dataclass
class PortModel:
    names: tuple
    components: np.ndarray
    R: np.ndarray
    L: np.ndarray
    C: np.ndarray
    D: np.ndarray
    losses: dict
    band: float
    stats: dict

    def solve(self,f,drive,loads=(),amps=1.):
        """RMS injection. Loads are (positive,negative,complex admittance S)."""
        if not np.isfinite(f) or not 0<=f<=self.band:
            raise Unsupported("outside projected band")
        if drive[0]==drive[1] or not np.isfinite(amps):
            raise ValueError("invalid drive")
        e,v = self.D.shape[1],len(self.C)
        i,j = [self.names.index(k) for k in drive]
        s = 2j*pi*f
        Y = np.zeros((v,v),complex)
        for a,b,y in loads:
            if a==b or not np.isfinite(y) or np.real(y)<0 or (not f and np.imag(y)):
                raise ValueError("invalid passive termination")
            u,w = self.names.index(a),self.names.index(b)
            Y[u,u] += y
            Y[w,w] += y
            Y[u,w] -= y
            Y[w,u] -= y
        A = np.block([[self.R+s*self.L,-self.D.T],[self.D,Y+s*self.C]])
        rhs = np.zeros(e+v,complex)
        rhs[e+i],rhs[e+j] = amps,-amps
        keep = np.ones(e+v,bool)
        if not f:
            p = len(self.names)
            graph = np.equal.outer(self.components,self.components) | (Y[:p,:p]!=0)
            _,group = connected_components(sp.csr_matrix(graph))
            if group[i]!=group[j]:
                raise ValueError("open DC drive")
            keep[e+np.unique(group,return_index=True)[1]] = False
        x = np.zeros_like(rhs)
        x[keep] = np.linalg.solve(A[keep][:,keep],rhs[keep])
        err = np.max(abs(A @ x-rhs))
        current,voltage = x[:e],x[e:]
        heat = {net:float(np.vdot(current,H @ current).real) for net,H in self.losses.items()}
        balance = (np.vdot(x,rhs)-np.vdot(voltage,Y @ voltage)).real-sum(heat.values())
        if not np.isfinite([err,balance]).all() or err>1e-8*max(1,abs(amps)):
            raise ArithmeticError("projected residual unresolved")
        return Solution(dict(zip(self.names,voltage)),heat,balance,err)


def project(mesh, *, band, grant, method="dense", order=10, eps_r=1., reuse=None,
            spacing=.00016, edge_s=None):
    """Block DC magnetic moments, separate current and potential congruences.

    Retain all independent port voltages, internal potential snapshots and
    their incidence lifts. Resistivity is frozen at DC. Check withheld loads
    before use. No fitting to the qualification frequencies.
    """
    if (not np.isfinite([band,eps_r]).all() or band<=0 or eps_r<1 or type(order)!=int
            or not 1<=order<=32 or (edge_s is not None and not 0<edge_s<np.inf)):
        raise ValueError("invalid model request")
    names = tuple(t.name for t in mesh.electrodes)
    p,n = len(names),len(mesh.xyz)
    if not 2<=p<=32:
        raise ValueError("require 2 to 32 retained contacts")
    reserve(grant,8192*n)
    B,D,nodes = topology(mesh)
    v,e = D.shape
    size = v+e
    width = min(size,(2*order+5)*p)
    # Bound sparse factor fill, basis scratch, reduced factors and loss maps.
    work = (16<<20)+32*size**2+192*size*width+8*width**2*(24+len(set(mesh.nets)))
    reserve(grant,work)
    top = max(band,.35/edge_s if edge_s else 0)
    delay = np.linalg.norm(np.ptp(mesh.xyz.reshape(-1,3),axis=0))*np.sqrt(eps_r)/299792458
    if top*delay>.05 or np.any(mesh.thickness*pi*MU0*top>mesh.sheet):
        raise Unsupported("electrical size or copper skin limit")
    count,group = connected_components(abs(D) @ abs(D).T)
    if len(set(group[:p]))!=count:
        raise Unsupported("provide a contact on each floating island")
    center,area,_ = geometry(mesh)
    arms = (center[:,None]-mesh.xyz)/2
    variance = np.sum(arms**2,axis=(1,2))/12
    def mass(weights):
        return _mass(B,arms,variance,weights/area)
    R = mass(mesh.sheet)
    Di = D[p:]
    lu = splu(sp.bmat([[R,-Di.T],[Di,None]],format="csc"))
    panels = Panels(mesh,method,grant-work,reuse,spacing)
    W = [sum(sp.diags(arms[:,k,axis]) @ B[k::3] for k in range(3)) for axis in range(3)]
    div = B[::3]+B[1::3]+B[2::3]
    local = div.T @ sp.diags(panels.diag*variance) @ div
    def flux(x,absolute=False):
        out = (abs(local) if absolute else local) @ x
        for w in W:
            if w.nnz:
                w = abs(w) if absolute else w
                out += w.T @ panels.magnetic(w @ x)
        return out*1e-7

    # Bound the first bare LC mode using the component incidence gap,
    # a flux row-sum majorant and a numerical smallest panel eigenvalue.
    op = LinearOperator((n,n),matvec=lambda x:panels.electric(x.reshape(n,1)).ravel(),dtype=float)
    gmin = eigsh(op,k=1,which='SA',v0=np.random.default_rng(0).normal(size=n),
                 tol=1e-6,return_eigenvectors=False)[0]
    if gmin<=0:
        raise Unsupported("indefinite panel operator")
    cap_bound = 4*pi*EPS0*eps_r*np.bincount(nodes).max()/(.99*gmin)
    l_bound = flux(np.ones((e,1)),True).max()
    floor = 1/(pi*np.bincount(group).max()*np.sqrt(cap_bound*l_bound))
    if top>floor/3:
        raise Unsupported("cannot exclude distributed resonance")

    # Voltage-driven DC solves with all ports exposed. Each further block
    # supplies magnetic derivatives in the divergence-free interior space.
    rhs = np.zeros((e+v-p,p))
    rhs[:e] = D[:p].T.toarray()
    U = np.empty((e,0))
    potentials = []
    for _ in range(order):
        x = lu.solve(rhs)
        potentials.append(x[e:])
        block = x[:e]
        for _ in range(2):
            block -= U @ (U.T @ block)
        new = _basis(block)
        if not new.shape[1]:
            break
        U = np.column_stack((U,new))
        rhs = np.zeros((e+v-p,new.shape[1]))
        rhs[:e] = -1e6*flux(new)
    interior = _basis(np.column_stack(potentials))
    V = linalg.block_diag(np.eye(p),interior)
    # Include the gradient image to avoid artificial DC null modes.
    U = _basis(np.column_stack((U,D.T @ V)))
    Lr = _sym(np.column_stack([U.T @ flux(U[:,i:i+8]) for i in range(0,U.shape[1],8)]))
    Rr = _sym(U.T @ (R @ U))
    Dr = V.T @ (D @ U)
    if np.linalg.matrix_rank(Dr)!=len(Dr)-count:
        raise Unsupported("projected incidence lost a DC mode")
    A = V[nodes]
    lengths = np.linalg.norm(mesh.xyz-np.roll(mesh.xyz,1,axis=1),axis=2)
    diag = (8/3)*(np.arctanh(lengths/(lengths.sum(1)[:,None]-lengths))/lengths).sum(1)
    blocks,iterations = [],0
    for start in range(0,A.shape[1],8):
        q,it = _inverse(panels.electric,diag,A[:,start:start+8])
        blocks.append(q)
        iterations = max(iterations,it)
    Cr = _sym(A.T @ np.column_stack(blocks))*(4*pi*EPS0*eps_r)
    for matrix in (Rr,Lr):
        linalg.cholesky(matrix)
    if linalg.eigvalsh(Cr)[0] < -1e-10*np.linalg.norm(Cr):
        raise Unsupported("indefinite projected storage")
    losses = {net:_sym(U.T @ (mass(mesh.sheet*(np.array(mesh.nets)==net)) @ U))
              for net in dict.fromkeys(mesh.nets)}
    stats = dict(full=size,order=len(Rr)+len(Cr),rank=panels.rank,cg=iterations,
                 reused=panels.hits,resonance_Hz=float(floor),faces=n)
    return PortModel(names,group[:p].copy(),Rr,Lr,Cr,Dr,losses,band,stats)
