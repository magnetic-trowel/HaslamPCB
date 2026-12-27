# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from unittest import TestCase
import numpy as np
import shapely as sh
from flow16x import Track,redistribute,harmonics,Population,EXTRA,objectives
from compare16x import brute
from pareto10 import prune
from attach16r import ranking


class FlowTest(TestCase):
    def test_taper_and_immutability(self):
        tracks = [Track((20.,20.),(28.,20.),0,'VIN',.2)]
        wall = [(sh.box(22.,20.4,24.,21.),0,'FB',0.)]
        grown = redistribute(tracks,wall,{0:4.},2.,set(),['flow'])
        self.assertGreater(len(grown),1)
        self.assertGreater(grown[0].width,min(t.width for t in grown))
        self.assertEqual(grown[0].a,tracks[0].a)
        self.assertEqual(grown[-1].b,tracks[0].b)
        self.assertEqual(redistribute(tracks,wall,{0:4.},2.,{'VIN'},['flow']),tracks)
        for a,b in zip(grown,grown[1:]):
            self.assertEqual(a.b,b.a)

    def test_shrink_preserves_contacts(self):
        track = Track((20.,20.),(32.,20.),0,'A',1.)
        other = Track((20.,25.),(32.,25.),0,'B',1.)
        result = redistribute([track,other],[],{0:.01,1:5.},2.,set(),['lean'])
        parts = [t for t in result if t.net=='A']
        self.assertEqual(parts[0].width,1.)
        self.assertEqual(parts[-1].width,1.)
        self.assertLess(min(t.width for t in parts),1.)

    def test_phasors(self):
        field = dict(probes=[[.0002,0,.001]],lengths=[[.001,0,0]],radius=[0.],
                     tones={'a':[[1.,0.]]*9},top=1.,background=[[0.,1.]]*9,fs=1e6)
        estimate = harmonics(field)
        ratio = 1e-7*.001*.0004/.0001*2*np.pi*1e6
        self.assertAlmostEqual(estimate([('a',(0,0),(.4,0))]),np.linalg.norm(1-ratio*np.arange(1,10)))
        self.assertAlmostEqual(estimate([('a',(0,0),(.4,0)),('a',(.4,0),(0,0))]),3.)

    def test_uses_successful_child(self):
        pop = Population('seed',{},True,EXTRA)
        self.assertEqual(pop.propose()[0],'seed')
        pop.scores['child'] = [1.]*12
        self.assertEqual(pop.propose()[0],'child')
        pop = Population('seed',{},False,EXTRA)
        while (p:=pop.propose()):
            self.assertFalse(set(p[1].split('+')) & {'quiet','pour','plane','compact'})

    def test_tariff(self):
        from flow16x import fabrication
        values = dict(drills=5,copper_mm2=300)
        self.assertAlmostEqual(fabrication(values,dict(drills=.1,base=3,copper_mm2=.002)),4.1)
        for invalid in ({},{'area':1},{'drills':-1},{'drills':np.nan}):
            with self.assertRaises(ValueError):
                fabrication(values,invalid)

    def test_cost_front(self):
        def row(v,n):
            return dict(fast=dict(v=[v],metrics={}),resources=dict(drills=n))
        bank = {'a':row(4,8),'b':row(5,5),'c':row(6,7)}
        values = {k:ranking(v,['drills']) for k,v in bank.items()}
        self.assertEqual(prune(values),brute(values))
        self.assertEqual(brute(values),{'a','b'})
        bank['a']['full'] = dict(v=[7],metrics={})
        self.assertEqual(ranking(bank['a'],['drills']),[7,8])
