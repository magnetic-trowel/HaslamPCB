# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The records of current-sense resistors against their own part numbers and lands, and sense_resistor.py."""
import re
import unittest

import _haslam  # noqa: F401
from haslam.parts import library as partlib
from haslam.parts import sense_resistor
from refusals import refused,run

RECORDS = [partlib.load(p) for p in sorted((partlib.ROOT/'sense_resistor').glob('*.json'))]
get = lambda mpn:next(r for r in RECORDS if r['mpn']==mpn)


def coded(mpn):
    """Milliohm that the part number states: R020 or R0200 in ohm, 5L000 or 27L0 or 5mR in milliohm. The size comes first, so the last code counts."""
    text = re.sub(r'^(WSL[PF]?\d{4}|[A-Z]+\d+-?)','',mpn)
    m = re.findall(r'(\d*L\d+)|(\d+)mR|(0?R\d+)',text)[-1]
    return float(m[0].replace('L','.')) if m[0] else float(m[1]) if m[1] else float(m[2].replace('R','.'))*1e3


class Records(unittest.TestCase):
    def test_resistance_is_that_of_the_part_number(self):
        for r in RECORDS:
            with self.subTest(r['mpn']):
                self.assertAlmostEqual(coded(r['mpn']),r['params']['resistance_mohm']['typ'],6)

    def test_lands_reach_past_the_body(self):
        """The two rows of lands overlap both ends of the part and leave a gap between them."""
        for r in RECORDS:
            pads = r['package'].get('lands_mm')
            if pads:
                long,wide = r['package']['body_mm'][:2]
                if 'long side lies along y' in r['package'].get('note',''):
                    long = wide
                with self.subTest(r['mpn']):
                    self.assertGreater(max(x+w/2 for _,x,_,w,_ in pads),long/2-.01)
                    self.assertLess(max(x+w/2 for _,x,_,w,_ in pads),long)
                    self.assertGreater(min(abs(x)-w/2 for _,x,_,w,_ in pads),0)

    def test_every_part_runs(self):
        for r in RECORDS:
            p = r['params']
            with self.subTest(r['mpn']):
                self.assertEqual(sense_resistor.allowed(r,25),p['pd_W']['max'])
                self.assertEqual(sense_resistor.allowed(r,p['power_at_C']['max']),p['pd_W']['max'])
                if 'power_zero_C' in p and p['power_zero_C']['max']<=p['temperature_max_C']['max']:
                    self.assertAlmostEqual(sense_resistor.allowed(r,p['power_zero_C']['max']),0)


class Use(unittest.TestCase):
    def test_derating_and_error(self):
        r = get('WSL2512R0200FEA')                                              # 1 W to 70 C, nothing at 170 C; 1 %, 75 ppm/C
        self.assertAlmostEqual(sense_resistor.allowed(r,120),.5)
        e = sense_resistor.error(r,125,1,10)
        self.assertEqual(e['tolerance_pct'],(-1,1))
        self.assertAlmostEqual(e['drift_pct'][1],.75)
        self.assertAlmostEqual(e['emf_pct'][1],.15)                             # 30 uV of 20 mV
        lo,hi = sense_resistor.error(get('LTR50UZPFSR020'),-25,1)['drift_pct']  # 0 to 200 ppm/C, 50 K below 25 C
        self.assertAlmostEqual(lo,-1)
        self.assertAlmostEqual(hi,0)

    def test_command(self):
        out = run(sense_resistor,'WSL2512R0200FEA','--i',5,'--t',85,'--didt',100)[1]
        self.assertIn('100 mV, 0.5 W of 0.85 W at 85 C ambient',out)
        self.assertIn('500 mV across 5 nH',out)
        self.assertIn('ABOVE THE LIMIT',run(sense_resistor,'WSL2512R0200FEA','--i',10)[1])
        self.assertIn('terminal',run(sense_resistor,'CSS2H-2512R-L500F','--i',50)[1])

    def test_refusals(self):
        refused(self,sense_resistor,'no inductance','JER12061FR010','--i',1,'--didt',10)
        refused(self,sense_resistor,'no power above 110','PMR18EZPFV1L00','--i',1,'--t',120)
        refused(self,sense_resistor,'a temperature of 180','WSL2512R0200FEA','--i',1,'--t',180)


if __name__=='__main__':
    unittest.main()
