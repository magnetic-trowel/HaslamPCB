# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from unittest import TestCase
from unittest.mock import patch
import numpy as np
from target8c import queued
from gate8c import gate
from audit8c import match,wilson
from bench8c import LINES,assess


def synthetic(status='feasible'):
    return dict(status=status,points=[dict(vin=v,onboard_W=.4,board_max_C=80.,
                temperature_C={'U1':90.},metrics=[0]*4+[.012],stress=.8) for v in LINES])


class Qualification(TestCase):
    def test_queue(self):
        self.assertTrue(queued(dict(status='failed')))
        self.assertTrue(queued(dict(status='infeasible',ratios={'a':1.5})))
        self.assertFalse(queued(dict(status='infeasible',ratios={'a':1.501})))
        with self.assertRaises(ValueError):
            assess(synthetic()['points'][:2])

    def test_transfer_and_stress(self):
        def corner(point,*args):
            return dict(checks={'choke':dict(interval=[0,point['stress']],limit=1)})
        with patch('rules6.corner',corner):
            a,b = synthetic(),synthetic()
            x = np.array([.3,3e-9,.02,85,.4,.012,90.])
            self.assertEqual(gate(a,b,x,x),('stable',[]))
            self.assertEqual(gate(a,b,x,None)[0],'unresolved')
            self.assertIn('R',gate(a,b,x,x*[1.1,1,1,1,1,1,1])[1])
            # Same worst corner value but a different line can reverse.
            a['points'][0]['stress'] = b['points'][1]['stress'] = .99
            self.assertIn('stress uncertainty',gate(a,b,x,x)[1])
            b['points'][0]['metrics'][4] = .008
            self.assertIn('line sensitivity',gate(a,b,x,x)[1])
            b['status'] = 'infeasible'
            self.assertEqual(gate(a,b,x,x)[0],'unresolved')
            self.assertEqual(gate(b,b,x,x)[0],'infeasible')

    def test_missing_candidate_changes_front(self):
        result = match({'x':[1,1]},{'x':[1,1],'y':[1,.9]})
        self.assertEqual(result['missing'],['y'])
        self.assertEqual(result['extra'],['x'])
        self.assertIsNone(wilson(0,0))
        lo,hi = wilson(200,200)
        self.assertLess(lo,1.)
        self.assertAlmostEqual(hi,1.)
