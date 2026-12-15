# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Run independent M1 acceptance gates. Prints SI values, fails on the first miss."""
import math
import tracemalloc
import numpy as np

import oracles
from electric import EPS0, Slab, refine, solve, workspace
from magnetic import partial, rectangle, workspace as magnetic_workspace
from strips import dc, pair, corners, squares

GRANT = 256 << 20


def check(label, value, control, tolerance):
    error = abs(value/control-1)
    print(f"{label:32s} {value:.10g} vs {control:.10g}  error {error:.3g}  limit {tolerance:g}", flush=True)
    if not error < tolerance:
        raise ArithmeticError(label)


def magnetic():
    nbs = oracles.nbs_bar()
    for broadside, gap, offset in ((False, 40e-6, 0.), (True, 40e-6, 0.),
                                    (False, 1e-6, 0.), (False, 40e-6, .003)):
        stack, (a, b) = pair(broadside, gap)
        b = b.move(0., offset)
        def box(s):
            z = stack.z[s.layer]
            return (s.start.x, s.end.x, s.start.y-s.width/2, s.start.y+s.width/2,
                    z-stack.thickness/2, z+stack.thickness/2)
        L = partial(stack, (a, b), grant=GRANT)
        check("NBS self", L[0, 0], nbs(box(a), box(a)), 1e-6)
        check(f"NBS mutual {broadside} {gap} {offset}", L[0, 1], nbs(box(a), box(b)), 1e-6)

    for gap, orders, graded in ((800e-6, (48, 80), False), (40e-6, (6, 10), True)):
        stack, (a, b) = pair(True, gap)
        b = b.move(.65, .001, -.002)
        low, high = [oracles.direct_volume(a, b, stack, n, graded=graded) for n in orders]
        check("volume reference stability", low, high, 1e-6)
        check(f"skew mutual {gap}", partial(stack, (a, b), grant=GRANT)[0, 1], high, 1e-5)

    low, high = [oracles.nested_loops(.01, .005, 100e-6, 35e-6, n) for n in (32, 48)]
    check("loop reference stability", low, high, .0002)
    check("closed rectangular loop", rectangle(corners(), 100e-6, 35e-6, grant=GRANT), high, .0002)


def electric():
    stack, (a, b) = squares()
    isolated, history = refine(stack, (a,), [(24, 24), (32, 32), (40, 40)],
                               grant=512 << 20, rtol=.001)
    print("square refinement", history, flush=True)
    # Mukhopadhyay & Majumdar, arXiv:0805.1462, comparison of unit plate results.
    check("published C / (4 pi eps0 side)", isolated.maxwell[0, 0]/(4*math.pi*EPS0*.01), .3667896, .001)
    for eps in (1., 4.):
        medium = Slab(0., .001, eps)
        sol, history = refine(stack, (a, b), [(12, 12), (16, 16), (20, 20)],
                              grant=GRANT, medium=medium, rtol=.006)
        print("plate refinement (change / tolerance, reciprocity)", history, flush=True)
        # Compare raw and extrapolated independent results. Last two uniform
        # meshes give a first-order edge-error estimate, not a rigorous bound.
        low, high = [oracles.plates(.01, .001, n, eps) for n in (32, 64)]
        check("Galerkin stability", low, high, .006)
        check(f"plate pair eps={eps}", sol.floating_F(0, 1), high, .006)
        check("vs extrapolated Galerkin", sol.floating_F(0, 1), 2*high-low, .006)


def transform():
    worst = dict(dc=0., loop=0., partial=0., charge=0., reciprocity=0., residual=0.)
    minimum = dict(L=1., C=1.)
    base = rectangle(corners(), 100e-6, 35e-6, grant=GRANT)
    for broad in (False, True):
        stack, strips = pair(broad)
        original = partial(stack, strips, grant=GRANT)
        solution, history = refine(stack, strips, [(30, 10), (36, 12), (42, 14)], grant=GRANT)
        print("strip refinement", broad, history, solution.maxwell[0], flush=True)
        for degrees in (0, 15, 30, 45, 75, 90):
            args = math.radians(degrees), .021, -.013
            loop = rectangle(tuple(p.move(*args) for p in corners()), 100e-6, 35e-6, grant=GRANT)
            a, b = (s.move(*args) for s in strips)
            drop = dc(stack, (a,), [('feed', 0)], [('feed', 1)], 1., 1.72e-8, GRANT)['drop_V']
            L = partial(stack, (a, b), grant=GRANT)
            result = solve(stack, (a, b), solution.shape, grant=GRANT)
            C = result.maxwell
            worst['dc'] = max(worst['dc'], abs(drop/(1.72e-8*.01/(100e-6*35e-6))-1))
            worst['loop'] = max(worst['loop'], abs(loop/base-1))
            worst['partial'] = max(worst['partial'], np.max(abs(L/original-1)))
            worst['charge'] = max(worst['charge'], np.max(abs(C/solution.maxwell-1)))
            worst['reciprocity'] = max(worst['reciprocity'], result.reciprocity)
            worst['residual'] = max(worst['residual'], result.residual)
            for name, mat in (('L', L), ('C', C)):
                minimum[name] = min(minimum[name], np.linalg.eigvalsh(mat)[0]/np.linalg.norm(mat))
    print("maximum errors", {k: float(v) for k, v in worst.items()})
    print("minimum relative eigenvalues", {k: float(v) for k, v in minimum.items()})
    for key, limit in zip(worst, (1e-6, .001, .001, .001, 1e-11, 1e-9), strict=True):
        if not worst[key] < limit:
            raise ArithmeticError(key)
    if min(minimum.values()) <= 2*np.finfo(float).eps:
        raise ArithmeticError("nonpositive energy")


def memory():
    # Incremental traced allocation. Excludes interpreter and untraced BLAS memory.
    stack, (a, b) = pair(True)
    skew = (a, b.move(.65, .001, -.002))
    for name, expected, evaluate in (
        ("charge", workspace(1176), lambda: solve(*pair(), (42, 14), grant=GRANT)),
        ("magnetic", magnetic_workspace(2, 48),
         lambda: partial(stack, skew, grant=GRANT, orders=(32, 48))),
    ):
        tracemalloc.start()
        try:
            evaluate()
            peak = tracemalloc.get_traced_memory()[1]
        finally:
            tracemalloc.stop()
        print(name, "traced peak bytes", peak, "estimate", expected)
        if not 0 < peak < expected <= GRANT:
            raise MemoryError(name)


if __name__ == "__main__":
    magnetic()
    electric()
    transform()
    memory()
    print("M1 qualification passed")
