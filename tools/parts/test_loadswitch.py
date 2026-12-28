# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The load switch records against their own tables, and load_switch.py."""
import copy
import unittest
from unittest import mock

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
                said = any(a['kind']=='figure' and name in a['keys'] for a in r.get('ambiguities',[]))      # the sheet's figure and table differ
                if name in C and x is not None and 'rds_on_mohm' in P and not said:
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
                        same = next((k for k in ('typ','max','min') if k in P[lo] and k in P[hi]),None)    # a maximum is not held against a typical value
                        if same:
                            self.assertLessEqual(P[lo][same],P[hi][same],lo)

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

    def test_the_maximum_is_the_printed_one(self):
        R = lambda mpn,tj,vin=5.:ls.rds_on(get(mpn),vin,tj,worst=True)[0]*1e3
        for tj in (25,60,105):                                                 # AP22980: one maximum, over -40 to 105 C, and a typical curve
            self.assertAlmostEqual(R('AP22980FCF10-7',tj),7.5)
        self.assertAlmostEqual(R('TPS259470ARPWR',25,20.),45)                  # a higher input does not lower it
        self.assertAlmostEqual(R('TPS2065DGNR',60),135)
        self.assertAlmostEqual(R('TPS22919DCKR',25),125)
        self.assertAlmostEqual(R('TPS22919DCKR',60),200)
        self.assertAlmostEqual(R('NIS5132MN1TXG',140,12.),55*62/44)            # a maximum at 25 C, typical values at 25 and 140 C
        self.assertAlmostEqual(R('TPS2115APWR',125),150)                       # two maxima, at 25 and at 125 C
        self.assertEqual([round(R('TPS22810DBVR',t,12.),6) for t in (-40,0,25,26)],[86,86,86,115])
        self.assertTrue(110<R('TPS2115APWR',70)<150<R('TPS2115APWR',135))
        for r in RECORDS:
            P = r['params']
            if 'rds_on_mohm' in P:
                with self.subTest(r['mpn']):
                    v = typ(r,'vin_at_V')
                    y = [ls.rds_on(r,v,t,worst=True)[0]*1e3 for t in range(25,151,5)]
                    self.assertTrue(all(a<=b+1e-9 for a,b in zip(y,y[1:])),y)
                    crossed = any('rds_on_vs_temperature' in a['keys'] for a in r.get('ambiguities',[]))      # the record says that the figure and the table disagree
                    self.assertTrue(crossed or all(ls.rds_on(r,v,t)[0]*1e3<=q+1e-9 for t,q in zip(range(25,151,5),y)))
                    for t in (-40,0) if ls.maxima(r) else ():                  # the range maxima hold there, that of 25 C as the hotter one
                        cold = ls.rds_on(r,v,t,worst=True)[0]*1e3
                        self.assertGreaterEqual(cold,min(top for _,_,top in ls.maxima(r))-1e-9)
                        self.assertGreaterEqual(cold,ls.rds_on(r,v,t)[0]*1e3)
                    for t,wide,top in ls.maxima(r):
                        self.assertGreaterEqual(ls.rds_on(r,v,t,worst=True)[0]*1e3,top-1e-9)
                        bare = dict(r,curves={k:c for k,c in r.get('curves',{}).items() if k!='rds_on_vs_temperature'})
                        self.assertAlmostEqual(ls.rds_on(r,v,t,worst=True)[0],ls.rds_on(bare,v,t,worst=True)[0])      # a typical curve moves no printed maximum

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
        self.assertIn('maximum: 7.5 mOhm',run(ls,'AP22980FCF10-7','--vin',5,'--iout',3)[1])
        self.assertIn('steps up just above 25 C: the printed maximum is 86 mOhm at 25 C and 115 mOhm over the range to 105 C',run(ls,'TPS22810DBVR','--vin',12,'--iout',1)[1])
        self.assertNotIn('steps up',run(ls,'TPS2065DGNR','--vin',5,'--iout',.5)[1])
        r = copy.deepcopy(get('TPS22919DCKR'))                                 # a sheet that prints the typical resistance only
        del r['params']['rds_on_mohm']['max'],r['params']['rds_on_hot_mohm']
        with mock.patch.object(partlib,'load',return_value=r):
            out = run(ls,'TPS22919DCKR','--vin',5,'--iout',1)[1]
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
