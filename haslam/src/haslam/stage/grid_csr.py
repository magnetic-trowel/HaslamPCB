# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional fast path for large eight-neighbour copper grids."""
import math

import numpy as np
from numba import njit


@njit(cache=True)
def build(index, flat, cost):
    # Emit neighbours in row-major order, matching the sorted columns of
    # COO.tocsr(). Identical tie-breaking matters during negotiated routing.
    ny, nx = index.shape
    n = len(flat)
    ptr = np.empty(n + 1, np.int32)
    columns = np.empty(8 * n, np.int32)
    data = np.empty(8 * n, np.float64)
    k = 0
    for i in range(n):
        ptr[i] = k
        y, x = divmod(flat[i], nx)
        for yy in range(max(0, y - 1), min(ny, y + 2)):
            for xx in range(max(0, x - 1), min(nx, x + 2)):
                j = index[yy, xx]
                if j < 0 or j == i:
                    continue
                w = 1.0 if x == xx or y == yy else math.sqrt(2.0)
                if cost is not None:
                    w = w * 0.5 * (cost[y, x] + cost[yy, xx])
                columns[k] = j
                data[k] = w
                k += 1
    ptr[n] = k
    return data[:k], columns[:k], ptr
