# SPDX-License-Identifier: GPL-3.0-or-later
"""Unknown contact sharing on a fixed passive network with common excitations."""
from dataclasses import dataclass

import numpy as np
from scipy.optimize import linprog

from .port_moves import _check, solve


@dataclass(frozen=True)
class Family:
    loss: np.ndarray
    sections: dict
    peaks: dict
    amps: np.ndarray | None
    moments: np.ndarray | None = None

    def moment(self, shares):
        """Uncentered A² in original port order, ready for Stage 08 heat."""
        w = np.asarray(shares)
        if (w.shape != (len(self.loss),) or np.iscomplexobj(w) or not np.isfinite(w).all()
                or np.any(w < 0) or abs(w.sum()-1.) > 1e-10):
            raise ValueError("invalid contact allocation")
        if self.moments is not None:
            return _check(np.einsum('i,j,ijab->ab', w, w, self.moments))
        if self.amps is None:
            raise ValueError("request keep_moments for periodic heat")
        z = np.einsum('i,ihp->hp', w, self.amps)
        return _check((z.conj().T @ z).real)


def response(matrix, dc, pulse, external, fixed, sections):
    """Build a quadratic loss and signed RMS operators for contact corners.

    One row of dc, pulse and fixed per allocation. ALL corners share the
    SAME copper ports, passive impedances, frequencies and phase reference.
    Additional sink paths are fixed-current columns, outside the parallel
    source loop. The blend of the inputs must be the physical blended drive.
    sections maps physical keys to (signed port transfer, RMS capacity).
    """
    r = _check(matrix)
    dc, pulse, fixed = map(np.asarray, (dc, pulse, fixed))
    if (dc.ndim != 2 or pulse.ndim != 2 or fixed.ndim != 3
            or not len(dc) or len(dc) != len(pulse) or len(dc) != len(fixed)):
        raise ValueError("missing aligned drives")
    solutions = [solve(r, d, p, external, f) for d, p, f in zip(dc, pulse, fixed)]
    a = np.stack([s.amps for s in solutions])
    # The loop solve is linear at each harmonic. Never mix RMS magnitudes.
    loss = _check(np.einsum("ihp,jhp->ij", a.conj(), a @ r).real)
    if not np.allclose(loss.diagonal(), [s.loss_W for s in solutions], atol=1e-11, rtol=1e-8):
        raise ArithmeticError("corner energy mismatch")
    operators, peaks = {}, {}
    for key, (transfer, capacity) in sections.items():
        t = np.asarray(transfer)
        if (t.shape != (len(r),) or np.iscomplexobj(t) or not np.isfinite(t).all()
                or not 0 < capacity < np.inf):
            raise ValueError("missing signed transfer or capacity")
        y = (a @ t)/capacity
        operators[key] = np.column_stack((y.real, y.imag))
        peaks[key] = float(np.linalg.norm(y, axis=1).max())
    return Family(loss, operators, peaks, a)


