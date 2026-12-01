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


def cut_plan(board, info, R, fills=None, keep_nets=()):
    """uuids of tracks / vias / zones to remove, and the kept stage-net copper inside R per net (seeds)."""
    from shapely.geometry import Point
    L = info["layer"]
    nets = set(info["nets"])
    rm_t, rm_v, rm_z, kept = [], [], [], {n: [] for n in nets}
    from haslam.route.critical_recheck import pad_poly
    # pads outside the region (or on parts the stage does not own) that a stage track may end on: such a track is a
    # port, never cut (its pad would be left open)
    outer = {}
    for fp in board.footprints:
        for p in fp.pads:
            if p.net in nets and (L in (p.layers or []) or any("*" in x for x in p.layers or [])):
                pp = pad_poly(fp, p, L)
                if not R.buffer(-0.01).contains(pp.centroid):
                    outer.setdefault(p.net, []).append(pp)
    # a via that carries tracks on another layer (not a plane stitch) is a port, never cut
    other_ends = {}
    for t in board.tracks:
        if t.layer != L:
            for e in (t.start, t.end):
                other_ends.setdefault(t.net, []).append(e)
    keep_nets = set(keep_nets or ())
    for t in board.tracks:
        if t.net not in nets or t.layer != L:
            continue
        g = _track_geom(t)
        if t.net in keep_nets:                # this net's human copper stays (connectivity fallback)
            if R.intersects(g):
                kept[t.net].append(g.intersection(R))
            continue
        ends_out = any(pp.distance(Point(e)) < 1e-6 for e in (t.start, t.end) for pp in outer.get(t.net, ()))
        if R.contains(g) and not ends_out:
            rm_t.append(t.uuid)
        elif R.intersects(g):
            kept[t.net].append(g.intersection(R))
    for v in board.vias:
        if v.net not in nets:
            continue
        p = Point(v.x, v.y)
        if not R.contains(p):
            continue
        anchors = any(math.dist(e, (v.x, v.y)) <= v.size / 2 + 1e-6 for e in other_ends.get(v.net, ()))
        if v.net == info["gnd"] and not anchors and v.net not in keep_nets:
            rm_v.append(v.uuid)
        else:
            kept[v.net].append(p.buffer(v.size / 2))
    for z in board.zones:
        if z.net not in nets or list(z.layers) != [L] or z.outline is None or z.outline.area <= 0:
            continue
        serves_outside = any(pp.intersects(z.outline) for pp in outer.get(z.net, ()))
        if z.outline.intersection(R).area / z.outline.area > 0.5 and not serves_outside and z.net not in keep_nets:
            rm_z.append(z.uuid)
        elif serves_outside and z.outline.intersects(R):
            # a stage-net pour that also feeds pads outside the stage stays, and its copper is that net's own
            # (its KiCad fill when known): the stage pours connect to it instead of cutting it off
            fill = [g for g in ((fills or {}).get(z.net) or {}).get(L) or [] if g.intersects(z.outline)]
            for g in (fill or [z.outline]):
                if g.intersects(R):
                    kept[z.net].append(g.intersection(R))
    # stage-net board-level copper shapes on the layer conduct and stay: they are that net's copper (seeds). Stage-net
    # zones that stay (mostly outside the region, e.g. a board-wide ground pour) are not: they fill around the stage
    # pours, and same-net pours merge
    for n in nets:
        for g in ((board.copper or {}).get(n) or {}).get(L) or []:
            if g.intersects(R):
                kept[n].append(g.intersection(R))
    return rm_t, rm_v, rm_z, kept


def _foes(board, info, R, fills=None):
    """Other nets' copper on the layer inside R (pads, tracks, vias), and no-net pads. Other nets' zones count by
    their KiCad fill (`fills`: {net: {layer: [Polygon]}}, haslam.route.critical_recheck.fills_of) when given,
    else by their outline (an outline overstates a zone that higher-priority zones cut)."""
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
    # rule areas on the layer that keep out tracks or pours: no stage copper there
    for k in board.keepouts:
        if (k.tracks or k.copperpour) and k.outline is not None and \
                (not k.layers or L in k.layers or any("*" in x for x in k.layers)) and k.outline.intersects(R):
            g.append(k.outline)
    # other nets' zones on the layer (their fill must keep reaching its pads: a stage pour never takes their space)
    # and board-level copper shapes of other nets (solid copper)
    if fills is not None:
        for n, by_layer in fills.items():
            if n not in nets:
                g += [x for x in (by_layer or {}).get(L) or [] if x.intersects(R)]
    else:
        for z in board.zones:
            if z.net not in nets and not getattr(z, "keepout", False) and z.outline is not None and \
                    L in (z.layers or []) and z.outline.intersects(R):
                g.append(z.outline)
    for n, by_layer in (board.copper or {}).items():
        if n not in nets:
            for gg in (by_layer or {}).get(L) or []:
                if gg.intersects(R):
                    g.append(gg)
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


