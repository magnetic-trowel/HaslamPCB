# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

import unittest
from unittest.mock import patch
from collections import Counter,namedtuple
import numpy as np
from descent16m import energy,optimize
from extend16m import front


class GroupSearch(unittest.TestCase):
    def test_gradient(self):
        rng = np.random.default_rng(11019)
        for _ in range(256):
            edges = rng.normal(size=(25,2))
            offsets = rng.normal(size=(7,2))
            direction = rng.normal(size=(7,2))
            eye = np.vstack([np.eye(7),np.zeros((1,7))])
            inc = eye[rng.integers(8,size=25)]-eye[rng.integers(8,size=25)]
            w = rng.random(25)
            def cost(t):
                return np.linalg.norm(edges+inc @ (offsets+t*direction),axis=1).dot(w)
            _,g = energy(offsets,edges,inc,w)
            self.assertAlmostEqual(float((g*direction).sum()),(cost(1e-6)-cost(-1e-6))/2e-6,places=6)

    def test_simultaneous(self):
        t = namedtuple('Segment','a b width')
        tracks = [t((0.,0.),(4.,0.),.5),t((4.,0.),(9.,0.),1.)]
        def group(*args):
            def trial(steps):
                if any(np.linalg.norm(v)>1 for v in steps.values()):
                    return
                a,b = [tuple(v+np.array(steps.get(k,[0.,0.]))) for k,v in enumerate([(0.,0.),(4.,0.)])]
                return steps,[t(a,b,.5),t(b,(9.,0.),1.)],[],None,list(steps)
            return args[-1]({0:{(0,0)},1:{(0,1),(1,0)}},trial)
        def pickup(lines,xy,angles):
            return dict(noise_V=lines[0].b[0]-lines[0].a[0]-4)
        for mode in ('gradient','anneal','hybrid'):
            for target in ('loss_W','noise_V'):
                ctx = dict(calls=Counter(),amps=dict.fromkeys(tracks,1.))
                with patch('descent16m.coordinated',group):
                    pos,lines,_,_,_ = optimize({}, {},{},tracks,[],None,ctx,2,(),pickup,12,
                                                mode,96,2,target)
                self.assertEqual(len(pos),2)
                self.assertEqual(lines[0].b,lines[1].a)
                self.assertLess(pickup(lines,pos,{})['noise_V'],0)
                self.assertEqual(ctx['calls']['iterations'],96)

    def test_tradeoffs_and_ties(self):
        def row(loss,margin,status='verified'):
            return dict(status=status,metrics=dict(loss_W=loss,headroom_A=margin))
        records = dict(a=row(1,1),b=row(2,2),c=row(3,1),d=row(1,1),e=row(.1,4,'unresolved'))
        self.assertEqual(front(records,['loss_W','headroom_A']),['a','b','d'])
