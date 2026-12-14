# SPDX-License-Identifier: GPL-3.0-or-later
"""Conditional chopped-port AC voltage under finite commutation in CCM."""
import numpy as np
from scipy.linalg import expm

from .cycle_energy import _system
from .cycle_supply import passive


def vertical_H(model, vias, depths_mm, *, plating_mm):
    """Frozen signed DC basis, both nets together. Excludes planar and package L."""
    from haslam.physics.barrel import partial_matrix

    n = len(model["patterns"])
    if (len(depths_mm) < 2 or len(set(depths_mm.values())) != len(depths_mm)
            or not np.isfinite(list(depths_mm.values())).all()):
        raise ValueError("invalid stack depths")
    lookup, spans = {}, {}
    for v in vias:
        if v.uuid in lookup or not v.uuid:
            raise ValueError("ambiguous via")
        lookup[v.uuid] = v
        if v.net in (model["rail"], model["ground"]):
            if v.type != "through":
                raise ValueError("only through vias supported")
            spans[v.uuid] = []
    geometry, response, seen = [], [], set()
    for s in model["sections"]:
        v = lookup.get(s.get("via_uuid"))
        if v is None or v.net != s["net"] or v.net not in (model["rail"], model["ground"]):
            raise ValueError("unmatched signed via")
        z, end = depths_mm[s["start"]], depths_mm[s["end"]]
        key = v.x, v.y, z, end
        if key in seen or not (end > z and v.drill > 0 and plating_mm > 0):
            raise ValueError("invalid downward section")
        seen.add(key)
        spans[v.uuid].append((z, end))
        geometry.append((v.x, v.y, z, end-z, (v.drill+plating_mm)/2))
        response.append(s["response"])
    for parts in spans.values():
        cursor = min(depths_mm.values())
        for start, end in sorted(parts):
            if cursor != start:
                raise ValueError("incomplete or overlapping via sections")
            cursor = end
        if cursor != max(depths_mm.values()):
            raise ValueError("incomplete via")
    if not geometry:
        return np.zeros((n, n))
    if (len(geometry) > 512 or not np.isfinite(geometry).all()
            or np.shape(response) != (len(geometry), n) or np.iscomplexobj(response)):
        raise ValueError("unsupported section basis")
    x = np.asarray(response, float)
    return passive(x.T @ partial_matrix(tuple(geometry)) @ x * 1e-9, n)


def _pieces(k, amp, delta, w):
    # Exact causal box average of both AC ramps. Each polynomial is in
    # local time 0..1, with the duty and both means preserved.
    for on, width in ((1, k), (0, 1-k)):
        change = delta if on else -delta
        start = amp-change/2
        slope = np.array([1, on])*change/width
        prior = -np.array([1, 1-on])*change/(1-width)
        u = np.array([start-amp, on*start-k*amp])
        jump = np.array([0., (2*on-1)*start])
        yield w, np.column_stack([u-jump-prior*w/2, jump+prior*w, (slope-prior)*w/2])
        yield width-w, np.column_stack([u+slope*w/2, slope*(width-w), np.zeros(2)])


def _range(t, v, y, metric, tol, budget):
    # Third derivative has no polynomial drive. Its energy norm contracts
    # under the homogeneous passive dynamics. Bound quadratic interpolation
    # error using max |x(x-.5)(x-1)| / 3! on the unit interval.
    third = (np.linalg.matrix_power(t, 3) @ y)[:-3]
    bound = (np.linalg.norm(metric.T @ third)
             * np.linalg.norm(np.linalg.solve(metric, v[:-3])) / (72*np.sqrt(3)))
    count = 1
    while bound/count**3 > tol and count < budget:
        count *= 2
    if count > budget or bound/count**3 > tol:
        raise ArithmeticError("voltage interpolation budget exhausted")
    step = expm(t/(2*count))
    rows = y[None, :]
    while len(rows) <= count:
        rows = np.vstack([rows, rows @ step.T])
        step = step @ step
    samples = np.r_[rows @ v, v @ expm(t) @ y]
    left, mid, right = samples[:-1:2], samples[1::2], samples[2::2]
    # Quadratic coordinates -1, 0, +1. Include all interior stationary points.
    a, b = (left+right)/2-mid, (right-left)/2
    vertex = np.divide(-b, 2*a, out=np.zeros_like(b), where=abs(b) < abs(2*a))
    extrema = np.r_[samples, mid+vertex*(b+a*vertex)]
    return extrema.min(), extrema.max(), bound/count**3, count