def _disk(r_px):
    r = max(0, int(math.ceil(r_px)))
    yy, xx = np.mgrid[-r:r + 1, -r:r + 1]
    return (xx * xx + yy * yy) <= r_px * r_px + 1e-9


def _dilate(mask, r_px):
    from scipy.ndimage import binary_dilation
    if r_px <= 0:
        return mask.copy()
    return binary_dilation(mask, structure=_disk(r_px))


def _graph(allowed):
    """8-connected grid graph over the allowed pixels: (csr matrix, flat index of each node, node of each pixel)."""
    from scipy.sparse import coo_matrix
    ny, nx = allowed.shape
    idx = -np.ones(allowed.shape, dtype=np.int64)
    flat = np.flatnonzero(allowed)
    idx.ravel()[flat] = np.arange(len(flat))
    rows, cols, w = [], [], []
    for dy, dx, c in ((0, 1, 1.0), (1, 0, 1.0), (1, 1, math.sqrt(2)), (1, -1, math.sqrt(2))):
        a = idx[0:ny - dy, max(0, -dx):nx - max(0, dx)]
        b = idx[dy:ny, max(0, dx):nx + min(0, dx)]
        ok = (a >= 0) & (b >= 0)
        rows.append(a[ok])
        cols.append(b[ok])
        w.append(np.full(int(ok.sum()), c))
    r, cc, ww = np.concatenate(rows), np.concatenate(cols), np.concatenate(w)
    n = len(flat)
    G = coo_matrix((np.concatenate([ww, ww]), (np.concatenate([r, cc]), np.concatenate([cc, r]))), shape=(n, n)).tocsr()
    return G, flat, idx


def _geodesic(allowed, sources):
    """Geodesic distance (pixels) from the source pixels through the allowed pixels; inf elsewhere."""
    from scipy.sparse.csgraph import dijkstra
    d = np.full(allowed.shape, np.inf)
    al = allowed | sources
    G, flat, idx = _graph(al)
    src = idx[sources]
    src = src[src >= 0]
    if len(src) == 0:
        return d
    dist = dijkstra(G, directed=False, indices=src, min_only=True)
    d.ravel()[flat] = dist
    return d


def _route(allowed, tree, target):
    """Shortest 8-connected pixel path from `tree` to `target` through allowed pixels (mask), or None."""
    from scipy.sparse.csgraph import dijkstra
    al = allowed | tree | target
    G, flat, idx = _graph(al)
    src = idx[tree]
    src = src[src >= 0]
    if len(src) == 0:
        return None
    dist, pred, _srcs = dijkstra(G, directed=False, indices=src, min_only=True, return_predecessors=True)
    tg = idx[target]
    tg = tg[tg >= 0]
    if len(tg) == 0 or not np.isfinite(dist[tg]).any():
        return None
    k = tg[np.argmin(dist[tg])]
    path = np.zeros(allowed.shape, dtype=bool)
    while k >= 0:
        path.ravel()[flat[k]] = True
        k = pred[k]
    return path


def _components(mask):
    from scipy.ndimage import label
    lab, n = label(mask, structure=np.ones((3, 3)))
    comps = [lab == i for i in range(1, n + 1)]
    return sorted(comps, key=lambda m: -int(m.sum()))


