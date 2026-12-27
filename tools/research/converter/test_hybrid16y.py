# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from unittest import TestCase
from unittest.mock import patch
from types import SimpleNamespace
import shapely as sh
import numpy as np
from hybrid16y import League,compatible,MODES,ZONES
from board15 import stable_ids
from compare16y import area,progress
from evolve16d import Track


class HybridTests(TestCase):
    def test_exact_area_and_stalls(self):
        self.assertEqual(area([(2,4),(3,2),(3,2),(4,4)],(5,6)),10.)
        def sample(t,a,b):
            return dict(elapsed=t,fast=dict(metrics=dict(loss_W=a,noise_V=b)))
        curve = progress(dict(c=sample(30,4,4),b=sample(20,3,2),a=sample(10,2,4)),(5,6),10,30)
        self.assertEqual([x['coverage'] for x in curve],[.6,1.,1.])
        self.assertEqual([x['loss'] for x in curve],[2]*3)

    def test_stable_ids(self):
        before = ' (via (at 1 2) (net 1))\n (via (at 1 2) (net 1))\n (zone (net 1) (hatch edge 0.5)\n (fill yes))'
        after = stable_ids(before)
        self.assertEqual(after,stable_ids(after))
        self.assertIn('(hatch edge 0.5)',after)
        self.assertEqual(after.count('(uuid '),3)
        self.assertNotEqual(*after.splitlines()[:2])

    def test_cache_ignores_width(self):
        t = Track([1,2],(3,4),0,'A',.2)
        self.assertIs(t.line(),t._replace(width=.4).line())
        self.assertIsNot(t.line(),t._replace(b=(5,6)).line())

    def test_failure_and_deadline(self):
        league = League({'root':[1.]*12},True)
        pool,k,mode = league.propose(20.)
        self.assertEqual((pool,k,mode),('power','root','wide+bridge+select'))
        self.assertEqual(league.observe(mode,8.),0.)
        self.assertIsNone(league.propose(7.))
        self.assertGreater(league.observe(mode,6.,'child',[.9]*12),0.)
        self.assertIn('child',league.parents('noise'))
        self.assertEqual(league.observe(mode,6.,'other',[1.]*12),0.)

    def test_finite_no_pour_queue(self):
        league = League({'a':[1.]*12,'b':[.8]+[2.]*11},False)
        attempts = set()
        while (proposal:=league.propose(float('inf'))):
            _,parent,mode = proposal
            self.assertFalse(set(mode.split('+')) & ZONES)
            self.assertNotIn((parent,mode),attempts)
            attempts.add((parent,mode))
            league.observe(mode,.2)
        self.assertGreater(len(attempts),10)

    def test_recovery_retains_only_completed_children(self):
        from hybrid16y import merge
        bank = dict(a=dict(_trace={'large':True}))
        log = merge(4,bank,dict(added=dict(b=dict(host=0)),complete=False,
                                log=[dict(status='screened'),dict(status='unresolved')]))
        self.assertEqual(bank,dict(a={},b=dict(host=4)))
        self.assertEqual([x['status'] for x in log],['screened','late'])

    def test_exact_fit_before_selection(self):
        from pathlib import Path
        archive = dict(ranked=['a','b','c'],records={
            k:dict(layout=k,metrics=dict(loss_W=i,noise_V=3-i)) for i,k in enumerate('abc')})
        def route(path):
            return dict(name=path.stem,model={})
        def env(path,r,m):
            return dict(name=r['name'],occupied=sh.box(0,0,1,1))
        def fitter(env):
            return SimpleNamespace(fit=lambda site,h:env['name'] in site)
        with patch('hybrid16y.read',side_effect=route),patch('hybrid16y.envelope',side_effect=env), \
             patch('hybrid16y.Fitter',side_effect=fitter):
            selected = compatible(Path('.'),archive,['bc','a'],[dict(site=0),dict(site=1)],2)
        self.assertEqual(selected,dict(b=[0],c=[0],a=[1]))
