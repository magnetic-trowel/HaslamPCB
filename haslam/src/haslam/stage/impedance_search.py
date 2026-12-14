# SPDX-License-Identifier: GPL-3.0-or-later
"""Matched discrete minimax search. Diagnostic only, no layout promotion."""

from math import isfinite
import numpy as np


def tones(ports, rail, ground, series, hz, *, rms_A, dc_A):
    """One independent sinusoidal load per frequency. No spectrum summation.

    Inject Stage 03 port_moves and matching refill_ports extractions.
    First branch supplies DC. Others are local series RLC branches.
    """
    if (
        not 0 < rms_A < np.inf
        or not 0 <= dc_A < np.inf
        or not series
        or series[0][2] is not None
        or any(x[2] is None for x in series[1:])
    ):
        raise ValueError("explicit source and bypasses required")
    n = len(series)
    if rail.net == ground.net or any(
        len(p.pairs) != n or not p.exact_pitch for p in (rail, ground)
    ):
        raise ValueError("unmatched ports")
    z = ports.impedances(hz, series)
    dc = np.zeros(n)
    dc[0] = dc_A
    r = rail.matrix + ground.matrix
    state = ports.solve(r, dc, np.full(len(z), rms_A), z, np.empty((len(z), 0)))
    ac = state.amps[1:]
    voltage = (ac @ r + z * ac)[:, 0]
    if not np.isfinite(voltage).all() or np.any(voltage.real < 0):
        raise ValueError("invalid port voltage")
    loss = dc @ r @ dc + series[0][0] * dc_A**2 + np.real(voltage) * rms_A
    util = np.zeros(len(z))
    for p in (rail, ground):
        if p.signed.shape != (n, len(p.limits)) or not np.all(
            np.isfinite(p.limits) & (p.limits > 0)
        ):
            raise ValueError("invalid signed sections")
        if len(p.limits):
            current = np.hypot(dc @ p.signed, abs(ac @ p.signed))
            util = np.maximum(util, (current / p.limits).max(axis=1))
    if not np.isfinite(util).all() or not np.isfinite(loss).all():
        raise ValueError("invalid current or loss")
    return dict(
        peak_ohm=float(max(abs(voltage)) / rms_A),
        peak_Hz=float(hz[np.argmax(abs(voltage))]),
        worst_W=float(max(loss)),
        section=float(max(util)),
        branch_A=np.hypot(dc, abs(ac)).max(axis=0).tolist(),
    )


def challenge(
    root,
    alternatives,
    cases,
    measure,
    *,
    budget,
    exhaustive=False,
    confirm=None,
    neighbors=None,
    expired=lambda: False
):
    """Minimize worst matched impedance ratio under per-case loss and RMS gates.

    A case ID binds the excitation, ordered terminals, grid and permissions.
    Alternatives are complete transactions, including compounds. Try previous
    counterexamples first. An unfinished comparison never wins.
    """
    cases = tuple(cases)
    if (
        not cases
        or len(set(cases)) != len(cases)
        or type(budget) != int
        or budget < len(cases)
    ):
        raise ValueError("invalid baseline or budget")
    rows = []
    checks = []
    baseline = {}
    priority = dict.fromkeys(cases, 0)
    best = 1.0
    pick = None

    def read(key, c):
        row = dict(key=key, case=c)
        rows.append(row)
        try:
            m = measure(key, c)
            for field in ("peak_ohm", "worst_W", "section"):
                if (
                    type(m[field]) not in (int, float)
                    or not isfinite(m[field])
                    or m[field] < 0
                ):
                    raise ValueError(field)
            if not m["peak_ohm"]:
                raise ValueError("zero impedance")
            row.update(metrics=m)
            return m
        except (
            ValueError,
            ArithmeticError,
            LookupError,
            TypeError,
            RuntimeError,
        ) as exc:
            row.update(error=str(exc))

    def report(done):
        return dict(
            candidate=pick,
            ratio=best,
            complete=done,
            checks=checks,
            rows=rows,
            verified=False,
        )

    for c in cases:
        if expired():
            return report(False)
        m = read(root, c)
        if m is None:
            return report(False)
        baseline[c] = m
    seen = {root}

    def ordered():
        if neighbors is None:
            yield from alternatives
            return
        # First finish each neighborhood in the caller's tie order. A
        # rejected step cannot beat a later, stronger incumbent. Reuse that
        # negative evidence only within this fixed experiment.
        pending = dict.fromkeys(alternatives)
        if root in pending:
            raise ValueError("root in alternatives")
        at = root
        while True:
            local = set(neighbors(at))
            for key in list(pending):
                if key in local:
                    del pending[key]
                    yield key
            if pick is None or pick == at:
                break
            at = pick
        yield from pending

    for key in ordered():
        if key in seen:
            raise ValueError("duplicate alternative")
        seen.add(key)
        score = 0.0
        valid = True
        for c in sorted(cases, key=priority.get, reverse=True):
            if expired() or len(rows) >= budget:
                return report(False)
            m = read(key, c)
            ref = baseline[c]
            if m is not None:
                score = max(score, m["peak_ohm"] / ref["peak_ohm"])
            if (
                m is None
                or m["section"] > 1
                or m["worst_W"] > ref["worst_W"]
                or score >= best
            ):
                priority[c] += 1
                valid = False
                if not exhaustive:
                    break
        if expired():
            return report(False)
        if valid and confirm is not None:
            record = dict(key=key)
            checks.append(record)
            try:
                valid = confirm(key, record) is True
            except (
                ArithmeticError,
                ValueError,
                RuntimeError,
                LookupError,
                TypeError,
                OSError,
            ) as exc:
                record["error"] = str(exc)
                valid = False
            if expired():
                return report(False)
            record["retained"] = valid
        if valid:
            best, pick = score, key
    return report(True)


def with_modes(hz, series):
    """Add lossless circulating-mode frequencies to a positive sweep.

    Diagonal external L only. The eliminated source current makes the
    source inductance a common term in all circulating modes. These samples
    can expose narrow peaks. Loss shifts the true extrema.
    """
    from scipy.linalg import eigvalsh

    grid = np.asarray(hz, float)
    if grid.ndim != 1 or not grid.size or not np.isfinite(grid).all() or min(grid) <= 0:
        raise ValueError("invalid sweep")
    if (
        len(series) < 2
        or series[0][2] is not None
        or any(not 0 < l < np.inf for _, l, _ in series)
        or any(c is None or not 0 < c < np.inf for _, _, c in series[1:])
    ):
        raise ValueError("missing reactive data")
    l = np.diag([v[1] for v in series[1:]]) + series[0][1]
    c = np.diag([1 / v[2] for v in series[1:]])
    modes = np.sqrt(eigvalsh(c, l)) / (2 * np.pi)
    return np.unique(np.r_[grid, modes[(modes >= grid.min()) & (modes <= grid.max())]])
