# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from unittest import TestCase
import numpy as np
from amr10 import adaptive,predictor,indicators
from mesh2 import build,topology
from coupons2 import transition,over_plane
from prism import extrude
from diffusion import reduce
from field2 import geometry

F = [0,1e5,1e7]
BAND = 30e6
LIMIT = 256<<20


class LocalRefinement(TestCase):
    def test_sparse_predictor(self):
        mesh = build(*transition(),span=.0006)
        drives = [[('A0','A1')]]
        b,arms,area,i = predictor(mesh,drives,BAND,LIMIT,4.2)
        args,_ = extrude(mesh,drives,1,band=BAND,eps_r=4.2,grant=LIMIT,assembly=True)
        expected = reduce(*args)
        np.testing.assert_allclose(i,expected.dc,atol=1e-11)
        features,_ = indicators(mesh,b,arms,area,i)
        self.assertTrue((features.max(axis=0)>0).all())

    def test_cache_and_conservation(self):
        mesh = build(*over_plane(31,victim=True),span=.001)
        drives = [[('T0','T1'),('P1','P0')],[('V0','V1'),('P1','P0')]]
        r = adaptive(mesh,drives,F,band=BAND,levels=3,grant=LIMIT)
        self.assertEqual(len(r.history),3)
        self.assertEqual(r.status,'budget')
        self.assertGreater(r.history[2]['components'],0)
        self.assertAlmostEqual(geometry(mesh)[1].sum(),geometry(r.mesh)[1].sum(),places=15)
        args,_ = extrude(r.mesh,drives,1,band=BAND,grant=LIMIT,eps_r=4.2,assembly=True)
        oracle = reduce(*args)
        np.testing.assert_allclose(r.field.ports.impedance(F),oracle.ports.impedance(F),atol=1e-10)
        np.testing.assert_allclose(args[2] @ r.field.dc,args[3],atol=1e-11)
        self.assertTrue(all(s['faces']>s['before'] for s in r.history))

    def test_bounds(self):
        mesh = build(*transition(),span=.0006)
        drives = [[('A0','A1')]]
        with self.assertRaises(ValueError):
            adaptive(mesh,drives,[2*BAND],band=BAND)
        with self.assertRaises(MemoryError):
            adaptive(mesh,drives,F,band=BAND,face_limit=len(mesh.xyz))
        a = adaptive(mesh,drives,F,band=BAND,levels=2,rtol=.99)
        self.assertEqual(a.status,'budget')
        b = adaptive(mesh,drives,F,band=BAND,levels=4,rtol=.99)
        self.assertEqual(b.status,'stable')
        self.assertEqual(len(b.history),3)
