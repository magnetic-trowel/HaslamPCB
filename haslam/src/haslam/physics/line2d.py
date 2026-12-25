# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Impedance of a track or a differential pair from its cross-section: a 2-D electrostatic boundary-element solve.

No closed form covers what a board has: copper about as thick as the gap is wide, solder mask, ground poured beside the
pair, an inner layer between two unequal dielectrics. The solve does, in about 10 ms, so nothing here is fitted.

Method: unknown total (free plus bound) charge on straight panels of every conductor face and dielectric boundary, uniform
per panel, with the free-space kernel in closed form. The plane under the line is exact (mirror charges), and so is the
symmetry about x = 0 (odd for a pair driven differentially, even for one line). A conductor panel sits at its voltage; a
boundary panel keeps eps E_n continuous. The free charge of a conductor panel is eps_r of the dielectric it faces times
its total charge. Z = 1 / (c sqrt(C C_air)). Quasi-static and lossless.

Accuracy (tests/test_physics_line2d.py; docs/topics/rules/stackup.md): within 0.5 % of the exact striplines (Cohn) and
within 1 % of the closed forms for zero-thickness microstrip and coupled microstrip.

Lengths mm, impedances ohm.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np

from haslam import materials as MAT

C0 = MAT.C0_MM_NS * 1e6                 # m/s
FACE = 28                               # panels on the wide face of a track; sides and gaps in proportion
REACH = 12.0                            # planes and boundaries end this many line heights (or line widths) out


@dataclass(frozen=True)
class Section:
    """One line (gap None) or an edge-coupled pair over the plane at y = 0.

    below: the dielectrics (thickness, eps_r) from the plane up to the copper; above: those over it, up to the plane
    `top_plane` or to air. The copper stands in the first dielectric above it, or in air under `mask`. mask: (thickness on
    the laminate, thickness on the copper, eps_r), only where nothing else is above. pour_gap: ground poured on the
    line's own layer, that far from it on both sides."""
    w: float
    gap: float | None
    t: float
    below: tuple
    above: tuple = ()
    top_plane: bool = False
    mask: tuple | None = None
    pour_gap: float | None = None
    etch: float = 0.0                    # the copper's top is this much narrower than its base (w is the base)


def _split(a, b, n):
    """n panels from a to b, finer at both ends (charge crowds at a conductor's edges)."""
    return a + (b - a) * (1 - np.cos(np.linspace(0, math.pi, n + 1))) / 2


def _spread(a, b, first, grow=1.35):
    """Panels from a to b that start at `first` and grow."""
    x, d = [a], first
    while x[-1] < b - 1e-12:
        x.append(min(b, x[-1] + d))
        d *= grow
    if len(x) > 2 and x[-1] - x[-2] < 0.3 * (x[-2] - x[-3]):
        del x[-2]
    return np.array(x)


class _Panels:
    def __init__(self):
        self.p, self.kind = [], []      # (x0, y0, x1, y1); (conductor index or -1, eps on +n side, eps on -n side)

    def line(self, xs, ys, cond, e_plus, e_minus):
        """Panels through the points, conductor `cond` (0 the driven line, 1 grounded copper, -1 a dielectric boundary).
        The normal is the direction of travel turned left."""
        for i in range(len(xs) - 1):
            self.p.append((xs[i], ys[i], xs[i + 1], ys[i + 1]))
            self.kind.append((cond, e_plus, e_minus))

    def h(self, xs, y, cond, up, down):
        self.line(xs, np.full(len(xs), y), cond, up, down)

    def v(self, x, ys, cond, left, right):
        self.line(np.full(len(ys), x), ys, cond, left, right)