def minimax(sections, *, tolerance=1e-7, steps=80):
    """Bracket minimum possible worst RMS utilization over one common split.

    Each physical section maps to a real matrix of normalized, orthogonal
    waveform components, one row per physical allocation corner. Include
    multiple scenarios together only when the same split is compulsory.
    """
    keys = tuple(sections)
    if not keys or not 0 < tolerance < 1 or type(steps) is not int or steps < 1:
        raise ValueError("missing sections or invalid budget")
    data = []
    for k in keys:
        a = np.asarray(sections[k])
        if (a.ndim != 2 or not a.size or np.iscomplexobj(a) or not np.isfinite(a).all()
                or data and len(a) != len(data[0])):
            raise ValueError("unaligned section corners")
        data.append(a.astype(float))
    n = len(data[0])
    x = np.ones(n)/n
    lower, upper = 0., np.inf
    slopes, active = [], []
    witness = []
    for _ in range(steps):
        traces = [x @ a for a in data]
        norms = np.array([np.linalg.norm(v) for v in traces])
        j = int(norms.argmax())
        if not np.isfinite(norms[j]):
            raise ArithmeticError("nonfinite RMS")
        if norms[j] < upper:
            best, upper = x.copy(), float(norms[j])
        if upper-lower <= tolerance:
            break
        # A unit projection of a waveform is a global minorant of its RMS.
        direction = traces[j]/norms[j]
        direction /= max(1., np.linalg.norm(direction))
        slopes.append(data[j] @ direction)
        active.append((keys[j], direction))
        lp = linprog(np.r_[np.zeros(n), 1.], A_ub=np.c_[slopes, -np.ones(len(slopes))],
                     b_ub=np.zeros(len(slopes)), A_eq=[np.r_[np.ones(n), 0.]],
                     b_eq=[1.], method="highs",
                     options={"primal_feasibility_tolerance": 1e-9,
                              "dual_feasibility_tolerance": 1e-9})
        if not lp.success:
            raise ArithmeticError("unresolved share optimization")
        x = np.maximum(0., lp.x[:n])
        x /= x.sum()
        w = np.maximum(0., -lp.ineqlin.marginals)
        w /= max(1., w.sum())
        # Recompute the dual projection. Never reject from the LP objective.
        floor = float(np.min(w @ np.asarray(slopes)))
        if floor > lower:
            lower = floor
            witness = [(k, float(c), v.copy()) for (k, v), c in zip(active, w) if c > 0]
    guard = max(1e-9, 64*np.finfo(float).eps*(len(slopes)+max(a.shape[1] for a in data))
                * max(np.linalg.norm(a, axis=1).max() for a in data))
    if lower > upper+guard:
        raise ArithmeticError("inconsistent share bounds")
    return dict(lower_util=lower, upper_util=upper, shares=best, witness=witness,
                reject=bool(lower > 1+guard), resolved=bool(upper-lower <= tolerance),
                planes=len(slopes), verified=False)


def saving(before, after, *, tolerance_W=1e-10, max_splits=512):
    """Stage 08 simplex enclosure. Caller matches corner identity and loads."""
    from .contact_envelope import minimum
    if before.loss.shape != after.loss.shape:
        raise ValueError("different corner counts")
    return minimum(before.loss-after.loss, tolerance_W=tolerance_W, max_splits=max_splits)


def periodic(rail, ground, maps, sections, case, *, buck, omitted_cell_caps,
             keep_moments=False):
    """All-harmonic loss and via utilization for fixed CCM supply sharing.

    maps[k] maps physical port currents [winding, remote, local...] to
    the common extracted basis by right multiplication. Winding can have a
    zero row for pulse-only comparisons. Circulating source loops must not
    change. The two sheets use the same basis with return polarity built in.
    """
    from .cycle_energy import partition
    rail, ground = _check(rail), _check(ground)
    t = np.asarray(maps)
    if (rail.shape != ground.shape or t.ndim != 3 or not len(t)
            or t.shape[2] != len(rail) or t.shape[1] < 3 or np.iscomplexobj(t)
            or not np.isfinite(t).all() or omitted_cell_caps is None):
        raise ValueError("invalid periodic share basis")
    t = t.astype(float)
    loops = t[:, 2:] - t[:, 1:2]
    if not np.array_equal(loops, np.broadcast_to(loops[0], loops.shape)):
        raise ValueError("sharing changes source loops")
    # With the same loop RLC, state trajectories are affine in the forcing.
    # Polarize quadratic observables, never the independently rotated square
    # roots returned for different corners.
    labels = tuple(sections)
    transfers = np.empty((len(rail), len(labels)))
    for j, key in enumerate(labels):
        v, capacity = sections[key]
        if (np.iscomplexobj(v) or np.shape(v) != (len(rail),)
                or not np.isfinite(v).all() or not 0 < capacity < np.inf):
            raise ValueError("invalid section")
        transfers[:, j] = np.asarray(v)/capacity

    def point(m):
        model = dict(rail='supply', ground='return', buck=buck,
                     sheets={'supply': m @ rail @ m.T, 'return': m @ ground @ m.T},
                     patterns=range(len(m)), omitted_cell_caps=omitted_cell_caps)
        out = partition(model, **case)
        state = np.asarray(out['states_A']) @ m
        loss = sum(out['sheet_W'].values())
        if not np.isclose(np.sum((state @ (rail+ground))*state), loss,
                          rtol=1e-8, atol=1e-10):
            raise ArithmeticError("periodic sheet power")
        values = np.r_[loss, ((state @ transfers)**2).sum(0)]
        if keep_moments:
            return np.r_[values, (state.T @ state).ravel()]
        return values

    n = len(t)
    count = len(labels)+1
    gram = np.empty((count+(rail.size if keep_moments else 0), n, n))
    for i in range(n):
        gram[:, i, i] = point(t[i])
        for j in range(i):
            cross = 2*point((t[i]+t[j])*.5) - .5*(gram[:, i, i]+gram[:, j, j])
            gram[:, i, j] = gram[:, j, i] = cross
    # Factor each section independently. Only inner products within one
    # section are needed for its norm and supporting projections.
    moments = None
    if keep_moments:
        moments = gram[count:].reshape(*rail.shape, n, n).transpose(2, 3, 0, 1)
        gram = gram[:count]
    vals, vec = np.linalg.eigh(gram[1:])
    if (not np.isfinite(gram).all()
            or np.any(vals[:, 0] < -1e-10*np.maximum(1., vals[:, -1]))):
        raise ArithmeticError("inconsistent periodic polarization")
    factors = vec*np.sqrt(np.maximum(vals, 0))[:, None, :]
    return Family(_check(gram[0]), dict(zip(labels, factors)),
                  {k: float(np.linalg.norm(a, axis=1).max()) for k, a in zip(labels, factors)},
                  None, moments)


