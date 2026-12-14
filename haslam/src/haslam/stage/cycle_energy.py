# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Periodic CCM moments and loss ownership on a fixed linear supply network."""
import numpy as np
from scipy.linalg import expm, solve_continuous_lyapunov

from . import cycle_supply as supply
from .cycle_barrels import moments


def _period(a, g, winding, k, pp, buck):
    """Integrate affine ramps and recover quadratic moments by periodic balance."""
    n = len(a)
    # One augmented exponential handles the propagation, integral and
    # integral of integral. No unstable backward-time exponential.
    t = np.zeros((3*n+3, 3*n+3))
    t[:n, :n], t[:n, -3:-1] = a, g
    t[n:3*n, :2*n] = np.eye(2*n)
    phases = []
    for on, width in ((1, k), (0, 1-k)):
        delta = pp if bool(on) == buck else -pp
        start = np.array([-delta/2, on*(winding-delta/2)-k*winding])
        slope = np.array([delta, on*delta])/width
        t[-3:-1, -1] = slope
        p = expm(t*width)
        phases.append((p[:, :n], p[:, -3:] @ np.r_[start, 1.], start, slope, width))
    (p, u, *_), (q, v, *_) = phases
    m = np.eye(n)-q[:n] @ p[:n]
    if np.linalg.cond(m) > 1e11:
        raise ArithmeticError("ill-conditioned periodic orbit")
    initial = np.linalg.solve(m, q[:n] @ u[:n]+v[:n])
    state = initial
    cross = np.zeros((n, 2))
    mean = np.zeros(n)
    for mat, offset, start, slope, width in phases:
        state, area, back = np.split((mat @ state+offset)[:3*n], 3)
        mean += area
        cross += np.outer(area, start)+np.outer(width*area-back, slope)
    if max(np.linalg.norm(state-initial), np.linalg.norm(mean)) > 1e-7*winding:
        raise ArithmeticError("nonperiodic or biased trajectory")
    rhs = g @ cross.T
    rhs = -rhs-rhs.T
    cov = solve_continuous_lyapunov(a, rhs)
    if np.linalg.norm(a @ cov+cov @ a.T-rhs) > 1e-7*max(np.linalg.norm(rhs), 1e-14):
        raise ArithmeticError("inconsistent periodic moment balance")
    var = pp**2/12
    forcing = np.array([[var, k*var], [k*var, k*(1-k)*winding**2+k*var]])
    joint = np.block([[(cov+cov.T)/2, cross], [cross.T, forcing]])
    if not np.isfinite(joint).all() or np.linalg.eigvalsh(joint)[0] < -1e-8*winding**2:
        raise ArithmeticError("invalid joint covariance")
    return joint


def _power(matrix, second):
    return float(np.sum(matrix*second))


def _system(model, *, winding_A, port_A, ripple_pp_A, frequency_Hz,
              resistance_ohm, inductance_H, capacitance_F):
    n = len(model["patterns"])
    if (n < 3 or not 0 < port_A < winding_A < np.inf or not 0 < frequency_Hz < np.inf
            or type(model["buck"]) is not bool):
        raise ValueError("invalid operating point")
    k = port_A/winding_A
    moments(0., 0., 0., winding_A, k, ripple_pp_A)
    if np.iscomplexobj(capacitance_F):
        raise ValueError("real capacitances required")
    caps = np.asarray(capacitance_F, float)
    if caps.shape != (n-2,) or not np.all(np.isfinite(caps) & (caps > 0)):
        raise ValueError("missing effective capacitance")
    sheets = {key: supply.passive(x, n) for key, x in model["sheets"].items()}
    if len(sheets) != 2 or set(sheets) != {model["rail"], model["ground"]}:
        raise ValueError("incomplete sheet pair")
    external = supply.passive(resistance_ohm, n)
    if np.any(external != np.diag(np.diag(external))) or np.any(external.diagonal() < 0):
        raise ValueError("need explicit branch losses for ownership")
    r = external+sum(sheets.values())
    l = supply.passive(inductance_H, n)
    b = np.eye(n)[:, :2]
    d = np.eye(n)[:, 2:]-b[:, 1:2]
    lm = d.T @ l @ d
    rm = d.T @ r @ d
    if min(np.linalg.eigvalsh(x)[0] for x in (lm, rm)) <= 0:
        raise ValueError("need inductive, damped circulating modes")
    # x = H f + D z. H carries all instantaneous jumps. z and capacitor
    # charge stay continuous because D' L H = 0.
    f = -np.linalg.solve(lm, d.T @ l @ b)
    h = b+d @ f
    m = n-2
    freq = frequency_Hz
    c = np.diag(1/caps)
    a = np.block([[-np.linalg.solve(lm, rm)/freq, -np.linalg.solve(lm, c)/freq**2],
                  [np.eye(m), np.zeros((m, m))]])
    g = np.vstack([-np.linalg.solve(lm, d.T @ r @ h)/freq, f])
    return k, caps, sheets, external, r, l, b, d, h, a, g


def partition(model, *, winding_A, port_A, ripple_pp_A, frequency_Hz,
              resistance_ohm, inductance_H, capacitance_F):
    """All harmonics of the ideal piecewise-linear CCM drive, including DC.

    Independent resistances in pattern order. Mutual inductance is allowed.
    Return a matrix and a square root compatible with quadratic deposition.
    """
    k, caps, sheets, external, r, _, b, d, h, a, g = _system(
        model, winding_A=winding_A, port_A=port_A, ripple_pp_A=ripple_pp_A,
        frequency_Hz=frequency_Hz, resistance_ohm=resistance_ohm,
        inductance_H=inductance_H, capacitance_F=capacitance_F)
    m, freq = len(caps), frequency_Hz
    joint = _period(a, g, winding_A, k, ripple_pp_A, model["buck"])
    tx = np.column_stack([d, np.zeros_like(d), h])
    ac = tx @ joint @ tx.T
    dc = b @ [winding_A, port_A]
    total = ac+np.outer(dc, dc)
    vals, vectors = np.linalg.eigh(total)
    if vals.min() < -1e-9*winding_A**2:
        raise ArithmeticError("negative current energy")
    states = np.sqrt(np.maximum(vals, 0.))[:, None]*vectors.T
    parts = total.diagonal()*external.diagonal()
    result = dict(verified=False, mean_A=dc.tolist(), ac_A2=ac.tolist(), total_A2=total.tolist(),
                states_A=states.tolist(), rms_A=np.linalg.norm(states, axis=0).tolist(),
                capacitor_ac_V=(np.sqrt(np.maximum(0., joint.diagonal()[m:2*m]))/(freq*caps)).tolist(),
                sheet_W={key: _power(x, total) for key, x in sheets.items()},
                sheet_ac_W={key: _power(x, ac) for key, x in sheets.items()},
                winding_boundary_W=float(parts[0]), external_port_W=float(parts[1]),
                local_esr_W=parts[2:].tolist(), total_W=_power(r, total),
                omitted_cell_caps=model.get("omitted_cell_caps"))
    if not all(np.all(np.isfinite(x)) for x in
               (total, states, parts, result["capacitor_ac_V"], result["total_W"])):
        raise ArithmeticError("nonfinite periodic solution")
    return result
