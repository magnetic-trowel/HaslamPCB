# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Incremental assembly and uncertainty scheduling regressions."""
import unittest
import numpy as np
from mesh15g import Interactions,priorities,split,estimate
from mesh2 import Mesh,Copper,Contact,build
from energy15f import corrected,magnetic
from field12d import project
from refine15g import decision,objectives,optimistic
from shapely.geometry import LineString,box


class Adaptive(unittest.TestCase):
    def test_incremental(self):
        xyz = np.array([[[0.,0,0],[2,0,0],[2,.014,0]],
                        [[0,0,0],[2,-.014,0],[2,0,0]],
                        [[0.,2,0],[2,2,0],[2,3,0]]])*.001
        mesh = Mesh(xyz,np.ones(3),np.full(3,70e-6),(),(-1,)*3,('G',)*3)
        cache = Interactions()
        def check(hits,extra=1000):
            info = {}
            kernel,stage = cache.stage(mesh,1000+extra,1000,info)
            actual = kernel(mesh,stage)
            np.testing.assert_array_equal(actual,corrected(mesh,magnetic(mesh),{}))
            self.assertEqual(info['reused'],hits)
            cache.previous = stage
        check(0)
        check(3)
        mesh.xyz[:] = mesh.xyz[::-1].copy()
        check(3)
        mesh.thickness[0] *= .5
        check(1)
        mesh.xyz[0] += .001
        check(1)
        check(0,0)

    def test_ac_driven(self):
        contacts = [Contact(n,'X',0.,LineString([(x,.001),(x,.002)]))
                    for n,x in [('a',0.),('b',.005)]]
        mesh = build([Copper('X',0.,box(0,0,.005,.003))],contacts,span=.001)
        def observe(B,arms,area,dc,modes,model):
            from amr10 import indicators
            dc_features,h = indicators(mesh,B,arms,area,dc)
            ac = priorities(mesh,4e5,B,arms,area,dc,modes,model)
            self.assertTrue(np.any(ac>dc_features.max(axis=1)*h**2))
            child,share = split(mesh,ac,2*estimate(mesh),.65)
            self.assertGreater(len(child.xyz),len(mesh.xyz))
            self.assertGreater(share,0.)
            self.assertIsNone(split(mesh,ac,estimate(mesh),.65)[0])
        project(mesh,[[('a','b')]],4.2,{},observe=observe)

    def test_ambiguity(self):
        def level(loss):
            return dict(metrics=dict(loss_W=loss,max_C=70.,ripple_V=.1,headroom_A=1.,efficiency=.9),
                        transition=False,modes=['buck'])
        known = {'a':objectives(dict(loss_W=1.,max_C=69.,ripple_V=.09,headroom_A=2.,efficiency=.91))}
        history = [level(3.),level(2.)]
        self.assertEqual(decision(history,known)[0],'refine') # interval touches
        history.append(level(1.9))
        self.assertEqual(decision(history,known),('defer','a'))
        self.assertEqual(decision(history,known,certify=True)[0],'verify')
        history[-1]['modes'] = ['crossing']
        self.assertIsNone(optimistic(history))
        history[-1].update(modes=['buck'],transition=True)
        self.assertEqual(decision(history,known,exhausted=True)[0],'verify')

    def test_direct_witness_uses_only_case_bound(self):
        from unittest.mock import patch
        from refine15g import verify
        from pathlib import Path
        partial = dict(loss_W=2.,ripple_V=.1,max_C=70.,headroom_A=1.,efficiency=.9)
        better = dict(loss_W=1.,ripple_V=.09,max_C=69.,headroom_A=2.,efficiency=.91)
        with patch('refine15g.extract',return_value=dict(cycles=20,modes=20)), \
             patch('refine15g.simulate',return_value=[partial]) as simulate, \
             patch('refine15g.diagnostics',return_value={'flags':[]}) as checks:
            r = verify(Path('x'),{'model':{}},{'a':objectives(better)})
            self.assertEqual((r['action'],r['by']),('dominated','a'))
            self.assertEqual(simulate.call_count,1)
            checks.assert_not_called()
            tied = dict(better,headroom_A=1.)
            r = verify(Path('x'),{'model':{}},{'a':objectives(tied)})
            self.assertEqual(r['action'],'direct')
            self.assertEqual(simulate.call_count,3)
            checks.assert_called_once()
