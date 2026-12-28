# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The photodiode and phototransistor records against what holds for all silicon, and photo.py."""
import unittest
from math import log,pi

import _haslam  # noqa: F401
from haslam.parts import library as partlib
from haslam.parts import photo
from partgen_photo import repeats
from refusals import refused,run

RECORDS = [partlib.load(p) for k in partlib.PHOTO_PINS for p in sorted((partlib.ROOT/k).glob('*.json'))]
DIODES = [r for r in RECORDS if r['class']=='photodiode']
get = lambda mpn:next(r for r in RECORDS if r['mpn']==mpn)


class Records(unittest.TestCase):
    def test_quantum_yield_stays_below_one(self):
        """Current per light on the whole case is less than on the chip, and that is at most q.lambda/hc: a lost factor of the unit shows here."""
        for r in DIODES:
            if 'photocurrent_uA' in r['params'] and 'photocurrent_at_nm' in r['params']:
                with self.subTest(r['mpn']):
                    a,b = sorted(r['package']['body_mm'][:2])
                    light = photo.nominal(r['params']['photocurrent_at_mW_cm2'])*a*b*1e-2                # mW on the case
                    self.assertTrue(.005<photo.nominal(r['params']['photocurrent_uA'])*1e-3/light<photo.nominal(r['params']['photocurrent_at_nm'])/1240)

    def test_table_and_figure_agree(self):
        for r in RECORDS:
            curves,peak = r.get('curves',{}),r['params']['wavelength_peak_nm']['typ']
            with self.subTest(r['mpn']):
                if 'sensitivity_vs_wavelength' in curves:
                    p = curves['sensitivity_vs_wavelength']['points']
                    self.assertAlmostEqual(max(y for _,y in p),1,1)
                    self.assertGreater(partlib.interpolate(r,'sensitivity_vs_wavelength',peak),.97)
                if 'cj_vs_vr' in curves:
                    p = curves['cj_vs_vr']['points']
                    self.assertTrue(all(a[1]>=b[1] for a,b in zip(p,p[1:])))
                    self.assertTrue(.8<p[0][1]/r['params']['cj_pF']['typ']<1.05)
                if 'dark_current_vs_temperature' in curves:
                    p = curves['dark_current_vs_temperature']['points']
                    self.assertTrue(all(5<(b[0]-a[0])*log(2)/log(b[1]/a[1])<13 for a,b in zip(p,p[1:])))         # doubles every 5 to 13 K
                    self.assertLess(photo.dark_current(r,26)['typ'],r['params']['dark_current_nA']['max'])

    def test_repeated_figures_are_marked(self):
        found = repeats(RECORDS)
        for r in RECORDS:
            for k,c in r.get('curves',{}).items():
                self.assertEqual(c.get('same_as'),found.get((r['mpn'],k)),(r['mpn'],k))


class Use(unittest.TestCase):
    def test_light(self):
        r = get('BPW34')
        self.assertEqual(photo.light_current(r,irradiance=.5),{'min':20.,'typ':25.})
        self.assertAlmostEqual(photo.light_current(r,lux=200)['typ'],15)
        self.assertEqual(photo.sensitivity(r,950),1)
        self.assertGreater(photo.sensitivity(r,900),1.01)
        self.assertLess(photo.sensitivity(r,500),.5)

    def test_load(self):
        out = run(photo,'BPW34','--irradiance',1,'--supply',5,'--load',1e4)[1]
        c = photo.capacitance(get('BPW34'),4.5)
        self.assertIn('typ 0.5 V of 5 V',out)
        self.assertIn(f'{1/(2*pi*1e4*c*1e-12)/1e3:.3g} kHz',out)
        self.assertNotIn('SATURATED',out)
        self.assertIn('SATURATED at typ',run(photo,'BPW34','--irradiance',1,'--supply',5,'--load',1.1e5)[1])
        self.assertIn('SATURATED at max',run(photo,'TEMT6000X01','--lux',300,'--supply',3.3,'--load',2e4)[1])
        self.assertIn('not given',run(photo,'PT19-21C/L41/TR8','--irradiance',1,'--supply',5,'--load',1e3)[1])

    def test_power_is_compared_with_its_rating(self):
        self.assertIn('89.1 mW are ABOVE THE RATING of 75 mW',run(photo,'PT12-21B/TR8','--irradiance',10,'--supply',30,'--load',100)[1])
        self.assertNotIn('ABOVE',run(photo,'PT12-21B/TR8','--irradiance',10,'--supply',5,'--load',100)[1])
        self.assertAlmostEqual(photo.dissipation([.001,.1],10,1000),.025)                      # the worst current lies between the two
        self.assertAlmostEqual(photo.dissipation([.001,.002],10,1000),.016)

    def test_capacitance_beyond_the_figure_is_not_too_small(self):
        r = get('BPW34')
        self.assertEqual(photo.capacitance(r,0),70)
        self.assertEqual(photo.capacitance(r,60),r['curves']['cj_vs_vr']['points'][-1][1])

    def test_refusals(self):
        refused(self,photo,'a supply of 9 V is refused','TEMT6000X01','--lux',300,'--supply',9,'--load',1000)
        refused(self,photo,'gives no photocurrent_uA','SFH2440','--irradiance',1)
        refused(self,photo,'gives no photocurrent_at_nm','PT11-21C/L41/TR8','--irradiance',1,'--nm',850)
        refused(self,photo,'negative light','BPW34','--lux',-4)
        refused(self,photo,'one of illuminance and irradiance','BPW34')
        refused(self,photo,'belong together','BPW34','--lux',4,'--load',4)
        refused(self,photo,'an ambient temperature of 120 C is refused','BPW34','--lux',4,'--t',120)
        refused(self,photo,'no such record','NONE','--lux',4)


if __name__=='__main__':
    unittest.main()
