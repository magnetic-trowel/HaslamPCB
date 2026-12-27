# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Exact incremental closed-surface MQS extraction on remeshed conductors."""
import numpy as np
from scipy import sparse,linalg
from edge8 import system

BAND = (100e6,250e6,400e6)


def density(W,weights,face):
    """Canonical sparse columns in the anchor face numbering.

    Include resistivity/launch weight in the signature even on the same
    triangles. Only columns wholly on retained triangles are reusable.
    """
    w = sparse.vstack(W,format='csc')
    w.eliminate_zeros()
    axis,index = np.divmod(w.indices,len(weights))
    rows = 3*face[index]+axis
    ix = np.lexsort((rows,np.repeat(np.arange(w.shape[1]),np.diff(w.indptr))))
    keys = np.rec.fromarrays([rows[ix],w.data[ix],weights[index[ix]]])
    for a,b in zip(w.indptr,w.indptr[1:]):
        yield None if np.any(rows[ix[a:b]]<0) else keys[a:b].tobytes()


def blocks(W,G,weights,ids):
    mass = sparse.diags(weights)
    w = [x[:,ids] for x in W]
    R = sum(v.T @ mass @ u for v,u in zip(w,W)).toarray()
    L = 1e-7*sum((v.T @ G) @ u for v,u in zip(w,W))
    return R,L


def impedance(R,L,f):
    return (1+1j)*np.sqrt(f)*R+2j*np.pi*f*L


def checked(ports):
    z = np.array(ports)
    if not np.isfinite(z).all() or not np.allclose(z,z.transpose(0,2,1),atol=1e-9,rtol=1e-8):
        raise ArithmeticError('invalid or nonreciprocal response')
    for part in (z.real,z.imag):
        if np.linalg.eigvalsh(part).min() < -1e-10*np.max(abs(part)):
            raise ArithmeticError('nonpassive terminal response')
    return z


def direct(mesh,drives,freq=BAND,*,grant=4096<<20):
    R,L,*_ = system(mesh,drives,grant=grant,band=max(freq))
    p = len(drives)
    result = []
    for f in freq:
        z = impedance(R,L,f)
        result.append(z[:p,:p]-z[:p,p:] @ linalg.solve(z[p:,p:],z[p:,:p]))
    return checked(result)


class Anchor:
    """Immutable reference geometry. Each trial is independent of trial order."""
    def __init__(self,mesh,drives,freq=BAND,*,grant=4096<<20):
        self.grant = grant
        self.drives = tuple(tuple(d) for d in drives)
        self.freq = tuple(freq)
        if not self.freq or not all(1e8<=x<=1e9 for x in self.freq):
            raise ValueError('outside tested surface band')
        self.cache = []
        self.p = len(drives)
        def capture(W,G,weights,match):
            ids = np.arange(W[0].shape[1])
            signatures = density(W,weights,np.arange(len(weights)))
            self.basis = {key:i-self.p for i,key in enumerate(signatures) if i>=self.p}
            return blocks(W,G,weights,ids)
        R,L = system(mesh,drives,grant=grant,band=max(freq),cache=self.cache,project=capture)
        p = self.p
        self.inverse = []
        ports = []
        for f in freq:
            z = impedance(R,L,f)
            inv = linalg.inv(z[p:,p:])
            self.inverse.append(inv)
            ports.append(z[:p,:p]-z[:p,p:] @ inv @ z[p:,:p])
        self.ports = checked(ports)

    def trial(self,mesh):
        from time import perf_counter
        start = perf_counter()
        def update(W,G,weights,match):
            p = self.p
            signatures = density(W,weights,match)
            old = np.array([self.basis.get(key,-1) if i>=p else -1
                            for i,key in enumerate(signatures)])
            keep = np.flatnonzero(old>=0)
            new = np.flatnonzero(old<0)
            common = old[keep]
            if len(np.unique(common))!=len(common):
                raise ArithmeticError('ambiguous current correspondence')
            drop = np.setdiff1d(np.arange(len(self.inverse[0])),common)
            R,L = blocks(W,G,weights,new)
            result = []
            for f,inv in zip(self.freq,self.inverse):
                z = impedance(R,L,f)
                # Remove the obsolete modes from the cached inverse, then
                # condense the common modes onto ports and new currents.
                U = z[:,keep]
                K = inv[np.ix_(common,common)]
                reduced = z[:,new]-U @ K @ U.T
                if len(drop) and len(common):
                    B = U @ inv[np.ix_(common,drop)]
                    reduced += B @ linalg.solve(inv[np.ix_(drop,drop)],B.T,assume_a='sym')
                terminal = reduced[:p,:p].copy()
                if len(new)>p:
                    terminal -= reduced[:p,p:] @ linalg.solve(
                        reduced[p:,p:],reduced[p:,:p],assume_a='sym')
                result.append(terminal)
            return checked(result),dict(faces=len(match),retained=int(sum(match>=0)),
                    reused=len(common),removed=len(drop),inserted=len(new)-p,
                    seconds=perf_counter()-start)
        return system(mesh,self.drives,grant=self.grant,band=max(self.freq),
                      cache=self.cache.copy(),project=update)
