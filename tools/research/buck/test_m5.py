# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Thermal controls independent of the electrical calibration."""
from importlib.util import find_spec
import unittest
from unittest import skipUnless
import numpy as np

available = find_spec('numba') and find_spec('haslam')
if available:
    from electro5 import fixture,verify,overlap,fixed_point
    from haslam.em.mesh import Mesh,Layer
    from haslam.em.thermal import Thermal


@skipUnless(available,"M5 needs Numba and the HaslamPCB source path")
class ThermalControls(unittest.TestCase):
    def test_slab(self):
        # The entire face carries uniform flux. The exact solution is a
        # series dielectric and film path in parallel with the upper film.
        m = Mesh(0.,0.,5,4,1.,[Layer('top',1.,.018),Layer('bottom',0.,.018)])
        b = Thermal(m,[1.],h=12.,k_fr4=.3,k_fr4_in=.8)
        q = np.zeros(b.shape)
        q[0] = 1e-3
        upper,lower = b.solve(q)
        top = 1000/(12+1/(.001/.3+1/12))
        np.testing.assert_allclose(upper,top,rtol=1e-10)
        np.testing.assert_allclose(lower,top/(1+12*.001/.3),rtol=1e-10)

    def test_superposition_and_independent_flux(self):
        b = fixture(.2)
        q = np.zeros(b.shape)
        q[0,30,25] = .045
        p = np.array([.15,.09,.01,.01])
        a,j = b.solve_j(q,p)
        c,d = b.solve_j(q)
        e,f = b.solve_j(q*0,p)
        np.testing.assert_allclose(a,c+e,rtol=1e-9)
        np.testing.assert_allclose(j,d+f,rtol=1e-9)
        self.assertAlmostEqual(a.sum()*10*(.0002**2),q.sum()+sum(p),9)
        for temp,power,(cells,g,_) in zip(j,p,b.junctions):
            self.assertAlmostEqual(g*(temp-np.mean([a[cell] for cell in cells])),power,9)

    def test_feedback(self):
        steady = fixed_point(lambda t:(25.+.2*t,{}),[100.])
        self.assertAlmostEqual(steady['state'][0],31.25,3)
        for k in (1.1,-1.):
            with self.assertRaises(ArithmeticError):
                fixed_point(lambda t:(25.+k*t,{}),[30.])

    def test_conservation(self):
        np.testing.assert_allclose(overlap(np.array([.2,1.2]),np.arange(3)),[[.8,.2]])
        with self.assertRaises(ValueError):
            overlap(np.array([-.2,1.2]),np.arange(3))
        with self.assertRaises(ValueError):
            fixture(h=0.)
        a = verify(fixture(.2))
        self.assertLess(a['start_delta_K'],.005)
        self.assertLess(abs(a['thermal_balance_W']),1e-8)
        self.assertGreater(a['state'][4],a['surface'].max())
        self.assertFalse(a['hardware_validated'])
