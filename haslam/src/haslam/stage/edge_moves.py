# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional joint charge relaxation and switch-energy ranking on a fixed loop."""
from dataclasses import dataclass

import numpy as np
from scipy.linalg import solve

from .electrical_moves import LoopScreen, Prediction


def _field(lab, st):
    if not all(np.array_equal(a, b) for a, b in zip(st.idx, np.nonzero(lab >= 0), strict=True)):
        raise ValueError("stale copper occupancy")
    q = np.zeros(lab.shape)
    q[st.idx] = st.q
    v = st.es.apply(q)
    target = lab[st.idx] == st.sw
    residual = np.linalg.norm(v[st.idx] - target)
    if not target.any() or not residual <= 1e-7 * np.sqrt(target.sum()):
        raise ValueError("unresolved switch potential")
    return q, v


class ChargePatch:
    """Snapshot of the layered, translation/reflection invariant static kernel."""

    def __init__(self, lab, st):
        self.lab = lab.copy()
        self.sw = st.sw
        self.q, self.v = _field(lab, st)
        self.kernel = np.empty((len(lab), *lab.shape))
        for layer in range(len(lab)):
            impulse = np.zeros(lab.shape)
            impulse[layer, 0, 0] = 1.
            self.kernel[layer] = st.es.apply(impulse)

    def delta(self, edits, radius=2, budget=256):
        """Signed farads for changes already validated by LoopScreen.

        Relax unchanged metal within a lateral Chebyshev radius on all layers.
        Hold distant charges fixed. Fail closed on overly large dense systems.
        """
        if not isinstance(radius, int) or not 0 <= radius <= 16 or not 1 <= budget <= 1024:
            raise ValueError("invalid charge neighborhood")
        removed = sorted(c for c, n in edits.items() if n == -1)
        added = sorted(c for c, n in edits.items() if n >= 0)
        active = removed + added
        n = len(active)
        if not n or n != len(edits) or n > budget:
            raise ValueError("invalid charge patch or over budget")
        for c in active:
            np.ravel_multi_index(c, self.lab.shape)
            if (self.lab[c] >= 0) != (edits[c] == -1):
                raise ValueError("expected a metal toggle")
        _, ny, nx = self.lab.shape
        near = set()
        for _, y, x in active:
            y0, x0 = max(0, y-radius), max(0, x-radius)
            block = self.lab[:, y0:y+radius+1, x0:x+radius+1]
            near.update(zip(*(np.argwhere(block >= 0) + (0, y0, x0)).T))
            if len(near) + len(added) > budget:
                raise ValueError("charge patch over budget")
        sites = active + sorted(near.difference(active))
        l, y, x = np.asarray(sites).T
        p = self.kernel[l, l[:, None], abs(y[:, None]-y), abs(x[:, None]-x)]
        k = p[:n, :n]
        if len(sites) > n:
            k = k - p[:n, n:] @ solve(p[n:, n:], p[n:, :n], assume_a="pos")
        r = len(removed)
        q = np.array([self.q[c] for c in removed])
        gain = -q @ k[:r, :r] @ q
        if added:
            residual = np.array([(edits[c] == self.sw) - self.v[c] for c in added])
            d = residual + k[r:, :r] @ q
            gain += d @ solve(k[r:, r:], d, assume_a="pos")
        if not np.isfinite(gain):
            raise ValueError("nonfinite charge prediction")
        return float(gain)


@dataclass(frozen=True)
class EdgeCost:
    """Explicit swing and unrecovered fractions per full hard switching cycle."""
    swing_V: float
    cap_fraction: float
    loop_fraction: float

    def __post_init__(self):
        if (not np.isfinite(self.swing_V) or self.swing_V <= 0
                or not 0 <= self.cap_fraction <= 1 or not 0 <= self.loop_fraction <= 1):
            raise ValueError("invalid edge assumptions")

    def terms(self, w, delta):
        if not all(0 < x < np.inf for x in (w.kappa, w.kL, w.f_fund)):
            raise ValueError("missing excitation coefficients")
        terms = dict(resistive_W=w.kappa * delta["R_loop"],
                     inductive_W=self.loop_fraction * w.kL * delta["L_loop"],
                     capacitive_W=self.cap_fraction * w.f_fund * self.swing_V**2 * delta["C_sw"])
        if not np.isfinite(list(terms.values())).all():
            raise ValueError("invalid energy terms")
        return terms


