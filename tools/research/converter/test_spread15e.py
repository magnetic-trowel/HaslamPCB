# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Check geometry invariants and the sparse prepass with analytic test sheets."""
import unittest
import numpy as np
from shapely.geometry import box,LineString,Polygon
from board15 import Return
from mesh2 import Copper,Contact,build
from adaptive15e import adapt,estimate
from spread15e import wings,mutations
from broad15b import field_options
from pipeline15b import tasks


class Spread(unittest.TestCase):
    def test_wings(self):
        bus = Return('GND','B.Cu',[(12,13),(68,13),(68,15),(12,15)],{'A':(40,14)},'A')
        for level in [2,48]:
            large = wings(bus,level)
            self.assertEqual(bus.sites,large.sites)
            self.assertTrue(Polygon(large.outline).covers(Polygon(bus.outline)))
            self.assertTrue(box(11,11,69,59).covers(Polygon(large.outline)))
        with self.assertRaises(ValueError):
            wings(bus,0)

    def test_mutations(self):
        score = dict(loss_W=2.,ripple_V=.1,max_C=75.,headroom_A=2.)
        original = dict(model=dict(kind='four'),distribution_bus={},screen=score,name='original')
        pool = dict(original=original,child=dict(original,name='child',parent='original',spread_mm=48))
        self.assertEqual(list(mutations(pool,['original','child'])),[('original',6.),('original',16.),('original',3.)])
        for mode in ['on','off']:
            routing = dict(incremental='spread',pours=mode)
            proposals = list(tasks(None,[original['model']],0,10,1,123,routing,pool))
            self.assertEqual(sum('extension' in t[-1] for t in proposals),0 if mode=='off' else 3)
            self.assertNotIn('extension',routing)

    def test_sparse_refinement(self):
        region = box(0,0,.02,.01)
        copper = [Copper('A',0.,region,.035e-3)]
        terminals = [Contact(ref,'A',0.,LineString([(x,.004),(x,.006)]))
                     for ref,x in [('P',0.),('N',.02)]]
        factory = lambda pitch: build(copper,terminals,span=pitch*.001)
        drives = [[('P','N')]]
        mesh,history = adapt(factory,drives,64e6,256<<20,3.,levels=2)
        self.assertGreater(len(history),1)
        self.assertLessEqual(estimate(mesh),256<<20)
        self.assertGreater(history[-1]['faces'],history[0]['faces'])
        x,y,z = mesh.xyz.transpose(1,0,2)
        self.assertAlmostEqual(np.linalg.norm(np.cross(y-x,z-x),axis=1).sum()/2,region.area)
        with self.assertRaises(MemoryError):
            adapt(factory,drives,64e6,32<<20,3.)

    def test_mesh_replay(self):
        self.assertEqual(field_options({}),{})
        rec = dict(spread_mm=8.,span_mm=3.5,adaptive=True)
        self.assertEqual(field_options(rec),dict(adaptive=True,span=3.5,grant=4<<30,resolved_mm=0.))