def split_pairs(sources, sinks, *, reverse=False):
    """Minimal common basis. Sources are remote first, then local bypasses."""
    sources, sinks = tuple(sources), tuple(sinks)
    ids = sources+sinks
    if (len(sources) < 2 or not sinks or len(set(ids)) != len(ids)
            or not all(isinstance(i, str) and i for i in ids)):
        raise ValueError("need distinct physical pad IDs")
    pairs = [(u, sinks[0]) for u in sources] + [(sinks[0], v) for v in sinks[1:]]
    return tuple((v, u) if reverse else (u, v) for u, v in pairs)


def pulse_family(rail, ground, case, *, buck, omitted_cell_caps, keep_moments=False):
    """Pulse-only screen on refill_ports.extract outputs from split_pairs.

    Return uses reverse=True. The physical load split (one common simplex)
    is shared by both nets at DC and every harmonic. The winding path is
    deliberately omitted. The caller verifies remote/local and load pairing.
    """
    m = 1+len(case['capacitance_F'])
    n = len(rail.pairs)
    if (n < m or len(ground.pairs) != n or rail.net == ground.net
            or not 0 < rail.pitch == ground.pitch < np.inf):
        raise ValueError("unmatched supply return")
    sections = {}
    for p, reverse in [(rail, False), (ground, True)]:
        pairs = [(v, u) if reverse else (u, v) for u, v in p.pairs]
        sources = [u for u, _ in pairs[:m]]
        sinks = [pairs[0][1]] + [v for _, v in pairs[m:]]
        if (split_pairs(sources, sinks, reverse=reverse) != p.pairs
                or p.matrix.shape != (n, n) or p.signed.shape != (n, len(p.spans))
                or len(set(p.spans)) != len(p.spans)):
            raise ValueError("invalid supply ordering")
        for key, v, c in zip(p.spans, p.signed.T, p.limits, strict=True):
            sections[p.net, key] = v, c
    maps = np.zeros((n-m+1, m+1, n))
    maps[:, 1:, :m] = np.eye(m)
    for k in range(1, len(maps)):
        maps[k, 1:, m+k-1] = 1.
    return periodic(rail.matrix, ground.matrix, maps, sections, case, buck=buck,
                    omitted_cell_caps=omitted_cell_caps, keep_moments=keep_moments)


