# SPDX-License-Identifier: GPL-3.0-or-later
"""Opt-in two-rail proposal and refill audit. No change to routing defaults."""
import numpy as np
from scipy.optimize import minimize


def _physical(block):
    if any(k is None for k in block):
        raise ValueError("missing measurements")
    a = np.asarray(block, float)
    if not np.isfinite(a).all() or (a < 0).any():
        raise ValueError("invalid measurements")
    return a


def audit(before, after, *, path_limit_K, board_limit_K, floor_mW=1e-6,
          contact_rms=None):
    """Compare fixed-order pairs as in copper_pair.review, after geometry checks.

    Keys are (pitch_mm, state). Values are (two loss/drop/rise triples in
    mW/mV/K, coupled rise K). Require identical contacts, loads and material
    data as a caller precondition. Optional contact_rms is a before/after
    pair of maps with the same sample keys, each mapping every physical
    pad ID to its RMS interface density in A/mm². Check one material and
    contact scenario per call. Missing evidence cannot establish capacity.
    """
    if (not before or before.keys() != after.keys()
            or not np.isfinite([path_limit_K, board_limit_K, floor_mW]).all()
            or min(path_limit_K, board_limit_K) <= 0 or floor_mW < 0):
        raise ValueError("unmatched rows or invalid limits")
    pitches = sorted({p for p, _ in before})
    states = list(dict.fromkeys(s for _, s in before))
    if (len(pitches) < 2 or not all(0 < p < np.inf for p in pitches)
            or len(before) != len(states) * len(pitches)):
        raise ValueError("need complete matched grids")

    def collect(rows):
        pair, heat = zip(*(rows[p, s] for p in pitches for s in states))
        a, h = _physical(pair), _physical(heat)
        if a.shape != (len(rows), 2, 3) or h.shape != (len(rows),):
            raise ValueError("expected two rails and one coupled rise")
        if np.any(h <= 0) or np.any(a[:, :, 0].sum(1) <= 0):
            raise ValueError("undriven state")
        return a.reshape(len(pitches), len(states), 2, 3), h.reshape(len(pitches), -1)

    a, t = collect(before)
    b, u = collect(after)
    d = b - a
    gain = a[..., 0].sum(2).max(1) - b[..., 0].sum(2).max(1)
    reasons = []
    for condition, reason in (
        (np.any(b[..., 2] > path_limit_K), "path limit"),
        (np.any(u > board_limit_K), "board limit"),
        (np.any(d[..., 0] > 0), "individual loss"),
        (np.any(d[..., 1] > 0), "individual drop"),
        (np.any(d[..., 2] > 0), "individual path rise"),
        (np.any(u > t), "state hotter"),
        (gain.min() <= max(floor_mW, np.ptp(gain)), "unresolved gain"),
    ):
        if condition:
            reasons.append(reason)
    contacts = None
    if contact_rms is not None:
        old, new = contact_rms
        if old.keys() != before.keys() or new.keys() != before.keys():
            raise ValueError("unmatched contact samples")
        labels = tuple(next(iter(old.values())))
        if not labels or not all(labels):
            raise ValueError("missing contact identities")
        contacts = []
        worse = False
        for key in before:
            if old[key].keys() != new[key].keys() or set(old[key]) != set(labels):
                raise ValueError("changed contact identities")
            x, y = (_physical([sample[key][pad] for pad in labels])
                    for sample in (old, new))
            if x.shape != (len(labels),) or y.shape != x.shape or min(x.max(), y.max()) <= 0:
                raise ValueError("invalid RMS sample")
            worse |= bool(np.any(y > x))
            contacts.append(dict(pitch=key[0], state=key[1],
                                 delta_A_mm2=dict(zip(labels, (y - x).tolist()))))
        if worse:
            reasons.append("individual contact RMS")
    return dict(reasons=reasons, contact_changes=contacts,
                gain_mW=gain.tolist(), pitches=pitches, states=states,
                delta=d.tolist(), heat_delta_K=(u - t).tolist())


