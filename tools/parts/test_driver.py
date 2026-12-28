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
gap = lambda r,key:key in partlib.gap_keys(r)                    # a fact may be absent only where the record says why


class Records(unittest.TestCase):
    def test_every_output_reproduces_its_edge(self):
        n = 0
        for r in RECORDS:
            for side,(_,_,time) in gd.SIDES.items():
                with self.subTest(r['mpn'],side=side):
                    o = gd.output(r,side)
                    if not o['ohm']:                             # a peak current alone
                        self.assertTrue(gap(r,gd.SIDES[side][1]) and o['how']==gd.SIDES[side][0] and o['limit']>0,o)
                        continue
                    self.assertLess(o['ohm'],150,o)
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
                    top = 'supply_V'
                    if 'max' not in P.get(top,{}):
                        self.assertTrue(gap(r,'supply_V.max' if top in P else top),'no supply maximum and no gap for it')
                        top = 'supply_abs_max_V' if 'supply_abs_max_V' in P else 'vcc_zener_V'
                    self.assertLess(typ(r,'uvlo_rising_V'),P[top]['max'])
                for lo,hi in (('supply_V','supply_abs_max_V'),('tj_max_C','tj_abs_max_C'),('hs_max_V','boot_abs_max_V')):
                    if lo in P and hi in P and not ('max' not in P[lo] and gap(r,lo+'.max')):
                        self.assertLessEqual(P[lo]['max'],P[hi]['max'],hi)

    def test_every_record_runs(self):
        for r in RECORDS:
            with self.subTest(r['mpn']):
                if r.get('control')=='drain voltage':
                    self.assertRaisesRegex(ValueError,'synchronous rectifier',gd.loss,r,20,100,12)
                    continue
                vdd = None
                if not {'typ','max'}&set(r['params'].get('supply_V',{})) and 'switching_supply_V' not in r['params']:
                    self.assertTrue(gap(r,'supply_V.max' if 'supply_V' in r['params'] else 'supply_V'))
                    self.assertRaisesRegex(ValueError,'names no supply',gd.loss,r,20,100)
                    vdd = 12
                v = gd.supply(r,vdd)
                t,i = gd.edge_ns(r,'source',5,min(3,v/2),vdd)
                self.assertTrue(.3<t<500 and .01<i<40,(t,i))
                p = gd.loss(r,20,100,vdd)
                self.assertTrue(0<p['chip_W']<=p['gate_W']+(1.1e-6*v*typ(r,'quiescent_uA') if r['mpn']=='HIP4081AIBZ' else .1))  # that one idles at 0.13 W
                if 'boot_supply_V' in r['params']:
                    self.assertGreater(gd.bootstrap(r,20,100,1.)['vboot_low_V'],v-2)

    def test_a_part_without_a_logic_input_says_so(self):
        said = {r['mpn'] for r in RECORDS if 'no logic input' in str([r['summary'],r['gaps']])}
        self.assertEqual({r['mpn'] for r in RECORDS if 'control' in r},said)
        self.assertEqual({r['mpn'] for r in RECORDS if r.get('control')=='oscillator'},{r['mpn'] for r in RECORDS if 'own oscillator' in r['summary'] or 'with an oscillator' in r['summary']})

    def test_every_maker_states_its_isolation_in_the_same_column(self):
        import partgen_driver_makers as makers
        for m in (m for f in makers.F.values() for m in f['parts']):
            for k,col in (('isolation_kV','min'),('isolation_surge_kV','typ'),('isolation_working_V','typ')):   # a test voltage is a minimum
                p = get(m)['params'].get(k)
                if p:
                    self.assertEqual([c for c in ('min','typ','max') if c in p],[col],(m,k))
                    self.assertRegex(p['cond'],r'(?i)rms|peak|d\.?c|Vpk|VIORM|VIOTM|VIOSM',(m,k))

    def test_the_supply_is_that_of_the_output_stage(self):
        p = get('HIP2104FRAANZ')['params']                          # 50 V battery input, 12 V from its own regulator
        self.assertLess(p['supply_V']['max'],13)
        self.assertEqual(p['regulator_input_V']['max'],50)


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

    def test_a_part_without_a_logic_input(self):
        r = get('UCC24612-1DBVR')
        for f,a in (gd.loss,(20,100)),(gd.edge_ns,('source',5,3)),(gd.dead_time,(50,)):
            self.assertRaisesRegex(ValueError,'synchronous rectifier',f,r,*a)
        self.assertAlmostEqual(gd.output(r,'sink')['limit'],4)
        refused(self,gd,'synchronous rectifier','UCC24612-1DBVR','--qg',10,'--f',100)
        r = get('IRS2153DSTRPBF')
        self.assertIn('own oscillator',gd.loss(r,20,100,12)['assumed'][0])
        self.assertNotIn('own oscillator',str(gd.loss(get('IRS2184STRPbF'),20,100)['assumed']))
        self.assertAlmostEqual(gd.dead_time(r),typ(r,'dead_time_ns')-(typ(r,'delay_matching_ns') or 0))
        self.assertRaisesRegex(ValueError,'own oscillator',gd.dead_time,r,500)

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
