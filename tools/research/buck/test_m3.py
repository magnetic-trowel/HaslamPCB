# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fast invariants. Run qualify3.py separately for the full SPICE matrix."""
import os
from dataclasses import replace
import shutil
import unittest
import numpy as np

from buck3 import Model, command, ideal
from layout3 import Loops, extract
from qualify3 import check_ideal, compare
from reference import Buck
import spice3


class ConverterTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.b = Model(extract(.0004,.0004))

    def test_m0(self):
        check_ideal()
        b = Buck(9,5,3,4.7e-6,44e-6,500e3)
        x,_ = ideal(b,32)
        np.testing.assert_allclose(x[0],x[-1],rtol=1e-12)
        with self.assertRaises(ValueError):
            ideal(b,1)

    def test_validity(self):
        with self.assertRaises(ValueError):
            Loops(.01,1e-9,.02,1e-9,-1.01e-9)
        for args in (dict(target=13.),dict(rise=25.),dict(high=0),dict(load=np.nan)):
            with self.assertRaises(ValueError):
                replace(self.b,**args)
        with self.assertRaises(ValueError):
            self.b.events(.001)

    def test_event_splits_and_decoupling(self):
        b = replace(self.b,loops=replace(self.b.loops,mutual=0.))
        w = b.cycle(b.initial(),.23,.1)
        self.assertTrue(np.all(np.diff(w[0])>0))
        for t in b.events(.23)[:,0]:
            self.assertEqual(np.sum(w[0]==t),1)
        np.testing.assert_array_equal(w[4],0.)
        self.assertLess(min(w[6]),0.)

    def test_extraction(self):
        p = self.b.loops
        self.assertAlmostEqual(p.rb,2*.004*1.72e-8/(.0004*18e-6),places=12)
        self.assertAlmostEqual(p.lv/p.lb,1.,delta=.001)
        self.assertGreater(p.mutual,0.)

    def test_trim_and_feedback(self):
        b = self.b
        z = np.r_[b.initial(),.28]
        z[6:8] = 1.,3.32
        def pulse(v,i):
            return command(b,z,b.target,b.load,v,i)
        self.assertAlmostEqual(pulse(3.32,1.),z[-1])
        self.assertLess(pulse(3.4,1.),z[-1])
        self.assertGreater(pulse(3.32,.9),z[-1])

    @unittest.skipUnless(shutil.which(os.environ.get("NGSPICE","ngspice")), "ngspice unavailable")
    def test_spice_one_cycle(self):
        b = self.b
        x = b.initial()
        x[6:8] = 1.,3.32
        w = b.cycle(x,.28,b.load)
        s = spice3.run(b,x,[(.28,b.load)],.075)
        compare(b.observe(w,.28,b.load),spice3.measure(b,s,b.load))
        # First cycle is not periodic, so stored energy can change.
        self.assertGreater(abs(w[7,-1]-x[6]),1e-4)
