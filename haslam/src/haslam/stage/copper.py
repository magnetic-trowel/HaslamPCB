# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Copper-only stage synthesis (PST3, phase P2 of docs/topics/architecture/power-stage-synthesis.md).

Given a board and one commutation cell (haslam.circuit.structures), keep every part where it is and re-draw the
stage's own copper on the parts' layer:

1. Region: the convex hull of the stage members' courtyards (loop parts, inductor, input and output caps,
   bootstrap cap), grown by `margin`, inside the board outline less the edge clearance.
2. Cut: on that layer, the stage nets' tracks lying wholly inside the region, the stage nets' single-layer zones
   whose outline lies mostly inside it, and the ground net's vias inside it. Stage-net copper that crosses the
   region's edge, other layers and every other net stay: they are the stage's ports and obstacles.
3. Pour: the free region is split among the stage nets by a weighted nearest-copper rule (a power diagram over
   each net's pads and kept copper, on a `grid` mm raster: d_n(x) - w_n). The switch node gets only a corridor
   `sw_width` wide along the shortest tree of its pads, so its copper is short and narrow (charge loss
   C_sw V^2 f and its electric field), while the input rail and ground take the rest. The pieces are written
   as solid-connect zones above every zone on the layer; KiCad's fill keeps the clearances and drops islands.
4. Vias: up to `n_vias` ground vias in the ground pour, nearest first to the loop's ground terminals (input-cap
   ground pads and the switch's ground pins), spaced by size + clearance, clear of other nets' copper.

`synthesize` writes one candidate board; the caller scores it with the evaluator (haslam.excite.evaluate), which
is the only judge of which candidate is kept (PST principle 2). Opt-in research code: nothing in haslam calls it.
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np

from haslam.board import transform

STAGE_ZONE_PREFIX = "haslam-pst:"


def _layer_of(fp, n_copper):
    return "F.Cu" if fp.side == "F" else "B.Cu"


def stage_info(board, cell):
    """Members, nets and loop terminals of `cell` on `board`: dict(fps, layer, nets, gnd, sw, vin, vout, terms)."""
    by = {fp.uuid: fp for fp in board.footprints}
    members = []
    for u, _pin in cell.get("loop") or []:
        members.append(u)
    for k in ("inductor", "controller", "bootstrap_cap"):
        if cell.get(k):
            members.append(cell[k])
    members += list(cell.get("caps") or []) + list(cell.get("output_caps") or []) + list(cell.get("input_caps") or [])
    sw = cell.get("switches") or {}
    members += [v for v in sw.values() if v]
    fps = []
    for u in members:
        if u in by and by[u] not in fps:
            fps.append(by[u])
    anchor = by.get(cell.get("controller")) or by.get(sw.get("high")) or fps[0]
    layer = _layer_of(anchor, len(board.stackup.copper) if board.stackup else 2)
    nets = [n for n in (cell.get("vin") or cell.get("rail"), cell.get("sw"), cell.get("gnd"), cell.get("vout")) if n]
    terms = []
    for u, pins in cell.get("loop") or []:
        fp = by.get(u)
        if fp is None:
            continue
        pins = [pins] if isinstance(pins, str) else list(pins)
        for p in fp.pads:
            if p.number in pins:
                terms.append((fp, p))
    return dict(fps=fps, layer=layer, nets=list(dict.fromkeys(nets)), gnd=cell.get("gnd"), sw=cell.get("sw"),
                vin=cell.get("vin") or cell.get("rail"), vout=cell.get("vout"), terms=terms)


def region_of(board, info, margin):
    from shapely.ops import unary_union
    polys = []
    for fp in info["fps"]:
        c = transform.courtyard(fp, which="extent")
        polys += list(c) if c else []
        if not c:
            from haslam.route.critical_recheck import pad_poly
            polys += [pad_poly(fp, p) for p in fp.pads]
    R = unary_union(polys).convex_hull.buffer(margin, join_style=2)
    if board.outline:
        edge = float(getattr(board.rules, "edge_clearance", 0.0) or 0.0) if board.rules else 0.0
        R = R.intersection(unary_union(board.outline).buffer(-max(edge, 0.3)))
    return R


def _track_geom(t):
    from shapely.geometry import LineString
    return LineString([t.start, t.end]).buffer(t.width / 2, cap_style=1)


def cut_plan(board, info, R):
    """uuids of tracks / vias / zones to remove, and the kept stage-net copper inside R per net (seeds)."""
    from shapely.geometry import Point
    L = info["layer"]
    nets = set(info["nets"])
    rm_t, rm_v, rm_z, kept = [], [], [], {n: [] for n in nets}
    for t in board.tracks:
        if t.net not in nets or t.layer != L:
            continue
        g = _track_geom(t)
        if R.contains(g):
            rm_t.append(t.uuid)
        elif R.intersects(g):
            kept[t.net].append(g.intersection(R))
    for v in board.vias:
        if v.net not in nets:
            continue
        p = Point(v.x, v.y)
        if not R.contains(p):
            continue
        if v.net == info["gnd"]:
            rm_v.append(v.uuid)
        else:
            kept[v.net].append(p.buffer(v.size / 2))
    for z in board.zones:
        if z.net not in nets or list(z.layers) != [L] or z.outline is None or z.outline.area <= 0:
            continue
        if z.outline.intersection(R).area / z.outline.area > 0.5:
            rm_z.append(z.uuid)
    return rm_t, rm_v, rm_z, kept


def _foes(board, info, R):
    """Other nets' copper on the layer inside R (pads, tracks, vias), and no-net pads."""
    from shapely.ops import unary_union
    from haslam.route.critical_recheck import pad_poly
    L = info["layer"]
    nets = set(info["nets"])
    g = []
    for fp in board.footprints:
        for p in fp.pads:
            if (p.net in nets) or (L not in (p.layers or []) and not any("*" in x for x in p.layers or [])):
                continue
            pp = pad_poly(fp, p, L)
            if pp.intersects(R):
                g.append(pp)
    for t in board.tracks:
        if t.layer == L and t.net not in nets:
            tg = _track_geom(t)
            if tg.intersects(R):
                g.append(tg)
    from shapely.geometry import Point
    for v in board.vias:
        if v.net not in nets and R.intersects(Point(v.x, v.y).buffer(v.size / 2)):
            g.append(Point(v.x, v.y).buffer(v.size / 2))
    return unary_union(g) if g else None


def _net_pads(board, info, net, R):
    from haslam.route.critical_recheck import pad_poly
    L = info["layer"]
    out = []
    for fp in board.footprints:
        for p in fp.pads:
            if p.net == net and (L in (p.layers or []) or any("*" in x for x in p.layers or [])):
                pp = pad_poly(fp, p, L)
                if pp.intersects(R.buffer(0.01)):
                    out.append((fp, p, pp))
    return out


def _rasterize(geom, x0, y0, nx, ny, h):
    """Boolean mask of `geom` over pixel centres."""
    from shapely import contains_xy
    xs = x0 + (np.arange(nx) + 0.5) * h
    ys = y0 + (np.arange(ny) + 0.5) * h
    X, Y = np.meshgrid(xs, ys)
    return contains_xy(geom, X.ravel(), Y.ravel()).reshape(ny, nx)


def _mask_polys(mask, x0, y0, h):
    """Union of a mask's pixels as polygons (row runs merged first)."""
    from shapely.geometry import box
    from shapely.ops import unary_union
    rects = []
    for j in range(mask.shape[0]):
        row = mask[j]
        if not row.any():
            continue
        d = np.diff(np.concatenate(([0], row.astype(np.int8), [0])))
        starts, ends = np.where(d == 1)[0], np.where(d == -1)[0]
        for a, b in zip(starts, ends):
            rects.append(box(x0 + a * h, y0 + j * h, x0 + b * h, y0 + (j + 1) * h))
    return unary_union(rects) if rects else None


def _sw_corridor(pads, width):
    """The switch node's corridor: its pads plus the minimum spanning tree of their centres, `width` wide."""
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    if not pads:
        return None
    pts = [(pp.centroid.x, pp.centroid.y) for _fp, _p, pp in pads]
    parts = [pp for _fp, _p, pp in pads]
    inside, rest = [0], list(range(1, len(pts)))
    while rest:
        a, b = min(((i, j) for i in inside for j in rest), key=lambda ij: math.dist(pts[ij[0]], pts[ij[1]]))
        parts.append(LineString([pts[a], pts[b]]).buffer(width / 2, cap_style=2))
        inside.append(b)
        rest.remove(b)
    return unary_union(parts)


def partition(board, info, R, kept, sw_width, weights, grid):
    """{net: geometry} of the stage pour inside R."""
    from shapely.ops import unary_union
    from scipy.ndimage import distance_transform_edt
    foes = _foes(board, info, R)
    free = R.difference(foes.buffer(0.0)) if foes is not None else R
    seeds = {}
    for n in info["nets"]:
        geoms = [pp for _fp, _p, pp in _net_pads(board, info, n, R)] + list(kept.get(n) or [])
        if geoms:
            seeds[n] = unary_union(geoms)
    out = {}
    sw = info["sw"]
    if sw in seeds:
        cor = _sw_corridor(_net_pads(board, info, sw, R), sw_width)
        if cor is not None:
            out[sw] = cor.intersection(free)
            free = free.difference(cor.buffer(0.0))
    others = [n for n in seeds if n != sw]
    if not others or free.is_empty:
        return out
    x0, y0, x1, y1 = R.bounds
    nx, ny = max(1, int(math.ceil((x1 - x0) / grid))), max(1, int(math.ceil((y1 - y0) / grid)))
    fm = _rasterize(free, x0, y0, nx, ny, grid)
    D = []
    for n in others:
        sm = _rasterize(seeds[n], x0, y0, nx, ny, grid)
        d = distance_transform_edt(~sm) * grid if sm.any() else np.full((ny, nx), np.inf)
        D.append(d - float(weights.get(n, 0.0)))
    lab = np.argmin(np.stack(D), axis=0)
    for i, n in enumerate(others):
        m = fm & (lab == i)
        g = _mask_polys(m, x0, y0, grid)
        if g is not None:
            g = g.intersection(free).buffer(0)
            out[n] = g if n not in out else out[n].union(g)
    return out


def ground_vias(board, info, gnd_geom, n_vias, size, drill, clearance):
    """Up to n_vias via centres in the ground pour, nearest first to the loop's ground terminals."""
    from shapely.geometry import Point
    if gnd_geom is None or gnd_geom.is_empty or n_vias <= 0:
        return []
    from haslam.route.critical_recheck import pad_poly
    terms = [pad_poly(fp, p, info["layer"]) for fp, p in info["terms"] if p.net == info["gnd"]]
    if not terms:
        return []
    inner = gnd_geom.buffer(-(size / 2 + 0.05))
    if inner.is_empty:
        return []
    pitch = size + clearance
    x0, y0, x1, y1 = inner.bounds
    cand = []
    step = pitch / 2
    for x in np.arange(x0, x1 + 1e-9, step):
        for y in np.arange(y0, y1 + 1e-9, step):
            p = Point(x, y)
            if inner.contains(p):
                cand.append((min(t.distance(p) for t in terms), x, y))
    cand.sort()
    chosen = []
    for _d, x, y in cand:
        if all(math.dist((x, y), c) >= pitch for c in chosen):
            chosen.append((x, y))
            if len(chosen) >= n_vias:
                break
    return chosen


def _remove_zones(path_in, path_out, uuids):
    from haslam.route.critical_write import _blocks, _eat_newline, _uuid_of
    text = Path(path_in).read_text(encoding="utf-8")
    uuids = set(uuids)
    out, pos = [], 0
    for head, a, b in _blocks(text, ("zone",)):
        if _uuid_of(text[a:b]) in uuids:
            out.append(text[pos:a])
            pos = _eat_newline(text, b)
    out.append(text[pos:])
    Path(path_out).write_text("".join(out), encoding="utf-8")


def _via_spec(board, net):
    r = board.rules
    nc = None
    if r is not None and board.nets.get(net) is not None:
        nc = (r.netclasses or {}).get(board.nets[net].netclass)
    size = (nc.via_diameter if nc and nc.via_diameter else None) or max(0.6, (r.via_min if r else 0) or 0)
    drill = (nc.via_drill if nc and nc.via_drill else None) or max(0.3, (r.via_drill_min if r else 0) or 0)
    clr = (nc.clearance if nc and nc.clearance else None) or max(0.2, (r.clearance if r else 0) or 0)
    return size, drill, clr


def synthesize(src, dst, cell, margin=1.0, sw_width=None, n_vias=8, weights=None, grid=0.05, board=None):
    """Write `dst` = `src` with the stage of `cell` re-drawn. Returns a record of what was cut and added."""
    from haslam.board.kicad_file import load
    from haslam.route.critical_write import append_items, edit, new_uuid
    b = board or load(src)
    info = stage_info(b, cell)
    R = region_of(b, info, margin)
    rm_t, rm_v, rm_z, kept = cut_plan(b, info, R)
    if sw_width is None:
        sw_pads = _net_pads(b, info, info["sw"], R)
        sw_width = min([min(pp.bounds[2] - pp.bounds[0], pp.bounds[3] - pp.bounds[1]) for _f, _p, pp in sw_pads]
                       or [1.0])      # the narrowest switch-node terminal (the IC's SW pin)
    parts = partition(b, info, R, kept, sw_width, weights or {}, grid)
    L = info["layer"]
    prio = max([int(z.priority or 0) for z in b.zones if L in (z.layers or [])] or [0]) + 1
    zones = []
    order = [info["gnd"], info["vin"], info["vout"], info["sw"]]
    for n in [x for x in order if x in parts] + [x for x in parts if x not in order]:
        g = parts[n]
        for poly in getattr(g, "geoms", [g]):
            if poly.geom_type != "Polygon" or poly.area < 0.05:
                continue
            poly = poly.simplify(0.01)
            rings = [list(poly.exterior.coords)]
            zones.append((n, L, rings, f"{STAGE_ZONE_PREFIX}{cell.get('id')}:{n}", prio, 0.15))
            prio += 1
    size, drill, clr = _via_spec(b, info["gnd"])
    vias = [(info["gnd"], x, y, size, drill, new_uuid(), False)
            for x, y in ground_vias(b, info, parts.get(info["gnd"]), n_vias, size, drill, clr)]
    tmp = Path(str(dst) + ".cut.kicad_pcb")
    edit(src, tmp, remove=rm_t + rm_v)
    _remove_zones(tmp, tmp, rm_z)
    append_items(tmp, dst, vias=vias, zones=zones)
    tmp.unlink(missing_ok=True)
    return dict(cell=cell.get("id"), layer=L, region_mm2=round(R.area, 2), removed=dict(tracks=len(rm_t),
                vias=len(rm_v), zones=len(rm_z)), added=dict(zones=len(zones), vias=len(vias)),
                params=dict(margin=margin, sw_width=round(sw_width, 3), n_vias=n_vias, weights=weights or {},
                            grid=grid),
                area_mm2={n: round(g.area, 2) for n, g in parts.items()})
