# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometry, conservation, convergence and failure paths for M2."""
import unittest
from dataclasses import replace
from unittest.mock import patch

import numpy as np
from shapely import affinity
from shapely.geometry import box, Polygon
from adapt2 import adaptive, adaptive_charge
from coupons2 import loops, over_plane, tee, trace, transition
from field2 import Dense, Unsupported, geometry, maxwell
from mesh2 import Contact, Copper, build, topology

GRANT = 128 << 20
LOADS = (("T1", "P1", .001),)


class GeometryTests(unittest.TestCase):
    def test_angle_and_aperture(self):
        for angle in (None, 0, 13.2, 31, 45, 65, 89.7):
            with self.subTest(angle=angle):
                cu, ports = over_plane(angle)
                m = build(cu, ports, span=.0009)
                original = sum(c.shape.area for c in cu)
                new = m.refine([0, 2, 4])
                self.assertAlmostEqual(geometry(new)[1].sum()/original, 1., places=12)
                for vertices, net in zip(new.xyz, new.nets):
                    if net == 'P':
                        self.assertLess(Polygon(vertices[:,:2]).difference(cu[1].shape).area, 1e-18)
                r = Dense(new, 0., grant=GRANT, loads=LOADS).solve("T0","P0")
                self.assertLess(r.kcl_A, 1e-10)
                self.assertLess(abs(r.balance_W), 1e-11)

    def test_rotated_assembly(self):
        cu, ports = over_plane(31)
        z = []
        for angle in (0, 19, 67):
            def turn(part):
                return replace(part, shape=affinity.rotate(part.shape, angle, origin=(0, 0)))
            m = build(list(map(turn, cu)), list(map(turn, ports)), span=.0006)
            v = Dense(m, 500e3, grant=GRANT, loads=LOADS).solve("T0","P0").voltage
            z.append(v['T0']-v['P0'])
        np.testing.assert_allclose(z, z[0], rtol=.01, atol=0)

    def test_split_net_is_open(self):
        m = build(*over_plane(31,open_slot=True), span=.001)
        with self.assertRaisesRegex(ValueError, "open"):
            Dense(m, 0., grant=GRANT, loads=LOADS).solve("T0","P0")
        cu, ports = over_plane()
        with self.assertRaisesRegex(ValueError, "short"):
            build(cu+[replace(cu[0], net="X")], ports, span=.001)

    def test_tee_split_and_merge(self):
        for f in (0, 500e3):
            volts = []
            for split in (False, True):
                mesh = build(*tee(split), span=.0006)
                response = Dense(mesh, f, grant=GRANT, loads=[("T1","T2",.003)]).solve("T0","T1")
                volts.append(list(response.voltage.values()))
            np.testing.assert_allclose(*volts, rtol=1e-10, atol=1e-12)

    def test_via_seam_and_short(self):
        cu, ports, vias = transition()
        middle = Copper("A", .0004, box(-.0006,-.0006,.0006,.0006))
        with self.assertRaisesRegex(ValueError, "short"):
            build(cu+[replace(middle, net="B")], ports, vias, span=.0006)
        m = build(cu+[middle], ports, vias, span=.0006)
        B, D, nodes = topology(m)
        self.assertGreater(D.shape[0], len(m.xyz)+len(ports))
        np.testing.assert_array_equal(np.asarray(D.sum(axis=0)), 0)
        op = Dense(m, 0., grant=GRANT)
        r = op.solve("A0","A1")
        self.assertLess(r.kcl_A, 1e-11)
        # Axial flux through the shell integrates to I times via length.
        self.assertAlmostEqual(abs(r.sheet_A_m[:,2] @ op.area), .0008, places=11)

    def test_pad_and_partial_contact(self):
        cu, ports = trace("A", 0., .002)
        pad = Contact("pad", "A", 0., box(.0004,-.0006,.0014,.0006))
        _, narrow = trace("A", 0., .0006)
        m = build([cu], [pad, narrow[1]], span=.00045)
        op = Dense(m, 100e3, grant=GRANT)
        self.assertTrue(any(x == 0 for x in m.pads))
        r = op.solve("pad","A1")
        self.assertLess(abs(r.balance_W), 1e-10)
        self.assertGreater(r.heat_W.sum(), 0.)
        self.assertEqual(r.heat_W[np.array(m.pads)==0].sum(), 0.)


