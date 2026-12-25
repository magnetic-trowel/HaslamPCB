# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent inductance of the coupon's structures: a dense partial-element solve that shares no code with haslam.

    python peec.py [STRUCTURE ...] [--f 30e6] [--refine 1.0]

The copper of one structure (its own frame, so an angle never meets a grid) is cut by one graded tensor grid whose lines
follow every copper edge, so widths, slots and gaps are exact at any refinement. Bars run between cell centres, each layer
split through its thickness; vias are tubes. Mutuals: the closed form of two parallel filaments averaged over both cross
sections by quadrature. Value: Z21, volts at port 2 per ampere at port 1.
"""
from __future__ import annotations

import argparse
import sys

import numba as nb
import numpy as np

import structures as S

MU0, SIG, MM = 4e-7 * np.pi, 5.8e7, 1e-3
PLATING = 0.020


def layer_z():
    z, out = 0.0, {}
    for r in reversed(S.STACK):
        if r[0].endswith(".Cu"):
            out[r[0]] = (z, z + r[1])
        z += r[1]
    return out


@nb.njit(cache=True, fastmath=False)
def fil(a, b, c, d, r2):
    """Integral of 1/|r - r'| over filaments [a, b] and [c, d] on parallel lines sqrt(r2) apart."""
    def g(u):
        s = np.sqrt(u * u + r2)
        return u * np.log(u + s) - s if u >= 0 else u * (np.log(r2) - np.log(s - u)) - s
    return g(b - c) - g(a - c) - g(b - d) + g(a - d)


@nb.njit(parallel=True, cache=True)
def mutuals(A, g1, w1, g2, w2, near_n):
    """A: (n, 6) l0 l1 u0 u1 z0 z1 in mm, all directed along l. Returns the partial inductance matrix (H).

    Far pairs: Gauss points across the widths. Near ones: midpoints, spaced below the distance between the two sheets (the
    midpoint rule then errs by exp(-2 pi z/d)), or near_n and near_n + 1 of them for bars of one conductor."""
    n = len(A)
    M = np.zeros((n, n))
    for i in nb.prange(n):
        a = A[i]
        za, ta, ua, wa = 0.5 * (a[4] + a[5]), a[5] - a[4], 0.5 * (a[2] + a[3]), a[3] - a[2]
        for j in range(i, n):
            b = A[j]
            zb, tb, ub, wb = 0.5 * (b[4] + b[5]), b[5] - b[4], 0.5 * (b[2] + b[3]), b[3] - b[2]
            du = max(0.0, max(a[2], b[2]) - min(a[3], b[3]))
            dl = max(0.0, max(a[0], b[0]) - min(a[1], b[1]))
            dz, size = abs(za - zb), max(wa, wb, ta, tb)
            q = np.sqrt(du * du + dz * dz + dl * dl) / size
            s = 0.0
            if q > 1.5:
                g, w = (g1, w1) if q > 6 else (g2, w2)
                for p in range(len(g)):
                    for r in range(len(g)):
                        d = ua + 0.5 * g[p] * wa - ub - 0.5 * g[r] * wb
                        s += w[p] * w[r] / 4 * fil(a[0], a[1], b[0], b[1], d * d + dz * dz + 1e-12)
            else:
                if dz > 0.6 * (ta + tb):                      # two sheets with a gap between
                    na, nc = min(4 * near_n, max(2, int(np.ceil(wa / (0.8 * dz))))), min(4 * near_n, max(2, int(np.ceil(wb / (0.8 * dz)))))
                    ns = 1
                else:
                    na, nc, ns = near_n, near_n + 1, 2
                for p in range(na):
                    xa = ua + ((p + 0.5) / na - 0.5) * wa
                    for r in range(nc):
                        d = xa - ub - ((r + 0.5) / nc - 0.5) * wb
                        for m in range(ns):
                            z1 = za + (m - 0.5) * 0.57735 * ta if ns == 2 else za
                            for k in range(ns):
                                z2 = zb + (k - 0.5) * 0.45 * tb if ns == 2 else zb
                                s += fil(a[0], a[1], b[0], b[1], d * d + (z1 - z2) ** 2 + 1e-12) / (na * nc * ns * ns)
            M[i, j] = M[j, i] = s * MU0 / (4 * np.pi) * MM
    return M


