# SPDX-License-Identifier: GPL-3.0-or-later
"""place.state._overlaps: the sweep gives exactly the pairs of the dense all-pairs test, in its order, with memory
that grows with the rectangles and their real candidates rather than with n^2."""
import tracemalloc

import numpy as np

from haslam.place.state import _overlaps


def _dense(rects):
    """The all-pairs test the sweep replaces (open sets; pairs a < b in row-major order)."""
    if len(rects) < 2:
        return []
    R = np.asarray(rects, dtype=np.int64)
    ox = np.minimum(R[:, None, 1], R[None, :, 1]) > np.maximum(R[:, None, 0], R[None, :, 0])
    oy = np.minimum(R[:, None, 3], R[None, :, 3]) > np.maximum(R[:, None, 2], R[None, :, 2])
    a, b = np.nonzero(np.triu(ox & oy, 1))
    return list(zip(a.tolist(), b.tolist()))


def _random_rects(rng, n, span, size):
    i0 = rng.integers(-5, span, n)
    j0 = rng.integers(-5, span, n)
    w = rng.integers(-2, size, n)       # some empty or inverted, as a grid rectangle can be
    h = rng.integers(-2, size, n)
    return [(int(a), int(a + c), int(b), int(b + d)) for a, b, c, d in zip(i0, j0, w, h)]


def test_sweep_equals_the_dense_test_on_random_sets():
    rng = np.random.default_rng(0)
    for _ in range(2000):
        n = int(rng.integers(0, 80))
        rects = _random_rects(rng, n, int(rng.integers(1, 60)), int(rng.integers(1, 25)))
        assert _overlaps(rects) == _dense(rects)


def test_sweep_equals_the_dense_test_with_ties_and_shared_edges():
    rects = [(0, 4, 0, 4), (0, 4, 0, 4), (4, 8, 0, 4), (0, 4, 4, 8), (3, 5, 3, 5), (2, 2, 0, 9), (0, 9, 6, 6),
             (-3, 1, -3, 1), (1, 3, 1, 3), (0, 100, 1, 2)]
    assert _overlaps(rects) == _dense(rects)


def _peak(n, rng):
    span = int(4 * np.sqrt(n))           # a fixed density: about the same candidates per rectangle at every n
    rects = _random_rects(rng, n, span, 6)
    tracemalloc.start()
    _overlaps(rects)
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    return peak


def test_memory_grows_about_linearly_with_n():
    # 4x the rectangles at the same density: linear memory grows ~4x, the dense test 16x
    rng = np.random.default_rng(1)
    small, large = _peak(20_000, rng), _peak(80_000, rng)
    assert large < 8 * small
