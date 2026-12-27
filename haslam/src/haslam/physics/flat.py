# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.physics.place_terms.Terms as arrays, with its `delta` compiled (numba), for the annealer's inner loop.

`flatten(terms, poses)` lays every structure of a Terms out in arrays at the given poses; `delta` prices a move of
some parts as Terms.delta does and `commit` takes the priced move. The models stay in one place: the loop, coupling,
thermal, feed and tree kernels are _kernels.py's own, and the arithmetic around them (which component a part touches,
nearest load, pours, reductions, phi) follows structures.py and place_terms.py line by line, in the same order, so the
two agree to rounding (test_place_flat.py). Python's Terms stays the reference and prices whatever this file does not
know: `flatten` returns (None, reason) for a component class it has no arrays for, and when the two disagree at the
poses given.

Only imported where numba is installed. A kernel compiled here is keyed in numba's on-disk cache by this file alone,
while it carries _kernels.py's code inside: `source_key` ties the entry points to all sources they contain.
"""
from __future__ import annotations

import hashlib
import math
from collections import namedtuple
from functools import lru_cache
from pathlib import Path

import numba
import numpy as np

from . import jit as J
from .structures import (WIN_R, CrystalClearanceComp, CrystalComp, DecapLoop, DecapPairLoop, EsdComp, FeedComp,
                         LoopComp, NearestLoopComp, TreeLossComp, _Coupled, _scratch)

_K = J.nb()
loop_core, eng_eval, mst_len, tree_loss = _K.loop_core, _K.eng_eval, _K.mst_len, _K.tree_loss
fin_col_xy, fin_row_xy, phi_sum, h_at = _K.fin_col_xy, _K.fin_row_xy, _K.phi_sum, _K.h_at
INF = math.inf
TOL = 1e-9              # relative: a flat component further from its Terms value is a different model, not rounding

_jit = numba.njit(cache=True)


@lru_cache
def source_key(*files):
    """An integer of the contents of _kernels.py, this file and `files`. A compiled entry point that closes over it is
    compiled again when any of them changes (numba's cache looks only at the entry point's own file)."""
    h = hashlib.sha1()
    for f in (Path(J._SRC), Path(__file__), *map(Path, files)):
        h.update(f.read_bytes())
    return int(h.hexdigest()[:15], 16)


# component types (Comp.t[:, 0])
C_LOOP, C_NEAR, C_PAIR, C_FEED, C_TREE, C_XTAL, C_XCLEAR, C_ESD, C_TRANSPORT, C_COUPLED, C_DECAP = range(11)
REDUCE = {'single': 0, 'sum': 1, 'parallel': 2, 'wparallel': 3, 'loopnet': 4, 'max': 5}
# Pose.f: scalars
P_CLR, P_THICK, P_X0, P_Y0, P_RES, P_ZX0, P_ZY0, P_ZRES, P_BARRIER, P_USAT, P_ER = range(11)
# Th.f
H_MEAN, H_TAIL, H_NORM, H_LAM, H_COST, H_NEW = range(6)

# parts: poses as structures.State's numpy arrays; planes as BoardView's rasters
Pose = namedtuple("Pose", "f X Y C S G Hf Hb Nf Nb gm mv")
# terminals (i part, x, y library point; b body, w width, z height, d body length: LoopComp's per-hop data), loops
# (first terminal, count, ground hop; cos_min, detour, rvia), decaps through pours (loop, first pair, end; r_eff),
# their pairs, components, and pools of ints and floats the components index
Comp = namedtuple("Comp", "i x y b w z d L Lf D Df Pi Pf Zl Zok t f I F near scr used par order")
# structures.CouplingEngine's arrays, and scratch
Coup = namedtuple("Coup", "LT_i LT_xy L_meta L_f NT_i NT_xya N_meta N_w Lp Lk Cp Ck GP Lc Ls PX PY PA PC Nc Ns "
                          "g3 w3 g6 w6 sp sd vp vd sl sc ol oc stamp")
# structures: comps ptr[k]:ptr[k + 1]; per part the inductive, capacitive and own components it touches (as Terms'
# _eng_l, _eng_c, _own); values v[c, sub], cost[k]; the pending move's values, structures and poses. n: counts of
# pending values, structures, poses; then a running stamp
Strc = namedtuple("Strc", "ptr red alloc conf wt cs lp ll cp cl op ol v cost seen pc ps pv kseen pk pkc nv buf sm "
                          "pi pp n")
Th = namedtuple("Th", "f ti ns si P a corr A cf G T T1 tof box ms col row pt q")
Flat = namedtuple("Flat", "P C E S H")


# ============================================================================ kernels
@_jit
def _xy(P, C, q):
    i = C.i[q]
    c = P.C[i]
    s = P.S[i]
    ly = C.y[q] * P.G[i]
    return P.X[i] + C.x[q] * c + ly * s, P.Y[i] - C.x[q] * s + ly * c


@_jit
def _add(s, c, x):
    """One term of Python's sum() of floats (compensated since 3.12): running sum and correction."""
    t = s + x
    if abs(s) >= abs(x):
        c += (s - t) + x
    else:
        c += (x - t) + s
    return t, c


