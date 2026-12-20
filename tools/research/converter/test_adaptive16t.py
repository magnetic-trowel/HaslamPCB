# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Coverage, numerical equivalence and paired-compute checks."""
from collections import Counter
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch
import numpy as np
from scipy import sparse
from adaptive16t import Adaptive,gaps
from broad15b import joule,prepare_heat
from study16t import manifest
from study16s import manifest as previous
from joint16 import digest
from surface16k import update


class Matched(TestCase):
    def test_cholesky(self):
        m = sparse.diags(([-1.]*9,[2.]*10,[-1.]*9),[-1,0,1],format='csc')
        b = np.arange(30.).reshape(10,3)
        for mode in ('cholesky','reverse_cholesky'):
            np.testing.assert_allclose(m @ update(m,b,mode,None),b,atol=1e-10)

    def test_loss_tensor(self):
        rng = np.random.default_rng(19)
        src = SimpleNamespace(factors=rng.random((33,4,12)),model=SimpleNamespace(
            tau=np.linspace(1e-8,1e-7,7),g=rng.random((7,5)),band=64e6))
        field = dict(sources=src,heat=np.zeros((33,5,5)),thickness=np.resize([18e-6,35e-6,70e-6],33))
        raw = rng.random((32,5))+1j*rng.random((32,5))
        with patch('broad15b.spectrum',return_value=(np.arange(1,33)*1e6,raw)):
            args = (1.1,[],[],1e6,np.ones(33))
            reference = joule(field,*args)
            prepare_heat(field)
            self.assertIn('loss_forms',field)
            np.testing.assert_allclose(joule(field,*args),reference,rtol=1e-12)
            prepare_heat(field,limit=1)
            self.assertNotIn('loss_forms',field)

    def test_missing(self):
        jobs = manifest()
        j = next(iter(jobs.values()))
        sites = [dict(s,cases=[h for h in j['hosts'] if h['site']==i]) for i,s in enumerate(j['sites'])]
        active = [dict(decision=dict(target=1,site=0))]
        missing,fit = gaps(sites,{'k':dict(status='verified',layout='a')},
                           {'a':dict(site_id=0,served=[0])},[],active)
        self.assertEqual(len(missing),38)
        self.assertEqual(fit[0],{0})
        self.assertNotIn((0,1),[x[1:] for x in missing])

    def test_clearance_edit_enabled(self):
        u = Adaptive.__new__(Adaptive)
        u.seed,u.widths = 3,[1.]
        base = dict(stack='thin',pour=True,name='a')
        r = dict(model={},intent={})
        u.context = base,r,None,Counter(),lambda k:int(k=='cluster'),{},{}
        task,op,_,_ = u.edit(('name',None,None,1),{},[])
        self.assertEqual(op,'cluster')
        self.assertTrue(task[4]['coupled_clearance'])

    def test_blocks(self):
        j = manifest()
        prior = {digest(h) for r in previous().values() for h in r['hosts']}
        now = {digest(h) for r in j.values() for h in r['hosts']}
        self.assertEqual(len(now),240)
        self.assertFalse(now&prior)
        self.assertEqual(len(j),18)
        for name,r in j.items():
            tag = name.rsplit('-',1)[0]
            for arm in ('adaptive','regrow','unified'):
                other = j[tag+'-'+arm]
                self.assertEqual(r['hosts'],other['hosts'])
                self.assertEqual(r['spec'],other['spec'])
                for k in ('seconds','workers','budget','variants','seed'):
                    self.assertEqual(r['options'][k],other['options'][k])
