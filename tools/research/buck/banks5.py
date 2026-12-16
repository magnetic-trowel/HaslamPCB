# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Passive capacitor branches for the switching integrator. Public inputs in SI."""
from dataclasses import dataclass
import numpy as np
from numba import njit


@dataclass(frozen=True)
class Branch:
    ref: str
    C: float
    R: float
    L: float
    mount_R: float = 0.
    mount_L: float = 0.
    # (time constant, resistance) for series parallel-RL and parallel-RC cells.
    rl: tuple = ()
    rc: tuple = ()

    def __post_init__(self):
        values = (self.C,self.R,self.L,self.mount_R,self.mount_L)
        if (not self.ref.isalnum() or self.C<=0 or min(values)<0 or not np.isfinite(values).all()
                or self.L+self.mount_L<=0 or self.R+self.mount_R<=0):
            raise ValueError("invalid series path")
        for t,r in self.rl+self.rc:
            if min(t,r)<=0 or not np.isfinite([t,r]).all():
                raise ValueError("nonpassive relaxation")


@dataclass(frozen=True)
class Bank:
    parts: tuple
    mutual: tuple = ()  # (index, index, signed mount mutual inductance in H)

    def response(self,hz):
        """Complex port impedance and per-ampere branch currents at positive Hz."""
        f = np.asarray(hz,float)
        if f.ndim!=1 or not len(f) or not np.isfinite(f).all() or np.any(f<=0):
            raise ValueError("invalid frequencies")
        paths,L,_ = self.matrices()
        s = 2j*np.pi*f
        z = s[:,None,None]*(L*1e-9)
        for j,p in enumerate(self.parts):
            z[:,j,j] += p.R+p.mount_R+1/(s*p.C)
            for t,r in p.rl:
                z[:,j,j] += r*s*t/(1+s*t)
            for t,r in p.rc:
                z[:,j,j] += r/(1+s*t)
        y = np.linalg.solve(z,np.ones((len(f),len(paths),1)))[:,:,0]
        port = 1/y.sum(axis=1)
        return port,y*port[:,None]

    def matrices(self):
        if not self.parts or len({p.ref.lower() for p in self.parts})!=len(self.parts):
            raise ValueError("empty bank or duplicate reference")
        mount = np.diag([float(p.mount_L) for p in self.parts])
        for i,j,v in self.mutual:
            if not (0<=i<j<len(mount)) or mount[i,j]!=0 or not np.isfinite(v):
                raise ValueError("invalid mutual")
            mount[i,j] = mount[j,i] = v
        if self.mutual and np.linalg.eigvalsh(mount).min()<0:
            raise ValueError("indefinite mount")
        L = mount+np.diag([p.L for p in self.parts])
        np.linalg.cholesky(L)
        paths = np.array([[p.C*1e9,p.R,p.mount_R] for p in self.parts])
        cells = [(k,t*1e9,r,hp) for k,p in enumerate(self.parts)
                 for hp,terms in ((1,p.rl),(0,p.rc)) for t,r in terms]
        return paths,L*1e9,np.array(cells,float).reshape(-1,4)


def fitted(ref,fit,bias_V,temperature_C,*,mount_R=0.,mount_L=0.):
    """Realize the entire fitted positive-real impedance. No second bias correction."""
    fit.impedance(fit.band,bias_V=bias_V,temperature_C=temperature_C,
                  add_lands=bool(mount_R or mount_L))
    r,l,c = fit.coefficients[:3]
    rl,rc = np.split(fit.coefficients[3:],2)
    def terms(weights):
        return tuple((t,w) for t,w in zip(fit.poles,weights,strict=True) if w>0)
    return Branch(ref,1/c,r,l,mount_R,mount_L,terms(rl),terms(rc))


def compile_banks(pair):
    if len(pair)!=2:
        raise ValueError("need input and output banks")
    refs = [p.ref.lower() for b in pair for p in b.parts]
    if len(set(refs))!=len(refs):
        raise ValueError("duplicate capacitor reference")
    return tuple(b.matrices() for b in pair)