def partition(board, info, R, kept, sw_width, weights, grid, clearance=0.2, plane_nets=(), via_r=0.4,
              widths=None, via_check=None, fills=None):
    """Route, then pour, the stage nets inside R on the raster `grid` mm.

    1. Terminals: each stage net's pads and kept copper inside R, rasterized, grouped into connected pieces.
    2. Route (switch node, input rail, ground, output, in that order): the pieces of a net are joined into one tree
       by shortest paths whose centre line keeps clearance + width/2 from every other net's copper (other stage
       nets' pads and trees, foreign copper), each path `widths[net]` wide (switch node: sw_width). A piece of a net
       in `plane_nets` (a plane of that net on another layer) that cannot be reached gets a via beside it instead
       (via_r = via radius + clearance). Other unreachable pieces are reported, not hidden.
    3. Pour: every remaining free pixel goes to the stage net (not the switch node) whose tree is geodesically
       nearest (minus its weight), keeping a band of `clearance` between different nets; the switch node keeps
       only its corridor. Returns ({net: geometry}, notes with unreached pieces and the forced vias)."""
    from shapely.ops import unary_union
    foes = _foes(board, info, R, fills)
    x0, y0, x1, y1 = R.bounds
    h = grid
    nx, ny = max(1, int(math.ceil((x1 - x0) / h))), max(1, int(math.ceil((y1 - y0) / h)))
    inR = _rasterize(R, x0, y0, nx, ny, h)
    foe = _rasterize(foes, x0, y0, nx, ny, h) if foes is not None else np.zeros((ny, nx), bool)
    seeds = {}
    for n in info["nets"]:
        geoms = [pp for _fp, _p, pp in _net_pads(board, info, n, R)] + list(kept.get(n) or [])
        if geoms:
            sm = _rasterize(unary_union(geoms), x0, y0, nx, ny, h)
            if not sm.any():                 # a pad only grazing the region: its nearest in-region pixel is its seed
                c = unary_union(geoms).centroid
                ix = min(max(int((c.x - x0) / h), 0), nx - 1)
                iy = min(max(int((c.y - y0) / h), 0), ny - 1)
                sm[iy, ix] = True
            inR |= sm                        # a seed's pixels are always part of the region
            seeds[n] = sm
    order = [n for n in (info["sw"], info["vin"], info["gnd"], info["vout"]) if n in seeds]
    order += [n for n in seeds if n not in order]
    widths = dict(widths or {})
    widths.setdefault(info["sw"], sw_width)
    c_px = clearance / h
    min_w = max(0.2, float(getattr(board.rules, "track_min", 0.0) or 0.0)) if board.rules else 0.25

    def route_all(order):
        trees, notes = {}, dict(unreached={}, forced_vias=[], order=list(order), narrowed=0)
        for n in order:
            others = foe.copy()
            for m in seeds:
                if m != n:
                    others |= seeds[m]
            for m, t in trees.items():
                others |= t
            w0 = float(widths.get(n, max(0.3, sw_width)))
            fill_ok = inR & ~_dilate(others, c_px)
            comps = _components(seeds[n])
            tree = comps[0].copy() if comps else np.zeros((ny, nx), bool)
            left = comps[1:]
            while left:
                best = None
                # the net's width first; narrower (down to the board's minimum track) only where it does not fit
                for w in sorted({w0, max(min_w, w0 * 0.6), min_w}, reverse=True):
                    centre_ok = inR & ~_dilate(others, c_px + w / 2 / h)
                    for k, comp in enumerate(left):
                        path = _route(centre_ok, tree, comp)
                        if path is not None and (best is None or path.sum() < best[1].sum()):
                            best = (k, path, w)
                    if best is not None:
                        break
                if best is None:
                    break
                k, path, w = best
                notes["narrowed"] += int(w < w0)
                tree |= (_dilate(path, w / 2 / h) & (fill_ok | seeds[n])) | left[k]
                left.pop(k)
            for comp in left:
                if n in plane_nets:
                    # a via beside the piece: the nearest pixel where a via disk fits in free space touching it
                    room = fill_ok & ~_dilate(~fill_ok, via_r / h)
                    near = _dilate(comp, (via_r + 0.3) / h) & room
                    ys, xs = np.nonzero(near)
                    q = None
                    if len(xs):
                        cy, cx = np.mean(np.nonzero(comp)[0]), np.mean(np.nonzero(comp)[1])
                        for qq in np.argsort((ys - cy) ** 2 + (xs - cx) ** 2):
                            vx, vy = x0 + (xs[qq] + 0.5) * h, y0 + (ys[qq] + 0.5) * h
                            if (via_check is None or via_check.get(n) is None or via_check[n].ok(vx, vy)) and \
                                    all(math.dist((vx, vy), (fx, fy)) >= 2 * via_r for _n, fx, fy in notes["forced_vias"]):
                                q = int(qq)
                                break
                    if q is not None:
                        notes["forced_vias"].append((n, vx, vy))
                        disk = np.zeros((ny, nx), bool)
                        disk[ys[q], xs[q]] = True
                        tree |= comp | (_dilate(disk, via_r / h) & (fill_ok | comp))
                        continue
                notes["unreached"][n] = notes["unreached"].get(n, 0) + 1
                tree |= comp
            trees[n] = tree
        return trees, notes

    # route orders: the switch node always first (shortest, narrowest); nets that can fall back to a via to their
    # plane go after those that cannot; the first order that connects every net is kept, else the one leaving the
    # fewest pieces unreached
    base = [n for n in order if n != info["sw"]]
    cands = [order]
    late = [n for n in base if n in plane_nets]
    alt = [info["sw"]] + [n for n in base if n not in plane_nets] + late if info["sw"] in seeds else \
        [n for n in base if n not in plane_nets] + late
    if alt != order:
        cands.append(alt)
    best = None
    for o in cands:
        trees, notes = route_all(o)
        k = sum(notes["unreached"].values())
        if best is None or k < best[0]:
            best = (k, trees, notes, o)
        if k == 0:
            break
    _k, trees, notes, order = best
    # pour: geodesic nearest tree, a clearance band between nets, the switch node kept to its corridor
    pour_nets = [n for n in order if n != info["sw"]]
    blocked = foe | trees.get(info["sw"], np.zeros((ny, nx), bool))
    D = {}
    for n in pour_nets:
        others = blocked.copy()
        for m in order:
            if m != n:
                others |= seeds[m] | trees[m]
        ok = inR & ~_dilate(others, c_px)
        D[n] = _geodesic(ok, trees[n]) * h - float(weights.get(n, 0.0))
    out = {}
    for n in order:
        m = trees[n].copy()
        if n in D:
            dn = D[n]
            rest = np.min(np.stack([D[k] for k in D if k != n]), axis=0) if len(D) > 1 else np.full(dn.shape, np.inf)
            m |= np.isfinite(dn) & (dn + clearance <= rest)
        g = _mask_polys(m & inR, x0, y0, h)
        if g is not None and not g.is_empty:
            out[n] = g.buffer(0)
    return out, notes


