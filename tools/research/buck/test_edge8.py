# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later


from importlib.util import find_spec
from unittest import TestCase,skipUnless
import numpy as np

available = find_spec('haslam') and find_spec('numba')
if available:
    from edge8 import (CASES,F,foil_pair,ladder,mesh_route,route,screen,shell,
                       sweep,system,variant)
    from field2 import geometry
    from mesh2 import _edges,_key


@skipUnless(available,'requires research dependencies')
class EdgeTests(TestCase):
    def test_closed_surface(self):
        # Independently count edge incidence and integrate the physical area.
        m,d = foil_pair()
        exterior,parent,n = shell(m)
        area = geometry(exterior)[1]
        length,width,t = .004,.0008,18e-6
        self.assertAlmostEqual(area.sum(),4*(length*width+t*(length+width)),places=15)
        for j in range(4):
            self.assertAlmostEqual(area[np.array(exterior.pads)==j].sum(),width*t,places=15)
        edges = {}
        for tri in exterior.xyz:
            for a,b in _edges(tri):
                key = _key(a,b)
                edges[key] = edges.get(key,0)+1
        self.assertEqual(set(edges.values()),{2})
        self.assertEqual(set(parent),set(range(n)))

    def test_direct_and_reversal(self):
        m,d = mesh_route(route('coupled'),.8)
        model = system(m,d)
        a,h = sweep(model,2)
        b,g = sweep(model,2,direct=True)
        np.testing.assert_allclose(a,b,rtol=1e-9)
        np.testing.assert_allclose(h,g,atol=1e-12)
        self.assertTrue((h>=0).all())
        self.assertFalse(h[np.array(m.nets)!='board'].any())
        rev = [[(v,u) for u,v in d[0]],d[1]]
        c,power = sweep(system(m,rev),2)
        np.testing.assert_allclose(c[0],a[0],rtol=1e-9)
        np.testing.assert_allclose(c[1],-a[1],rtol=1e-9)
        np.testing.assert_allclose(power,h,atol=1e-12)

    def test_refinement_cache(self):
        m,d = mesh_route(route('transition'),.8)
        cache = []
        system(m,d,cache=cache)
        finer = m.refine([0,1,len(m.xyz)//2])
        warm = sweep(system(finer,d,cache=cache),1)
        cold = sweep(system(finer,d),1)
        for a,b in zip(warm,cold):
            np.testing.assert_allclose(a,b,rtol=1e-9,atol=1e-13)

    def test_cases(self):
        for k in CASES:
            with self.subTest(k=k):
                a,b = route(k),variant(k)
                self.assertEqual(a.ports,b.ports)
                self.assertEqual(a.vias,b.vias)
                self.assertEqual(sum(not p.equals(q) for (_,p),(_,q) in zip(a.sheets,b.sheets)),1)
                for r in (a,b):
                    m,d = mesh_route(r,.7)
                    skin,_,n = shell(m)
                    self.assertGreater(len(skin.xyz),2*n)
                    self.assertTrue({10*i+j for i in range(len(d)) for j in (0,1)}.issubset(
                        {int(m.electrodes[j].name) for j in skin.pads if j>=0}))

    def test_screen(self):
        def r(x):
            return dict(R=[x]*len(F))
        base = [r(1)]*3
        self.assertEqual(screen(base,[r(1.15)]*3),(1,2))
        self.assertEqual(screen(base,[r(1.05),r(.85),r(.8)]),(-1,3))
        self.assertEqual(screen(base,[r(.98)]*3),(0,3))
        self.assertEqual(screen(base,[r(.8),r(1.3),r(.8)]),(0,3))
        with self.assertRaises(ValueError):
            screen(base,[r(np.nan)]*2)
        with self.assertRaises(MemoryError):
            ladder(*foil_pair(),grant=100)
