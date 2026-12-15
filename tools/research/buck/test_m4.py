# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Small regression cases. Run qualify4.py for the independent sweeps."""
import unittest
from unittest.mock import patch
import numpy as np
from control4 import coupon, termination, GRANT, BAND
from coupons2 import over_plane
from fast4 import Panels, Reuse
from field2 import Dense, Unsupported
from mesh2 import build
from passive4 import project
from qualify4 import passive


class ProjectionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mesh,cls.drive,cls.probes = coupon("plane")
        cls.model = project(cls.mesh,grant=GRANT,band=BAND)

    def test_congruence(self):
        m = self.model
        passive(m)
        self.assertLess(m.stats['order'],m.stats['full'])
        self.assertEqual(m.names,tuple(p.name for p in self.mesh.electrodes))
        self.assertEqual(set(m.losses),set(self.mesh.nets))
        self.assertGreater(np.linalg.eigvalsh(m.R)[0],0)
        self.assertGreater(np.linalg.eigvalsh(m.L)[0],0)

    def test_port_matrix(self):
        # Excite all pins against one return, including the external return
        # and receiver. Each solver reuses exactly the same terminations.
        f = 2.375e6
        loads = termination('plane',1)
        ref = Dense(self.mesh,f,grant=GRANT,loads=[(a,b,1/y) for a,b,y in loads])
        pins = [n for n in self.model.names if n!='P0']
        expected,actual = [],[]
        for pin in pins:
            r = ref.solve(pin,'P0')
            s = self.model.solve(f,(pin,'P0'),loads)
            for v,rows in ((r.voltage,expected),(s.voltage,actual)):
                rows.append([v[n]-v['P0'] for n in pins])
            for net,heat in s.copper.items():
                target = sum(r.heat_W[np.array(self.mesh.nets)==net])
                self.assertAlmostEqual(heat,target,delta=max(1e-9,.01*target))
        np.testing.assert_allclose(actual,expected,atol=1e-6,rtol=.01)
        np.testing.assert_allclose(actual,np.transpose(actual),atol=1e-10)
        self.assertGreater(np.linalg.eigvalsh(np.real(actual))[0],0.)

    def test_dc_and_open(self):
        m = self.model
        with self.assertRaisesRegex(ValueError,'open'):
            m.solve(0,self.drive)
        for f in (0.,.1,1e3,1e6):
            s = m.solve(f,self.drive,termination('plane',2),amps=1+2j)
            self.assertLess(abs(s.balance),1e-9)
            self.assertLess(s.residual,1e-9)
            self.assertGreater(min(s.copper.values()),-1e-14)
        split = build(*over_plane(31,open_slot=True),span=.0009)
        with self.assertRaisesRegex(ValueError,'open'):
            project(split,grant=GRANT,band=BAND).solve(0,self.drive,[('T1','P1',1000.)])

    def test_limits(self):
        with self.assertRaises(MemoryError):
            project(self.mesh,band=BAND,grant=1)
        with self.assertRaises(Unsupported):
            project(self.mesh,band=BAND,grant=GRANT,edge_s=4e-9)
        with self.assertRaises(Unsupported):
            self.model.solve(BAND+1,self.drive)
        with self.assertRaises(ValueError):
            self.model.solve(1e3,self.drive,[('T0','P0',-1)])
        with self.assertRaises(MemoryError):
            project(self.mesh,band=BAND,grant=GRANT,method='fft',spacing=1e-12)

    def test_accelerators(self):
        m = self.mesh
        x = np.random.default_rng(9).normal(size=(len(m.xyz),2))
        dense = Panels(m,'dense',GRANT)
        for method in ('tree','fft'):
            cache = Reuse()
            with patch('fast4.kernel',side_effect=AssertionError):
                a = Panels(m,method,GRANT,cache)
                b = Panels(m,method,GRANT,cache)
            self.assertGreater(cache.hits,0)
            for key in ('electric','magnetic'):
                ref = getattr(dense,key)(x)
                observed = getattr(a,key)(x)
                self.assertLess(np.linalg.norm(observed-ref)/np.linalg.norm(ref),.005)
                np.testing.assert_allclose(observed,getattr(b,key)(x),rtol=1e-10)
                np.testing.assert_allclose(x.T @ observed,observed.T @ x,atol=1e-7)
