# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Design-loop invariants. Full paired timings and audits live in qualify45.py."""
import importlib.util
import unittest
from unittest import skipUnless
import numpy as np

if importlib.util.find_spec('numba'):
    from cases45 import CASES, Layout
    from design45 import Engine, classify, front, search
    from qualify45 import audit, oracle


@skipUnless(importlib.util.find_spec('numba'), "M4.5 requires Numba")
class SearchTests(unittest.TestCase):
    def test_ties_and_uncertainty(self):
        values = {'a':[1.,2.],'b':[1.,2.],'c':[2.,1.],'d':[2.,2.]}
        self.assertEqual(front(values),['a','b','c'])
        self.assertEqual(front(values),oracle(values))
        keep,why = classify({'a':([1.,2.],[2.,3.]),'b':([1.5,2.5],[2.,3.]),
                             'c':([2.,4.],[3.,5.])})
        self.assertEqual(keep,['a','b'])
        self.assertIn(why['c'],keep)
        with self.assertRaises(ValueError):
            classify({'bad':([np.nan,1.],[1.,2.])})

    def test_sweep_against_quadratic_control(self):
        rng = np.random.default_rng(45)
        for n in (1,5,50,300):
            a = rng.integers(0,20,(n,2))
            b = a+rng.integers(0,4,(n,2))
            keep,why = classify({i:(a[i],b[i]) for i in range(n)})
            winners = (b[:,None]<=a).all(2) & (b[:,None]<a).any(2)
            self.assertEqual(keep,list(np.flatnonzero(~winners.any(0))))
            for loser,winner in why.items():
                self.assertTrue(winners[winner,loser])

    def test_missing_winner_fails_audit(self):
        rows = {'a':[.32,.04],'b':[.30,.1]}
        run = dict(invalid={},unresolved={},records=rows,front=['a','b'],
                   stages=dict(screen=dict(retained=['a'],witness={'b':'a'})))
        with self.assertRaises(ArithmeticError):
            audit(rows,run)

    def test_no_silent_fallback(self):
        test = dict(short=Layout(.5,.4,receiver_y=.1),empty=Layout(0,.3),
                    unsupported=Layout(.3,.3,length=25),budget=CASES['tight'])
        result = search(test,engine=Engine(grant=1))
        self.assertEqual(result['front'],[])
        self.assertEqual(set(result['unresolved']),{'unsupported','budget'})
        self.assertEqual(set(result['invalid']),{'short','empty'})
        self.assertEqual(result['audit_queue'],['budget','unsupported'])
        self.assertEqual(search({})['front'],[])
        with self.assertRaises(ValueError):
            search(test,lines=())

    def test_cache_and_periodic_state(self):
        e = Engine(capacity=2)
        m = CASES['nominal']
        a = e.score(m,'screen')
        b = e.score(m,'screen',11.)
        c = e.score(CASES['near'],'screen')
        d = e.score(m,'screen')
        f = e.score(m,'refine')
        self.assertEqual([r['cached'] for r in (a,b,c,d,f)],[False,True,False,True,False])
        self.assertLess(a['duty'],b['duty'])
        np.testing.assert_allclose(a['values'],d['values'],rtol=2e-5)
        np.testing.assert_allclose(a['values'],f['values'],rtol=.01)
        self.assertLess(abs(d['balance']),1e-4)
        self.assertLess(abs(f['mean']-3.32),2e-7)
        self.assertEqual(len(e.fields),2)

    def test_worst_cases_and_order(self):
        subset = {k:CASES[k] for k in ('nominal','tight','wide')}
        r = search(subset,(11.,15.))
        self.assertEqual(r['state'],'provisional')
        self.assertFalse(r['unresolved'])
        self.assertEqual(set(r['audit_queue']),set(subset))
        worst = {k:np.max([row['values'] for row in list(v.values())[-1].values()],axis=0)
                 for k,v in r['records'].items()}
        self.assertEqual(r['front'],oracle(worst))
        for name,values in worst.items():
            rows = list(r['records'][name].values())[-1]
            for j,lines in enumerate(r['worst_lines'][name]):
                self.assertTrue(lines)
                for line in lines:
                    self.assertEqual(rows[line]['values'][j],values[j])
        self.assertEqual(r['front'],search(subset,(15.,11.))['front'])