def ripple(model, *, edge_s, tolerance_V=1e-4, budget=4096, **case):
    """Enclose AC drive-point Vpp for one explicit finite-edge case.

    tolerance_V targets the width of the Vpp interval, excluding floating
    point error. budget caps quadratic panels per phase. No DC voltage.
    """
    k, caps, _, _, r, l, _, d, h, a, g = _system(model, **case)
    f, amp = case["frequency_Hz"], case["winding_A"]
    w = edge_s*f
    if (not 0 < w < min(k, 1-k) or not 0 < tolerance_V < np.inf
            or type(budget) is not int or not 1 <= budget <= 65536):
        raise ValueError("need separated positive edges and valid accuracy")
    delta = case["ripple_pp_A"]*(1 if model["buck"] else -1)
    n = len(a)
    metric = np.linalg.cholesky(np.block([
        [d.T @ l @ d, np.zeros((len(caps), len(caps)))],
        [np.zeros((len(caps), len(caps))), np.diag(1/caps)/f**2]]))
    orbit = np.eye(n+1)
    phases = []
    for width, poly in _pieces(k, amp, delta, w):
        t = np.zeros((n+3, n+3))
        t[:n] = width*np.column_stack([a, g @ poly])
        t[-2, -3], t[-1, -2] = 1., 2.
        p = expm(t)[:n+1, :n+1]
        orbit = p @ orbit
        x = np.column_stack([d, np.zeros_like(d), h @ poly])
        voltage = r @ x + f/width * (l @ x @ t)
        residual = d.T @ voltage
        residual[:, n//2:n] += np.diag(1/caps)/f
        if np.max(abs(residual)) > 1e-8*max(1., np.max(abs(voltage))):
            raise ArithmeticError("voltage KVL residual")
        phases.append((t, voltage[1], p))
    m = np.eye(n)-orbit[:n, :n]
    if np.linalg.cond(m) > 1e11:
        raise ArithmeticError("ill-conditioned periodic orbit")
    initial = np.r_[np.linalg.solve(m, orbit[:n, -1]), 1.]
    state, ranges = initial, []
    for t, v, p in phases:
        ranges.append(_range(t, v, np.r_[state, 0., 0.], metric, tolerance_V/4, budget))
        state = p @ state
    if not np.isfinite(ranges).all() or not np.linalg.norm(state-initial) <= 1e-7*amp:
        raise ArithmeticError("invalid voltage trajectory")
    low, high, err, counts = np.array(ranges).T
    return dict(verified=False, panels=int(sum(counts)),
                vpp_V=[float(max(0., max(high-err)-min(low+err))),
                       float(max(high+err)-min(low-err))])


def probe(model, *, additional_H, edge_s, tolerance_V=1e-4, harmonics=12, **case):
    """Seek interior Vpp witnesses as external series L increases.

    Point intervals only. No claim to bound an unsampled resonance.
    """
    from scipy.optimize import minimize_scalar

    if not 0 < additional_H < np.inf or type(harmonics) is not int or not 1 <= harmonics <= 128:
        raise ValueError("invalid source probe")
    _, caps, _, _, r, l, _, d, *_ = _system(model, **case)
    # D' Z D gets a rank-one update jw*added_L*11'. In the scalar
    # denominator 1/(1' inv(D' Z D) 1) + jw*added_L, cancel reactance
    # and also try one resistive linewidth either side of cancellation.
    points = set(np.r_[0., np.geomspace(.001, 1., 7)])
    for j in range(1, harmonics+1):
        w = 2*np.pi*j*case["frequency_Hz"]
        z = d.T @ (r+1j*w*l) @ d - 1j*np.diag(1/caps)/w
        series = 1/np.linalg.solve(z, np.ones(len(caps))).sum()
        center = -series.imag/(w*additional_H)
        if 0 < center < 1:
            width = series.real/(w*additional_H)
            points.update([center, max(0., center-width), min(1., center+width)])
    evaluations = {}

    def evaluate(t):
        if t not in evaluations:
            trial = l.copy()
            trial[1, 1] += additional_H*t
            point = ripple(model, edge_s=edge_s, tolerance_V=tolerance_V,
                           **(case | dict(inductance_H=trial)))
            evaluations[t] = point["vpp_V"]
        return -sum(evaluations[t])/2

    ordered = sorted(points)
    best = min(range(len(ordered)), key=lambda i: evaluate(ordered[i]))
    interval = ordered[max(0, best-1)], ordered[min(len(ordered)-1, best+1)]
    search = minimize_scalar(evaluate, bounds=interval, method="bounded",
                             options={"xatol": 1e-6, "maxiter": 40})
    witness = max(evaluations, key=lambda t: evaluations[t][0])
    return dict(verified=False, continuous_bound=False, refined=bool(search.success),
                witness_added_H=float(witness*additional_H), witness_V=evaluations[witness],
                samples=[dict(added_H=float(t*additional_H), vpp_V=v)
                         for t, v in sorted(evaluations.items())])


def compare(control, candidate, *, control_H, candidate_H, additional_H,
            edge_s, tolerance_V=1e-4, **case):
    """Compare identical external scenarios, retaining both interior witnesses.

    Supply full base inductances separately. Assert corresponding pattern order
    before calling, since layout-specific terminal identifiers can differ.
    """
    if (control["buck"] != candidate["buck"]
            or len(control["patterns"]) != len(candidate["patterns"])
            or control.get("pulse_only", False) != candidate.get("pulse_only", False)):
        raise ValueError("incompatible drive basis")
    settings = dict(edge_s=edge_s, tolerance_V=tolerance_V, **case)
    rows = []
    for table, matrix in ((control, control_H), (candidate, candidate_H)):
        report = probe(table, inductance_H=matrix, additional_H=additional_H, **settings)
        rows.append({p["added_H"]: p["vpp_V"] for p in report["samples"]})
    pairs = []
    for x in sorted(rows[0].keys() | rows[1].keys()):
        for cache, model, base in zip(rows, (control, candidate), (control_H, candidate_H)):
            if x not in cache:
                trial = np.array(base, float, copy=True)
                trial[1, 1] += x
                cache[x] = ripple(model, inductance_H=trial, **settings)["vpp_V"]
        a, b = rows[0][x], rows[1][x]
        pairs.append(dict(added_H=x, control_V=a, candidate_V=b,
                          delta_V=[b[0]-a[1], b[1]-a[0]]))
    return dict(verified=False, continuous_bound=False, samples=pairs,
                reversal=any(p["delta_V"][0] > 0 for p in pairs)
                and any(p["delta_V"][1] < 0 for p in pairs),
                worst_delta=max(pairs, key=lambda p: p["delta_V"][0]))
