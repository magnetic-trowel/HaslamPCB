# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from collections import Counter
from types import SimpleNamespace as Obj
from unittest import TestCase

import numpy as np
from shapely import box,LineString
from shapely.affinity import rotate
from shift16j import Track,open_side,squares,guard,detour
from interference16j import virtual,comparator
from noise16i import maxwell
from audit16j import boxes
from pareto10 import prune


class Opening(TestCase):
    def test_arbitrary_angle_and_signed_clearance(self):
        for angle in (0,22.5,45,112.5,180):
            for sign in (-1,1):
                def line(y):
                    return rotate(LineString([(26,30+y),(46,30+y)]),angle,origin=(36,30))
                t = Track(*line(0).coords,0,'OUT',.2)
                obs = [(line(.3*sign),0,'clock',0.)]
                work = Counter()
                q = open_side([t],obs,2.4,{'OUT':1},(),work,{})
                self.assertEqual((q[0].a,q[-1].b),(t.a,t.b))
                self.assertLess(squares(q),squares([t]))
                self.assertGreater(q[1].width,1.)
                self.assertTrue(all(guard(obs)(x)+1e-7>=x.width for x in q))
                self.assertEqual(open_side([t],obs,2.4,{'OUT':1},['OUT'],Counter(),{}),[t])
                self.assertEqual(open_side([t],obs+[(line(-.3*sign),0,'clock',0.)],
                                           2.4,{'OUT':1},(),Counter(),{}),[t])

    def test_selective_routing(self):
        points = [(20,20),(20,24),(32,24),(32,20)]
        chain = [Track(p,q,0,'X',.2) for p,q in zip(points,points[1:])]
        other = Track((20,27),(34,27),0,'Y',.2)
        work = Counter()
        ts,vs = detour(chain+[other],[],{'X':1},['Y'],work)
        self.assertIn(other,ts)
        self.assertEqual(work['replaced'],3)
        self.assertLess(squares(ts),squares(chain+[other]))
        self.assertFalse(vs)


class Physics(TestCase):
    def test_ground_sheet(self):
        a,b,c,d = np.array([[0,0,0],[1,0,0],[0,1,0],[1,1,0]])*.001
        mesh = Obj(nets=['GND','GND'],xyz=np.array([[a,b,c],[b,c,d]]),sheet=np.array([.02,.02]),
                   pads=[-1,0],electrodes=[Obj(name='U1.1')])
        _,w,start,end,r = virtual(mesh,{'R2.2':('GND',box(-.01,-.01,.01,.01))})
        self.assertAlmostEqual(r,.02)
        np.testing.assert_allclose(w.sum(axis=0),end-start,atol=1e-15)
        np.testing.assert_allclose(end,[.0005,.0005,0.])

    def test_passive_local_refinement(self):
        cu = {('FB','F.Cu'):box(0,0,2,1),('SW','F.Cu'):box(2.2,0,4,1),
              ('GND','B.Cu'):box(0,0,4,3)}
        names,C = maxwell(cu,.4,.125,4.2,adaptive=True)
        self.assertGreater(-C[names.index('SW'),names.index('FB')],0.)
        self.assertGreaterEqual(min(np.linalg.eigvalsh(C)),-1e-23)
        np.testing.assert_allclose(C.sum(axis=1),0,atol=1e-23)

    def test_ramp_and_clipping(self):
        m = dict(limit=3.)
        x = dict(peak_A=2.,min_A=1.,events=[dict(fraction=.5)],frequency_Hz=500000)
        self.assertAlmostEqual(comparator(m,x,[0.])['edge_shift_s'],0.)
        r = comparator(m,x,[.05/np.sqrt(2)],256)
        self.assertAlmostEqual(r['edge_shift_s'],.025/500000,delta=1e-10)
        self.assertGreater(comparator(dict(limit=2.),x,[.1])['clip_fraction'],0.)
        self.assertLess(comparator(dict(limit=2.),x,[.1])['duty_span'],comparator(m,x,[.1])['duty_span'])

    def test_interval_exhaustive(self):
        rng = np.random.default_rng(1610)
        x = dict(enumerate(rng.random((120,6))))
        e = {k:rng.random(6)*.05 for k in x}
        self.assertEqual(prune(x,e),boxes(x,e))
        self.assertTrue(prune(x)<=prune(x,e))
