# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The size of each harm at one point of the parameters' intervals, band by band.

The copper gives, per (observer k, aggressor s) pair, its impedance at the aggressor's switching
fundamental Z_f (current split by the parts' C and ESR there) and its inductance at the edge band
L_e (split by ESL). A switching aggressor is a trapezoid of height I, duty D, edge t_i at f_sw, so:

  peak quantities (overshoot, supply bounce, victim pickup):
      V = |Z_f| c_1 I  +  |L_e| I / t_i          c_1 = (2/pi) |sin(pi D)| (the fundamental's share)
  emissions (cable common mode): per harmonic n, |c_n| <= (2 I / (n pi)) min(1, 1 / (n pi f_sw t_i)),
      V_n = 2 pi n f_sw |L_e| |c_n| (a peak amplitude), against the CISPR 32 class B limit as a peak amplitude,
      V_lim(f) = observe.cm_v_lim(f) = sqrt(2) x the receiver's limit, over 30-230 MHz; the worst harmonic counts.

Both bands are reported, so a result says which one sets it: at slow edges the fundamental, at fast
edges the edge term.
"""
from __future__ import annotations

import math

from haslam.physics import criteria as CR

from . import quantity as QT

from .observe import F_CM, F_KNEE, cm_v_lim


def peak(Zf, Le, I, D, ti, I_off=None):
    """I the commutated current's average (the fundamental's amplitude); I_off the current the switch turns off,
    the inductor's peak (haslam.physics.converter.turnoff_current), for the edge term L I_off / t_i (default I)."""
    c1 = 2 / math.pi * abs(math.sin(math.pi * D))
    vf = abs(Zf) * c1 * I
    ve = abs(Le) * (I if I_off is None else I_off) / ti
    return vf + ve, vf, ve


def ring_edge(val, L_loop):
    """The current edge (s) that rings a cell's hot loop at one point of its intervals: the turn-off (t_i_s), or the turn-on (t_on_s, known for
    a switch outside its controller) where that is faster. While the current rises at turn-on, the loop and the switch share the bus voltage,
    so its slope is at most V / L_loop: L I / t <= V. That bounds the slope, NOT the ring, which haslam.parts.ring estimates: L I / t at this
    edge reads low (haslam.parts.ring.COMPARED)."""
    if "t_on_s" not in val or not val.get("V_V"):
        return val["t_i_s"]
    return min(val["t_i_s"], max(val["t_on_s"], abs(L_loop) * abs(val.get("I_pk_A", val["I_A"])) / abs(val["V_V"])))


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


def ring_volts(est, Zf, Le, val, R=None):
    """(peak above the bus in V, its fundamental part, haslam.parts.ring.ring's result or None) of a cell's own loop at one point. est: the
    cell's ring estimate (haslam.excite.params.ring_estimate). With its numbers the ring is haslam.parts.ring's; without them it is the simple
    L I / t at the faster edge (ring_edge). t_off_s: the turn-off edge, where the evaluator has already put the faster one into t_i_s."""
    off = val.get("t_off_s", val["t_i_s"])
    m = (est or {}).get("model")
    if not m or not val.get("V_V"):
        V, vf, _ = peak(Zf, Le, val["I_A"], val.get("D", 0.5), ring_edge(dict(val, t_i_s=off), Le), val.get("I_pk_A"))
        return V, vf, None
    from haslam.parts import ring as RG
    I = abs(val["I_A"])
    top = abs(val.get("I_pk_A", I))
    vf = peak(Zf, 0.0, I, val.get("D", 0.5), off)[1]
    r = RG.ring(m, val["V_V"], Le, 2 * I - top, top, I / val.get("t_on_s", off), off, max(complex(Zf).real, 0.0) if R is None else R)
    return vf + r["volts"], vf, r


def shares(vals, volts):
    """(typical, top) share of the switch's rating that bus and ring take together, or None without a known rating. The first point is the
    typical one."""
    s = [(abs(v["V_V"]) + r) / v["V_max_V"] for v, r in zip(vals, volts) if v.get("V_max_V") and "V_V" in v]
    return (s[0], max(s)) if s and len(s) == len(vals) else None


def at_bus(vals, volts):
    """The points with the bus at one voltage (V), the rest as they are."""
    return [dict(v, V_V=math.copysign(abs(volts), v.get("V_V", 1.0))) for v in vals]


def overshoot_hazard(cell, objects, vals, volts, where="", bus_known=True, estimate="", settle=""):
    """haslam.physics.criteria.ring_hazard of a cell's ring over the points of its intervals (the first is the typical one). vals[c] its
    parameters (V_V the bus, V_max_V the switch's rating when known), volts[c] the ring above the bus. bus_known False: the bus is
    assumed, and vals and volts are at its lowest voltage (at_bus). Points whose bus alone reaches the rating are supply_hazard's."""
    s = shares(vals, volts)
    pts = [(v, r) for v, r in zip(vals, volts) if s and abs(v["V_V"]) < v["V_max_V"]]
    if not pts:
        return None
    first, top = (vals[0], volts[0]), max(pts, key=lambda p: (abs(p[0]["V_V"]) + p[1]) / p[0]["V_max_V"])
    over = sum(1 for v, r in pts if abs(v["V_V"]) + r > v["V_max_V"])
    return CR.ring_hazard(cell, objects, (first[0]["V_V"], top[0]["V_V"]), (first[1], top[1]), top[0]["V_max_V"], estimate, where, bus_known,
                          settle, dict(corners_over=over, corners=len(vals)))


def supply_hazard(cell, objects, vals, bus_known=True, holds_to=None):
    """The hazard (haslam.physics.criteria.bus_hazard) of a known bus that reaches the known rating by itself, at its highest point; None
    for an assumed bus, which says nothing about the design."""
    over = [v for v in vals if v.get("V_max_V") and abs(v.get("V_V", 0.0)) >= v["V_max_V"]]
    if not over or not bus_known:
        return None
    top = max(over, key=lambda v: abs(v["V_V"]) / v["V_max_V"])
    h = CR.bus_hazard(cell, objects, top["V_V"], top["V_max_V"], holds_to)
    h["evidence"].update(corners_over=len(over), corners=len(vals))
    return h


def bus_limit(Zf, Le, val, est=None):
    """The highest bus voltage (V) at which a cell's estimated peak stays within its rating with this layout's ring, the other values of the
    point kept; None without a rating. est: ring_volts'."""
    if not val.get("V_max_V"):
        return None
    lo, hi = 0.0, float(val["V_max_V"])

    def peak_at(V):
        return V + ring_volts(est, Zf, Le, dict(val, V_V=V))[0]
    if peak_at(1e-6) > hi:
        return 0.0
    line = hi
    for _ in range(40):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if peak_at(mid) <= line else (lo, mid)
    return lo


def pair_u(kind, bound, Zf, Le, val, rx=None):
    """u (size / bound) of one (observer, aggressor) pair at one point `val` ({param name: value}) of the
    aggressor's intervals, and its parts: dict(volts, bound, vf, ve) or dict(f_worst).
    rx: a victim's (or a supply pin's) receiver at this point, (B, f_rx) (haslam.excite.receivers): the pickup's two terms through its
    single pole at f_rx (None: none), the fundamental at f_sw and the edge as a pulse of t_i, against B. bound is
    then the pin peak the receiver tolerates from this waveform (V / u), and effect what passes it."""
    I, ti = val["I_A"], val["t_i_s"]
    if kind == "cm":
        u, fw = cm(Le, I, val["f_sw_Hz"], ti)
        return u, dict(f_worst=fw)
    V, vf, ve = peak(Zf, Le, I, val.get("D", 0.5), ti, val.get("I_pk_A"))
    if rx is not None and kind in ("victim", "supply"):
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


def price(kind, u):
    """The margin price of u for an observer kind or observation id. A switch's u is the share of its rating that bus and ring take
    (rating_u). Using the rating harms nothing, so what phi charges for a full limit is taken off: 0 up to the rating, then phi's own slope and
    barrier of the excess."""
    return phi(max(u, 1.0)) - phi(1.0) if kind == "overshoot" else phi(u)


def on_rating(ob):
    """Whether a stored observation's u is a share of the switch's rating (rating_u). Evaluations from before that scale have no `u_scale`:
    their overshoot's u is the ring over the headroom to 0.85 of the rating, priced as every limit (phi) and not to be compared with a share."""
    return ob.get("u_scale") == "rating"


def v_abs_at(val):
    """The voltage (V) a cell's switches stand at one point: their rating V_max_V, else the assumed multiple V_abs_per_bus of the bus
    (haslam.excite.params.cell), else the prior rating above the bus (haslam.physics.criteria.v_abs_prior)."""
    vb = QT.Magnitude.bound(val.get("V_V", 0.0))
    if val.get("V_max_V"):
        return float(val["V_max_V"])
    return val["V_abs_per_bus"] * vb if val.get("V_abs_per_bus") and vb else CR.v_abs_prior(max(vb, 1e-3))


def rating_u(val, ring):
    """Bus and ring as a share of the switch's rating at one point; 1 is the rating itself. A bus past the rating is the parts' fault,
    not the layout's (supply_hazard says so): what counts above 1 is at most the ring."""
    va = v_abs_at(val)
    return min(QT.Magnitude.bound(val.get("V_V", 0.0)) + ring, va + ring) / va


# the design objective is the mean total over the worst fifth of the corners (a conditional value at
# risk): a layout that is good only at the typical point, or only at one lucky corner, does not score well
WORST_SHARE = 0.2


def robust(totals):
    """(objective, indices of the corners it averages) from per-corner totals."""
    k = max(1, math.ceil(WORST_SHARE * len(totals)))
    idx = sorted(range(len(totals)), key=lambda c: totals[c])[-k:]
    return sum(totals[c] for c in idx) / k, idx
