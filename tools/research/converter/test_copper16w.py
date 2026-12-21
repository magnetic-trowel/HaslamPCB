# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from unittest import TestCase
from unittest.mock import patch
from types import SimpleNamespace as Obj
import numpy as np
import shapely as sh
from copper16w import grow,Track,predictor,shove
from hierarchy16w import next_mode
from loss16w import allocation
from feedback16r import Network


class CopperTest(TestCase):
    def test_receiver_sign_and_scale(self):
        f = predictor(dict(probes=[[.0002,0,.001]],lengths=[[.001,0,0]],radius=[0.],
                           currents={'a':[1.,0.]},top=1.,initial=[0.,1.],fs=1e6))
        v = 2*np.pi*1e6*1e-7*.001*.0004/.0001
        self.assertAlmostEqual(f([('a',(0,0),(.4,0))]),1-v)
        self.assertAlmostEqual(f([('a',(.4,0),(0,0))]),1+v)

    def test_overlapping_tracks(self):
        tracks = [Obj(net='A',layer='F.Cu',start=(0.,.5),end=(1.,.5),width=1.)]*2
        mesh = Obj(xyz=np.array([[[0.,0.,1.],[1.,0.,1.],[0.,1.,1.]]])*.001,nets=['A'])
        with patch('loss16w.load',return_value=Obj(tracks=tracks,vias=[])), \
             patch('loss16w.shape_board',return_value=(None,None,{},None,None,None)), \
             patch('loss16w.saved_fills',return_value=[]):
            rows = allocation(None,mesh,np.array([.005]))
        self.assertEqual([r['mW'] for r in rows],[5.,0.,0.])

    def test_shoulder(self):
        t = Track((20.,20.),(24.,20.),0,'A',.2)
        wall = [(sh.box(19,20.34,25,21),0,'B',0.)]
        self.assertEqual(grow([t],wall,{0:2.},2.,{'A'}),[t])
        result = grow([t],wall,{0:2.},2.,set())
        self.assertGreater(len(result),1)
        self.assertLess(result[-1].a[1],20.)

    def test_drill_moves_with_both_ends(self):
        ts = [Track((20.,20.),(24.,20.),0,'A',.2)]
        ts += [Track((22.,20.7),(22.,24.),z,'B',.2) for z in (0,1)]
        holes = [(22.,20.7,'B')]
        changed,vs = shove(ts,holes,{},{},{},None,{0:2.},set(),2.)
        self.assertNotEqual(holes,vs)
        self.assertEqual([t.a for t in changed[1:]],[vs[0][:2]]*2)

    def test_no_zone_mutation(self):
        seen = set()
        valid = {}
        for i in range(20):
            mode = next_mode(seen,valid,False)
            if not mode:
                break
            self.assertFalse(set(mode.split('+')) & {'compact','pour','quiet','plane'})
            self.assertNotIn(mode,seen)
            seen.add(mode)
            valid[mode] = [i,-i]

    def test_contact_recomputed(self):
        h = dict(slot=2,foil_um=35.,feed=3,sink=3,cooling=40.,sensitive_mm=None)
        xy = np.array([[10.,20.],[10.,21.],[40.,20.],[40.,21.]])
        cache = {}
        a = Network(Obj(Z=np.eye(4)),h,xy,cache=cache)
        b = Network(Obj(Z=2*np.eye(4)),h,xy,cache=cache)
        np.testing.assert_allclose(b.Z-a.Z,np.eye(4))
        c = Network(Obj(Z=np.eye(4)),h,xy+.1,cache=cache)
        self.assertEqual(cache['hits'],1)
        self.assertFalse(np.allclose(a.R,c.R))
