# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Application, ranking, calibration and battery regression tests."""
from unittest import TestCase
from kit13 import read
from boards18f import *
from model18f import *
from audit18f import validate_curves


class Preset(TestCase):
    def setUp(self):
        self.raw = read(Path(__file__).with_name('cell18f.json'))
        self.s = profile(self.raw)
        self.a = PARTS['TPS628437DRLR']
        self.d = next(options(self.a))

    def test_pinouts(self):
        # Supply, ground, switch, direct sense, enable and VSET.
        for chip,indices in [('TPS628437DRLR',(2,1,5,6,4,3)),('TPS62840DLCR',(2,1,7,8,4,5)),
                             ('MAX38640AELT+T',(1,3,2,5,6,4))]:
            a = PARTS[chip]
            p = bom(a,next(options(a)))
            nets = {k+'.'+pin:n for k,x in p.items() for pin,n in x['pins'].items()}
            self.assertEqual([nets[f'U1.{i}'] for i in indices],
                ['VIN','GND','SW','OUT','VIN','SET' if chip.startswith('MAX') else 'GND'])
            for group in drives(a):
                for x,y in group:
                    self.assertEqual(nets[x],nets[y])
            if 'SET' in a['pins']:
                self.assertEqual(p['R1']['value'],'768k')

    def test_domain_and_holds(self):
        plans,held = screen(self.s)
        self.assertEqual(len(PARTS),6)
        self.assertEqual(len(held),3)
        self.assertEqual(len(plans),3)
        with self.assertRaises(ValueError):
            profile(dict(self.raw,vout_V=1.81))
        with self.assertRaises(ValueError):
            profile(dict(self.raw,battery={'states':[[3,.95]]}))

    def test_calibration(self):
        self.assertEqual(len(validate_curves()),30)
        for x in validate_curves():
            self.assertNotIn(x['mA'],LIB['calibration_mA'])
            self.assertLessEqual(abs(x['error_pp']),1.01)
        for part in list(PARTS)[:3]:
            for v in [2.,3.15,3.6,4.3]:
                for ma in [5,25,50]:
                    a = PARTS[part]
                    z,M,f = waveform(part,a['uH'],v,ma)
                    self.assertAlmostEqual(z['ah']+z['al'],ma*.001)
                    self.assertGreaterEqual(z['valley'],-1e-8)
                    self.assertGreaterEqual(np.linalg.eigvalsh(M).min(),-1e-10)
                    if a['clock_MHz']:
                        self.assertLessEqual(z['rate'],a['clock_MHz']*1e6+1e-6)

    def test_energy(self):
        r = np.zeros((4,4))
        d = self.d
        plan = prepare(self.s,d)
        result = score(plan,r,r,0,0)
        watts = sum(w*.0018*i for i,w in self.s['loads'])
        self.assertAlmostEqual(watts,.01845)
        loss = max(sum(w*.0018*i*(1/efficiency(d['part'],v,i)-1) for i,w in self.s['loads'])
                   for v in plan['lines'])
        self.assertAlmostEqual(result['loss_W'],loss)
        self.assertGreater(score(plan,np.eye(4)*.01,r,0,0)['loss_W'],loss)

    def test_source(self):
        def calc(**kwargs):
            return profile(dict(self.raw,battery=kwargs))
        s = calc(states=[[3.6,1.]],discharge_mAh_V=[[0,3.6],[1000,3.6]])
        r = np.zeros((4,4))
        m = score(prepare(s,self.d),r,r,1,1)
        self.assertAlmostEqual(m['hours'],3.6/(.01845+m['battery_W']))
        s = calc(resistance_ohm=.1,states=[[3.6,1]],effective_fraction=.5,step_s=1e-6,
                 discharge_mAh_V=[[0,4.3],[750,3.2],[1000,2.]])
        n = score(prepare(s,self.d),r,r,1,1)
        self.assertGreater(n['battery_W'],m['battery_W'])
        self.assertGreater(n['droop_V'],m['droop_V'])
        self.assertLess(n['hours'],m['hours'])
        with self.assertRaises(ValueError):
            calc(discharge_mAh_V=[[0,3],[1,4]])