@_jit
def _loop(P, C, l):
    a = C.L[l, 0]
    n = C.L[l, 1]
    b = a + n
    f = P.f
    return loop_core(P.X, P.Y, P.C, P.S, P.G, C.i[a:b], C.x[a:b], C.y[a:b], C.b[a:b], C.w[a:b], C.z[a:b], C.d[a:b], n,
                     C.L[l, 2], C.Lf[l, 0], f[P_CLR], C.Lf[l, 1], f[P_THICK], C.Lf[l, 2], P.Hf, P.Hb, P.Nf, P.Nb, P.gm,
                     f[P_X0], f[P_Y0], f[P_RES], C.scr[0], C.scr[1], C.scr[2], C.scr[3])


@_jit
def _piece(P, C, m, x, y):
    """BoardView.zone_piece on label raster m."""
    i = int(math.floor((x - P.f[P_ZX0]) / P.f[P_ZRES] + 0.5))
    j = int(math.floor((y - P.f[P_ZY0]) / P.f[P_ZRES] + 0.5))
    if i < 0 or j < 0 or i >= C.Zl.shape[2] or j >= C.Zl.shape[1]:
        return -1
    return int(C.Zl[m, j, i])


@_jit
def _pour(P, C, d):
    """DecapLoop._pour: (through pours, loop nH, IC mount nH)."""
    a = C.D[d, 1]
    b = C.D[d, 2]
    if b > a:
        q = C.L[C.D[d, 0], 0]
        ix, iy = _xy(P, C, q)
        rx, ry = _xy(P, C, q + 1)
        cx, cy = _xy(P, C, q + 2)
        gx, gy = _xy(P, C, q + 3)
        for p in range(a, b):
            m = C.Pi[p, 0]
            z = _piece(P, C, m, ix, iy)
            if z < 0 or z != _piece(P, C, m, rx, ry) or not C.Zok[C.Pi[p, 2] + z]:
                continue
            m = C.Pi[p, 1]
            z = _piece(P, C, m, cx, cy)
            if z < 0 or z != _piece(P, C, m, gx, gy) or not C.Zok[C.Pi[p, 3] + z]:
                continue
            mc = C.Pf[p, 1] if P.G[C.i[q + 1]] > 0 else C.Pf[p, 2]
            mi = C.Pf[p, 3] if P.G[C.i[q]] > 0 else C.Pf[p, 4]
            r = C.Df[d]
            D = max(math.hypot(ix - rx, iy - ry), r)
            return True, mc + mi + 0.2 * C.Pf[p, 0] * math.log(D * D / (r * r)), mi
    return False, 0.0, 0.0


@_jit
def _loop_or_pour(P, C, kind, k):
    """Value of a LoopComp (C_LOOP) or DecapLoop (C_DECAP) entry."""
    if kind == C_DECAP:
        ok, v, _ = _pour(P, C, k)
        if ok:
            return v
        k = C.D[k, 0]
    return _loop(P, C, k)


@_jit
def _near(P, C, S, c, stamp):
    """NearestLoopComp.value: the candidate of the nearest power pin. A candidate that stays the nearest and none of
    whose parts moved keeps its value (P.mv: the stamp of the moves that touched a part)."""
    a = C.t[c, 1]
    n = C.t[c, 2]
    x, y = _xy(P, C, C.t[c, 3])
    b = 0
    bd = INF
    for k in range(n):
        qx, qy = _xy(P, C, C.I[a + 3 * k])
        dx = qx - x
        dy = qy - y
        d = dx * dx + dy * dy
        if d < bd:
            bd = d
            b = k
    C.near[c, 1] = b
    kind = C.I[a + 3 * b + 1]
    k = C.I[a + 3 * b + 2]
    if b == C.near[c, 0]:
        l = C.D[k, 0] if kind == C_DECAP else k
        still = True
        for q in range(C.L[l, 0], C.L[l, 0] + C.L[l, 1]):
            if P.mv[C.i[q]] == stamp:
                still = False
        if still:
            return S.v[c, 0]
    return _loop_or_pour(P, C, kind, k)


@_jit
def _pair(P, C, c):
    """DecapPairLoop.value."""
    ka = C.t[c, 1]
    kb = C.t[c, 3]
    if ka == C_DECAP and kb == C_DECAP:
        oa, la, ma = _pour(P, C, C.t[c, 2])
        ob, lb, mb = _pour(P, C, C.t[c, 4])
        if oa and ob:
            return la + lb - 2.0 * min(ma, mb, la, lb)
    return _loop(P, C, C.t[c, 5])


@_jit
def _h_ref(P, side, x, y):
    f = P.f
    return h_at(P.Hf if side > 0 else P.Hb, f[P_X0], f[P_Y0], f[P_RES], x, y)


@_jit
def _by_h(C, a, n, w, h):
    """Row of a table of n rows of w floats from F[a], keyed by the plane height in its first column."""
    for k in range(n):
        if C.F[a + k * w] == h:
            return a + k * w
    return a


@_jit
def _hpwl(P, C, q0, q1):
    x0 = INF
    x1 = -INF
    y0 = INF
    y1 = -INF
    for q in range(q0, q1):
        x, y = _xy(P, C, q)
        x0 = min(x0, x)
        x1 = max(x1, x)
        y0 = min(y0, y)
        y1 = max(y1, y)
    return (x1 - x0) + (y1 - y0)


@_jit
def _xtal(P, C, c):
    """CrystalComp.value."""
    q = C.t[c, 1]
    x, y = _xy(P, C, q)
    cp = C.F[_by_h(C, C.t[c, 4], C.t[c, 5], 2, _h_ref(P, P.G[C.i[q]], x, y)) + 1]
    li = _hpwl(P, C, q, C.t[c, 2])
    lo = _hpwl(P, C, C.t[c, 2], C.t[c, 3])
    e = C.f[c, 1]
    return C.f[c, 0] * (cp * (li * (1.0 + e * math.sqrt(li)) + lo * (1.0 + e * math.sqrt(lo))) / 4.0)


