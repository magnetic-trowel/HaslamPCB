# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from unittest import TestCase
from dataclasses import replace
import numpy as np
from shapely.geometry import box
from mesh2 import Mesh
from project18h import project
from reuse18i import Cache
from audit18i import volume


class Incremental(TestCase):
    def setUp(self):
        self.tri = np.array([[[0.,0.,0.],[1.,0.,0.],[.2,.4,0.]],
                             [[1.,0.,0.],[1.,1.,0.],[.2,.4,0.]],
                             [[1.,1.,0.],[1.,0.,0.],[1.,1.,-.3]]])*.001
        self.mesh = Mesh(self.tri,np.ones(3),np.array([35.,35.,20.])*1e-6,(),(-1,)*3,('A',)*3)
        self.rng = np.random.default_rng(41)

    def check(self,c,m):
        # The same geometry has a different excitation on every call.
        w,d,v = self.rng.normal(size=(3,3,4)),self.rng.normal(size=(3,4)),self.rng.random(3)
        np.testing.assert_allclose(c.projection(m,w,d,v),project(m,w,d,v),rtol=1e-12,atol=1e-17)

    def test_earlier_generation(self):
        c = Cache(3)
        c.generation = 0
        self.check(c,self.mesh)
        self.check(c,self.mesh)
        self.assertEqual(c.stats['prior_volume'],0)
        c.generation = 1
        self.check(c,self.mesh)
        self.assertGreater(c.stats['prior_volume'],0)
        self.assertGreater(c.stats['prior'],0)
        # One changed face invalidates its incident pairs.
        t = self.mesh.thickness.copy()
        t[2] *= 2
        self.check(c,replace(self.mesh,thickness=t))
        self.assertEqual(c.stats['prior_volume'],1)
        xyz = self.tri.copy()
        xyz[1,2,1] += 1e-9
        self.check(c,replace(self.mesh,xyz=xyz))

    def test_collision(self):
        c = Cache(3,1)
        for _ in range(8):
            self.check(c,replace(self.mesh,xyz=self.tri[self.rng.permutation(3)]))

    def test_region(self):
        c = Cache(3)
        c.regions = c.region_hits = 0
        a = box(0,0,2,2)
        c.fill(a,1.,200)
        c.fill(a,1.,200)
        c.fill(a.difference(box(.5,.5,1.,1.)),1.,200)
        c.fill(a,.9,200)
        self.assertEqual(c.region_hits,1)

    def test_volume(self):
        x = np.array([[0.,.5,.5],[.5,0.,0.],[.7,.6,.7]])
        self.assertAlmostEqual(volume(x),.625)
        self.assertAlmostEqual(volume(x[::-1]),.625)
