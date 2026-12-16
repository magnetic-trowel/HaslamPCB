# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Empty-land current paths, cache validity and predictor acceptance."""
from importlib.util import find_spec
from unittest import TestCase,skipUnless
from unittest.mock import patch
import numpy as np

if find_spec('haslam') and find_spec('numba'):
    from coupon6 import Fixture,populate
    from optimize6 import evaluate,Limits
    from diffusion import reduce,cycle_field


@skipUnless(find_spec('haslam') and find_spec('numba'),'requires research dependencies')
class IntegrityTests(TestCase):
    def test_review_across_meshes(self):
        from optimize6 import review_set
        def row(x,status='feasible'):
            return dict(status=status,objectives=[x,1.,1.,1])
        a = dict(a=row(1),b=row(2),c=row(.9,'unresolved'),d=row(3,'unresolved'))
        b = dict(a=row(2),b=row(1))
        self.assertEqual(review_set(a,b),['a','b','c'])

    def test_cycles_against_qr(self):
        for route,pop in [('thin','A00B'),('wide','ABBA')]:
            job = Fixture(route)
            job.configure(pop)
            args = job.assembly[0]
            a,b = cycle_field(*args),reduce(*args)
            current = np.exp(1j*np.arange(len(b.ports.R)))
            for f in [0.,5e5,1e7,b.ports.band]:
                np.testing.assert_allclose(a.ports.impedance(f),b.ports.impedance(f),
                                           rtol=1e-8,atol=1e-12)
                np.testing.assert_allclose(a.currents(f,current),b.currents(f,current),
                                           rtol=1e-7,atol=1e-10)

    def test_empty_copper(self):
        job = Fixture('thin')
        original = job.a[1][0]
        integrals = job.cache['matrix']
        job.configure('A000')
        mesh = job.assembly[1][0]
        empty = [i for i,k in enumerate(original.pads)
                 if k>=0 and original.electrodes[k].name.startswith(('C2.','C3.','C4.'))]
        self.assertTrue(empty)
        self.assertTrue(all(mesh.pads[i]==-1 for i in empty))
        self.assertIs(mesh.xyz,original.xyz)
        self.assertIs(integrals,job.cache['matrix'])
        # DC unit feed current must dissipate heat in the bare lands.
        losses = (job.base.factors[:,:,0]**2).sum(1).reshape(2,-1).sum(0)
        self.assertGreater(losses[empty].sum(),0.)
        old = reduce(*job.a[0]).ports.R[0,0]
        self.assertGreater(job.base.model.R[0,0],old)
        # Fresh quadrature with no predecessor.
        fresh = populate(original,job.active)
        for got,ref in zip(job.assembly[0][:4],fresh[0][:4]):
            np.testing.assert_array_equal(got,ref)
        prior = job.assembly
        job.configure('B000')
        self.assertIs(job.assembly,prior)
        job.configure('BBBB')
        self.assertIs(job.assembly,job.a)

    def test_replay_boundary(self):
        with self.assertRaisesRegex(ValueError,'obsolete'):
            evaluate(dict(id='thin-A000',status='solved'),'screen',Limits())

    def test_final_resolution_and_restart(self):
        import coupon6
        job = Fixture('wide')
        job.configure('A0B0')
        with patch('coupon6.solve',wraps=coupon6.solve) as calls:
            first = job.point(13.,'screen')
            second = job.point(13.,'screen')
            self.assertEqual(calls.call_args.args[2],.2)
            self.assertIn(.8,[c.args[2] for c in calls.call_args_list])
        job.previous[:] = np.nan
        restarted = job.point(13.,'screen')
        for row in (second,restarted):
            self.assertLess(row['residual_K'],.002)
            np.testing.assert_allclose(first['metrics'],row['metrics'],rtol=.0001)
