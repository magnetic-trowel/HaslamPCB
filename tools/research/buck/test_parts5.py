# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""M5 part data, unit conversion and constitutive law checks."""
from importlib.util import find_spec
import unittest
from unittest import skipUnless
import numpy as np
from caps5 import INPUT,OUTPUT
from impedance5 import Conditions,load_sweep
from io import StringIO

available = find_spec('numba') and find_spec('haslam')
if available:
    from scipy.integrate import quad
    from cycle45 import inverse_flux
    from cases45 import CASES
    from parts5 import channels,Scenario,Biased


class CapacitorTests(unittest.TestCase):
    def test_complex_import(self):
        meta = Conditions('fixture','synthetic','1',4.,25.,.1,'mounted')
        f = np.geomspace(1e4,1e8,101)
        s = 2j*np.pi*f
        z = .003+1e-9*s+1/(s*10e-6)
        def csv():
            stream = StringIO()
            np.savetxt(stream,np.stack((f,z.real,z.imag),axis=1),delimiter=',',
                       header='Hz,real_ohm,imag_ohm',comments='')
            stream.seek(0)
            return stream
        fit = load_sweep(csv(),meta,max_error=1e-5)
        np.testing.assert_allclose(fit.impedance(f,bias_V=4,temperature_C=25),z,rtol=1e-6)
        self.assertLess(fit.withheld_error,1e-6)
        for hz,bias,lands in [(f,4,True),(f,5,False),(1e9,4,False)]:
            with self.assertRaises(ValueError):
                fit.impedance(hz,bias_V=bias,temperature_C=25,add_lands=lands)
        z[50] = -1.
        with self.assertRaises(ValueError):
            load_sweep(csv(),meta)

    def test_bias(self):
        self.assertAlmostEqual(INPUT.effective_uF(13),13.4)
        self.assertAlmostEqual(OUTPUT.effective_uF(3.32),33.88)
        self.assertAlmostEqual(INPUT.resistance(5e5),.00151/2)
        with self.assertRaises(ValueError):
            OUTPUT.effective_uF(12)
        with self.assertRaises(ValueError):
            INPUT.resistance(1e9)

    def test_two_tones(self):
        f = np.array([0,5e5,1e7])
        i = np.array([0,2j,1])
        r,p = INPUT.equivalent(f,i)
        self.assertAlmostEqual(p,2*(.00151+.25*.010))
        self.assertAlmostEqual(r,p/5)
        with self.assertRaises(ArithmeticError):
            INPUT.equivalent(f,i+2)


@skipUnless(available,"M5 requires Numba and HaslamPCB")
class PartTests(unittest.TestCase):
    def test_temperatures(self):
        np.testing.assert_allclose(channels(25),[.076,.032])
        self.assertGreater(channels(90)[0],channels(25)[0])
        with self.assertRaises(ValueError):
            channels(151)
        with self.assertRaises(ValueError):
            Scenario(inductance=-1)

    def test_flux(self):
        curve = Biased.saturation
        for i in (-4.39,-3.2,-.7,0.,1.,2.1,2.6,4.39):
            def L(u):
                return np.interp(abs(u),*curve.T)
            x = quad(L,0,i,points=[-3.2,-2.1,2.1,3.2])[0]
            for r in (0.,.15):
                mid,jac = inverse_flux(curve,x+r*i,r)
                self.assertAlmostEqual(mid,i,11)
                self.assertAlmostEqual(jac,1/(L(i)+r),11)
        with self.assertRaises(ArithmeticError):
            inverse_flux(curve,5.,0.)

    def test_coupled_esr(self):
        e = Scenario()()
        e.local_C = np.array([80.,70.,65.,65.])
        row,h = e.solve(CASES['nominal'],'screen',15.)
        self.assertGreater(row['esr_iterations'],1)
        self.assertGreater(row['peak_A'],2.1)
        self.assertGreater(row['pair_ohm'][0],INPUT.resistance(5e5))
        np.testing.assert_allclose(2*np.array(row['individual_W']),
                                   [h.parts['Cin.esr'],h.parts['Cout.esr']],rtol=.01)
        b = e.device(h.cells.model,15.)
        self.assertAlmostEqual(b.cin,11900.)
        self.assertAlmostEqual(b.cout,33880.)
        self.assertAlmostEqual(b.differential_nH(2.1),4230.)
