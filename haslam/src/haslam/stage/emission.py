# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Emission side of the stage objective (PST14 of docs/topics/architecture/power-stage-human-parity.md).

Two parts, both cheap enough to run on every candidate before the judge (haslam.excite.evaluate / wideband):

1. `cm_drive(board, cell)`: the common-mode drive of the cell's switch node. The SW net (pads, tracks, pours on every
   layer, the inductor's SW pad) is held at 1 V with every other copper at 0 V in the board's own layered dielectric
   (haslam.em.static, the same solver haslam.excite.capacitive uses); the induced charges give
   - C_sw_ref_F: SW to the cell's reference (ground) net, the local return (charge loss 1/2 C V^2 f, not emission);
   - C_sw_io_F: SW to each net that leaves the board on a connector (all of that net's copper);
   - C_sw_conn_F: SW to the copper inside each connector's courtyard (+ CONN_RING), of non-reference nets: the charge
     injected right at the cable attachment;
   - C_sw_world_F: the Maxwell column sum, SW to infinity (PST2's C_sw->world);
   - dV/dt = V / t_sw from the cell's operating point (cell 'excite', else the rail's name, else the prior 12 V);
   - C_cm = C_sw_world + sum C_sw_conn, Q_cm = C_cm V per edge and i_cm = C_cm dV/dt during the edge.
   A ranking quantity, not an absolute emission level: what fraction of i_cm reaches a cable depends on the cable's
   impedance, which haslam.excite.wideband models (cable_cm). `plate_c` is the closed form used to check it.

2. `rule_keepouts(board, cell, rules)`: vendor layout rules as copper keep-outs for haslam.stage.copper.synthesize
   ({net or "*": {layer: [Polygon]}}), and `rule_checks` for the rules that are checks, not regions. Each rule is a
   knob the search may switch off when the judge says it costs more than it gives.

Rule sources and the improvement each claims. Claimed dB are the figures recorded in
docs/topics/architecture/power-stage-human-parity.md (PST14) from the vendor notes; "-" means none is recorded there
yet and the figure must be read from the note before a rule is priced by it. Vendor measurements on their own
boards, not haslam results; the judge decides per board whether a rule pays.

| Rule | What | Source | Claimed |
|---|---|---|---|
| no_gnd_under_inductor | no ground pour on the inductor's layer under its body | TI SNVA886 ("do not place first-layer GND copper under the power inductor or surrounding SW"); Wurth ANP047 (the inductor's stray E-field) | - |
| no_gnd_around_sw | a band around SW copper (away from the switch IC's pins) free of other stage pours on that layer | TI SNVA886 (same sentence) | - |
| filter_caps_through_pads | the input rail reaches each input/filter cap through its pad: a fence across the rail at each cap's rail pad, open only at the pad | MPS EMC-optimised buck layout (Hedrich); ADI AN-136 (filter layout) | - |
| inductor_start_at_sw | the inductor's start winding (dot) at SW, so the outer turns shield the inner, switching ones | MPS EMC buck layout; Wurth ANP047 | about 3 dB (MPS) |
| solid_return_under_loop | the reference layer under the hot loop is not cut by other nets (a check) | TI AN-2155 / SNVA638 | 6 dB worse with a cut |
| quiet_zone | no stage copper within `gap` of a connector (quiet ground at the cable entry) | MPS EMC buck layout; ADI AN-136 | - |

Opt-in research code: nothing in haslam calls it until a gate decides (stage_* run settings).
"""
from __future__ import annotations

import math
import re

import numpy as np

from haslam import materials as MAT

EPS0 = MAT.EPS0_F_M
C0 = 299792458.0
CONN_RING = 2.0              # mm around a connector's courtyard that counts as its cable attachment
MAX_CELLS = 250_000          # raster cells per layer before the pitch is coarsened
T_SW_PRIOR = {True: (1e-9, 10e-9), False: (5e-9, 30e-9)}      # s, integrated / discrete switches (haslam.excite.params)
V_PRIOR = (12.0, 3.3, 48.0)  # V, typ lo hi: the bus prior of haslam.excite.params
CONN_LIB = re.compile(r"connector|terminalblock|terminal_block|usb|jack|header|barrel|socket|plug", re.I)
CONN_REF = re.compile(r"^(J|CN|X|P|USB)\d", re.I)


# ----------------------------------------------------------------------------- closed form (validation)
def plate_c(a_mm, b_mm, h_mm, er):
    """Capacitance (F) of a zero-thickness a x b plate at height h over an infinite plane, in a dielectric slab of er
    with air above: Hammerstad-Jensen per-length capacitance of a microstrip of width min(a, b), over the length
    max(a, b) plus Hammerstad's open-end extension at both ends. Within a few per cent for w/h >= 0.5."""
    w, L = min(a_mm, b_mm), max(a_mm, b_mm)
    u = w / h_mm
    a = 1 + math.log((u ** 4 + (u / 52) ** 2) / (u ** 4 + 0.432)) / 49 + math.log(1 + (u / 18.1) ** 3) / 18.7
    bb = 0.564 * ((er - 0.9) / (er + 3)) ** 0.053
    eeff = (er + 1) / 2 + (er - 1) / 2 * (1 + 10 / u) ** (-a * bb)
    fu = 6 + (2 * math.pi - 6) * math.exp(-(30.666 / u) ** 0.7528)
    z01 = 60 * math.log(fu / u + math.sqrt(1 + 4 / u ** 2))          # Z0 in air
    cp = 1 / (C0 * z01) * eeff                                      # F/m: sqrt(eeff)/(c Z0), Z0 = z01/sqrt(eeff)
    dl = 0.412 * h_mm * (eeff + 0.3) * (u + 0.264) / ((eeff - 0.258) * (u + 0.8))
    return cp * (L + 2 * dl) * 1e-3


def parallel_plate_c(a_mm, b_mm, h_mm, er):
    """eps A / h alone (F): the lower bound."""
    return EPS0 * er * a_mm * b_mm * 1e-6 / (h_mm * 1e-3)


# ----------------------------------------------------------------------------- board helpers
def _load(board):
    from haslam.board.kicad_file import load
    if isinstance(board, (str, bytes)) or hasattr(board, "__fspath__"):
        return load(str(board))
    return board


def _by_uuid(b):
    return {fp.uuid: fp for fp in b.footprints}


def stage_uuids(cell):
    """uuids of the cell's members (loop parts, controller, inductor, caps, switches, bootstrap cap)."""
    out = [u for u, _p in cell.get("loop") or []]
    for k in ("inductor", "controller", "bootstrap_cap"):
        if cell.get(k):
            out.append(cell[k])
    out += list(cell.get("caps") or []) + list(cell.get("output_caps") or []) + list(cell.get("input_caps") or [])
    out += [v for v in (cell.get("switches") or {}).values() if v]
    return list(dict.fromkeys(out))


def connectors(b, cell=None):
    """Footprints that take a cable: library or reference says connector, not a stage member, with a netted pad."""
    skip = set(stage_uuids(cell or {}))
    out = []
    for fp in b.footprints:
        if fp.uuid in skip or not any(p.net for p in fp.pads):
            continue
        if CONN_LIB.search(fp.lib_id or "") or CONN_REF.match(fp.ref or ""):
            out.append(fp)
    return out


def _layer_of(fp):
    return "F.Cu" if fp.side == "F" else "B.Cu"


def _pad_poly(fp, p, layer=None):
    from haslam.route.critical_recheck import pad_poly
    return pad_poly(fp, p, layer)


def _on_layer(p, layer):
    return layer in (p.layers or []) or any("*" in x for x in p.layers or [])


def _extent(fp):
    from shapely.geometry import MultiPoint
    from shapely.ops import unary_union

    from haslam.board import transform
    c = transform.courtyard(fp, which="extent")
    if c:
        return unary_union(list(c))
    pts = [(x, y) for p in fp.pads for x, y in _pad_poly(fp, p).exterior.coords]
    return MultiPoint(pts).convex_hull


def _volts_from_name(net):
    """A rail voltage from its name ('+12V', 'VIN_5V', '3V3'), else None."""
    m = re.search(r"(\d+)V(\d+)", net or "", re.I) or re.search(r"(\d+(?:\.\d+)?)\s*V(?![A-Z0-9])", net or "", re.I)
    if not m:
        return None
    try:
        return float(f"{m.group(1)}.{m.group(2)}") if m.lastindex == 2 else float(m.group(1))
    except ValueError:
        return None


def operating_point(cell, V=None, t_sw=None):
    """(V (typ, lo, hi) in V, t_sw (typ, lo, hi) in s, basis): the switched voltage and edge time."""
    ex = cell.get("excite") or {}
    basis = []
    if V is not None:
        Vt = (float(V),) * 3
        basis.append("V given")
    elif ex.get("V"):
        Vt = (abs(float(ex["V"])),) * 3
        basis.append("V from the cell's excite (rail voltage)")
    elif _volts_from_name(cell.get("vin") or cell.get("rail")):
        v = _volts_from_name(cell.get("vin") or cell.get("rail"))
        Vt = (v, v, v)
        basis.append("V from the input rail's name")
    else:
        Vt = V_PRIOR
        basis.append("V prior 12 V [3.3, 48] (haslam.excite.params bus prior)")
    integ = bool(cell.get("integrated_switches", True))
    lo, hi = T_SW_PRIOR[integ]
    if t_sw is not None:
        Tt = (float(t_sw),) * 3
        basis.append("t_sw given")
    elif ex.get("t_sw_ns"):
        t = float(ex["t_sw_ns"]) * 1e-9
        Tt = (t, min(lo, t), max(hi, t))
        basis.append(f"t_sw {t * 1e9:g} ns from the cell's excite, interval of the switch class")
    else:
        Tt = ((lo * hi) ** 0.5, lo, hi)
        basis.append("t_sw prior of the switch class")
    return Vt, Tt, basis


# ----------------------------------------------------------------------------- CM drive
def sw_column(m, stack, zs, sw, tol=1e-5, maxiter=2000):
    """Charges (C) on every copper cell of mesh m with net `sw` at 1 V and all other copper at 0 V: an array shaped
    like m.lab (0 where there is no copper), and the CG iteration count."""
    from haslam.em.static import Electrostatic
    es = Electrostatic(m, stack, zs)
    idx = np.nonzero(m.lab >= 0)
    t0 = np.array([es._t00(l) for l in range(es.L)])
    v = np.where(m.lab == m.nets.index(sw), 1.0, 0.0)[idx]
    q, its = es._cg(v, idx, t0, tol, maxiter)
    Q = np.zeros(m.lab.shape)
    Q[idx] = q
    return Q, its


def _summarise(m, Q, sw, ref_nets, io_nets, conn_masks):
    per = {n: float(Q[m.lab == k].sum()) for k, n in enumerate(m.nets) if (m.lab == k).any()}
    sid = m.nets.index(sw)
    out = dict(C_sw_self_F=per.get(sw, 0.0),
               C_sw_ref_F=-sum(per.get(n, 0.0) for n in ref_nets),
               C_sw_io_F={n: -per[n] for n in sorted(io_nets) if n in per and n != sw and n not in ref_nets},
               C_sw_world_F=sum(per.values()))
    refs = {m.nets.index(n) for n in ref_nets if n in m.nets}
    conn = {}
    for ref, mask in conn_masks.items():
        sel = mask & (m.lab >= 0) & (m.lab != sid)
        if refs:
            sel &= ~np.isin(m.lab, list(refs))
        conn[ref] = -float(Q[sel].sum())
    out["C_sw_conn_F"] = conn
    return out


def cm_drive(board, cell, fills=None, pitch=0.25, margin=3.0, V=None, t_sw=None, log=None):
    """CM drive of `cell`'s switch node on `board` (path or loaded haslam Board). fills: {net: {layer: [Polygon]}}
    (KiCad's refill, haslam.route.critical_recheck.fills_of); None refills the board's file with KiCad, "outline" uses
    the zones' outlines unfilled (no KiCad). Returns dict(C_sw_ref_F, C_sw_io_F {net: F}, C_sw_conn_F {ref: F},
    C_sw_world_F, C_sw_self_F, C_cm_F, dvdt_V_per_s (typ), dvdt_interval, Q_cm_C, i_cm_A, i_cm_interval, basis,
    pitch_mm, cg_iters)."""
    from haslam.em.kicad import BoardMesh
    from haslam.excite.capacitive import stack_of
    from haslam.board import transform
    b = _load(board)
    sw = cell.get("sw")
    if not sw:
        raise ValueError("cell has no switch node net")
    if fills is None:
        from haslam.route.critical_recheck import fills_of
        fills = fills_of(b.path)
    elif fills == "outline":
        fills = {}
        for z in b.zones:
            if z.net and not getattr(z, "keepout", False) and z.outline is not None:
                for l in z.layers:
                    fills.setdefault(z.net, {}).setdefault(l, []).append(z.outline)
    xs, ys = [], []
    for fp in b.footprints:
        for pd in fp.pads:
            x, y = transform.pad_xy(fp, pd)
            xs.append(x), ys.append(y)
    win = (min(xs) - margin, min(ys) - margin, max(xs) + margin, max(ys) + margin)
    area = (win[2] - win[0]) * (win[3] - win[1])
    pitch = max(pitch, math.sqrt(area / MAX_CELLS))
    bm = BoardMesh(b.path, win, pitch, nsub=1, b=b, fills=fills, topology=None)
    m = bm.m
    if sw not in m.nets:
        raise ValueError(f"switch node {sw!r} has no copper in the mesh")
    st, zs = stack_of(bm, b.stackup)
    Q, its = sw_column(m, st, zs, sw)
    conns = connectors(b, cell)
    io = {p.net for fp in conns for p in fp.pads if p.net}
    ref_nets = [cell.get("gnd")] if cell.get("gnd") else []
    cx, cy = np.meshgrid(m.x0 + (np.arange(m.nx) + 0.5) * m.pitch, m.y0 + (np.arange(m.ny) + 0.5) * m.pitch)
    conn_masks = {}
    from shapely import contains_xy
    for fp in conns:
        g = _extent(fp).buffer(CONN_RING)
        inside = contains_xy(g, cx, cy)
        conn_masks[fp.ref] = np.broadcast_to(inside, m.lab.shape)
    out = _summarise(m, Q, sw, ref_nets, io, conn_masks)
    Vt, Tt, basis = operating_point(cell, V, t_sw)
    C_cm = max(out["C_sw_world_F"], 0.0) + sum(max(c, 0.0) for c in out["C_sw_conn_F"].values())
    dvdt = Vt[0] / Tt[0]
    out.update(C_cm_F=C_cm, V_V=Vt[0], t_sw_s=Tt[0], dvdt_V_per_s=dvdt, dvdt_interval=(Vt[1] / Tt[2], Vt[2] / Tt[1]),
               Q_cm_C=C_cm * Vt[0], i_cm_A=C_cm * dvdt, i_cm_interval=(C_cm * Vt[1] / Tt[2], C_cm * Vt[2] / Tt[1]),
               basis=basis, pitch_mm=pitch, cg_iters=its, ref_nets=ref_nets, connectors=sorted(conn_masks))
    if log:
        log(f"cm_drive {cell.get('id')}: C_sw->ref {out['C_sw_ref_F'] * 1e12:.2f} pF, ->world "
            f"{out['C_sw_world_F'] * 1e12:.3f} pF, ->connectors {sum(out['C_sw_conn_F'].values()) * 1e12:.3f} pF; "
            f"i_cm {out['i_cm_A'] * 1e3:.3f} mA at {dvdt / 1e9:.2f} V/ns")
    return out


# ----------------------------------------------------------------------------- vendor rules
RULES = ("no_gnd_under_inductor", "no_gnd_around_sw", "filter_caps_through_pads", "inductor_start_at_sw",
         "solid_return_under_loop", "quiet_zone")
DEFAULTS = {
    "no_gnd_under_inductor": dict(margin=0.0),
    "no_gnd_around_sw": dict(width=1.0, clearance=None),   # clearance None: KiCad's between the two nets
    "filter_caps_through_pads": dict(fence=3.0, thickness=0.3, clearance=0.2),
    "quiet_zone": dict(gap=3.0),
    "solid_return_under_loop": dict(margin=0.5),
    "inductor_start_at_sw": dict(),
}



def _rule_params(r):
    """A rule's default parameters (DEFAULTS[r]); a rule's parameters are design inputs, not run settings."""
    return DEFAULTS[r]

def _params(rules):
    """{rule: params}: rules is a name list or {name: params or True}; unknown names raise."""
    if isinstance(rules, str):
        rules = [rules]
    items = rules.items() if isinstance(rules, dict) else ((r, True) for r in rules)
    out = {}
    for r, p in items:
        if r not in RULES:
            raise ValueError(f"unknown rule {r!r}; known: {', '.join(RULES)}")
        if p is False or p is None:
            continue
        out[r] = {**_rule_params(r), **(p if isinstance(p, dict) else {})}   # a rule's parameters, not run settings
    return out


def _add(ko, net, layer, geom):
    from shapely.geometry import Polygon
    if geom is None or geom.is_empty:
        return
    polys = [geom] if isinstance(geom, Polygon) else [g for g in getattr(geom, "geoms", []) if isinstance(g, Polygon)]
    polys = [p for p in polys if p.area > 1e-6]
    if polys:
        ko.setdefault(net, {}).setdefault(layer, []).extend(polys)


def _sw_copper(b, cell, layer, exclude_fps=()):
    """SW copper on `layer`: its pads (not on exclude_fps), tracks and zone outlines."""
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    sw = cell.get("sw")
    gs = []
    for fp in b.footprints:
        if fp.uuid in exclude_fps:
            continue
        for p in fp.pads:
            if p.net == sw and _on_layer(p, layer):
                gs.append(_pad_poly(fp, p, layer))
    for t in b.tracks:
        if t.net == sw and t.layer == layer:
            gs.append(LineString([t.start, t.end]).buffer(t.width / 2))
    for z in b.zones:
        if z.net == sw and layer in z.layers and z.outline is not None:
            gs.append(z.outline)
    return unary_union(gs) if gs else None


def _net_pads(b, net, layer, only_fps=None):
    from shapely.ops import unary_union
    gs = [_pad_poly(fp, p, layer) for fp in b.footprints for p in fp.pads if p.net == net and _on_layer(p, layer)
          and (only_fps is None or fp.uuid in only_fps)]
    return unary_union(gs) if gs else None


RASTER = 0.05      # mm: the stage copper raster (haslam.stage.copper.synthesize's grid), on which the band is used


def _nearer(region, a, b, res=RASTER):
    """The part of `region` nearer to geometry `a` than to geometry `b` (a raster Voronoi split at `res`)."""
    import numpy as np
    from scipy.ndimage import distance_transform_edt
    from haslam.stage.copper import _mask_polys, _rasterize
    x0, y0, x1, y1 = region.bounds
    pad = max(a.distance(region), b.distance(region)) + res
    x0, y0, x1, y1 = x0 - pad, y0 - pad, x1 + pad, y1 + pad
    nx, ny = max(1, int(np.ceil((x1 - x0) / res))), max(1, int(np.ceil((y1 - y0) / res)))
    ma, mb = _rasterize(a, x0, y0, nx, ny, res), _rasterize(b, x0, y0, nx, ny, res)
    if not ma.any() or not mb.any():
        return region if ma.any() else region.difference(region)
    da, db = distance_transform_edt(~ma), distance_transform_edt(~mb)
    g = _mask_polys(_rasterize(region, x0, y0, nx, ny, res) & (da < db), x0, y0, res)
    return g.buffer(0) if g is not None else region.difference(region)


def _stage_nets(cell):
    return [n for n in dict.fromkeys((cell.get("vin") or cell.get("rail"), cell.get("sw"), cell.get("gnd"),
                                      cell.get("vout"))) if n]


def rule_keepouts(board, cell, rules=RULES, report=None):
    """Keep-outs {net or "*": {layer: [Polygon]}} from the vendor rules named in `rules` (names or {name: params}).
    The check rules (solid_return_under_loop, inductor_start_at_sw) add no region; their result goes to `report`
    (a dict, filled in place: {rule: dict(...)}) together with each region rule's notes. See the module docstring for
    each rule's source."""
    from shapely.geometry import LineString
    b = _load(board)
    P = _params(rules)
    by = _by_uuid(b)
    rep = report if report is not None else {}
    ko = {}
    gnd, sw = cell.get("gnd"), cell.get("sw")
    vin = cell.get("vin") or cell.get("rail")
    ind = by.get(cell.get("inductor"))
    anchor = by.get(cell.get("controller")) or by.get((cell.get("switches") or {}).get("high")) or ind
    stage_layer = _layer_of(anchor) if anchor else "F.Cu"

    if "no_gnd_under_inductor" in P:
        if ind is None or not gnd:
            rep["no_gnd_under_inductor"] = dict(status="skipped", why="no inductor or ground net")
        else:
            body = _extent(ind).buffer(P["no_gnd_under_inductor"]["margin"], join_style=2)
            _add(ko, gnd, _layer_of(ind), body)
            rep["no_gnd_under_inductor"] = dict(status="keepout", layer=_layer_of(ind), area_mm2=round(body.area, 2))

    if "no_gnd_around_sw" in P:
        p = P["no_gnd_around_sw"]
        # the band is drawn around the SW copper away from the switch IC's own pins: next to a fine-pitch IC the
        # neighbouring pins are the loop and must stay reachable
        ics = {cell.get("controller")} | {v for v in (cell.get("switches") or {}).values() if v}
        layer = stage_layer
        swc = _sw_copper(b, cell, layer, exclude_fps=ics)
        if swc is None:
            rep["no_gnd_around_sw"] = dict(status="skipped", why="no SW copper outside the switch IC on " + layer)
        else:
            band = swc.buffer(p["width"]).difference(swc)
            for n in _stage_nets(cell):
                if n == sw:
                    continue
                own = _net_pads(b, n, layer)
                ko_n = band
                if own is not None:
                    from haslam.stage.copper import net_clearance
                    c = p["clearance"] if p["clearance"] is not None else \
                        max(net_clearance(b, n), net_clearance(b, sw))
                    ko_n = ko_n.difference(own.buffer(c))
                # the switch ICs' own pins of this net keep their side of the band (the part nearer to them than to
                # the SW copper): a band drawn around the SW pin's neighbour must not seal the pin in
                pins = _net_pads(b, n, layer, only_fps=ics)
                if pins is not None and not ko_n.is_empty:
                    ko_n = ko_n.difference(_nearer(ko_n, pins, swc))
                _add(ko, n, layer, ko_n)
            rep["no_gnd_around_sw"] = dict(status="keepout", layer=layer, width_mm=p["width"],
                                           area_mm2=round(band.area, 2))

    if "filter_caps_through_pads" in P:
        p = P["filter_caps_through_pads"]
        notes = []
        caps = [by[u] for u in dict.fromkeys(list(cell.get("caps") or []) + list(cell.get("input_caps") or []))
                if u in by]
        members = set(stage_uuids(cell))
        # upstream: the rail's pads off the stage (connector, upstream filter); downstream: the switch's rail pins
        up = [(_pad_poly(fp, q).centroid) for fp in b.footprints if fp.uuid not in members for q in fp.pads
              if q.net == vin]
        ics = [by[u] for u in {cell.get("controller"), (cell.get("switches") or {}).get("high")} if u in by]
        down = [_pad_poly(fp, q).centroid for fp in ics for q in fp.pads if q.net == vin]
        if not vin or not up or not down or not caps:
            rep["filter_caps_through_pads"] = dict(status="skipped",
                                                   why="no upstream rail pad off the stage, no switch rail pin or no "
                                                       "input caps")
        else:
            ux, uy = np.mean([c.x for c in up]), np.mean([c.y for c in up])
            dx, dy = np.mean([c.x for c in down]), np.mean([c.y for c in down])
            for fp in caps:
                layer = _layer_of(fp)
                pad = next((q for q in fp.pads if q.net == vin), None)
                if pad is None:
                    continue
                pp = _pad_poly(fp, pad, layer)
                c = pp.centroid
                d = np.array([dx - ux, dy - uy])
                if np.linalg.norm(d) < 1e-6:
                    continue
                d /= np.linalg.norm(d)
                n_ = np.array([-d[1], d[0]])
                half = math.sqrt(pp.area) / 2 + p["fence"]
                fence = LineString([(c.x - n_[0] * half, c.y - n_[1] * half),
                                    (c.x + n_[0] * half, c.y + n_[1] * half)]).buffer(p["thickness"] / 2, cap_style=2)
                cut = fence.difference(pp.buffer(p["clearance"]))
                _add(ko, vin, layer, cut)
                notes.append(fp.ref)
            rep["filter_caps_through_pads"] = dict(status="keepout", caps=notes,
                                                   direction=(round(float(d[0]), 3), round(float(d[1]), 3)))

    if "quiet_zone" in P:
        g = P["quiet_zone"]["gap"]
        cs = connectors(b, cell)
        layers = list(b.stackup.copper) if b.stackup else ["F.Cu", "B.Cu"]
        for fp in cs:
            zone = _extent(fp).buffer(g)
            for layer in layers:
                for n in _stage_nets(cell):
                    own = _net_pads(b, n, layer)
                    # the connector's own pins of a stage net (the converter's input) stay reachable
                    _add(ko, n, layer, zone.difference(own.buffer(0.2)) if own is not None else zone)
        rep["quiet_zone"] = dict(status="keepout" if cs else "skipped", connectors=[fp.ref for fp in cs], gap_mm=g)

    if "solid_return_under_loop" in P:
        rep["solid_return_under_loop"] = solid_return_under_loop(b, cell, **P["solid_return_under_loop"])
    if "inductor_start_at_sw" in P:
        rep["inductor_start_at_sw"] = inductor_start_at_sw(b, cell)
    return ko


def rule_checks(board, cell, fills=None):
    """The two check rules: {solid_return_under_loop: ..., inductor_start_at_sw: ...}."""
    b = _load(board)
    return dict(solid_return_under_loop=solid_return_under_loop(b, cell, fills=fills),
                inductor_start_at_sw=inductor_start_at_sw(b, cell))


def hot_loop_region(b, cell, margin=0.5):
    """Convex hull of the hot loop's terminal pads (cell 'loop'), grown by margin (mm)."""
    from shapely.ops import unary_union
    by = _by_uuid(b)
    gs = []
    for u, pins in cell.get("loop") or []:
        fp = by.get(u)
        if fp is None:
            continue
        pins = [pins] if isinstance(pins, str) else list(pins)
        gs += [_pad_poly(fp, p) for p in fp.pads if p.number in pins]
    return unary_union(gs).convex_hull.buffer(margin) if gs else None


def reference_layer(b, stage_layer):
    cu = list(b.stackup.copper) if b.stackup else ["F.Cu", "B.Cu"]
    if stage_layer not in cu or len(cu) < 2:
        return None
    k = cu.index(stage_layer)
    return cu[k + 1] if k + 1 < len(cu) else cu[k - 1]


def solid_return_under_loop(board, cell, fills=None, margin=0.5):
    """Check (TI AN-2155): is the reference layer under the hot loop the ground net's, uncut? Returns dict(status
    'solid' | 'cut' | 'no_plane' | 'skipped', layer, cover (fraction of the loop region under ground copper),
    pieces (ground components there), cutters {net: mm2 of foreign copper in the region})."""
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    b = _load(board)
    by = _by_uuid(b)
    R = hot_loop_region(b, cell, margin)
    gnd = cell.get("gnd")
    anchor = by.get(cell.get("controller")) or by.get((cell.get("switches") or {}).get("high"))
    if R is None or not gnd or anchor is None:
        return dict(status="skipped", why="no loop pads, ground net or switch")
    L = reference_layer(b, _layer_of(anchor))
    if fills is None:
        fills = {}
        for z in b.zones:
            if z.net and z.outline is not None and not getattr(z, "keepout", False):
                for l in z.layers:
                    fills.setdefault(z.net, {}).setdefault(l, []).append(z.outline)
        src = "zone outlines (no refill)"
    else:
        src = "KiCad fill"
    g = unary_union(((fills.get(gnd) or {}).get(L) or []) + [
        LineString([t.start, t.end]).buffer(t.width / 2) for t in b.tracks if t.net == gnd and t.layer == L])
    cover = g.intersection(R).area / R.area if R.area else 0.0
    cutters = {}
    for t in b.tracks:
        if t.layer == L and t.net != gnd:
            a = LineString([t.start, t.end]).buffer(t.width / 2).intersection(R).area
            if a > 0:
                cutters[t.net] = cutters.get(t.net, 0.0) + a
    for n, per in fills.items():
        if n == gnd:
            continue
        a = sum(pg.intersection(R).area for pg in per.get(L) or [])
        if a > 0:
            cutters[n] = cutters.get(n, 0.0) + a
    inter = g.intersection(R)
    pieces = len(getattr(inter, "geoms", [inter])) if not inter.is_empty else 0
    status = "no_plane" if cover < 0.5 else ("cut" if cutters or pieces > 1 else "solid")
    return dict(status=status, layer=L, cover=round(cover, 3), pieces=pieces,
                cutters={n: round(a, 3) for n, a in sorted(cutters.items(), key=lambda kv: -kv[1])}, source=src)


def inductor_start_at_sw(board, cell):
    """Pose check (MPS; Wurth ANP047): is the inductor's start winding on the switch node? The start is read from the
    footprint: a pad named S/START, or a small round silkscreen/fab dot nearer one pad. Returns dict(status 'ok' |
    'reversed' | 'unknown', start_pad, sw_pad, why)."""
    b = _load(board)
    ind = _by_uuid(b).get(cell.get("inductor"))
    sw = cell.get("sw")
    if ind is None or not sw:
        return dict(status="unknown", why="no inductor")
    swp = next((p for p in ind.pads if p.net == sw), None)
    if swp is None:
        return dict(status="unknown", why="inductor has no SW pad")
    start = next((p for p in ind.pads if p.number.upper() in ("S", "START")), None)
    why = "pad named start"
    if start is None:
        start, why = _dot_pad(ind)
    if start is None:
        return dict(status="unknown", sw_pad=swp.number, why=why)
    return dict(status="ok" if start.number == swp.number else "reversed", start_pad=start.number, sw_pad=swp.number,
                why=why)


def _dot_pad(fp):
    """(pad, why) for a small round marker (area < 1 mm2, near-circular) on the silkscreen or fab layer nearer one
    of a two-terminal part's pads by a clear margin; else (None, why)."""
    from haslam.board import transform
    pads = [p for p in fp.pads if p.net]
    if len(pads) != 2:
        return None, "not a two-terminal footprint"
    marks = []
    for layer in ("F.SilkS", "B.SilkS", "F.Fab", "B.Fab"):
        for g in (fp.silk or {}).get(layer, []) + (fp.graphics or {}).get(layer, []):
            if 0 < g.area < 1.0 and 4 * math.pi * g.area / max(g.length, 1e-9) ** 2 > 0.7:
                marks.append(transform.place_geom(g, fp.x, fp.y, fp.rot, fp.side).centroid)
    if not marks:
        return None, "no start-winding marker on the footprint"
    pc = [_pad_poly(fp, p).centroid for p in pads]
    best = None
    for mk in marks:
        d = [mk.distance(c) for c in pc]
        k = int(np.argmin(d))
        if d[1 - k] > 1.5 * d[k]:
            best = pads[k]
    return (best, "marker dot") if best is not None else (None, "marker not nearer either pad")