@_jit
def _xclear(P, C, c):
    """CrystalClearanceComp.value."""
    best = INF
    for a in range(C.t[c, 1], C.t[c, 2]):
        ax, ay = _xy(P, C, a)
        for b in range(C.t[c, 2], C.t[c, 3]):
            bx, by = _xy(P, C, b)
            best = min(best, math.hypot(ax - bx, ay - by))
    return max(0.0, C.f[c, 0] - best)


@_jit
def _esd(P, C, c):
    """EsdComp.value."""
    q = C.t[c, 1]
    ax, ay = _xy(P, C, q)
    px, py = _xy(P, C, q + 1)
    r = _by_h(C, C.t[c, 3], C.t[c, 4], 3, _h_ref(P, P.G[C.i[q + 1]], px, py))
    ln = math.hypot(px - ax, py - ay)
    beyond = 0.0
    if C.t[c, 2]:
        bx, by = _xy(P, C, q + 2)
        ux = bx - ax
        uy = by - ay
        lab = math.hypot(ux, uy)
        if lab > 1e-9:
            beyond = max(0.0, ((px - ax) * ux + (py - ay) * uy) / lab - lab)
    return C.F[r + 1] * (1.0 + C.f[c, 0] * math.sqrt(ln)) * (ln + 2.0 * beyond) + C.F[r + 2]


@_jit
def _reach(C, a, n, x, y):
    """Distance (mm) from a point to a polygon of n edges (x0, y0, x1, y1) from F[a], all rings: 0 inside (even-odd)."""
    best = INF
    ins = False
    for k in range(n):
        q = a + 4 * k
        x0 = C.F[q]
        y0 = C.F[q + 1]
        x1 = C.F[q + 2]
        y1 = C.F[q + 3]
        if (y0 > y) != (y1 > y) and x < (x1 - x0) * (y - y0) / (y1 - y0) + x0:
            ins = not ins
        ux = x1 - x0
        uy = y1 - y0
        l2 = ux * ux + uy * uy
        t = ((x - x0) * ux + (y - y0) * uy) / l2 if l2 > 0.0 else 0.0
        if t <= 0.0:
            d = (x - x0) ** 2 + (y - y0) ** 2
        elif t >= 1.0:
            d = (x - x1) ** 2 + (y - y1) ** 2
        else:
            s = (y0 - y) * ux - (x0 - x) * uy
            d = s * s / l2
        if d < best:
            best = d
    return 0.0 if ins else math.sqrt(best)


@_jit
def _transport(P, C, S, c):
    """distribution.TransportComp.value."""
    e = C.f[c, 0]
    hops = C.t[c, 1]
    nh = C.t[c, 2]
    D = C.scr[4]
    for k in range(nh):
        q = C.I[hops + 2 * k]
        xa, ya = _xy(P, C, q)
        xb, yb = _xy(P, C, q + 1)
        d = math.hypot(xa - xb, ya - yb)
        d = d * (1.0 + e * math.sqrt(d))
        g = C.I[hops + 2 * k + 1]
        if g >= 0 and d != 0.0:
            for m in range(C.I[g]):
                a = C.I[g + 1 + 2 * m]
                n = C.I[g + 2 + 2 * m]
                da = _reach(C, a, n, xa, ya)
                ra = da * (1.0 + e * math.sqrt(da))
                if ra >= d:
                    continue
                db = _reach(C, a, n, xb, yb)
                d = min(d, ra + db * (1.0 + e * math.sqrt(db)))
        D[k] = d
    s = 0.0
    r = 0.0
    p = C.t[c, 3]
    for k in range(C.t[c, 4]):
        n = C.I[p]
        a = 0.0
        b = 0.0
        for m in range(n):
            a, b = _add(a, b, D[C.I[p + 1 + m]])
        a += b
        p += 1 + n
        s, r = _add(s, r, C.F[C.t[c, 5] + k] * a * a)
    return math.sqrt((s + r) / C.f[c, 1]) if C.f[c, 1] > 0 else 0.0


@_jit
def comp_value(P, C, S, c, stamp):
    """Value of component c (not a coupling one) at the current poses."""
    t = C.t[c, 0]
    if t == C_NEAR:
        return _near(P, C, S, c, stamp)
    if t == C_LOOP or t == C_DECAP:
        return _loop_or_pour(P, C, t, C.t[c, 1])
    if t == C_PAIR:
        return _pair(P, C, c)
    if t == C_TREE or t == C_FEED:
        a = C.t[c, 1]
        b = C.t[c, 2]
        s = C.scr
        if t == C_FEED:
            return C.f[c, 0] * mst_len(P.X, P.Y, P.C, P.S, P.G, C.i[a:b], C.x[a:b], C.y[a:b], s[0], s[1], s[2], C.used)
        return tree_loss(P.X, P.Y, P.C, P.S, P.G, C.i[a:b], C.x[a:b], C.y[a:b], C.w[a:b], C.f[c, 0], C.f[c, 1], C.f[c, 2],
                         s[0], s[1], s[2], C.used, C.par, C.order, s[3])
    if t == C_TRANSPORT:
        return _transport(P, C, S, c)
    if t == C_XTAL:
        return _xtal(P, C, c)
    if t == C_XCLEAR:
        return _xclear(P, C, c)
    return _esd(P, C, c)


