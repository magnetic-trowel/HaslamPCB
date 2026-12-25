# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent steady temperatures of the thermal coupon: a 3-D finite-volume solve that shares no code with haslam.

    python heat3d.py [CELL ...] [--h 10]      (without --h: convection and radiation from textbook correlations)

The whole 100 x 100 mm board with its milled slots, one cell heated at a time: laminate resolved through its thickness,
copper as sheets, the trace's (or meander's) own temperature-dependent resistance. Prints the mean rise of what the 4-wire
taps read. Film: upward face Nu = 0.54 Ra^1/4, downward 0.27 Ra^1/4 on L = area / perimeter (McAdams), radiation at 0.9.
"""
from __future__ import annotations

import argparse
import sys

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as sla

import structures as S

K_CU, TCR, RHO = 390.0, 0.00393, 1.724e-5      # W/mK, 1/K, ohm mm
AMPS = dict(trace=3.0)
WATTS = dict(meander=0.5)


def film(dT, up, Ta=296.0):
    """W/m2K of one face at a local rise dT (K)."""
    dT = np.maximum(dT, 0.05)
    Tm = Ta + dT / 2
    k, nu, al = 0.026 * (Tm / 300) ** 0.8, 1.59e-5 * (Tm / 300) ** 1.7, 2.25e-5 * (Tm / 300) ** 1.7
    Lc = S.BOARD ** 2 / (4 * S.BOARD) * 1e-3
    Ra = 9.81 / Tm * dT * Lc ** 3 / (nu * al)
    Ts = Ta + dT
    return (0.54 if up else 0.27) * Ra ** 0.25 * k / Lc + 0.9 * 5.67e-8 * (Ts ** 2 + Ta ** 2) * (Ts + Ta)


def axis(lo, hi, c, fine, half, coarse):
    """Cell edges over 0..BOARD: `fine` within `half` of c, coarse elsewhere."""
    a, b = max(lo, c - half), min(hi, c + half)
    e = [np.linspace(lo, a, max(2, int(np.ceil((a - lo) / coarse)) + 1))[:-1] if a > lo else [],
         np.linspace(a, b, int(round((b - a) / fine)) + 1), np.linspace(b, hi, max(2, int(np.ceil((hi - b) / coarse)) + 1))[1:] if b < hi else []]
    return np.concatenate(e)


def solve(s, h=None, k_in=0.9, k_thru=0.33, t_scale=1.0, fine=0.25, log=None, slots=True):
    """dict(rise K, watts, k_per_w) of structure s at its test current or power."""
    kind, (cx, cy) = s["heat"]["kind"], s["at"]
    X, Y = axis(0, S.BOARD, cx, fine * 2 if kind == "trace" else fine, 21.0 if kind == "trace" else 7.0, 1.0), axis(0, S.BOARD, cy, fine, 7.0, 1.0)
    dx, dy = np.diff(X), np.diff(Y)
    xc, yc = (X[1:] + X[:-1]) / 2, (Y[1:] + Y[:-1]) / 2
    XX, YY = np.meshgrid(xc, yc)
    act = np.ones(XX.shape, bool)
    for x0, y0, x1, y1 in S.slots_th() if slots else ():
        act &= ~((XX > x0) & (XX < x1) & (YY > y0) & (YY < y1))
    # levels: copper sheets on the prepreg faces, the core in four slices between them
    lev, z, cu = [0.0], 0.0, {0: "F.Cu"}
    for r in S.STACK:
        if r[0].endswith(".Cu"):
            continue
        n = 4 if r[0] == "core" else 1
        for _ in range(n):
            z += r[1] / n
            lev.append(z)
        cu[len(lev) - 1] = "In1.Cu" if len(cu) == 1 else "In2.Cu" if len(cu) == 2 else "B.Cu"
    lev = np.array(lev)
    nz, thick = len(lev), {r[0]: r[1] for r in S.STACK if r[0].endswith(".Cu")}
    share = np.convolve(np.diff(lev), [0.5, 0.5])                      # laminate thickness each level carries in plane
    gx = np.full((nz, *XX.shape), 0.0) + (k_in * share * 1e-3)[:, None, None]
    gy = gx.copy()
    lv = {l: k for k, l in cu.items()}
    for t in S.structures("th"):
        ox, oy = t["at"]
        for _, l, (a, b, c, d) in t["zones"]:
            m = (XX > ox + a) & (XX < ox + c) & (YY > oy + b) & (YY < oy + d)
            for g in (gx, gy):
                g[lv[l]][m] += K_CU * thick[l] * t_scale * 1e-3
        for _, l, (xa, ya), (xb, yb), w in t["tracks"]:
            if w < 0.3:
                continue                                              # sense tracks and meander legs
            m = (XX > ox + min(xa, xb)) & (XX < ox + max(xa, xb)) & (abs(YY - oy - ya) < max(w, 0.5) / 2 + 1e-6)
            for g in (gx, gy):
                g[lv[l]][m] += K_CU * thick[l] * t_scale * 1e-3 * min(1, w / max(w, 0.5))
        if t["heat"]["kind"] == "meander":                            # legs run along y, half the area is copper
            m = (abs(XX - ox) < S.MEANDER["side"] / 2) & (abs(YY - oy) < S.MEANDER["side"] / 2)
            gy[0][m] += K_CU * thick["F.Cu"] * t_scale * 1e-3 * S.MEANDER["w"] / S.MEANDER["pitch"]
    if kind == "trace":
        hot = (abs(YY - cy) < s["heat"]["w"] / 2) & (abs(XX - cx) < 19.5)
        read = hot & (abs(XX - cx) < s["heat"]["gauge"] / 2)
    else:
        hot = read = (abs(XX - cx) < S.MEANDER["side"] / 2) & (abs(YY - cy) < S.MEANDER["side"] / 2)
    area = dx[None] * dy[:, None]
    idx = np.full((nz, *XX.shape), -1)
    idx[:, act] = np.arange(nz * act.sum()).reshape(nz, -1)
    I, J, G = [], [], []

    def link(a, b, g):
        k = (a >= 0) & (b >= 0)
        I.append(a[k]), J.append(b[k]), G.append(np.broadcast_to(g, a.shape)[k])
    for k in range(nz):
        link(idx[k][:, :-1], idx[k][:, 1:], dy[:, None] * 2 / (dx[None, :-1] / gx[k][:, :-1] + dx[None, 1:] / gx[k][:, 1:]))
        link(idx[k][:-1], idx[k][1:], dx[None] * 2 / (dy[:-1, None] / gy[k][:-1] + dy[1:, None] / gy[k][1:]))
        if k + 1 < nz:
            link(idx[k], idx[k + 1], k_thru * area * 1e-3 / (lev[k + 1] - lev[k]))
    I, J, G = map(np.concatenate, (I, J, G))
    n = nz * act.sum()
    A0 = sp.coo_matrix((np.r_[G, G, -G, -G], (np.r_[I, J, I, J], np.r_[I, J, J, I])), shape=(n, n)).tocsr()
    T = np.zeros(n)
    top, bot, ar = idx[0][act], idx[-1][act], area[act] * 1e-6
    for it in range(12):
        d = np.zeros(n)
        d[top] = ar * (h if h else film(T[top], True))
        d[bot] = ar * (h if h else film(T[bot], False))
        q = np.zeros(n)
        cells, a_hot = idx[0][hot], area[hot]
        if kind == "trace":
            R_mm = RHO / (s["heat"]["w"] * thick["F.Cu"] * t_scale)
            q[cells] = AMPS["trace"] ** 2 * R_mm / s["heat"]["w"] * a_hot * (1 + TCR * T[cells])
        else:
            q[cells] = WATTS["meander"] * a_hot * (1 + TCR * T[cells])
            q *= WATTS["meander"] / q.sum()
        A = (A0 + sp.diags(d)).tocsr()
        M = sp.diags(1 / A.diagonal())
        Tn, info = sla.cg(A, q, x0=T, rtol=1e-7, maxiter=20000, M=M)
        assert info == 0
        done, T = abs(Tn - T).max() < 0.005 * max(Tn.max(), 1), Tn
        if done:
            break
    r = float(np.average(T[idx[0][read]], weights=area[read]))
    return dict(rise=r, watts=float(q.sum()), k_per_w=r / float(q.sum()), peak=float(T.max()),
                h_mean=float((d[top].sum() / ar.sum() + d[bot].sum() / ar.sum()) / 2), n=int(n))


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("names", nargs="*")
    ap.add_argument("--h", type=float)
    ap.add_argument("--fine", type=float, default=0.25)
    a = ap.parse_args(argv)
    for s in S.structures("th"):
        if not a.names or s["name"] in a.names:
            print(s["name"], {k: round(v, 3) for k, v in solve(s, a.h, fine=a.fine).items()}, flush=True)


if __name__ == "__main__":
    sys.exit(main())