def compare(control, trial, cases, *, buck, omitted_cell_caps, tolerance_W=1e-9):
    """Screen matched refills against every fixed load split and named case.

    control and trial map exact pitch to (rail, return) Ports. Cases map
    scenario IDs to the same periodic parameters for both variants. No
    cross-case sharing assumption. This only assesses the two modeled nets.
    """
    if (not cases or len(control) < 2 or control.keys() != trial.keys()
            or not 0 < tolerance_W < np.inf):
        raise ValueError("missing matched refinement")
    reasons, rows = set(), []
    signature, nodes, prior = None, None, {}
    for h in sorted(control, reverse=True):
        pair = control[h], trial[h]
        sizes = []
        for ports in pair:
            if len(ports) != 2 or any(p.pitch != h or p.nodes <= 0 for p in ports):
                raise ValueError("incomplete mesh pair")
            label = tuple((p.net, p.pairs, p.terminals) for p in ports)
            if signature is None:
                signature = label
            if label != signature:
                raise ValueError("changed physical basis")
            if not all(p.exact_pitch for p in ports):
                reasons.add("exact pitch unconfirmed")
            sizes.extend(p.nodes for p in ports)
        if nodes and any(n <= m for n, m in zip(sizes, nodes)):
            reasons.add("unconfirmed mesh refinement")
        nodes = sizes
        for key, case in cases.items():
            a, b = [pulse_family(*p, case, buck=buck, omitted_cell_caps=omitted_cell_caps)
                    for p in pair]
            margin = saving(a, b, tolerance_W=tolerance_W)
            q = a.loss-b.loss
            spread = float(np.max(abs(q-prior[key]))) if key in prior else None
            prior[key] = q
            if margin.lower_W <= tolerance_W:
                reasons.add("shared loss gain unresolved or reversed")
            elif spread is not None and margin.lower_W <= spread:
                reasons.add("gain within observed mesh drift")
            limit = minimax(b.sections) if b.sections else None
            if limit and limit["reject"]:
                reasons.add("all splits overload")
            elif any(v > 1. for v in b.peaks.values()):
                reasons.add("some splits overload")
            rows.append(dict(case=key, pitch_mm=h, lower_W=margin.lower_W,
                             witness_W=margin.witness_W, shares=margin.shares,
                             corner_W=q.diagonal().tolist(), spread_W=spread,
                             peak_before=max(a.peaks.values(), default=None),
                             peak_after=max(b.peaks.values(), default=None),
                             floor=None if not limit else limit["lower_util"],
                             feasible_upper=None if not limit else limit["upper_util"]))
    return dict(verified=False, reasons=sorted(reasons), rows=rows)


def rank(families, incumbent, *, tolerance_W=1e-9):
    """Order fixed-metal alternatives by guaranteed gain over matched cases.

    families[pose][scenario] is a Family with the same ordered allocation
    corners for every pose. Preserve the incumbent and all stress flags.
    A corner overload is conditional unless a common minimax bound rejects.
    """
    reference = families[incumbent]
    if not reference:
        raise ValueError("missing operating cases")
    rows = {}
    for k, group in families.items():
        if group.keys() != reference.keys():
            raise ValueError("incomplete cases")
        gains, risks = {}, {}
        for name, item in group.items():
            gains[name] = saving(reference[name], item, tolerance_W=tolerance_W)
            if any(v > 1. for v in item.peaks.values()):
                risks[name] = minimax(item.sections)
        worst = min(gains, key=lambda name: gains[name].lower_W)
        status = ('forced' if any(x['reject'] for x in risks.values())
                  else 'conditional' if risks else 'none observed')
        rows[k] = dict(gain_W=gains[worst].lower_W, witness=gains[worst], case=worst,
                       overload=status, risks=risks, verified=False)
    for k, row in rows.items():
        if k == incumbent:
            purpose = 'incumbent'
        elif row['overload'] != 'none observed':
            purpose = 'unresolved stress'
        elif row['gain_W'] > tolerance_W:
            purpose = 'loss candidate'
        elif rows[incumbent]['overload'] != 'none observed':
            purpose = 'stress tradeoff'
        else:
            purpose = 'no resolved gain'
        row['purpose'] = purpose

    def key(k):
        row = rows[k]
        return (('none observed', 'conditional', 'forced').index(row['overload']),
                -row['gain_W'] if abs(row['gain_W']) > tolerance_W else 0., k != incumbent)

    return {k: rows[k] for k in sorted(rows, key=key)}


