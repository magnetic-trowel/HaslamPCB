# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The optocoupler records against their own tables, and optocoupler.py."""
import math
import unittest

import _haslam  # noqa: F401
from haslam.parts import library as partlib
from haslam.parts import optocoupler as oc
from haslam.parts.charger import typ
from refusals import refused,run

RECORDS = [partlib.load(p) for p in sorted((partlib.ROOT/'optocoupler').glob('*.json'))]
get = lambda mpn:next(r for r in RECORDS if r['mpn']==mpn)


class Records(unittest.TestCase):
    def test_curves_agree_with_the_table(self):
        for r in RECORDS:
            for name,at in (('ctr_vs_current',typ(r,'ctr_at_mA')),('ctr_vs_temperature',25.)):
                c = r.get('curves',{}).get(name)
                if c is None:
                    continue
                with self.subTest(r['mpn'],curve=name):
                    v = partlib.interpolate(r,name,at)
                    if c['y']=='ctr_ratio':
                        self.assertAlmostEqual(v,1,delta=.08)
                    else:                                                      # one typical part of the whole series, not of the grade
                        self.assertTrue(50<=v<=600,v)

    def test_pins_and_channels(self):
        for r in RECORDS:
            with self.subTest(r['mpn']):
                pins = list(r['package']['pins'].values())
                n = typ(r,'channels_count')
                self.assertEqual(pins.count('ANODE'),n)
                self.assertEqual(pins.count('CATHODE'),n)
                self.assertTrue(pins.count('COLLECTOR')==pins.count('EMITTER')==n or ('VCC' in pins and 'GND' in pins))
                side = {k:{v for p,v in r['package']['pins'].items() if (int(p)<=max(map(int,r['package']['pins']))/2)==k} for k in (True,False)}
                self.assertFalse(side[False] & {'ANODE','CATHODE'})            # the diode is on one side of the barrier only
                self.assertFalse(side[True] & {'COLLECTOR','VCC','GND'})

    def test_every_part_runs(self):
        for r in RECORDS:
            with self.subTest(r['mpn']):
                if 'ctr_pct' in r['params']:
                    x = oc.ctr(r)
                    self.assertGreaterEqual(x['min_pct'],20)
                    self.assertTrue(x['guaranteed'])
                    y = oc.feedback(r,12.,2.5,.5)
                    self.assertGreaterEqual(y['input_mA']*y['ctr_pct']/100,.5)
                else:
                    self.assertTrue(oc.drive(r,5.,470.)['least_mA']>6)
                    self.assertRaises(ValueError,oc.ctr,r)


class Use(unittest.TestCase):
    def test_the_guarantee_holds_at_one_point(self):
        r = get('LTV-817S-TA1-C')
        x = oc.ctr(r)
        self.assertEqual((x['min_pct'],x['max_pct'],x['guaranteed']),(200,400,True))
        y = oc.feedback(r,12.,2.5,.5)
        self.assertAlmostEqual(y['highest_ohm'],(12-1.4-2.5)/5e-3)             # the diode may have the 5 mA of the guarantee
        self.assertIsNone(y['estimated_ohm'])
        self.assertAlmostEqual(oc.lag(r,80e3),45,6)

    def test_curves_scale_the_range_without_a_guarantee(self):
        r = get('FODM8801BR2')
        x = oc.ctr(r,.6)
        self.assertLess(x['min_pct'],130)
        self.assertFalse(x['guaranteed'])
        hot = oc.ctr(r,None,(-40.,125.))
        self.assertEqual((hot['min_pct'],hot['max_pct'],hot['guaranteed']),(65,360,True))    # printed over temperature
        y = oc.feedback(r,12.,2.5,.8)
        self.assertGreater(y['estimated_ohm'],y['highest_ohm'])
        self.assertAlmostEqual(y['estimated_mA']*oc.ctr(r,y['estimated_mA'])['min_pct']/100,.8,5)
        self.assertIsNone(oc.lag(r,1e3))
        self.assertIn('NOT guaranteed',run(oc,'FODM8801BR2','--current',3)[1])

    def test_refusals(self):
        m = 'EL817S1(C)(TU)'
        refused(self,oc,'guaranteed at 5 mA only',m,'--current',1)
        refused(self,oc,'guaranteed at 25 C only',m,'--ta',0,70)
        refused(self,oc,'a diode current of 80 mA is refused',m,'--current',80)
        refused(self,oc,'a collector supply of 48 V is refused',m,'--pullup',48,10000)
        refused(self,oc,'a collector current of',m,'--pullup',24,100)
        refused(self,oc,'an ambient temperature of 125 C is refused',m,'--ta',25,125)
        refused(self,oc,'no voltage for the resistor',m,'--feedback',3.3,2.5,.5)
        refused(self,oc,'20 mA is refused',m,'--feedback',12,2.5,20)
        refused(self,oc,'a diode current of 64 mA is refused','6N137S1(TA)','--drive',5,.4,'--resistor',50)
        refused(self,oc,'no threshold current',m,'--drive',5,0,'--resistor',500)

    def test_saturation(self):
        x = oc.saturated(get('EL817S1(C)(TU)'),5.,5.,4700.)
        self.assertAlmostEqual(x['need_mA'],4.8/4.7,6)
        self.assertAlmostEqual(x['margin'],10/(4.8/4.7),6)

    def test_drive(self):
        r = get('6N137S1(TA)')
        x = oc.drive(r,3.3,330.,.4,5.)
        self.assertAlmostEqual(x['least_mA'],(2.9-1.8)/(330*1.05)*1e3,6)
        self.assertFalse(x['ok'])
        self.assertTrue(oc.drive(r,5.,330.)['ok'])
        self.assertTrue(math.isclose(oc.drive(r,5.,330.)['margin'],3.2/330*1e3/5))


if __name__=='__main__':
    unittest.main()
