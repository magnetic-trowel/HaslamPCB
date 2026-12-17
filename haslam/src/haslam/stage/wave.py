# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Implicit multilayer Dijkstra. No sparse edge arrays or per-terminal graph copies."""
from heapq import heappop, heappush
import math

import numpy as np
from numba import njit


@njit(cache=True)
def nearest(allowed, via, costs, penalty, seeds, target):
    """Minimize travel plus a nonnegative terminal cost. Inf denotes a nonterminal."""
    layers, ny, nx = allowed.shape
    plane = ny * nx
    pred = np.full(allowed.size, -1, np.int64)
    dist = np.full(allowed.size, np.inf)
    heap = [(0., np.int64(-1))]
    heap.pop()
    for q in seeds:
        dist[q] = 0.
        heappush(heap, (0., np.int64(q)))
    best, end = np.inf, -1
    while heap:
        d, q = heappop(heap)
        if d >= best:
            break
        if d > dist[q]:
            continue
        if d + target[q] < best:
            best, end = d + target[q], q
        l, f = divmod(q, plane)
        y, x = divmod(f, nx)
        c = costs[l, y, x]
        for j in range(9 + (layers if via[y, x] else 0)):
            if j < 9:
                dy, dx = j // 3 - 1, j % 3 - 1
                a, b, h = y + dy, x + dx, l
                if a < 0 or b < 0 or a >= ny or b >= nx or not allowed[h, a, b]:
                    continue
                step = (.5 * math.sqrt(2.) if dx and dy else .5) * (c + costs[h, a, b])
            else:
                h, a, b = j - 9, y, x
                if not allowed[h, a, b]:
                    continue
                step = penalty * max(c, costs[h, a, b])
            k = h * plane + a * nx + b
            if d + step < dist[k]:
                dist[k] = d + step
                pred[k] = q
                heappush(heap, (d + step, k))
    return end, pred, best


def grid(masks, via, costs, penalty):
    allowed = np.stack(list(masks.values()))
    cost = np.stack(list(costs.values()))
    plane = allowed.shape[1] * allowed.shape[2]
    offsets = np.arange(len(allowed)+1) * plane
    flat = np.arange(plane)
    ids = flat.reshape(allowed.shape[1:])
    indices = [np.where(mask, ids, -1) for mask in allowed]

    def search(tree, goals, exit_cost):
        target = np.full(allowed.size, np.inf)
        pads = any(n != "exit" for n, _ in goals)
        for name, tg in goals:
            if name == "exit" and pads:
                continue
            target[tg] = exit_cost if name == "exit" and exit_cost is not None else 0.
        k, pred, _ = nearest(allowed, via, cost, penalty, tree, target)
        if k < 0:
            return None, pred
        gi = next(i for i, (_, tg) in enumerate(goals) if k in tg)
        return (None, gi, k), pred

    return search, offsets, indices, [flat] * len(allowed)
