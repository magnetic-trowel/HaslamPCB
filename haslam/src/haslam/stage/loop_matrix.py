# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional copper-only impedance of paired feed and return paths."""
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True)
class LoopMatrix:
    patterns: tuple
    frequency_Hz: float
    resistance_ohm: np.ndarray
    inductance_H: np.ndarray
    solved_columns: int


def simultaneous(field, series, load_A):
    """One frequency, complex RMS loads, all sinks drawing from one bank.

    Input order is sink-major, identical source order within each sink.
    Each external series impedance occurs exactly once. No inferred ratings.
    """
    from .port_moves import impedances

    loads = np.asarray(load_A, complex)
    m, n = len(field.patterns), len(series)
    if (not n or m % n or loads.shape != (m//n,) or not np.isfinite(loads).all()):
        raise ValueError("need complete shared bank and sink phasors")
    sources = [(a, d) for (a, _), (_, d) in field.patterns[:n]]
    sinks = [(b, c) for (_, b), (c, _) in field.patterns[::n]]
    if (len(set(sources)) != n or len(set(sinks)) != len(sinks)
            or field.patterns != tuple(((a, b), (c, d)) for b, c in sinks for a, d in sources)):
        raise ValueError("unmatched shared-bank order")
    ext = impedances([field.frequency_Hz], series)[0]
    z = field.resistance_ohm + 2j*np.pi*field.frequency_Hz*field.inductance_H
    # One star of paths spans the whole bank. Choose all sources to sink 0
    # and divert each additional load from sink 0 through the first source.
    # Solving all m paths as independent branches would be singular.
    offset = np.zeros(m, complex)
    offset[0] = -loads[1:].sum()
    offset[n::n] = loads[1:]
    k = np.zeros((n+1, n+1), complex)
    k[:n, :n] = z[:n, :n] + np.diag(ext)
    k[:n, -1], k[-1, :n] = -1, 1
    if np.linalg.cond(k) > 1e12:
        raise ArithmeticError("unresolved shared bank")
    amps = np.linalg.solve(k, np.r_[-z[:n] @ offset, loads.sum()])[:n]
    paths = offset.copy()
    paths[:n] += amps
    voltage = (z @ paths).reshape(-1, n) + ext*amps
    copper = np.vdot(paths, z @ paths)
    parts = np.dot(ext, abs(amps)**2)
    if (not np.allclose(voltage, voltage[:, :1], rtol=1e-7, atol=1e-10)
            or not np.isclose(amps.sum(), loads.sum(), rtol=1e-8, atol=1e-10)
            or not np.isclose(copper+parts, np.vdot(loads, voltage[:, 0]), rtol=1e-7, atol=1e-10)):
        raise ArithmeticError("shared voltage, current or power mismatch")
    return dict(branch_A=amps, sink_V=voltage[:, 0], copper_W=float(copper.real),
                external_W=float(parts.real))
