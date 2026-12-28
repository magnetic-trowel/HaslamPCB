# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The LED records against their own tables, and led.py."""
import copy
import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import _haslam  # noqa: F401
from haslam.parts import led
from haslam.parts import library as partlib
import partgen_led
from refusals import refused,run

RECORDS = [partlib.load(p) for p in sorted((partlib.ROOT/'led').glob('*.json'))]
CHIPS = [(r,c) for r in RECORDS for c in r['chips']]
get = lambda mpn:next(r for r in RECORDS if r['mpn']==mpn)
# forward voltage of one junction near its rated current: far outside, a figure of another colour or a wrong axis was read
VOLTS = {'infrared':(1.,2.2),'red':(1.5,2.8),'orange':(1.5,2.8),'amber':(1.5,3.6),'yellow':(1.5,2.8),'yellow_green':(1.7,2.8)}


class Records(unittest.TestCase):
    def test_curves_agree_with_the_table(self):
        count = 0
        for r,c in CHIPS:
            table,at = led.fact(r,'params','vf_V',c),led.fact(r,'params','vf_at_mA',c)
            lit = led.fact(r,'curves','vf_vs_if',c)
            if not (table and at and lit):
                continue
            with self.subTest(r['mpn'],colour=c):
                i = led.nominal(at)*1e-3
                if lit['points'][0][0]<=i<=lit['points'][-1][0]:
                    v = led.forward(r,i,25,c)[0]
                    if 'typ' in table:
                        self.assertLess(abs(v/table['typ']-1),.1,v)
                    self.assertTrue(table.get('min',0)-.05<=v<=table.get('max',99)+.05,v)
                    count += 1
        self.assertGreater(count,20)

    def test_voltage_belongs_to_the_colour(self):
        for r,c in CHIPS:
            table = led.fact(r,'params','vf_V',c)
            if table:
                lo,hi = VOLTS.get(c.rstrip('_123456789'),(1.7 if c=='green' else 2.2,4.5))                   # green is made of two materials
                with self.subTest(r['mpn'],colour=c):
                    self.assertTrue(lo<=led.nominal(table)<=hi,table)

    def test_derating_starts_at_the_rating(self):
        for r,c in CHIPS:
            curve,rated = led.fact(r,'curves','if_max_vs_temperature',c),led.fact(r,'params','if_max_mA',c)
            if curve and rated:
                with self.subTest(r['mpn'],colour=c):
                    self.assertLess(abs(curve['points'][0][1]/led.nominal(rated)-1),.05)
                    for (_,a),(_,b) in zip(curve['points'],curve['points'][1:]):
                        self.assertTrue(0<=b<=a+.005*led.nominal(rated),(a,b))

    def test_repeated_curves_name_one_record(self):
        found = partgen_led.repeats({r['mpn']:r for r in RECORDS})
        self.assertGreater(len(found),15)
        for r in RECORDS:
            for k,c in r.get('curves',{}).items():
                self.assertEqual(c.get('same_as'),found.get((r['mpn'],k)),(r['mpn'],k))

    def test_straight_and_logarithmic_readings_agree(self):
        """Between two stored points a reader may take the current or its logarithm: both within 1.5 % of the voltage span, or
        within the reading error of a figure that is wide against it (0.35 % of 5 V)."""
        for r,c in CHIPS:
            curve = led.fact(r,'curves','vf_vs_if',c)
            if curve:
                p = curve['points']
                span = p[-1][1]-p[0][1]
                with self.subTest(r['mpn'],colour=c):
                    for (a,u),(b,v) in zip(p,p[1:]):
                        i = (a*b)**.5
                        lin,log = u+(v-u)*(i-a)/(b-a),(u+v)/2
                        self.assertLess(abs(lin-log),max(.03*span,.035))


