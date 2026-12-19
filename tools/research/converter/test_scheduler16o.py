# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

import unittest
import numpy as np
from benchmark16o import curve,summary
from scheduler16o import Scheduler,action_rates
from study16o import manifest,SEEDS,ARMS
from joint16 import digest


class Benchmark(unittest.TestCase):
    def test_deadline_and_integration(self):
        targets = np.array([[1.,3.],[2.,2.],[3.,1.],[0.,0.]])
        t = curve([[2.,1.],[0.,0.],[1.,2.]], [9.,11.,5.],targets,10.)
        np.testing.assert_equal(t,[5.,5.,9.,np.inf])
        stats = summary(t,4,10.)
        self.assertEqual(stats['coverage'],[0,.5,.5,.75])
        self.assertAlmostEqual(stats['area'],.275)
        self.assertEqual(stats['time_s']['0.5'],5.)
        self.assertIsNone(stats['time_s']['0.9'])

    def test_manifest(self):
        jobs = manifest()
        for rail in ('boost','crossing'):
            for seed in SEEDS:
                group = [j for j in jobs.values() if j['rail']==rail and j['options']['seed']==seed]
                self.assertEqual({j['arm'] for j in group},set(ARMS))
                for k in ('workers','seconds','variants','budget'):
                    self.assertEqual(len({j['options'][k] for j in group}),1)
                self.assertEqual(len({digest(j['spec']) for j in group}),1)

    def test_charge_failed_work(self):
        def event(a,t):
            return dict(decision=dict(action=a),duration=t,name=a,model='p')
        trials = [event('start',10.),event('edit',5.),event('assign',5.)]
        rates = action_rates(trials,[],{'assign-p'})
        self.assertGreater(rates['assign'],rates['edit'])
        self.assertGreater(rates['edit'],rates['start'])


class Schedule(unittest.TestCase):
    def setUp(self):
        self.ms = [dict(id=i) for i in range(4)]
        self.pilots = {digest(m):dict(intent={},rows=[dict(loss_W=i+1,headroom_A=1,ripple_V=.01)])
                       for i,m in enumerate(self.ms)}

    def scheduler(self,mode):
        return Scheduler({'one':self.ms[:2],'two':self.ms[2:]},self.pilots,['loss_W'],2,9,[.5],'auto',
                         ['heavy','thin','standard'],mode)

    def test_blind_starts(self):
        a,b = self.scheduler('starts'),self.scheduler('adaptive')
        jobs = [a.start(i,())[0] for i in range(6)]
        self.assertEqual(jobs,[b.start(i,())[0] for i in range(6)])
        self.assertTrue(all(j[4] is None for j in jobs))
        self.assertEqual({j[1]['id'] for j in jobs[:4]},set(range(4)))
        self.assertEqual({j[7] for j in jobs},{False,True})
        self.assertEqual(a.select(None,None,None,None,None,None,None,False,True)[1]['action'],'start')

    def test_assignment(self):
        s = self.scheduler('adaptive')
        base = dict(layout='r',model=self.ms[1],metrics=dict(loss_W=1))
        records = {'p':base}
        def choose(busy=(),attempted=()):
            return s.assignment(records,{'r':{'name':'r'}},['p'],set(busy),set(attempted),set())
        self.assertEqual(choose()[1],self.ms[0])
        self.assertIsNone(choose(['r']))
        self.assertIsNone(choose(attempted=[('r',digest(self.ms[0]))]))
        records['q'] = dict(base,model=self.ms[0])
        self.assertIsNone(choose())
