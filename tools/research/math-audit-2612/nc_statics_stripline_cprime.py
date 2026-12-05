# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Inner-layer track between two planes: the closed forms the router prices with against the exact stripline.

Shows, for a zero-thickness strip of width w at hd above one plane and hu below another, in a uniform dielectric:
1. the static raster (haslam.em.static.Electrostatic, conductor on a buried interface) converges from below to the
   exact stripline C' and splits the charge between the planes as hd / (hd + hu): the buried-layer solver is right;
2. CapPrices.cprime (haslam.em.cprice), the router's C' "to everything else", adds two filled microstrips
   (one per plane) and reads 1.23-1.62x the raster's own value, 1.17-1.44x the exact one (a track with one plane
   is calibrated to the raster by raster_kappa, so only inner layers between two planes are over-priced);
3. the same sum as inductances in parallel (haslam.em.pnr, Lp = Lu || Ld) reads 0.60-0.75x the stripline's L';
4. the usual offset-stripline form, the mean of two centred striplines (Cohn), is exact when centred, 2 % low at
   hd : hu = 1 : 3 and 6-12 % low for a narrow strip at 1 : 5 to 1 : 12; times raster_kappa it is 0.83-0.97x the raster.

Exact reference: a 2-D method-of-moments solve with the closed-form Green's function between two grounded planes
(checked here against Cohn's K(k')/K(k) for the centred strip)."""
import math

import numpy as np
from scipy.special import ellipk

from haslam.em import cprice as CP
from haslam.em import static as ST
from haslam.em.mesh import Layer, Mesh
from haslam.em.pnr import strip_L_per_mm

EPS0, C0 = 8.8541878128e-12, 299792458.0


def cohn(w, b, er):
    """C' (F/m) of a zero-thickness strip centred between planes b apart: 4 eps K(k') / K(k), k = sech(pi w / 2b)."""
    k, kp = 1 / math.cosh(math.pi * w / (2 * b)), math.tanh(math.pi * w / (2 * b))
    return 4 * EPS0 * er * ellipk(kp * kp) / ellipk(k * k)


def mom(w, y0, b, er, n=400):
    """C' (F/m) of a strip at height y0 between grounded planes at 0 and b: collocation on cells graded to the edges,
    G = ln[(cosh(pi x / b) - cos(2 pi y0 / b)) / (cosh(pi x / b) - 1)] / (4 pi eps), the log part in closed form."""
    xe = -w / 2 * np.cos(np.linspace(0, math.pi, n + 1))
    xc, dx = 0.5 * (xe[1:] + xe[:-1]), np.diff(xe)
    g, wg = np.polynomial.legendre.leggauss(8)
    c2 = math.cos(2 * math.pi * y0 / b)

    def smooth(x):
        x = np.where(np.abs(x) < 1e-30, 1e-30, x)
        u = math.pi * x / b
        return np.log(np.cosh(u) - c2) - np.log((np.cosh(u) - 1) / x ** 2)

    def F(t):
        return -(2 * t * np.log(np.abs(np.where(t == 0, 1, t))) - 2 * t)
    P = np.zeros((n, n))
    for j in range(n):
        xm, hw = 0.5 * (xe[j] + xe[j + 1]), 0.5 * dx[j]
        sm = sum(wk * smooth(xm + hw * gk - xc) for gk, wk in zip(g, wg)) * hw
        P[:, j] = (F(xe[j + 1] - xc) - F(xe[j] - xc) + sm) / (4 * math.pi * EPS0 * er) / dx[j]
    return float(np.linalg.solve(P, np.ones(n)).sum())


def planes(length, gw, pitch, hd, hu):
    m = Mesh.over(0, -gw, length + 2, gw, pitch, [Layer("U", hd + hu, 0.035, 1), Layer("S", hd, 0.035, 1), Layer("G", 0, 0.035, 1)])
    m.rect(0, "UP", 0, -gw, length + 2, gw)
    m.rect(2, "GND", 0, -gw, length + 2, gw)
    return m


def solver(m, hd, hu, er):
    return ST.Electrostatic(m, ST.Stack([0.0, hd * 1e-3, (hd + hu) * 1e-3], [er, er]), [(hd + hu) * 1e-3, hd * 1e-3, 0.0])


def raster(w, hd, hu, er, pitch):
    """(C' of the strip, its part on the upper plane, on the lower) in F/m from two lengths (the ends cancel)."""
    out = []
    for length in (8.0, 16.0):
        m = planes(length, 3.0, pitch, hd, hu)
        m.rect(1, "S", 1, 0, 1 + length, w)                     # edges on cell boundaries
        C, _ = solver(m, hd, hu, er).capacitance(["S"])
        out.append(np.array([C["S"]["S"], -C["S"]["UP"], -C["S"]["GND"]]))
    return (out[1] - out[0]) / 8e-3


def cprime(w, hd, hu, er, pitch):
    """CapPrices.cprime (F/m) at the middle of the two planes, the track not yet laid."""
    m = planes(8.0, 3.0, pitch, hd, hu)
    P = CP.CapPrices.__new__(CP.CapPrices)
    P._es = (None, solver(m, hd, hu, er))
    F = CP.Fields(m)
    F._cp = {}
    return float(P.cprime(F, 1, w, "S")[m.ny // 2, m.nx // 2]) * 1e3


if __name__ == "__main__":
    er = 4.5
    print(f"reference check, centred strip w 0.5 b 0.4: MoM {mom(0.5e-3, 0.2e-3, 0.4e-3, er) * 1e12:.3f}, Cohn {cohn(0.5e-3, 0.4e-3, er) * 1e12:.3f} pF/m")
    print("  w    hd   hu  pitch | exact  raster (x exact, share up vs hd/b) | cprime (x raster, x exact) | Lu||Ld x exact L' |"
          " mean of two Cohn x kappa (x raster; bare x exact)")
    for w, hd, hu, ps in ((0.5, 0.2, 0.2, (0.1, 0.05)), (0.5, 0.1, 0.3, (0.1, 0.05)), (0.1, 0.2, 0.2, (0.1,)), (0.1, 0.1, 1.2, (0.1,)),
                          (0.125, 0.1, 0.1, (0.125,)), (0.25, 0.2, 1.0, (0.25,))):
        ref = mom(w * 1e-3, hd * 1e-3, (hd + hu) * 1e-3, er)
        l_ref = er / (C0 ** 2 * ref)                              # H/m, TEM: L' C' = eps_r / c^2
        lu, ld = (float(strip_L_per_mm(w, h, t=1e-6)) * 1e3 for h in (hu, hd))
        lp = 1 / (1 / lu + 1 / ld)
        fix0 = 0.5 * (cohn(w * 1e-3, 2 * hu * 1e-3, er) + cohn(w * 1e-3, 2 * hd * 1e-3, er))
        for p in ps:
            c = raster(w, hd, hu, er, p)
            cp = cprime(w, hd, hu, er, p)
            fix = fix0 * CP.raster_kappa(w, min(hd, hu), er, p, False)
            print(f"{w:5.3f} {hd:4.2f} {hu:4.2f} {p:5.3f} | {ref * 1e12:6.1f} {c[0] * 1e12:6.1f} ({c[0] / ref:.3f}, {c[1] / (c[1] + c[2]):.4f} vs {hd / (hd + hu):.4f})"
                  f" | {cp * 1e12:6.1f} ({cp / c[0]:.3f}, {cp / ref:.3f}) | {lp / l_ref:.3f} | {fix * 1e12:6.1f} ({fix / c[0]:.3f}; {fix0 / ref:.3f})", flush=True)
