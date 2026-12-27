# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import math
import unittest
from dataclasses import replace

import numpy as np

from coupling import matrices
from strips import Terminal, contacts, dc, pair

GRANT = 8 << 20
RHO = 1.72e-8  # haslam.materials.RHO_CU_OHM_MM converted to ohm m
R = RHO*.01/(100e-6*35e-6)


class CouponTests(unittest.TestCase):
    def test_rotations_and_polarity(self):
        for broadside in (False, True):
            stack, strips = pair(broadside)
            l0, c0 = matrices(stack, strips, eps_r=1, grant=GRANT, order=48)
            # Independent finite rectangular bar check (Hoer-Love, haslam.em.kernels.bar_mutual).
            self.assertAlmostEqual(l0[0, 0]*1e9, 10.999156, delta=.00001)
            for angle in (0, 15, 30, 45, 75, 90):
                with self.subTest(angle=angle, broadside=broadside):
                    a, b = (s.move(math.radians(angle), -.013, .011) for s in strips)
                    for sign in (-1, 1):
                        moved = (a, b if sign == 1 else b.reverse())
                        L, C = matrices(stack, moved, eps_r=1, grant=GRANT)
                        for matrix in (L, C):
                            np.testing.assert_allclose(matrix, matrix.T, rtol=1e-12, atol=0)
                            self.assertGreater(np.linalg.eigvalsh(matrix)[0], 0)
                        self.assertLess(C[0, 1], 0)
                        self.assertGreater(sign*L[0, 1], 0)
                        np.testing.assert_allclose(C, c0, rtol=1e-5, atol=0)
                        drive = np.array([1., -sign])
                        self.assertAlmostEqual((drive @ L @ drive)/(2*(l0[0, 0]-l0[0, 1])), 1, delta=1e-5)
                        self.assertEqual(len(set(contacts(stack, moved).values())), 4)
                    result = dc(stack, (a,), [('feed', 0)], [('feed', 1)], 2., RHO, GRANT)
                    self.assertAlmostEqual(result['drop_V']/(2*R), 1, delta=1e-10)
                    self.assertAlmostEqual(result['heat_W'], 4*R)

    def test_subdivision_and_parallel(self):
        stack, (a, b) = pair()
        mid = Terminal(.004, 0)
        pieces = (replace(a, end=mid), replace(a, name='tail', start=mid).reverse())
        series = dc(stack, pieces, [('feed', 0)], [('tail', 0)], 1., RHO, GRANT)
        np.testing.assert_allclose(series['currents_A'], [1., -1.])
        self.assertAlmostEqual(series['drop_V'], R)
        self.assertLess(series['residual_A'], 1e-12)
        parallel = dc(stack, (a, replace(b, net=a.net)), [('feed', 0), ('return', 0)],
                      [('feed', 1), ('return', 1)], 1., RHO, GRANT)
        self.assertAlmostEqual(parallel['drop_V'], R/2)
        self.assertAlmostEqual(parallel['heat_W'], R/2)

    def test_topology_and_budget(self):
        stack, strips = pair(gap=1e-6)
        for key, end in [('open', ('return', 1)), ('floating', ('feed', 1))]:
            with self.assertRaisesRegex(ValueError, key):
                dc(stack, strips, [('feed', 0)], [end], 1., RHO, GRANT)
        for gap in (0., -5e-6):
            with self.assertRaisesRegex(ValueError, 'short'):
                contacts(*pair(gap=gap))
        with self.assertRaises(MemoryError):
            matrices(stack, strips, eps_r=1, grant=1)
        with self.assertRaises(MemoryError):
            dc(stack, strips, [('feed', 0)], [('feed', 1)], 1., RHO, 1)
        with self.assertRaisesRegex(ValueError, 'parallel'):
            matrices(stack, (strips[0], strips[1].move(.1, dy=.01)), eps_r=1, grant=GRANT)

    def test_dielectric_scaling(self):
        vacuum = matrices(*pair(True), eps_r=1, grant=GRANT)[1]
        dielectric = matrices(*pair(True), eps_r=4, grant=GRANT)[1]
        np.testing.assert_allclose(dielectric, 4*vacuum, atol=0, rtol=1e-12)
