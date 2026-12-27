# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later


from importlib.util import find_spec
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase,skipUnless
import numpy as np

available = find_spec('haslam') and find_spec('numba')
if available:
    from dataclasses import replace
    from update83 import Anchor,direct
    from layout83 import family,inspect,load_mesh,PORTS
    from bench83 import frontier,oracle,direction,objectives,candidates
    from bridge83 import pair
    from edge8 import route,variant,mesh_route


@skipUnless(available,'requires research dependencies')
class IncrementTests(TestCase):
    def test_changed_mesh(self):
        m,d = mesh_route(route('plane'),.7)
        a = Anchor(m,d)
        finer = m.refine([0,10])
        edited,_ = mesh_route(variant('plane'),.7)
        changed = replace(m,sheet=m.sheet*1.15)
        rev = replace(m,xyz=m.xyz[:,::-1].copy())
        for other in (m,finer,edited,changed,rev,m):
            v,stats = a.trial(other)
            np.testing.assert_allclose(v,direct(other,d),rtol=1e-8,atol=1e-10)
            if other is m:
                self.assertEqual(stats['removed']+stats['inserted'],0)
                self.assertEqual(stats['retained'],stats['faces'])
            if other is finer:
                self.assertGreater(stats['inserted'],0)
                self.assertGreater(stats['removed'],0)
        with self.assertRaises(ValueError):
            Anchor(m,d,(1e6,))

    def test_placements(self):
        with TemporaryDirectory() as tmp:
            f = Path(tmp)/'layout.kicad_pcb'
            for seed in (0,4):
                boards = family(seed)
                self.assertGreaterEqual(len(set(boards[0].widths)),3)
                for j in (0,3):
                    b = boards[j]
                    f.write_text(b.render())
                    inspect(f)
                    m = load_mesh(f)
                    if not j:
                        a = Anchor(m,PORTS)
                    z,s = a.trial(m)
                    self.assertGreater(s['reused'],0)
                    ref = direct(m,PORTS)
                    np.testing.assert_allclose(z,ref,rtol=1e-7,atol=1e-10)
                    np.testing.assert_allclose(objectives(z),objectives(ref),rtol=1e-8)

    def test_dominance(self):
        v = np.array([[1,1],[3,0],[1,1],[2,2],[4,0]])
        self.assertEqual(frontier(v),{0,1,2})
        self.assertEqual(frontier(v),oracle(v))
        self.assertEqual(candidates(v,np.zeros(2)),oracle(v))
        self.assertIn(3,candidates(v,np.full(2,.4)))
        with self.assertRaises(ValueError):
            candidates(v,np.array([0,-.1]))
        with self.assertRaises(ValueError):
            frontier([[1,np.nan]])
        a = np.ones((7,4))
        a[1:,0] = 2
        b = a.copy()
        b[2,0] = .8
        self.assertEqual(direction(a,b)['all']['correct'],[5,0,0,0])

    def test_bridge(self):
        from field2 import geometry
        a,b,_ = pair()
        np.testing.assert_array_equal(a.xyz,b.xyz[:len(a.xyz)])
        self.assertAlmostEqual(geometry(b)[1].sum()-geometry(a)[1].sum(),.48e-6,places=15)
