# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A placement on the problem grid, and grid-level legality.

`State` holds, for every part, the grid origin (X, Y) and rotation index K (movable parts;
fixed parts keep their input pose). Grid legality (`grid_violations`) is exact for the
rectangles of haslam.place.problem: own/opposite rectangles pairwise per side, fixed
obstacles, and the outline (each part's `board` rectangle on inside cells only). Grid-legal
implies legal for courtyards, copper clearance and edge clearance, up to what the
rectangles over-approximate; haslam.place.legalize.exact_check confirms with polygons.
"""
from __future__ import annotations

import numpy as np

from haslam.board import transform


class State:
    def __init__(self, P, X=None, Y=None, K=None):
        n = len(P.parts)
        self.P = P
        self.X = np.zeros(n, dtype=np.int64) if X is None else np.asarray(X, dtype=np.int64).copy()
        self.Y = np.zeros(n, dtype=np.int64) if Y is None else np.asarray(Y, dtype=np.int64).copy()
        self.K = np.zeros(n, dtype=np.int64) if K is None else np.asarray(K, dtype=np.int64).copy()

    def copy(self):
        return State(self.P, self.X, self.Y, self.K)

    # ------------------------------------------------------------------ poses
    def xy(self, i):
        """Board mm of part i's origin (fixed parts: their input pose)."""
        p = self.P.parts[i]
        if not p.movable:
            return p.x0, p.y0
        return self.P.ox + self.X[i] * self.P.g, self.P.oy + self.Y[i] * self.P.g

    def rot(self, i):
        p = self.P.parts[i]
        return p.rots[self.K[i]].rot if p.movable else p.rot0

    def pose(self, i):
        x, y = self.xy(i)
        p = self.P.parts[i]
        return (round(float(x), 6), round(float(y), 6), transform.norm_deg(self.rot(i)), p.side)

    def poses(self, movable_only=True):
        """{uuid: (x, y, rot, side)} in board mm and degrees."""
        return {p.uuid: self.pose(p.i) for p in self.P.parts if p.movable or not movable_only}

    def pins_xy(self, i):
        """(n_pads, 2) absolute pad positions of part i."""
        p = self.P.parts[i]
        x, y = self.xy(i)
        r = p.rots[self.K[i]] if p.movable else p.rots[0]
        return r.pins + np.array([x, y])

    def center(self, i):
        p = self.P.parts[i]
        r = p.rots[self.K[i]] if p.movable else p.rots[0]
        x, y = self.xy(i)
        return x + (r.own[0] + r.own[2]) / 2, y + (r.own[1] + r.own[3]) / 2

    # ------------------------------------------------------------------ grid rectangles
    def grid_rects(self, i):
        """[(side, (i0, i1, j0, j1), kind)] absolute grid rectangles of a movable part."""
        p = self.P.parts[i]
        r = p.rots[self.K[i]]
        X, Y = int(self.X[i]), int(self.Y[i])
        si = 0 if p.s > 0 else 1
        out = [(si, (X + a, X + b, Y + c, Y + d), "own") for (a, b, c, d) in (r.g_own_rects or (r.g_own,))]
        for (a, b, c, d) in r.g_opp:
            out.append((1 - si, (X + a, X + b, Y + c, Y + d), "opp"))
        return out

    def hpwl(self, signal_only=False):
        """Weighted half-perimeter wirelength in mm over all nets (or signal nets)."""
        P = self.P
        pos = [self.pins_xy(i) for i in range(len(P.parts))]
        tot = 0.0
        for net in P.nets:
            if signal_only and net.kind in ("ground", "power"):
                continue
            pts = np.array([pos[i][k] for (i, k) in net.pins])
            if len(pts) < 2:
                continue
            w = 1.0 if signal_only else net.weight
            tot += w * (np.ptp(pts[:, 0]) + np.ptp(pts[:, 1]))
        return float(tot)


def _overlaps(rects):
    """Pairs (a, b), a < b, of indices into rects [(i0, i1, j0, j1)] that overlap (open sets), in ascending order.

    A sweep along i: with the rectangles sorted by i0, the ones whose i-span meets rectangle p's are those that
    start in [i0_p, i1_p), a contiguous run of the sorted order; only those candidates are tested in j. Memory
    grows with the candidates, not with n^2; empty rectangles (i1 <= i0 or j1 <= j0) overlap nothing."""
    if len(rects) < 2:
        return []
    R = np.asarray(rects, dtype=np.int64).reshape(-1, 4)
    live = np.flatnonzero((R[:, 1] > R[:, 0]) & (R[:, 3] > R[:, 2]))
    if len(live) < 2:
        return []
    order = live[np.argsort(R[live, 0], kind="stable")]
    s0 = R[order, 0]
    end = np.searchsorted(s0, R[order, 1], side="left")
    pos = np.arange(len(order))
    count = np.maximum(end - pos - 1, 0)
    out_a, out_b = [], []
    # candidates are made in batches of about one row of a dense test (n pairs), so the work arrays stay O(n)
    batch = max(len(order), 1)
    cum = np.cumsum(count)
    start = 0
    while start < len(order):
        stop = int(np.searchsorted(cum, (cum[start - 1] if start else 0) + batch, side="right")) + 1
        stop = min(max(stop, start + 1), len(order))
        c = count[start:stop]
        p = np.repeat(pos[start:stop], c)
        if len(p):
            first = np.repeat(pos[start:stop] + 1 - np.concatenate(([0], np.cumsum(c)[:-1])), c)
            q = first + np.arange(len(p))
            a, b = order[p], order[q]
            hit = np.minimum(R[a, 3], R[b, 3]) > np.maximum(R[a, 2], R[b, 2])
            a, b = a[hit], b[hit]
            out_a.append(np.minimum(a, b))
            out_b.append(np.maximum(a, b))
        start = stop
    if not out_a:
        return []
    a, b = np.concatenate(out_a), np.concatenate(out_b)
    k = np.lexsort((b, a))
    return list(zip(a[k].tolist(), b[k].tolist()))


def grid_violations(st, parts=None):
    """Grid-level violations of movable parts: {part: [reason, ...]}.

    Reasons: ('overlap', other part), ('obstacle', why), ('outline', cells outside), ('region', cells
    of its courtyard box outside its hard keep-in, Problem.set_keep_in)."""
    P = st.P
    mov = [i for i in (parts if parts is not None else P.mov)]
    out = {}
    per_side = {0: [], 1: []}
    for i in mov:
        for side, r, kind in st.grid_rects(i):
            per_side[side].append((r, i, kind))
    for ob in P.obstacles:
        per_side[ob.side].append((ob.g, -1, ob.why))
    for side in (0, 1):
        L = per_side[side]
        for a, b in _overlaps([r for r, _, _ in L]):
            ia, ka = L[a][1], L[a][2]
            ib, kb = L[b][1], L[b][2]
            if ia == ib:
                continue
            if ia >= 0 and ib >= 0:
                out.setdefault(ia, []).append(("overlap", ib))
                out.setdefault(ib, []).append(("overlap", ia))
            elif ia >= 0:
                out.setdefault(ia, []).append(("obstacle", kb))
            elif ib >= 0:
                out.setdefault(ib, []).append(("obstacle", ka))
    for i in mov:
        X, Y = int(st.X[i]), int(st.Y[i])
        n = P.outside_cells_all(X, Y, P.parts[i].rots[st.K[i]].g_boards)
        if n:
            out.setdefault(i, []).append(("outline", n))
        n = P.region_cells(i, X, Y, int(st.K[i])) if hasattr(P, "region_cells") else 0
        if n:
            out.setdefault(i, []).append(("region", n))
    return out
