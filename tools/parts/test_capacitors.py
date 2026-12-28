# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The inductance of every capacitor record with an impedance and an ESR curve is the one these curves give (capesl.py); the impedance
curves of partgen_murata.py keep the dip."""
import re
from unittest import TestCase

import numpy as np
import _haslam  # noqa: F401
import capesl
import equalcurves
import partgen_murata
import partgen_samsung
from haslam.parts import library as partlib


class Inductance(TestCase):
    def test_every_record(self):
        for path in sorted((partlib.ROOT/'capacitor').glob('*.json')):
            r = partlib.load(path)
            if 'esl_nH' not in r['params'] or not {'impedance_vs_frequency','esr_vs_frequency'}<=set(r.get('curves',{})):
                continue        # printed in the sheet, or from the resonance in a figure; haslam/tests/test_parts_library.py bounds those of film parts
            if '"Inductance"' in r['params']['esl_nH']['loc']:       # KEMET: the two curves do not determine it, the picture beside them does (ksimind.py)
                continue
            p = dict(r['params'])
            capesl.put(p,r['curves'],'',bool(re.search('tantalum|polymer|alumin',r['family']+r['summary'],re.I)))
            for k in ('esl_nH','esl_100MHz_nH'):
                with self.subTest(path.stem,key=k):
                    self.assertEqual(k in p,k in r['params'])
                    if k in p:
                        self.assertAlmostEqual(r['params'][k]['typ'],p[k]['typ'],delta=.02*p[k]['typ'])

    def test_what_the_curves_do_not_determine_is_left_out(self):
        f = [10**(2+.05*i) for i in range(141)]
        def curves(L,C,r):
            z = [abs(complex(r,6.283185*x*L-1/(6.283185*x*C))) for x in f]
            return dict(impedance_vs_frequency=dict(points=[[a,1e3*b] for a,b in zip(f,z)]),esr_vs_frequency=dict(points=[[a,1e3*r] for a in f]))
        for ohm,kept in ((.001,{'esl_nH','esl_100MHz_nH'}),(.3,{'esl_100MHz_nH'}),(5.,set())):       # 1.5 nH is 0.94 ohm at 100 MHz
            with self.subTest(ohm):
                p = dict(capacitance_uF=dict(typ=100.))
                refused = capesl.put(p,curves(1.5e-9,1e-4,ohm),'x',True,error=.03)
                self.assertEqual({k for k in p if k.startswith('esl')},kept)
                self.assertEqual({k for k in refused},{'esl_nH','esl_100MHz_nH'}-kept)
                for k in kept:
                    self.assertAlmostEqual(p[k]['typ'],1.5,delta=.1)

    def test_an_inductance_that_falls_is_said(self):
        f = np.geomspace(1e3,1e10,400)
        for ratio,said in ((1.,False),(3.,True)):
            with self.subTest(ratio):
                L = 1e-9*(1/ratio+(1-1/ratio)/(1+(f/8e8)**2))
                x = 2*np.pi*f*L-1/(2*np.pi*f*1e-9)
                c = {k:dict(points=[[a,b] for a,b in zip(f,y)]) for k,y in (('impedance_vs_frequency',1e3*np.hypot(x,.02)),('esr_vs_frequency',np.full(400,20.)))}
                p = dict(capacitance_uF=dict(typ=1e-3),srf_MHz=dict(typ=float(f[np.argmin(np.abs(x))])/1e6))
                capesl.put(p,c,'x')
                doubt = capesl.falling(p,c,'x')
                self.assertEqual(bool(doubt),said)
                self.assertEqual('esl_1GHz_nH' in p,said)
                if said:
                    self.assertLess(p['esl_1GHz_nH']['typ'],p['esl_nH']['typ'])


class Thinning(TestCase):
    def test_a_sharp_dip_survives(self):
        f = np.geomspace(1e3,1e10,900)
        z = np.hypot(2*np.pi*f*5e-10-1/(2*np.pi*f*1e-10),.05)
        keep = partgen_samsung.taken(np.array([f,z]),110,True)
        self.assertIn(int(np.argmin(z)),keep)
        self.assertLess(len(keep),250)
        for x in (f,np.log(f)):                             # a reader linear in f, one linear in log f
            self.assertLess(np.abs(np.interp(x,x[keep],z[keep])/z-1).max(),.011)

    def test_an_axis_with_zero_and_a_change_of_sign(self):
        x = np.linspace(0,10,300)
        y = np.where(x<1,x,1-8*(x-1))
        keep = partgen_samsung.taken(np.array([x,y]),6)
        self.assertLess(np.abs(np.interp(x,x[keep],y[keep])-y).max(),.011*np.ptp(y))


class EqualCurves(TestCase):
    def part(self,mpn,volts,diel,v20):
        v = np.linspace(0,10,21)
        c = dict(x='dc_bias_V',y='capacitance_uF',points=[[a,1-.2*(a/v20)**2/(1+.2*(a/v20)**2)] for a in v],cond='',src='s',loc='l',method='vendor-data')
        return dict(mpn=mpn,manufacturer='M',family=f'M {diel} multilayer ceramic capacitor',package=dict(name='0402 (1005 metric)'),
                    params=dict(capacitance_uF=dict(typ=1.),rated_V=dict(max=volts)),curves=dict(capacitance_vs_dc_bias=c))

    def test_a_group_is_named_once(self):
        r = {p['mpn']:p for p in (self.part('A',10.,'X5R',4.),self.part('B',25.,'X5R',4.),self.part('C',25.,'X5R',4.),self.part('D',50.,'X5R',2.))}
        for _ in range(2):                                  # a second run changes nothing
            equalcurves.mark(r)
            self.assertEqual({m:p['curves']['capacitance_vs_dc_bias'].get('same_as') for m,p in r.items()},dict(A='B',B=None,C='B',D=None))
            self.assertEqual(sum(a['says'].startswith(equalcurves.SAME) for a in r['A']['ambiguities']),1)
            self.assertTrue(any(a['says'].startswith(equalcurves.ORDER) for a in r['D']['ambiguities']))
            self.assertFalse(any(a['says'].startswith(equalcurves.SAME) for a in r['C'].get('ambiguities',[])))

    def test_names_of_the_library_are_records(self):
        recs = {r['mpn']:r for r in partlib.records().values() if r['class']=='capacitor' and r.get('curves')}
        for m,r in recs.items():
            for k,c in r['curves'].items():
                if 'same_as' in c:
                    with self.subTest(m,curve=k):
                        self.assertNotIn('same_as',recs[c['same_as']]['curves'][k])       # the name stands for itself

class Dip(TestCase):
    def test_a_resonance_between_two_grid_points(self):
        def z(f):
            return .003+1j*(2*np.pi*f*.4e-9-1/(2*np.pi*f*1e-6))
        grid,fine = np.logspace(3,9,97),np.logspace(4,9,5001)
        points = partgen_murata.with_dip(grid,z(grid),fine,z(fine))
        f,m = np.array(points).T
        own = abs(z(fine))*1e3
        for name,read in dict(linear=np.interp(fine,f,m),semilog=np.interp(np.log(fine),np.log(f),m),
                              loglog=np.exp(np.interp(np.log(fine),np.log(f),np.log(m)))).items():
            with self.subTest(name):
                self.assertLess(abs(read/own-1).max(),.02)
        self.assertLessEqual({partgen_murata.sig(q) for q in grid},set(f))
        self.assertLess(len(points),200)
