# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Discrete adjoint of the regulated, periodic M7 switching screen."""
from dataclasses import replace
import numpy as np
from joint_cycle5 import cycle,compile_model,_shoot
from joint5 import device,reheat


def hot(job,vin=15.):
    """Freeze the operating temperatures only for local proposal ranking."""
    state = job.point(vin,'screen')['state']
    n = len(job.names)
    m = reheat(job.base,np.tile(state[n:],2)).model
    b = device(m,vin,dict(zip(job.names,state[:n])),job.provider,refs=job.names[2:])
    return b,m,float(state[n:].mean())


def alignment(source,target):
    """Match modal coordinates using their relaxation responses.

    Transpose maps residuals back. No fields or loss factors are modified.
    """
    def features(m):
        s = np.r_[0.,np.geomspace(1e5,1e12,12)]
        return (m.g[:,None,:]/(1+m.tau[:,None,None]*s[None,:,None])).reshape(len(m.tau),-1)
    if source.g.shape!=target.g.shape:
        raise ValueError("mode count changed")
    u,_,v = np.linalg.svd(features(target) @ features(source).T)
    return u @ v


class Shooting:
    """Differentiate one period with a bordered regulation equation."""
    # Avoid integer subdivisions of fixed gate intervals. A tiny roundoff
    # change in their lengths can otherwise add a step to just one probe.
    def __init__(self,b,m,step=.19973):
        self.b,self.m,self.step = b,m,step
        self.ports = len(m.R)
        self.model = compile_model(b,m)
        x,_,rec = _shoot(b,m,step,None,None,tol=1e-9)
        self.log = np.empty((len(rec)+32,rec.shape[1]))
        # Removing one output current and its redundant periodic residual
        # avoids differentiating in a direction that violates output KCL.
        self.omit = self.ports-2
        self.x = np.delete(x,self.omit)
        self.grid = self.counts(b.events(x[-1]))
        self.value = self.measure(self.x,self.model)[1]

    def counts(self,events):
        spans = np.diff(events[:,0])
        edges = np.minimum(spans,48.)
        return np.stack((np.ceil(4*edges/self.step),np.ceil((spans-edges)/self.step)))

    def measure(self,y,model,Q=None):
        k = self.omit
        x = np.insert(y,k,y[k]-self.b.load-y[k-1])
        modes = slice(-len(self.m.tau)-1,-1)
        if Q is not None:
            x[modes] = Q @ x[modes]
        events = self.b.events(x[-1])
        grid = self.counts(events)
        if not np.array_equal(grid,self.grid):
            raise ValueError("time grid changed during differentiation")
        count = int(grid.sum())
        if not 0<count<=len(self.log):
            raise ValueError("invalid time grid")
        end,data,n = cycle(x[:-1],events,model,self.step,self.log)
        if n!=count:
            raise ArithmeticError("cycle log mismatch")
        residual = np.r_[end-x[:-1],data[5]-self.b.target]
        if Q is not None:
            residual[modes] = Q.T @ residual[modes]
        # Per-cycle onboard power, excluding the harness and receiver.
        rec = self.log[:n]
        watts = data[2]+rec[:,0] @ rec[:,3:self.ports+2].sum(axis=1)/self.b.period
        return np.delete(residual,k),np.array([watts,data[1]])

    def differentiate(self):
        # Centered one-period Jacobian. No re-shoot per state component.
        cols = []
        for j in range(len(self.x)):
            h = 5e-7 if j==len(self.x)-1 else 5e-6
            if j==len(self.x)-1:
                while any(not np.array_equal(self.grid,self.counts(self.b.events(self.x[j]+s*h)))
                          for s in (-1,1)):
                    h *= .5
                    if h<1e-9:
                        raise ValueError("duty on time-grid boundary")
            e = np.zeros_like(self.x)
            e[j] = h
            plus = np.concatenate(self.measure(self.x+e,self.model))
            minus = np.concatenate(self.measure(self.x-e,self.model))
            cols.append((plus-minus)/(2*h))
        A = np.array(cols).T
        self.lam = np.linalg.solve(A[:-2].T,A[-2:].T)
        if not np.isfinite(self.lam).all():
            raise ArithmeticError("nonfinite shooting derivative")
        return self

    def estimate(self,other):
        r,value = self.measure(self.x,compile_model(self.b,other),alignment(self.m,other))
        return value-self.lam.T @ r

    def direct(self,other):
        x,_,_ = _shoot(self.b,other,self.step,None,None,tol=1e-9)
        return self.measure(np.delete(x,self.omit),compile_model(self.b,other))[1]


def verify(job):
    b,m,_ = hot(job)
    a = Shooting(b,m).differentiate()
    worst = 0.
    for name in ('R','L','tau','g'):
        def at(t):
            return replace(m,**{name:getattr(m,name)*(1+t)})
        # Modal loss derivatives are tiny. Keep their differences above
        # the periodic closure tolerance.
        h = .002 if name in ('g','tau') else 1e-4
        slope = (a.estimate(at(h))-a.estimate(at(-h)))/(2*h)
        for dt in (2*h,h/2):
            ref = (a.direct(at(dt))-a.direct(at(-dt)))/(2*dt)
            err = abs(ref-slope)/np.maximum(abs(ref),a.value*1e-4)
            print(name,dt,ref,slope,err,flush=True)
            worst = max(worst,float(max(err)))
    if worst>=.01:
        raise ArithmeticError("switching adjoint mismatch")
    return worst
