# SPDX-License-Identifier: GPL-3.0-or-later
import unittest
import numpy as np

import edge_heat10 as check


class Balances(unittest.TestCase):
    def setUp(self):
        self.t=np.array([[[2.,4.]],[[3.,1.]]])
        self.q=np.array([[[1.,2.]],[[.25,.5]]])
        self.a=np.array([[.5,.25]])

    def test_fractional_face_and_declared_part(self):
        result=check.balance(3.,dict(part=.75),self.q,self.a,1.,self.t)
        self.assertEqual(result["energy_relative"],0.)
        self.assertEqual(result["rise_K"],4.)

    def test_clipped_source_or_overstated_face(self):
        with self.assertRaises(ArithmeticError):
            check.balance(3.,dict(part=1.),self.q,self.a,1.,self.t)
        with self.assertRaises(ArithmeticError):
            check.balance(3.,dict(part=.75),self.q,np.ones_like(self.a),1.,self.t)

    def test_report_keeps_a_failed_grid(self):
        row=dict(previous_error="no heat",rise_K=1.,old_excluded_copper_W=1.e-5,energy_relative=1.e-12,
                 dc_relative=0.,outline_relative=0.,before_K=None)
        result=check.summary([dict(seconds=1.,grids=[row,dict(previous_error=None,error="bad contact")])])
        self.assertEqual(result["resolved"],1)
        self.assertEqual(result["errors"],{"bad contact":1})
        self.assertEqual(result["recovered"],0)
        self.assertIsNone(result["maximum_grid_spread_K"])
