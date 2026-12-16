# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Incremental assembly equivalence and M5 safeguards."""
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,skipUnless
import numpy as np

available = find_spec('numba') and find_spec('haslam')
if available:
    from audit_loop5 import route,CASES,certified,pareto,objectives
    from joint5 import Joint,PCB
    from loop5 import DesignLoop,accelerate


@skipUnless(available,'requires research dependencies')
class LoopTests(TestCase):
    def test_return_and_pickup_edit(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)/PCB.name
            loop = DesignLoop().update(PCB)
            before = loop.run()
            before['surface'][:] = np.nan
            for name in ('near','exposed'):
                route(p,CASES[name])
                loop.update(p)
                self.assertTrue(0<loop.retained<loop.faces)
                a = loop.run()
                fresh = Joint(p)
                b = fresh.run(accelerated=False)
                self.assertFalse(a['fallback'])
                self.assertLess(a['iterations'],b['iterations'])
                np.testing.assert_allclose(a['metrics'],b['metrics'],rtol=1e-4)
                np.testing.assert_allclose(a['state'],b['state'],atol=.005)
                np.testing.assert_allclose(loop._job.assembly[0][1],fresh.assembly[0][1],
                                           atol=1e-22,rtol=1e-12)
                self.assertEqual((loop._job.transfer!=fresh.transfer).nnz,0)
            loop.update(p)
            self.assertEqual(loop.retained,loop.faces)
            # An open via must fail without poisoning the last valid cache.
            p.write_bytes(p.read_bytes().replace(b'(at 13.6 13.15)',b'(at 12 15.6)'))
            with self.assertRaises(ValueError):
                loop.update(p)
            self.assertEqual(loop._job.digest,a['digest'])
            with self.assertRaises(ValueError):
                loop.run(level='full')

    def test_no_false_convergence(self):
        with self.assertRaises(ArithmeticError):
            accelerate(lambda x:(x+1,{}),[20.],limit=6)
        a = Joint().run(initial=np.array([np.nan]*7))
        self.assertTrue(a['fallback'])
        self.assertLess(a['residual_K'],.002)

    def test_front(self):
        a = np.array([1.,2.,3.])
        b = np.array([1.,3.,2.])
        c = a+.001
        exact = dict(a=a,b=b,c=c,tie=a)
        estimate = dict(a=a,b=a+.01,c=c,tie=c)
        self.assertEqual(pareto(estimate),['a'])
        self.assertEqual(certified(estimate,exact),['a','b','tie'])
        del exact['b']
        with self.assertRaises(ValueError):
            certified(estimate,exact)
        with self.assertRaises(ValueError):
            objectives([])

    def test_onboard_before_maximum(self):
        rows = []
        for v in (11.,13.,15.):
            m = np.ones(19)
            m[0],m[2],m[12] = 100.,v,20-v
            rows.append(dict(vin=v,metrics=m,devices=[v]*7,balance=0.,thermal=0.))
        np.testing.assert_equal(objectives(rows),[26.,15.,1.])
