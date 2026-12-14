# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent zero-sheet cut bound and signed DC barrel audit. Lengths in mm."""
from collections import defaultdict
from dataclasses import dataclass
from inspect import signature
from math import isfinite

import numpy as np
from scipy.optimize import brentq, linprog
from scipy.sparse import coo_matrix, eye, hstack, vstack
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from haslam import materials as mat
from haslam.physics import copper_sheet
from haslam.route.arcs import track_coords
from haslam.route.critical_physics import via_current


@dataclass(frozen=True)
class Span:
    uid: str
    start: str
    end: str
    a: int
    b: int
    drill: float
    length: float
    xy: tuple

    @property
    def key(self):
        return self.uid, self.start, self.end


def _bridges(loads, spans):
    """Iterative bridge search. Parallel edges are distinguished by index."""
    graph = [[] for _ in loads]
    for i, edge in enumerate(spans):
        graph[edge.a].append((i, edge.b))
        graph[edge.b].append((i, edge.a))
    order, low = {}, {}
    balance = loads.copy()
    forced = {}
    for source in range(len(loads)):
        if source in order:
            continue
        order[source] = low[source] = len(order)
        stack = [(source, None, None, iter(graph[source]))]
        while stack:
            u, parent, via, neighbors = stack[-1]
            nxt = next(neighbors, None)
            if nxt is None:
                stack.pop()
                if parent is None:
                    if abs(balance[u]) > 1e-9:
                        raise ValueError("disconnected terminals")
                    continue
                low[parent] = min(low[parent], low[u])
                balance[parent] += balance[u]
                if low[u] > order[parent]:
                    span = spans[via]
                    forced[span.key] = float(balance[u] if span.a == u else -balance[u])
                continue
            edge, v = nxt
            if edge == via:
                continue
            if v in order:
                low[u] = min(low[u], order[v])
            else:
                order[v] = low[v] = len(order)
                stack.append((v, u, edge, iter(graph[v])))
    return forced


def cut_bound(loads, spans, *, rise=10., plating=mat.VIA_PLATING_MM):
    """Minimize peak utilization with perfect in-plane redistribution.

    A feasible flow is only a lower bound. Each bridge carries its forced
    cut current regardless of the foil resistance. Parallel edges remain
    distinct. Positive current runs from a to b.
    """
    p = np.asarray(loads, float)
    if (p.ndim != 1 or not len(p) or not np.isfinite(p).all()
            or abs(p.sum()) > 1e-9 or not 0 < rise < np.inf or not 0 < plating < np.inf):
        raise ValueError("invalid or unbalanced injection")
    n, m = len(p), len(spans)
    if len({s.key for s in spans}) != m or any(
        not s.uid or not 0 <= s.a < n or not 0 <= s.b < n
        or not 0 < s.drill < np.inf or not 0 < s.length < np.inf for s in spans
    ):
        raise ValueError("invalid barrel spans")
    if not m:
        if np.max(abs(p)) > 1e-9:
            raise ValueError("disconnected terminals")
        return 0., {}
    forced = _bridges(p, spans)
    if len(forced) == m:
        return max(abs(forced[s.key])/via_current(s.drill, plating, rise)
                   for s in spans), forced
    a, b = np.array([(s.a, s.b) for s in spans]).T
    index = np.arange(m)
    incidence = coo_matrix((np.repeat([1., -1.], m), (np.r_[a, b], np.tile(index, 2))),
                           shape=(n, m)).tocsr()
    cap = np.array([via_current(s.drill, plating, rise) for s in spans])
    limits = hstack([vstack([eye(m), -eye(m)]), -np.tile(cap, 2)[:, None]])
    result = linprog(np.r_[np.zeros(m), 1.], A_ub=limits, b_ub=np.zeros(2*m),
                     A_eq=hstack([incidence, np.zeros((n, 1))]), b_eq=p,
                     bounds=(None, None), method="highs")
    if not result.success or np.max(abs(incidence @ result.x[:m] - p)) > 1e-8:
        raise ValueError("no balanced island flow")
    return float(result.fun), forced


