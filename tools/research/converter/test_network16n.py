# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent current conservation, energy, gradient and matching controls."""
import unittest
import numpy as np
from network16n import loops,Response,gradient
from islands16n import paired


def nodal(B,R,injection,emf):
    # Ground the last node. The cycle solver never uses a nodal factorization.
    Y = B/R
    p = np.linalg.solve(Y @ B.T,injection-Y @ emf)
    return (B.T @ p+emf)/R[:,None]


def verify(count=256):
    rng = np.random.default_rng(161421)
    results = []
    for _ in range(count):
        n = int(rng.integers(3,24))
        edges = [(i,i+1) for i in range(n-1)]
        for i in range(rng.integers(0,n)):
            a,b = rng.choice(n,2,replace=False)
            edges.append((a,b))
        m = len(edges)
        B = np.zeros((n,m))
        for i,(a,b) in enumerate(edges):
            B[a,i],B[b,i] = 1.,-1.
        B = B[:-1]
        Z = loops(edges)
        xy = rng.normal(size=(n-1,2))
        d = B.T @ xy
        width = rng.uniform(.15,2.,m)
        r0 = np.linalg.norm(d,axis=1)/width
        q = rng.normal(size=(m,5))
        base = rng.normal(size=(6,5,5))
        moments = base @ base.transpose(0,2,1)
        model = Response(r0,q,moments,Z)
        move = rng.normal(size=xy.shape)*.08
        u = rng.normal(size=xy.shape)
        def control(x):
            r = np.linalg.norm(d+B.T @ x,axis=1)/width
            emf = r0[:,None]*q
            i = nodal(B,r,B @ q,emf)
            # Evaluate the constrained quadratic directly, including forcing.
            v = i.T @ (r[:,None]*i)-2*i.T @ emf+q.T @ emf
            return np.sum(v*moments.mean(axis=0)),i,r
        expected,i,r = control(move)
        value,g = gradient(move,d,B.T,width,model)
        _,_,j = model.update(r)
        h = 1e-5
        derivative = (control(move+h*u)[0]-control(move-h*u)[0])/(2*h)
        results.append([np.max(abs(j-i)),np.max(abs(B @ (j-q))),abs(value-expected),
                        abs(derivative-np.sum(g*u))/max(1.,abs(derivative)),Z.shape[1]])
    return np.array(results)


class Checks(unittest.TestCase):
    def test_control(self):
        errors = verify()
        self.assertLess(errors[:,:3].max(),1e-8)
        self.assertLess(errors[:,3].max(),1e-5)

    def test_paired(self):
        def row(value,shift):
            sample = dict(noise_V=value+shift)
            return dict(metrics=dict(noise_V=value),model={},pitch_mm=.48,
                        uncertainty=dict(grid=sample,coarse=sample,corner=[1,2,3],
                        runs=[dict(sample,ratio=s) for s in (.8,1.2)]))
        a,b = row(1,2),row(2,2)
        self.assertTrue(paired(a,b,['noise_V']))
        self.assertFalse(paired(a,row(2,-1),['noise_V']))
        b['uncertainty']['runs'][0]['unresolved'] = 'test'
        self.assertFalse(paired(a,b,['noise_V']))
        self.assertFalse(paired(a,a,['noise_V']))
