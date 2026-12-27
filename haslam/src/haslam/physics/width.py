# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared post-route resistance, thermal and current-density verdicts."""
from __future__ import annotations

import math
from collections import defaultdict
from functools import lru_cache

import numpy as np

MIL = 0.0254           # mm


def ipc2221_width_mm(amps, rise_c, copper_um, outer=True):
    if amps <= 0:
        return 0.0
    k = 0.048 if outer else 0.024
    area_mil2 = (amps / (k * rise_c ** 0.44)) ** (1 / 0.725)
    return area_mil2 / (copper_um / 1000 / MIL) * MIL


# ----------------------------------------------------------------------------- physics verdict
K_CU = 390.0           # W/(m K), haslam.materials.K_CU
RHO_CU = 1.72e-8       # ohm m at 20 C, haslam.materials.RHO_CU_OHM_MM
ALPHA_CU = 3.93e-3     # 1/K, haslam.materials.ALPHA_CU
CV_CU = 3.45e6         # J/(m^3 K): 8960 kg/m^3 x 385 J/(kg K), copper
T_PLATE = 0.020        # mm via plating, haslam.materials.VIA_PLATING_MM
T_AMB_C = 50.0         # warmest ambient, haslam.route.critical_physics.T_AMB_MAX_C
T_MELT_C = 1083.0      # copper's melting point
FUSE_S = 1.0           # J_MAX: the current density that melts copper in this time with no heat leaving it
DROP_SHARE = 0.02      # haslam.excite.dc.DROP_SHARE: rail + ground drop, share of the rail voltage
DROP_SPLIT = 0.5       # the rail's own copper's part of a rail + ground budget (its return takes the rest)
G_LINK = 1e2           # W/K: a track end in a pad or a fill piece sits at the pad's / fill's temperature
R0_FILL = 0.1          # mm: radius at which heat enters a pour from a track end (small: the cautious side)
W_SHEET = 5.0          # mm: the track width whose IPC film per area stands for a pour's


def j_fuse(t_s=FUSE_S, t0=T_AMB_C, t1=T_MELT_C):
    """A/mm^2 that heats copper with no heat loss from t0 to t1 C in t_s (Onderdonk's adiabatic fusing equation with
    copper's TCR: t = c_v / (rho alpha J^2) ln[(1 + alpha (t1 - 20)) / (1 + alpha (t0 - 20))]): 280 A/mm^2 at 1 s
    from 50 C (Onderdonk's chart: 289 from 40 C)."""
    lnr = math.log((1 + ALPHA_CU * (t1 - 20)) / (1 + ALPHA_CU * (t0 - 20)))
    return math.sqrt(CV_CU * lnr / (RHO_CU * ALPHA_CU * t_s)) / 1e6


MARGIN = 0.9          # physics verdict fails at 0.9 x each limit (corpus-combo REPLY.md: 11 nets passed within 10 %)
J_MAX = j_fuse()       # A/mm^2


def trace_width(amps, thickness_mm, rise_c, length_mm=0., drop_mv=None, hz=0.):
    """Uniform outer trace estimate in mm. The sheet solve handles local spreading and necks."""
    from haslam import materials
    from .copper_sheet import factor
    ac = factor(hz, thickness_mm)
    thermal = ipc2221_width_mm(amps * math.sqrt(ac), rise_c * MARGIN, thickness_mm * 1000)
    density = amps / (thickness_mm * J_MAX * MARGIN)
    drop = (materials.RHO_CU_OHM_MM * ac * length_mm * amps /
            (thickness_mm * drop_mv * .001 * MARGIN)) if drop_mv else 0.
    return max(thermal, density, drop)


