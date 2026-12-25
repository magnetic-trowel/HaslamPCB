# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The annealer's moves of physics parts and whole macros, compiled: engine.FastAnnealer's `_propose_python` and
`_try_python` in one numba loop, priced by haslam.physics.flat.

The loop draws from a copy of the annealer's own random.Random (CPython's Mersenne Twister and its randrange and
random, bit for bit) and gives the state back, so it proposes, prices and accepts the moves the Python methods would
have, in the same order; test_place_flat.py holds the two against each other. Only imported with numba.
"""
from __future__ import annotations

from collections import namedtuple
from functools import lru_cache

import numba
import numpy as np

from haslam.physics import flat as FL

from . import engine as EN
from .engine import I_OVERFLOW, _clamp, try_move

KINDS = ("shift", "rotate", "swap", "macro_shift", "macro_rotate", "macro_relayout", "rotate_step", "rotate_snap")
SHIFT, ROTATE, SWAP, M_SHIFT, M_ROTATE, M_RELAYOUT, STEP, SNAP = range(8)

# slow, mac, mov: the part lists the moves draw from; rigid, term (index in the physics terms, -1: none), mac_of per
# part; macro m's members mem[mptr[m]:mptr[m + 1]], m's info (anchor, anchor movable, first layout, layouts, first
# offset row); off: per layout and member (dx, dy, k) with the anchor's taken off dx, dy, and per layout its anchor's
# rotation (lay_k); rot, cs per part and rotation: degrees, (cos, sin)
Moves = namedtuple("Moves", "slow mac mov rigid term mac_of mptr mem info off lay_k rot cs g ox oy")

_jit = numba.njit(cache=True)


# ============================================================================ random.Random
@_jit
def _u32(mt):
    """MT19937's next 32 bits; mt: 624 words and the position, as random.getstate()[1]."""
    p = mt[624]
    if p >= 624:
        for k in range(624):
            y = (mt[k] & 0x80000000) | (mt[(k + 1) % 624] & 0x7fffffff)
            mt[k] = mt[(k + 397) % 624] ^ (y >> 1) ^ (0x9908b0df if y & 1 else 0)
        p = 0
    y = mt[p]
    mt[624] = p + 1
    y ^= y >> 11
    y ^= (y << 7) & 0x9d2c5680
    y ^= (y << 15) & 0xefc60000
    return y ^ (y >> 18)


@_jit
def _random(mt):
    a = _u32(mt) >> 5
    b = _u32(mt) >> 6
    return (a * 67108864.0 + b) * (1.0 / 9007199254740992.0)


@_jit
def _below(mt, n):
    """random.Random.randrange(n), n < 2^32."""
    k = 0
    while n >> k:
        k += 1
    r = _u32(mt) >> (32 - k)
    while r >= n:
        r = _u32(mt) >> (32 - k)
    return r


# ============================================================================ proposals
@_jit
def _shift(E, mt, i, r, nX, nY, nK):
    X = E.X[i] + _below(mt, 2 * r + 1) - r
    Y = E.Y[i] + _below(mt, 2 * r + 1) - r
    nX[0], nY[0] = _clamp(E, i, X, Y, E.K[i])
    nK[0] = E.K[i]
    return 1, SHIFT


@_jit
def _macro(E, M, mt, i, mi, r, S, nX, nY, nK):
    a = M.mptr[mi]
    n = M.mptr[mi + 1] - a
    if n == 0:
        return 0, 0
    A = M.info[mi, 0]
    v = _random(mt)
    for q in range(n):
        S[q] = M.mem[a + q]
    if v < 0.6 or not M.info[mi, 1]:
        dX = _below(mt, 2 * r + 1) - r
        dY = _below(mt, 2 * r + 1) - r
        for q in range(n):
            nX[q] = E.X[S[q]] + dX
            nY[q] = E.Y[S[q]] + dY
            nK[q] = E.K[S[q]]
        return n, M_SHIFT
    AX = E.X[A]
    AY = E.Y[A]
    if v < 0.7 or M.info[mi, 3] < 2:
        t = 1 + _below(mt, 3)
        if M.rigid[i]:
            sx = 0
            sy = 0
            for q in range(n):
                sx += E.X[S[q]]
                sy += E.Y[S[q]]
            AX = int(np.rint(sx / n))
            AY = int(np.rint(sy / n))
        for q in range(n):
            j = S[q]
            dx = E.X[j] - AX
            dy = E.Y[j] - AY
            for _ in range(t):
                dx, dy = dy, -dx
            nX[q] = AX + dx
            nY[q] = AY + dy
            nK[q] = E.turn[j, E.K[j], t]
        return n, M_ROTATE
    y = _below(mt, M.info[mi, 3])
    l = M.info[mi, 2] + y
    t = int(np.rint(((M.rot[A, E.K[A]] - M.rot[A, M.lay_k[l]]) % 360.0) / 90.0)) % 4
    o = M.info[mi, 4] + y * n
    for q in range(n):
        dx = M.off[o + q, 0]
        dy = M.off[o + q, 1]
        for _ in range(t):
            dx, dy = dy, -dx
        nX[q] = AX + dx
        nY[q] = AY + dy
        nK[q] = E.turn[S[q], M.off[o + q, 2], t]
    return n, M_RELAYOUT


