# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The size of each harm at one point of the parameters' intervals, band by band.

The copper gives, per (observer k, aggressor s) pair, its impedance at the aggressor's switching
fundamental Z_f (current split by the parts' C and ESR there) and its inductance at the edge band
L_e (split by ESL). A switching aggressor is a trapezoid of height I, duty D, edge t_i at f_sw, so:

  peak quantities (overshoot, supply bounce, victim pickup):
      V = |Z_f| c_1 I  +  |L_e| I / t_i          c_1 = (2/pi) |sin(pi D)| (the fundamental's share)
  a cell's own overshoot: the same, with the edge term the loop's voltage L di/dt as its inductance rings with the
      switch node's capacitance (edge_ring): L I / t_i for an edge slow against the ring, I sqrt(L / C) for a fast one.
  emissions (cable common mode): per harmonic n, |c_n| <= (2 I / (n pi)) min(1, 1 / (n pi f_sw t_i)),
      V_n = 2 pi n f_sw |L_e| |c_n| (a peak amplitude), against the CISPR 32 class B limit as a peak amplitude,
      V_lim(f) = observe.cm_v_lim(f) = sqrt(2) x the receiver's limit, over 30-230 MHz; the worst harmonic counts.

Both bands are reported, so a result says which one sets it: at slow edges the fundamental, at fast
edges the edge term.
"""
from __future__ import annotations

import functools
import math

import numpy as np
from scipy.special import wofz

from haslam.physics import criteria as CR

from . import quantity as QT

from .observe import F_CM, F_KNEE, cm_v_lim


ERF_10_90 = 2.0 * 1.2815515655446004      # 10-90 % time of an erf edge over its standard deviation (2 x the normal's 90 % point)


@functools.lru_cache(maxsize=65536)
def _ring_gain(ws, zeta):
    """The largest L di_L/dt over I sqrt(L / C) when an erf current edge of standard deviation ws / w_0 leaves a loop
    L in parallel with C, damping ratio zeta: the convolution of that edge's Gaussian derivative with the loop's impulse
    response (e^{s1 t} - e^{s2 t}) / (s1 - s2), closed form in the Faddeeva function. Time in units of 1 / w_0."""
    root = np.sqrt(complex(zeta * zeta - 1.0))
    if abs(root) < 1e-6:
        root = 1e-6 + 0j                                   # critical damping: the two poles' limit
    x = np.linspace(-5 * ws, 5 * ws + math.pi, 300)       # the first peak is within half a ring of the edge's end

    def g(p):                                              # int_0^inf e^{-p u} N(x - u) du
        z = (p * ws - x / ws) / math.sqrt(2)               # 1/2 e^{-x^2 / 2 s^2} erfcx(z), erfcx(z) = w(j z)
        with np.errstate(all="ignore"):
            v = 0.5 * np.exp(-0.5 * (x / ws) ** 2) * wofz(1j * z)
            far = np.exp(-p * x + 0.5 * (p * ws) ** 2)     # long after a fast edge: the ring alone
        return np.where((z.real < -5) | ~np.isfinite(v), far, v)
    h = ((g(zeta - root) - g(zeta + root)) / (2 * root)).real
    k = min(max(int(np.argmax(h)), 1), len(h) - 2)          # the sampled peak, refined by the parabola through it
    a, b, c = float(h[k - 1]), float(h[k]), float(h[k + 1])
    return b + (c - a) ** 2 / (8 * (2 * b - a - c)) if 2 * b > a + c else max(a, b, c)


def edge_ring(L, C, I, t_i, R=0.0):
    """The peak voltage L di/dt of a commutation loop L when its current I ends in an edge of 10-90 % time t_i and the
    switch node's capacitance C takes the difference: a step of current into the loop's LC, smoothed by the edge. L I / t_i
    when the edge is slow against the ring 2 pi sqrt(L C), I sqrt(L / C) e^{-pi / 4Q} when it is fast; between them
    (t_i near half a ring) up to 1.6 x L I / t_i. R (ohm) is the loop's series resistance, the only damping: 0 is the
    lossless ring, an upper bound."""
    L, I = abs(L), abs(I)
    if not (L > 0 and I > 0):
        return 0.0
    if not (C and C > 0):
        return L * I / t_i                                 # no capacitance known: the slow edge's limit
    z0 = math.sqrt(L / C)
    return I * z0 * _ring_gain(float(f"{t_i / ERF_10_90 / math.sqrt(L * C):.6g}"), float(f"{0.5 * max(R, 0.0) / z0:.6g}"))


def peak(Zf, Le, I, D, ti, I_off=None, C=None, R=0.0):
    """I the commutated current's average (the fundamental's amplitude); I_off the current the switch turns off,
    the inductor's peak (haslam.physics.converter.turnoff_current), for the edge term (default I): L I_off / t_i, or
    with C the loop's ring (edge_ring)."""
    c1 = 2 / math.pi * abs(math.sin(math.pi * D))
    vf = abs(Zf) * c1 * I
    Io = I if I_off is None else I_off
    ve = edge_ring(Le, C, Io, ti, R) if C else abs(Le) * Io / ti
    return vf + ve, vf, ve


def peak_at(kind, Zf, Le, val):
    """peak at one point `val` ({param name: value}) of the aggressor's intervals. A cell's own overshoot rings its loop
    with the switch node's C_sw, damped by the switch's R_on (when the ledger holds one) and the copper's resistance at
    f_sw: what is not known (a class R_on, core and capacitor losses) is left out, so the ring is bounded from above. A
    victim's or a supply pin's mutual inductance carries no ring of its own: L I / t_i."""
    C = R = 0.0
    if kind == "overshoot":
        C, R = val.get("C_sw_F"), val.get("R_on_ohm", 0.0) + max(complex(Zf).real, 0.0)
    return peak(Zf, Le, val["I_A"], val.get("D", 0.5), val["t_i_s"], val.get("I_pk_A"), C, R)


def cm(Le, I, f_sw, ti):
    """(worst V_n / V_lim, its frequency) over the harmonics in the CISPR band."""
    best, fbest = 0.0, None
    n0 = max(1, int(math.ceil(F_CM[0] / f_sw)))
    n1 = int(F_CM[1] // f_sw)
    # the ratio to the limit is monotone between its corners (the edge corner 1 / (pi t_i) and the limit's
    # knee, where the resonant cable's cap takes over), so the extremes and the harmonics at each corner suffice
    nk = F_KNEE / f_sw
    cand = {n0, n1, max(n0, min(n1, int(round(1 / (math.pi * f_sw * ti))))),
            max(n0, min(n1, int(math.floor(nk)))), max(n0, min(n1, int(math.ceil(nk))))}
    for n in sorted(cand):
        if n < 1 or n * f_sw > F_CM[1] * 1.0001 or n * f_sw < F_CM[0] * 0.9999:
            continue
        f = n * f_sw
        cn = 2 * I / (n * math.pi) * min(1.0, 1.0 / (n * math.pi * f_sw * ti))
        v = 2 * math.pi * f * abs(Le) * cn
        r = v / cm_v_lim(f)
        # above the edge corner and below the knee the ratio is flat in n (1/n^2 envelope x f^2 coupling /
        # f^-1 limit; above the knee it falls as 1/n): a tie, reported at its lowest frequency rather than by
        # the last bit of L
        if r > best * (1 + 1e-9):
            best, fbest = r, f
    return best, fbest


def overshoot_bound(val, default, legacy=None):
    """The overshoot a cell's switch node may ring above its bus at one point of its intervals: up to
    0.85 x the switch's absolute maximum (its rating V_max_V when known, else the prior rating above the
    bus V_V), haslam.physics.criteria.overshoot_limits. `default` when the point has no bus voltage.
    legacy (the router's prices while HASLAM_SHARED_OVERSHOOT is off): the old bound, the whole headroom
    V_max - V with a rating, else `legacy` (20 % of the nominal bus)."""
    if legacy is not None:
        if "V_max_V" in val:
            return max(val["V_max_V"] - QT.Magnitude.bound(val.get("V_V", 0.0)), 1e-3)
        return legacy
    if "V_V" not in val:
        return default
    return CR.overshoot_limits(QT.Magnitude.bound(val["V_V"]), val.get("V_max_V"))[0]     # the bus's magnitude


def overshoot_hazard(cell, objects, vals, volts, where=""):
    """The worst hazard (haslam.physics.criteria.overshoot_hazard) of a cell's overshoot over the corners of
    its intervals: vals[c] its parameters ({name: value}, V_V the bus, V_max_V the switch's rating when
    known), volts[c] the ring above the bus. None when every corner stays within the derated line."""
    worst, key = None, None
    for val, v in zip(vals, volts):
        if "V_V" not in val:
            continue
        h = CR.overshoot_hazard(cell, objects, val["V_V"], v, val.get("V_max_V"), where=where)
        if h is None:
            continue
        k = ({"block": 2, "warn": 1}[h["severity"]], h["evidence"]["peak_V"] - h["evidence"]["V_abs"])
        if key is None or k > key:
            worst, key = h, k
    if worst is not None:
        worst["evidence"]["corners_over"] = sum(
            1 for val, v in zip(vals, volts) if "V_V" in val
            and v > CR.overshoot_limits(val["V_V"], val.get("V_max_V"))[0])
        worst["evidence"]["corners"] = len(vals)
    return worst


def pair_u(kind, bound, Zf, Le, val, rx=None):
    """u (size / bound) of one (observer, aggressor) pair at one point `val` ({param name: value}) of the
    aggressor's intervals, and its parts: dict(volts, bound, vf, ve) or dict(f_worst).
    rx: a victim's receiver at this point, (B, f_rx) (haslam.excite.receivers): the pickup's two terms through its
    single pole at f_rx (None: none), the fundamental at f_sw and the edge as a pulse of t_i, against B. bound is
    then the pin peak the receiver tolerates from this waveform (V / u), and effect what passes it."""
    I, ti = val["I_A"], val["t_i_s"]
    if kind == "cm":
        u, fw = cm(Le, I, val["f_sw_Hz"], ti)
        return u, dict(f_worst=fw)
    V, vf, ve = peak_at(kind, Zf, Le, val)
    if rx is not None and kind == "victim":
        from .receivers import gains
        B, f_rx = rx
        gf, ge = gains(f_rx, val.get("f_sw_Hz"), ti)
        eff = gf * vf + ge * ve
        u = eff / B if B else 0.0
        return u, dict(volts=V, bound=(V / u if u > 0 else math.inf), vf=vf, ve=ve, effect=eff, budget=B)
    if kind == "overshoot":
        bound = overshoot_bound(val, bound)
    return (V / bound if bound else 0.0), dict(volts=V, bound=bound, vf=vf, ve=ve)


def phi(u):
    """The margin price: linear to the bound, then a quadratic barrier; never negative (a negative DC
    drop, the load's ground nearer the return than the source's, is no credit)."""
    u = max(u, 0.0)
    return u if u <= 1 else u + 4 * (u - 1) ** 2


# the design objective is the mean total over the worst fifth of the corners (a conditional value at
# risk): a layout that is good only at the typical point, or only at one lucky corner, does not score well
WORST_SHARE = 0.2


def robust(totals):
    """(objective, indices of the corners it averages) from per-corner totals."""
    k = max(1, math.ceil(WORST_SHARE * len(totals)))
    idx = sorted(range(len(totals)), key=lambda c: totals[c])[-k:]
    return sum(totals[c] for c in idx) / k, idx
