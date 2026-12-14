# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Opt-in return pour proposals driven by two Maxwell excitations."""

from dataclasses import dataclass, replace

import numpy as np
import shapely as sh

from . import adjoint
from . import copper_reserve as cr


@dataclass(frozen=True)
class Coupling:
    signature: tuple
    victim: str
    switch_F: float
    transfer_F: float
    screening_F: np.ndarray
    loading_F: np.ndarray


def _signature(w):
    m = w.m
    stack, zs = w.stack
    return (
        w.sw_net,
        m.pitch,
        m.x0,
        m.y0,
        tuple(m.nets),
        tuple(a.name for a in m.layers),
        tuple(stack.z),
        tuple(stack.eps),
        tuple(zs),
        m.lab.shape,
        m.lab.tobytes(),
    )


def _field(m, st):
    q = np.zeros_like(m.lab, dtype=float)
    q[st.idx] = st.q
    phi = st.es.apply(q)
    err = phi[st.idx] - (m.lab[st.idx] == st.sw)
    if not np.isfinite(phi).all() or np.linalg.norm(err) > 1e-7 * np.sqrt(
        np.count_nonzero(m.lab == st.sw)
    ):
        raise ArithmeticError("unresolved panel potentials")
    return q, phi


def coupling(w, victim):
    """Positive mutual capacitance magnitude with all other nets grounded.

    Local screening and added switch capacitance for a grounded panel.
    Each uses the same approximate Schur denominator, which cancels in
    their ratio. Only this ratio is exact for an isolated panel addition.
    Re-solve every finite shape with its surrounding conductors.
    """
    m = w.m
    if (
        not w.sw_net
        or not victim
        or victim == w.sw_net
        or any(
            n not in m.nets or not np.any(m.lab == m.nets.index(n))
            for n in (victim, w.sw_net)
        )
    ):
        raise ValueError("need distinct occupied switch and victim nets")
    a = adjoint.static_solve(m, *w.stack, w.sw_net)
    b = adjoint.static_solve(m, *w.stack, victim, es=a.es)
    q, u = _field(m, a)
    p, v = _field(m, b)
    c = -q[m.lab == b.sw].sum()
    other = -p[m.lab == a.sw].sum()
    if c < 0 or not np.isclose(c, other, atol=1e-20, rtol=1e-5):
        raise ArithmeticError("nonreciprocal transfer")
    scale = np.where(m.lab < 0, 1 / a.Pd[:, None, None], 0)
    return Coupling(
        _signature(w), victim, float(a.C), float(c), u * v * scale, u * u * scale
    )


def ground_room(board, fills, net, layer, **kwargs):
    """Allow attachment to existing return pours as well as solid copper."""
    active = {**fills, net: {**fills.get(net, {}), layer: []}}
    r = cr.reserve(board, active, net, layer, **kwargs)
    fixed = sh.union_all([r.fixed, *fills.get(net, {}).get(layer, [])])
    return replace(r, fixed=fixed)


def shield(w, field, r, *, price):
    """Price is required mutual reduction per farad of extra switch load."""
    m = w.m
    l = [a.name for a in m.layers].index(r.layer)
    if (
        field.signature != _signature(w)
        or r.net not in m.nets
        or r.net in (w.sw_net, field.victim)
        or not 0 <= price < np.inf
    ):
        raise ValueError("invalid shield request")
    selected = (
        (field.screening_F[l] > price * field.loading_F[l])
        & (m.lab[l] < 0)
        & m.cells_in(r.allowed)
    )
    return _shape(m, r, selected)


def _shape(m, r, selected):
    x, y = m.centres()
    p = m.pitch / 2
    xx, yy = x[selected], y[selected]
    region = sh.union_all(sh.box(xx - p, yy - p, xx + p, yy + p), grid_size=1e-6)
    return r.clean(region.buffer(max(r.minimum, m.pitch)))