@_jit
def _propose(E, M, mt, i, macro, r, S, nX, nY, nK):
    """FastAnnealer._propose_slow for part i: (parts, kind) with the move in S, nX, nY, nK; no parts: no move."""
    u = 0.0 if macro else _random(mt)
    mi = M.mac_of[i]
    if mi >= 0 and (u < 0.25 or M.rigid[i]):
        return _macro(E, M, mt, i, mi, r, S, nX, nY, nK)
    S[0] = i
    if u < 0.62 or (u < 0.80 and E.nrot[i] <= 1):
        return _shift(E, mt, i, r, nX, nY, nK)
    if u < 0.80:
        k0 = E.K[i]
        k1 = -1
        kind = ROTATE
        if E.nrot[i] > E.n_ortho[i]:
            v = _random(mt)
            if v < 0.3:
                k1 = E.ring[i, k0, _below(mt, 2)]
                kind = STEP
            elif k0 >= E.n_ortho[i] and v < 0.55:
                k1 = E.snap[i, k0]
                kind = SNAP
        if k1 < 0:
            k1 = E.turn[i, k0, 1 + _below(mt, 3)]
        o = E.own[i]
        nX[0], nY[0] = _clamp(E, i, E.X[i] + (o[k0, 0] + o[k0, 1] - o[k1, 0] - o[k1, 1]) // 2,
                              E.Y[i] + (o[k0, 2] + o[k0, 3] - o[k1, 2] - o[k1, 3]) // 2, k1)
        nK[0] = k1
        return 1, kind
    j = M.mov[_below(mt, M.mov.shape[0])]
    if j == i or E.side[j] != E.side[i] or M.rigid[j]:
        return _shift(E, mt, i, r, nX, nY, nK)
    ki = E.K[i]
    kj = E.K[j]
    a = E.own[i, ki]
    b = E.own[j, kj]
    cx = b[0] + b[1] - a[0] - a[1]
    cy = b[2] + b[3] - a[2] - a[3]
    S[1] = j
    nX[0], nY[0] = _clamp(E, i, E.X[j] + cx // 2, E.Y[j] + cy // 2, ki)
    nX[1], nY[1] = _clamp(E, j, E.X[i] + (-cx) // 2, E.Y[i] + (-cy) // 2, kj)
    nK[0] = ki
    nK[1] = kj
    return 2, SWAP


@_jit
def _run(E, M, F, mt, only, n, T, lam, r, w, nst, phys, stats, ups, S, nX, nY, nK, key):
    """n proposals (or one of each part in `only`) at temperature T, legality weight lam, shift radius r; the physics
    costs w / nst per unit. Adds the accepted physics changes to phys[0] one by one, counts tried and accepted per kind, and
    collects the uphill deltas in `ups` (its last slot the count) when it has room. Returns the proposals made: fewer
    than n when a bucket of the engine's hash overflowed. n < 0: only the terms from scratch (flat.evaluate)."""
    if n < 0:
        FL.evaluate(F)
        return n
    nslow = M.slow.shape[0]
    nmac = M.mac.shape[0]
    wm = 0.25 * nmac
    if only.shape[0]:
        n = only.shape[0]
    elif nslow + nmac == 0:
        return n
    pi = F.S.pi
    pp = F.S.pp
    for it in range(n):
        macro = False
        if only.shape[0]:
            i = only[it]
        elif nmac and (nslow == 0 or _random(mt) < wm / (wm + nslow)):
            macro = True
            i = M.mac[_below(mt, nmac)]
        else:
            i = M.slow[_below(mt, nslow)]
        ns, kind = _propose(E, M, mt, i, macro, r, S, nX, nY, nK)
        if ns == 0:
            continue
        m = 0
        for q in range(ns):
            j = S[q]
            if M.term[j] >= 0:
                pi[m] = M.term[j]
                pp[m, 0] = M.ox + nX[q] * M.g
                pp[m, 1] = M.oy + nY[q] * M.g
                pp[m, 2] = M.cs[j, nK[q], 0]
                pp[m, 3] = M.cs[j, nK[q], 1]
                m += 1
        d = FL.delta(F, m) if m else 0.0
        acc, dc = try_move(E, S, nX, nY, nK, ns, T, lam, w * d / nst, _random(mt), False)
        stats[kind, 0] += 1
        if acc:
            stats[kind, 1] += 1
            if m:
                phys[0] += d
                FL.commit(F)
        if 0 < dc < EN.HARD and ups[-1] < ups.shape[0] - 1:
            ups[int(ups[-1])] = dc
            ups[-1] += 1
        if E.ip[I_OVERFLOW] != 0:
            return it + 1
    return n


@lru_cache
def _entry(key):
    """The compiled loop, tied to the sources it contains (flat.source_key)."""
    @numba.njit(cache=True)
    def run(E, M, F, mt, only, n, T, lam, r, w, nst, phys, stats, ups, S, nX, nY, nK):
        return _run(E, M, F, mt, only, n, T, lam, r, w, nst, phys, stats, ups, S, nX, nY, nK, key)
    return run


class SlowMoves:
    """The compiled loop bound to a FastAnnealer. `terms`: its physics terms as arrays (flat.FlatTerms), or None with
    the reason in `why`: Python has to price them."""

    def __init__(self, fa):
        self.fa = fa
        self.M = _moves(fa)
        n = len(fa.P.parts) + 2
        self.buf = tuple(np.zeros(n, np.int64) for _ in range(4))
        self.stats = np.zeros((len(KINDS), 2), np.int64)
        self._run = _entry(FL.source_key(__file__, EN.__file__))
        self.mt = np.zeros(625, np.int64)
        self.terms, self.why = FL.flatten(fa.terms, fa.poses, self._evaluate)
        if self.terms is not None:
            self.F = self.terms.F
            for i in range(len(fa.P.parts)):
                if fa.ann.uuid[i] in fa.ann.tparts:
                    self.M.term[i] = self.terms.index.get(fa.ann.uuid[i], -1)

    def _call(self, F, M, mt, only, n, T, lam, r, phys, ups):
        fa = self.fa
        return self._run(fa.E, M, F, mt, only, int(n), float(T), float(lam), int(r), float(fa.w["phys"]),
                         float(fa.nstruct), phys, self.stats, ups, *self.buf)

    def _evaluate(self, F):
        self._call(F, self.M, self.mt, np.zeros(0, np.int64), -1, 0, 0, 0, np.zeros(1), np.zeros(1))

    def run(self, n, T, lam, r, only=(), ups=0):
        """n proposals (or one of each part of `only`). With `ups`: n moves of physics parts, no macro members'
        moves, and the uphill deltas among them are returned."""
        fa = self.fa
        only = np.array(only, np.int64)
        out = np.zeros(ups + 1)
        M = self.M._replace(mac=self.M.mac[:0]) if ups else self.M
        ver, words, gauss = fa.rng.getstate()
        mt = np.array(words, np.int64)
        phys = np.array([fa.phys], float)
        todo = len(only) or n
        while todo > 0:
            did = self._call(self.F, M, mt, only, todo, T, lam, r, phys, out)
            todo -= did
            only = only[did:]
            if fa.E.ip[EN.I_OVERFLOW]:
                fa._rebuild()
        fa.rng.setstate((ver, tuple(mt.tolist()), gauss))
        fa.phys = float(phys[0])
        return out[:int(out[-1])].tolist()

    def flush(self):
        """Move the counts into the annealer's stats and the accepted poses into its pose dict."""
        fa, st = self.fa, self.fa.stats
        for k, (tried, acc) in zip(KINDS, self.stats.tolist()):
            if tried:
                bm = st["by_move"].setdefault(k, [0, 0])
                bm[0] += tried
                bm[1] += acc
                st["moves"] += tried
                st["accepted"] += acc
        self.stats[:] = 0
        for i in fa.mov:
            fa.poses[fa.ann.uuid[i]] = fa._pose(i)


def _moves(fa):
    a, P = fa.ann, fa.P
    n = len(P.parts)
    NR = fa.E.own.shape[1]
    rot, cs = np.zeros((n, NR)), np.zeros((n, NR, 2))
    for p in P.parts:
        for k in range(NR):
            v = p.rots[min(k, len(p.rots) - 1)].rot
            rot[p.i, k], cs[p.i, k] = v, FL.cos_sin(v)
    term = -np.ones(n, np.int64)
    mac_of = -np.ones(n, np.int64)
    for i, m in a.macro_of.items():
        mac_of[i] = m
    mptr, mem, info, off, lay_k = [0], [], [], [], []
    for m in a.macros:
        mm = [j for j in m.members if j in a.movset]
        info.append((m.anchor, m.anchor in a.movset, len(lay_k), len(m.layouts), len(off)))
        mem += mm
        mptr.append(len(mem))
        for lay in m.layouts:
            ax, ay, ak = lay.offsets[m.anchor]
            lay_k.append(ak)
            off += [(lay.offsets[j][0] - ax, lay.offsets[j][1] - ay, lay.offsets[j][2]) for j in mm]
    i64 = np.int64
    rigid = np.zeros(n, bool)
    rigid[list(fa.rigid)] = True
    return Moves(np.array(fa.slow, i64), np.array(fa.mac_np, i64), np.array(fa.mov, i64), rigid, term, mac_of,
                 np.array(mptr, i64), np.array(mem or [0], i64), np.array(info or [(0,) * 5], i64),
                 np.array(off or [(0,) * 3], i64), np.array(lay_k or [0], i64), rot, cs, float(P.g), float(P.ox),
                 float(P.oy))
