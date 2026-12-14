# SPDX-License-Identifier: GPL-3.0-or-later
"""Bound periodic redistribution when local resistances change on fixed metal."""
from dataclasses import dataclass

import numpy as np
from scipy.linalg import eigvalsh

from . import cycle_energy, cycle_supply


def _array(value):
    a = np.asarray(value)
    if a.dtype.kind not in "iuf" or not np.isfinite(a).all():
        raise ValueError("finite real values required")
    return a.astype(float, copy=False)


@dataclass(frozen=True)
class Field:
    """Signed energy rows in sqrt(ohm), with new/reference resistance ratios."""
    owner: str
    factors: object
    ratios: object


@dataclass(frozen=True)
class Projection:
    reference: np.ndarray
    lower: np.ndarray
    upper: np.ndarray
    centers: dict
    guard_ohm: float


def project(reference, fields):
    """Condense one fixed passive network. Every energy sample occurs once."""
    reference = _array(reference)
    n = len(reference)
    reference = cycle_supply.passive(reference, n)
    gram = np.zeros_like(reference)
    upper = gram.copy()
    dual = gram.copy()
    pieces = {}
    for field in fields:
        f = _array(field.factors)
        if (not isinstance(field.owner, str) or not field.owner.strip() or f.ndim != 3
                or not f.size or f.shape[2] != n):
            raise ValueError("invalid signed field")
        ratio = np.broadcast_to(_array(field.ratios), (len(f),))
        if np.any(ratio <= 0):
            raise ValueError("positive resistance ratios required")
        x = f.reshape(-1, n)
        root = np.sqrt(np.repeat(ratio, f.shape[1]))[:, None]
        y = x*root
        z = x/root
        a, b, c = x.T @ x, y.T @ y, z.T @ z
        gram += a
        upper += b
        dual += c
        key = field.owner
        if key not in pieces:
            pieces[key] = np.zeros((3, n, n))
        pieces[key] += np.stack([a, b, c])
    if not pieces or not np.allclose(gram, reference, rtol=1e-7, atol=1e-12):
        raise ValueError("incomplete or mismatched reference heat")
    # Fixed currents give a feasible primal field. The best combination
    # of reference potentials maximizes the complementary energy.
    w = np.linalg.pinv(dual, hermitian=True, rcond=1e-12) @ gram
    lower = gram @ w + w.T @ gram - w.T @ dual @ w
    lower = (lower+lower.T)/2
    centers = {}
    for key, (a, b, c) in pieces.items():
        centers[key] = (b + a @ w + w.T @ a + w.T @ c @ w)/4
    # Allow for roundoff between terminal work and integrated local
    # losses. This safety margin does not certify floating-point error.
    guard = max(4*np.linalg.norm(reference-gram), 1e-9*np.linalg.norm(gram))
    return Projection(reference, lower, upper, centers, float(guard))


def _norm(matrix, moment):
    return float(np.sqrt(max(0., np.sum(matrix*moment))))


def _interval(value, radius):
    if not np.isfinite([value, radius]).all():
        raise ArithmeticError("nonfinite enclosure")
    return [max(0., value-radius), value+radius]


