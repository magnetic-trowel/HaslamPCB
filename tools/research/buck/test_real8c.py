# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

import os
from unittest import TestCase,skipUnless
import numpy as np
from evidence8c import request,window
from real8c import (charge,simulate,Corner,VO,REFS,terminal,BOM,lands,currents)
from finish8c import flags
from verify8c import point,selection,targets
from spice8c import check,coupled


def fixture(v=13.):
    return dict(vin=v,temperature_C={k:25. for k in ('U1','L1',*REFS)},
                L_H=np.eye(9)*1e-9+2e-10,R_ohm=np.eye(9)*.004+.001)


class RealParts(TestCase):
    def test_datasheet(self):
        self.assertAlmostEqual(VO,3.32)
        self.assertAlmostEqual(charge(15)*1e9,6,places=9)
        self.assertAlmostEqual((charge(15)-charge(14.99999))*1e17,208,places=3)
        self.assertGreater(charge(7.5),charge(15)/2)
        self.assertAlmostEqual(terminal(fixture(15),Corner())[0]*1e6,5.9)
        self.assertAlmostEqual(terminal(fixture(),Corner())[-1]*1e6,16.94)
        self.assertEqual([len(lands()[k]) for k,*_ in BOM],[17,9,2,2,2])
        intake = request()
        self.assertFalse(intake['release'])
        self.assertEqual(intake['partial_USD'],16.78)
        self.assertTrue({'mlcc','fet','magnetics'}<={q['id'] for q in intake['questions']})
        self.assertLess(window()[0],VO)
        self.assertGreater(window()[1],VO)

    def test_stamp(self):
        rng = np.random.default_rng(40)
        m = rng.normal(size=(9,9))
        z = np.eye(9)+np.arange(1,12)[:,None,None]*1j*(m.T @ m)
        feed,drive = rng.normal(size=(2,len(z)))
        x,v = currents(z,feed,drive,False)
        y,w = currents(z,feed,drive,True)
        np.testing.assert_allclose(x,y,atol=1e-11)
        np.testing.assert_allclose(v,w,atol=1e-11)
        np.testing.assert_allclose(x[:,6]+x[:,7],x[:,8])
        np.testing.assert_allclose(x[:,0],feed)

    def test_substitution(self):
        from alternate8c import alternate,HIGH
        small = simulate(fixture(15),HIGH)
        large = simulate(fixture(15),alternate(HIGH))
        self.assertGreater(small['peak_A'],2.4)
        self.assertLess(large['peak_A'],2.4)
        self.assertGreater(large['watts']['winding_dc'],small['watts']['winding_dc'])
        with self.assertRaises(ValueError):
            simulate(dict(fixture(),refs=list(reversed(REFS))))

    def test_rating_and_power(self):
        r = fixture()
        a = simulate(r)
        self.assertAlmostEqual(sum(a['watts'].values()),a['loss_W'])
        self.assertAlmostEqual(a['watts']['gate'],.169)
        self.assertGreater(a['phase_deg'],45)
        self.assertLess(a['fc_Hz'],50000)
        self.assertEqual(a['crossings'],1)
        self.assertGreater(simulate(r,Corner(core=.04))['loss_W'],a['loss_W'])
        r['temperature_C']['C6'] = 86
        with self.assertRaises(ValueError):
            simulate(r)
        r = fixture()
        r['R_ohm'][1,1] = -1
        with self.assertRaises(ValueError):
            simulate(r)
        with self.assertRaises(ValueError):
            Corner(c_out=.79)

    def test_decisions(self):
        samples = dict(status='infeasible',points=[fixture(v) for v in [13,11,15]])
        a = point(samples,128,False)
        b = point(samples,128,True)
        self.assertEqual(flags(a,b),[])
        b['points'][0]['ripple_V'] = .0151
        self.assertIn('ripple_V',flags(a,b))
        rows = {'a':dict(a,ripple_V=.016,pass_limits=False),
                'b':dict(a,ripple_V=.019,pass_limits=False)}
        self.assertEqual(selection(rows),{'a'})
        self.assertEqual(targets(rows),{'a'})

    @skipUnless(os.environ.get('NGSPICE'),'set NGSPICE to run external checks')
    def test_ngspice(self):
        self.assertLess(check()['max_relative'],1e-8)
        for k in [1,52]:
            stamp = coupled(fixture(),k)
            self.assertLess(max(stamp['V'],stamp['A']),1e-8)