def bridge_trial(ports, certificate, proposal, depths, *, same_refill):
    """Predict a Stage 07 drill proposal on fixed ideal land geometry.

    certificate is host_cuts.screen on unit drives matching ports.pairs,
    with the same ordered ref.pin polarities. Caller verifies UUID matching,
    board fingerprint, stack, fabrication constraints and edit permissions.
    Only singleton bridges qualify. Every span on an edited via must qualify.
    Recompute source sharing from the returned operator before ranking.
    """
    from dataclasses import replace
    from haslam import materials
    from haslam.route.critical_physics import via_current

    drills = proposal['drills']
    groups = certificate.get('spans', ())
    if (not same_refill or not drills or not groups or ports.net != certificate['net']
            or len(set(ports.spans)) != len(ports.spans)
            or not set(drills) <= {key[0] for key in ports.spans}):
        raise ValueError("unmatched bridge proposal")
    forced = {}
    for group, row in zip(groups, certificate['transfer_A'], strict=True):
        if len(group) == 1:
            key = tuple(group[0])
            if key in forced:
                raise ValueError("duplicate bridge")
            forced[key] = np.asarray(row)
    r = ports.matrix.copy()
    limits = np.array(ports.limits, dtype=float)
    for j, (uid, top, bottom) in enumerate(ports.spans):
        if uid not in drills:
            continue
        key = uid, top, bottom
        a = ports.signed[:, j]
        if (key not in forced or forced[key].shape != a.shape
                or not np.allclose(forced[key], a, rtol=1e-7, atol=1e-8)):
            raise ValueError("nonbridge or unmatched signed transfer")
        old, new = certificate['original_mm'][uid], drills[uid]
        length = depths[bottom]-depths[top]
        rise = certificate['rise_K']
        if (not 0 < old < new < np.inf or not 0 < length < np.inf or not 0 < rise < np.inf
                or not np.isclose(limits[j], via_current(old, dT=rise), atol=1e-12, rtol=1e-10)):
            raise ValueError("invalid or stale barrel geometry")
        # Current through a bridge is fixed by KCL for each unit excitation.
        # Its resistance cannot redistribute those unit currents elsewhere.
        delta = materials.RHO_CU_OHM_MM*length*(
            1/materials.barrel_area_mm2(new)-1/materials.barrel_area_mm2(old))
        r += delta*np.outer(a, a)
        limits[j] = via_current(new, dT=rise)
    return replace(ports, matrix=_check(r), limits=limits, extraction='bridge_prediction')


def bridge_band(ports, certificate, depths, cases, uid, max_drill, *,
                same_refill, fixed_passive_network):
    """One physical span, unchanged lands, fixed excitation and passive RLC.

    For every harmonic the external one-port seen by the resistor has
    nonnegative real impedance. Reducing r cannot decrease |Vth/(Zth+r)|.
    An imposed current is unchanged. The old RMS therefore lower bounds
    the new one for every fixed split. Use the largest capacity to screen
    the entire interval. No inference for simultaneous impedance changes.
    """
    if not fixed_passive_network or not cases:
        raise ValueError("fixed passive cases required")
    hits = [i for i, k in enumerate(ports.spans) if k[0] == uid]
    if len(hits) != 1:
        raise ValueError("requires exactly one edited span")
    j = hits[0]
    maximum = bridge_trial(ports, certificate, {'drills': {uid: max_drill}}, depths,
                           same_refill=same_refill)
    key = ports.net, ports.spans[j]
    ratio = ports.limits[j]/maximum.limits[j]
    checks = {}
    for name, family in cases.items():
        if key not in family.sections:
            raise ValueError("missing physical section")
        scaled = np.asarray(family.sections[key])*ratio
        best = minimax({key: scaled})
        peaks = np.linalg.norm(scaled, axis=1)
        checks[name] = dict(lower_util=best['lower_util'], worst_corner=int(peaks.argmax()),
                            worst_floor=float(max(peaks)), no_split=best['reject'])
    return dict(section=key, cases=checks,
                cannot_cover_all=any(c['worst_floor'] > 1+1e-9 for c in checks.values()),
                cannot_cover_any=any(c['no_split'] for c in checks.values()), verified=False)


def price_tiers(offers, evaluate):
    """Replay every tie at each cost until a complete within-model result.

    Pass a finite mapping of candidate IDs to nonnegative costs. The caller
    provides explicit legal alternatives, including supersets when desired.
    evaluate(key) rebuilds on independent geometry and returns a mapping
    from required case IDs to contact_point or equivalent host verdicts.
    Include every grid and scenario. Unknown never qualifies. Retain
    competing passing candidates for the normal downstream comparison.
    """
    if not offers or any(not 0 <= c < np.inf for c in offers.values()):
        raise ValueError("invalid offer costs")
    results, keep = {}, []
    labels = None
    for key in sorted(offers, key=offers.get):
        if keep and offers[key] > offers[keep[0]]:
            break
        checks = evaluate(key)
        if not checks or (labels is not None and checks.keys() != labels):
            raise ValueError("missing or changed checks")
        labels = set(checks)
        results[key] = checks
        if all(c.get('state') == 'within_model' and c.get('failures') == [] for c in checks.values()):
            keep.append(key)
    return dict(tried=results, shortlist=keep, verified=False)