class ViaCheck:
    """Where a through via of `net` may go: its pad keeps `clearance` from every other net's copper on every copper
    layer (tracks, pads, vias), its hole keeps the board's hole clearance from every hole and from other nets' pads,
    and it stays inside the outline less the edge clearance. Items in `removed` (uuids the cut deletes) do not count."""

    def __init__(self, board, net, size, drill, clearance, removed=()):
        from shapely.geometry import LineString, Point
        from shapely.ops import unary_union
        from shapely.prepared import prep
        from haslam.route.critical_recheck import pad_poly
        removed = set(removed)
        r = board.rules
        self.size, self.drill = size, drill
        self.clr = clearance
        self.hclr = max(clearance, float(getattr(r, "hole_clearance", 0.0) or 0.0) if r else 0.0,
                        float(getattr(r, "hole_to_hole", 0.0) or 0.0) if r else 0.0)
        cu, holes = [], []
        for t in board.tracks:
            if t.net != net and t.uuid not in removed:
                cu.append(LineString([t.start, t.end]).buffer(t.width / 2))
        for v in board.vias:
            if v.uuid in removed:
                continue
            holes.append(Point(v.x, v.y).buffer(v.drill / 2))
            if v.net != net:
                cu.append(Point(v.x, v.y).buffer(v.size / 2))
        for fp in board.footprints:
            for p in fp.pads:
                if p.drill:
                    holes.append(Point(p.x, p.y).buffer(p.drill / 2))
                if p.net == net:
                    continue
                for L in (board.stackup.copper if board.stackup else ("F.Cu", "B.Cu")):
                    if L in (p.layers or []) or any("*" in x for x in p.layers or []):
                        cu.append(pad_poly(fp, p, L))
        for n, by_layer in (board.copper or {}).items():
            if n != net:
                for gs in (by_layer or {}).values():
                    cu += list(gs)
        for k in board.keepouts:                     # rule areas that keep out vias
            if k.vias and k.outline is not None:
                cu.append(k.outline)
        self.cu = prep(unary_union(cu)) if cu else None
        self.holes = prep(unary_union(holes)) if holes else None
        edge = float(getattr(r, "edge_clearance", 0.0) or 0.0) if r else 0.0
        self.inside = prep(unary_union(board.outline).buffer(-max(edge, 0.3))) if board.outline else None

    def ok(self, x, y):
        from shapely.geometry import Point
        p = Point(x, y)
        if self.inside is not None and not self.inside.contains(p.buffer(self.size / 2)):
            return False
        if self.cu is not None and self.cu.intersects(p.buffer(self.size / 2 + self.clr)):
            return False
        if self.holes is not None and self.holes.intersects(p.buffer(self.drill / 2 + self.hclr)):
            return False
        return True