def balanced(corridor, *, protect_ports=False, state_drop=False):
    """Minimize the worst relative change over driven rails and states.

    Requires a corridor with the Stage 08 rail solve interface. Keep a
    feasible equal-split fallback. Initial geometry is a reserved rectangle,
    not a license to remove existing neighboring pours.
    """
    c = corridor
    mid = np.full(len(c.x), c.total / 2)

    if state_drop and protect_ports:
        raise ValueError("choose one drop objective")

    def solve(w):
        a, da = c.rails[0].solve(w)
        b, db = c.rails[1].solve(c.total - w)
        if protect_ports or state_drop:
            v, dv = c.drops(w)
            return np.r_[a, b, v], np.vstack([da, -db, dv])
        return np.r_[a, b], np.vstack([da, -db])

    ref, _ = solve(mid)
    if state_drop:
        # Each active port competes against the original worst drop for
        # its own rail and state. No pooling across independent supplies.
        counts = [int(np.count_nonzero(row > 0) * np.count_nonzero(row < 0))
                  for rail in c.rails for row in rail.loads]
        start = len(counts)
        if start + sum(counts) != len(ref):
            raise ValueError("inconsistent port order")
        for count in counts:
            if count:
                group = ref[start:start + count]
                group[:] = group.max()
                start += count
    if not np.isfinite(ref).all() or np.any(ref < 0) or not np.any(ref > 0):
        raise ValueError("invalid reference")
    active = ref > 0
    scale = ref[active]
    cache = {}

    def con(z):
        key = z.tobytes()
        if key not in cache:
            w = z[:-1]
            p, g = solve(w)
            diff = np.diff(w)
            slope = np.diff(np.eye(len(w)), axis=0)
            values = np.r_[z[-1] - p[active] / scale, c.slew - diff, c.slew + diff]
            jac = np.block([[-g[active] / scale[:, None], np.ones((len(scale), 1))],
                            [-slope, np.zeros((len(diff), 1))],
                            [slope, np.zeros((len(diff), 1))]])
            cache.clear()
            cache[key] = values, jac
        return cache[key]

    result = minimize(lambda z: z[-1], np.r_[mid, 1.], method="SLSQP",
                      jac=lambda z: np.r_[np.zeros(len(mid)), 1.],
                      bounds=[(c.low, c.total - c.low)] * len(mid) + [(0., 1.)],
                      constraints=dict(type="ineq", fun=lambda z: con(z)[0],
                                       jac=lambda z: con(z)[1]),
                      options={"maxiter": 120, "ftol": 1e-10})
    if (not result.success or not np.isfinite(result.x).all()
            or con(result.x)[0].min() < -1e-8):
        raise ValueError("no verified minimax solution")
    return mid if result.fun >= 1 - 1e-8 else result.x[:-1]


def preview(board, fills, exits, injection, net, layer, polygon, *, pitch=.25):
    """Predict signed board-plan DC changes for an added, higher priority pour.

    Treat all tracks, pads and vias as immovable, estimate a clearance band
    in lower priority fills and run the sheet solver on the resulting copper.
    Islands, custom rules and shape smoothing require a real KiCad refill.
    A missing drive is reported explicitly. Never use this for acceptance.
    """
    from shapely.ops import unary_union
    from . import dc_screen, thermal
    from .copper import net_clearance

    if (not net or not board.stackup or layer not in board.stackup.copper
            or polygon.is_empty or not polygon.is_valid or polygon.geom_type != "Polygon"
            or not np.isfinite(pitch) or pitch <= 0):
        raise ValueError("invalid preview geometry")
    solids = thermal.Grid(board, {}, .1, 250000).sites
    gap = net_clearance(board, net)

    def clearance(other):
        return max(gap, net_clearance(board, other))

    walls = unary_union([unary_union(parts).buffer(clearance(n))
                         for (side, n), parts in solids.items()
                         if side == layer and n != net and parts])
    proposed = polygon.difference(walls)
    existing = unary_union(list(solids.get((layer, net), ())) +
                           list(fills.get(net, {}).get(layer, ())))
    if existing.is_empty or not proposed.intersects(existing):
        raise ValueError("no connected target")
    changed = {n: dict(layers) for n, layers in fills.items()}
    changed.setdefault(net, {})[layer] = [
        *fills.get(net, {}).get(layer, ()), proposed]
    area = {net: proposed.difference(existing).area}
    for other, layers in fills.items():
        if other == net or not layers.get(layer):
            continue
        before = unary_union(layers[layer])
        after = before.difference(proposed.buffer(clearance(other)))
        lost = before.difference(after).difference(
            unary_union(solids.get((layer, other), []))).area
        if lost > 1e-6:
            area[other] = -lost
            changed[other][layer] = [] if after.is_empty else [after]

    def measure(copper):
        return {r["net"]: r for r in dc_screen.screen(
            board, copper, exits, injection, pitch=pitch)}

    old, new = measure(fills), measure(changed)
    rows = {}
    for n, delta in area.items():
        a, b = old.get(n, {}), new.get(n, {})
        row = dict(area_mm2=delta, state="unresolved")
        if a.get("state") == b.get("state") == "nominal":
            row.update(state="estimated", delta_W=b["loss_W"] - a["loss_W"],
                       delta_mV=b["drop_mV"] - a["drop_mV"],
                       mesh_W=b["loss_delta_W"] + a["loss_delta_W"])
        else:
            row["reason"] = b.get("reason") or a.get("reason") or "missing DC drive"
        rows[n] = row
    return rows


