# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The charger records against their own tables, and charger.py."""
import re
import unittest

import _haslam  # noqa: F401
from haslam.parts import charger
from haslam.parts import library as partlib

EVERY = [partlib.load(p) for p in sorted((partlib.ROOT/'charger').glob('*.json'))]
RECORDS = [r for r in EVERY if 'clock_kHz' not in r['params']]      # the linear ones; the others hold a switching converter
get = lambda mpn:next(r for r in RECORDS if r['mpn']==mpn)


class Records(unittest.TestCase):
    def test_programmed_current_meets_the_table_rows(self):
        # rows named icharge_<R>_A, the R in E-notation 2k, 1k66, 375R
        n = 0
        for r in RECORDS:
            for k,p in r['params'].items():
                m = re.fullmatch(r'icharge_(\d+)([kR])(\d*)_A',k)
                if m:
                    kohm = float(f'{m[1]}.{m[3] or 0}')*(1 if m[2]=='k' else 1e-3)
                    i = charger.programmed_A(r,kohm)
                    self.assertTrue(p.get('min',p['typ'])*.999<=i<=p.get('max',p['typ'])*1.001,f"{r['mpn']} {k}: {i:.3f} A")
                    n += 1
        self.assertGreater(n,40)

    def test_order_of_thresholds(self):
        for r in RECORDS:
            t = lambda k:charger.typ(r,k) or max([v for x,v in r['params'].get(k,{}).items() if x in ('min','typ','max')],default=0)       # some print only limits
            gaps = {g['key'] for g in r['gaps']}                               # a part that does not end the charge itself has no such threshold
            for k in ('recharge_drop_V','uvlo_rising_V','iterm_ratio'):
                self.assertTrue(k in r['params'] or k in gaps,r['mpn'])
            if t('vreg_V'):                                  # a divider sets it in the others
                self.assertLess(t('vprecharge_V') or 0,t('vreg_V')-(t('recharge_drop_V') or 0),r['mpn'])
            self.assertLess(t('uvlo_rising_V') or 0,r['params']['vin_V']['max'],r['mpn'])
            self.assertLess(t('iterm_ratio') or 0,.3,r['mpn'])


class Use(unittest.TestCase):
    def test_phases(self):
        r = get('MCP73831T-2ACI/OT')
        o = lambda v,**k:charger.operate(r,v,5.,theta=60,**k)
        self.assertEqual(o(2.5)['phase'],'precharge')
        self.assertAlmostEqual(o(2.5)['current_A'],.02,3)
        self.assertAlmostEqual(o(3.7)['current_A'],.2,3)
        self.assertEqual(o(4.19,esr=.1)['phase'],'constant voltage')
        self.assertAlmostEqual(o(4.19,esr=.1)['current_A'],.1,3)
        self.assertEqual(o(4.199,esr=.1)['phase'],'terminated')
        self.assertEqual(o(4.2)['current_A'],0)

    def test_a_part_without_termination_keeps_charging(self):
        o = charger.operate(get('MCP73812T-420I/OT'),4.199,2.,theta=60,esr=.1)
        self.assertEqual(o['phase'],'constant voltage')
        self.assertGreater(o['current_A'],0)

    def test_no_precharge_option_starts_fast(self):
        r = get('MCP73831T-2DCI/OT')
        self.assertEqual(charger.operate(r,2.5,5.,theta=60)['phase'],'fast')

    def test_dropout(self):
        r = get('BQ24040DSQR')
        o = charger.operate(r,4.15,.54,vin=4.475,ta=0,theta=20)
        self.assertEqual(o['limit'],'dropout')
        self.assertAlmostEqual(o['current_A'],.5,2)     # the condition of the dropout row

    def test_thermal_regulation_holds_the_junction(self):
        o = charger.operate(get('TP4056-42-ESOP8'),3.2,1.1,vin=5.,ta=50,theta=125)
        self.assertEqual(o['limit'],'thermal')
        self.assertAlmostEqual(o['tj_C'],145,1)
        self.assertAlmostEqual(o['current_A'],(145-50)/125/1.8,2)

    def test_gradual_foldback_is_consistent(self):
        r = get('MCP73831T-2ACI/OT')
        o = charger.operate(r,3.,2.,vin=5.,ta=40)
        self.assertEqual(o['limit'],'thermal')
        self.assertAlmostEqual(o['current_A'],o['programmed_A']*charger.foldback(r,o['tj_C']),3)

    def test_whole_charge(self):
        cell = [(0,3.0),(.1,3.5),(.5,3.75),(.9,4.05),(1,4.2)]
        out = charger.charge(get('BQ21040DBVR'),cell,1000,1.08,theta=60,esr=.15)
        hours,soc,v,i,phase,_ = out[-1]
        self.assertEqual(phase,'terminated')
        self.assertGreater(soc,.9)
        self.assertTrue(1.8<hours<3.5,hours)
        self.assertLessEqual(max(x[2] for x in out),4.2+1e-9)

    def test_refuses_what_the_record_does_not_cover(self):
        for call in (lambda:charger.programmed_A(get('TP4057-42-SOT26-R'),1.),lambda:charger.programmed_A(get('BQ21040DBVR'),.3),
                     lambda:charger.operate(get('TP4056'),3.7,2.4),lambda:charger.operate(get('MCP73831T-2ACI/OT'),3.7,5.,vin=9.)):
            self.assertRaises(ValueError,call)
        for r in EVERY:
            if 'clock_kHz' in r['params']:
                with self.assertRaisesRegex(ValueError,'switching charger'):
                    charger.operate(r,3.7,1.)


if __name__=='__main__':
    unittest.main()
