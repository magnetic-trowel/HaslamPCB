# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verification (no bug): haslam.em.strips kernels, matrix assembly and MNA solve against independent computations.

1. pair_mutual (Hoer-Love near, 3 x 2 Gauss far) against a 24-point Gauss quadrature of the filament closed form
   over both cross-sections; reciprocity.
2. mutuals() of a network with two tiled planes on different layers (one with a hole), a two-filament track with a
   corner, an oblique staircase and two vias: every entry against a direct evaluation of its pair (translation
   tables, layer flip, vias' tube rule), symmetry, positive definiteness, zero cross-axis blocks.
3. System.solve against nodal analysis Y = D^T Z^-1 D solved separately; energy_L = Im(Z_port) / w and
   dissipation_R = Re(Z_port) (Tellegen); the DC limit.
4. A straight track's L and R against one bar's; refine(): the nested currents keep the energy and the dissipation.
"""
import math

import numpy as np
from shapely.geometry import Polygon, box

from haslam.em import kernels as KN
from haslam.em import strips as ST
from haslam.em.mesh import Layer

MM, T = 1e-3, 0.035


def brute(a, b, n=24):
    g, w = np.polynomial.legendre.leggauss(n)
    u, w = (g + 1) / 2, w / 2
    ya, yb = a[2] + (a[3] - a[2]) * u, b[2] + (b[3] - b[2]) * u
    za, zb = a[4] + (a[5] - a[4]) * u, b[4] + (b[5] - b[4]) * u
    tot = 0.0
    for i in range(n):
        for j in range(n):
            d = np.sqrt((ya[i] - yb[j]) ** 2 + (za[:, None] - zb[None, :]) ** 2)
            tot += w[i] * w[j] * np.sum(w[:, None] * w[None, :] * KN.fil_mutual(a[0], a[1], b[0], b[1], d))
    return tot


def nodal(net, L, f, inj):
    ar = net.arrays()
    nb, nl, nn, w = ar.nb, len(net.lumps), len(net.keys), 2 * math.pi * f
    Z = np.zeros((nb + nl, nb + nl), complex)
    Z[:nb, :nb] = 1j * w * L + np.diag(ar.R)
    for k, q in enumerate(net.lumps):
        Z[nb + k, nb + k] = q.z(w)
    D = np.zeros((nb + nl, nn))
    for r, (x, y) in enumerate(zip(list(ar.na) + [q.na for q in net.lumps], list(ar.nb_) + [q.nb for q in net.lumps])):
        D[r, x], D[r, y] = 1, -1
    Y = D.T @ np.linalg.solve(Z, D)
    s = np.zeros(nn, complex)
    for n, v in inj.items():
        s[n] = v
    lab = net.components()
    keep = np.ones(nn, bool)
    for c in set(lab):
        keep[np.nonzero(lab == c)[0][0]] = False
    phi = np.zeros(nn, complex)
    phi[keep] = np.linalg.solve(Y[np.ix_(keep, keep)], s[keep])
    return np.linalg.solve(Z, D @ phi), phi


if __name__ == "__main__":
    rng = np.random.default_rng(1)
    worst = 0.0
    for _ in range(200):
        wa, wb = rng.uniform(0.1, 1, 2) * MM
        la, lb = rng.uniform(0.1, 3, 2) * MM
        a = np.array([0, la, 0, wa, 0, T * MM])
        x, y, z = rng.uniform(-5, 5) * MM, wa + 0.02 * MM + rng.uniform(0, 12) * MM, rng.choice([0, 0.2, 1.5]) * MM
        b = np.array([x, x + lb, y, y + wb, z, z + T * MM])
        m, m2, r = ST.pair_mutual(a[None], b[None])[0, 0], ST.pair_mutual(b[None], a[None])[0, 0], brute(a, b)
        sc = math.sqrt(ST.pair_mutual(a[None], a[None])[0, 0] * ST.pair_mutual(b[None], b[None])[0, 0])
        worst = max(worst, abs(m - r) / sc, abs(m - m2) / sc)
    print(f"1. pair_mutual vs quadrature and reciprocity, worst |dM| / sqrt(La Lb): {worst:.1e}")

    net = ST.Network([Layer("T", 1.535, T), Layer("I", 0.3, T), Layer("B", 0.0, T)], origin=(0, 0), pitch=0.5)
    net.plane(box(0, 0, 6, 4).difference(box(2.2, 1.2, 3.1, 2.3)), "B", "gnd", 0.5)
    net.plane(Polygon([(0.3, 0.2), (5.2, 0.2), (5.2, 3.3), (2.6, 3.9), (0.3, 3.3)]), "I", "gnd", 0.5)
    a, b, c = net.node("a"), net.node("b"), net.node("c")
    net.track([(1, 1), (4, 1), (4, 3)], 0.3, "T", a, b, nw=2)
    net.strip((4, 3), (1.2, 1.4), 0.25, "T", b, c)
    net.via(1, 1, ["T", "I", "B"], 0.3, land={"T": a}, net="gnd")
    net.via(1.2, 1.4, ["T", "B"], 0.3, land={"T": c}, net="gnd")
    L = ST.mutuals(net)
    ar = net.arrays()
    ref = np.zeros_like(L)
    for ax in (0, 1):
        ii = np.nonzero(ar.ax == ax)[0]
        bx = ar.box[ii] if ax == 0 else ar.box[ii][:, [2, 3, 0, 1, 4, 5]]
        ref[np.ix_(ii, ii)] = ST.pair_mutual(bx, bx)
    vi = np.nonzero(ar.ax == 2)[0]
    for i in vi:
        for j in vi:
            d = math.hypot(ar.box[i][0] - ar.box[j][0], ar.box[i][2] - ar.box[j][2]) or max(ar.rad[i], ar.rad[j])
            ref[i, j] = KN.fil_mutual(ar.box[i][4], ar.box[i][5], ar.box[j][4], ar.box[j][5], d)
    sc = np.sqrt(np.outer(np.diag(ref), np.diag(ref)))
    ev = np.linalg.eigvalsh(L)
    print(f"2. {ar.nb} bars: assembled vs direct {(np.abs(L - ref) / sc).max():.1e}; asymmetry {np.abs(L - L.T).max():.1e}; "
          f"eigenvalues {ev.min():.2e} .. {ev.max():.2e} H; x-y block {np.abs(L[np.ix_(ar.ax == 0, ar.ax == 1)]).max():.1e}")
    for f in (0.0, 1e5, 1e7):
        S = ST.System(net, L, f)
        x = S.solve(inj={a: 1.0, b: -1.0})
        I, phi = nodal(net, L, f, {a: 1.0, b: -1.0})
        Zp = phi[a] - phi[b]
        w = 2 * math.pi * f
        print(f"3. f {f:g}: currents vs nodal analysis {np.abs(x[:S.nb + S.nl] - I).max():.1e} A; energy_L {S.energy_L(x):.9e} "
              f"Im Z / w {(Zp.imag / w if w else float('nan')):.9e}; dissipation_R {S.dissipation_R(x):.9e} Re Z {Zp.real:.9e}")
        if f == 1e7:
            fine = ST.refine(net)
            If = ST.nest(net, fine, x[:S.nb])
            Lf = ST.mutuals(fine)
            e = float(np.real(np.vdot(If, Lf @ If)))
            r = float(np.sum(fine.arrays().R * np.abs(If) ** 2))
            r0 = float(np.sum(ar.R * np.abs(x[:S.nb]) ** 2))
            print(f"4. refine: nested energy / coarse {e / S.energy_L(x):.12f}; nested bar dissipation / coarse {r / r0:.12f}")
    bar = np.array([[0, 10, 0, 0.5, 0, T]]) * MM
    Lref, Rref = ST.pair_mutual(bar, bar)[0, 0], 10e-3 / (ST.SIGMA * 0.5e-3 * T * 1e-3)
    for nw in (1, 2):
        n1 = ST.Network([Layer("T", 0, T)])
        p, q = n1.node("a"), n1.node("b")
        n1.strip((0, 0.25), (10, 0.25), 0.5, "T", p, q, nw=nw)
        S = ST.System(n1, ST.mutuals(n1), 0.0)
        x = S.solve(inj={p: 1.0, q: -1.0})
        print(f"4. straight 10 x 0.5 mm track, nw {nw}, 20 bars long: L / one bar {S.energy_L(x) / Lref:.9f}, R / one bar "
              f"{S.dissipation_R(x) / Rref:.9f}")