class FieldTests(unittest.TestCase):
    def test_dc_without_charge_and_separate_gauges(self):
        m = build(*loops(), span=.0008)
        with patch("field2.kernel", side_effect=AssertionError):
            op = Dense(m, 0., grant=GRANT)
            self.assertEqual(len(op.gauges), 4)
            r = op.solve("A0","A1")
            np.testing.assert_array_equal(r.charge, 0.)
            self.assertAlmostEqual(r.heat_W.sum(), 1.72e-8*.004/(.0005*18e-6), places=12)

    def test_reciprocity_continuity_and_power(self):
        m = build(*loops(), span=.00065)
        op = Dense(m, 500e3, grant=GRANT, loads=[("A1","B1",.001),("C1","D1",.001)])
        ab, cd = op.solve("A0","B0"), op.solve("C0","D0")
        transfer = ab.voltage['C0']-ab.voltage['D0']
        self.assertGreater(abs(transfer), 1e-5)
        self.assertLess(abs(transfer-cd.voltage['A0']+cd.voltage['B0']), 1e-12)
        self.assertLess(abs(ab.balance_W), 1e-12)
        residual = (op.D @ ab.current)[op.nodes]+1j*op.w*ab.charge
        self.assertLess(np.max(abs(residual)), 1e-11)
        x, y = np.random.default_rng(2).normal(size=(2,op.matrix.shape[0]))
        self.assertAlmostEqual(x @ op.apply(y), op.apply(x,transpose=True) @ y, places=10)
        self.assertGreater(np.linalg.eigvalsh(op.L)[0], 0.)
        self.assertGreater(op.resonance_floor_Hz, 3*op.f)

    def test_capacitive_transfer_in_open_pair(self):
        a,p = trace('A',0,.0006)
        b,q = trace('B',.0004,.0006)
        m = build([a,b],p+q,span=.0008)
        _, C, _ = maxwell(m, grant=GRANT, eps_r=3.)
        _, air, _ = maxwell(m, grant=GRANT)
        np.testing.assert_allclose(C, 3*air, rtol=1e-10, atol=0)
        self.assertLess(C[0,1], 0)
        op = Dense(m, 500e3, grant=GRANT, eps_r=3.)
        r = op.solve("A0","B0",amps=1e-6)
        v = r.voltage['A0']-r.voltage['B0']
        expected = np.array([1,-1]) @ np.linalg.solve(C,[1,-1])
        self.assertAlmostEqual(-v.imag*op.w/1e-6/expected, 1., places=6)

    def test_statuses(self):
        m = build(*over_plane(),span=.001)
        def run(**kw):
            return adaptive(m,500e3,("T0","P0"),{},loads=LOADS,**kw)
        self.assertEqual(run(grant=1)["state"], "memory_bound")
        self.assertEqual(adaptive_charge(m,grant=1)["state"], "memory_bound")
        self.assertEqual(run(grant=GRANT,levels=2)["state"], "unresolved")
        self.assertEqual(run(grant=GRANT,edge_s=1e-11)["state"], "unsupported")
        with self.assertRaisesRegex(Unsupported,"thickness"):
            Dense(m, 100e6, grant=GRANT)
        with self.assertRaisesRegex(Unsupported,"resonance"):
            Dense(m, 8e6, grant=GRANT, eps_r=400.)
        out = run(grant=GRANT)
        self.assertEqual(out["state"], "converged")
        self.assertGreaterEqual(len(out["levels"]), 3)
        for row in out["levels"][-2:]:
            self.assertLess(max(row["ratios"].values()), 1.)
