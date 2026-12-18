# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Matrix counterexamples, analytic coupling references and negative-mode rejection."""
import unittest
import numpy as np
import board15  # load the sibling field modules
from mesh2 import Mesh
from energy15f import check_energy,EnergyError,guard,corrected,preflight,magnetic
from strips15f import shared,strips


class Energy(unittest.TestCase):
    def test_pairwise_bounds_do_not_imply_passivity(self):
        a = np.array([[1.,.9,.9],[.9,1.,.1],[.9,.1,1.]])
        self.assertTrue(all(np.linalg.det(a[np.ix_(p,p)])>0 for p in ([0,1],[1,2],[0,2])))
        with self.assertRaisesRegex(EnergyError,'pivot'):
            check_energy(a)

    def test_nearly_singular_unverified(self):
        a = np.diag([1.,1e-17])
        with self.assertRaises(EnergyError):
            check_energy(a)
        for v in (np.nan,np.inf,-1.,0.):
            with self.assertRaises(EnergyError):
                check_energy(np.diag([1.,v]))
        with self.assertRaises(EnergyError):
            check_energy(np.array([[1.,.1],[.2,1.]]))

    def test_shift_is_not_simulated(self):
        a = np.array([[3.,1.],[1.,2.]])
        original = a.copy()
        self.assertGreater(check_energy(a),0)
        np.testing.assert_array_equal(a,original)
        with self.assertRaisesRegex(EnergyError,'resistive'):
            guard(a,-a)

    def test_coplanar_foil(self):
        # Two long, thin triangles with common edge on a 70 um foil.
        tri = np.array([[[0.,0,0],[2,0,0],[2,.014,0]],[[0,0,0],[2,-.014,0],[2,0,0]]])*1e-3
        mesh = Mesh(tri,np.ones(2),np.full(2,70e-6),(),(-1,-1),('A','A'))
        g = magnetic(mesh)
        self.assertEqual(preflight(mesh)['bad_edges'],1)
        self.assertLess(np.linalg.det(g),0.)
        diag = np.diag(g).copy()
        out = {}
        corrected(mesh,g,out)
        np.testing.assert_array_equal(np.diag(g),diag)
        self.assertEqual(g[0,1],g[1,0])
        reference = strips(*shared(tri),70e-6,64)
        # The fixed-order screen and the independent higher-order check
        # have different accuracy budgets on this singular aspect ratio.
        self.assertLess(abs(g[0,1]/reference-1),.001)
        fine = corrected(mesh,magnetic(mesh),{},order=20)
        self.assertLess(abs(fine[0,1]/reference-1),1e-5)
        self.assertGreater(check_energy(g),0)
        self.assertEqual(out['remaining'],0)
        self.assertEqual(out['violations'],1)

    def test_unhandled_depth_is_rejected(self):
        tri = np.array([[[0.,0,0],[2,0,0],[2,.014,0]],[[0,0,1],[2,-.014,1],[2,0,1]]])*1e-3
        mesh = Mesh(tri,np.ones(2),np.full(2,70e-6),(),(-1,-1),('A','A'))
        with self.assertRaises(EnergyError):
            corrected(mesh,np.array([[1.,1.1],[1.1,1.]]),{})

    def test_bad_energy_stops_before_eigendecomposition(self):
        from unittest.mock import patch
        from shapely.geometry import box,LineString
        from mesh2 import Copper,Contact,build
        from field12d import project
        terminals = [Contact(ref,'X',0.,LineString([(x,.001),(x,.002)]))
                     for ref,x in [('a',0.),('b',.005)]]
        mesh = build([Copper('X',0.,box(0,0,.005,.003),35.e-6)],terminals,span=.001)
        def negative(m,_):
            return -np.eye(len(m.xyz))
        with patch('field12d.linalg.eigh',side_effect=AssertionError('late check')):
            with self.assertRaisesRegex(EnergyError,'magnetic'):
                project(mesh,[[('a','b')]],4.2,{},kernel=negative)
