# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The crystal and resonator records against what holds for all quartz, and crystal.py."""
import unittest
from math import pi,sqrt

import _haslam  # noqa: F401
from haslam.parts import crystal
from haslam.parts import library as partlib
from refusals import refused,run

RECORDS = [partlib.load(p) for k in ('crystal','resonator') for p in sorted((partlib.ROOT/k).glob('*.json'))]
QUARTZ = [r for r in RECORDS if r['class']=='crystal']
get = lambda mpn:next(r for r in RECORDS if r['mpn']==mpn)
largest = lambda r,k:max(r['params'][k].get(n,0) for n in ('typ','max'))


class Records(unittest.TestCase):
    def test_a_tuning_fork_is_not_an_at_cut(self):
        """Kilohms and microwatts belong to forks, ohms to AT cuts: a lost factor of the unit shows here."""
        for r in QUARTZ:
            with self.subTest(r['mpn']):
                fork = crystal.omega(r)/2/pi<2e5
                lo,hi = (30e3,120e3) if fork else (10,600)
                self.assertTrue(lo<=r['params']['esr_ohm']['max']<=hi)
                self.assertTrue(largest(r,'drive_level_uW')<=1 if fork else largest(r,'drive_level_uW')>=50)
                self.assertTrue(fork or 'frequency_stability_ppm' in r['params'])
                self.assertTrue(3<=r['params']['load_capacitance_pF']['typ']<=33)

    def test_number_names_the_frequency(self):
        for r in QUARTZ:
            f = crystal.omega(r)/2/pi
            name = r['mpn']
            with self.subTest(name):
                if r['manufacturer']=='Abracon':
                    word = name.split('-')[1]
                    self.assertAlmostEqual(float(word[:-3])*(1e3 if word.endswith('KHZ') else 1e6)/f,1,6)
                elif r['manufacturer']=='ECS Inc.':
                    self.assertAlmostEqual((.327 if '.327' in name else float(name.split('-')[1]))*1e5/f,1,2)

    def test_resistance_falls_with_frequency(self):
        for family in {r['family'] for r in QUARTZ}:
            rows = sorted((crystal.omega(r),-r['params']['esr_ohm']['max']) for r in QUARTZ if r['family']==family)
            with self.subTest(family):
                self.assertEqual(rows,sorted(rows,key=lambda p:p[1]))

    def test_land_pattern_is_symmetric(self):
        for r in QUARTZ:
            lands = r['package'].get('lands_mm')
            if lands and 'Metal can' not in r['package']['name']:
                with self.subTest(r['mpn']):
                    self.assertAlmostEqual(sum(l[1] for l in lands),0)
                    self.assertAlmostEqual(sum(l[2] for l in lands),0)
                    if len(lands)==4 and 'GND' in r['package']['pins'].values():
                        a,b = (next(l for l in lands if str(l[0])==n) for n,f in r['package']['pins'].items() if f.startswith('XTAL'))
                        self.assertEqual((a[1],a[2]),(-b[1],-b[2]))          # the crystal lies on the diagonal


class Use(unittest.TestCase):
    def test_numbers(self):
        r = get('CM7V-T1A-32.768KHZ-12.5PF-20PPM-TA-QC')
        self.assertAlmostEqual(crystal.capacitors(r,1.5),22)
        w = 2*pi*32768
        self.assertAlmostEqual(crystal.gm_critical(r,12.5),4*70e3*(w*13.7e-12)**2*1e3)
        self.assertAlmostEqual(crystal.pulling(r,12.5),0)
        self.assertAlmostEqual(crystal.pulling(r,9),3.7e-3/2*(1/10.2-1/13.7)*1e6)
        self.assertAlmostEqual(crystal.amplitude_max(r,12.5),sqrt(2*1e-6/70e3)/(w*13.7e-12))
        self.assertIn('TOO SMALL',run(crystal,r['mpn'],'--gm',.001)[1])
        self.assertNotIn('TOO SMALL',run(crystal,r['mpn'],'--gm',.02)[1])

    def test_without_c0_only_bounds(self):
        r = get('NX3225SA-12.000MHz-STD-CSR-6')
        self.assertNotIn('shunt_capacitance_pF',r['params'])
        for f in crystal.gm_critical,crystal.amplitude_max:
            with self.assertRaisesRegex(ValueError,'no shunt_capacitance_pF'):
                f(r,8)
        out = run(crystal,r['mpn'],'--c',10,'--gm',1)[1]
        for says in ('transconductance above','NOT DECIDED without C0','less than'):
            self.assertIn(says,out)
        self.assertIn('TOO SMALL',run(crystal,r['mpn'],'--c',10,'--gm',.01)[1])
        self.assertIn('NOT DECIDED',run(crystal,'CSTNE16M0V530000R0','--gm',50)[1])

    def test_refusals(self):
        refused(self,crystal,'a capacitance of -5 pF is refused','ABM8-8.000MHZ-B2-T','--c',-5)
        refused(self,crystal,'a transconductance of -1 mA/V is refused','ABM8-8.000MHZ-B2-T','--gm',-1)
        refused(self,crystal,'a stray capacitance of -1 pF is refused','ABM8-8.000MHZ-B2-T','--stray',-1)
        refused(self,crystal,'no such record','NONE')
        refused(self,crystal,'leaves nothing','ABM8-8.000MHZ-B2-T','--stray',20)


if __name__=='__main__':
    unittest.main()