@_jit
def coupled(P, E, nl, nc):
    """Coupling sub-terms of the pairs E.sl[:nl], E.sc[:nc] into E.ol, E.oc."""
    E.stamp[0] += 1
    f = P.f
    eng_eval(P.X, P.Y, P.C, P.S, P.G, E.LT_i, E.LT_xy, E.L_meta, E.L_f, E.NT_i, E.NT_xya, E.N_meta, E.N_w, P.Hf, P.Hb,
             f[P_X0], f[P_Y0], f[P_RES], f[P_ER], E.Lp, E.Lk, E.Cp, E.Ck, E.sl[:nl], E.sc[:nc], WIN_R[0], WIN_R[1], E.GP,
             E.Lc, E.Ls, E.PX, E.PY, E.PA, E.PC, E.Nc, E.Ns, E.stamp[0], E.g3, E.w3, E.g6, E.w6, E.sp, E.sd, E.vp, E.vd,
             E.ol[:nl], E.oc[:nc])


@_jit
def _loopnet(v, nv, M):
    """place_terms._loop_network's inductance: n loops then their pairs in v[:nv]; M is scratch."""
    n = 0
    while n + n * (n - 1) // 2 < nv:
        n += 1
    if n == 1:
        return v[0]
    bad = False
    k = -1
    for q in range(n):
        ok = math.isfinite(v[q]) and v[q] > 1e-12
        bad = bad or not ok
        if ok and (k < 0 or v[q] < v[k]):
            k = q
    if bad:
        return v[k] if k >= 0 else INF
    p = n
    for i in range(n):
        for j in range(i + 1, n):
            M[i, j] = 0.5 * (v[i] + v[j] - v[p]) if math.isfinite(v[p]) else 0.0
            p += 1
    # Cholesky factor in the lower triangle, y = L^-1 1 in column n: 1^T M^-1 1 = |y|^2
    s = 0.0
    for i in range(n):
        for j in range(i + 1):
            a = v[i] if i == j else M[j, i]
            for q in range(j):
                a -= M[i, q] * M[j, q]
            if i == j:
                if not a > 0.0:
                    return v[k]
                M[i, i] = math.sqrt(a)
            else:
                M[i, j] = a / M[j, j]
        y = 1.0
        for q in range(i):
            y -= M[i, q] * M[q, n]
        y /= M[i, i]
        M[i, n] = y
        s += y * y
    return v[k] if 1.0 / s > v[k] else 1.0 / s


@_jit
def _phi(u, b, us):
    """priors.phi."""
    if u <= 1.0:
        return u
    if u <= us:
        return u + b * (u - 1.0) ** 2
    return us + b * (us - 1.0) ** 2 + (1.0 + 2.0 * b * (us - 1.0)) * us * math.log(u / us)


@_jit
def struct_cost(P, S, k, new):
    """Cost of structure k (place_terms._red, Terms._cost); new: with the pending move's component values."""
    a = S.ptr[k]
    n = S.ptr[k + 1] - a
    st = S.n[3]
    b = S.buf
    for q in range(n):
        c = a + q
        x = S.nv[c, 0] if new and S.seen[c, 0] == st else S.v[c, 0]
        if S.cs[c]:
            x = x + (S.nv[c, 1] if new and S.seen[c, 1] == st else S.v[c, 1])
        b[q] = x
    r = S.red[k]
    v = b[0] if n else 0.0
    if r == 1:
        s = 0.0
        e = 0.0
        for q in range(n):
            s, e = _add(s, e, b[q])
        v = s + e
    elif r == 2 or r == 3:
        s = 0.0
        e = 0.0
        for q in range(n):
            if b[q] > 1e-12:
                s, e = _add(s, e, (S.wt[a + q] if r == 3 else 1.0) / b[q])
        s += e
        v = 1.0 / s if s > 0 else INF
    elif r == 4:
        v = _loopnet(b, n, S.sm)
    elif r == 5:
        for q in range(1, n):
            v = max(v, b[q])
    u = v / S.alloc[k] if S.alloc[k] > 0 else 0.0
    return S.conf[k] * _phi(u, P.f[P_BARRIER], P.f[P_USAT])


@_jit
def _put(S, c, si, v):
    """Record a component's trial value; its structure joins the changed ones when the value differs."""
    S.nv[c, si] = v
    S.pc[S.n[0]] = c
    S.ps[S.n[0]] = si
    S.n[0] += 1
    k = S.kseen[c, 0]
    if v != S.v[c, si] and S.kseen[k, 1] != S.n[3]:
        S.kseen[k, 1] = S.n[3]
        S.pk[S.n[1]] = k
        S.n[1] += 1


@_jit
def _th_delta(P, S, H, m):
    """Terms._th_delta for the moved parts S.pi[:m], at their trial poses; -1 rows of parts that are no target."""
    nt = H.ti.shape[0]
    ns = H.ns[0]
    f = H.f
    H.T1[:] = H.T
    r = 0
    for a in range(m):
        t = H.tof[S.pi[a]]
        if t < 0:
            continue
        if t < ns:
            i = H.si[t]
            fin_col_xy(P.X, P.Y, H.ti, P.X[i], P.Y[i], H.box, H.ms, H.a[t], f[H_LAM], H.col[r])
            for q in range(nt):
                g = H.col[r, q] * f[H_NORM] + f[H_TAIL]
                if q == t:
                    g += H.corr[t]
                H.col[r, q] = g
                H.T1[q] += (g - H.G[q, t]) * H.P[t]
        H.pt[r] = t
        r += 1
    for b in range(r):
        t = H.pt[b]
        i = H.ti[t]
        fin_row_xy(P.X, P.Y, H.si, P.X[i], P.Y[i], H.box, H.ms, H.a, f[H_LAM], H.row[b])
        s = 0.0
        for q in range(ns):
            g = H.row[b, q] * f[H_NORM] + f[H_TAIL]
            if q == t:
                g += H.corr[t]
            H.row[b, q] = g
            s += g * H.P[q]
        H.T1[t] = s
    H.q[0] = r
    f[H_NEW] = phi_sum(H.T1, f[H_MEAN], H.A, H.cf, P.f[P_BARRIER], P.f[P_USAT])
    return f[H_NEW] - f[H_COST]


