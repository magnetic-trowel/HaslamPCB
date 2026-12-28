# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""How the Murata inductor generator reads curves: resonance peaks, false resistance, bad temperature points and thinning."""
from unittest import TestCase
import _haslam  # noqa: F401
import figcurves
import numpy as np
from partgen_murata_inductor import added_resistance,rising
from haslam.parts import library as partlib


class Peaks(TestCase):
    def test_edge_is_no_peak(self):
        x = np.arange(1,11.)
        self.assertIsNone(figcurves.first_peak(list(zip(x,x))))
        self.assertIsNone(figcurves.first_peak(list(zip(x,x[::-1]))))

    def test_needs_a_clear_fall_on_both_sides(self):
        self.assertIsNone(figcurves.first_peak([(1,1),(2,10),(3,9.9),(4,9.1)]))
        self.assertEqual(figcurves.first_peak([(1,1),(2,10),(3,9.9),(4,8.9)]),1)

    def test_ripple_on_a_flank_is_none(self):
        self.assertEqual(figcurves.first_peak([(1,1),(2,5),(3,4.9),(4,8),(5,20),(6,3)]),4)


class Resistance(TestCase):
    f = np.geomspace(1e5,1e7,60)

    def test_losses_that_rise_with_frequency(self):
        self.assertFalse(added_resistance(list(zip(self.f,.1+.05*self.f/1e5)),.1))

    def test_constant_excess(self):
        self.assertTrue(added_resistance(list(zip(self.f,.3+.001*self.f/1e5)),.1))

    def test_inside_the_dc_limit(self):
        self.assertFalse(added_resistance(list(zip(self.f,.105+.001*self.f/1e5)),.1))


class Temperature(TestCase):
    def test_glitches(self):
        self.assertEqual(rising([(.1,0.),(.2,6.),(.3,2.),(.4,5.)]),([(.1,0.),(.3,2.),(.4,5.)],[(.2,6.)]))
        self.assertEqual(rising([(.1,-.1),(.2,1.)]),([(.2,1.)],[(.1,-.1)]))
        self.assertEqual(rising([(0,-3e-15),(.2,1.)]),([(0,0.),(.2,1.)],[]))


class Thinning(TestCase):
    def test_every_reader_finds_the_curve(self):
        x = np.geomspace(.1,1000,400)
        y = 1/np.abs(1/(1j*x)+1j*x/2000+1/400)             # a sharp resonance
        few = figcurves.within(list(zip(x,y)),.02,45)
        a,b = np.array(few).T
        self.assertLess(len(few),150)
        self.assertAlmostEqual(max(b)/max(y),1,places=3)
        for v in (np.interp(x,a,b),np.interp(np.log(x),np.log(a),b),np.exp(np.interp(np.log(x),np.log(a),np.log(b)))):
            self.assertLess(np.abs(v/y-1).max(),.02)


class Records(TestCase):
    def test_measured_peak_is_in_the_curve(self):
        seen = 0
        for path in sorted((partlib.ROOT/'inductor').glob('*.json')):
            r = partlib.load(path)
            p,c = r['params'].get('impedance_peak_ohm'),r.get('curves',{}).get('impedance_vs_frequency')
            if r['manufacturer']=='Coilcraft' or not p or not c or (p['src'],p.get('method'))!=(c['src'],c.get('method')):
                continue
            seen += 1
            with self.subTest(path.stem):
                y = [q[1] for q in c['points']]
                tops = [b for a,b,d in zip(y,y[1:],y[2:]) if a<=b>=d]        # not only the highest: far above the resonance some served curves rise once more
                self.assertLess(min(abs(b/p['typ']-1) for b in tops),.002)
        self.assertGreater(seen,100)