def _geometry(s: Section):
    """Panels of the half x >= 0."""
    P = _Panels()
    h = sum(d for d, _ in s.below)
    single = s.gap is None
    x0 = 0.0 if single else s.gap / 2
    x1 = s.w / 2 if single else x0 + s.w
    far = x1 + REACH * max(h, s.w, sum(d for d, _ in s.above) if s.top_plane else 0.0)
    y0, y1 = h, h + s.t
    e_below = s.below[-1][1]
    mask = s.mask if s.mask and not s.above else None
    e_side = s.above[0][1] if s.above else (mask[2] if mask else 1.0)
    e_top = e_side
    n = FACE
    fine = min(s.w / n, s.t, h / 4)
    if not single:
        fine = min(fine, s.gap / 6)
    if s.pour_gap:
        fine = min(fine, s.pour_gap / 6)
    ns = max(4, min(n, int(math.ceil(s.t / fine))))
    sides = _split(y0, y1, ns)
    # the driven line
    wide = _split(-x1, x1, 2 * n)[n:] if single else _split(x0, x1, n)
    lean = min(s.etch, 0.5 * s.w) / 2
    slope = lean * (sides - y0) / s.t
    P.h(_split(-x1 + lean, x1 - lean, 2 * n)[n:] if single else _split(x0 + lean, x1 - lean, n), y1, 0, e_top, 0.0)
    P.h(wide, y0, 0, 0.0, e_below)
    P.line(x1 - slope, sides, 0, 0.0, e_side)
    if not single:
        P.line(x0 + slope, sides, 0, e_side, 0.0)
    # the pour on its layer
    xp = x1 + s.pour_gap if s.pour_gap else None
    if xp:
        xs = _spread(xp, far, fine)
        P.h(_spread(xp + lean, far, fine), y1, 1, e_top, 0.0)
        P.h(xs, y0, 1, 0.0, e_below)
        P.line(xp + slope, sides, 1, e_side, 0.0)
    # the laminate's surface between copper
    if abs(e_side - e_below) > 1e-9:
        if not single:
            P.h(_split(-x0, x0, n)[n // 2:], y0, -1, e_side, e_below)
        P.h(_split(x1, xp, n) if xp else _spread(x1, far, fine), y0, -1, e_side, e_below)
    # flat boundaries between dielectrics under and over the copper
    def flat(y, up, down):
        if abs(up - down) > 1e-9:
            P.h(_spread(0.0, far, min(max(h, s.w) / 6, 4 * fine + abs(y - y0) / 3)), y, -1, up, down)
    y = 0.0
    for (d, e), (_, e2) in zip(s.below[:-1], s.below[1:]):
        y += d
        flat(y, e2, e)
    if s.above:
        y = y0
        for i, (d, e) in enumerate(s.above):
            y += d
            last = i == len(s.above) - 1
            if not last:
                flat(y, s.above[i + 1][1], e)
            elif s.top_plane:
                P.h(_spread(0.0, far, min(s.w, y - y1, h) / 4, 1.2), y, 1, 0.0, e)
            else:
                flat(y, 1.0, e)
    elif mask:
        # conformal coat: over the copper and `side` out from its walls it stands at y1 + m_cu, elsewhere at y0 + m_lam
        m_lam, m_cu, em = mask
        side = m_cu
        lo, hi = y0 + m_lam, y1 + m_cu
        step = max(hi - lo, 0.0)
        x, runs = 0.0, []                                    # (from, to, high)
        a = 0.0 if single else x0 - side
        if a > 0:
            runs.append((0.0, a, False))
        runs.append((max(a, 0.0), x1 + side, True))
        if xp:
            if xp - side > x1 + side:
                runs += [(x1 + side, xp - side, False), (xp - side, far, True)]
            else:
                runs[-1] = (runs[-1][0], far, True)
        else:
            runs.append((x1 + side, far, False))
        for i, (a, b, high) in enumerate(runs):
            y = hi if high else lo
            wide_run = b >= far - 1e-9
            P.h(_spread(a, b, fine) if wide_run else _split(a, b, max(4, min(2 * n, int((b - a) / fine) + 1))), y, -1, 1.0, em)
            if i and step > 1e-9:
                up = _split(lo, hi, max(4, min(n, int(step / fine) + 1)))
                if high:
                    P.v(a, up, -1, 1.0, em)
                else:
                    P.v(a, up, -1, em, 1.0)
    return np.array(P.p), np.array(P.kind)


def _fields(px, py, seg):
    """(ln integral, Ex, Ey) at points of unit charge densities on segments, without the 1/(2 pi eps0)."""
    ax, ay, bx, by = seg.T
    L = np.hypot(bx - ax, by - ay)
    tx, ty = (bx - ax) / L, (by - ay) / L
    dx, dy = px[:, None] - ax, py[:, None] - ay
    u, v = dx * tx + dy * ty, -dx * ty + dy * tx              # along the panel, and to its left
    v = np.where(np.abs(v) < 1e-13, 0.0, v)
    r1, r2 = u * u + v * v, (u - L) ** 2 + v * v
    l1, l2 = 0.5 * np.log(np.maximum(r1, 1e-300)), 0.5 * np.log(np.maximum(r2, 1e-300))
    ang = np.arctan2(L * v, r1 - u * L)                       # the angle the panel subtends, signed as v
    ang = np.where(v == 0.0, 0.0, ang)                        # on its own line: the principal value
    pot = u * l1 - (u - L) * l2 - L + v * ang
    eu, ev = l1 - l2, ang
    return -pot, eu * tx - ev * ty, eu * ty + ev * tx


def _charge(seg, kind, odd, air):
    """Free charge per length / eps0 on the driven line at 1 V, the other copper at 0 (its mirror line at -1 if odd)."""
    cond, ep, em = kind[:, 0].astype(int), kind[:, 1], kind[:, 2]
    if air:
        keep = cond >= 0
        seg, cond = seg[keep], cond[keep]
        ep = em = np.ones(len(cond))
    mx, my = (seg[:, 0] + seg[:, 2]) / 2, (seg[:, 1] + seg[:, 3]) / 2
    L = np.hypot(seg[:, 2] - seg[:, 0], seg[:, 3] - seg[:, 1])
    nx, ny = -(seg[:, 3] - seg[:, 1]) / L, (seg[:, 2] - seg[:, 0]) / L
    s = -1.0 if odd else 1.0
    pot = ex = ey = 0.0
    for fx, fy, q in ((1, 1, 1.0), (1, -1, -1.0), (-1, 1, s), (-1, -1, -s)):
        a, b, c = _fields(mx, my, seg * np.array([fx, fy, fx, fy]))
        pot, ex, ey = pot + q * a, ex + q * b, ey + q * c
    on = cond >= 0
    A = np.where(on[:, None], pot, 0.0) / (2 * math.pi)
    d = ~on
    if d.any():
        En = (ex * nx[:, None] + ey * ny[:, None]) / (2 * math.pi)
        A[d] = (ep - em)[d][:, None] * En[d]
        A[d, d] += (ep + em)[d] / 2
    q = np.linalg.solve(A, (cond == 0).astype(float))
    e_adj = np.maximum(ep, em) if not air else np.ones(len(cond))
    return float((q * L * e_adj)[cond == 0].sum())


def solve(s: Section, mode="odd"):
    """(Z, eps_eff). A pair in mode 'odd': the differential impedance; 'even': the common-mode impedance; one line: Z0."""
    seg, kind = _geometry(s)
    single = s.gap is None
    odd = mode == "odd" and not single
    k = 2.0 if single else 1.0                               # a single line is solved by halves
    c, ca = k * _charge(seg, kind, odd, False), k * _charge(seg, kind, odd, True)
    z = 1.0 / (C0 * MAT.EPS0_F_M * math.sqrt(c * ca))
    return (z if single else 2 * z if odd else z / 2), c / ca


def impedance(s: Section):
    return solve(s)[0]


def width_for(s: Section, target, lo, hi, tol=1e-3):
    """The width in [lo, hi] at which the line has impedance `target` (its gaps held), or None when none has."""
    f = lambda w: impedance(replace(s, w=w)) - target        # noqa: E731  (falls with w)
    a, b, fa, fb = lo, hi, f(lo), f(hi)
    if fa < 0 or fb > 0:
        return None
    for _ in range(40):
        m = a + (b - a) * fa / (fa - fb) if (_ % 3) else math.sqrt(a * b)
        fm = f(m)
        if abs(fm) < tol * target:
            return m
        if fm > 0:
            a, fa = m, fm
        else:
            b, fb = m, fm
    return m