def ampacity(w_mm, t_mm, rise, outer=True, law="ipc2221"):
    """Current (A) an infinitely long track carries at a temperature rise (C): IPC-2221 (I = k dT^0.44 A^0.725),
    IPC-2152 (the Brooks-Adam fit, dT = 215.3 I^2 W^-1.15 Th^-1, mils; outer only) or the smaller of the two
    ('hotter'); inner layers IPC-2221 internal under every law (haslam.route.critical_physics)."""
    a_mil2 = (w_mm / MIL) * (t_mm / MIL)
    i21 = (0.048 if outer else 0.024) * rise ** 0.44 * a_mil2 ** 0.725
    if not outer or law == "ipc2221":
        return i21
    i52 = math.sqrt(rise * (w_mm / MIL) ** 1.15 * (t_mm / MIL) / 215.3)
    return i52 if law == "ipc2152" else min(i21, i52)


def ipc_rise(i, w_mm, t_mm, rise, outer=True, law="ipc2221"):
    """Temperature rise (C) an infinitely long track reaches at current i under the law whose ampacity at `rise`
    is ampacity(): IPC-2221's I ~ dT^0.44 gives dT = rise (I / I_amp)^(1 / 0.44); IPC-2152's fit is dT ~ I^2
    ('hotter': whichever law set the ampacity)."""
    i21 = ampacity(w_mm, t_mm, rise, outer, "ipc2221")
    amp = ampacity(w_mm, t_mm, rise, outer, law)
    return rise * (i / amp) ** (1 / 0.44 if amp == i21 else 2.0)


def film_g(w_mm, t_mm, rise, outer=True, law="ipc2221"):
    """W/(m K): the heat a track loses to the board and the air per metre and kelvin, fitted so that an infinitely
    long track at its IPC ampacity for `rise` rises exactly `rise` (I^2 R' = G' rise). A long track then fails the
    physics verdict exactly where it fails IPC; a short one gets credit for what its ends conduct away."""
    i = ampacity(w_mm, t_mm, rise, outer, law)
    return i * i * RHO_CU / (w_mm * 1e-3 * t_mm * 1e-3) / rise


def _sinh_ratio(m, s):
    """(sinh(m - s) / sinh m, sinh s / sinh m), stable for any m > 0."""
    e2m = np.exp(-2 * m)
    return (np.exp(-s) * (1 - np.exp(-2 * (m - s))) / (1 - e2m), np.exp(s - m) * (1 - np.exp(-2 * s)) / (1 - e2m))


def fin_network(n, elems, sinks=(), links=(), samples=65):
    """Steady temperature rise of a network of 1-D fins (track pieces) over the board.

    n: number of nodes; elems: [(a, b, L m, kA W m/K, G' W/(m K), q' W/m)]: a piece from node a to node b with
    axial conductance k A, film G' and Joule heat q'; sinks: [(node, G W/K)] to ambient; links: [(a, b, G W/K)]
    lumped joints (via barrels, track ends in pads or fills). A uniform piece obeys kA T'' - G' T + q' = 0 exactly
    (T_inf = q'/G', lambda = sqrt(kA/G')): the heat it takes in at end a is
    sqrt(kA G') [(T_a - T_inf) coth m - (T_b - T_inf) csch m], m = L / lambda, so the node equations are exact.
    Returns (node rises, [(hottest rise, at fraction of L)] per piece)."""
    import scipy.sparse as SP
    import scipy.sparse.linalg as SPL
    rows, cols, vals = [], [], []
    rhs = np.zeros(n)

    def add(i, j, v):
        rows.append(i)
        cols.append(j)
        vals.append(v)
    par = []
    for a, b, L, kA, G, q in elems:
        m = min(max(L, 1e-7) / math.sqrt(kA / G), 300.0)
        c, ti = math.sqrt(kA * G), q / G
        par.append((m, ti))
        coth, csch = 1 / math.tanh(m), 1 / math.sinh(m)
        add(a, a, c * coth)
        add(b, b, c * coth)
        add(a, b, -c * csch)
        add(b, a, -c * csch)
        rhs[a] += c * ti * math.tanh(m / 2)
        rhs[b] += c * ti * math.tanh(m / 2)
    for k, g in sinks:
        add(k, k, g)
    for a, b, g in links:
        add(a, a, g)
        add(b, b, g)
        add(a, b, -g)
        add(b, a, -g)
    for k in range(n):
        add(k, k, 1e-12)                            # a floating piece (pads joined by a fill, no track) stays solvable
    T = np.atleast_1d(SPL.spsolve(SP.csc_matrix((vals, (rows, cols)), shape=(n, n)), rhs)) if n else np.zeros(0)
    hot = []
    for (a, b, *_), (m, ti) in zip(elems, par):
        s = np.linspace(0.0, m, samples)
        ra, rb = _sinh_ratio(m, s)
        th = ti + (T[a] - ti) * ra + (T[b] - ti) * rb
        k = int(np.argmax(th))
        hot.append((float(th[k]), k / (samples - 1)))
    return T, hot


