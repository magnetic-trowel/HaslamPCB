# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Regression and limiting-behavior checks, independent of vendor binary."""
import unittest
from light17c import pulse,stage,delay,adjust
from profile17b import packets


class LightLoad(unittest.TestCase):
    def test_timing(self):
        a = pulse('TPS62932DRLR',12.,3.,5.6e-6,500000.,.1/3.)
        b = pulse('TPS62933DRLR',12.,3.,5.6e-6,500000.,.1/3.)
        self.assertAlmostEqual(a['threshold_A'],.53+delay()*9/5.6e-6)
        self.assertLess(a['peak_A'],b['peak_A'])
        self.assertLess(b['frequency_Hz'],a['frequency_Hz'])
        self.assertAlmostEqual(a['peak_A']**2*5.6e-6*12/9/2*a['frequency_Hz'],.1)
        self.assertEqual(pulse('TPS62932DRLR',12,3,5.6e-6,500000,1)['active_fraction'],1.)

    def test_override(self):
        m = dict(app=dict(controller=dict(mpn='TPS62932DRLR')),light_load='M17c')
        args = 12.,3.,5.6e-6,500000.,.1/3.
        x,p = adjust(m,*args)
        self.assertTrue(.012<p['iq_mA'][1]<.5)
        o = dict(iq_mA=[.2,.3,.4])
        y,q = adjust(dict(m,loss_model=o,peak_floor_A=.6),*args)
        self.assertEqual(y['peak_A'],.6)
        self.assertEqual(q,o)
        self.assertEqual(adjust(dict(m,light_load='M17b'),*args)[0],packets(*args))

    def test_bias(self):
        def params(part):
            return stage(dict(card=dict(mpn=part),vo=12,light_load='M17c'),6)
        a = params('TPS61088')
        self.assertAlmostEqual(a['iq_mA'][1]*6,.001*6+.110*12)
        self.assertEqual(params('TPS55340')['iq_mA'][1],.5)
        b = params('LTC3119')
        self.assertEqual(b['iq_mA'],[0,0,0])
        self.assertEqual(b['gate_nJ'][1],6*16)
