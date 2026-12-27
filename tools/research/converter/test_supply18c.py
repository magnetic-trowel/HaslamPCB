# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Capability probes and cross-controller selection tests."""
from unittest import TestCase
from pathlib import Path
import numpy as np
from kit13 import read
from supply18c import ADI,TI,FLY,card,select
from run18c import normalize
from guards18c import regressions
from assembly18c import components,ports,reduce_bank
from buck18c import devices,drives,state,efficiency_curve
from partlib import missing,check


class Supply(TestCase):
    def setUp(self):
        self.cell = read(Path(__file__).with_name('cell18b.json'))

    def test_stock_and_margin(self):
        x = normalize(self.cell)
        self.assertEqual(select(x)['candidates'],[ADI])
        self.assertIn('no allowance for input path drop',select(x)['excluded'][TI])
        self.assertIn(TI,select(dict(x,vin_V=[2.1,4.3]))['candidates'])
        for p in (ADI,TI,FLY):
            self.assertFalse(check(card(p))+missing(card(p)))
            self.assertTrue(all(s['distributor']=='other' for s in card(p)['stock']))
        self.assertAlmostEqual(sum(a['power_W']*a['fraction'] for a in x['profile']),.0185525)

    def test_missing_input(self):
        with self.assertRaises(ValueError):
            normalize(dict(self.cell,loads=[{'mA':20,'fraction':.5}]))
        with self.assertRaises(ValueError):
            normalize(dict(self.cell,isolated=True))
        s = normalize(dict(self.cell,isolated=True,corridor_mm=4,vin_V=[18,30],
               vout_V=5,loads=[dict(W=5,fraction=.05),dict(W=.1,fraction=.95)]))
        self.assertEqual(select(s)['candidates'],[FLY])

    def test_curve(self):
        self.assertAlmostEqual(efficiency_curve(3.6,.01),.814)
        self.assertGreater(efficiency_curve(2.5,.005),efficiency_curve(4.2,.005))
        for v in (2,3.15,4.3):
            for load in (.005,.025,.05):
                a = state(ADI,v,load,353200,np.eye(4)*.01,calibrated=True)
                self.assertGreaterEqual(a['valley'],-1e-10)
                self.assertLessEqual(a['rate'],2250000.1)
                self.assertAlmostEqual(a['inductance_H'],4.7e-6)

    def test_network(self):
        groups = [(components(n,5,'MSD1260'),ports(n)) for n in (2,3,4)]
        groups.extend((devices(p,353200,True),drives(p)) for p in (ADI,TI))
        for parts,groups in groups:
            nets = {k+'.'+n:s for k,x in parts.items() for n,s in x['pins'].items()}
            for group in groups:
                for a,b in group:
                    self.assertEqual(nets[a],nets[b])
        self.assertEqual(devices(ADI,353200,True)['U1']['pins']['7'],'GND')

    def test_unequal_branches(self):
        R = np.eye(8)*.001
        R[5:,5:] = np.diag([.002,.015,.045])
        f = dict(R=R,L=R*1e-6,heat=R[None,:,:])
        a,b = [reduce_bank(f,4,mode) for mode in (False,True)]
        self.assertAlmostEqual(sum(a['weights']),1.)
        self.assertGreater(a['weights'][1],a['weights'][3])
        np.testing.assert_allclose(a['weights'],b['weights'],atol=1e-12)
        np.testing.assert_allclose(a['R'],a['heat'].sum(axis=0))

    def test_guard(self):
        a = dict(fixture='a',routed=1,spread_width_mm=2,plane_count=1,
                 front_recalled=1.,neck_fraction=.1,peak_C=50.,loss_W=.1)
        self.assertFalse(regressions(a,a))
        changed = dict(a,plane_count=0,neck_fraction=.99,peak_C=55.,spread_width_mm=.2)
        self.assertEqual(set(regressions(a,changed)),{'plane_count','neck_fraction','peak_C','spread_width_mm'})
        with self.assertRaises(ValueError):
            regressions(a,dict(a,fixture='b'))
