# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The gate driver records against their own tables, and gate_driver.py."""
import unittest

import _haslam  # noqa: F401
from haslam.parts import gate_driver as gd
from haslam.parts import library as partlib
from haslam.parts.charger import typ
from refusals import refused,run

RECORDS = [partlib.load(p) for p in sorted((partlib.ROOT/'gate_driver').glob('*.json'))]
get = lambda mpn:next(r for r in RECORDS if r['mpn']==mpn)


class Records(unittest.TestCase):
    def test_every_output_reproduces_its_edge(self):
        n = 0
        for r in RECORDS:
            for side,(_,_,time) in gd.SIDES.items():
                with self.subTest(r['mpn'],side=side):
                    o = gd.output(r,side)
                    self.assertTrue(0<o['ohm']<150,o)
                    if o['how']==time:
                        v0 = typ(r,'switching_supply_V') or r['params']['supply_V'].get('typ',r['params']['supply_V'].get('max'))
                        t = gd.ramp_ns(o['ohm'],o['limit'],typ(r,'switching_load_nF'),v0,*(gd.span(r,time) or (.1,.9)))
                        self.assertAlmostEqual(t/typ(r,time),1,3)
                        n += 1
        self.assertGreater(n,len(RECORDS))

    def test_order_of_the_thresholds(self):
        for r in RECORDS:
            with self.subTest(r['mpn']):
                P = r['params']
                for on,off in (('uvlo_rising_V','uvlo_falling_V'),('boot_uvlo_rising_V','boot_uvlo_falling_V'),('input_high_V','input_low_V')):
                    if on in P and off in P:
                        self.assertGreater(typ(r,on),typ(r,off),on)
                if 'uvlo_rising_V' in P:
                    self.assertLess(typ(r,'uvlo_rising_V'),P['supply_V']['max'])
                for lo,hi in (('supply_V','supply_abs_max_V'),('tj_max_C','tj_abs_max_C'),('hs_max_V','boot_abs_max_V')):
                    if lo in P and hi in P:
                        self.assertLessEqual(P[lo]['max'],P[hi]['max'],hi)

    def test_every_record_runs(self):
        for r in RECORDS:
            with self.subTest(r['mpn']):
                v = gd.supply(r)
                t,i = gd.edge_ns(r,'source',5,min(3,v/2))
                self.assertTrue(.3<t<500 and .01<i<40,(t,i))
                p = gd.loss(r,20,100)
                self.assertTrue(0<p['chip_W']<=p['gate_W']+.1)
                if 'boot_supply_V' in r['params']:
                    self.assertGreater(gd.bootstrap(r,20,100,1.)['vboot_low_V'],v-2)


class Use(unittest.TestCase):
    def test_a_hybrid_pull_up_is_stronger_than_its_table_resistance(self):
        o = gd.output(get('UCC27517DBVR'),'source')
        self.assertLess(o['ohm'],3.)                                 # rout_high_ohm says 5
        self.assertEqual(o['how'],'rise_time_ns')

    def test_ramp(self):
        self.assertAlmostEqual(gd.ramp_ns(2.,None,1.,10,.1,.9),2*2.1972,3)       # RC
        self.assertAlmostEqual(gd.ramp_ns(1e-9,2.,1.,10,.1,.9),4.,6)             # constant current

    def test_loss_splits_with_the_external_resistor(self):
        r = get('UCC27524DR')
        a,b = gd.loss(r,50,300,12),gd.loss(r,50,300,12,rg_on=10,rg_off=10)
        self.assertAlmostEqual(a['gate_W'],2*50e-9*12*300e3)
        self.assertAlmostEqual(a['chip_W'],a['gate_W']+12*.7e-3,6)
        self.assertLess(b['chip_W'],.4*a['chip_W'])

    def test_bootstrap(self):
        r = get('UCC27211ADRMR')
        b = gd.bootstrap(r,30,100,.1,12,.9)
        self.assertAlmostEqual(b['charge_nC'],30+65.0005*.009,3)
        self.assertAlmostEqual(b['droop_V'],b['charge_nC']*1e-2,6)
        self.assertAlmostEqual(b['vboot_low_V'],12-.9-b['droop_V'],6)
        self.assertAlmostEqual(gd.bootstrap(r,30,100,b['cboot_min_uF'],12)['vboot_low_V'],8.,6)     # the recommended minimum
        self.assertRaises(ValueError,gd.bootstrap,get('UCC27517DBVR'),30,100,.1)

    def test_dead_time(self):
        self.assertAlmostEqual(gd.dead_time(get('UCC27712DR')),150-30)
        self.assertAlmostEqual(gd.dead_time(get('UCC27211ADRMR'),50,edge_off_ns=10),50+1-17-10)
        self.assertRaises(ValueError,gd.dead_time,get('UCC27211ADRMR'))
        self.assertAlmostEqual(gd.dead_time(get('IRS2184STRPbF')),400-90)             # the turn-on matching, not the 40 ns of the turn-off
        self.assertAlmostEqual(gd.dead_time(get('DGD2184MS8-13')),395-90)

    def test_the_delay_is_named_after_the_output(self):
        d = lambda m:(typ(get(m),'propagation_delay_on_ns'),typ(get(m),'propagation_delay_off_ns'))
        for a,b in ('UCC27322DR','UCC27321DR'),('UCC27424DR','UCC27423DR'),('2EDN7524F','2EDN7523F'):
            self.assertEqual(d(a),d(b)[::-1])
        for r in RECORDS:
            for k,e in ('on','rising'),('off','falling'):
                v = r['params'].get(f'propagation_delay_{k}_ns')
                if v and v.get('src')=='ds':
                    self.assertIn('output '+e,v['cond'],r['mpn'])

    def test_refuses_a_supply_outside_the_range(self):
        self.assertRaises(ValueError,gd.loss,get('UCC27517DBVR'),10,100,20)
        refused(self,gd,'a supply of 20 V is refused','UCC27517DBVR','--qg',10,'--f',100,'--vdd',20)
        refused(self,gd,'a supply of 3 V is refused','UCC27517DBVR','--qg',10,'--f',100,'--vdd',3)

    def test_refuses_a_temperature_and_flags_a_hot_junction(self):
        refused(self,gd,'ambient temperature of 160 C','UCC27517DBVR','--qg',10,'--f',100,'--ta',160)
        refused(self,gd,'ambient temperature of 160 C','IRS2184STRPbF','--qg',10,'--f',100,'--ta',160)
        self.assertIn('ABOVE THE LIMIT of 140 C',run(gd,'UCC27517DBVR','--qg',20,'--f',100000)[1])
        self.assertNotIn('ABOVE',run(gd,'UCC27517DBVR','--qg',20,'--f',100)[1])
        self.assertTrue(gd.loss(get('UCC27517DBVR'),20,1e5)['too_hot'])
        refused(self,gd,'no such record','NOPE','--qg',1,'--f',1)


if __name__=='__main__':
    unittest.main()