def source_weights(scene):
    """Board peak derivative (K/W) for Stage 04 Scene's cold copper powers.

    Recompute for every baseline. Use only for a first-order correction
    to a fixed-source geometry solve on the same grid at the same load.
    Average the tied peak subgradients. Excludes package power changes.
    """
    from haslam import materials as mat

    network = scene._network()
    t, j, _, _, state = scene._steady(network)
    active = scene.grid.active
    if (not state["converged"] or not np.isfinite(t).all()
            or not np.isfinite(j).all() or not active.any()):
        raise ValueError("missing steady field")
    target = np.zeros_like(t, dtype=float)
    values = t[:, active]
    target[:, active] = np.isclose(values, values.max(), rtol=0, atol=1e-9)
    target /= target.sum()
    adj, _ = network.solve_shifted(target, np.zeros(len(j)),
                                   d_cells=mat.ALPHA_CU * scene.q, d_j=scene.s)
    weights = adj * (1 + mat.ALPHA_CU * (t + scene.plan["ambient"] - mat.T_REF_C))
    if not np.isfinite(weights).all():
        raise ArithmeticError("invalid derivative")
    return weights


def select(before, candidates, *, path_limit_K, board_limit_K, floor_mW=1e-6):
    """Choose among independent, already geometry-qualified alternatives.

    Apply all guards against the same physical parent. Keep the first
    qualifying alternative on a mesh tie. A missing solver result is an
    explicit abstention. None as winner means retain the physical parent.
    """
    winner = None
    incumbent = 0.
    records = {}
    for name, rows in candidates.items():
        if name is None:
            raise ValueError("reserved parent key")
        if rows is None:
            records[name] = dict(reasons=["missing result"])
            continue
        record = audit(before, rows, path_limit_K=path_limit_K,
                       board_limit_K=board_limit_K, floor_mW=floor_mW)
        records[name] = record
        if record["reasons"]:
            continue
        gain = np.asarray(record["gain_mW"])
        edge = gain - incumbent
        if edge.min() > max(floor_mW, np.ptp(edge)):
            winner, incumbent = name, gain
    return winner, records


def peak_change(before, after):
    """Diagnostic for matched Stage 04 scenes with unchanged boundary data.

    Attribute peak shift to geometry at fixed power, then redistributed
    sheet/barrel sources. Caller must match loads, terminal IDs, contacts,
    stack, package and sink data. Always re-solve after for acceptance.
    """
    from copy import copy

    if (before.grid.spec != after.grid.spec or before.grid.names != after.grid.names
            or before.q.shape != after.q.shape or before.refs != after.refs
            or before.plan["ambient"] != after.plan["ambient"]
            or not np.array_equal(before.grid.active, after.grid.active)
            or not np.isfinite(after.q).all()):
        raise ValueError("unmatched scenes")
    frozen = copy(after)
    frozen.q = before.q
    old, fixed = before.solve(), frozen.solve()
    if old["state"] != "estimated" or fixed["state"] != "estimated":
        raise ValueError("no stable baseline")
    geometry = fixed["peak_rise_K"] - old["peak_rise_K"]
    redistribution = float(np.sum(source_weights(frozen) * (after.q - before.q)))
    if not np.isfinite([geometry, redistribution]).all():
        raise ArithmeticError("invalid peak change")
    return dict(geometry_K=geometry, source_K=redistribution, delta_K=geometry + redistribution)
