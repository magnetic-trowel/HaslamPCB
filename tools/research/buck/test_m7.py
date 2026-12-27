# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometry and host regression cases. Full controls live in verify7."""
from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase,skipUnless
import numpy as np

available = find_spec('numba') and find_spec('haslam')
if available:
    from geometry7 import Design,Layout,PORT_KEY,render,inspect,digest,compose,partition
    from adjoint7 import costs,adjoints
    from search7 import proposals
    from rank7 import hull
    from verify7 import equivalent


@skipUnless(available,'requires research dependencies')
class GeometryTests(TestCase):
    def test_manufacturing(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'board.kicad_pcb'
            for d,n in [(Design(),2),(Design(route='double',via=.45),4),
                        (Design(route='front'),0),(Design(angle=90,x=8.15),2)]:
                path.write_text(render(d))
                self.assertEqual(inspect(path),n)
            for d in [Design(angle=90),Design(width=.1),Design(route='double')]:
                with self.assertRaises(ValueError):
                    path.write_text(render(d))
                    inspect(path)
            self.assertEqual(Design(x=8.003).snap().x,8.)

    def test_identity(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp)/'board.kicad_pcb'
            path.write_text(render(Design()))
            before = digest(path)
            with self.assertRaises(ValueError):
                Layout(path,ports=PORT_KEY[::-1])
            path.write_text(render(Design(width=.55)))
            with self.assertRaises(ValueError):
                Layout(path,expected=before)
            host = partition(path,.9,True)
            with self.assertRaises(ValueError):
                compose(host,host)

    def test_adjoint(self):
        rng = np.random.default_rng(709)
        a = np.eye(6)+.1j*rng.normal(size=(6,6))
        direction = rng.normal(size=(6,6))+1j*rng.normal(size=(6,6))
        for h in (1e-5,1e-6):
            expected = (costs(a+h*direction)-costs(a-h*direction))/(2*h)
            np.testing.assert_allclose(adjoints(a)(direction),expected,rtol=1e-6)

    def test_equal_budget(self):
        for method in ('coordinate','random'):
            seen = set()
            def trial(d):
                seen.add(d)
                return dict(status='feasible',objectives=[.35,90.,1.,19])
            proposals(method,trial,7)
            self.assertEqual(len(seen),7)

    def test_uncertain_over_mesh(self):
        a,b = [dict(checks=dict(C1_rms_A=(v,v-.005,v+.005,.8,11.)),
                    objectives=[.37,92.,1.,19]) for v in (.78,.81)]
        self.assertEqual(hull([a,b])['status'],'unresolved')
        self.assertTrue(equivalent([[1e-7,.0003]]))
        self.assertFalse(equivalent([[.001,.0003]]))