class EdgeScreen:
    """One matched analysis. Scores only prioritize refills, never certify them."""

    def __init__(self, window, analysis):
        if analysis.get("static") is None or not {"R_loop", "L_loop", "C_sw"} <= analysis["maps"].keys():
            raise ValueError("need all three sensitivities and a static solution")
        if not (window.sw_net in window.m.nets
                and window.m.nets.index(window.sw_net) == analysis["static"].sw):
            raise ValueError("unmatched switch net")
        self.window = window
        self.loop = LoopScreen(window, analysis)
        self.patch = ChargePatch(self.loop.lab, analysis["static"])

    def score(self, edits, cost, *, changed=(), radius=2, budget=256):
        raw = self.loop.score(edits, changed=changed)
        if not raw.valid:
            return raw
        toggles = {c: n for c, n in edits.items() if self.loop.lab[c] != n}
        delta = {key: raw.delta[key] for key in ("R_loop", "L_loop")}
        try:
            delta["C_sw"] = self.patch.delta(toggles, radius, budget)
            terms = cost.terms(self.window, delta)
        except (ValueError, np.linalg.LinAlgError) as error:
            return Prediction({}, raw.gained_mm2, raw.lost_mm2, (str(error),))
        return Prediction(dict(delta, **terms, edge_W=sum(terms.values())),
                          raw.gained_mm2, raw.lost_mm2)


def compare_edges(w, before, after, corners, *, floor_W):
    """Compare two solved, matched windows over user-supplied switch scenarios.

    The caller must verify matched loads, source, pads, net roles and mesh.
    Endpoints of a box in (loop fraction, cap_fraction * swing_V**2)
    suffice because the cost is affine in those variables.
    """
    if not np.isfinite(floor_W) or floor_W < 0:
        raise ValueError("need a nonnegative resolution")
    delta = {}
    for k in ("R_loop", "L_loop", "C_sw"):
        a, b = before.get(k), after.get(k)
        if a is None or b is None or not (0 < a < np.inf and 0 < b < np.inf):
            raise ValueError(f"missing or nonphysical {k}")
        delta[k] = b - a
    scenarios = [c.terms(w, delta) for c in corners]
    if not scenarios:
        raise ValueError("no switch scenarios")
    totals = [sum(row.values()) for row in scenarios]
    low, high = min(totals), max(totals)
    decision = ("gain" if high < -floor_W else "loss" if low > floor_W
                else "unresolved")
    return dict(delta=delta, scenarios=scenarios, interval_W=(low, high), decision=decision)


def edge_peak(*, L_H, C_F, R_ohm, current_A, fall_s):
    """Peak absolute excursion of LC v'' + RC v' + v = -L dI/dt.

    Start at rest. Linear current fall followed by free decay. Inputs are
    total effective parameters for this transient, including package and
    device terms. Return volts, never an absolute-maximum clearance.
    """
    from scipy.linalg import expm

    if (not np.isfinite([L_H, C_F, R_ohm, current_A, fall_s]).all()
            or min(L_H, C_F, current_A, fall_s) <= 0 or R_ohm < 0):
        raise ValueError("invalid series RLC or ramp")
    # Dimensionless time in radians at the undamped natural frequency.
    z = R_ohm * np.sqrt(C_F/L_H) / 2
    t = fall_s / np.sqrt(L_H*C_F)
    drive = L_H * current_A / fall_s
    if z < 1:
        omega = np.sqrt((1-z)*(1+z))
        if t >= np.pi / omega:
            # After this first maximum, the unforced response is a
            # difference of two step responses in [0, first maximum].
            return float(drive * (1 + np.exp(-z*np.pi/omega)))
    # Ramp ended while step response was still rising. Solve for the
    # first zero of the free derivative. Later extrema cannot be larger.
    a = np.array([[0., 1., 0.], [-1., -2*z, 1.], [0., 0., 0.]])
    v, slope = expm(a*t)[:2, 2]
    if slope <= 0:
        return float(drive*v)
    ratio = slope / (v + z*slope)
    if z < 1:
        dt = np.arctan(omega*ratio) / omega
    elif z > 1:
        beta = np.sqrt((z-1)*(z+1))
        dt = np.arctanh(beta*ratio) / beta
    else:
        dt = ratio
    return float(drive * (expm(a[:2, :2]*dt)[0] @ [v, slope]))


