# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Search contract, archive, and electrical and thermal boundary controls."""
import unittest
import numpy as np
import scipy.sparse as sp
import shapely as sh
from module16q import banks,validate,promotion
from boundary16q import Reduced,monolithic,sheet,fit
from study16q import fixtures,manifest,holdout
from kit13 import digest


class Modules(unittest.TestCase):
    def test_study(self):
        jobs = manifest()
        self.assertEqual(len(jobs),12)
        cases = set()
        for name,j in jobs.items():
            validate(j['sites'])
            if j['arm']=='modules':
                b = jobs[name.replace('modules','hybrid')]
                for k in ('sites','hosts','spec'):
                    self.assertEqual(j[k],b[k])
                for k in ('workers','seconds','seed','budget','variants'):
                    self.assertEqual(j['options'][k],b['options'][k])
                self.assertIsNot(j['hosts'],b['hosts'])
                cases.update(map(digest,holdout(j)))
        self.assertEqual(len(cases),240)

    def test_archive(self):
        rec = {k:dict(layout=k,metrics=dict(loss_W=i,noise_V=.1+i*.01),
                      radius=dict(noise_V=.006),pitch_mm=.48,status='verified')
               for i,k in enumerate('abc')}
        layouts = {k:dict(site_id=i//2) for i,k in enumerate('abc')}
        self.assertEqual(banks(rec,layouts,['loss_W']),{0:['a'],1:['c']})
        self.assertEqual(promotion(rec,'a',['noise_V']),.24)
        self.assertEqual(promotion(rec,'a',['loss_W']),.30)
        rec['b']['status'] = 'unresolved'
        self.assertEqual(promotion(rec,'a',['noise_V']),.30)

    def test_fixed(self):
        sites,hosts = fixtures('boost',1)
        h = dict(hosts[0],sensitive_mm=[[30,12],[50,12]])
        pads = {k+'.'+str(i):sh.Point(x+dx,y)
                for k,(x,y) in sites[0]['anchors'].items() for i,dx in enumerate((-1.7,1.7),1)}
        env = dict(ports=pads,occupied=sh.union_all(list(pads.values())).buffer(.5),
                   switch=sh.Point(40,32))
        self.assertIsNotNone(fit(env,sites[0],h))
        self.assertIsNone(fit(env,sites[1],h))
        with self.assertRaises(ValueError):
            validate([dict(sites[0],anchors={'J1':[15,30]})])


class Sheet(unittest.TestCase):
    def test_two_port(self):
        h = fixtures('boost',1)[1][0]
        p = [[13.3,30],[16.7,30],[63.3,30],[66.7,30]]
        M = np.array([[[1,.5],[.5,2]],[[2,1],[1,1]]])
        H,E,W,loss,R,s = sheet(h,p,M)
        *_,v,Q,t = sheet(h,p,M,True)
        np.testing.assert_allclose(Q,R,atol=1e-13)
        np.testing.assert_allclose(t,s,atol=1e-13)
        np.testing.assert_allclose(v,loss,atol=1e-13)
        np.testing.assert_allclose(W.sum(0),loss)
        self.assertTrue(np.linalg.eigvalsh(R).min()>0)
        np.testing.assert_allclose(E.sum(0),1.)
        K = sp.eye(4,format='csc')*.04
        C = np.eye(4)
        loads = np.arange(8).reshape(4,2)*.1
        reduced = Reduced(K,C,loads).solve(H,E,W,.05)
        direct = monolithic(K,C,loads,H,E,W,.05)
        for x,y in zip(reduced,direct):
            np.testing.assert_allclose(x,y,rtol=1e-10)
        a,b = reduced
        np.testing.assert_allclose((K @ a).sum(0)+(H @ b).sum(0),loads.sum(0)+loss)