def enclose(table, changes, *, harmonics=None, **case):
    """Enclose fixed-drive branch RMS and local watts under redistribution.

    Unlisted sheets stay fixed. Reference section transfers become stale.
    This function supplies no clearance and no temperature bound.
    """
    sheets = table["sheets"]
    n = len(table["patterns"])
    if not changes or not changes.keys() <= sheets.keys():
        raise ValueError("unknown or missing sheet")
    low, mid = {}, {}
    gap = np.zeros((n, n))
    guards = {}
    for net, base in sheets.items():
        base = cycle_supply.passive(base, n)
        if net not in changes:
            low[net] = mid[net] = base
            continue
        item = changes[net]
        if not np.array_equal(item.reference, base):
            raise ValueError("stale reference sheet")
        low[net] = cycle_supply.passive(item.lower, n)
        mid[net] = (item.lower+item.upper)/2
        guards[net] = item.guard_ohm
        gap += (item.upper-item.lower)/2 + item.guard_ohm*np.eye(n)
    point = cycle_energy.partition(table | dict(sheets=mid, sections=[]), **case)
    d = np.eye(n)[:, 2:] - np.eye(n)[:, 1:2]
    damping = d.T @ (sum(low.values()) + _array(case["resistance_ohm"])) @ d
    damping -= sum(guards.values())*(d.T @ d)
    if np.linalg.eigvalsh(damping)[0] <= 0:
        raise ValueError("unresolved minimum damping")
    # Remove roundoff on null drives before taking square roots.
    def positive(a):
        e, v = np.linalg.eigh((a+a.T)/2)
        if e[0] < -1e-10*np.linalg.norm(sum(mid.values())):
            raise ArithmeticError("inconsistent energy bounds")
        return (v*np.maximum(e, 0.)) @ v.T

    def gain(a):
        return float(np.sqrt(max(0., eigvalsh(d.T @ a @ d, damping)[-1])))

    gap = positive(gap)
    # The skew (reactive) term does no cycle work. Mean currents are
    # fixed, so only the AC moment drives the terminal error.
    error = gain(gap)*_norm(gap, point["ac_A2"])
    inverse = d @ np.linalg.solve(damping, d.T)
    moment = np.asarray(point["total_A2"])
    rms = []
    for i in range(n):
        dc = abs(point["mean_A"][i])
        radius = error*float(np.sqrt(max(inverse[i, i], 0.)))
        ac = float(np.sqrt(max(0., point["ac_A2"][i][i])))
        rms.append([float(np.hypot(dc, x)) for x in _interval(ac, radius)])
    if harmonics is not None:
        if type(harmonics) is not int or not 1 <= harmonics <= 4096:
            raise ValueError("invalid harmonic count")
        _tighten(table | dict(sheets=mid), case, harmonics, point, gap, inverse, gain, rms)
    groups = {}
    for net, item in changes.items():
        width = positive(item.upper-item.lower) + 2*item.guard_ohm*np.eye(n)
        # For a given terminal current, true dissipative fields lie on
        # the sphere with primal and dual fields as diameter.
        radius = (_norm(width, moment) + gain(width)*error)/2
        groups[net] = {}
        for key, center in item.centers.items():
            bounds = _interval(_norm(center, moment), radius+gain(center)*error)
            groups[net][key] = [v*v for v in bounds]
    losses = {}
    for net in sheets:
        lo = max(0., _norm(low[net], moment)-gain(low[net])*error)
        upper = changes[net].upper if net in changes else mid[net]
        hi = _norm(upper, moment)+gain(upper)*error
        pad = guards.get(net, 0.)*(_norm(np.eye(n), moment)+gain(np.eye(n))*error)**2
        losses[net] = [max(0., lo*lo-pad), hi*hi+pad]
    return dict(verified=False, harmonics=harmonics, rms_A=rms, sheet_W=losses, owner_W=groups,
                numerical_guard_ohm=guards,
                omitted_cell_caps=table.get("omitted_cell_caps"),
                scope="fixed CCM drive, prescribed resistance field, no section reuse")


def project_box(reference, fields, upper_ratios):
    """Enclose all independent resistance changes inside per-sample ranges.

    fields hold the lower ratios. Upper ratios follow the identical order.
    Monotonicity gives terminal bounds. No unique local heat center is
    available for this family, so suppress per-owner results.
    """
    fields = tuple(fields)
    top = []
    for f, hi in zip(fields, upper_ratios, strict=True):
        if np.any(_array(hi) < _array(f.ratios)):
            raise ValueError("reversed resistance range")
        top.append(Field(f.owner, f.factors, hi))
    lower = project(reference, fields)
    upper = project(reference, top)
    return Projection(lower.reference, lower.lower, upper.upper, {},
                      max(lower.guard_ohm, upper.guard_ohm))


