# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Regression coverage for the part families, operating modes and host boundary."""
from unittest import TestCase,skipUnless
from pathlib import Path
import os
import numpy as np
from cell18b import from_current,pulse as buck
from provider18 import read,MODEL,example
from bank18b import reference,windings,tuning
from flyback18 import point,windings as synthetic
from host18b import blocks,geometry


class Bank(TestCase):
    def test_no_empty_slabs(self):
        h = dict(seam=[[40,10],[42,25],[39,60]],ports={},keepouts=[[[17,11],[24,11],[19,18]]])
        boxes = np.array(list(blocks(h,4)))
        self.assertTrue(np.isfinite(boxes).all())
        self.assertGreater(len(boxes),48)
        from route15c import expand
        tracks = expand(np.array([[120,150,200,150,0,1,.2]]),boxes,2.2)
        self.assertEqual(tracks[0][-1],2.2)
        with self.assertRaises(ValueError):
            geometry(dict(h,seam=[[40,10],[40,55],[36,40],[51,60]]),4)

    def test_profiles(self):
        doc = read(Path(__file__).with_name('cell18b.json'))
        r = from_current(doc)
        self.assertAlmostEqual(sum(x['fraction']*x['power_W'] for x in r['profile']),.0185525)
        for key,val in [('isolated',True),('vin_V',[4,2]),('loads',doc['loads'][:-1])]:
            with self.assertRaises(ValueError):
                from_current(dict(doc,**{key:val}))

    def test_two_buck_modes(self):
        for v,i,mode in [(2.,.05,'PWM'),(4.3,.005,'PFM')]:
            a = buck(v,1.81,i,.35,.295)
            self.assertEqual(a['mode'],mode)
            self.assertAlmostEqual(a['ah']+a['al'],i)
            self.assertAlmostEqual(v*a['ah']-1.81*i,.35*a['bh']+.295*a['bl'])
        with self.assertRaises(ValueError):
            buck(1.82,1.81,.05,.35,.295)

    def test_peak_recomputed_after_port_shift(self):
        m = reference(read(MODEL),'LT1615')
        w = next(windings(m))
        d = dict(winding=w,clock_Hz=1e6,clamp_V=4.)
        r = np.eye(5)*.01
        r[0,3] = r[3,0] = -.008
        x = point(m,d,2.,1.81,.0905,R=r)
        self.assertGreater(x['peak_A'],.37)
        self.assertEqual(x['mode'],'skip')

    def test_modes(self):
        m = read(MODEL)
        w = dict(next(synthetic(m)),ratio=1.,L_H=12e-6,leak_H=.25e-6,flux_T_A=.04)
        d = dict(winding=w,clock_Hz=350000.,clamp_V=22.,fixed_pwm=True)
        for p in (.25,1.,2.,8.):
            x = point(m,d,18.,5.,p)
            self.assertAlmostEqual(x['energy_error_W'],0.,places=6)
            if p>=2:
                self.assertGreater(x['valley_A'],0)
                self.assertAlmostEqual(x['reset_s'],0.)
        m = reference(m,'LT8302')
        d = dict(winding=next(windings(m)),clock_Hz=380000.,clamp_V=16.)
        self.assertEqual(point(m,d,18.,5.,5.)['mode'],'BCM')
        with self.assertRaises(ValueError):
            point(m,dict(d,fixed_pwm=True),18.,5.,5.)

    def test_compensation(self):
        m = reference(read(MODEL),'LT8302')
        j = dict(model=m,request=example())
        d = dict(winding=next(windings(m)),clock_Hz=380000.,clamp_V=16.)
        a,b = [tuning(j,dict(d,cap=dict(output_uF=c))) for c in (100,400)]
        self.assertLess(b['pole_real_max'],0)
        self.assertLess(b['excursion_V'],a['excursion_V'])

    @skipUnless(os.environ.get('NGSPICE'),'ngspice not configured')
    def test_averaged_servo(self):
        from servo18b import verify
        x = verify(5.,.02,1.,400e-6,1.4,14.,900.,18000.)
        self.assertGreater(x['margin_deg'],0)
        self.assertLess(x['ac_relative'],1e-5)
        self.assertLess(x['step_error_V'],.0001)
