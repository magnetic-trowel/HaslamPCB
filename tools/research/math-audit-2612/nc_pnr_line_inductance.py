# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.em.pnr's closed-form line inductances against an independent 2-D method of moments (air, TEM:
L' = mu0 eps0 / C').

1. strip_L_per_mm (Hammerstad-Jensen + thickness): a strip of width w, thickness t, its lower face h over
   one plane.
2. The track between two planes (PhysRouter.phys / _path_harm): 1 / (1/L(hu) + 1/L(hd)), "a stripline's
   capacitances add". Compared with the exact stripline (MoM with the two-plane Green's function, and the
   zero-thickness closed form Z0 = 30 pi K(k)/K(k'), k = sech(pi w / 2b)).
3. cpw_L_per_mm (two-sided, zero thickness) and the former "one side only doubles it": compared with the conformal
   closed form of a strip beside ONE coplanar half plane, L' = mu0/2 K(k1)/K(k1'), k1 = sqrt(g/(g+w)),
   and with a free-space MoM of the strip beside a wide plate. With the plane under it: the relief the pour gives
   (1 - L / L_plane) from the MoM against the former Lp || 2 cpw and pour_L_per_mm, which replaced it
   (fitted on this grid and one more of 72 cases; within 2.1 pp on those and on 99 cases not used in the fit,
   w 0.15-3, h 0.1-1.6, g 0.05-3 mm).

