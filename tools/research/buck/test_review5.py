# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic evidence exclusively for testing review, interpolation and power accounting."""
from importlib.util import find_spec
from itertools import product
import unittest
from unittest import skipUnless
import numpy as np

available = find_spec('numba') and find_spec('haslam')
if available:
    from cases45 import CASES
    from review5 import Table,Reviewed,prepare,run
    from intake import intake
    from study import brief
    from parts5 import Candidate


def example():
    study = brief()
    reply = intake(study)['reply_template']
    def mock(key,rows):
        reply['answers'][key] = dict(kind='measured',source='synthetic unit test',
            revision='1',conditions='generated numerical control only',
            uncertainty='unknown',rows=rows)
    temps = [20.,125.]
    mock('channels',[dict(junction_C=t,current_A=i,drive_V=5.,statistic_text='typical',
                          high_ohm=.07+t*.0002,low_ohm=.03+i*.001)
                     for t,i in product(temps,[1.,2.])])
    mock('L1.bias',[dict(temperature_C=t,current_A=i,Hz=500000.,
                         incremental_H=(5.-.2*i-.001*t)*1e-6)
                    for t,i in product(temps,[0.,1.,3.])])
    mock('L1.loss',[dict(temperature_C=t,dc_A=i,ripple_App=r,Hz=500000.,
                         dcr_ohm=.03,ac_W=.001*r,core_W=.002*r)
                    for t,i,r in product(temps,[1.,2.],[.1,2.])])
    for key,cap in [('C1.bias',6e-6),('C6.bias',14e-6)]:
        mock(key,[dict(temperature_C=t,bias_V=v,Hz=1000.,stimulus_Vrms=.1,effective_F=cap)
                  for t,v in product(temps,[0.,15.])])
    review = prepare(study,reply)
    for item in review['items'].values():
        item['apply'] = True
    return study,reply,review


@skipUnless(available,"M5 needs Numba and HaslamPCB")
class ReviewTests(unittest.TestCase):
    def test_review(self):
        s,r,v = example()
        with self.assertRaises(ValueError):
            Reviewed(s,r,prepare(s,r))
        r['answers']['channels']['rows'][0]['high_ohm'] *= 2
        with self.assertRaises(ValueError):
            Reviewed(s,r,v)
        r['answers']['channels']['kind'] = 'assumed'
        self.assertNotIn('channels',prepare(s,r)['items'])
        with self.assertRaises(ValueError):
            Reviewed(s,r,v)

    def test_invalid_grids(self):
        s,r,v = example()
        rows = r['answers']['C1.bias']['rows']
        for grid in (rows[:-1],rows+[rows[0]],[dict(rows[0],Hz=200.),*rows[1:]]):
            with self.assertRaises(ValueError):
                Table('C1.bias',grid)
        with self.assertRaises(ValueError):
            Table('C1.bias',rows)(150.,12.)

    def test_physical_units_and_loss(self):
        engine = Reviewed(*example())()
        engine.local_C = (60.,50.,40.,40.)
        row,h = engine.solve(CASES['nominal'],'screen')
        b = engine.circuit
        self.assertAlmostEqual(b.cin,12100.)
        self.assertAlmostEqual(b.cout,28000.)
        self.assertAlmostEqual(b.high,.082)
        self.assertAlmostEqual(b.low,.03+.001*b.load)
        self.assertAlmostEqual(b.differential_nH(1.5),4650.)
        ripple = row['peak_A']-row['valley_A']
        self.assertAlmostEqual(h.parts['L1.core'],.002*ripple,delta=1e-8)
        self.assertAlmostEqual(h.parts['L1.ac'],.001*ripple,delta=1e-8)
        self.assertAlmostEqual(sum(h.parts.values())+sum(h.copper),row['values'][0],10)
        base = Candidate()
        base.local_C = engine.local_C
        self.assertGreater(abs(base.solve(CASES['nominal'],'screen')[1].onboard-h.onboard),.001)

    def test_report(self):
        result = run(*example(),'screen')
        self.assertEqual(len(result['applied']),5)
        self.assertFalse(result['hardware_validated'])
        self.assertEqual([row['line_V'] for row in result['cases']],[11.,13.,15.])
        for row in result['cases']:
            self.assertLess(abs(row['thermal_balance_W']),1e-8)
            self.assertLess(row['start_delta_K'],.005)