def topology(net, tracks, vias, fills, pads, flow, depths):
    """Build copper islands from the same normalized conductor inputs as evaluate.

    A pad spanning multiple layers is an ideal vertical bond in this model.
    Only active layers are retained. Unused intermediate layers are collapsed.
    """
    shapes = defaultdict(list)
    for layer, regions in fills.items():
        shapes[layer].extend(g for g in regions if not g.is_empty)
    for t in tracks:
        if t.net != net:
            continue
        shapes[t.layer].append(LineString(track_coords(t)).buffer(t.width/2, quad_segs=12))
    layers = sorted((k for k in shapes if shapes[k]), key=depths.get)
    if not layers or set(flow) - {p[0] for p in pads} or len({p[0] for p in pads}) != len(pads):
        raise ValueError("missing copper or ambiguous terminals")
    points = defaultdict(dict)
    parent = {}

    def root(x):
        parent.setdefault(x, x)
        while x != parent[x]:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    for token, geom, sides in pads:
        for layer in layers:
            if layer in sides or "*.Cu" in sides:
                points[layer]["pad", token] = geom
    active = []
    for via in vias:
        if via.net != net:
            continue
        if via.type != "through" or not 0 < via.drill < via.size or not via.uuid:
            raise ValueError("require identified through vias")
        active.append(via)
        for layer in layers:
            points[layer]["via", via.uuid, layer] = Point(via.x, via.y).buffer(via.size/2)
    if len({v.uuid for v in active}) != len(active) or len({(v.x,v.y) for v in active}) != len(active):
        raise ValueError("ambiguous via")
    for layer in layers:
        contacts = points[layer]
        copper = unary_union([*shapes[layer], *contacts.values()])
        for piece in getattr(copper, "geoms", (copper,)):
            nodes = [k for k, g in contacts.items() if piece.intersection(g).area > 0]
            for node in nodes[1:]:
                parent[root(node)] = root(nodes[0])
    ids = {}
    def island(key):
        return ids.setdefault(root(key), len(ids))

    edges = [Span(v.uuid, lo, hi, island(("via", v.uuid, lo)), island(("via", v.uuid, hi)),
                  v.drill, depths[hi]-depths[lo], (v.x, v.y))
             for v in active for lo, hi in zip(layers, layers[1:])]
    charges = defaultdict(float)
    for key, amps in flow.items():
        if not any(("pad", key) in points[l] for l in layers):
            raise ValueError("terminal outside active layers")
        charges[island(("pad", key))] += amps
    return [charges[k] for k in range(len(ids))], edges


def check_flow(loads, spans, currents, *, rise=10.):
    """Verify signed DC measurements by UUID and layer pair, in amperes."""
    bound, forced = cut_bound(loads, spans, rise=rise)
    if set(currents) != {s.key for s in spans}:
        raise ValueError("missing or extra barrel observations")
    residual = np.asarray(loads, float).copy()
    rows = []
    for s in spans:
        amps = float(currents[s.key])
        if not isfinite(amps):
            raise ValueError("invalid barrel observation")
        residual[s.a] -= amps
        residual[s.b] += amps
        rows.append(dict(uid=s.uid, start=s.start, end=s.end, xy=s.xy, drill_mm=s.drill, length_mm=s.length,
                         current_A=amps, forced_A=forced.get(s.key),
                         utilization=abs(amps)/via_current(s.drill, dT=rise),
                         loss_W=amps**2 * mat.RHO_CU_OHM_MM * s.length / mat.barrel_area_mm2(s.drill)))
    error = float(np.max(abs(residual)))
    peak = max((r["utilization"] for r in rows), default=0.)
    if error > 1e-7 or bound > peak + 1e-6:
        raise ArithmeticError("island KCL or lower bound violated")
    return dict(spans=rows, residual_A=error, lower_util=bound, max_util=peak,
                barrel_W=sum(r["loss_W"] for r in rows), over_limit=peak > 1)


