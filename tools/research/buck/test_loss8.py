# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later


from importlib.util import find_spec
from unittest import TestCase,skipUnless
import numpy as np

available = find_spec('haslam') and find_spec('numba')
if available:
    from loss8 import (F,adaptive,assemble,diffusion_control,impedance,panel_field,
                       resistance,slab,solve,sweep)
    from routes8 import CASES,mesh_route,route,xml


@skipUnless(available,'requires research dependencies')
class LossTests(TestCase):
    def test_independent_depth(self):
        errors = [diffusion_control(n) for n in (256,512,1024,2048)]
        self.assertLess(max(np.array(errors[1:])/errors[:-1]),.27)
        self.assertLess(errors[-1],5e-5)
        a,b = slab(1e-3,.001,18e-6)
        self.assertAlmostEqual(a.real,.001)
        self.assertAlmostEqual(b.real,0.)
        with self.assertRaises(ValueError):
            slab(-1,.001,18e-6)

    def test_panel(self):
        # Independent tensor Gauss integration with a Duffy map.
        tri = np.array([[[0.,0.,0.],[1.,0.,0.],[0.,1.,0.]]])
        pts = np.array([[.2,.2,.45],[1.,2.,-3.]])
        x,w = np.polynomial.legendre.leggauss(32)
        u,v = np.meshgrid((x+1)/2,(x+1)/2)
        r = pts[:,None,None]-np.stack([u,(1-u)*v,u*0],axis=-1)
        weights = np.outer(w,w)*(1-u)/4
        exact = (r*(weights/np.linalg.norm(r,axis=-1)**3)[...,None]).sum(axis=(1,2))
        for triangles in (tri,tri[:,::-1]):
            np.testing.assert_allclose(panel_field(pts,triangles)[:,0],exact,atol=1e-12)

    def test_all_routes(self):
        for key in CASES:
            with self.subTest(key=key):
                r = route(key)
                m,d = mesh_route(r,.65)
                system = assemble(m,d,max(F))
                v,power = sweep(system,F)
                self.assertTrue((power>=0).all())
                np.testing.assert_allclose(power.sum(axis=0),resistance(v))
                self.assertGreater(resistance(v)[-1],2*resistance(v)[0])
                feeds = np.array([s.startswith('launch') for s in m.nets])
                self.assertTrue(feeds.any())
                self.assertFalse(power[feeds].any())
                z = impedance(system,max(F))
                np.testing.assert_allclose(z,z.T,atol=1e-10)
                self.assertGreater(min(np.linalg.eigvalsh(z.real)),0)
                self.assertGreater(min(np.linalg.eigvalsh(z.imag)),0)

    def test_cache_and_reversal(self):
        from dataclasses import replace
        m,d = mesh_route(route('coupled'),.65)
        cache = []
        assemble(m,d,max(F),cache=cache)
        m = m.refine([0,2,5])
        a = assemble(m,d,max(F),cache=cache)
        b = assemble(m,d,max(F))
        c = assemble(replace(m,xyz=m.xyz[:,::-1]),d,max(F))
        for other in (a,c):
            np.testing.assert_allclose(impedance(other,max(F)),impedance(b,max(F)),
                                       rtol=1e-8,atol=1e-10)
        with self.assertRaises(ValueError):
            impedance(a,1.1*max(F))

    def test_guards(self):
        r = route('plane')
        for invalid in ([],[0.],[-1.],[float('nan')]):
            with self.assertRaises(ValueError):
                adaptive(r,invalid)
        with self.assertRaises(MemoryError):
            adaptive(r,grant=100)
        with self.assertRaises(ValueError):
            xml(r,.2,loss_band=1e8)
        with self.assertRaises(ArithmeticError):
            resistance(np.array([[.01],[1.]]))
        _,history,state = adaptive(r,levels=2,audit=True)
        self.assertEqual(state,'limit')
        self.assertEqual(len(history),2)
        self.assertGreater(history[1]['faces'],history[0]['faces'])
        full,_ = solve(r,.65)
        flat,_ = solve(r,.65,odd=False,barrels=False)
        self.assertTrue((resistance(full)>resistance(flat)).all())

    def test_audit_does_not_change_prediction(self):
        r = route('plane')
        a,h,s = adaptive(r,span=.65)
        b,j,t = adaptive(r,span=.65,audit=True)
        self.assertEqual((s,t),('stable','stable'))
        self.assertEqual(len(j),len(h)+1)
        self.assertGreater(j[-1]['faces'],h[-1]['faces'])
        np.testing.assert_allclose(a,b)
        np.testing.assert_allclose(resistance(a),j[-2]['R'])
