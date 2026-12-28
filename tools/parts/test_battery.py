# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The battery protector records against each other, and battery_protector.py."""
import unittest

import _haslam  # noqa: F401
from haslam.parts import battery_protector as bp
from haslam.parts import library as partlib
from haslam.parts.charger import typ
from refusals import refused,run

RECORDS = [partlib.load(p) for p in sorted((partlib.ROOT/'battery_protector').glob('*.json'))]
get = lambda mpn:next(r for r in RECORDS if r['mpn']==mpn)


class Records(unittest.TestCase):
    def test_thresholds_are_in_order(self):
        self.assertGreater(len(RECORDS),30)
        for r in RECORDS:
            with self.subTest(r['mpn']):
                self.assertTrue(1.9<typ(r,'overdischarge_V')<typ(r,'overdischarge_release_V')<typ(r,'overcharge_release_V')<typ(r,'overcharge_V')<4.7)
                self.assertLess(typ(r,'overcharge_V'),r['params']['vbat_abs_max_V']['max'])
                key = '_A' if partlib.protector_switch(r)=='internal' else '_V'
                self.assertLess(typ(r,'discharge_overcurrent'+key),typ(r,'short_circuit'+key))
                self.assertLess(typ(r,'discharge_overcurrent'+key),.25 if key=='_V' else 100)
                if 'charge_overcurrent_V' in r['params']:
                    self.assertLess(r['params']['charge_overcurrent_V']['max'],0)
                    self.assertEqual(r['params']['charge_overcurrent_V']['min'],min(v for v in r['params']['charge_overcurrent_V'].values() if partlib.number(v)))

    def test_delays_have_their_unit(self):
        for r in RECORDS:
            with self.subTest(r['mpn']):
                self.assertTrue(15<=typ(r,'overdischarge_delay_ms')<=150)
                self.assertTrue(50<=typ(r,'overcharge_delay_ms')<=5000)
                self.assertTrue(5<=typ(r,'discharge_overcurrent_delay_ms')<=50)
                if 'short_circuit_delay_us' in r['params']:
                    self.assertLess(typ(r,'short_circuit_delay_us'),typ(r,'discharge_overcurrent_delay_ms')*1e3)

    def test_every_evaluation_runs(self):
        for r in RECORDS:
            path = {} if partlib.protector_switch(r)=='internal' else dict(rds=20,rds_max=30)
            for kind in bp.KINDS:
                if kind+('_V' if path else '_A') in r['params']:
                    with self.subTest(r['mpn'],kind=kind):
                        t = bp.trip(r,kind,**path)
                        v = [x for x in (t['holds_A'],t['typ_A'],t['opens_A']) if x is not None]
                        self.assertEqual(v,sorted(v))
                        self.assertGreater(v[0],0)