@_jit
def delta(F, m):
    """Terms.delta of moving the parts S.pi[:m] to S.pp[:m] = (x, y, cos, sin); the state stays, the priced move is
    pending until `commit` or the next delta."""
    P, C, E, S, H = F
    S.n[0] = 0
    S.n[1] = 0
    S.n[2] = m
    S.n[3] += 1
    st = S.n[3]
    for a in range(m):
        i = S.pi[a]
        for q, A in enumerate((P.X, P.Y, P.C, P.S)):
            A[i], S.pp[a, q] = S.pp[a, q], A[i]
        P.mv[i] = st
    nl = 0
    nc = 0
    for a in range(m):
        i = S.pi[a]
        for q in range(S.lp[i], S.lp[i + 1]):
            c = S.ll[q]
            if S.seen[c, 0] != st:
                S.seen[c, 0] = st
                E.sl[nl] = C.t[c, 1]
                S.pc[nl] = c
                nl += 1
    for a in range(m):
        i = S.pi[a]
        for q in range(S.cp[i], S.cp[i + 1]):
            c = S.cl[q]
            if S.seen[c, 1] != st:
                S.seen[c, 1] = st
                E.sc[nc] = C.t[c, 2]
                S.pc[nl + nc] = c
                nc += 1
    if nl or nc:
        coupled(P, E, nl, nc)
        for q in range(nl):             # _put writes pc[q] at the index it reads
            _put(S, S.pc[q], 0, E.ol[q])
        for q in range(nc):
            _put(S, S.pc[nl + q], 1, E.oc[q])
    for a in range(m):
        i = S.pi[a]
        for q in range(S.op[i], S.op[i + 1]):
            c = S.ol[q]
            if S.seen[c, 0] != st:
                S.seen[c, 0] = st
                _put(S, c, 0, comp_value(P, C, S, c, st))
    d = 0.0
    for q in range(S.n[1]):
        k = S.pk[q]
        S.pkc[q] = struct_cost(P, S, k, True)
        d += S.pkc[q] - S.cost[k]
    H.q[0] = -1
    for a in range(m):
        if H.q[1 + S.pi[a]]:
            d += _th_delta(P, S, H, m)
            break
    for a in range(m - 1, -1, -1):
        i = S.pi[a]
        for q, A in enumerate((P.X, P.Y, P.C, P.S)):
            A[i], S.pp[a, q] = S.pp[a, q], A[i]
    return d


@_jit
def commit(F):
    """Take the move the last `delta` priced."""
    P, C, _, S, H = F
    for a in range(S.n[2]):
        i = S.pi[a]
        P.X[i] = S.pp[a, 0]
        P.Y[i] = S.pp[a, 1]
        P.C[i] = S.pp[a, 2]
        P.S[i] = S.pp[a, 3]
    for q in range(S.n[0]):
        c = S.pc[q]
        S.v[c, S.ps[q]] = S.nv[c, S.ps[q]]
        if C.t[c, 0] == C_NEAR:
            C.near[c, 0] = C.near[c, 1]
    for q in range(S.n[1]):
        S.cost[S.pk[q]] = S.pkc[q]
    if H.q[0] >= 0:
        ns = H.ns[0]
        nt = H.ti.shape[0]
        for b in range(H.q[0]):
            t = H.pt[b]
            if t < ns:
                for q in range(nt):
                    H.G[q, t] = H.col[b, q]
        for b in range(H.q[0]):
            t = H.pt[b]
            for q in range(ns):
                H.G[t, q] = H.row[b, q]
        for t in range(nt):
            s = 0.0
            for q in range(ns):
                s += H.G[t, q] * H.P[q]
            H.T[t] = s
        H.f[H_COST] = phi_sum(H.T, H.f[H_MEAN], H.A, H.cf, P.f[P_BARRIER], P.f[P_USAT])


@_jit
def evaluate(F):
    """Every component's value and structure's cost from scratch at the current poses, into S.v and S.cost."""
    P, C, E, S, H = F
    v = S.v
    S.n[3] += 1
    nl = 0
    nc = 0
    for c in range(C.t.shape[0]):
        if C.t[c, 0] == C_COUPLED:
            if C.t[c, 1] >= 0:
                E.sl[nl] = C.t[c, 1]
                S.pc[nl] = c
                nl += 1
        else:
            C.near[c, 0] = -1
            v[c, 0] = comp_value(P, C, S, c, S.n[3])
            C.near[c, 0] = C.near[c, 1]
    for c in range(C.t.shape[0]):
        if C.t[c, 0] == C_COUPLED and C.t[c, 2] >= 0:
            E.sc[nc] = C.t[c, 2]
            S.pc[nl + nc] = c
            nc += 1
    if nl or nc:
        coupled(P, E, nl, nc)
        for q in range(nl):
            v[S.pc[q], 0] = E.ol[q]
        for q in range(nc):
            v[S.pc[nl + q], 1] = E.oc[q]
    for k in range(S.cost.shape[0]):
        S.cost[k] = struct_cost(P, S, k, False)