def lines(edges, lo, hi, s0, grow, smax, tol=0.03):
    """Grid lines through every edge (edges closer than tol share one), the spacing growing away from the edges."""
    keep = [lo]
    for x in sorted(edges):
        if x - keep[-1] > tol and hi - x > tol:
            keep.append(x)
    keep.append(hi)
    out = []
    for a, b in zip(keep[:-1], keep[1:]):
        half, d, p = (b - a) / 2, s0, [0.0]
        while p[-1] < half:
            p.append(p[-1] + d)
            d = min(d * grow, smax)
        p = np.array(p) * half / p[-1]
        out += list(a + p[:-1]) + list((b - p[::-1])[:-1])
    return np.array(out + [hi])


SQ = np.sqrt(np.pi) / 2           # a round pad, hole or track end as the square of equal area


def shapes(s):
    """({layer: [(x0, y0, x1, y1, copper?)]} painted in order, vias, two ports ((x, y, radius) on F.Cu), frame.

    The launches are left out: their conductors carry the port currents over a close plane at right angles to the DUT, and
    a shunt-through reading does not see them. The ports are where they join: the track's two edges at the tee, or the
    tops of the two power vias."""
    dut, dec = s.get("dut"), s.get("decap")
    out = {l: [] for l in S.CU}
    vias, zone_net = [], {}
    xm = dut["length"] if dut else 8.2
    win = (-3.0, -6.2, xm + 3.5, 6.2) if (dut and (dut["slot"] or dut["deep"])) else (-3.0, -4.0, xm + 3.0, 4.0)
    out["In1.Cu"].append((*win, True))
    for l, b in s["keepouts"]:
        out[l].append((*b, False))
    for net, l, b in s["zones"]:
        out[l].append((*b, True))
        zone_net[l] = net
    ra = SQ * (S.VIA[0] / 2 + 0.3)
    for net, x, y in s["vias"]:
        if abs(y) > S.LAUNCH_D - 1.0:                                 # the connectors' ground stitching
            continue
        on, stitch = [], bool(dut and dut["deep"] and abs(x - 1.3) < 1e-6)
        for l in S.CU[:3]:
            if l == "F.Cu":
                if not stitch:
                    on.append(l)
                    if dec and x == 0:                                # a power via's top: only its potential is read
                        out[l].append((x - ra, y - ra, x + ra, y + ra, True))
                continue
            last = [bx for bx in out[l] if bx[0] < x < bx[2] and bx[1] < y < bx[3]]
            if not last or not last[-1][4]:
                continue
            if {"In1.Cu": "GND"}.get(l, zone_net.get(l)) == net:
                on.append(l)
            else:                                                     # antipad
                out[l].append((x - ra, y - ra, x + ra, y + ra, False))
        vias.append((x, y, on))
    for net, l, a, b, w in s["tracks"]:
        if l != "F.Cu" or a[0] == b[0] == 0 or abs(a[1]) > 3:
            continue
        flat, e = abs(b[1] - a[1]) < 1e-9, SQ * (S.VIA[0] if dec else w) / 2       # a decap's tracks end in a via pad
        ex, ey = (e, w / 2) if flat else (w / 2, e)
        out[l].append((min(a[0], b[0]) - ex, min(a[1], b[1]) - ey, max(a[0], b[0]) + ex, max(a[1], b[1]) + ey, True))
    for q in s["parts"]:
        if q["kind"] == "tie":
            out["F.Cu"].append((q["x"] - q["left"], -q["h"] / 2, q["x"] + q["right"], q["h"] / 2, True))
        if q["kind"] == "short0402":
            out["F.Cu"].append((q["x"] - 0.78, -0.25, q["x"] + 0.78, 0.25, True))
    if dec:
        return out, vias, ((0.0, -2.0, 0.2), (0.0, 2.0, 0.2)), win
    e = (dut["w"] if dut["length"] > 1 else dut["tie_h"]) / 2 - 0.02
    return out, vias, ((0.0, -e, 0.1), (0.0, e, 0.1)), win


