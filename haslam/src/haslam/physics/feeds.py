# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""DC feed losses from per-pad currents: what a power net's copper dissipates between its source and its loads.

One source of currents: the evaluator's DC plan (haslam.excite.dc.planned_injections, per_net: every load draws its
own current, the source side carries their sum, a series part conducts on both its pads, every net balances). The
placer's power-feed term (haslam.physics.build, Knobs.power_pull 'i2r') and the stage's port prices
(haslam.stage.integrate.port_round, PST9) both price a net from these, in watts:

    track net   P = sum over the edges e of the terminals' Euclidean minimum spanning tree of I_e^2 R'_e L_e
                I_e: the current through the edge (the sum of the injections on one side of it), not the net's
                total on every edge; R'_e = rho / (w_e t), w_e the wider of the net's class track width and the
                IPC-2221 width of I_e at the evaluator's track heating limit (haslam.excite.dc.DT_MAX): a legal
                board's track is at least that wide (edge_width).
    poured net  P = -(R_s / 2 pi) sum over i != j of I_i I_j ln d_ij - (R_s / 2 pi) sum_i I_i^2 ln r_i
                the dissipation of point contacts (radius r_i, currents summing to zero) on an unbounded sheet of
                R_s = rho / t ohm per square (superposition of phi(r) = -(I R_s / 2 pi) ln r): a ground pour's
                return, where the copper is a sheet and not a track (sheet_loss).

Units: mm, A, ohm, W.
"""
from __future__ import annotations

import math

from haslam import materials as MAT

RHO_OHM_MM = 1.72e-5            # copper at 20 C (as haslam.stage.ports.RHO_CU, ohm m)
CU_T_MM = MAT.CU_1OZ_MM         # 1 oz outer copper unless the stackup says otherwise
IPC_EXP = 0.725                 # IPC-2221: I = k dT^0.44 A^0.725, A in mil^2, k = 0.048 on outer layers
IPC_K = 0.048
MIL = 0.0254


def ipc_k(t_mm=CU_T_MM, rise_k=None):
    """k of w_mm = k I^(1 / 0.725): the IPC-2221 outer-layer track width for I at a temperature rise (default the
    evaluator's track heating limit, haslam.excite.dc.DT_MAX)."""
    if rise_k is None:
        from haslam.excite.dc import DT_MAX
        rise_k = DT_MAX
    return (1.0 / (IPC_K * rise_k ** 0.44)) ** (1.0 / IPC_EXP) / (t_mm / MIL) * MIL


def edge_width(i_a, w_class, t_mm=CU_T_MM):
    """Width (mm) of a track carrying i_a: the net's class width, or the IPC-2221 width of the current if wider."""
    return max(w_class, ipc_k(t_mm) * abs(i_a) ** (1.0 / IPC_EXP)) if i_a else w_class


def pad_currents(board, facts=None):
    """{"REF.NUM": A into the net's copper} of the evaluator's DC plan at the typical point (per_net), {} without a
    plan. `facts`: the board's operating facts (None: its class priors). The board is not changed."""
    import copy
    from haslam.excite import dc as DC
    return DC.planned_injections(copy.deepcopy(board), facts, per_net=True) or {}


def by_net(board, inj, skip=()):
    """Per net, (ref, logical pins, x, y, A, contact radius) for each part.

    REF.NUM supplies one current even when the pin uses several copper lands.
    Keep the cheap mean-centre and rectangular area estimates for ordinary
    pins. Repeated pins use the centroid and area of the projected copper
    union, so overlapping lands cannot enlarge the contact twice.
    """
    out = {}
    owners = {}
    for f in board.footprints:
        if f.uuid in skip:
            continue
        per = {}
        for p in f.pads:
            token = f"{f.ref}.{p.number}"
            if not inj.get(token) or not p.net:
                continue
            owner = (id(f), p.net)
            if owners.setdefault(token, owner) != owner:
                raise ValueError(f"ambiguous feed pin {token}")
            per.setdefault(p.net, {}).setdefault(token, []).append(p)
        for net, pins in per.items():
            a = sum(inj[token] for token in pins)
            if not a:
                continue
            ps = [p for group in pins.values() for p in group]
            if len(ps) == len(pins):
                x = sum(p.x for p in ps) / len(ps)
                y = sum(p.y for p in ps) / len(ps)
                area = sum(p.size[0] * p.size[1] for p in ps)
            else:
                from shapely import union_all
                from haslam.route.critical_recheck import pad_poly
                contact = union_all([pad_poly(f, p) for p in ps])
                x, y = contact.centroid.coords[0]
                area = contact.area
            numbers = [group[0].number for group in pins.values()]
            out.setdefault(net, []).append((f.ref, numbers, x, y, a, math.sqrt(area / math.pi)))
    return out


def tree_edges(pts, amps):
    """[(i, j, length mm, |I| A)] of the Euclidean minimum spanning tree of `pts` (Prim from pts[0]) with the current
    through each edge: the sum of `amps` on the far side of it (on a net that does not balance, the smaller side's)."""
    n = len(pts)
    if n < 2:
        return []
    best = [math.inf] * n
    par = [-1] * n
    used = [False] * n
    order = []
    best[0] = 0.0
    for _ in range(n):
        k = min((j for j in range(n) if not used[j]), key=lambda j: best[j])
        used[k] = True
        order.append(k)
        for j in range(n):
            if not used[j]:
                d = math.hypot(pts[j][0] - pts[k][0], pts[j][1] - pts[k][1])
                if d < best[j]:
                    best[j], par[j] = d, k
    sub = [float(a) for a in amps]
    tot = sum(sub)
    out = []
    for k in reversed(order[1:]):
        i = min(abs(sub[k]), abs(tot - sub[k]))
        sub[par[k]] += sub[k]
        out.append((par[k], k, best[k], i))
    return out


def tree_loss(pts, amps, w_class, t_mm=CU_T_MM, detour=1.0):
    """W dissipated in the tracks of a net: sum over tree_edges of I^2 rho / (edge_width t) x length x detour."""
    return sum(i * i * RHO_OHM_MM / (edge_width(i, w_class, t_mm) * t_mm) * d * detour
               for _a, _b, d, i in tree_edges(pts, amps))


def tree_length(pts):
    return sum(d for _a, _b, d, _i in tree_edges(pts, [0.0] * len(pts)))


def sheet_loss(pts, amps, radii, t_mm=CU_T_MM):
    """W dissipated in an unbounded copper sheet by point contacts at `pts` (radius radii[i] mm) carrying `amps`
    (into the sheet positive). The contacts' currents must balance: the imbalance is taken out at the contact with
    the largest current of the opposite sign (a sheet with a net current in has no finite loss)."""
    a = [float(x) for x in amps]
    tot = sum(a)
    if a and abs(tot) > 0:
        k = max(range(len(a)), key=lambda q: -a[q] * tot)
        a[k] -= tot
    rs = RHO_OHM_MM / t_mm
    p = 0.0
    for i in range(len(a)):
        if not a[i]:
            continue
        p -= a[i] * a[i] * math.log(max(radii[i], 1e-3))
        for j in range(len(a)):
            if j != i and a[j]:
                p -= a[i] * a[j] * math.log(max(math.dist(pts[i], pts[j]), radii[i], radii[j], 1e-3))
    return max(0.0, rs / (2.0 * math.pi) * p)