def _contract(w, victim):
    """Identify matched windows, terminals and complex drives for a replay."""
    from hashlib import sha256

    m = w.m
    stack, zs = w.stack
    if not 0 < w.f_fund < w.f_edge < np.inf:
        raise ValueError("invalid bands")
    terms = tuple(
        sorted(
            (name, tuple(sorted(map(tuple, cells))))
            for name, cells in m.terminals.items()
        )
    )
    common = (
        w.source,
        w.sw_net,
        victim,
        m.pitch,
        m.x0,
        m.y0,
        m.lab.shape,
        tuple((a.name, a.z, a.t, a.nsub) for a in m.layers),
        tuple(stack.z),
        tuple(stack.eps),
        tuple(zs),
        terms,
    )
    bands = []
    for f in (w.f_fund, w.f_edge):
        ports = tuple(sorted(w.inj[f].items()))
        loads = tuple(
            sorted(
                (
                    part.a,
                    part.b,
                    part.name,
                    complex(part.z(2 * np.pi * f)).real,
                    complex(part.z(2 * np.pi * f)).imag,
                )
                for part in w.lumped[f]
            )
        )
        bands.append(
            (f, ports, loads, None if w.rscale[f] is None else tuple(w.rscale[f]))
        )
    return sha256(repr((common, bands)).encode()).hexdigest()


def measure(w, victim):
    """Recompute lumped component return paths at both frequencies."""
    contract = _contract(w, victim)
    pair = coupling(w, victim)
    bands = adjoint.solve_window(w)
    for band in bands.values():
        _check(w, band)
    v = {
        "R_loop": adjoint.value(bands["R"], "R"),
        "L_loop": adjoint.value(bands["L"], "L"),
    }
    result = {
        "R_ohm": v["R_loop"],
        "L_H": float(v["L_loop"]),
        "edge_R_ohm": adjoint.value(bands["L"], "R"),
        "switch_F": pair.switch_F,
        "transfer_F": pair.transfer_F,
    }
    if not np.isfinite(list(result.values())).all() or min(result.values()) < 0:
        raise ArithmeticError("invalid response")
    result["contract"] = contract
    return result


def _poisson(shape, height):
    """Half-space propagation kernel integrated over each unit grid cell."""
    y, x = np.ogrid[1 - shape[0] : shape[0], 1 - shape[1] : shape[1]]

    def angle(u, v):
        return np.arctan2(u * v, height * np.sqrt(u * u + v * v + height**2))

    return (
        angle(x + 0.5, y + 0.5)
        + angle(x - 0.5, y - 0.5)
        - angle(x + 0.5, y - 0.5)
        - angle(x - 0.5, y + 0.5)
    ) / (2 * np.pi)


def image_density(w, layer):
    """Ideal infinite return-plane template in squared amperes per pixel.

    Propagate signed switch currents to the requested layer. The square
    magnitude is taken only after superposing the complex contributions.
    This assumes parallel planes. Re-solve on finite, slotted copper.
    """
    from scipy.signal import fftconvolve

    m = w.m
    target = m.layers[[a.name for a in m.layers].index(layer)]
    band = adjoint.solve_window(w, ("L",))["L"]
    _check(w, band)
    net = band.net
    total = np.zeros((m.ny, m.nx))
    for axis, (dj, di) in (("x", (0, 1)), ("y", (1, 0))):
        bars = net.fil[axis]
        sheets = net.layer_of_sub[bars["s"]]
        current = band.I[net.off[axis] : net.off[axis] + len(sheets)]
        result = np.zeros_like(total, complex)
        for k, a in enumerate(m.layers):
            if a.name == layer:
                continue
            take = (sheets == k) & (
                m.lab[k, bars["j"], bars["i"]] == m.nets.index(w.sw_net)
            )
            if not take.any():
                continue
            u = np.zeros_like(result)
            j, i = bars["j"][take], bars["i"][take]
            np.add.at(u, (j, i), current[take] / 2)
            np.add.at(u, (j + dj, i + di), current[take] / 2)
            h = abs(a.z + a.t / 2 - target.z - target.t / 2) / m.pitch
            if not h > 0:
                raise ValueError("coincident sheets")
            result += fftconvolve(u, _poisson(u.shape, h), mode="same")
        total += abs(result) ** 2
    if not np.isfinite(total).all() or total.max() == 0:
        raise ValueError("missing projected current")
    return total


def _check(w, band):
    rhs, opened = adjoint._balanced(band.net, band.sys, w.inj[band.f], 1e-3)
    full = np.r_[np.zeros(band.net.n_br), -rhs]
    scale = np.linalg.norm(full)
    error = np.linalg.norm(band.sys.matvec(band.x) - full)
    if opened or scale == 0 or not error <= 2 * adjoint.ADJ_TOL * scale:
        raise ArithmeticError("unresolved loop")