def solve(s, f=30e6, refine=1.0, scale_h=1.0, dw=0.0, subs=(3, 2, 1)):
    """(R, L) of Z21 in ohm and H. scale_h: the outer prepreg's thickness; dw: mm added to every F.Cu width."""
    sh, vias, ports, win = shapes(s)
    lz = layer_z()
    dh = 0.0994 * (scale_h - 1)
    lz["F.Cu"] = tuple(z + dh for z in lz["F.Cu"])
    sh["F.Cu"] = [(a - dw / 2, b - dw / 2, c + dw / 2, d + dw / 2, k) for a, b, c, d, k in sh["F.Cu"]]
    used = [l for l in S.CU[:3] if sh[l]]
    dec = bool(s.get("decap"))
    if dec:                       # the loop is a core thick: slices within a layer do not matter, the planes' area does
        subs = (2, 1, 1)
    s0 = (0.2 if dec else 0.1) / refine
    ex = [q for l in used for b in sh[l] for q in (b[0], b[2])]
    ey = [q for l in used for b in sh[l] for q in (b[1], b[3])]
    grow, smax = 1 + 1.2 / refine, 1.6 / refine
    X, Y = lines(ex, win[0], win[2], s0, grow, smax), lines(ey, win[1], win[3], s0, grow, smax)
    cx, cy = (X[1:] + X[:-1]) / 2, (Y[1:] + Y[:-1]) / 2
    nx, ny = len(cx), len(cy)
    node, n = {}, 0
    for l in used:
        m = np.zeros((ny, nx), bool)
        for a, b, c, d, k in sh[l]:
            m[np.ix_((cy > b) & (cy < d), (cx > a) & (cx < c))] = k
        idx = np.full((ny, nx), -1)
        idx[m] = np.arange(m.sum()) + n
        n += int(m.sum())
        node[l] = idx
    par = np.arange(n)

    def near(l, x, y, r):
        """The copper cells within r of a point, tied into one node (a barrel's or a connector pad's contact)."""
        j, i = np.nonzero((node[l] >= 0) & ((cx[None] - x) ** 2 + (cy[:, None] - y) ** 2 <= r * r))
        if not len(j):
            jj, ii = np.nonzero(node[l] >= 0)
            k = np.argmin((cx[ii] - x) ** 2 + (cy[jj] - y) ** 2)
            j, i = jj[k:k + 1], ii[k:k + 1]
        ks = node[l][j, i]
        r0 = par[ks[0]]
        for k in ks:
            par[par == par[k]] = r0
        return ks[0]
    B = {"x": [], "y": [], "z": []}
    E = {"x": [], "y": [], "z": []}
    Rz = []
    for l, ns in zip(used, subs):
        z0, z1 = lz[l]
        # thinner slices toward the facing copper: the bottom of F.Cu, the top of In1, the bottom of In2's upper side
        c = np.cumsum(np.array([0.0] + [1.0, 1.7, 2.9][:ns]))
        c /= c[-1]
        zz = z0 + c * (z1 - z0) if l == "F.Cu" else z1 - c * (z1 - z0)
        idx = node[l]
        for k in range(ns):
            za, zb = sorted((zz[k], zz[k + 1]))
            j, i = np.nonzero((idx[:, :-1] >= 0) & (idx[:, 1:] >= 0))
            B["x"] += list(np.column_stack([cx[i], cx[i + 1], Y[j], Y[j + 1], 0 * i + za, 0 * i + zb]))
            E["x"] += list(np.column_stack([idx[j, i], idx[j, i + 1]]))
            j, i = np.nonzero((idx[:-1] >= 0) & (idx[1:] >= 0))
            B["y"] += list(np.column_stack([cy[j], cy[j + 1], X[i], X[i + 1], 0 * i + za, 0 * i + zb]))
            E["y"] += list(np.column_stack([idx[j, i], idx[j + 1, i]]))
    tubes = []
    rv = S.VIA[1] / 2
    for x, y, on in vias:
        on = [l for l in on if l in node]
        ks = [near(l, x, y, rv + 0.06) for l in on]
        for a, b, ka, kb in zip(on[:-1], on[1:], ks[:-1], ks[1:]):
            za, zb = lz[b][1], lz[a][0]
            tubes.append((za, zb, x, y))
            E["z"].append((kb, ka))
            Rz.append((zb - za) * MM / (SIG * np.pi * (2 * rv + PLATING) * PLATING * MM * MM))
    # a power via's top is read against In1 where its launch reaches solid plane, beyond the antipad
    beyond = SQ * (S.VIA[0] / 2 + 0.3) + 0.2 if dec else 0.0
    pt = [(near("F.Cu", *p), near("In1.Cu", p[0], p[1] + np.sign(p[1]) * beyond, 0.3)) for p in ports]
    g = [np.polynomial.legendre.leggauss(k) for k in (1, 3)]
    blocks, Rs, Es = [], [], []
    for o in "xy":
        A = np.array(B[o])
        blocks.append(mutuals(A, *g[0], *g[1], 12))
        Rs.append((A[:, 1] - A[:, 0]) / ((A[:, 3] - A[:, 2]) * (A[:, 5] - A[:, 4])) / (SIG * MM))
        Es.append(np.array(E[o]))
    if tubes:
        n_t = len(tubes)
        M = np.zeros((n_t, n_t))
        for i, a in enumerate(tubes):
            for j, b in enumerate(tubes):
                r2 = (a[2] - b[2]) ** 2 + (a[3] - b[3]) ** 2
                M[i, j] = fil(a[0], a[1], b[0], b[1], max(r2, (rv + PLATING / 2) ** 2)) * MU0 / (4 * np.pi) * MM
        blocks.append(M)
        Rs.append(np.array(Rz))
        Es.append(np.array(E["z"]))
    w = 2 * np.pi * f
    root = par
    un, comp = np.unique(root, return_inverse=True)
    N = len(un)
    # drop the pieces the ports do not reach (an isolated pad), ground the far reference
    Yn = np.zeros((N, N), complex)
    from scipy.linalg import cho_factor, cho_solve, lu_factor, lu_solve
    for M, R, e in zip(blocks, Rs, Es):
        inc = np.zeros((len(R), N))
        np.add.at(inc, (np.arange(len(R)), comp[e[:, 0]]), 1.0)
        np.add.at(inc, (np.arange(len(R)), comp[e[:, 1]]), -1.0)
        if dec:                   # omega L is 15 times R or more here: the lossless solve is real, symmetric and 8 times cheaper
            Yn += inc.T @ cho_solve(cho_factor(M, overwrite_a=True, check_finite=False), inc, check_finite=False) / (1j * w)
            continue
        Yn += inc.T @ lu_solve(lu_factor(1j * w * M + np.diag(R), overwrite_a=True, check_finite=False), inc.astype(complex), check_finite=False)
    from scipy.sparse.csgraph import connected_components
    _, isl = connected_components(np.abs(Yn) > 1e-9 * np.abs(Yn).max())
    ref = comp[pt[0][1]]
    keep = np.nonzero((isl == isl[ref]) & (np.arange(N) != ref))[0]
    pos = -np.ones(N, int)
    pos[keep] = np.arange(len(keep))
    rhs = np.zeros(len(keep), complex)
    if pos[comp[pt[0][0]]] < 0:
        return float("nan"), float("nan"), sum(len(r) for r in Rs)
    rhs[pos[comp[pt[0][0]]]] = 1
    x = np.linalg.solve(Yn[np.ix_(keep, keep)], rhs)
    v = [x[pos[comp[q]]] if pos[comp[q]] >= 0 else 0.0 for q in pt[1]]
    z = v[0] - v[1]
    return float("nan") if dec else z.real, z.imag / w, sum(len(r) for r in Rs)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("names", nargs="*")
    ap.add_argument("--f", type=float, default=30e6)
    ap.add_argument("--refine", type=float, default=1.0)
    a = ap.parse_args(argv)
    for s in S.structures("em"):
        if s["name"].startswith("RS") or s["name"] in ("OPEN", "DOPEN") or (a.names and s["name"] not in a.names):
            continue
        r, l, n = solve(s, a.f, a.refine)
        print(f"{s['name']:6} R {r * 1e3:7.2f} mohm  L {l * 1e9:6.3f} nH  ({n} bars)", flush=True)


if __name__ == "__main__":
    sys.exit(main())
