# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pass/fail criteria shared by the placer (haslam.physics), the router's prices (haslam.em.spectral) and the
evaluators (haslam.excite.evaluate, haslam.excite.wideband, haslam.intent), so that a layout the placer calls
within budget is one the evaluator calls within budget.

Switch-node overshoot (docs/topics/rules/power/hot-loops.md, place-terms.md section 1):
    the switch node's peak, V_bus + overshoot, stays at or below OVERSHOOT_DERATE (0.85) of the
    switch's absolute maximum V_abs where a loop is designed (placer, router, stage search). The evaluators charge
    nothing up to V_abs itself and only the excess above it (haslam.excite.harm.price). V_abs is the part's stated rating (the SW pin's transient rating
    where its datasheet gives one) when known, else the prior: the smallest standard rating at least
    RATING_MARGIN (1.25) times the bus voltage. An estimated peak above a known V_abs itself is a warning
    (`ring_hazard`), whatever the estimate; a known bus at V_abs, without any ring, is a block (`bus_hazard`).

Cable common mode (docs/topics/physics/fields-emi-budget.md section 1, step 5'):
    a cable of length l carrying common-mode current I radiates at distance r, over a ground plane,
        E = 1.257e-6 f l I / r      (Ott, EMC Engineering, eq. 12-7: a short dipole, l << lambda/2)
    capped at the resonant cable's
        E = 2 x 60 I / r            (a half-wave dipole's broadside field 60 I / r, Balanis, Antenna
                                     Theory, sec. 4.6; doubled by the ground reflection as in 12-7)
    The cap takes over at f = 120 / (1.257e-6 l): 95 MHz for 1 m. The limit is CISPR 32 class B at
    10 m, 30 dBuV/m over 30-230 MHz.
"""
from __future__ import annotations

import math


# ----------------------------------------------------------------------------- switch-node overshoot
V_ABS_LADDER = (5.5, 6.0, 7.0, 10.0, 12.0, 16.0, 18.0, 20.0, 24.0, 28.0, 30.0, 36.0, 40.0, 42.0, 50.0,
                60.0, 65.0, 80.0, 100.0, 150.0, 200.0, 250.0, 400.0, 600.0)
RATING_MARGIN = 1.25            # parts are rated one standard step above 1.25 x their bus (E5)
OVERSHOOT_DERATE = 0.85         # peak stress <= 85 % of the absolute maximum (see hot-loops.md)


def shared_overshoot():
    """Whether the methods (the placer's hot-loop allocation, the router's spectral prices) use this
    criterion with the switch's own rating: HASLAM_SHARED_OVERSHOOT=1. Off by default, so a run reproduces
    the methods as they were until the A/B (docs/research/physics/component-priors.md) decides; the
    evaluators and the hazards always use it."""
    import os
    return os.environ.get("HASLAM_SHARED_OVERSHOOT", "0").strip().lower() in ("1", "true", "yes", "on")


def v_abs_prior(v_bus, margin=RATING_MARGIN):
    """Smallest standard rating >= margin * V_bus: the switch's absolute maximum when no datasheet says."""
    for v in V_ABS_LADDER:
        if v >= margin * v_bus:
            return v
    return margin * v_bus


def overshoot_limits(v_bus, v_abs=None, derate=OVERSHOOT_DERATE):
    """(allowed overshoot above V_bus at the derated line, overshoot that reaches V_abs itself, V_abs used,
    whether V_abs is the part's own rating). Overshoots are in V above the bus. The switch stands off the bus's
    magnitude and its rating is one: a -12 V bus has the +12 V one's limits (signed, its prior rating was the
    smallest of the ladder and its headroom V_abs + 12 V)."""
    known = v_abs is not None and v_abs > 0
    vb = abs(v_bus)
    va = float(v_abs) if known else v_abs_prior(max(vb, 1e-3))
    return max(derate * va - vb, 1e-3), max(va - vb, 1e-3), va, known


def overshoot_basis(v_bus, v_abs=None, derate=OVERSHOOT_DERATE):
    _, _, va, known = overshoot_limits(v_bus, v_abs, derate)
    src = "the switch's rating" if known else f"prior: the next standard rating >= {RATING_MARGIN:g} x V"
    return f"peak <= {derate:g} x V_abs ({va:g} V, {src}) on a {v_bus:g} V bus"


def ring_hazard(cell, objects, v_bus, rings, v_abs, estimate, where="", bus_known=True, settle="", corners=None):
    """A warning when the switch node's estimated peak passes the switch's known rating v_abs, else None. Never a block: no ring of a real board
    with a known loop has confirmed an estimate yet. v_bus, rings: (at typical values, at the top of the ranges) in V, magnitudes. A rating
    that is not known gives no finding. bus_known False: v_bus is the lowest voltage the assumed range allows, so what is found holds
    whatever the bus is. estimate: how the ring was estimated, settle: the fact or measurement that would decide."""
    if not v_abs or v_abs <= 0:
        return None
    peaks = [abs(v) + r for v, r in zip(v_bus, rings)]
    share = [p / v_abs for p in peaks]
    if max(share) <= 1:
        return None
    at = f"{v_bus[0]:.3g} V bus" if bus_known else f"{v_bus[0]:.3g} V bus, the lowest of the assumed range"
    sgn = math.copysign(1.0, v_bus[0])             # the ring runs past the bus, away from ground
    msg = (f"{cell}: on a {at}, the switch node is estimated to peak at {sgn * peaks[0]:.3g} V{where}, {share[0]:.2f} x its switch's {v_abs:g} V rating, "
           f"and at {sgn * peaks[1]:.3g} V, {share[1]:.2f} x, at the top of the ranges. The rating is known, the loop is this layout's, the bus is "
           f"{'known' if bus_known else 'assumed'}. Estimate: {estimate}." + (f" To settle it: {settle}." if settle else ""))
    ev = dict(V_bus=round(v_bus[0], 3), V_bus_source="known" if bus_known else "assumed", overshoot_V=round(rings[0], 3), peak_V=round(sgn * peaks[0], 3),
              top_V=round(sgn * peaks[1], 3), V_abs=v_abs, V_abs_source="part", share_typ=round(share[0], 3), share_top=round(share[1], 3), estimate=estimate,
              settle=settle or None, **(corners or {}))
    return dict(code="overshoot_over_abs_max", severity="warn", category="electrical", message=msg, objects=list(objects), evidence=ev,
                fix="shrink the hot loop (input capacitor beside the switch and its ground, on the same layer, return on the adjacent plane), "
                    "slow the edge or add a snubber")


def bus_hazard(cell, objects, v_bus, v_abs, holds_to=None):
    """A block when a known bus alone, before any ring, reaches the switch's known rating: the supply cannot be used with this part, whatever
    the layout. None below it. holds_to: the highest bus voltage at which this layout's estimated peak stays within the rating."""
    if abs(v_bus) < v_abs:
        return None
    msg = f"{cell}: a {abs(v_bus):.3g} V bus reaches the {v_abs:g} V rating of its switch: this supply cannot be used with this part"
    if holds_to is not None:
        msg += f". With this layout the estimated peak stays within the rating up to a bus of {holds_to:.3g} V"
    return dict(code="bus_over_rating", severity="block", category="electrical", message=msg, objects=list(objects),
                evidence=dict(V_bus=round(v_bus, 3), V_bus_source="known", V_abs=v_abs,
                              **({} if holds_to is None else dict(layout_holds_to_V=round(holds_to, 3)))),
                fix="choose a part with a higher rating, or a lower supply")


# ----------------------------------------------------------------------------- cable common mode
OTT_K = 1.257e-6                # V/m per (Hz m A / m): mu0 f l I / r x 2 (ground reflection)
E_CAP_K = 2 * 60.0              # V/m per (A / m): a resonant cable's field, ground reflection included
CISPR32_B_10M = 10 ** (30.0 / 20) * 1e-6     # V/m, 30-230 MHz at 10 m: the receiver's reading (RMS-calibrated)
# An EMI receiver reads a narrowband harmonic of peak amplitude a as a / sqrt(2) (its detectors are calibrated
# in the RMS of a sinusoid). The spectra here are one-sided peak amplitudes (2 |c_n|), so a limit on such an
# amplitude is the limit line times this; the functions below are in receiver terms, like the limit itself.
PEAK_PER_RMS = math.sqrt(2.0)
F_CM = (30e6, 230e6)
R_CM = 10.0                     # m, the CISPR 32 class B distance
L_CABLE_M = 1.0
Z_CM = 150.0                    # ohm, a typical cable's common-mode impedance (fields-emi-budget.md)


def cable_e(f, i, l=L_CABLE_M, r=R_CM):
    """Field (V/m) at r from a cable of length l carrying common-mode current i (A) at f (Hz)."""
    return min(OTT_K * f * l, E_CAP_K) * i / r


def cable_i_lim(f, l=L_CABLE_M, r=R_CM, e_lim=CISPR32_B_10M):
    """The common-mode current (A) at f that radiates the limit field."""
    return e_lim * r / min(OTT_K * f * l, E_CAP_K)


def cable_v_lim(f, l=L_CABLE_M, z_cm=Z_CM):
    """The common-mode voltage (V) at f between two cable attachment points that drives the limit current
    through the cable's common-mode impedance."""
    return z_cm * cable_i_lim(f, l)
