# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Fast invariants. Run qualify.py for the independent M1 comparisons."""
import math
import unittest
from dataclasses import replace
from unittest.mock import patch

import numpy as np

from electric import EPS0, Interface, Slab, refine, solve
from magnetic import partial, rectangle
from strips import Terminal, corners, squares, pair, dc

GRANT = 64 << 20


class MagneticTests(unittest.TestCase):
    def test_partition(self):
        stack, (a, b) = pair()
        mid = Terminal(.003, 0.)
        parts = (replace(a, end=mid), replace(a, name='tail', start=mid).reverse(), b)
        L = partial(stack, parts, grant=GRANT)
        T = np.array([[1, 0], [-1, 0], [0, 1]])
        np.testing.assert_allclose(T.T @ L @ T, partial(stack, (a, b), grant=GRANT), atol=1e-16, rtol=1e-5)

    def test_skew_order_and_sign(self):
        stack, (a, b) = pair(True, .0008)
        c = replace(b.move(.65, .001, -.002), width=80e-6)
        L = partial(stack, (a, c), grant=GRANT)
        self.assertGreater(L[0, 1], 0)
        reversed_L = partial(stack, (c.reverse(), a), grant=GRANT)
        self.assertAlmostEqual(reversed_L[0, 1]/L[0, 1], -1, delta=1e-8)
        self.assertEqual(partial(stack, (a, b.move(math.pi/2)), grant=GRANT)[0, 1], 0)
        with self.assertRaises(ArithmeticError):
            partial(stack, (a, c), grant=GRANT, orders=(4, 6), rtol=1e-9)

    def test_miter(self):
        loop = corners()
        L = rectangle(loop, 100e-6, 35e-6, grant=GRANT)
        self.assertAlmostEqual(rectangle(loop[::-1], 100e-6, 35e-6, grant=GRANT)/L, 1)
        scaled = [Terminal(3*p.x, 3*p.y) for p in loop]
        self.assertAlmostEqual(rectangle(scaled, 300e-6, 105e-6, grant=GRANT)/L, 3)
        with self.assertRaises(ValueError):
            rectangle((*loop[:3], loop[0]), 100e-6, 35e-6, grant=GRANT)


class ChargeTests(unittest.TestCase):
    def test_ports_and_reference(self):
        stack, (a, b) = squares()
        sol = solve(stack, (a, b), (6, 6), grant=GRANT)
        C = sol.maxwell
        self.assertLess(sol.residual, 1e-12)
        self.assertLess(sol.reciprocity, 1e-12)
        self.assertLess(C[0, 1], 0)
        self.assertGreater(C[0].sum(), 0)
        self.assertAlmostEqual(sol.floating_F(0, 1)/((C[0, 0]-C[0, 1])/2), 1.)
        self.assertGreater(C[0, 0], sol.floating_F(0, 1))
        tied = solve(stack, (a, replace(b, net=a.net)), (6, 6), grant=GRANT)
        self.assertAlmostEqual(tied.maxwell[0, 0]/C.sum(), 1.)
        np.testing.assert_allclose(sol.panel_charge.reshape(2, 36, 2).sum(axis=1), C, atol=1e-25)
        with self.assertRaises(ValueError):
            sol.floating_F(1, 1)

    def test_images(self):
        stack, (a, b) = squares()
        def cap(medium):
            return solve(stack, (a, b), (4, 4), grant=GRANT, medium=medium).maxwell
        vacuum = cap(Interface())
        np.testing.assert_allclose(cap(Slab(0, .001, 1)), vacuum, rtol=1e-12, atol=0)
        single = solve(stack, (a,), (6, 6), grant=GRANT).maxwell
        on_plane = solve(stack, (a,), (6, 6), grant=GRANT, medium=Interface(0, 1, 4))
        self.assertAlmostEqual(on_plane.maxwell[0, 0]/single[0, 0], 2.5)
        self.assertGreater(cap(Interface(-.001, 4, 1))[0, 0], vacuum[0, 0])
        np.testing.assert_allclose(cap(Interface(.0005, 4, 1)), cap(Interface(.0005, 1, 4))[::-1, ::-1],
                                   atol=0, rtol=1e-11)
        with self.assertRaises(ValueError):
            cap(Slab(0, .002, 4))

    def test_parallel_plate_limit(self):
        ratios = []
        for d in (1e-4, 1e-5, 1e-6):
            sol = solve(*squares(d), (12, 12), grant=GRANT)
            ratios.append(sol.floating_F(0, 1)*d/(EPS0*1e-4))
        self.assertTrue(ratios[0] > ratios[1] > ratios[2] > 1)
        self.assertLess(ratios[2]-1, .001)

    def test_refine(self):
        with self.assertRaises(ArithmeticError):
            refine(*squares(), [(2, 2), (4, 4), (6, 6)], grant=GRANT, rtol=.0001)
        with self.assertRaises(ValueError):
            refine(*squares(), [(4, 4)]*3, grant=GRANT)
        result, history = refine(*squares(), [(8, 8), (12, 12), (16, 16)], grant=GRANT, rtol=.02)
        self.assertEqual(len(history), 3)
        self.assertEqual(result.shape, (16, 16))

    def test_budget_before_assembly(self):
        stack, strips = pair()
        with patch('electric._panels', side_effect=AssertionError), patch(
                'magnetic._term', side_effect=AssertionError), patch('strips.contacts', side_effect=AssertionError):
            with self.assertRaises(MemoryError):
                solve(stack, strips, (1000000, 1000000), grant=GRANT)
            with self.assertRaises(MemoryError):
                partial(stack, strips, grant=1)
            with self.assertRaises(MemoryError):
                rectangle(corners(), 100e-6, 35e-6, grant=1)
            with self.assertRaises(MemoryError):
                dc(stack, strips, [('feed', 0)], [('feed', 1)], 1., 1.72e-8, 1)