def fill_drop_floor_mv(net, tracks, vias, pads, fills, inj, amps, t_of):
    """Two-terminal, single-layer lower bound. Each slab of length L and copper
    area A costs at least L²/A squares by Cauchy-Schwarz (uniform current is
    optimistic). Include all parallel copper, even disconnected islands. Skip
    unsupported geometry. A small bound cannot prove the path is good.
    """
    import shapely
    if len(pads) != 2 or any(v.net == net for v in vias):
        return None
    (a, p, lp), (b, q, lq) = pads
    if a == b or set(inj) != {a, b} or inj[a] * inj[b] >= 0 or not math.isclose(inj[a], -inj[b]):
        return None
    ts = [t for t in tracks if t.net == net]
    layers = {t.layer for t in ts} | {l for l, gs in fills.items() if gs}
    if len(layers) != 1 or any(t.mid is not None or t.width <= 0 for t in ts):
        return None
    layer = next(iter(layers))
    if set(lp or []) != layers or set(lq or []) != layers or not fills.get(layer):
        return None
    thickness = t_of.get(layer, 0.035)
    if thickness <= 0 or p.is_empty or q.is_empty:
        return None
    # Use the axis with the larger gap between pad bounding boxes.
    gap, lo, axis = max((max(p.bounds[i], q.bounds[i]) - min(p.bounds[i+2], q.bounds[i+2]),
                         min(p.bounds[i+2], q.bounds[i+2]), i) for i in (0, 1))
    if gap <= 0:
        return None
    # Square caps overestimate copper at the ends, preserving the bound.
    copper = shapely.union_all(list(fills[layer]) + [
        shapely.LineString([t.start, t.end]).buffer(t.width / 2, cap_style="square") for t in ts])
    n = min(64, math.ceil(gap))
    step = gap / n
    low, high = copper.bounds[1-axis], copper.bounds[3-axis]
    slabs = []
    for j in range(n):
        x = lo + j * step
        slabs.append(shapely.box(low, x, high, x+step) if axis else shapely.box(x, low, x+step, high))
    areas = shapely.area(shapely.intersection(slabs, copper))
    if min(areas) <= 0:
        return None  # connectivity belongs to DRC
    return float(amps * RHO_CU * 1e6 / thickness * sum(step**2 / areas))


@lru_cache(maxsize=32)
def _floor(net, tracks, pads, fills, inj, thickness):
    from haslam.board.model import Track

    ts = [Track("", net, l, w, a, b, m) for l, a, b, w, m in tracks]
    return fill_drop_floor_mv(net, ts, [], pads, dict(fills), dict(inj), 1.0, dict(thickness))


def _offset_contacts(net, tracks, pads):
    """A centerline current graph can miss a conducting overlap of swept disks."""
    import shapely as sh
    segments = [t for t in tracks if t.net == net]
    if not segments:
        return False
    lines = sh.linestrings([(t.start,t.end) for t in segments])
    radii = np.array([t.width/2 for t in segments])
    layer = segments[0].layer  # caller already established a single layer
    lands = [g for _,g,ls in pads if layer in (ls or ()) or "*.Cu" in (ls or ())]
    shapes = np.concatenate((lines, np.asarray(lands, dtype=object)))
    i,j = sh.STRtree(shapes).query(lines, predicate="dwithin", distance=radii + radii.max())
    keep = i < j
    i,j = i[keep],j[keep]
    distance = sh.distance(lines[i], shapes[j])
    reach = radii[i] + np.pad(radii, (0,len(lands)))[j]
    return bool(np.any((distance > 0) & (distance < reach)))


