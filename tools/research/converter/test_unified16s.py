# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Operator reachability and geometry regressions on controlled inputs."""
from collections import Counter
import unittest
import shapely as sh
from audit16s import check,burden
from shift16j import open_side,offsets,Track,squares
from unified16s import available,evidence,Unified,FAMILIES
from study16s import manifest
from study16r import manifest as previous
from joint16 import digest
from attach16r import challengers


class Portfolio(unittest.TestCase):
    def test_migration_requires_compatible_donor(self):
        self.assertNotIn('migrate',available(dict(pour=True),None,()))
        self.assertNotIn('migrate',available(dict(pour=True),'other',['GND']))
        self.assertNotIn('slide',available(dict(pour=False),'other',()))
        self.assertEqual(set(available(dict(pour=True),'other',())),
                         {x for group in FAMILIES.values() for x in group})

    def test_select_named_operators(self):
        u = Unified.__new__(Unified)
        u.seed,u.widths = 2,[.8,1.6]
        r = dict(model={},intent={})
        base = dict(stack='thin',pour=True,name='a')
        for op in available(base,'b',()):
            u.context = base,r,'b',Counter(),lambda x:int(x==op),{'b':dict(layout='other')},{
                'other':dict(name='other',pos={'C':[18,21]})}
            job,a,method,_ = u.edit(('x',None,None,11),{},[])
            self.assertEqual(a,op)
            self.assertTrue(job[4]['continuous'])
            if a=='descent':
                self.assertGreater(job[4]['descent']['iterations'],1)
            if a=='migrate':
                self.assertEqual(job[4]['donor_name'],'other')

    def test_rates_preserve_different_hosts(self):
        rows = [dict(name=n,model='a',duration=t,strategy=n,decision=dict(action='edit'))
                for n,t in [('A',1),('B',10)]]
        layouts = {n:dict(site_id=0,served=[i]) for i,n in enumerate('AB')}
        records = {n+'-a':dict(status='verified',layout=n,metrics=dict(loss_W=i+1)) for i,n in enumerate('AB')}
        elite,_,value = evidence(records,layouts,['loss_W'],rows,[])
        self.assertEqual(len(elite),2)
        self.assertGreater(value('A'),value('B'))
        layouts['B']['served'] = [0]
        self.assertNotIn('B-a',evidence(records,layouts,['loss_W'],rows,[])[0])

    def test_rounded_neck_and_tee(self):
        t = Track((45.,29.),(44.8,29.),0,'VIN',.2)
        for option in offsets(t,2.4):
            self.assertTrue(all(x.a!=x.b for x in option))
        t = t._replace(b=(35.,29.))
        obs = [(sh.box(34,27,46,28.6),0,'FB',0.)]
        def move(ts,protected=()):
            return open_side(ts,obs,2.4,{'VIN':2.},protected,Counter(),{},continuous=True)
        self.assertLess(squares(move([t])),squares([t]))
        self.assertEqual(move([t],['VIN']),[t])
        branch = Track((40.,29.),(40.,34.),0,'VIN',.2)
        self.assertIn(t,move([t,branch]))
        via = (sh.Point(40,29),2,'VIN',.3)
        obs.append(via)
        self.assertEqual(move([t]),[t])

    def test_neck_current_and_unknowns(self):
        ts = [Track((22+i,29+i),(23+i,30+i),0,'A',w) for i,w in enumerate((1.,.2,.5))]
        w = burden(ts,[1,2,None],{'A':1})
        self.assertAlmostEqual(w['neck_A2_squares'],20*2**.5)
        self.assertEqual(w['unknown'],1)

    def test_independent_front_and_cost_challenger(self):
        rows = [dict(key=str(i),fast=dict(v=a,flags=[]),control=dict(v=b,flags=[]))
                for i,(a,b) in enumerate([([1,4],[1,4]),([2,2],[3,2]),([3,3],[2,3]),([4,1],[4,1])])]
        result = check(rows)
        self.assertEqual((result['flips'],result['misses']),(1,1))
        self.assertEqual(challengers([{x['key']:x for x in rows}]),{'0','1'})

    def test_holdout(self):
        jobs = manifest()
        def ids(jobs):
            return {digest(h) for j in jobs.values() for h in j['hosts']}
        self.assertEqual(len(ids(jobs)),240)
        self.assertFalse(ids(jobs)&(ids(previous())|ids(manifest(0))))
        for k,j in jobs.items():
            if j['arm']=='unified':
                old = jobs[k.replace('unified','regrow')]
                for key in ('spec','hosts','sites'):
                    self.assertEqual(old[key],j[key])
                for key in ('seconds','workers','seed','budget'):
                    self.assertEqual(old['options'][key],j['options'][key])
