# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Topology, eligibility, mask reuse and breeding regressions."""
from unittest import TestCase

import numpy as np
import shapely as sh
from compact16f import (Track,detach,groups,clearance_mask,connect,describe,
                        blockers,bend_options)
from portfolio16e import schedule_portfolio


class Neighborhood(TestCase):
    def test_remove_tail_across_drill_but_keep_tee(self):
        pads = dict(A=[('drive',sh.box(-.01,-.1,.45,.1),(0,0))])
        tee = Track((2,-1),(2,1),1,'drive',.4)
        tracks = [Track((0,0),(.4,0),0,'drive',.2),
                  Track((.4,0),(1,0),0,'drive',.4),
                  Track((1,0),(2,0),1,'drive',.3),tee]
        left,holes = detach(tracks,[(1,0,'drive')],pads,['A'],'sense',None)
        self.assertEqual(left,[tee])
        self.assertFalse(holes)
        self.assertEqual(len(tracks),4)

    def test_signal_group_with_protected_partner(self):
        parts = dict(Q={'exits':{}},X={'package':'0402'},Y={'package':'0603'})
        pad = ('sense',None,(3,4))
        pads = dict(Q=[pad],X=[pad,('A',None,(2,2))],Y=[pad,('B',None,(1,1))])
        self.assertEqual(list(groups(parts,pads,{'A','B'},())),[('sense',(3,4),['X','Y'])])
        for name in ('sense','A','B'):
            self.assertFalse(list(groups(parts,pads,{'A','B'},[name])))

    def test_masks_and_any_angle(self):
        fixed = [(sh.Point(24,20),2,'rail',.3)]
        change = [(sh.box(29,29,30,30),0,'pin',0.)]
        mask = lambda obs:clearance_mask('sense',obs,.2)
        np.testing.assert_array_equal(mask(fixed+change),np.maximum(mask(fixed),mask(change)))
        cache = {}
        edges,holes = connect('sense',(20.,20.),[(25.,23.)],fixed,change,cache)
        self.assertEqual(len(edges),1)
        self.assertFalse(holes)
        stats = describe(edges,holes,{})
        self.assertAlmostEqual(stats['diagonal_mm'],np.sqrt(34))

    def test_clearance_beats_nearest_tap(self):
        t = Track((20.,20.),(20.,25.),0,'rail',.2)
        obs = [(sh.Point(20.6,25.),2,'aux',.3)]
        result = bend_options([t],obs,2.,[(19.,25.)])
        self.assertEqual(result[0].b,(19.,25.))
        self.assertEqual(t.b,(20.,25.))

    def test_rotated_offset_boundary(self):
        from types import SimpleNamespace as Obj
        from board15 import roundtrip_parts
        pads = [Obj(number='1',lx=-.799999,ly=0),Obj(number='2',lx=.800002,ly=0)]
        b = Obj(footprints=[Obj(ref='P',pads=pads,rot=315)])
        parts = dict(P=dict(lands=[[1,-.8,0,1,1],[2,.8,0,1,1]]))
        out = roundtrip_parts(b,parts)['P']['lands']
        self.assertEqual(out[0][1],-.799999)
        self.assertEqual(out[1][1],.8)
        self.assertEqual(parts['P']['lands'][0][1],-.8)

    def test_via_clearance_attribution(self):
        t = Track((20,20),(20,24),0,'supply',.2)
        limit = next(blockers([t],[(sh.Point(20.6,22),2,'aux',.3)]))
        self.assertEqual((limit['kind'],limit['blocker'],limit['limit']),('via','aux',.2))

    def test_dominated_breeder_does_not_replace_front(self):
        records,layouts,ledger = {},{},{}
        for name,loss,length in [('a',1.,20.),('b',2.,10.)]:
            records[name] = dict(status='verified',model={},intent={},layout=name,
                                 metrics=dict(loss_W=loss,signal_mm=length,internal_mm=4.,steps=2))
            layouts[name] = dict(name=name,stack='heavy',width=1.,pour=False)
            ledger[name] = dict(strategy='fresh')
        jobs = [('child',{},{},33,None,'heavy',1.,False)]
        selected = schedule_portfolio(jobs,records,['loss_W'],layouts,ledger,(),'auto',True)
        self.assertEqual(selected[0][1],'settle')
        self.assertEqual(selected[0][0][4]['name'],'b')
        self.assertEqual(records['a']['metrics']['loss_W'],1.)