def physics_net(
    net,
    tracks,
    vias,
    pads,
    fills,
    inj,
    i_net,
    rise,
    *,
    outer=None,
    t_of=None,
    stub=0.1,
    law="ipc2221",
    v_allow=None,
    board_h=1.6,
    j_max=J_MAX,
    sliver=0.1,
    absolute=False,
    margin=MARGIN,
    frequency_hz=0.0,
    z=None,
    pitch=0.25,
    adaptive=False,
    precise=False,
    sheet_thermal=False,
):
    """Physics verdict of one net's routed copper at i_max (module docstring). absolute: take inj as amps (derived
    ground returns, ground_injections) instead of scaling the sources to i_net. pads: [(token, geometry, layers)];
    fills: {layer: [polygons]}; inj: {"REF.PAD": A} (with both signs, currents follow the resistive solve scaled so
    total injected current is i_net, and the drop is judged; else every piece carries i_net); sheet_thermal:
    request distributed heat and current density even for a simple track chain; outer: the outer
    copper layers (None: all); t_of: {layer: copper mm}. Returns drop, hottest rise and current density results.
    """
    t_of = t_of or {}
    flow = any(v > 0 for v in inj.values()) and any(v < 0 for v in inj.values())
    from haslam.physics import copper_sheet as sheet
    from shapely.errors import GEOSException

    sheet.factor(frequency_hz, 0.035)
    r = {"basis": "net", "physics_fail": [], "frequency_hz": frequency_hz, "resistance_model": "graph"}
    if (not fills and not any(t.net == net for t in tracks) and not any(v.net == net for v in vias)
            and len({tok for tok, _, _ in pads}) >= 2):
        # Repeated pad numbers denote one terminal. Walk contacts only on
        # common copper layers, including through pads spanning both sides.
        from shapely.strtree import STRtree
        tree = STRtree([g for _, g, _ in pads])
        terminals = {}
        for i, (token, _, _) in enumerate(pads):
            terminals.setdefault(token, []).append(i)
        pending = [pads[0][0]]
        while pending:
            for i in terminals.pop(pending.pop(), ()):
                _, geom, layers = pads[i]
                for j in tree.query(geom, predicate="intersects"):
                    token, _, other = pads[j]
                    if token in terminals and not set(layers).isdisjoint(other):
                        pending.append(token)
        if terminals:
            r.update(resistance_model="open", resistance_note="separated pads without routed copper",
                     physics_fail=["open_circuit"], j_a_mm2=0., j_limit_a_mm2=j_max)
            return r
    if not flow:
        r["resistance_note"] = "no source/load pair, segment fallback only"
    if flow:
        layers = {t.layer for t in tracks if t.net == net} | set(fills)
        # the sheet also meshes a face that holds only a pad on a via's land
        if any(v.net == net for v in vias):
            layers |= {l for _, _, ls in pads for l in ls or ()}
        films = {
            l: film_g(W_SHEET, t_of.get(l, 0.035), rise, outer is None or l in outer, law) * 1e-3 / W_SHEET
            for l in layers
        }
        current = sum(v for v in inj.values() if v > 0) if absolute else i_net
        # The 1-D fin model below supplies heat and density for simple traces.
        # Still solve sheet current spreading, voltage and energy balance.
        fin_only = (not sheet_thermal and not absolute and len(layers) == 1 and not fills
                    and not any(v.net == net for v in vias)
                    and not any(t.net == net and t.mid for t in tracks))
        if fin_only and _offset_contacts(net, tracks, pads):
            sheet_thermal = True
            fin_only = False
        try:
            response = sheet.evaluate(
                net, tracks, vias, pads, fills, inj, t_of, board_h, films, frequency_hz, pitch, z, electrical_only=fin_only, adaptive=adaptive
            )
        except sheet.OpenCircuit as exc:
            r.update(
                resistance_model="open",
                resistance_note=str(exc),
                physics_fail=["open_circuit"],
                j_a_mm2=0.0,
                j_limit_a_mm2=j_max,
            )
            return r
        except (sheet.Unsupported, GEOSException) as exc:
            r["resistance_note"] = str(exc)
        else:
            drop = response["drop"] * current
            r.update(
                basis="branch",
                resistance_model="sheet",
                mesh_nodes=response["nodes"],
                resistance_ohm=response["power"],
                loss_w=response["power"] * current**2,
                drop_mv=drop * 1e3 if precise else round(drop * 1e3, 5),
                drop_load=response["load"],
                margin=margin,
            )
            if response.get("barrel_currents"):
                r.update(via_partial_nh=response["via_partial_nh"], via_mutual_nh=response["via_mutual_nh"])
                r["barrel_currents"] = [dict(x=x, y=y, layer=layer, amps=amps * current)
                                        for x, y, layer, amps in response["barrel_currents"]]
            if v_allow is not None:
                r["drop_allow_mv"] = round(v_allow * 1e3, 2)
                if drop > margin * v_allow:
                    r["physics_fail"].append("drop")
            if sheet_thermal or fills or any(v.net == net for v in vias) or any(t.net == net and t.mid for t in tracks):
                # The old track-only heat solve cannot see a neck inside a fill.
                floor = (
                    _floor(
                        net,
                        tuple(
                            (t.layer, tuple(t.start), tuple(t.end), t.width, tuple(t.mid) if t.mid else None)
                            for t in tracks
                            if t.net == net
                        ),
                        tuple((k, g, tuple(ls or ())) for k, g, ls in pads),
                        tuple((l, tuple(gs)) for l, gs in fills.items()),
                        tuple(inj.items()),
                        tuple(t_of.items()),
                    )
                    if fills and not any(v.net == net for v in vias)
                    else None
                )
                if floor is not None:
                    r["drop_floor_mv"] = round(floor * current, 2)
                hot = response["rise"] * current**2
                density = response["j"] * current

                def location(key):
                    x, y, layer = response[key]
                    return dict(x=float(x), y=float(y), layer=layer)

                r.update(
                    hot_rise_c=hot if precise else round(hot, 2),
                    rise_limit_c=rise,
                    hot_at=location("hot_at"),
                    j_a_mm2=density if precise else round(density, 1),
                    j_at=location("j_at"),
                    j_limit_a_mm2=round(j_max, 1),
                )
                if hot > margin * rise:
                    r["physics_fail"].append("heat")
                if density > margin * j_max:
                    r["physics_fail"].append("current_density")
                return r
            # Track-only fins are linear in I² for fixed geometry and film.
            # Cache their 1 A solution when the AC multiplier is common.
            if not absolute and len(layers) == 1:
                l = next(iter(layers))
                unit = _unit_fin(
                    net,
                    tuple((t.layer, tuple(t.start), tuple(t.end), t.width) for t in tracks if t.net == net),
                    tuple((k, g, tuple(ls or ())) for k, g, ls in pads),
                    tuple(inj.items()),
                    rise,
                    None if outer is None else tuple(outer),
                    tuple(t_of.items()),
                    stub,
                    law,
                    sliver,
                )
                tm = t_of.get(l, 0.035)
                hot = unit.get("hot_rise_c", 0.0) * current**2 * sheet.factor(frequency_hz, tm)
                density = unit["j_a_mm2"] * current
                r.update(
                    hot_rise_c=hot if precise else round(hot, 2),
                    rise_limit_c=rise,
                    j_a_mm2=density if precise else round(density, 1),
                    j_limit_a_mm2=round(j_max, 1),
                )
                for key in ("hot_at", "j_at"):
                    if key in unit:
                        info = unit[key].copy()
                        amps = info["amps"] * current
                        info["amps"] = round(amps, 3)
                        if key == "hot_at":
                            info["ipc_rise_c"] = round(
                                ipc_rise(amps, info["width_mm"], tm, rise, outer is None or l in outer, law),
                                1,
                            )
                        r[key] = info
                if hot > margin * rise + 1e-6:
                    r["physics_fail"].append("heat")
                if density > margin * j_max:
                    r["physics_fail"].append("current_density")
                return r
    return _graph(
        net,
        tracks,
        vias,
        pads,
        fills,
        inj,
        i_net,
        rise,
        outer,
        t_of,
        stub,
        law,
        v_allow,
        board_h,
        j_max,
        sliver,
        absolute,
        margin,
        frequency_hz,
        r,
    )


