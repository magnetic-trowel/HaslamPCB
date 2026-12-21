# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent checks for oblique flux, coverage and grouped attachment."""
from unittest import TestCase
from unittest.mock import patch
from types import SimpleNamespace as Object
from collections import Counter
import numpy as np
from relax16f2 import sections
from evolve16d import Track
from attach16r import confirm
from portfolio16v import library
from study16v import manifest


class PortfolioTests(TestCase):
    def test_cut(self):
        # Uniform 3 A/mm sheet, 1 mm projected width, mm coordinates.
        xyz = np.array([[[0.,0.,1.],[4.,0.,1.],[4.,1.,1.]],
                        [[0.,0.,1.],[4.,1.,1.],[0.,1.,1.]]])*.001
        mesh = Object(xyz=xyz,nets=['LX','LX'],sheet=np.ones(2),thickness=np.ones(2))
        src = Object(volume=np.ones(2),factors=np.zeros((2,2,5)))
        src.factors[:,0,0] = 3000.
        src.factors[:,0,1] = -1000.
        rows = [dict(port_moment=np.ones((5,5)))]
        field = dict(domain=Object(mesh=mesh,top=.001),sources=src)
        t = Track((0.,.5),(4.,.5),0,'LX',1.)
        for s in [-2.,-.2,0.,.2,2.]:
            capture = {}
            amps = sections([t,t._replace(width=1.3)],field,rows,capture=capture,slopes=[s])
            self.assertAlmostEqual(amps[0],2.)
            self.assertIsNone(amps[1])
            np.testing.assert_allclose(capture['ports'][0],[3,-1,0,0,0],atol=1e-12)
            self.assertEqual(capture['covered'],[True,False])

    def test_library(self):
        layouts = {'x':dict(fits=[[0,1],[0,2]]),'y':dict(fits=[[0,3]])}
        def rec(b,x):
            return dict(status='verified',layout=b,metrics=dict(loss_W=x),
                        loading=[[0,0] for h in layouts[b]['fits']])
        records = dict(a=rec('x',1),b=rec('x',2),c=rec('y',3),d=dict(status='unresolved'))
        self.assertEqual(library(records,layouts,['loss_W'],'auto'),['a','c'])
        self.assertEqual(library(records,layouts,['loss_W'],2),['a','c'])
        self.assertEqual(library(records,layouts,['loss_W'],8),['a','c','b'])

    def test_share_and_retry(self):
        def bank():
            return {k:dict(fast=dict(v=[i]),pose=i) for i,k in enumerate('ab')}
        banks = [bank(),bank(),{}]
        def evaluate(d,keys,sites,hosts,**kw):
            self.assertTrue(kw['only_full'])
            return dict(rows=[dict(host=i,pose=int(keys==['b']),full=dict(v=[0],flags=h and keys==['a']))
                              for i,h in enumerate(hosts)])
        with patch('attach16r.group',side_effect=evaluate) as group:
            confirm(None,None,[False,True,False],banks)
            self.assertEqual(group.call_count,2)
            self.assertIn('full',banks[0]['a'])
            self.assertNotIn('a',banks[1])
            self.assertIn('full',banks[1]['b'])

    def test_corridor(self):
        import shapely as sh
        from portfolio16v import corridor
        ctx = dict(corridor={'FB/SW':.01},calls=Counter())
        obs = [(sh.LineString([(1.,0.),(9.,0.)]),0,'SW',.5)]
        goals = [(10.,1.),(10.,4.)]
        trial = corridor('FB',(0.,1.),goals,obs,.2,ctx)
        self.assertIsNotNone(trial)
        self.assertTrue(all(e.line().distance(obs[0][0])>=.8-1e-6 for e in trial[0]))
        self.assertIsNone(corridor('OUT',(0.,1.),goals,obs,.2,ctx))

    def test_loop(self):
        from portfolio16v import loop_area
        board = dict(U=dict(exits=[],pins={'1':'GND','2':'FB'}))
        with patch('compact16f.pins',return_value={'U':[('GND',None,(1.,1.))]}):
            t = Track((1.,2.),(5.,2.),0,'FB',.2)
            self.assertEqual(loop_area(board,{'U':(1,1)},{},[t]),2)
            self.assertEqual(loop_area(board,{'U':(1,1)},{},[t._replace(net='OUT')]),0)

    def test_matched(self):
        sets = Counter()
        jobs = manifest()
        for name,j in jobs.items():
            key = name.rsplit('-',1)[0]
            sets[key] += 1
            other = jobs[key+'-regrow']
            for a in ['spec','sites','hosts']:
                self.assertEqual(j[a],other[a])
            for a in ['workers','seconds','variants','budget','seed']:
                self.assertEqual(j['options'][a],other['options'][a])
        self.assertEqual(list(sets.values()),[3]*6)
