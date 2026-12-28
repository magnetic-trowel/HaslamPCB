# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The voltage reference records against their own tables, and reference.py."""
import unittest

import _haslam  # noqa: F401
from haslam.parts import library as partlib
from haslam.parts import reference as rf
from haslam.parts.charger import typ
from refusals import refused,run

RECORDS = [partlib.load(p) for p in sorted((partlib.ROOT/'reference').glob('*.json'))]
get = lambda mpn:next(r for r in RECORDS if r['mpn']==mpn)


class Records(unittest.TestCase):
    def test_curves_agree_with_the_table(self):
        for r in RECORDS:
            P,C = r['params'],r.get('curves',{})
            v = typ(r,'reference_V')
            with self.subTest(r['mpn']):
                if 'reference_vs_temperature' in C:
                    self.assertAlmostEqual(partlib.interpolate(r,'reference_vs_temperature',25.)/v,1,delta=.012)
                if 'reference_error_vs_temperature' in C:
                    self.assertAlmostEqual(partlib.interpolate(r,'reference_error_vs_temperature',25.),0,delta=.08)
                if 'impedance_vs_frequency' in C and 'dynamic_impedance_ohm' in P:
                    self.assertLess(C['impedance_vs_frequency']['points'][0][1],2.5*max(P['dynamic_impedance_ohm'].values(),key=lambda x:x if isinstance(x,float) else 0))
                if 'phase_vs_frequency' in C:
                    self.assertTrue(all(-20<=y<=185 for _,y in C['phase_vs_frequency']['points']))

    def test_limits_and_spread(self):
        for r in RECORDS:
            with self.subTest(r['mpn']):
                P = r['params']
                v = P['reference_V']
                if 'min' in v and 'max' in v:                                  # the tolerance is that of the printed limits
                    self.assertAlmostEqual(max(v['max']-v['typ'],v['typ']-v['min'])/v['typ']*100,P['tolerance_pct']['max'],delta=.12*P['tolerance_pct']['max']+.02)
                if rf.shunt(r) and 'cathode_min_mA' in P and 'cathode_max_mA' in P:
                    lo,hi = rf.limits(r)
                    self.assertLess(lo,hi/5)
                if not rf.shunt(r):
                    self.assertGreaterEqual(P['vin_V']['min'],typ(r,'reference_V'))
                    self.assertLessEqual(P['vin_V']['max'],P['vin_abs_max_V']['max'])

    def test_every_reference_runs(self):
        for r in RECORDS:
            with self.subTest(r['mpn']):
                P = r['params']
                self.assertIsNotNone(rf.grade(r))
                b = rf.budget(r,(0.,70.),1.,None if rf.shunt(r) else (P['vin_V']['max']-.2,P['vin_V']['max']),(0.,1.))
                self.assertTrue(0<b['rss_pct']<=b['sum_pct']<12)
                if rf.adjustable(r):
                    self.assertAlmostEqual(rf.output(r,1e4,1e4)/typ(r,'reference_V'),2,delta=.02)


class Use(unittest.TestCase):
    def test_output(self):
        r = get('TL431LIBIDBZR')
        v = rf.output(r,1e4,1e4)
        self.assertAlmostEqual(v,(2*2.495*(1+.0014)+.2e-6*1e4)/(1+2*.0014),6)
        self.assertRaises(ValueError,rf.output,r,2e5,1e4)
        self.assertRaises(ValueError,rf.output,get('REF3025AIDBZR'),1,1)

    def test_budget_of_a_series_reference(self):
        b = rf.budget(get('REF3325AIDCKR'),(-40.,125.),0,(3.,5.),(0.,2.))
        self.assertAlmostEqual(b['parts_pct']['temperature'],30*165e-4)
        self.assertAlmostEqual(b['sum_pct'],.15+.495+.01+.01)
        self.assertEqual(rf.budget(get('REF3025AIDBZR'),iout=(0,1))['missing'],['load_regulation_ppm_mA'])

    def test_bias_resistor(self):
        r = get('LM4040D25QDBZR')
        lo,hi = rf.limits(r)
        x = rf.bias(r,(4.5,5.5),(0.,1.))
        self.assertAlmostEqual(x['highest_ohm'],2000/(lo+1))
        self.assertAlmostEqual(x['lowest_ohm'],3000/hi)
        self.assertRaises(ValueError,rf.bias,r,(2.4,5.))

    def test_refusals(self):
        refused(self,rf,'the grade is specified from 0 to 70 C','TL431ACDBZR','--ta',-40,125)
        refused(self,rf,'the grade is specified from -40 to 85 C','LM4040A25IDBZR','--ta',-40,125)
        refused(self,rf,'an input of 12 V is refused','REF3325AIDBZR','--vin',3,12)
        refused(self,rf,'a load of 50 mA is refused','REF3325AIDBZR','--load',0,50)
        refused(self,rf,'a cathode current of 500 mA is refused','TL431ACDBZR','--cload',1,'--current',500)
        refused(self,rf,'the supply falls to 2 V','TL431ACDBZR','--vin',2,5)
        self.assertRaises(ValueError,rf.bias,get('TL431ACDBZR'),(5.,6.),ta=85.)

    def test_a_hot_junction_is_flagged(self):
        r = get('TL431ACDBZR')
        x = rf.bias(r,(30.,31.),(0.,40.),24.)
        self.assertTrue(x['too_hot'])
        self.assertFalse(rf.bias(r,(5.,6.))['too_hot'])

    def test_stability(self):
        r = get('TL431LIBIDBZR')
        self.assertFalse(rf.stable(r,.1,1.)[0])
        self.assertTrue(rf.stable(r,.1,15.)[0])
        self.assertTrue(rf.stable(r,10.,1.)[0])
        self.assertIsNone(rf.stable(r,.1)[0])
        for i in (15.,99.):                                             # the limit stands above the figure's 100 mA there
            ok,why = rf.stable(get('TL431ACDBZR'),1.,i)
            self.assertFalse(ok)
            self.assertIn('of the figure needed',str(why))
        self.assertFalse(rf.stable(get('REF3425IDBVR'),.01)[0])


if __name__=='__main__':
    unittest.main()
