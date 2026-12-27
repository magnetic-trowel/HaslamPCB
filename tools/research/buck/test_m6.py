# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Small M6 regressions. qualify6.py runs the independent complete audit."""
from importlib.util import find_spec
from unittest import TestCase,skipUnless
from unittest.mock import patch
import numpy as np

available = find_spec('numba') and find_spec('haslam')
if available:
    from coupon6 import Fixture,ROUTES
    from sweep6 import evaluate,POPS
    from optimize6 import frontier,IDS,rank
    from rules6 import check_artwork,corner,aggregate,upper,Limits


@skipUnless(available,'requires research dependencies')
class ControlTests(TestCase):
    def test_enumeration(self):
        self.assertEqual(len(set(POPS)),81)
        self.assertEqual(len(set(IDS)),162)
        for route in ROUTES:
            check_artwork(route)
        with patch('rules6.tracks',return_value=[(1,4,4,4,.1,2)]):
            with self.assertRaises(ValueError):
                check_artwork('thin')
        with self.assertRaises(ValueError):
            rank({})

    def test_empty_and_resource_status(self):
        class Limited:
            route,digest = 'wide','example'
            def configure(self,pop):
                raise MemoryError('grant')
        self.assertEqual(evaluate(Limited(),'0000')['status'],'invalid')
        self.assertEqual(evaluate(Limited(),'AAA0')['status'],'unresolved')
        report = rank({k:dict(evaluate(Limited(),k[-4:]),id=k) for k in IDS})
        self.assertEqual(report['status'],'provisional')
        self.assertEqual(report['frontier'],[])

    def test_ties_and_no_fallback(self):
        def point(x):
            return dict(status='feasible',objectives=[x,80.,1.,2])
        rows = dict(a=point(.4),b=point(.4),c=point(.4+1e-12),bad=dict(status='infeasible'))
        self.assertEqual(frontier(rows),['a','b'])
        self.assertEqual(frontier({'x':rows['bad']}),[])
        self.assertEqual(upper(9.,1.,10.),'feasible')
        self.assertEqual(upper(10.,1.,10.),'unresolved')
        self.assertEqual(upper(12.,1.,10.),'infeasible')
        with self.assertRaises(ValueError):
            upper(float('nan'),0.,10.)

    def test_population_and_accounting(self):
        job = Fixture('thin')
        a = job.a
        job.configure('A000')
        r = job.point(13.,'screen')
        self.assertEqual(r['refs'],('U1','L1','C1','C6','C7'))
        self.assertEqual(len(job.thermal.junctions),5)
        job.configure('ABBA')
        self.assertIs(job.a,a)
        self.assertEqual(len(job.thermal.junctions),8)
        full = job.point(13.,'full')
        self.assertGreater(full['modes'],r['modes'])
        self.assertLess(abs(full['thermal_W']),1e-8)
        self.assertTrue(all(x>0 for x in full['power_W'].values()))
        # Different loss terms peak at different lines. The harness alone
        # can change total system watts but cannot change onboard heat.
        def scenario(vin,cu,ic,extra):
            data = dict(r,vin=vin,metrics=r['metrics'].copy(),power_W=r['power_W'].copy())
            data['metrics'][0] = 5.+extra
            data['metrics'][2] = cu
            data['metrics'][-len(r['refs'])] = data['power_W']['U1'] = ic
            return corner(data,'A000',Limits())
        cases = [scenario(11.,.1,.4,0.),scenario(13.,.2,.4,0.),scenario(15.,.3,.1,2.)]
        answer = aggregate(cases,'A000')
        self.assertEqual(answer['witness']['board_W'],13.)
        self.assertAlmostEqual(answer['objectives'][0],.6+sum(r['power_W'].values())-r['power_W']['U1'])
        self.assertEqual(corner(r,'A000',Limits(ripple_V=0.))['checks']['ripple_V']['status'],
                         'infeasible')