class Use(unittest.TestCase):
    def test_the_worked_examples_of_the_sheets(self):
        # Fortune: RON = VOIP/(2*IT), 3 A at 25 mohm; Texas Instruments: 100 mV/7 A = 14.3 mohm over both MOSFETs
        self.assertAlmostEqual(bp.trip(get('DW01A-G'),rds=25)['typ_A'],3)
        self.assertAlmostEqual(bp.trip(get('BQ29700DSER'),rds=14.3/2)['typ_A'],7,1)

    def test_limits_take_the_resistance_that_decides(self):
        t = bp.trip(get('DW01A-G'),rds=12,rds_max=20)
        self.assertAlmostEqual(t['holds_A'],.12/.040)
        self.assertAlmostEqual(t['opens_A'],.18/.024)
        self.assertEqual(t['delay_ms'],(None,10,20))
        self.assertAlmostEqual(bp.trip(get('DW01A-G'),rds=12,fets=1,shunt=3)['typ_A'],10)

    def test_a_charge_current_is_a_magnitude(self):
        t = bp.trip(get('BQ29700DSER'),'charge_overcurrent',rds=10)
        for k,v in dict(holds_A=4.25,typ_A=5,opens_A=5.75).items():
            self.assertAlmostEqual(t[k],v)

    def test_outcome(self):
        r = get('BQ29700DSER')                                                 # 85 to 115 mV (-40 to 85 C) after 16 to 24 ms, 400 to 600 mV after 125 to 375 us
        o = lambda a,ms=None:bp.outcome(r,a,ms,rds=10)['answer']
        self.assertEqual([o(4),o(5),o(6)],['holds','may open','opens'])
        self.assertEqual([o(6,10),o(6,20),o(6,30)],['holds','may open','opens'])
        self.assertEqual([o(35,.1),o(35,.3),o(35,1)],['holds','may open','opens'])

    def test_limits_that_are_not_printed_stay_open(self):
        r = get('XB8089D')
        self.assertEqual(bp.trip(r)['holds_A'],None)
        self.assertEqual(bp.outcome(r,1)['answer'],'may open')
        self.assertEqual(bp.trip(r,'discharge_overcurrent_2')['typ_A'],15)
        self.assertIn('discharge overcurrent 2',' '.join(bp.outcome(r,1)['basis']))

    def test_a_level_without_least_value_holds_no_further_than_the_overcurrent_level(self):
        r = get('DW01A(HL)')                                                   # overcurrent 130 mV, no trip within 4.9 ms; short circuit 1.44 V typical, no delay
        o = lambda a,ms=None:bp.outcome(r,a,ms,rds=25)
        self.assertEqual([o(a)['answer'] for a in (2.5,2.7,3.5)],['holds','may open','opens'])
        self.assertEqual([o(a,1)['answer'] for a in (2.5,2.7,30,1000)],['holds','may open','may open','may open'])
        self.assertIn('assumed',' '.join(o(2.5)['basis']))
        self.assertNotIn('assumed',' '.join(o(30,1)['basis']))

    def test_a_very_high_current_never_holds_beyond_the_least_delays(self):
        for r in RECORDS:
            path = {} if partlib.protector_switch(r)=='internal' else dict(rds=25)
            least = min(bp.trip(r,k,**path)['delay_ms'][0] or 0 for k in ('discharge_overcurrent','short_circuit'))
            with self.subTest(r['mpn']):
                for ms in (None,least*1.001+1e-6,1,1000):
                    self.assertNotEqual(bp.outcome(r,1000,ms,**path)['answer'],'holds')

    def test_limits_over_temperature_come_first(self):
        r = get('BQ29700DSER')                                                 # 90 mV at 25 C, 85 mV from -40 to 85 C
        self.assertEqual(bp.trip(r,rds=25)['at'],'-40 to 85 C')
        self.assertEqual([bp.outcome(r,a,rds=25)['answer'] for a in (1.69,1.75)],['holds','may open'])
        self.assertEqual(sum('discharge_overcurrent_over_temp_V' in x['params'] for x in RECORDS),18)

    def test_every_answer_names_its_temperature(self):
        for r in RECORDS:
            path = {} if partlib.protector_switch(r)=='internal' else dict(rds=25)
            with self.subTest(r['mpn']):
                self.assertIn(bp.trip(r,**path)['at'],('25 C','-40 to 85 C'))
                self.assertRegex(' '.join(bp.outcome(r,1,**path)['basis']),r'at (25|-40 to 85) C')

    def test_largest_path(self):
        r = get('DW01A-G')
        path,at = bp.largest_path(r,3)
        self.assertEqual(at,'25 C')
        self.assertAlmostEqual(bp.largest_path(get('BQ29700DSER'),1)[0],85)
        self.assertAlmostEqual(path,40)
        self.assertEqual(bp.outcome(r,3,rds=path/2*.999)['answer'],'holds')

    def test_refusals(self):
        for call in (lambda:bp.trip(get('DW01A-G')),lambda:bp.trip(get('DW01A-G'),'charge_overcurrent',rds=20),lambda:bp.trip(get('DW01A-G'),rds=20,rds_max=10),
                     lambda:bp.trip(get('XB8089D'),rds=20),lambda:bp.trip(get('XB8089D'),'charge_overcurrent'),lambda:bp.largest_path(get('XB8089D'),3),
                     lambda:bp.outcome(get('DW01A-G'),-1,rds=20),lambda:bp.outcome(get('DW01A-G'),30,-3,rds=20)):
            self.assertRaises(ValueError,call)

    def test_command(self):
        status,out,err = run(bp,'DW01A-G','--rds',25,'--amps',1)
        self.assertEqual((status,err),(0,[]))
        self.assertIn('typically opens at 3 A',out)
        self.assertIn('1 A: holds (discharge overcurrent: level at 25 C',out)
        self.assertNotIn('surely',out)
        self.assertIn('assumed to lie above',run(bp,'DW01A(HL)','--rds',25,'--amps',2.6)[1])
        self.assertIn('discharge overcurrent 2, protector at 25 C: holds to not printed, typically opens at 15 A',run(bp,'XB8089D')[1])
        refused(self,bp,'below 0 ms','DW01A-G','--rds',25,'--amps',30,'--ms=-3')
        refused(self,bp,'the switch is inside','XB8089D','--rds',3)
        refused(self,bp,'on-resistance of the external MOSFETs is needed','DW01A-G')


if __name__=='__main__':
    unittest.main()
