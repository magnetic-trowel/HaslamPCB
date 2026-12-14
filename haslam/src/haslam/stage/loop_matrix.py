# SPDX-License-Identifier: GPL-3.0-or-later
"""Optional copper-only impedance of paired feed and return paths."""
from dataclasses import dataclass

import numpy as np

from haslam.em import solve as em


@dataclass(frozen=True)
class LoopMatrix:
    patterns: tuple
    frequency_Hz: float
    resistance_ohm: np.ndarray
    inductance_H: np.ndarray
    solved_columns: int


def extract(mesh, patterns, frequency_Hz, *, port_rl, drive_basis=None):
    """Signed ((feed+, feed-), (return+, return-)) per unit loop current.

    Use one unloaded mesh including all four terminals of every drive and
    their common environment. All columns see the same equipotential lands.
    Only the board part of each loop is present. Port rows exclude package,
    source, device and capacitor internals. Preserve order across refills.
    """
    if not 0 < frequency_Hz < np.inf or mesh.lumped:
        raise ValueError("need finite frequency and unloaded copper")
    patterns = tuple((tuple(p), tuple(q)) for p, q in patterns)
    if not patterns or len(set(patterns)) != len(patterns):
        raise ValueError("missing or duplicate drive")
    drives = []
    net = em.Network(mesh)
    islands = None
    for (a, b), (c, d) in patterns:
        keys = (a, b, c, d)
        if any(t not in net.term_node for t in keys):
            raise ValueError("missing pad terminal")
        nodes = [net.term_node[t] for t in keys]
        i, j, k, l = (net.comp[t] for t in nodes)
        if len(set(nodes)) != 4 or i != j or k != l or i == k:
            raise ValueError("open, collapsed or shorted loop")
        if islands is not None and islands != (i, k):
            raise ValueError("unmatched rail or return")
        islands = (i, k)
        drives.append({a: 1., b: -1., c: 1., d: -1.})
    # Reuse Stage 08's checked PEEC solve. Transform both voltage and current
    # bases by power congruence. Dependent paths remain in the final matrix.
    del net
    if drive_basis is None:
        basis, tx = drives, np.eye(len(drives))
    else:
        basis, transform = drive_basis(drives)
        tx = np.asarray(transform, float).T
        keys = sorted({key for col in drives for key in col})
        def incidence(rows):
            return np.array([[col.get(k, 0.) for k in keys] for col in rows])
        if (not basis or any(col not in drives for col in basis)
                or tx.shape != (len(basis), len(drives)) or np.max(abs(tx)) > 4
                or not np.allclose(tx.T @ incidence(basis), incidence(drives),
                                   rtol=0., atol=1e-12)):
            raise ValueError("unmatched independent drives")
    resistance, inductance = port_rl(mesh, basis, frequency_Hz=frequency_Hz)
    result = []
    for mat in (resistance, inductance):
        if (np.shape(mat) != (len(basis), len(basis)) or np.iscomplexobj(mat)
                or not np.isfinite(mat).all()):
            raise ValueError("invalid field operator")
        full = tx.T @ mat @ tx
        scale = np.max(abs(full))
        if (not np.isfinite(full).all() or np.any(full.diagonal() <= 0)
                or np.max(abs(full-full.T)) > 1e-8*scale
                or np.linalg.eigvalsh(full)[0] < -1e-8*scale):
            raise ArithmeticError("nonpassive or nonreciprocal transfer")
        result.append((full+full.T)*.5)
    return LoopMatrix(patterns, frequency_Hz, *result, len(basis))


def supply_H(result, model, terminals):
    """Map board L into refill_ports.supply_table order with explicit polarity.

    terminals maps each pad UUID to its unique EM terminal label. Preserve
    ordered feed and return pairs. A pulse-only table has a dummy first
    winding column and cannot represent a complete converter.
    """
    patterns = list(model["patterns"])
    pulse = model["pulse_only"]
    if type(pulse) is not bool or not patterns or pulse != (patterns[0] is None):
        raise ValueError("ambiguous winding")
    if pulse:
        patterns.pop(0)
    if len(patterns) != len(result.patterns):
        raise ValueError("unmatched drive count")
    try:
        names = {key: terminals[key] for pair in patterns for drive in pair for key in drive}
    except (KeyError, TypeError) as exc:
        raise ValueError("missing pad identity") from exc
    if len(set(names.values())) != len(names):
        raise ValueError("ambiguous terminal")
    matched = tuple(tuple(tuple(names[t] for t in drive) for drive in pair) for pair in patterns)
    if matched != result.patterns:
        raise ValueError("unmatched port order or direction")
    return np.pad(result.inductance_H, ((1, 0), (1, 0))) if pulse else result.inductance_H.copy()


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
