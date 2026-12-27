# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
from itertools import product
from adaptive11 import dominated,fronts,merge,refine,vector,POWER
from breed11 import parents
from clock11 import grid
from polish11 import neighbors,polish
from search9b import evaluate
from catalog9b import Choice,build


def sample(k,x,y,scenario='00000'):
    return dict(key=k,cases=9,choice=dict(stage='discrete'),reasons=[],partial_USD=1,
                robust=dict(metrics=dict(loss_W=x,ripple_V=y),flags=[],
                            drivers={m:['b',15,scenario] for m in POWER}))


class TestAdaptive(unittest.TestCase):
    def test_grid(self):
        for n in (2,4,8,32):
            g = grid(n)
            self.assertEqual(len(g),16*(n+1)+1)
            self.assertEqual({(v.fs,v.l_scale,v.c_in,v.c_out,v.tempco) for k,v,i in g.values() if k!='nominal'},
                             set(product([400000+200000*i/n for i in range(n+1)],(.8,1.2),
                                         (.9,1.1),(.8,1.2),(.001,-.0015))))
        with self.assertRaises(ValueError):
            grid(3)

    def test_clock_dispatch(self):
        bounds = [dict(id='x',points=[dict(vin=v) for v in (11,13,15)])]
        class Probe(Exception):
            pass
        def point(r,c,n,ref,*,integrated_hz,**kw):
            raise Probe(integrated_hz or c.fs)
        for d,expected in [(Choice('integrated',500,'562',4,2,1,0,0,'internal'),537500),
                           (Choice('discrete',500,'562',2,2,1,820,68,'hot'),575000)]:
            with self.assertRaises(Probe) as caught:
                evaluate(d,build(d),bounds,point_solver=point,scenarios=[grid(8)['7/8-1010']])
            self.assertEqual(caught.exception.args[0],expected)

    def test_proof(self):
        views = dict(power=POWER,single=dict(loss_W='min'))
        a = fronts({'a':sample('a',1,2)},views)
        self.assertIsNone(dominated([sample('b',1,3)],a,views))
        self.assertIsNone(dominated([sample('b',1,2)],a,views))
        self.assertIsNone(dominated([sample('b',2,3),sample('c',3,1)],a,views))
        self.assertEqual(dominated([sample('d',2,3)],a,views)['d'],dict(power='a',single='a'))
        with self.assertRaises(ValueError):
            vector(sample('k',1,2),dict(loss_W='max'))

    def test_refine(self):
        a = sample('a',1,2)
        rest = {k for k in grid(8) if '/' in k}
        self.assertEqual(refine([a],rest,8,dict(power=POWER)),['4/8-0000'])
        merge([a],[sample('a',2,1,'4/8-0000')])
        self.assertEqual(a['robust']['metrics'],dict(loss_W=2,ripple_V=2))
        self.assertEqual(a['robust']['drivers']['loss_W'][-1],'4/8-0000')
        self.assertEqual(neighbors([a],{'loss_W'},32,2),{'14/32-0000','18/32-0000'})
        merge([a],[sample('a',None,2)])
        self.assertIsNone(vector(a,POWER))

    def test_polish(self):
        class Fixture:
            def batch(self,batch):
                k,c,_ = min(batch,key=lambda x:abs(x[1].fs-431250))
                return [sample('a',1,1-abs(c.fs-431250)/200000,k)]
        rows,steps = polish([sample('a',1,.96875,'1/8-0000')],Fixture(),8,2,{'ripple_V'})
        self.assertEqual(rows[0]['robust']['metrics']['ripple_V'],1)
        labels = sum(steps,[])
        self.assertEqual(len(set(labels)),len(labels))

    def test_parents(self):
        rows = {k:sample(k,i,i) for i,k in enumerate(('p00-0/a','p00-1/a','p01-0/a','p02-0/a'))}
        rows['p01-0/a']['reasons'] = ['trip']
        self.assertEqual(parents(rows,dict(power=POWER),dict(discrete=2),0),['p00-0/a','p02-0/a'])
