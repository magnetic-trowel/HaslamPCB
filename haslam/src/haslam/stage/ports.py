# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Port negotiation (PST9, docs/topics/architecture/power-stage-synthesis.md section 7).

A stage's ports are where its nets leave the stage region: power in (VIN feed), power out (VOUT), return (GND tie), and
satellite nets. A port is a position s along the region's boundary (arc length, mm) with a price curve c_p(s) in watts:

- internal price: the DC conduction cost of carrying the port's current from s to the net's nearest stage terminal
  through the stage pour, I^2 x R_sheet x (geodesic length / pour width), with R_sheet from the layer's copper;
- forbidden spans: a VIN or GND port inside the hot loop's hull would put the feed inside the commutation loop; such
  boundary points get an infinite price (the doc's rule; never a soft cost);
- external price (from the placer and router, per round): the watts of the feed outside the stage to where it goes
  (I^2 R of the expected route) plus a congestion price from the router; given by the caller.

negotiate(...) picks, per port, the s minimising internal + external price, with the external prices damped across
rounds (PathFinder-style: present price x (1 + history)), and reports when the choice repeats (converged).

Congestion is not converted to watts (no defensible rate exists): feed_congestion(...) prices a port position in mm^2
of other nets' routing its feed is expected to displace (haslam.stage.resources.Demand, the board's own nets), and
port_frontier(...) keeps the positions no other position beats on both watts and mm^2, for the placer and router to
choose from with their own costs. negotiate(..., congestion=) reports the mm^2 of its choice beside the watts.
"""
from __future__ import annotations

import math

from haslam import materials as MAT

RHO_CU = MAT.RHO_CU_OHM_MM * 1e-3   # ohm m
CU_T_MM = 0.035             # 1 oz outer copper unless the stackup says otherwise


def boundary_points(region, step=0.5):
    """[(s, x, y)] along the region's exterior, every `step` mm."""
    ext = region.exterior
    n = max(8, int(ext.length / step))
    return [(ext.length * i / n, *ext.interpolate(ext.length * i / n).coords[0]) for i in range(n)]


def price_curve(region, terminals, current_A, width_mm, forbidden=None, step=0.5, t_mm=CU_T_MM):
    """[(s, x, y, W)] internal price of a port along the region boundary. `terminals`: [(x, y)] of the net's stage
    terminals (pads it must reach), `forbidden`: a shapely geometry where the port may not be."""
    from shapely.geometry import Point
    r_sheet = RHO_CU / (t_mm * 1e-3)                    # ohm per square
    out = []
    for s, x, y in boundary_points(region, step):
        if forbidden is not None and forbidden.buffer(1e-6).contains(Point(x, y)):
            out.append((s, x, y, math.inf))
            continue
        d = min(math.dist((x, y), t) for t in terminals) if terminals else 0.0
        squares = d / max(width_mm, 1e-3)
        out.append((s, x, y, current_A ** 2 * r_sheet * squares))
    return out


def hot_loop_hull(info):
    """The commutation loop's terminals' convex hull (where a VIN/GND feed must not enter)."""
    from shapely.geometry import MultiPoint
    pts = [(p.x, p.y) for _fp, p in info["terms"]]
    return MultiPoint(pts).convex_hull if len(pts) >= 3 else None


def menu(board, cell, info, region, currents, widths=None, step=0.5):
    """{role: price curve} for the stage's power ports: vin (input current), vout (output current), gnd (return)."""
    widths = widths or {}
    hull = hot_loop_hull(info)
    terms = {}
    for fp, p in info["terms"]:
        terms.setdefault(p.net, []).append((p.x, p.y))
    out = {}
    for role, net in (("vin", info["vin"]), ("vout", info["vout"]), ("gnd", info["gnd"])):
        if not net:
            continue
        pads = terms.get(net) or [(p.x, p.y) for fp in info["fps"] for p in fp.pads if p.net == net]
        forb = hull if role in ("vin", "gnd") else None
        out[role] = price_curve(region, pads, float(currents.get(role, 0.0)), float(widths.get(role, 1.0)),
                                forbidden=forb, step=step)
    return out


def negotiate(curves, external, history=None, damp=0.5, congestion=None):
    """One round: {role: chosen (s, x, y, W_int, W_ext)} minimising internal + damped external price.

    curves: {role: [(s, x, y, W_int)]}; external: {role: callable (x, y) -> W_ext} from the placer/router this round;
    history: {role: {s: accumulated price}} kept by the caller across rounds (PathFinder history), updated here.
    congestion: {role: callable (x, y) -> mm^2} (feed_congestion): the choice (still by watts) carries its mm^2 as a
    sixth element, for the caller's report; port_frontier gives the watts / mm^2 trade-off itself."""
    history = history if history is not None else {}
    choice = {}
    for role, cur in curves.items():
        h = history.setdefault(role, {})
        best = None
        f = external.get(role)
        for s, x, y, wi in cur:
            if math.isinf(wi):
                continue
            we = f(x, y) if f else 0.0
            tot = wi + we * (1.0 + h.get(round(s, 3), 0.0))
            if best is None or tot < best[-1]:
                best = (s, x, y, wi, we, tot)
        if best is not None:
            choice[role] = best[:5]
            if congestion and congestion.get(role):
                choice[role] = best[:5] + (congestion[role](best[1], best[2]),)
            for s, x, y, wi in cur:
                if f and not math.isinf(wi):
                    h[round(s, 3)] = h.get(round(s, 3), 0.0) + damp * (f(x, y) > 0)
    return choice


def converged(prev, cur, tol_mm=0.5):
    return bool(prev) and set(prev) == set(cur) and all(abs(prev[r][0] - cur[r][0]) <= tol_mm for r in cur)


def feed_congestion(demand, dest, width_mm, clearance_mm):
    """External congestion hook: callable (x, y) -> mm^2 of other nets' routing (haslam.stage.resources.Demand) that a
    feed of `width_mm` (other nets keep `clearance_mm` from it) from the port at (x, y) to `dest` (x, y) displaces, on
    one copper layer. The straight segment is the shortest feed: a lower bound."""
    from shapely.geometry import LineString

    def f(x, y):
        if math.dist((x, y), dest) < 1e-9:
            return 0.0
        return demand.displaced(LineString([(x, y), dest]).buffer(width_mm / 2 + clearance_mm))
    return f


def port_frontier(curve, external=None, congestion=None):
    """[(s, x, y, W, mm2)]: the port positions of one role not dominated on (internal + external watts, congestion
    mm^2); forbidden positions (infinite price) left out. external, congestion: callables (x, y) or None (0)."""
    pts = []
    for s, x, y, wi in curve:
        if math.isinf(wi):
            continue
        pts.append((s, x, y, wi + (external(x, y) if external else 0.0), congestion(x, y) if congestion else 0.0))
    pts.sort(key=lambda p: (p[3], p[4]))
    out, best = [], math.inf
    for p in pts:
        if p[4] < best:
            out.append(p)
            best = p[4]
    return out