def _tighten(model, case, count, point, gap, inverse, gain, rms):
    """Use one common real resistance perturbation across retained harmonics."""
    s = cycle_supply._solve(model, count=count, **case)
    vals, axes = np.linalg.eigh(gap)
    root = axes*np.sqrt(np.maximum(vals, 0.))
    # In gap-scaled coordinates the unknown perturbation is a symmetric
    # contraction. h maps its residual voltage to physical branch error.
    h = s.d @ np.linalg.solve(s.loop @ s.d, s.d.T @ root)
    feedback = root.T @ h
    q = np.linalg.norm(feedback, ord=2, axis=(1, 2))
    if not np.all(q < 1):
        raise ArithmeticError("insufficient minimum damping for harmonic refinement")
    x = s.current
    y = x @ root
    # z = C(y-feedback @ z), with ||C|| <= 1, implies a complex
    # ellipsoid. Its image on each scalar current is a disk. This
    # captures the offset between the two sides of a resonance.
    adjoint = feedback.conj().transpose(0, 2, 1)
    shape = np.eye(len(gap))-adjoint @ feedback
    offset = -np.linalg.solve(shape, adjoint @ y[:, :, None])
    size = (np.linalg.norm(y, axis=1)**2
            + (offset.conj().transpose(0, 2, 1) @ shape @ offset)[:, 0, 0].real)
    support = (h @ np.linalg.solve(shape, h.conj().transpose(0, 2, 1))).diagonal(axis1=1, axis2=2).real
    disk = np.sqrt(np.maximum(0., size[:, None]*support))
    center_abs = np.abs(x-(h @ offset)[:, :, 0])
    dc2 = np.square(point["mean_A"])
    floor = dc2 + (np.maximum(0., center_abs-disk)**2).sum(0)
    ceiling = dc2 + ((center_abs+disk)**2).sum(0)
    radius = np.linalg.norm(h, axis=2)*(np.linalg.norm(y, axis=1)/(1-q))[:, None]
    # First variation of mean square current. Sum before taking the
    # nuclear norm so phase and cross-frequency cancellations survive.
    variation = np.einsum("ki,kij,kl->ijl", x.conj(), h, y, optimize=True).real
    linear = np.abs(np.linalg.eigvalsh(variation+variation.transpose(0, 2, 1))).sum(1)
    remainder = (2*abs(x)*radius*q[:, None]+radius**2).sum(0)
    tail = np.asarray(point["total_A2"])-s.known
    if np.linalg.eigvalsh(tail)[0] < -1e-8*np.linalg.norm(s.known):
        raise ArithmeticError("invalid tail moment")
    uncertainty = np.sqrt(np.maximum(0., inverse.diagonal()))*gain(gap)*_norm(gap, tail)
    tail_size = np.sqrt(np.maximum(0., tail.diagonal()))
    for i, bounds in enumerate(rms):
        center = point["total_A2"][i][i]
        # The squared correction is nonnegative. Only the mixed term
        # can lower the mean square below its first order approximation.
        mixed = remainder[i]-np.sum(radius[:, i]**2)
        lo = center-linear[i]-mixed-2*tail_size[i]*uncertainty[i]
        hi = center+linear[i]+remainder[i]+(2*tail_size[i]+uncertainty[i])*uncertainty[i]
        lo = max(lo, floor[i]+max(0., tail_size[i]-uncertainty[i])**2)
        hi = min(hi, ceiling[i]+(tail_size[i]+uncertainty[i])**2)
        low = max(bounds[0], float(np.sqrt(max(0., lo))))
        high = min(bounds[1], float(np.sqrt(max(0., hi))))
        if not np.isfinite([lo, hi]).all() or low > high+1e-10:
            raise ArithmeticError("inconsistent RMS enclosure")
        bounds[:] = [low, max(low, high)]
