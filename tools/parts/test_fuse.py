# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The records of fuses against their own curves, and fuse.py and resettable_fuse.py."""
import unittest

import _haslam  # noqa: F401
from haslam.parts import fuse,resettable_fuse
from haslam.parts import library as partlib
from refusals import refused,run

load = lambda kind:[partlib.load(p) for p in sorted((partlib.ROOT/kind).glob('*.json'))]
FUSES,PTCS = load('fuse'),load('resettable_fuse')
get = lambda mpn:next(r for r in FUSES+PTCS if r['mpn']==mpn)


class Records(unittest.TestCase):
    def test_the_fast_end_of_the_curve_is_the_melting_integral(self):
        """Figure and table of a sheet are read separately: a curve of the next rating would differ by its I2t, often twofold."""
        count = 0
        for r in FUSES:
            points = r.get('curves',{}).get('time_vs_current',{}).get('points')
            if points and 'i2t_A2s' in r['params']:
                i,t = points[-1]
                with self.subTest(r['mpn']):
                    self.assertLess(t,.011)
                    self.assertTrue(.6<i*i*t/r['params']['i2t_A2s']['typ']<1.6)
                count += 1
        self.assertGreater(count,15)

    def test_a_hot_fuse_has_more_resistance(self):
        for r in FUSES:
            if 'drop_mV' in r['params']:
                cold,hot = fuse.drop(r,1)
                with self.subTest(r['mpn']):
                    self.assertTrue(1<hot/cold<1.8)

    def test_typical_trip_is_within_the_limit(self):
        for r in PTCS:
            p,c = r['params'],r.get('curves',{})
            if 'time_vs_current' in c:
                with self.subTest(r['mpn']):
                    self.assertLessEqual(partlib.interpolate(r,'time_vs_current',p['trip_at_A']['typ'],logx=True,logy=True),p['trip_s']['max'])

    def test_hold_current_falls_from_that_of_the_table(self):
        for r in PTCS:
            points = r.get('curves',{}).get('ihold_vs_temperature',{}).get('points')
            if points:
                with self.subTest(r['mpn']):
                    self.assertIn(r['params']['ihold_A']['typ'],[i for t,i in points if t in (20,23,25)])
                    self.assertEqual(points,sorted(points,key=lambda p:-p[1]))


class Use(unittest.TestCase):
    def test_fuse(self):
        out = run(fuse,'0466002.NRHF','--i',1,'--pulse',20,'--us',100)[1]
        self.assertIn('50% of the rated 2 A',out)
        self.assertIn('31 mV, 31 mW cold; 39.4 mV, 39.4 mW as hot',out)
        self.assertIn('0.04 A2s, 17% of',out)
        self.assertIn('OPENS',run(fuse,'0466002.NRHF','--i',3,'--pulse',100,'--us',100)[1])
        refused(self,fuse,'no melting integral','ERBRD1R00X','--i',.5,'--pulse',5,'--us',10)
        refused(self,fuse,'--us above 0','ERBRD1R00X','--i',.5,'--pulse',5)

    def test_resettable_fuse(self):
        out = run(resettable_fuse,'MF-MSMF050-2','--i',.4,'--t',60,'--v',5)[1]
        self.assertIn('holds 0.37 A at 60 C, 108% used MAY TRIP',out)
        self.assertIn('drop 60 mV (24 mW) to 400 mV (160 mW)',out)
        self.assertIn('tripped at 5 V: 160 mA',out)
        refused(self,resettable_fuse,'outside 0 to the rated 15 V','MF-MSMF050-2','--i',.4,'--v',24)
        refused(self,resettable_fuse,'no hold current against temperature','RL250-120','--i',.1,'--t',60)


if __name__=='__main__':
    unittest.main()