def _inputs(board, fills, net, injection):
    """Independent fixed DC stress on refilled copper. No thermal clearance."""
    from haslam.route.critical_recheck import RoutedBoard
    from . import dc_screen

    routed = RoutedBoard(board, fills, brief={})
    sites = routed.pads(net)
    if not net or not injection or not set(injection) <= {
        f"{f.ref}.{p.number}" for f, p, _ in sites
    }:
        raise ValueError("missing physical injection")
    pads, flow = dc_screen.contacts(sites, injection, None)
    total = sum(x for x in flow.values() if x > 0)
    if not 0 < total < np.inf or not np.isfinite(list(flow.values())).all() or abs(sum(flow.values())) > 1e-9:
        raise ValueError("invalid DC injection")
    # Direct via-in-land transitions can lack a trace or pour on one side.
    # Retain pad-only layers without creating a new path between terminals.
    shapes = {l: list(gs) for l, gs in fills.get(net, {}).items()}
    for _, geom, sides in pads:
        for layer in routed.z:
            if layer in sides or "*.Cu" in sides:
                shapes.setdefault(layer, []).append(geom)
    loads, spans = topology(net, board.tracks, board.vias, shapes, pads, flow, routed.z)
    return routed, pads, flow, shapes, loads, spans, total


def preflight(board, fills, net, injection, *, rise=10., drills=()):
    """Screen forced branches before a sheet solve. Never an acceptance gate."""
    _, _, _, _, loads, spans, _ = _inputs(board, fills, net, injection)
    bound, forced = cut_bound(loads, spans, rise=rise)
    options = sorted(set(drills))
    if not all(0 < d < np.inf for d in options):
        raise ValueError("invalid drill choices")
    repairs = {}
    for s in spans:
        if s.key in forced and abs(forced[s.key]) > via_current(s.drill, dT=rise):
            repairs[s.uid] = max(repairs.get(s.uid, 0.), abs(forced[s.key]))
    return dict(lower_util=bound, reject=bound > 1,
                forced_overloads=[dict(uid=uid, amps=amps, drill_mm=next(
                    (d for d in options if via_current(d, dT=rise) >= amps), None))
                    for uid, amps in repairs.items()])


def signed_options():
    """Select the available signed electrical DC interface."""
    if "terminal_model" in signature(copper_sheet.evaluate).parameters:
        return {"terminal_model": True}
    return {"signed_dc": True}


def measure(board, fills, net, injection, *, pitch=.125, rise=10.):
    """Audit signed DC on actual refilled metal at one specified pitch."""
    routed, pads, flow, shapes, loads, spans, total = _inputs(board, fills, net, injection)
    st = board.stackup
    r = copper_sheet.evaluate(net, board.tracks, board.vias, pads, shapes, flow,
                              dict(zip(st.copper, st.cu_thickness)), st.thickness,
                              dict.fromkeys(st.copper, 0.), pitch=pitch, z=routed.z,
                              electrical_only=True, **signed_options())
    keys = {(*s.xy, s.start, s.end): s.key for s in spans}
    currents = {}
    for x, y, lo, hi, amp in r["dc_sections"]:
        key = keys[x, y, lo, hi]
        if key in currents:
            raise ValueError("duplicate branch")
        currents[key] = amp * total
    out = check_flow(loads, spans, currents, rise=rise)
    out.update(drop_mV=r["drop"] * total * 1000, loss_W=r["power"] * total**2)
    if out["barrel_W"] > out["loss_W"] + 1e-10:
        raise ArithmeticError("barrel power exceeds total")
    return out


