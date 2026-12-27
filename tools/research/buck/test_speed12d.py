# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
import numpy as np
from scipy import sparse
from mesh2 import Mesh
from bench86 import weld_roundoff
from field2 import geometry
from prism import interactions
from field12d import update_factor
from kernel12d import magnetic
from hierarchy12d import Hierarchy
from heat12d import Mixer,CompactHeat,presplit
from thermal46 import Sources
from verify12 import near_limit


def panels(n=64):
    x = np.arange(n)*.001
    x[n//2:] += .15
    tri = np.array([[0.,0.,0.],[.0008,0.,0.],[0.,.0007,0.]])
    xyz = np.broadcast_to(tri,(n,3,3)).copy()
    xyz[:,:,0] += x[:,None]
    return Mesh(xyz,np.ones(n),np.full(n,35e-6),(),(-1,)*n,('A',)*n)


class Speed(unittest.TestCase):
    def test_near_and_far(self):
        m = panels()
        m.xyz[2] = m.xyz[1]+[0.,0.,.0001]
        m.xyz[3] = m.xyz[2][:,[0,2,1]]
        cache = {}
        first = magnetic(m,cache)
        np.testing.assert_allclose(first,interactions(m,geometry(m)[2],1),rtol=1e-11)
        m.thickness[4] *= .9
        m.xyz[7] += .0003
        np.testing.assert_array_equal(magnetic(m,cache),magnetic(m))
        self.assertEqual(cache['retained'],len(first)-2)

    def test_hierarchy(self):
        m = panels(128)
        h = Hierarchy(m,leaf=16)
        self.assertGreater(h.compressed,0)
        full = magnetic(m)
        approx = h @ sparse.eye(len(full),format='csr')
        np.testing.assert_allclose(h.diagonal(),full.diagonal())
        np.testing.assert_allclose(approx,approx.T,atol=1e-10)
        self.assertLessEqual(np.linalg.norm(approx-full),1e-8*np.linalg.norm(full))

    def test_weld(self):
        m = panels(3)
        x = m.xyz[1,0].copy()
        m.xyz[1,1] = x
        m.xyz[1,1,0] = np.nextafter(x[0],1.)
        repaired = weld_roundoff(m)
        self.assertEqual(len(repaired.xyz),2)
        self.assertIs(weld_roundoff(repaired),repaired)
        self.assertTrue(np.all(geometry(repaired)[1]>0))

    def test_factor_border(self):
        rng = np.random.default_rng(31)
        a = rng.normal(size=(20,20))
        b = a @ a.T+np.eye(20)
        root,_ = update_factor(b)
        for n in (8,20,24):
            m = np.eye(n)
            k = min(n,20)
            m[:k,:k] = b[:k,:k]
            m[7:,7:] += np.eye(n-7)
            factor,size = update_factor(m,(b,root))
            self.assertEqual(size,7)
            np.testing.assert_allclose(factor @ factor.T,m,atol=1e-12)
        with self.assertRaises(np.linalg.LinAlgError):
            update_factor(-b)

    def test_heat(self):
        rng = np.random.default_rng(101)
        a = rng.normal(size=(45,6,20))
        a[::2,2:] = 0
        a[-1] = 0
        b = rng.normal(size=(20,15))
        original = Sources(None,None,None,None,None,a)
        np.testing.assert_allclose(CompactHeat(original).watts(b @ b.T),original.watts(b @ b.T))

    def test_thermal_predictor(self):
        mix = Mixer(True)
        self.assertLess(mix.harmonics(128,500000,0),128)
        self.assertEqual(mix.harmonics(128,500000,1),128)
        x = np.zeros(3)
        for i in range(4):
            x = mix.step(x,1+.1*x,True)
        np.testing.assert_allclose(x,np.full(3,1/.9))
        self.assertTrue(near_limit(dict(loss_W=.7),dict(loss_W=.7)))
        self.assertFalse(near_limit(dict(loss_W=.7),dict(loss_W=.6)))

    def test_segment(self):
        pts = np.array([[-1.,0.],[1.,0.],[0.,-.1],[0.,.1]])
        _,edges = presplit(pts,pts[None,:2])
        self.assertEqual(len(edges),2)
        _,edges = presplit(pts[:3],pts[None,:2])
        self.assertEqual(len(edges),1)