def ground_vias(board, info, gnd_geom, n_vias, size, drill, clearance, check=None, taken=()):
    """Up to n_vias via centres in the ground pour, nearest first to the loop's ground terminals, each passing
    `check` (ViaCheck) and spaced from `taken` ones."""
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
        if check is not None and not check.ok(x, y):
            continue
        if all(math.dist((x, y), c) >= pitch for c in list(chosen) + list(taken)):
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


def synthesize(src, dst, cell, margin=1.0, sw_width=None, n_vias=8, weights=None, grid=0.05, board=None, fills="kicad",
               keep_nets=()):
    """Write `dst` = `src` with the stage of `cell` re-drawn. Returns a record of what was cut and added."""
    from haslam.board.kicad_file import load
    from haslam.route.critical_write import append_items, edit, new_uuid
    b = board or load(src)
    info = stage_info(b, cell)
    R = region_of(b, info, margin)
    if fills == "kicad":                      # the board's own zone fills (pcbnew refill)
        from haslam.route.critical_recheck import fills_of
        fills = fills_of(str(src))
    rm_t, rm_v, rm_z, kept = cut_plan(b, info, R, fills, keep_nets)
    if sw_width is None:
        sw_pads = _net_pads(b, info, info["sw"], R)
        sw_width = min([min(pp.bounds[2] - pp.bounds[0], pp.bounds[3] - pp.bounds[1]) for _f, _p, pp in sw_pads]
                       or [1.0])      # the narrowest switch-node terminal (the IC's SW pin)
    size, drill, clr = _via_spec(b, info["gnd"])
    L = info["layer"]
    planes = {z.net for z in b.zones if z.net and any(l != L for l in (z.layers or []))}
    checks = {n: ViaCheck(b, n, size, drill, clr, removed=rm_t + rm_v) for n in planes if n in info["nets"]}
    parts, notes = partition(b, info, R, kept, sw_width, weights or {}, grid, clearance=clr, plane_nets=planes,
                             via_r=size / 2 + clr, via_check=checks, fills=fills)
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
    forced = [(n, x, y) for n, x, y in notes["forced_vias"]]
    gchk = checks.get(info["gnd"]) or ViaCheck(b, info["gnd"], size, drill, clr, removed=rm_t + rm_v)
    gv = ground_vias(b, info, parts.get(info["gnd"]), n_vias, size, drill, clr, check=gchk,
                     taken=[(fx, fy) for _n, fx, fy in forced])
    vias = [(n, x, y, size, drill, new_uuid(), False) for n, x, y in forced]
    vias += [(info["gnd"], x, y, size, drill, new_uuid(), False) for x, y in gv]
    tmp = Path(str(dst) + ".cut.kicad_pcb")
    edit(src, tmp, remove=rm_t + rm_v)
    _remove_zones(tmp, tmp, rm_z)
    append_items(tmp, dst, vias=vias, zones=zones)
    tmp.unlink(missing_ok=True)
    return dict(cell=cell.get("id"), layer=L, region_mm2=round(R.area, 2), removed=dict(tracks=len(rm_t),
                vias=len(rm_v), zones=len(rm_z)), added=dict(zones=len(zones), vias=len(vias)),
                params=dict(margin=margin, sw_width=round(sw_width, 3), n_vias=n_vias, weights=weights or {},
                            grid=grid),
                area_mm2={n: round(g.area, 2) for n, g in parts.items()},
                unreached=notes["unreached"], forced_vias=len(forced), kept_human_nets=sorted(keep_nets or ()))