def compare_refills(control, candidate, *, corners, floor_W):
    """Fresh R, L and C for two adjoint windows built from independent refills.

    Enforce the same electrical problem while allowing new copper and via
    positions. Compare terminal identities, not rasterized pad locations.
    External exit and ordered sink contracts still belong to the caller.
    """
    from . import adjoint

    for key in ("source", "op_point", "sw_net", "f_fund", "f_edge", "win",
                "pitch", "kappa", "kL", "inj"):
        if getattr(control, key) != getattr(candidate, key):
            raise ValueError(f"unmatched {key}")
    if (not control.sw_net or control.op_point["I_A"] <= 0
            or not 0 < control.op_point["D"] < 1):
        raise ValueError("missing switch excitation")
    def loads(w, f):
        return [(x.name, x.a, x.b, x.short, x.z(2*np.pi*f)) for x in w.lumped[f]]

    for f in (control.f_fund, control.f_edge):
        if loads(control, f) != loads(candidate, f):
            raise ValueError("unmatched circuit impedances")
    a, b = control.m, candidate.m
    left, right = control.stack, candidate.stack
    if (a.lab.shape != b.lab.shape or a.layers != b.layers
            or a.terminals.keys() != b.terminals.keys()
            or not np.array_equal(left[0].eps, right[0].eps)
            or not np.array_equal(left[0].z, right[0].z)
            or not np.array_equal(left[1], right[1])
            or any(not np.array_equal(control.rscale[f], candidate.rscale[f])
                   for f in (control.f_fund, control.f_edge))):
        raise ValueError("unmatched mesh, material or terminal set")

    def fresh(w):
        original = w.m.lumped
        try:
            if w.sw_net not in w.m.nets or not (w.m.lab == w.m.nets.index(w.sw_net)).any():
                raise ValueError("no switch copper in window")
            bands = adjoint.solve_window(w)
            static = adjoint.static_solve(w.m, *w.stack, w.sw_net)
            _field(w.m.lab, static)
            return adjoint.values(w, bands, static)
        finally:
            w.m.lumped = original

    before, after = fresh(control), fresh(candidate)
    corners = tuple(corners)
    result = compare_edges(control, before, after, corners, floor_W=floor_W)
    match = (control.source, control.sw_net, control.win, dict(control.op_point),
             control.f_fund, control.f_edge, corners, tuple(left[0].eps), tuple(left[1]),
             tuple((layer.name, layer.t, layer.nsub) for layer in a.layers),
             tuple((f, dict(control.inj[f]), loads(control, f)) for f in sorted(control.inj)))
    return dict(result, before=before, after=after, pitch_mm=control.pitch, match=match)


def across_meshes(reviews, *, floor_W):
    """Require an observed margin larger than the last mesh drift per scenario.

    Empirical resolution check only. Supply ordered coarse-to-fine reviews
    with identical scenarios, problem and drive. No extrapolation.
    """
    if not np.isfinite(floor_W) or floor_W < 0 or len(reviews) < 2:
        raise ValueError("need a resolution and multiple meshes")
    if any(r["match"] != reviews[0]["match"] for r in reviews):
        raise ValueError("unmatched mesh comparisons")
    pitch = np.array([r["pitch_mm"] for r in reviews])
    if not np.all(np.isfinite(pitch) & (pitch > 0)) or not np.all(np.diff(pitch) < 0):
        raise ValueError("need strict mesh refinement")
    totals = np.array([[sum(c.values()) for c in row["scenarios"]] for row in reviews])
    if not totals.size or not np.isfinite(totals).all():
        raise ValueError("missing or nonfinite edge scenarios")
    drift = np.abs(totals[-1]-totals[-2])
    margin = np.maximum(floor_W, drift)
    gain = np.all(totals < -floor_W) and np.all(totals[-1] < -margin)
    loss = np.all(totals > floor_W) and np.all(totals[-1] > margin)
    return dict(decision="gain" if gain else "loss" if loss else "unresolved",
                drift_W=drift.tolist(), final_W=totals[-1].tolist())