@lru_cache(maxsize=64)
def _unit_fin(net, tracks, pads, inj, rise, outer, thickness, stub, law, sliver):
    from haslam.board.model import Track

    ts = [Track("", net, l, w, a, b) for l, a, b, w in tracks]
    return _graph(
        net,
        ts,
        [],
        pads,
        {},
        dict(inj),
        1.0,
        rise,
        outer,
        dict(thickness),
        stub,
        law,
        None,
        1.6,
        J_MAX,
        sliver,
        False,
        1.0,
        0.0,
        {"physics_fail": []},
        raw=True,
    )


def _graph(
    net,
    tracks,
    vias,
    pads,
    fills,
    inj,
    i_net,
    rise,
    outer,
    t_of,
    stub,
    law,
    v_allow,
    board_h,
    j_max,
    sliver,
    absolute,
    margin,
    frequency_hz,
    r,
    raw=False,
):
    from haslam.physics import copper_sheet as sheet

    sheet_ok = raw or r.get("resistance_model") == "sheet"
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    from haslam.route import power_copper as P
    t_of = t_of or {}
    st = {"want_graph": True}
    flow = any(v > 0 for v in inj.values()) and any(v < 0 for v in inj.values())
    P.branch_currents(net, tracks, vias, pads, fills, inj if flow else {}, stats=st)
    g = st.get("graph")
    if not g:
        r.update(j_a_mm2=0., j_limit_a_mm2=j_max, resistance_model="unresolved")
        r.setdefault("resistance_note", "no usable copper graph or balanced injection pair")
        r["physics_fail"].append("unresolved")
        return r
    V, keys, pieces = g["V"], g["keys"], g["tracks"]
    cur = [abs(t.width / max(x1 - x0, 1e-3) * (V[a] - V[b])) for a, b, t, x0, x1 in pieces]
    # the net delivers i_max: its sources together inject i_max (the IPC verdict scales the largest track instead,
    # which overstates the tracks of a net whose pours carry most of the current; for one path they agree)
    total = sum(v for v in inj.values() if v > 0)
    # (a flow the pours carry whole leaves the tracks at the stub floor, not at i_net)
    scale = (1.0 if absolute else i_net / total) if (flow and total > 0) else 0.0
    if scale:
        r["basis"] = "branch"
    amps = [max(c * scale, stub * i_net) for c in cur] if scale else [i_net] * len(cur)
    t_min = min(t_of.values(), default=0.035)
    # drop at i_max, from the highest source pad to the lowest load pad, in the net's own copper (pads, vias and
    # fill pieces ideal, as power_copper joins them)
    if scale and not sheet_ok:
        pv = {k[1]: V[i] for k, i in keys.items() if k[0] == "p"}
        srcs = [pv[k] for k, v in inj.items() if v > 0 and k in pv]
        loads = {k: pv[k] for k, v in inj.items() if v < 0 and k in pv}
        if srcs and loads:
            worst = min(loads, key=loads.get)
            r["drop_mv"] = round((max(srcs) - loads[worst]) * RHO_CU / (t_min * 1e-3) * sheet.factor(frequency_hz,t_min) * scale * 1e3, 2)
            r["drop_load"] = worst
    if not sheet_ok and fills and "drop_mv" in r:
        floor = fill_drop_floor_mv(net, tracks, vias, pads, fills, inj, total * scale, t_of)
        if floor is not None:
            r["drop_floor_mv"] = round(floor, 2)
            if r["drop_floor_mv"] > r["drop_mv"]:
                r["drop_graph_mv"] = r["drop_mv"]
                r["drop_mv"] = r["drop_floor_mv"]
    if v_allow is not None:
        r["drop_allow_mv"] = round(v_allow * 1e3, 2)
    # what of each piece is bare: not inside a same-net pad, nor under a wider same-net track (its end cap or its run:
    # a 0.4 mm entry from a 2 mm track is 0.4 mm wide only beyond the 2 mm track's round end)
    padu = defaultdict(list)
    for _tok, gm, lys in pads:
        for lay in (lys or []):
            padu[lay].append(gm)
    padu = {lay: unary_union(v) for lay, v in padu.items()}
    wider = {}

    def cover(lay, w):
        k = (lay, round(w, 4))
        if k not in wider:
            wider[k] = unary_union([LineString([u.start, u.end]).buffer(u.width / 2) for u in tracks
                                    if u.net == net and u.layer == lay and u.width > 1.05 * w
                                    and math.dist(u.start, u.end) > 0])
        return wider[k]

    def bare(t, x0, x1):
        if x1 <= x0:
            return None
        seg = LineString([t.start, t.end])
        out = LineString([seg.interpolate(x0), seg.interpolate(x1)])
        for c in (padu.get(t.layer), padu.get("*.Cu"), cover(t.layer, t.width)):
            if c is not None and not c.is_empty and not out.is_empty:
                out = out.difference(c)
        return out
    # heat: every track piece a fin over its bare length (the covered rest is the wider copper's); pads, fill pieces
    # and vias at its ends
    ext = (lambda lay: True) if outer is None else (lambda lay: lay in outer)
    elems, info = [], []
    for (a, b, t, x0, x1), i in zip(pieces, amps):
        tm, w = t_of.get(t.layer, 0.035), max(t.width, 1e-3)
        A = w * 1e-3 * tm * 1e-3
        out = bare(t, x0, x1)
        lb = out.length if out is not None else 0.0
        elems.append((a, b, lb * 1e-3, K_CU * A, film_g(w, tm, rise, ext(t.layer), law), i * i * RHO_CU * sheet.factor(frequency_hz,tm) / A))
        info.append((t, x0, x1, i, w, tm, out))
    inv = {i: k for k, i in keys.items()}
    via_of = {(v.uuid or (v.x, v.y)): v for v in vias if v.net == net}
    links = []
    for a, b, _tag in g["links"]:
        vk = next((k for k in (inv[a], inv[b]) if k[0] == "v"), None)
        if vk is not None:                          # half a barrel between the via and each layer it joins
            d = getattr(via_of.get(vk[1]), "drill", 0.3) or 0.3
            links.append((a, b, K_CU * math.pi * (d + T_PLATE) * T_PLATE * 1e-3 / (board_h / 2)))
        else:
            links.append((a, b, G_LINK))
    pad_geo = {tok: (gm, lys) for tok, gm, lys in pads}
    sinks = []
    for k, i in keys.items():
        if k[0] == "p" and k[1] in pad_geo:
            gm, lys = pad_geo[k[1]]
            xs, ys = gm.minimum_rotated_rectangle.exterior.coords.xy
            e = sorted(math.dist((xs[j], ys[j]), (xs[j + 1], ys[j + 1])) for j in range(2))
            wp, lp = max(e[0], 0.05), max(e[1], 0.05)
            n_l = max(1, sum(1 for lay in (lys or []) if lay.endswith(".Cu")))
            # the pad's own copper as a lumped film; no credit for the part's leads (the cautious side)
            sinks.append((i, n_l * film_g(wp, t_min, rise, True, law) * lp * 1e-3))
        elif k[0] == "f":
            polys = fills.get(k[1]) or []
            fg = polys[k[2]] if k[2] < len(polys) else None
            tm = t_of.get(k[1], 0.035)
            kt = K_CU * tm * 1e-3
            lam = math.sqrt(kt / (film_g(W_SHEET, tm, rise, True, law) / (W_SHEET * 1e-3))) * 1e3     # mm
            rad = math.sqrt(fg.area / math.pi) if fg is not None else lam
            # a sheet fed at radius R0_FILL, losing heat within min(its film length, its own radius)
            sinks.append((i, 2 * math.pi * kt / math.log(max(1.123 * min(lam, rad) / R0_FILL, 1.5))))
    _T, hot = fin_network(len(keys), elems, sinks, links)
    r["rise_limit_c"] = rise
    if hot:
        j = max(range(len(hot)), key=lambda e: hot[e][0])
        t, x0, x1, i, w, tm, out = info[j]
        if out is not None and not out.is_empty:
            pt = out.interpolate(hot[j][1] * out.length)
            pt = (pt.x, pt.y)
        else:
            L = math.dist(t.start, t.end)
            f = (x0 + hot[j][1] * (x1 - x0)) / L if L > 0 else 0.0
            pt = (t.start[0] + f * (t.end[0] - t.start[0]), t.start[1] + f * (t.end[1] - t.start[1]))
        # the stretch: the pieces joined end to end (not through pads, vias or fills) to the hottest one at no more
        # than 1.05 x its width
        adj = defaultdict(list)
        for e, (a, b, *_rest) in enumerate(elems):
            if info[e][4] <= 1.05 * w:
                adj[a].append(e)
                adj[b].append(e)
        seen, todo = {j}, [j]
        while todo:
            e = todo.pop()
            for nd in elems[e][:2]:
                for e2 in adj[nd]:
                    if e2 not in seen:
                        seen.add(e2)
                        todo.append(e2)
        r["hot_rise_c"] = hot[j][0] if raw else round(hot[j][0], 2)
        r["hot_at"] = dict(x=round(pt[0], 3), y=round(pt[1], 3), layer=t.layer, width_mm=round(w, 3),
                           stretch_mm=round(sum(elems[e][2] for e in seen) * 1e3, 2), amps=i if raw else round(i, 3),
                           ipc_rise_c=round(ipc_rise(i, w, tm, rise, ext(t.layer), law), 1))
    # current density: a track piece outside its pads above j_max (A/mm^2) would melt within FUSE_S if its conduction
    # failed, so no conduction credit lets it pass (pieces with less than `sliver` mm bare are ignored)
    jw, jat = 0.0, None
    for t, x0, x1, i, w, tm, out in sorted(info, key=lambda e: -e[3] / (e[4] * e[5])):
        if out is not None and out.length > sliver:
            c = out.interpolate(out.length / 2)
            jw, jat = i / (w * tm), dict(x=round(c.x, 3), y=round(c.y, 3), layer=t.layer, width_mm=round(w, 3),
                                         amps=i if raw else round(i, 3), bare_mm=round(out.length, 3))
            break                                   # sorted by J: the first bare piece is the densest
    r["j_a_mm2"] = jw if raw else round(jw, 1)
    r["j_limit_a_mm2"] = round(j_max, 1)
    if jat:
        r["j_at"] = jat
    # each check fails at `margin` x its limit (a net judged at a guessed i_max with no headroom is not a pass)
    r["margin"] = margin
    if not sheet_ok and "drop_mv" in r and v_allow is not None and r["drop_mv"] > margin * v_allow * 1e3:
        r["physics_fail"].append("drop")
    if r.get("hot_rise_c", 0.0) > margin * rise + 1e-6:
        r["physics_fail"].append("heat")
    if jw > margin * j_max:
        r["physics_fail"].append("current_density")
    return r