def mix_spans(states, weights, *, rise=10.):
    """Combine signed DC states on exactly the same physical network.

    Returns per-span RMS and mean-square heat with one half deposited on
    each endpoint layer. Excludes inductive effects and AC resistance.
    Independent full-load stress tests are not a simultaneous waveform.
    """
    duty = np.asarray(weights, float)
    if (not states or duty.shape != (len(states),) or not np.isfinite(duty).all()
            or np.any(duty <= 0) or not np.isclose(duty.sum(), 1., atol=1e-12, rtol=0)
            or not 0 < rise < np.inf):
        raise ValueError("invalid state weights")
    combined = {}
    for i, state in enumerate(states):
        keys = set()
        for row in state["spans"]:
            key = row["uid"], row["start"], row["end"]
            geo = tuple(row["xy"]), row["drill_mm"], row["length_mm"]
            if (not all(key) or len(geo[0]) != 2 or not np.isfinite(geo[0]).all()
                    or not 0 < geo[1] < np.inf or not 0 < geo[2] < np.inf):
                raise ValueError("invalid barrel geometry")
            if key in keys or (i and (key not in combined or combined[key][0] != geo)):
                raise ValueError("unmatched barrel")
            keys.add(key)
            combined.setdefault(key, (geo, []))[1].append(row["current_A"])
        if keys != combined.keys():
            raise ValueError("missing barrel")
    output = []
    for key, ((xy, drill, length), amps) in combined.items():
        if not np.isfinite(amps).all():
            raise ValueError("invalid current")
        mean_square = float(duty @ np.square(amps))
        watts = np.square(amps) * mat.RHO_CU_OHM_MM * length / mat.barrel_area_mm2(drill)
        rms = mean_square**.5
        output.append(dict(uid=key[0], start=key[1], end=key[2], xy=xy, drill_mm=drill,
                           weights=duty.tolist(), signed_A=amps, mean_A=float(duty @ amps),
                           rms_A=rms, peak_A=max(map(abs, amps)),
                           rms_util=rms/via_current(drill, dT=rise),
                           watts=watts.tolist(), average_W=float(duty @ watts)))
    return output


def sharing_window(local, remote, weights, limits):
    """RMS-feasible fraction of remote ripple on one fixed linear network.

    Each endpoint maps physical span keys to signed amps in identical
    quadrature states. Both endpoints must have the same mean injection
    and same span means. One common mixing fraction applies to all states.
    limits maps the same keys to positive RMS ampere limits. Return None
    for incompatible constraints. No prediction of actual current split.
    """
    w = np.asarray(weights, float)
    if (not limits or local.keys() != limits.keys() or remote.keys() != limits.keys()
            or w.ndim != 1 or not np.isfinite(w).all() or np.any(w <= 0)
            or not np.isclose(w.sum(), 1., atol=1e-12, rtol=0)):
        raise ValueError("inconsistent sharing sweep")
    lo, hi = 0., 1.
    for key, limit in limits.items():
        a, b = np.asarray(local[key], float), np.asarray(remote[key], float)
        if (a.shape != w.shape or b.shape != w.shape or not 0 < limit < np.inf
                or not np.isfinite([a, b]).all() or abs(w @ (b-a)) > 1e-8):
            raise ValueError("invalid or unmatched excitation")
        delta = b-a

        def excess(fraction):
            return float(w @ (a+fraction*delta)**2) - limit**2

        # Convex quadratic. Bracket on the physical interval to avoid
        # cancellation when nearly equal responses put the vertex far away.
        if excess(lo) <= 0 and excess(hi) <= 0:
            continue
        curvature = float(w @ delta**2)
        if not curvature:
            return None
        center = min(hi, max(lo, -float(w @ (a*delta)) / curvature))
        if excess(center) > 0:
            return None
        if excess(lo) > 0:
            lo = brentq(excess, lo, center)
        if excess(hi) > 0:
            hi = brentq(excess, center, hi)
    return lo, hi