def example(skew=1.):
    """Explicit synthetic SI fixture, including unequal lands and bias-reduced C."""
    return (Bank((Branch('C1',6.7e-6,.002,.65e-9,.001,.35e-9,
                         ((5e-9,.008),),((2e-7,.002),)),
                  Branch('C2',6.3e-6,.0025,.75e-9,.002,.95e-9*skew,((4e-9,.009),)),
                  Branch('C3',100e-9,.015,.35e-9,.001,.15e-9)),((0,1,.12e-9),)),
            Bank((Branch('C6',17e-6,.002,.6e-9,.001,.25e-9,(),((1e-7,.003),)),
                  Branch('C7',15e-6,.0023,.8e-9,.0015,.75e-9,((7e-9,.005),))),
                 ((0,1,.08e-9),)))


def initial(pair,vin,vout):
    result = []
    for (paths,_,cells),v in zip(pair,(vin,vout)):
        n = len(paths)-1
        result.extend([v]*n+[0.]*(n+len(cells)))
    return np.array(result)


@njit(cache=True)
def unpack(bank,x,first,total):
    paths,L,cells = bank
    n = len(paths)
    state = np.zeros(2*n+len(cells))
    state[0] = first
    state[1:2*n-1] = x[:2*n-2]
    state[2*n-1] = total-state[n:2*n-1].sum()
    state[2*n:] = x[2*n-2:2*n-2+len(cells)]
    return state


@njit(cache=True)
def companion(bank,a):
    # Eliminate all branch currents at the midpoint subject to sum(i)=I.
    paths,L,cells = bank
    z = L/a
    for k in range(len(paths)):
        z[k,k] += paths[k,1]+paths[k,2]+a/paths[k,0]
    alpha = np.empty(len(cells))
    for j in range(len(cells)):
        k,t,r,hp = cells[j]
        alpha[j] = t/(t+a)
        z[int(k),int(k)] += r*(alpha[j] if hp else 1-alpha[j])
    inv = np.linalg.inv(z)
    weights = inv.sum(axis=1)
    u = 1/weights.sum()
    weights *= u
    return u,weights,inv-np.outer(weights,weights)/u,alpha,L/a


@njit(cache=True)
def history(bank,comp,state,scratch):
    paths,L,cells = bank
    u,w,P,alpha,H = comp
    n = len(paths)
    for k in range(n):
        v = state[k]
        for j in range(n):
            v -= H[k,j]*state[n+j]
        scratch[k] = v
    for j in range(len(cells)):
        k,t,r,hp = cells[j]
        scratch[int(k)] += (1-2*hp)*r*alpha[j]*state[2*n+j]
    result = 0.
    for k in range(n):
        result += w[k]*scratch[k]
    return result


@njit(cache=True)
def advance(bank,comp,state,scratch,currents,total,a,record,row,offset):
    paths,L,cells = bank
    u,w,P,alpha,H = comp
    n = len(paths)
    watts = 0.
    for k in range(n):
        current = w[k]*total
        for j in range(n):
            current -= P[k,j]*scratch[j]
        currents[k] = current
        state[n+k] = 2*current-state[n+k]
        state[k] += 2*a*current/paths[k,0]
        watts += (paths[k,1]+paths[k,2])*current**2
        if record is not None:
            record[row,offset+k,0] = current
            record[row,offset+k,1] = paths[k,1]*current**2
            record[row,offset+k,2] = paths[k,2]*current**2
    for j in range(len(cells)):
        index,t,r,hp = cells[j]
        k = int(index)
        current = currents[k]
        low = state[2*n+j]
        high = alpha[j]*(current-low)
        state[2*n+j] += 2*a*high/t
        loss = r*(high if hp else current-high)**2
        watts += loss
        if record is not None:
            record[row,offset+k,1] += loss
    return watts
