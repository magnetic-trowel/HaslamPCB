# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from importlib.util import find_spec
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase,skipUnless
import numpy as np

available = find_spec('numba') and find_spec('haslam')
if available:
    from geometry7 import Design,Layout,render
    from optimize75 import neighborhood,hosts
    from shoot75 import alignment,verify


@skipUnless(available,'requires research dependencies')
class TestOptimization(TestCase):
    def test_modes(self):
        g = np.arange(12.).reshape(3,4)
        t = np.array([1e-8,1e-7,1e-6])
        m = SimpleNamespace(g=g,tau=t)
        n = SimpleNamespace(g=g[::-1]*np.array([1,-1,-1])[:,None],tau=t[::-1])
        np.testing.assert_allclose(alignment(m,n) @ g,n.g,atol=1e-12)
        with self.assertRaises(ValueError):
            alignment(m,SimpleNamespace(g=g[:2]))

    def test_window(self):
        for d in (Design(host_shift=1),Design(rail=.81),Design(return_width=.39)):
            with self.assertRaises(ValueError):
                render(d)
        trials = neighborhood() | hosts()
        self.assertEqual(len(set(map(render,trials.values()))),len(trials))

    def test_host_cache(self):
        cache = {}
        with TemporaryDirectory() as tmp:
            p = Path(tmp)/'control.kicad_pcb'
            p.write_text(render(neighborhood()['power']))
            initial = Layout(p,cache=cache)
            p.write_text(render(hosts()['near_power']))
            with self.assertRaises(ValueError):
                Layout(p,expected=initial.digest,cache=cache)
            new = Layout(p,cache=cache)
            fresh = Layout(p)
            self.assertFalse(np.allclose(initial.base.model.L,new.base.model.L,atol=1e-15))
            for name in ('R','L'):
                np.testing.assert_allclose(getattr(new.base.model,name),
                                           getattr(fresh.base.model,name),rtol=1e-6,atol=1e-14)

    def test_periodic(self):
        with TemporaryDirectory() as tmp:
            p = Path(tmp)/'anchor.kicad_pcb'
            p.write_text(render(neighborhood()['anchor']))
            self.assertLess(verify(Layout(p,cache={})),.01)
