# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Sequential adverse-condition search in a bounded physical parameter space."""
import numpy as np


class Explorer:
    """A linear trend plus local Gaussian kernel. Only measured values set extrema."""
    def __init__(self,bounds,seed=0):
        self.keys = sorted(k for k,(lo,hi) in bounds.items() if lo<hi)
        if not self.keys or any(not np.isfinite(v).all() or v[0]>v[1] for v in bounds.values()):
            raise ValueError('invalid bounds')
        self.bounds = dict(bounds)
        self.lo,self.hi = np.array([bounds[k] for k in self.keys]).T
        self.rng = np.random.default_rng(seed)
        self.x,self.y = [],[]

    def encode(self,row):
        if set(row)!=set(self.bounds):
            raise ValueError('wrong parameter names')
        if any(not lo<=row[k]<=hi for k,(lo,hi) in self.bounds.items()):
            raise ValueError('outside tolerance box')
        return (np.array([row[k] for k in self.keys])-self.lo)/(self.hi-self.lo)

    def decode(self,x):
        vals = np.clip(self.lo+x*(self.hi-self.lo),self.lo,self.hi)
        return {k:lo for k,(lo,hi) in self.bounds.items() if lo==hi}|dict(zip(self.keys,map(float,vals)))

    def observe(self,row,scores):
        x = self.encode(row)
        if not scores or not np.isfinite(list(scores.values())).all() or (self.y and self.y[0].keys()!=scores.keys()):
            raise ValueError('incomplete observations')
        if any(np.max(abs(x-z))<1e-12 for z in self.x):
            raise ValueError('duplicate sample')
        self.x.append(x)
        self.y.append(dict(scores))

    def propose(self,axis,*,pool=None,coverage=False,active=None):
        """Choose from a finite pool or generate fresh interior and face points."""
        if len(self.x)<2 or axis not in self.y[0]:
            raise ValueError('seed with at least two measurements')
        keys = self.keys if active is None else sorted(set(active)&set(self.keys))
        if not keys:
            raise ValueError('no active parameters')
        columns = [self.keys.index(k) for k in keys]
        x = np.asarray(self.x)[:,columns]
        y = np.array([r[axis] for r in self.y])
        d = len(keys)
        z = x-.5
        dist = ((x[:,None]-x)**2).sum(2)
        length = np.median(dist[dist>0]) if dist.max()>0 else 1.
        gram = z @ z.T/d+np.exp(-dist/length)
        inv = np.linalg.solve(gram+1e-6*np.eye(len(x)),np.eye(len(x)))
        weights = inv @ ((y-y.mean())/(y.std() or 1.))
        slope = z.T @ weights/d
        best = x[np.argmax(y)]
        if pool is None:
            u = self.rng.random((256,d))
            local = best+self.rng.normal(size=u.shape)*self.rng.choice([.05,.2,.5],(len(u),1))
            flips = np.tile(best,(2*d,1))
            flips[np.arange(2*d),np.arange(2*d)%d] = np.repeat([0.,1.],d)
            corner = np.where(slope==0,best,(slope>0).astype(float))
            choices = np.vstack((corner,flips,np.clip(local,0,1),u,np.round(u)))
        else:
            if not pool:
                raise ValueError('empty candidate pool')
            choices = np.array([self.encode(r) for r in pool])[:,columns]
        delta = choices[:,None,:]-x
        distances = (delta**2).sum(2)
        nearest = distances.min(1)
        test = choices-.5
        cross = test @ z.T/d+np.exp(-distances/length)
        mean = cross @ weights
        variance = np.maximum(0,1+(test**2).mean(1)-((cross @ inv)*cross).sum(1))
        merit = nearest if coverage else mean+np.sqrt(variance)
        merit[nearest<=d*1e-24] = -np.inf
        j = int(np.argmax(merit))
        if not np.isfinite(merit[j]):
            raise ValueError('exhausted tolerance pool')
        # Trend rankings describe this fit, not causal component effects.
        full = self.x[np.argmax(y)].copy()
        full[columns] = choices[j]
        return (self.decode(full) if pool is None else dict(pool[j])),dict(
            axis=axis,coverage=coverage,observations=len(x),
            driver=keys[int(np.argmax(abs(slope)))],distance=float(np.sqrt(nearest[j])),
            incumbent=float(y.max()))
