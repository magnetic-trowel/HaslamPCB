# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The load switch records against their own tables, and load_switch.py."""
import unittest

import _haslam  # noqa: F401
from haslam.parts import library as partlib
from haslam.parts import load_switch as ls
from haslam.parts.charger import typ
from refusals import refused,run

RECORDS = [partlib.load(p) for p in sorted((partlib.ROOT/'load_switch').glob('*.json'))]
get = lambda mpn:next(r for r in RECORDS if r['mpn']==mpn)


class Records(unittest.TestCase):
    def test_curves_agree_with_the_table(self):
        for r in RECORDS:
            P,C = r['params'],r.get('curves',{})
            for name,x in (('rds_on_vs_vin',typ(r,'vin_at_V')),('rds_on_vs_temperature',25.)):
                if name in C and x is not None and 'rds_on_mohm' in P:
                    with self.subTest(r['mpn'],curve=name):
                        y,_ = ls.curve(r,name,x)
                        top = P['rds_on_mohm'].get('max',1.3*typ(r,'rds_on_mohm'))
                        other = name=='rds_on_vs_temperature' and 'VIN' in C[name]['cond']           # it may be drawn at a lower input
                        self.assertTrue(.75*typ(r,'rds_on_mohm')<y<(1.25*top if other else top*1.001),(y,P['rds_on_mohm']))

    def test_order_of_the_limits(self):
        for r in RECORDS:
            with self.subTest(r['mpn']):
                P = r['params']
                self.assertLessEqual(P['vin_V']['max'],P['vin_abs_max_V']['max'])                  # every input has both limits
                for lo,hi in (('uvlo_falling_V','uvlo_rising_V'),('en_low_V','en_high_V'),('en_falling_V','en_rising_V'),('rds_on_mohm','rds_on_hot_mohm'),('shutdown_uA','quiescent_uA')):
                    if lo in P and hi in P:
                        self.assertLessEqual(typ(r,lo),typ(r,hi),lo)

    def test_every_switch_runs(self):
        for r in RECORDS:
            if 'rds_on_mohm' in r['params']:
                with self.subTest(r['mpn']):
                    v = typ(r,'vin_at_V') or r['params']['vin_V']['max']
                    i = .3*(r['params'].get('iout_max_A') or r['params']['current_limit_A']).get('max',1.)
                    a,b = ls.operate(r,v,i),ls.operate(r,v,i,60,worst=True)
                    self.assertTrue(0<a['loss_W']<=b['loss_W'] and a['tj_C']<b['tj_C']<200)
                    if typ(r,'rise_time_us'):
                        self.assertTrue(0<ls.inrush(r,1,v)['inrush_A']<10)


class Use(unittest.TestCase):
    def test_the_junction_and_the_resistance_agree(self):
        r = get('TPS22918DBVR')
        o = ls.operate(r,5,1.5,50)
        self.assertAlmostEqual(o['tj_C'],50+183.2*o['loss_W'],4)
        self.assertAlmostEqual(ls.rds_on(r,5,o['tj_C'])[0],o['ohm'],6)
        self.assertGreater(o['ohm'],.052)
        self.assertAlmostEqual(ls.rds_on(r,5)[0],.052)

    def test_a_lower_input_raises_the_resistance(self):
        r = get('TPS22917DBVR')
        self.assertAlmostEqual(ls.rds_on(r,1.8)[0],.12)
        self.assertTrue(ls.rds_on(r,.5)[1])
        self.assertRaises(ValueError,ls.operate,r,6,1)

    def test_refusals(self):
        refused(self,ls,'an input of 12 V is refused','TPS22965DSGR','--vin',12,'--iout',1)
        refused(self,ls,'an input of 12 V is refused','AP22980FCF10-7','--vin',12,'--iout',1)
        refused(self,ls,'above the bias of 3 V','TPS22965DSGR','--vin',5,'--iout',1,'--vbias',3)
        refused(self,ls,'a bias of 7 V is refused','TPS22965DSGR','--vin',5,'--iout',1,'--vbias',7)
        refused(self,ls,'no bias pin','TPS22918DBVR','--vin',5,'--iout',1,'--vbias',5)
        refused(self,ls,'a current of 7 A is refused','TPS22966DPUR','--vin',5,'--iout',7)
        refused(self,ls,'ambient temperature of 130 C','TPS22966DPUR','--vin',5,'--iout',1,'--ta',130)
        refused(self,ls,'a controller','LM74700QDBVRQ1','--vin',12,'--iout',1)

    def test_what_is_flagged_and_labelled(self):
        out = run(ls,'TPS22966DPUR','--vin',5,'--iout',6,'--ta',85)[1]
        self.assertIn('ABOVE THE LIMIT of 125 C',out)
        self.assertIn('one of 2 channels',out)
        self.assertIn('VBIAS not given',out)
        out = run(ls,'AP22980FCF10-7','--vin',5,'--iout',3)[1]
        self.assertIn('maximum unknown, typical resistance',out)
        self.assertIn('NOT a maximum',out)

    def test_inrush(self):
        i = ls.inrush(get('TPS22919DCKR'),100,5)
        self.assertAlmostEqual(i['inrush_A'],100*4/1280)
        self.assertAlmostEqual(i['rise_us'],1600)

    def test_short_circuit(self):
        s = ls.short(get('TPS22919DCKR'),5)
        self.assertEqual((s['current_A'],s['loss_W']),(.5,2.5))
        self.assertRaises(ValueError,ls.short,get('TPS22918DBVR'),5)


if __name__=='__main__':
    unittest.main()