def image_front(w, r, *, fraction):
    """Grow from the highest image current down to a fraction of its peak."""
    if not 0 < fraction <= 1 or r.net == w.sw_net or r.net not in w.m.nets:
        raise ValueError("invalid return request")
    m = w.m
    l = [a.name for a in m.layers].index(r.layer)
    density = image_density(w, r.layer)
    return _shape(
        m,
        r,
        (density >= fraction * density.max()) & (m.lab[l] < 0) & m.cells_in(r.allowed),
    )


METRICS = ("R_ohm", "L_H", "edge_R_ohm", "switch_F", "transfer_F")


def frontier(trials):
    """Conservative shortlist from aligned replays on the same drives.

    trials[name] is a sequence of measure() records, one per mesh or
    window in identical order for each trial. Supply only host-legal
    candidates. A dominance claim requires all five deltas to clear
    their own observed spreads, allowing exact equality. No physical
    rating, uncertainty guarantee or automatic promotion is implied.
    """
    names = list(trials)
    if not names:
        raise ValueError("empty trials")
    contract = tuple(r["contract"] for r in trials[names[0]])
    if len(set(contract)) < 2 or any(
        tuple(r["contract"] for r in trials[n]) != contract for n in names
    ):
        raise ValueError("unmatched or repeated measurement contract")
    rows = np.array(
        [[[row[k] for k in METRICS] for row in trials[name]] for name in names], float
    )
    if (
        rows.ndim != 3
        or rows.shape[1] < 2
        or not np.isfinite(rows).all()
        or rows.min() < 0
    ):
        raise ValueError("need aligned nonnegative replays")
    survivors = []
    for i, name in enumerate(names):
        delta = rows[i] - rows
        lower = delta.min(axis=1)
        spread = np.ptp(delta, axis=1)
        better = lower > spread
        equal = (lower == 0) & (spread == 0)
        if not np.any(np.all(better | equal, axis=1) & np.any(better, axis=1)):
            survivors.append(name)
    return survivors


def port_rl(mesh, patterns, *, frequency_Hz):
    """Ordered copper-only terminal R and L matrices at one frequency.

    Each column is a real unit pattern including explicit return currents.
    Include every relevant layer. Supply a fresh mesh before adding parts.
    Reject lumped shortcuts, which would omit mutual flux. The result
    includes modeled barrels. Do not add a second via-only inductance.
    """
    from haslam.em.solve import potentials_many

    drives = list(patterns)
    if not drives or mesh.lumped or not 0 < frequency_Hz < np.inf:
        raise ValueError("need copper-only mesh, drives and positive frequency")
    for d in drives:
        values = np.asarray(list(d.values()))
        if (
            not d
            or not set(d) <= set(mesh.terminals)
            or np.iscomplexobj(values)
            or not np.isfinite(values).all()
            or not values.any()
        ):
            raise ValueError("invalid terminal pattern")
    rows = potentials_many(
        mesh, drives, frequency_Hz, tol=1e-10, leak=1e-12, light=True, skip_open=True
    )
    if any(v is None or not info["converged"] for v, info in rows):
        raise ArithmeticError("open or unresolved terminal pattern")
    z = np.array(
        [[sum(value * v[k] for k, value in d.items()) for v, _ in rows] for d in drives]
    )
    currents = np.column_stack([info["I"] for v, info in rows])
    op = rows[0][1]["op"]
    net = rows[0][1]["net"]
    flux = op.L_apply(currents) + net.Lc_apply(currents)
    omega = 2 * np.pi * frequency_Hz
    check = currents.conj().T @ (net.R[:, None] * currents + 1j * omega * flux)
    if not np.isfinite(z).all() or not all(
        np.allclose(z, q, rtol=1e-6, atol=1e-10) for q in [check, z.T]
    ):
        raise ArithmeticError("nonreciprocal or inconsistent port power")
    z = (z + z.T) / 2
    for matrix in (z.real, z.imag):
        if np.linalg.eigvalsh(matrix).min() < -1e-10:
            raise ArithmeticError("nonpassive port response")
    return z.real, z.imag / omega
