# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The records of NTC thermistors against their own B values, and ntc.py and inrush_limiter.py."""
import math
import unittest

import _haslam  # noqa: F401
from haslam.parts import inrush_limiter,ntc
from haslam.parts import library as partlib
from refusals import refused,run

load = lambda kind:[partlib.load(p) for p in sorted((partlib.ROOT/kind).glob('*.json'))]
SENSORS,LIMITERS = load('ntc'),load('inrush_limiter')
get = lambda mpn:next(r for r in SENSORS+LIMITERS if r['mpn']==mpn)


class Records(unittest.TestCase):
    def test_the_table_agrees_with_the_b_values(self):
        """The table and the B values are printed apart: a wrong column would show here."""
        count = 0
        for r in SENSORS:
            for k,t in (('b25_50_K',50),('b25_85_K',85)):
                if ntc.table(r) and k in r['params']:
                    b = math.log(ntc.resistance(r,25)/ntc.resistance(r,t))/(ntc.inverse(25)-ntc.inverse(t))
                    with self.subTest(r['mpn'],b=k):
                        self.assertLess(abs(b/r['params'][k]['typ']-1),.006)
                    count += 1
        self.assertGreater(count,18)

    def test_b_rises_with_the_span(self):
        for r in SENSORS:
            p = r['params']
            if 'b25_50_K' in p and 'b25_85_K' in p:
                with self.subTest(r['mpn']):
                    self.assertTrue(1<p['b25_85_K']['typ']/p['b25_50_K']['typ']<1.03)

    def test_a_limiter_stays_below_its_highest_temperature(self):
        """Loss at the largest current over the dissipation constant: the disc ends hot, but the three numbers must belong together."""
        for r in LIMITERS:
            p = r['params']
            d = p['dissipation_mW_K']
            rise = p['imax_A']['max']**2*p['r_hot_ohm']['typ']*1e3/d.get('typ',d.get('min'))
            with self.subTest(r['mpn']):
                self.assertTrue(80<rise<260,rise)

    def test_capacitance_falls_with_voltage(self):
        for r in LIMITERS:
            c = r.get('curves',{}).get('cload_vs_voltage')
            if c:
                with self.subTest(r['mpn']):
                    self.assertEqual([p['max'] for p in [r['params']['cload_max_uF']]],[y for x,y in c['points'] if x==r['params']['cload_at_V']['typ']])
                    self.assertEqual([y for _,y in c['points']],sorted((y for _,y in c['points']),reverse=True))


class Use(unittest.TestCase):
    def test_there_and_back(self):
        for r in SENSORS:
            for t in (-31.5,0,25,63,118):
                with self.subTest(r['mpn'],t=t):
                    self.assertAlmostEqual(ntc.temperature(r,ntc.resistance(r,t)),t,places=6)

    def test_between_two_rows(self):
        """The sheet of this part has a row for every degree, the record one for five."""
        self.assertLess(abs(ntc.resistance(get('KNTC0805/10KF3950'),53)/3203-1),2e-3)

    def test_spread(self):
        r = get('NCP18XH103F03RB')
        lo,hi = ntc.spread_K(r,25)
        self.assertAlmostEqual(hi,.01/abs(ntc.slope(r,25)),delta=.003)
        self.assertTrue(-1.3<ntc.spread_K(r,85)[0]<lo<0)

    def test_sensing_command(self):
        out = run(ntc,'NCP18XH103F03RB','--t',25,'--v',3.3,'--pull',10000)[1]
        self.assertIn('10000 ohm at 25 C',out)
        self.assertIn('from the table',out)
        self.assertIn('1.65 V, 165 uA, 0.272 mW, warms itself by 0.27 K',out)
        self.assertIn('from b25_85_K = 3435 K',run(ntc,'NTCG103JF103FT1S','--t',60)[1])
        refused(self,ntc,'150','NCP18XH103F03RB','--t',150)
        refused(self,ntc,'outside the table','NCP18XH103F03RB','--ohm',100)
        refused(self,ntc,'--pull','NCP18XH103F03RB','--t',25,'--v',3)

    def test_inrush_command(self):
        out = run(inrush_limiter,'B57236S0100M000','--v',230,'--uf',220,'--i',2)[1]
        self.assertIn('32.5 A at switch-on, 40.7 A',out)
        self.assertIn('220 uF of 300 uF at 230 V',out)
        self.assertIn('at most 2.21 W',out)
        out = run(inrush_limiter,'CL-60','--v',120,'--uf',6000,'--i',2.5)[1]
        self.assertIn('of 5000 uF at 120 V ABOVE THE LIMIT',out)
        self.assertIn('\n2.75 W',out)
        self.assertAlmostEqual(inrush_limiter.allowed(get('CL-60'),65)[0]/5,(1.1425-.0057*65)**.5,3)
        self.assertIn('ABOVE THE LIMIT',run(inrush_limiter,'CL-60','--v',230,'--i',4.8,'--ta',65)[1])
        self.assertIn('2 A of 3.5 A',run(inrush_limiter,'B57236S0100M000','--v',230,'--i',2,'--ta',60)[1])
        refused(self,inrush_limiter,'no derating for 80 C','B57236S0100M000','--v',230,'--i',2,'--ta',80)
        refused(self,inrush_limiter,'up to 230 V','B57236S0100M000','--v',265,'--uf',100)
        refused(self,inrush_limiter,'no largest capacitance','MF0908002M4BP0CST0','--v',230,'--uf',100)


if __name__=='__main__':
    unittest.main()