@lru_cache
def _entry(key):
    """The kernels for a caller in Python, one compiled entry point tied to its sources (source_key). op 0: evaluate,
    1: delta of m parts, 2: commit."""
    @numba.njit(cache=True)
    def flat_entry(F, op, m):
        d = 0.0
        if op == 0:
            evaluate(F)
        elif op == 1:
            d = delta(F, m)
        elif key:
            commit(F)
        return d
    return flat_entry


# ============================================================================ builder
class _Unknown(Exception):
    pass


class _B:
    """Tables under construction."""

    def __init__(self, T):
        self.bv = T.bv
        self.term = []              # (i, x, y, b, w, z, d)
        self.L, self.Lf, self.D, self.Df, self.Pi, self.Pf = [], [], [], [], [], []
        self.layers, self.ok = [], []
        self.I, self.F = [], []
        self.gnd = None
        self.kn = 1                 # scratch length
        hr = self.bv._hraster
        self.hs = sorted({float(h) for s in (1, -1) for h in np.unique(hr[s][3])} | {INF})

    def terms(self, ts, w=()):
        a = len(self.term)
        self.term += [(t.i, t.lx, t.ly, False, float(w[k]) if len(w) else 0.0, 0.0, 0.0) for k, t in enumerate(ts)]
        self.kn = max(self.kn, len(ts))
        return a, len(self.term)

    def loop(self, c):
        a = len(self.term)
        self.term += list(zip(c.l_ti, c.l_lx, c.l_ly, c.l_body, c.l_w, c.l_zb, c.l_bd))
        self.kn = max(self.kn, c.n)
        if self.gnd is None:
            self.gnd = c.gnd_nets
        elif self.gnd != c.gnd_nets:
            raise _Unknown("loops of two ground sets")
        self.L.append((a, c.n, c.g))
        self.Lf.append((c.cos_min, c.detour, c.rvia))
        return len(self.L) - 1

    def layer(self, ly):
        if ly not in self.layers:
            self.layers.append(ly)
        return self.layers.index(ly)

    def pieces(self, ly, nets):
        a = len(self.ok)
        self.ok += [n in nets for n in self.bv.zone_labels(ly)[1]]
        return a

    def entry(self, c):
        """(kind, index) of a LoopComp or DecapLoop."""
        if type(c) is LoopComp:
            return C_LOOP, self.loop(c)
        if type(c) is not DecapLoop:
            raise _Unknown(type(c).__name__)
        l = self.loop(c.loop)
        a = len(self.Pi)
        for lr, lg, d in c.pairs or ():
            if self.bv.zone_labels(lr)[0] is None or self.bv.zone_labels(lg)[0] is None:
                continue            # no piece on it: never joined
            self.Pi.append((self.layer(lr), self.layer(lg), self.pieces(lr, {c.rail}), self.pieces(lg, c.gnd)))
            h = [min(c._depth(s, lr), c._depth(s, lg)) for s in (1, -1)]
            self.Pf.append((d, c.mc(h[0]), c.mc(h[1]), c.mi(h[0]), c.mi(h[1])))
        self.D.append((l, a, len(self.Pi)))
        self.Df.append(c.r)
        return C_DECAP, len(self.D) - 1

    def by_h(self, f):
        a = len(self.F)
        for h in self.hs:
            self.F += [h, *f(h)]
        return a, len(self.hs)

    def comp(self, c, ent):
        """(type and indices, floats) of a component."""
        from .distribution import TransportComp
        t = type(c)
        if isinstance(c, _Coupled):
            return (C_COUPLED, *c.pid), ()
        if t in (LoopComp, DecapLoop):
            e = ent[id(c)] = self.entry(c)
            return e, ()
        if t is NearestLoopComp:
            es = [self.entry(x) for x in c.loops]
            a = len(self.I)
            for k, i in es:
                l = self.D[i][0] if k == C_DECAP else i
                self.I += [self.L[l][0], k, i]
            return (C_NEAR, a, len(es), self.I[a] + 1), ()
        if t is DecapPairLoop:
            ea, eb = (ent.get(id(x)) or self.entry(x) for x in (c.a, c.b))
            return (C_PAIR, *ea, *eb, self.loop(c.pair)), ()
        if t is FeedComp:
            return (C_FEED, *self.terms(c.T)), (c.alpha,)
        if t is TreeLossComp:
            return (C_TREE, *self.terms(c.T, c.amps)), (c.wc, c.kipc, c.rsq)
        if t is CrystalComp:
            a, m = self.terms(c.ti)
            _, b = self.terms(c.to)
            return (C_XTAL, a, m, b, *self.by_h(lambda h: (c._cprime(h),))), (c.s, c.detour)
        if t is CrystalClearanceComp:
            a, m = self.terms(c.tic)
            _, b = self.terms(c.ty)
            return (C_XCLEAR, a, m, b), (c.d_min,)
        if t is EsdComp:
            a, _ = self.terms([c.tc, c.tp] + ([c.ti] if c.ti is not None else []))
            return (C_ESD, a, int(c.ti is not None), *self.by_h(c.consts)), (c.detour,)
        if t is TransportComp:
            return self.transport(c)
        raise _Unknown(t.__name__)

    def transport(self, c):
        import shapely
        pour = {}
        for net, gs in c.pours.items():
            rows = []
            for g in gs:
                a = len(self.F)
                for ring in shapely.get_rings(g):
                    xy = shapely.get_coordinates(ring)
                    self.F += np.hstack([xy[:-1], xy[1:]]).ravel().tolist()
                rows += [a, (len(self.F) - a) // 4]
            pour[net] = len(self.I)
            self.I += [len(gs), *rows]
        hops = []
        for ta, tb in c.hops:
            hops += [self.terms([ta, tb])[0], pour.get(tb.net, -1)]
        a = len(self.I)
        self.I += hops
        self.kn = max(self.kn, len(c.hops))
        p = len(self.I)
        for _, ix in c.paths:
            self.I += [len(ix), *ix]
        f = len(self.F)
        self.F += [x for x, _ in c.paths]
        return (C_TRANSPORT, a, len(c.hops), p, len(c.paths), f), (c.c, c.i_tot)


def _arr(rows, dtype, w=None):
    a = np.array(rows, dtype)
    if w is not None:
        a = a.reshape(-1, w)
    return a if len(a) else np.zeros((1,) if w is None else (1, w), dtype)


def _csr(lists):
    ptr = np.zeros(len(lists) + 1, np.int64)
    ptr[1:] = np.cumsum([len(x) for x in lists])
    return ptr, _arr([v for x in lists for v in x], np.int64)


def _tables(T, st):
    b = _B(T)
    n = len(T.uids)
    comps = [(k, c) for k, s in enumerate(T.structs) for c in s.comps]
    ent = {}
    rows = [b.comp(c, ent) for _, c in comps]
    nc = len(comps)
    t = np.zeros((max(1, nc), 6), np.int64)
    f = np.zeros((max(1, nc), 3))
    for q, (ti, tf) in enumerate(rows):
        t[q, :len(ti)] = ti
        f[q, :len(tf)] = tf
    bv = T.bv
    x0, y0, res, Hf, Nf = bv._hraster[1]
    _, _, _, Hb, Nb = bv._hraster[-1]
    zg = bv.cover_grid
    kn = T.knobs
    P = Pose(np.array([bv.clearance, bv.thickness, x0, y0, res, zg[0], zg[1], zg[2], kn.barrier, kn.u_sat, bv.er],
                      float),
             st.Xa.copy(), st.Ya.copy(), st.Ca.copy(), st.Sa.copy(), st.Ga.copy(), Hf, Hb, Nf, Nb,
             bv.gmask(b.gnd or ()), np.zeros(n, np.int64))
    tm = list(zip(*b.term)) or [[]] * 7
    C = Comp(*(_arr(tm[q], d) for q, d in enumerate((np.int64, float, float, np.bool_, float, float, float))),
             _arr(b.L, np.int64, 3), _arr(b.Lf, float, 3), _arr(b.D, np.int64, 3), _arr(b.Df, float),
             _arr(b.Pi, np.int64, 4), _arr(b.Pf, float, 5),
             np.stack([bv.zone_labels(ly)[0] for ly in b.layers]) if b.layers else -np.ones((1, 1, 1), np.int32),
             _arr(b.ok, np.bool_), t, f, _arr(b.I, np.int64), _arr(b.F, float), -np.ones((max(1, nc), 2), np.int64),
             np.zeros((5, b.kn)), np.zeros(b.kn, np.bool_), np.zeros(b.kn, np.int64), np.zeros(b.kn, np.int64))
    e = T.engine
    if e is None:
        from .structures import CouplingEngine
        e = CouplingEngine(bv, [])
    E = Coup(*(getattr(e, k) for k in ("LT_i", "LT_xy", "L_meta", "L_f", "NT_i", "NT_xya", "N_meta", "N_w", "Lp", "Lk",
                                       "Cp", "Ck")),
             *(getattr(e, k).copy() for k in ("GP", "Lc", "Ls", "PX", "PY", "PA", "PC", "Nc", "Ns")),
             *J.GAUSS, *(np.zeros_like(x) for x in _scratch(int(e.L_meta[:, 1].max(initial=0)))),
             np.zeros(max(1, e.n_l), np.int64), np.zeros(max(1, e.n_c), np.int64), np.zeros(max(1, e.n_l)), np.zeros(max(1, e.n_c)), np.zeros(1, np.int64))
    E.Ls[:] = -1
    E.Ns[:] = -1
    first = np.cumsum([0] + [len(s.comps) for s in T.structs])
    at = {(k, ci): int(first[k]) + ci for k, s in enumerate(T.structs) for ci in range(len(s.comps))}
    lp, ll = _csr([[at[kc] for kc in T._eng_l.get(i, ((), ()))[1]] for i in range(n)])
    cp, cl = _csr([[at[kc] for kc in T._eng_c.get(i, ((), ()))[1]] for i in range(n)])
    op, ol = _csr([[at[(k, ci)] for k, ci, _ in T._own.get(i, ())] for i in range(n)])
    ns = len(T.structs)
    cmax = max([1] + [len(s.comps) for s in T.structs])
    kseen = np.zeros((max(1, nc, ns), 2), np.int64)
    kseen[:nc, 0] = [k for k, _ in comps]
    wt = [w for s in T.structs for w in (s.info.get('weights') or [1.0] * len(s.comps))] if ns else []
    S = Strc(first.astype(np.int64), _arr([REDUCE.get(s.reduce, 0) for s in T.structs], np.int64),
             _arr([s.alloc.value for s in T.structs], float),
             _arr([s.conf if kn.use_confidence else 1.0 for s in T.structs], float), _arr(wt, float),
             _arr([isinstance(c, _Coupled) for _, c in comps], np.bool_), lp, ll, cp, cl, op, ol,
             np.zeros((max(1, nc), 2)), np.zeros(ns), np.zeros((max(1, nc), 2), np.int64),
             np.zeros(2 * nc + 1, np.int64), np.zeros(2 * nc + 1, np.int64), np.zeros(1), kseen,
             np.zeros(ns + 1, np.int64), np.zeros(ns + 1), np.zeros((max(1, nc), 2)), np.zeros(cmax),
             np.zeros((cmax + 1, cmax + 2)), np.zeros(n + 1, np.int64), np.zeros((n + 1, 4)), np.zeros(4, np.int64))
    return P, C, E, S, _thermal(T, n)


def _thermal(T, n):
    th = T.thermal
    q = np.zeros(1 + n, np.int64)
    tof = -np.ones(max(1, n), np.int64)
    if th is None:
        z, i = np.zeros(1), np.zeros(1, np.int64)
        return Th(np.zeros(6), i, i.copy(), i, z, z, z, z, z, np.zeros((1, 1)), z, z, tof, z, z, np.zeros((1, 1)),
                  np.zeros((1, 1)), i.copy(), q)
    for i in T.th_parts:
        q[1 + i] = 1
    for t, i in enumerate(th.targets):
        tof[i] = t                      # as Terms._th_ti: a part listed twice is its last target
    nt, ns = len(th.targets), len(th.src)
    m = max(1, min(n, nt))
    TT = np.array(T._th_current(), float)
    return Th(np.array([th.T_mean, th.tail, th.norm, th.lam, T._th_c, 0.0], float), th._tidx, np.array([ns], np.int64),
              th._sidx, th.P, th.a, th.selfcorr, T._th_a, T._th_cf, np.ascontiguousarray(th.G).copy(), TT, TT.copy(),
              tof, th._boxa, th.ms, np.zeros((m, nt)), np.zeros((m, ns)), np.zeros(m, np.int64), q)


class FlatTerms:
    """The arrays (F) of a Terms at `poses`; part ids are the Terms' own (index). `evaluate`: a compiled function
    that runs the kernel of that name on F (haslam.place.slowmoves has one in its loop; the default is _entry's)."""

    def __init__(self, terms, poses, evaluate=None):
        terms.total(poses)                          # syncs its poses; its values are the reference below
        self.terms = terms
        self.index = terms.u2i
        self.F = Flat(*_tables(terms, terms.st))
        self._evaluate = evaluate or (lambda F: _entry(source_key())(F, 0, 0))
        self._evaluate(self.F)

    def mismatch(self):
        """The structure and its (flat, Terms) costs furthest apart beyond TOL, or None."""
        ref, S = self.terms._scost, self.F.S
        bad = [(abs(a - b), s.id, float(a), b) for a, b, s in zip(S.cost, ref, self.terms.structs)
               if not (a == b or abs(a - b) <= TOL * max(1.0, abs(b)))]
        return max(bad)[1:] if bad else None

    def total(self):
        """The running total: the sum of the structures' costs and the thermal cost."""
        return sum(self.F.S.cost.tolist()) + (float(self.F.H.f[H_COST]) if self.terms.thermal is not None else 0.0)

    def scratch(self):
        """The total from scratch at the current poses (the thermal part from the running field)."""
        S = self.F.S._replace(v=np.zeros_like(self.F.S.v), cost=np.zeros_like(self.F.S.cost))
        self._evaluate(self.F._replace(S=S))
        return sum(S.cost.tolist()) + (float(self.F.H.f[H_COST]) if self.terms.thermal is not None else 0.0)

    def _set(self, moves):
        S, r = self.F.S, 0
        for u, (x, y, rot, _side) in moves:
            i = self.index.get(u)
            if i is None:
                continue
            S.pi[r] = i
            S.pp[r] = (x, y, *cos_sin(rot))
            r += 1
        return r

    def delta(self, moves):
        """Terms.delta of [(uuid, (x, y, rot, side))], each part on its own side; the move is pending."""
        return _entry(source_key())(self.F, 1, self._set(moves))

    def commit(self):
        _entry(source_key())(self.F, 2, 0)


def cos_sin(rot):
    """structures.State.set's cosine and sine of a rotation in degrees."""
    r = float(rot) % 360.0
    if r % 90.0 == 0.0:
        return ((1.0, 0.0), (0.0, 1.0), (-1.0, 0.0), (0.0, -1.0))[int(r // 90.0)]
    r = math.radians(r)
    return math.cos(r), math.sin(r)


def flatten(terms, poses, evaluate=None):
    """(FlatTerms, None), or (None, why Terms has to price in Python)."""
    from .place_terms import Terms
    if type(terms) is not Terms:
        return None, f"{type(terms).__name__} is not place_terms.Terms"
    if terms.kern is None and (terms.structs or terms.thermal is not None):
        return None, "compiled kernels are off"
    try:
        f = FlatTerms(terms, poses, evaluate)
    except _Unknown as e:
        return None, f"no compiled form of {e}"
    bad = f.mismatch()
    if bad is not None:
        return None, f"structure {bad[0]}: compiled {bad[1]:.12g}, Python {bad[2]:.12g}"
    return f, None
