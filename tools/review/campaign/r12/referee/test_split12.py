# SPDX-License-Identifier: GPL-3.0-or-later
"""Split-fragment topology, conservation and exclusion checks."""
import unittest
from types import SimpleNamespace as NS
from scipy.sparse.csgraph import connected_components
from scipy.sparse.linalg import spsolve
import numpy as np
import shapely as sh
import split12 as s
from test_area12 import mesh

class ThermalFragments(unittest.TestCase):
    shape=sh.union_all([sh.box(0,0,1.15,4),sh.box(1.3,0,6,4)])

    def test_slit(self):
        for step in (.5,.25):
            m=mesh(step)
            m.lab.fill(-1)
            # Unresolved slits stay within one column.
            domain=self.shape if step==.5 else sh.union_all([sh.box(0,0,1.075,4),sh.box(1.15,0,6,4)])
            g=s.Fragments(m,domain)
            self.assertEqual(len(g.split),int(4/step))
            A,film,idx,sep,face=s.expand(m,g,[1.5],10)
            self.assertEqual(connected_components(A,directed=False)[0],2)
            self.assertAlmostEqual(film.sum(),domain.area*2*1e-5,places=12)
            self.assertTrue(np.allclose(spsolve(A,film*7),7,atol=1e-8,rtol=0))
            q=np.zeros_like(film);q[idx[0,1,1]]=.1
            rise=spsolve(A,q)
            self.assertAlmostEqual(rise[idx[0,1,-2]],0,places=14)
            self.assertAlmostEqual(rise@film,.1,places=12)
            self.assertLess(face,1e-10)

    def test_round_holes(self):
        m=mesh();m.lab.fill(-1)
        g=s.Fragments(m,sh.box(0,0,6,4).difference(sh.Point(1.25,2.25).buffer(.3)))
        self.assertEqual(len(g.split[4,2]),4)
        A,film,idx,sep,face=s.expand(m,g,[1.5],10)
        self.assertEqual(connected_components(A,directed=False)[0],1)
        self.assertLess(np.max(np.abs(spsolve(A,film*7)-7)),1e-8)
        self.assertLess(face,1e-10)

    def test_exclusions(self):
        m=mesh()
        with self.assertRaisesRegex(ValueError,'copper-bearing'):
            s.Fragments(m,self.shape)
        m.lab.fill(-1)
        m.cell=lambda x,y:(int(y/.5),int(x/.5))
        m.vias=[NS(x=1.05,y=1)]
        with self.assertRaisesRegex(ValueError,'via'):
            s.Fragments(m,self.shape)
        m.vias=[]
        with self.assertRaisesRegex(ValueError,'no disconnected'):
            s.Fragments(m,sh.box(0,0,6,4))