class Use(unittest.TestCase):
    def test_resistor(self):
        r = get('APT1608SGC')
        i = led.limited(r,5,150)
        self.assertAlmostEqual(led.forward(r,i)[0]+150*i,5,6)
        self.assertTrue(.015<i<.022)
        self.assertGreater(led.limited(r,5,150,60),i)                          # less voltage when warm
        self.assertGreater(led.resistance(r,.002),led.resistance(r,.02))
        self.assertIn('mA allowed at 60 C',run(led,'APT1608SGC','--v',5,'--r',150,'--t',60)[1])
        self.assertIn('ABOVE THE RATING',run(led,'APT1608SGC','--ma',20,'--t',80)[1])

    def test_refusals(self):
        refused(self,led,'outside its curve','APT1608SGC','--ma',60)
        refused(self,led,'drives less than','APT1608SGC','--v',1.5,'--r',100)
        refused(self,led,'either --ma','APT1608SGC','--v',5)
        refused(self,led,'an ambient temperature of 90 C is refused','APT1608SGC','--ma',5,'--t',90)
        refused(self,led,'name one of its colours','APTF1616SURKCGKSYKC','--ma',5)
        refused(self,led,'name one of its colours','APTF1616SURKCGKSYKC','--ma',5,'--colour','blue')

        refused(self,led,'an ambient temperature of -60 C is refused','APT1608SGC','--ma',5,'--t',-60)
        refused(self,led,'a resistance of -10 ohm is refused','APT1608SGC','--v',5,'--r',-10)

    def test_every_chip_is_allowed_its_drawn_current_at_the_rated_heat(self):
        for r,c in CHIPS:
            if led.fact(r,'curves','if_max_vs_temperature',c) and 'temperature_max_C' in r['params']:
                hot = r['params']['temperature_max_C']['max']
                if r['mpn'] in ('VLMS1500-GS08','VLMO1500-GS08','VLMY1500-GS08','VLMG1500-GS08'):  # rated to 85 C, and their sheet draws the line to 80 C only
                    self.assertIsNone(led.allowed(r,hot,c))
                    hot = 80
                with self.subTest(r['mpn'],colour=c):
                    self.assertGreater(led.allowed(r,hot,c),1)
        self.assertAlmostEqual(led.allowed(get('APT1608SGC'),85),5,0)

    def test_beyond_the_record_nothing_is_said(self):
        r = copy.deepcopy(get('APT1608SGC'))
        self.assertIsNone(led.allowed(r,86))
        del r['params']['if_max_mA']
        self.assertAlmostEqual(led.allowed(r,25),25,0)
        del r['curves']['if_max_vs_temperature']
        self.assertIsNone(led.allowed(r,25))
        with mock.patch.object(partlib,'load',return_value=r):
            self.assertIn('is not given in the record',run(led,'APT1608SGC','--ma',5)[1])

    def test_a_rating_at_25_C_is_not_one_for_a_warmer_place(self):
        count = 0
        for r,c in CHIPS:
            rated = led.fact(r,'params','if_max_mA',c)
            if rated and led.fact(r,'curves','if_max_vs_temperature',c) is None:
                with self.subTest(r['mpn'],colour=c):
                    self.assertEqual(led.allowed(r,25,c),led.nominal(rated))
                    self.assertIsNone(led.allowed(r,85,c))
                count += 1
        self.assertGreater(count,80)
        out = run(led,'SML-D12U8W','--ma',5,'--t',60)[1]
        self.assertIn('the rating of 20 mA is for 25 C, and the record holds no derating line',out)
        self.assertNotIn('mA allowed',out)
        self.assertNotIn('ABOVE',out)
        self.assertIn('20 mA allowed at 25 C',run(led,'SML-D12U8W','--ma',5)[1])
        r = copy.deepcopy(get('SML-D12U8W'))
        r['params']['if_max_mA']['max'] = 4.
        with mock.patch.object(partlib,'load',return_value=r):
            self.assertIn('ABOVE THE RATING',run(led,'SML-D12U8W','--ma',5,'--t',60)[1])

    def test_a_printed_slope_is_the_derating_line(self):
        for mpn,colour,hot,mA in (('LTST-C230KSKT',None,85,6),('LTST-C230CKT',None,85,12),('LTST-C190GKT',None,85,9),('LTST-C19HE1WT','blue',80,6.25),
                                  ('LTST-C150KSKT',None,85,6),('LTST-C19HE1WT','red',80,5.6)):               # the last two: the figure lies below the table, and is kept
            r = get(mpn)
            with self.subTest(mpn,colour=colour):
                self.assertAlmostEqual(led.allowed(r,hot,colour),mA)
                self.assertEqual(led.allowed(r,25,colour),led.nominal(led.fact(r,'params','if_max_mA',colour)))
                self.assertIsNone(led.allowed(r,hot+1,colour))
        self.assertEqual(led.allowed(get('LTST-C230CKT'),50),40)
        self.assertEqual(sum(any(k.endswith('if_max_vs_temperature') for a in r.get('ambiguities',[]) for k in a['keys']) for r in RECORDS),10)

    def test_the_condition_of_the_derating_line_is_printed(self):
        self.assertRegex(run(led,'XPEBAM-L1-0000-00A01','--ma',350,'--t',85)[1],r'mA allowed at 85 C \(.*junction to ambient 25 K/W\)')

    def test_power_is_compared_with_its_rating(self):
        r = copy.deepcopy(get('APT1608SGC'))
        self.assertNotIn('mW are ABOVE',run(led,'APT1608SGC','--ma',20)[1])
        r['params']['pd_W']['max'] = .03
        with mock.patch.object(partlib,'load',return_value=r):
            self.assertIn('mW are ABOVE THE RATING of 30 mW',run(led,'APT1608SGC','--ma',20)[1])

    def test_fit(self):
        for r,c in CHIPS:
            if led.fact(r,'curves','vf_vs_if',c):
                with self.subTest(r['mpn'],colour=c):
                    start,n,rs,error = led.fit(led.curve(r,c))
                    self.assertTrue(start>0 and n>0 and rs>=0)
                    self.assertLess(error,.08*led.curve(r,c)[-1][1])

    @unittest.skipUnless(os.environ.get('NGSPICE'),'NGSPICE names no ngspice')
    def test_spice(self):
        for mpn in ('APT1608SGC','WP7113QBC/D'):
            r = get(mpn)
            text = led.spice(r)
            name = text.split('.subckt ')[1].split()[0]
            for t in (25,60):
                with tempfile.TemporaryDirectory() as d:
                    f = Path(d)/'a.cir'
                    f.write_text(f'* test\n{text}\nI1 0 a 10m\nX1 a 0 {name}\n.temp {t}\n.control\nop\nprint v(a)\n.endc\n.end\n')
                    out = subprocess.run([os.environ['NGSPICE'],'-b',str(f)],capture_output=True,text=True).stdout
                v = float(next(l for l in out.splitlines() if l.startswith('v(a)')).split('=')[1])
                self.assertLess(abs(v-led.forward(r,.01,t)[0]),led.fit(led.curve(r,None or next(iter(r['chips']))))[3]+.005)


if __name__=='__main__':
    unittest.main()
