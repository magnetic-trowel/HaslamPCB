# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

import unittest
import numpy as np
import shapely as sh

from haslam.optimization import CoverageError
from haslam.physics.pipeline import Model, Observation, Physics
from haslam.physics.surface_mesh import Copper, Contact, build
from haslam.stage.study import Study


class PhysicsContract(unittest.TestCase):
    def test_incomplete_or_ambiguous_provider_fails_closed(self):
        def make(rows):
            return Model('solver',lambda *_:rows,('watts',),('cells',))
        good = make([Observation({'watts':1.},{'cells':12})])
        trace = {}
        for models in [(),(good,good),(make([]),),
                       (make([Observation({'watts':1.},{'faces':8})]),),
                       (make([Observation({'changed':1.},{'cells':8})]),),
                       (make([Observation({'watts':np.nan},{'cells':8})]),)]:
            with self.subTest(models=models), self.assertRaises((CoverageError,ValueError)):
                Physics(models,('solver',)).solve(None,None,trace)
            self.assertFalse(trace['complete'])
        with self.assertRaises(CoverageError):
            Physics((good,),('solver','thermal')).solve(None,None,trace)
        with self.assertRaises(CoverageError):
            Physics((good,),('solver',)).augment(None,None,[{'watts':0}],trace)
        self.assertFalse(trace['complete'])
        with self.assertRaises(CoverageError):
            Study({},(1.,),(),(),()).run({'a':(None,None)},None,generations=0,
                                          trace=trace,require_models=('solver',))
        self.assertFalse(trace['complete'])

    def test_etched_terminal_islands_do_not_short_the_gap(self):
        pad = sh.MultiPolygon([sh.box(.001,.001,.002,.002),sh.box(.003,.001,.004,.002)])
        mesh = build([Copper('n',0,sh.box(0,0,.005,.003))],[Contact('p','n',0,pad)],
                     span=.001,repair_seams=True)
        actual = sh.union_all(sh.polygons(mesh.xyz[np.array(mesh.pads)==0,:,:2]))
        self.assertLess(actual.symmetric_difference(pad).area,1e-16)
