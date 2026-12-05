# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Raster lookups round to the nearest cell centre the same way at both edges: a point more
than half a cell outside the raster is off it, on the low side as on the high side
(int() truncates toward zero and let up to 1.5 cells through below the low edge)."""
import math
from types import SimpleNamespace

import numpy as np
import pytest

from haslam.physics import jit
from haslam.physics.boardview import BoardView

X0, Y0, RES, NX, NY = 2.0, -3.0, 0.5, 4, 3
# offsets in cells from the low edge's centre (cell 0) and from the high edge's centre (cell NX-1)
LOW = [(-1.49, None), (-0.51, None), (-0.49, 0), (0.0, 0), (0.49, 0)]
HIGH = [(1.49, None), (0.51, None), (0.49, NX - 1), (0.0, NX - 1), (-0.49, NX - 1)]


def _cases():
    for off, cell in LOW:
        yield X0 + off * RES, cell
    for off, cell in HIGH:
        yield X0 + (NX - 1 + off) * RES, cell


def _kernels():
    ks = [jit.PY]
    try:
        import numba  # noqa: F401
    except ImportError:
        return ks
    return ks + [jit.nb()]


@pytest.mark.parametrize('K', _kernels(), ids=lambda k: 'nb' if k is not jit.PY else 'py')
def test_kernel_lookup_both_edges_alike(K):
    H = np.arange(NX * NY, dtype=float).reshape(NY, NX)
    y = Y0 + RES                               # row 1
    for x, cell in _cases():
        idx = K.lookup(H, X0, Y0, RES, x, y)
        assert idx == (-1 if cell is None else NX + cell), x
        assert K.h_at(H, X0, Y0, RES, x, y) == (math.inf if cell is None else H[1, cell])
    # and along y
    for off, row in [(-1.49, None), (-0.51, None), (-0.49, 0), (NY - 1 + 0.49, NY - 1), (NY - 1 + 0.51, None)]:
        idx = K.lookup(H, X0, Y0, RES, X0, Y0 + off * RES)
        assert idx == (-1 if row is None else row * NX), off


def test_boardview_lookups_both_edges_alike():
    H = np.arange(NX * NY, dtype=float).reshape(NY, NX)
    N = np.zeros((NY, NX), np.int32)
    L = np.arange(NX * NY, dtype=np.int32).reshape(NY, NX)
    bv = SimpleNamespace(_hraster={1: (X0, Y0, RES, H, N), -1: (X0, Y0, RES, H, N)},
                         _plane_nets=['GND'], cover={'F.Cu': N}, cover_grid=(X0, Y0, RES, NX, NY),
                         zone_labels=lambda layer: (L, ['GND']))
    y = Y0 + RES
    for x, cell in _cases():
        on = cell is not None
        assert BoardView.h_ref(bv, 1, x, y) == (H[1, cell] if on else math.inf), x
        assert BoardView.plane_net(bv, 1, x, y) == ('GND' if on else None), x
        assert BoardView.zone_piece(bv, 'F.Cu', x, y) == (L[1, cell] if on else -1), x
        assert bool(BoardView.covers(bv, 'GND', 'F.Cu', x, y)) == on, x
