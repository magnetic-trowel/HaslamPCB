# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Submodule policy and port-boundary regressions."""
import unittest
from unittest.mock import patch
import shapely as sh
from broad15b import simulate
from hybrid16p import Hybrid,digest
from host16p import screen
from study16p import manifest,ARMS


class Policy(unittest.TestCase):
    def setUp(self):
        self.ms = [dict(id=i) for i in range(4)]
        pilots = {digest(m):dict(intent={},rows=[dict(loss_W=i+1,headroom_A=1,ripple_V=.01)])
                  for i,m in enumerate(self.ms)}
        self.h = Hybrid({'a':self.ms[:2],'b':self.ms[2:]},pilots,['loss_W'],2,9,[.5],'auto',
                        ['standard','thin','heavy'],'hybrid')

    def test_retries(self):
        s = self.h
        attempts = []
        for i in range(8):
            self.assertTrue(s.coverage({}, {}, []))
            attempts.append((s.next_cell,s.start(i,())[0]))
        self.assertFalse(s.coverage({}, {}, []))
        self.assertEqual(len({a for a,_ in attempts}),4)
        for (a,x),(b,y) in zip(attempts,attempts[4:]):
            self.assertEqual(a,b)
            self.assertNotEqual(x[3],y[3])
        s.visits.clear()
        busy = [dict(decision=dict(cell=attempts[0][0]))]
        self.assertTrue(s.coverage({}, {}, busy))
        self.assertNotEqual(s.next_cell,attempts[0][0])

    def test_restart_and_completion(self):
        s = self.h
        active = [dict(name=str(i),parent=None,decision=dict(action='edit')) for i in range(4)]
        with patch.object(s,'coverage',return_value=False),patch.object(s,'assignment',return_value='x'):
            s.next_cell = s.cells[0]
            def choose(reserve):
                return s.select({}, {}, {'front':[]}, [],active,set(),set(),False,reserve)
            self.assertEqual(choose(False)[1]['reason'],'restart')
            self.assertEqual(choose(True)[0],'x')

    def test_stalled_and_busy(self):
        r = {k:dict(layout=k,metrics=dict(loss_W=1.)) for k in 'ab'}
        job = dict(name='new',model='m',decision=dict(action='edit',parent_key='a'))
        self.assertEqual(self.h.parent(r,{},set(r),[job],[]),'b')
        self.assertIsNone(self.h.parent(r,{},set(r),[job],[dict(parent='b')]))

    def test_order(self):
        jobs = list(manifest().values())
        for i in range(len(ARMS)):
            self.assertEqual({x['arm'] for x in jobs[i::len(ARMS)]},set(ARMS))
        for i in range(0,len(jobs),len(ARMS)):
            batch = jobs[i:i+len(ARMS)]
            self.assertEqual(len({digest(j['spec']) for j in batch}),1)
            for name in ('seconds','seed','workers','variants','budget'):
                self.assertEqual(len({j['options'][name] for j in batch}),1)

    def test_rated(self):
        with patch('broad15b.coupled',side_effect=lambda *a,**kw:{}):
            self.assertEqual(simulate(dict(io=2.,lines=[6]),{},[1.]),[dict(current_A=2.)])


class Boundary(unittest.TestCase):
    def test_pose(self):
        env = dict(occupied=sh.box(0,0,3,3),switch=sh.box(1,1,2,2),
                   ports={'A':sh.Point(3,0),'B':sh.Point(0,0)})
        host = dict(fixed_mm={'A':[0,1],'B':[3,1]},fit_angles_deg=[0,180])
        fit = screen(env,host)
        self.assertEqual(fit['blocked'],[])
        self.assertEqual(fit['pose']['angle_deg'],180)
        self.assertLess(fit['pose']['pin_error_mm'],1e-8)
        host['fixed_mm']['B'] = [4,1]
        self.assertAlmostEqual(screen(env,host)['pose']['pin_error_mm'],.5)
        self.assertTrue(screen(env,host)['blocked'])

    def test_geometry(self):
        env = dict(occupied=sh.box(0,0,3,3),ports={'J1.1':sh.Point(1,1)},switch=sh.box(1,1,2,2))
        host = dict(fixed_mm={'J1.1':[2,2]},offset_mm=[1,1],
                    free_mm=[[0,0],[5,0],[5,5],[0,5]],sensitive_mm=[[5,0],[5,5]])
        self.assertEqual(screen(env,host),dict(blocked=[],switch_clearance_mm=2.))
        self.assertEqual(screen(env,dict(host,offset_mm=[0,0]))['blocked'],['J1.1'])
        self.assertEqual(screen(env,dict(host,domain_changed=True))['blocked'],['reextract'])
        self.assertEqual(screen(env,dict(host,clearance_mm=1.5))['blocked'],['occupied','sensitive'])
        with self.assertRaises(ValueError):
            screen(env,dict(host,shared_ohm=-1.))