Run: PYTHONPATH=haslam/src python tools/research/math-audit-2612/nc_pnr_line_inductance.py
"""
import itertools
import math

import numpy as np
from scipy.special import ellipk

from haslam.em.pnr import cpw_L_per_mm, pour_L_per_mm, strip_L_per_mm

EPS0 = 8.8541878128e-12
MU0 = 4e-7 * math.pi
GX, GW = np.polynomial.legendre.leggauss(8)


def panels_rect(x0, y0, w, t, n):
    """Perimeter panels (endpoints) of a rectangle, cosine-graded toward the corners; t = 0: a flat strip."""
    def graded(a, b, k):
        s = 0.5 * (1 - np.cos(np.linspace(0, np.pi, k + 1)))
        return a + (b - a) * s
    out = []
    xs = graded(x0, x0 + w, n)
    if t <= 0:
        return [((xs[i], y0), (xs[i + 1], y0)) for i in range(n)]
    nt = max(4, int(n * t / w) + 4)
    ys = graded(y0, y0 + t, nt)
    for i in range(n):
        out.append(((xs[i], y0), (xs[i + 1], y0)))
        out.append(((xs[i], y0 + t), (xs[i + 1], y0 + t)))
    for i in range(nt):
        out.append(((x0, ys[i]), (x0, ys[i + 1])))
        out.append(((x0 + w, ys[i]), (x0 + w, ys[i + 1])))
    return out


def mom(panels, green_reg, cond=None):
    """Potential matrix P (V per C/m) by point matching: the free-space -ln(r)/(2 pi eps0) singular part
    integrated analytically on the diagonal and by Gauss quadrature elsewhere, plus green_reg(xo, yo, xs, ys),
    the non-singular remainder (images)."""
    n = len(panels)
    a = np.array([p[0] for p in panels], float)
    b = np.array([p[1] for p in panels], float)
    mid = 0.5 * (a + b)
    ln = np.hypot(*(b - a).T)
    P = np.zeros((n, n))
    for j in range(n):
        pts = mid[j][None, :] + 0.5 * GX[:, None] * (b[j] - a[j])[None, :]          # (q, 2)
        dx = mid[:, 0][:, None] - pts[:, 0][None, :]
        dy = mid[:, 1][:, None] - pts[:, 1][None, :]
        r = np.hypot(dx, dy)
        r[j, :] = 1.0
        sing = -np.log(r) @ GW * 0.5                                                  # mean over the panel
        sing[j] = -(math.log(ln[j] / 2) - 1.0)
        reg = green_reg(mid[:, 0][:, None], mid[:, 1][:, None], pts[:, 0][None, :], pts[:, 1][None, :]) @ GW * 0.5
        P[:, j] = (sing + reg) * ln[j] / (2 * math.pi * EPS0)       # per unit density on panel j
    return P, ln


def one_plane(xo, yo, xs, ys):          # plane at y = 0: the image charge
    return np.log(np.hypot(xo - xs, yo + ys))


def two_planes(b):
    """Planes at y = 0 and y = b: G = 1/(4 pi eps0) ln[(cosh(pi dx/b) - cos(pi (y+y')/b)) / (cosh(pi dx/b) -
    cos(pi (y-y')/b))]; returned minus the free-space singular part (times 2 pi eps0)."""
    def f(xo, yo, xs, ys):
        c = np.cosh(np.pi * (xo - xs) / b)
        num = c - np.cos(np.pi * (yo + ys) / b)
        den = c - np.cos(np.pi * (yo - ys) / b)
        r = np.hypot(xo - xs, yo - ys)
        small = r < 1e-12
        den = np.where(small, 1.0, den)
        r = np.where(small, 1.0, r)
        # den -> (pi r / b)^2 / 2 as r -> 0: 0.5 ln(num/den) + ln r is regular
        out = 0.5 * np.log(num / den) + np.log(r)
        lim = 0.5 * np.log(num / (0.5 * (np.pi / b) ** 2))
        return np.where(small, lim, out)
    return f


def cap_grounded(panels, reg):
    P, ln = mom(panels, reg)
    q = np.linalg.solve(P, np.ones(len(panels)))        # density per panel at 1 V
    return float(q @ ln)


def stripline_fix(w, hu, hd, t=0.035):
    """Proposed replacement of the parallel rule: the offset stripline as two half striplines (each the symmetric
    thick stripline of plane spacing 2 h + t, Wheeler 1978 effective width, exact K ratio), never above the
    nearer plane's microstrip value. H/mm."""
    def half(h):
        b = 2 * h + t
        x = t / b
        m = 2 / (1 + 2 * x / (3 * (1 - x)))
        we = w + t / np.pi * (1 - 0.5 * np.log((x / (2 - x)) ** 2 + (0.0796 * x / (w / b + 1.1 * x)) ** m))
        k = 1 / np.cosh(np.pi * we / (2 * (b - t)))
        return 2 * MU0 / 4 * ellipk(k * k) / ellipk(1 - k * k) * 1e-3       # one side: twice the symmetric line's L
    L = 1 / (1 / half(hu) + 1 / half(hd))
    return np.minimum(L, np.minimum(strip_L_per_mm(w, hu, t), strip_L_per_mm(w, hd, t)))


def pour_mom(w, h, g, t):
    """L' (H/mm) of a strip (width w, thickness t, lower face h over one plane) with a grounded pour of the same
    thickness on its own level at edge gap g on one side."""
    Wp = max(20 * h, 10 * g, 5.0)
    ps = panels_rect(-w / 2, h, w, t, 100)
    pg = panels_rect(-w / 2 - g - Wp, h, Wp, t, 300)
    P, ln = mom(ps + pg, one_plane)
    q = np.linalg.solve(P, np.r_[np.ones(len(ps)), np.zeros(len(pg))])
    return L_of_C(float(q[:len(ps)] @ ln[:len(ps)]))


def L_of_C(C):
    return MU0 * EPS0 / C * 1e-3                         # H/mm


def main():
    t = 0.035
    print("1. microstrip in air, t = 0.035 mm: strip_L_per_mm vs MoM (nH/mm)")
    worst = 0.0
    for w, h in ((0.15, 0.1), (0.25, 0.2), (0.5, 0.2), (0.8, 0.2), (2.0, 0.2), (0.25, 1.5), (1.0, 1.5), (3.0, 1.5)):
        Lm = L_of_C(cap_grounded(panels_rect(-w / 2, h, w, t, 120), one_plane))
        Lc = float(strip_L_per_mm(w, h))
        worst = max(worst, abs(Lc / Lm - 1))
        print(f"   w {w:5.2f} h {h:4.2f}: code {Lc * 1e9:7.4f}  MoM {Lm * 1e9:7.4f}  ratio {Lc / Lm:.4f}")
    print(f"   worst deviation {worst * 100:.2f} %")

    print("2. track between two planes: code's parallel rule 1/(1/L(hu)+1/L(hd)) vs exact stripline (nH/mm)")
    for w, hu, hd in ((0.15, 0.2, 0.2), (0.25, 0.2, 0.2), (0.5, 0.2, 0.2), (2.0, 0.2, 0.2), (0.25, 0.1, 1.2),
                      (0.25, 0.2, 1.0), (0.25, 0.5, 0.5), (0.8, 0.1, 1.2), (1.0, 0.1, 0.3), (0.25, 0.1, 5.0)):
        b = hu + hd + t
        Lm = L_of_C(cap_grounded(panels_rect(-w / 2, hd, w, t, 120), two_planes(b)))
        Lu, Ld = float(strip_L_per_mm(w, hu)), float(strip_L_per_mm(w, hd))
        Lc = 1 / (1 / Lu + 1 / Ld)
        Lf = float(stripline_fix(w, hu, hd, t))
        print(f"   w {w:5.2f} hu {hu:4.2f} hd {hd:4.2f}: code {Lc * 1e9:7.4f}  exact {Lm * 1e9:7.4f}  "
              f"code/exact {Lc / Lm:.3f}   (nearer plane alone /exact {min(Lu, Ld) / Lm:.3f}; proposed fix "
              f"{Lf * 1e9:7.4f}, /exact {Lf / Lm:.3f})")
    # the MoM itself against the zero-thickness closed form
    w, b = 0.5, 1.0
    k = 1 / math.cosh(math.pi * w / (2 * b))
    Z = 30 * math.pi * ellipk(k * k) / ellipk(1 - k * k)
    Lm = L_of_C(cap_grounded(panels_rect(-w / 2, b / 2, w, 0.0, 200), two_planes(b)))
    print(f"   MoM check, zero-thickness stripline w/b = 0.5: closed form {Z / 2.99792458e8 * 1e6:.4f} nH/mm, "
          f"MoM {Lm * 1e9:.4f}")

    print("3. coplanar return (zero thickness), nH/mm")
    for w, g in ((0.25, 0.05), (0.25, 0.2), (0.25, 0.5), (0.25, 2.0), (0.8, 0.2), (0.8, 2.0)):
        two = float(cpw_L_per_mm(w, g))
        k1 = math.sqrt(g / (g + w))
        one = MU0 / 2 * ellipk(k1 * k1) / ellipk(1 - k1 * k1) * 1e-3
        print(f"   w {w:4.2f} g {g:4.2f}: two-sided {two * 1e9:6.4f}; one-sided: former 2 x two-sided {2 * two * 1e9:6.4f}, "
              f"exact {one * 1e9:6.4f}, former/exact {2 * two / one:.3f}")
    print("   with the plane under it (t = 0.035): relief 1 - L/L_plane of the pour, MoM of strip + plane + one pour")
    print("   beside it vs the former Lp || 2 Lcpw and pour_L_per_mm (Lp || L_br); Lp = strip_L_per_mm in both")
    worst, worst_far, n = (0.0, None), 0.0, 0
    for w, h, g in itertools.product((0.15, 0.25, 0.5, 1.0), (0.1, 0.2, 0.5, 1.0, 1.5), (0.1, 0.2, 0.5, 1.0, 2.0, 3.0)):
        Le = pour_mom(w, h, g, t)
        Lm = L_of_C(cap_grounded(panels_rect(-w / 2, h, w, t, 100), one_plane))
        Lp = float(strip_L_per_mm(w, h))
        Lc, Lb = 2 * float(cpw_L_per_mm(w, g)), float(pour_L_per_mm(w, g, h))
        true, old, new = (100 * (1 - Le / Lm), 100 * Lp / (Lp + Lc), 100 * Lp / (Lp + Lb))
        n += 1
        if abs(new - true) > worst[0]:
            worst = (abs(new - true), (w, h, g, true, new))
        if g >= 3 * h:
            worst_far = max(worst_far, new)
        print(f"   w {w:4.2f} h {h:4.2f} g {g:4.2f}: true relief {true:5.1f} %; former {old:5.1f} %; "
              f"pour_L_per_mm {new:5.1f} % ({new - true:+5.1f} pp)")
    w, h, g, tr, nw = worst[1]
    print(f"   {n} cases: pour_L_per_mm's largest error {worst[0]:.2f} pp (w {w} h {h} g {g}: true {tr:.1f} %, "
          f"{nw:.1f} %); its largest relief at g >= 3 h {worst_far:.2f} %")
    # MoM of the one-sided case: strip (0, w) and a plate (-g - W, -g), free space, zero net charge
    w, g, W = 0.25, 0.2, 400.0
    ps = panels_rect(0.0, 0.0, w, 0.0, 80)
    xs = -g - W * (1 - np.cos(np.linspace(0, np.pi / 2, 401)))
    pg = [((xs[i + 1], 0.0), (xs[i], 0.0)) for i in range(400)]
    P, ln = mom(ps + pg, lambda xo, yo, xs_, ys_: 0.0 * (xo + xs_))
    n, ns = len(ps) + len(pg), len(ps)
    A = np.zeros((n + 1, n + 1))                       # unknowns: densities, and the plate's floating potential
    A[:n, :n] = P
    A[ns:n, n] = -1.0
    A[n, :n] = ln
    rhs = np.r_[np.ones(ns), np.zeros(n - ns), 0.0]
    x = np.linalg.solve(A, rhs)
    C = float(x[:ns] @ ln[:ns]) / (1.0 - x[n])
    k1 = math.sqrt(g / (g + w))
    print(f"   MoM check, strip beside one {W:g} mm plate (w 0.25, g 0.2): {L_of_C(C) * 1e9:.4f} nH/mm "
          f"(half-plane closed form {MU0 / 2 * ellipk(k1 * k1) / ellipk(1 - k1 * k1) * 1e6:.4f}, "
          f"former 2 x cpw {2 * float(cpw_L_per_mm(w, g)) * 1e9:.4f})")


if __name__ == "__main__":
    main()
