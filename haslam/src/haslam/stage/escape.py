# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Escape of a pad through the copper around it (PST4 through-nets, docs/topics/architecture/power-stage-synthesis.md).

A held power stage (its pours, its via array, its parts' pads) is fixed copper for every later step. A controller's
small-signal pin (bootstrap, feedback, VCC, enable, ...) is connected afterwards, by a track of its net class's
width that keeps KiCad's clearance from every other net's copper. Whether that is still possible is geometry, and
this module answers it, the same way for a delivered board (the diagnosis, tools/research/power/stage_escape.py) and
for a stage being synthesized (haslam.stage.copper, `escapes`):

    obstacles(board, fills, net, window)   -> {layer: [(kind, object, clearance, geometry)]}: other nets' copper
    reach(obst, start, w, via, window, ...) -> where a track's centre line can go from `start`

A track's centre line may be where it is at least clearance + w / 2 from every obstacle on its layer (clearance: the
larger of the two nets' KiCad clearances, haslam.stage.copper.net_clearance) and at least w / 2 + the edge clearance
inside the outline. A via may be where a disc of its size keeps the clearance on every copper layer it passes and
its hole keeps the hole clearance; it joins the layers. The raster errs toward "blocked" by half a pixel diagonal
(a gap is called open only when it is open); `grid` is a resolution, not a rule.
"""
import math

import numpy as np


def _spec(board, net):
    from .copper import _track_spec, _via_spec
    w, _c = _track_spec(board, net)
    size, drill, _c2 = _via_spec(board, net)
    return w, size, drill


def _on(p, layer):
    return layer in (p.layers or []) or any("*" in x for x in p.layers or [])


def obstacles(board, fills, net, window, layers=None, *, allow_vip=True, via_spec=None):
    """Copper a track of `net` must keep clear of, per copper layer, inside `window` (a shapely geometry):
    {layer: [(kind, obj, clearance_mm, geometry)]}; kind in pad (obj = (footprint, pad)), track, via, fill (obj = net
    name; KiCad's fill, `fills` as haslam.route.critical_recheck.fills_of gives it), copper (board-level copper shapes
    and no-net footprint copper), wire_keepout and via_keepout (rule areas; and with `allow_vip` not True, obj = the
    pad, the SMD pads of `net` itself), hole (obj = (x, y, drill): the hole clearance applies, on every layer).
    `allow_vip`: may a via of `net` go in the net's own SMD pads (haslam.stage.assembly.permissions)? True (the
    design's via_in_pad "warn" or "allow"), False ("forbid"), or {(ref, pad, net): approval}: only in the approved
    pads, for a via of `via_spec` (size, drill) the approval accepts."""
    from shapely.geometry import Point
    from haslam.route.critical_recheck import pad_poly
    from .copper import _track_geom, footprint_copper, margin_edges, net_clearance
    cu = list(board.stackup.copper) if board.stackup else ["F.Cu", "B.Cu"]
    layers = [l for l in cu if layers is None or l in layers]
    own = net_clearance(board, net)
    r = board.rules
    hole_clr = float(getattr(r, "hole_clearance", 0.0) or 0.0) if r else 0.0
    out = {l: [] for l in layers}
    for fp in board.footprints:
        for p in fp.pads:
            if p.net == net and net:
                # a track starts on the net's own pad; a via lands off it unless the via-in-pad policy admits it
                allowed = allow_vip is True
                if isinstance(allow_vip, dict) and via_spec:
                    from .assembly import accepts
                    rule = allow_vip.get((fp.ref, p.number, p.net))
                    allowed = rule and accepts(rule, *via_spec)
                if not allowed and not p.drill:
                    for l in layers:
                        if _on(p, l):
                            geom = pad_poly(fp, p, l)
                            if geom.intersects(window):
                                out[l].append(("via_keepout", p, 0.0, geom))
                continue
            c = max(own, net_clearance(board, p.net, getattr(p, "clearance", 0.0)))
            for l in layers:
                if _on(p, l):
                    g = pad_poly(fp, p, l)
                    if g.intersects(window):
                        out[l].append(("pad", (fp, p), c, g))
            if p.drill and Point(p.x, p.y).buffer(p.drill / 2).intersects(window):
                for l in layers:
                    out[l].append(("hole", (p.x, p.y, p.drill), max(hole_clr, 0.0),
                                   Point(p.x, p.y).buffer(max(p.slot or (p.drill,)) / 2 if p.slot else p.drill / 2)))
    for t in board.tracks:
        if t.net != net and t.layer in out:
            g = _track_geom(t)
            if g.intersects(window):
                out[t.layer].append(("track", t, max(own, net_clearance(board, t.net)), g))
    for v in board.vias:
        if v.net == net:
            continue
        g = Point(v.x, v.y).buffer(v.size / 2)
        if g.intersects(window):
            for l in layers:
                if not v.layers or l in v.layers or v.type == "through":
                    out[l].append(("via", v, max(own, net_clearance(board, v.net)), g))
    for n, by_layer in (fills or {}).items():
        if n == net:
            continue
        c = max(own, net_clearance(board, n))
        for l in layers:
            for g in (by_layer or {}).get(l) or []:
                if g.intersects(window):
                    out[l].append(("fill", n, c, g))
    for n, by_layer in (board.copper or {}).items():
        if n == net and net:
            continue
        for l in layers:
            for g in (by_layer or {}).get(l) or []:
                if g.intersects(window):
                    out[l].append(("copper", n, max(own, net_clearance(board, n)), g))
    me = margin_edges(board)
    for l in layers:
        for g in footprint_copper(board, l):
            if g.intersects(window):
                out[l].append(("copper", "", own, g))
        for k in board.keepouts:
            if (k.tracks or k.vias) and k.outline is not None and k.outline.intersects(window) and \
                    (not k.layers or l in k.layers or any("*" in x for x in k.layers)):
                if k.tracks:
                    out[l].append(("wire_keepout", k, 0.0, k.outline))
                if k.vias:
                    out[l].append(("via_keepout", k, 0.0, k.outline))
        if me is not None and me.intersects(window):
            out[l].append(("copper", "margin", own, me))
    return out


def inside(board, window):
    """Where copper may be: the outline less KiCad's copper-to-edge clearance (None: no outline, no bound)."""
    from shapely.ops import unary_union
    if not board.outline:
        return None
    edge = float(getattr(board.rules, "edge_clearance", 0.0) or 0.0) if board.rules else 0.0
    return unary_union(board.outline).buffer(-edge).intersection(window)


class Raster:
    """Pixel raster over a window's bounds."""

    def __init__(self, window, grid, *, segment_guard=False):
        self.segment_guard = segment_guard
        self.x0, self.y0, x1, y1 = window.bounds
        self.h = grid
        self.nx = max(1, int(math.ceil((x1 - self.x0) / grid)))
        self.ny = max(1, int(math.ceil((y1 - self.y0) / grid)))

    def mask(self, geom):
        from .copper import _rasterize
        if geom is None or geom.is_empty:
            return np.zeros((self.ny, self.nx), bool)
        return _rasterize(geom, self.x0, self.y0, self.nx, self.ny, self.h)

    def near(self, geoms, d):
        """Pixels whose centre is surely or possibly within d of the geometries (half a pixel diagonal added)."""
        from shapely.ops import unary_union
        from .copper import _dilate
        if not geoms:
            return np.zeros((self.ny, self.nx), bool)
        copper = unary_union(geoms)
        if self.segment_guard:
            # For an edge of length <= sqrt(2) h, the nearest endpoint to a
            # perpendicular projection on the edge is at most h / sqrt(2) away.
            # Compensate for the inscribed chords of Shapely's 16-segment quadrant.
            return self.mask(copper.buffer(math.hypot(d, self.h / math.sqrt(2)) / math.cos(math.pi / 64)
                                           + .000002, resolution=16))
        m = self.mask(copper)
        # a geometry thinner than a pixel can miss every centre: its outline's pixels count too
        return _dilate(m, d / self.h + 0.71) | self.mask(copper.buffer(d))

    def polys(self, mask):
        from .copper import _mask_polys
        return _mask_polys(mask, self.x0, self.y0, self.h)


def _masks(R, obst, start, w, via, bounds, drop, hole_clearance, extra):
    """({layer: where a centre line may be}, where a via centre may be or None) on raster R."""
    layers = list(obst)
    ok_t, ok_v = {}, None
    if via is not None:
        ok_v = R.mask(bounds.buffer(-via[0] / 2)) if bounds is not None else np.ones((R.ny, R.nx), bool)
    in_bounds = {}
    for l in layers:
        width = w[l] if isinstance(w, dict) else w
        if width not in in_bounds:
            in_bounds[width] = R.mask(bounds.buffer(-width / 2)) if bounds is not None else np.ones((R.ny, R.nx), bool)
        items = [(k, o, c, g) for k, o, c, g in obst[l] if not (drop and drop(k, o, l))]
        items += [("extra", None, c, g) for c, g in (extra or {}).get(l) or []]
        by_c = {}
        for k, _o, c, g in items:
            kind = k if k in ("hole", "wire_keepout", "via_keepout") else "copper"
            by_c.setdefault((kind, round(c, 4)), []).append(g)
        bt = np.zeros((R.ny, R.nx), bool)
        bv = np.zeros((R.ny, R.nx), bool)
        for (kind, c), gs in by_c.items():
            if kind == "hole":      # a hole: KiCad's hole clearance from copper
                c = max(c, hole_clearance)
            if kind != "via_keepout":
                bt |= R.near(gs, c + width / 2)
            if via is not None and kind != "wire_keepout":
                bv |= R.near(gs, c + via[0] / 2)
        s = R.mask(start.get(l)) if start.get(l) is not None else np.zeros((R.ny, R.nx), bool)
        ok_t[l] = (in_bounds[width] & ~bt) | s
        if via is not None:
            ok_v &= ~bv
    return ok_t, ok_v


def reach(obst, start, w, window, via=None, grid=0.05, bounds=None, drop=None, hole_clearance=0.0, extra=None):
    """Where the centre line of a track `w` wide can go from `start`.

    obst: obstacles(...) (or the same shape). start: {layer: geometry} of the net's own copper to leave from (the pad).
    via: (size, drill) of the net's via, None for no layer change. bounds: geometry copper must stay inside (inside()).
    drop(kind, obj, layer) -> True leaves an obstacle out (attribution: what opens when this is not there).
    extra: {layer: [(clearance, geometry)]} added obstacles.
    Returns dict(raster, free={layer: mask of centre-line positions reached}, on_layer={layer: mask reached without
    any via}, via_sites=mask of via centres reached (None without `via`))."""
    from scipy.ndimage import label
    R = Raster(window, grid)
    layers = list(obst)
    ok_t, ok_v = _masks(R, obst, start, w, via, bounds, drop, hole_clearance, extra)
    labs = {l: label(ok_t[l], structure=np.ones((3, 3)))[0] for l in layers}
    free = {l: np.zeros((R.ny, R.nx), bool) for l in layers}
    for l in layers:
        if start.get(l) is None:
            continue
        s = R.mask(start[l])
        ids = np.unique(labs[l][s & ok_t[l]])
        free[l] = np.isin(labs[l], ids[ids > 0])
    on_layer = {l: m.copy() for l, m in free.items()}
    sites = None
    if via is not None:
        sites = np.zeros((R.ny, R.nx), bool)
        while True:
            now = np.zeros((R.ny, R.nx), bool)
            for l in layers:
                now |= free[l] & ok_v
            if not (now & ~sites).any():
                break
            sites = now
            for l in layers:
                ids = np.unique(labs[l][sites & ok_t[l]])
                free[l] |= np.isin(labs[l], ids[ids > 0])
    return dict(raster=R, free=free, on_layer=on_layer, via_sites=sites)


def reaches(res, goal, on_layer=False):
    """Layers on which the reach `res` touches `goal` ({layer: geometry}, or one geometry for every layer): a list.
    A goal is touched when a centre-line position lies within it (the goal's own copper, or the area beyond a
    boundary)."""
    R = res["raster"]
    out = []
    for l, m in (res["on_layer"] if on_layer else res["free"]).items():
        g = goal.get(l) if isinstance(goal, dict) else goal
        if g is not None and not g.is_empty and (m & R.mask(g)).any():
            out.append(l)
    return out


def pad_start(fp, pad, layers):
    from haslam.route.critical_recheck import pad_poly
    return {l: pad_poly(fp, pad, l) for l in layers if _on(pad, l)}


def pin_escapes(board, fills, fp, pad, region, grid=0.05, margin=None, drop=None, extra=None, allow_vip=True):
    """Can `pad` (of the part `fp`) still be connected from outside `region` (the stage's extent: its parts and held
    copper)? The track of the pad's net at its class width, and one of its vias, against everything on the board.
    Returns dict(net, w, via, on_layer=[layers reached beyond the region without a via], any=[layers reached with
    vias], res=reach result, window). `allow_vip`: the via-in-pad policy (obstacles)."""
    w, vsize, vdrill = _spec(board, pad.net)
    from .copper import net_clearance
    clr = net_clearance(board, pad.net)
    m = margin if margin is not None else 2 * (clr + max(w, vsize))      # room to stand clear beyond the region
    window = region.buffer(m, join_style=2).envelope
    cu = list(board.stackup.copper) if board.stackup else ["F.Cu", "B.Cu"]
    obst = obstacles(board, fills, pad.net, window, allow_vip=allow_vip, via_spec=(vsize, vdrill))
    r = board.rules
    res = reach(obst, pad_start(fp, pad, cu), w, window, via=(vsize, vdrill), grid=grid, bounds=inside(board, window),
                drop=drop, hole_clearance=float(getattr(r, "hole_clearance", 0.0) or 0.0) if r else 0.0, extra=extra)
    beyond = window.difference(region.buffer(clr + w / 2, join_style=2))
    return dict(net=pad.net, w=w, via=(vsize, vdrill), clearance=clr, on_layer=reaches(res, beyond, on_layer=True),
                any=reaches(res, beyond), res=res, window=window)


# ----------------------------------------------------------------------------- channels (PST4 through-nets)
SLACK_PX = 0.5       # raster pixels a reserved channel is widened by on each side (resolution, not a rule): the
#                      pours' edges are drawn on the raster and can lie half a pixel inside their clearance band
def signal_pads(board, info, held=None, *, all_named=False):
    """{net: [(footprint, pad)]}: the stage members' pads on nets the stage does not carry (bootstrap, feedback,
    VCC, enable, gate, ...). A pad KiCad names unconnected (a net of one pad) is not one. `held` (footprint uuids):
    only the pads of these members (the parts a module holds in place: its anchor and slots; a member the board's
    placer places again is where the placer puts it, and no room is kept to where it stands now)."""
    stage = set(info["nets"])
    out = {}
    for fp in info["fps"]:
        if held is not None and fp.uuid not in held:
            continue
        for p in fp.pads:
            if p.net and p.net not in stage and (all_named or not p.net.startswith("unconnected-")):
                out.setdefault(p.net, []).append((fp, p))
    return out


def net_tree(board, info, net, R=None, grid=0.05):
    """The copper a stage net needs between its members' pads on the stage layer, at the width of its narrowest pad:
    with the stage region `R`, the shortest tree that keeps the net's clearance from the other nets' pads (a pin under
    the body leaves at its end, not through its neighbours); without, straight lines between the pads' centres
    (Prim). With the pads themselves; None for a net with no pad there."""
    from shapely.geometry import LineString, MultiPoint
    from shapely.ops import unary_union
    from haslam.route.critical_recheck import pad_poly
    L = info["layer"]
    gs = []
    sw = [(fp, p) for fp in info["fps"] for p in fp.pads if p.net == net and net and _on(p, L)]
    if len(sw) > 1:
        polys = [pad_poly(fp, p, L) for fp, p in sw]
        wd = min(min(g.bounds[2] - g.bounds[0], g.bounds[3] - g.bounds[1]) for g in polys)
        pts = [g.centroid for g in polys]
        routed = False
        if R is not None:
            from .copper import _route_many, net_clearance
            win = R.buffer(wd, join_style=2).envelope
            Rr = Raster(win, grid)
            clr = net_clearance(board, net)
            foes = [pad_poly(fp, p, L) for fp in board.footprints for p in fp.pads if p.net != net and _on(p, L)]
            foes = [g for g in foes if g.intersects(win)]
            allowed = ~Rr.near(foes, clr + wd / 2)
            masks = [Rr.mask(g) for g in polys]
            tree, left, path_all = masks[0].copy(), list(range(1, len(masks))), np.zeros_like(masks[0])
            routed = True
            while left:
                got = zip(left, _route_many(allowed, tree, [masks[k] for k in left]))
                got = [(k, pth) for k, pth in got if pth is not None]
                if not got:
                    routed = False
                    break
                k, pth = min(got, key=lambda t: int(t[1].sum()))
                path_all |= pth
                tree |= pth | masks[k]
                left.remove(k)
            if routed and path_all.any():
                from .copper import _dilate
                g = Rr.polys(_dilate(path_all, wd / 2 / grid))
                if g is not None:
                    gs.append(g)
        if not routed:
            tree, left = [0], list(range(1, len(pts)))
            while left:                                   # Prim: the shortest tree of the pads' centres
                i, j = min(((i, j) for i in tree for j in left), key=lambda ij: pts[ij[0]].distance(pts[ij[1]]))
                gs.append(LineString([pts[i], pts[j]]).buffer(wd / 2))
                tree.append(j)
                left.remove(j)
        gs += polys
    elif sw:
        gs.append(MultiPoint([pad_poly(*sw[0], L).centroid]).buffer(0))
    gs = [g for g in gs if not g.is_empty]
    return unary_union(gs) if gs else None


def priced_area(board, info, R=None, grid=0.05, nets=None):
    """Where a channel is taken only when no other way exists (PST4: never on the reference layer under the hot loop,
    never over the switch node, never between the pads a stage net must join), on the stage's layer: the copper the
    commutation current takes between two parts of the loop (for each two consecutive terminals of the loop on
    different parts, the hull of their pads: input capacitor to the switch's input pins, its ground pins back to the
    capacitor; inside a part the current is in the part), the switch node's tree between its pads and, for each stage
    net in `nets`, its tree too (net_tree: a channel across it splits that net's pour; the synthesis names the nets
    a first try left split, haslam.stage.copper.synthesize_stage)."""
    from shapely.ops import unary_union
    from haslam.route.critical_recheck import pad_poly
    L = info["layer"]
    gs = []
    loop = [(fp, [p for p in ps if _on(p, L)]) for fp, ps in info.get("loop") or []]
    loop = [(fp, ps) for fp, ps in loop if ps]
    for i, (fa, pa) in enumerate(loop):
        fb, pb = loop[(i + 1) % len(loop)]
        if fa is fb or len(loop) < 2:
            continue
        gs.append(unary_union([pad_poly(fa, p, L) for p in pa] + [pad_poly(fb, p, L) for p in pb]).convex_hull)
    if not loop:                                   # no loop order known: the hull of every terminal
        hot = [pad_poly(fp, p, L) for fp, p in info.get("terms") or [] if _on(p, L)]
        if hot:
            gs.append(unary_union(hot).convex_hull)
    for n in dict.fromkeys([info.get("sw")] + list(nets or ())):
        t = net_tree(board, info, n, R, grid)
        if t is not None:
            gs.append(t)
    gs = [g for g in gs if not g.is_empty]
    return unary_union(gs) if gs else None


def _grid3(ok_t, ok_v, cost, via_cost):
    """Graph over (layer, pixel): 8-connected within a layer (an edge weighs its length times the mean of `cost`
    [layer] over its pixels), layers joined at via sites (weight via_cost times the pixel's larger cost). Returns (csr, offsets, idx per
    layer, flat per layer)."""
    from scipy.sparse import coo_matrix
    from .copper import _graph
    layers = list(ok_t)
    rows, cols, ws, idxs, flats, offs = [], [], [], [], [], [0]
    for l in layers:
        G, flat, idx = _graph(ok_t[l], cost[l])
        edges = G.tocoo(copy=False)
        end = offs[-1] + len(flat)
        dtype = np.int64 if end > np.iinfo(np.int32).max else edges.row.dtype
        rows.append(np.add(edges.row, offs[-1], dtype=dtype))
        cols.append(np.add(edges.col, offs[-1], dtype=dtype))
        ws.append(edges.data)
        idxs.append(idx)
        flats.append(flat)
        offs.append(end)
    n = offs[-1]
    if not n:
        return coo_matrix((0, 0)).tocsr(), offs, idxs, flats
    if ok_v is not None:
        for i in range(len(layers)):
            for j in range(i + 1, len(layers)):
                m = ok_v & (idxs[i] >= 0) & (idxs[j] >= 0)
                a, b = idxs[i][m] + offs[i], idxs[j][m] + offs[j]
                wv = via_cost * np.maximum(cost[layers[i]][m], cost[layers[j]][m])
                rows += [a, b]
                cols += [b, a]
                ws += [wv, wv]
    G = coo_matrix((np.concatenate(ws), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n)).tocsr()
    return G, offs, idxs, flats


def _approach_cost(targets, offsets, flats, raster, center, hint):
    """Extra exit cost in target order, using flat raster indices in bulk."""
    layer = np.searchsorted(offsets, targets, side="right") - 1
    cells = np.empty_like(targets)
    for i, flat in enumerate(flats):
        on_layer = layer == i
        cells[on_layer] = flat[targets[on_layer] - offsets[i]]
    iy, ix = np.divmod(cells, raster.nx)
    x = raster.x0 + (ix + 0.5) * raster.h - center[0]
    y = raster.y0 + (iy + 0.5) * raster.h - center[1]
    projected = x * hint[0] + y * hint[1]
    return 2 * (projected.max() - projected) / raster.h


def layer_height(board, layer):
    """Dielectric height (mm) from `layer` to the nearest other copper layer (its reference); the board's thickness
    on a one-layer board."""
    st = board.stackup
    if st is None or not st.copper or layer not in st.copper or len(st.copper) < 2:
        return float(getattr(st, "thickness", None) or 1.6)
    i = st.copper.index(layer)
    gs = [st.gaps[j] for j in (i - 1, i) if 0 <= j < len(st.gaps)]
    return float(min(gs)) if gs else float(st.thickness)


def _current_width(board, current_a, layer):
    if not current_a:
        return 0.0
    from haslam.route.critical_modules import DT_MAX_K
    from haslam.route.critical_physics import track_width

    st = board.stackup
    i = st.copper.index(layer) if st and layer in st.copper else 0
    t = float(st.cu_thickness[i]) if st and i < len(st.cu_thickness) else 0.035
    internal = bool(st and 0 < i < len(st.copper) - 1)
    return track_width(abs(float(current_a)), dT=DT_MAX_K, t_mm=t, internal=internal)


def lane_width(board, net, current_a=None, layer=None):
    """Escape width (mm) for the specified layer, or the front layer by default."""
    return max(_spec(board, net)[0], _current_width(board, current_a, layer))


def window_margin(board, nets, currents=None, grid=0.05, min_widths=None):
    """How far channels' search window reaches beyond its region R for `nets`, with the shared perimeter's band: the
    widest clearance + max(via size, lane width on any layer) (lane_width at `currents`, at least `min_widths`), then
    four raster pixels, then the perimeter's four more (channels' own window)."""
    from .copper import net_clearance
    cu = list(board.stackup.copper) if board.stackup else ["F.Cu", "B.Cu"]
    m = max((net_clearance(board, n) + max(_spec(board, n)[1], (min_widths or {}).get(n, 0.0),
                                           *(lane_width(board, n, (currents or {}).get(n), l) for l in cu))
             for n in nets), default=0.0)
    return m + 8 * grid


def raster_pitch(board, nets):
    """A search raster's pitch from the rules: half the smallest clearance among `nets` (net_clearance: never below
    the board's minimum). A raster is conservative by up to h / sqrt(2) on each side of an obstacle (Raster's segment
    guard), so at this pitch that margin stays under ~0.35 of the tightest clearance the search has to resolve."""
    from .copper import net_clearance
    c = min((net_clearance(board, n) for n in nets), default=net_clearance(board, ""))
    if c <= 0:
        raise ValueError("no clearance rule to derive a raster pitch from")
    return c / 2


def victim_area(board, info, R=None, grid=0.05):
    """Where a sensitive net's lane (a victim: feedback, sense, compensation, analog; haslam.route.power_copper
    classify) runs only when it has no other way: within the crosstalk distance of the switch node's copper and of
    the inductor (the stage's dv/dt and di/dt aggressors), on every layer. The distance is haslam.route.power_copper's
    victim_gap of the stage layer's dielectric height (its crosstalk budget K = 1 / (1 + (D/h)^2) solved for D)."""
    from shapely.ops import unary_union
    from haslam.route.critical_recheck import pad_poly
    from haslam.route.power_copper import victim_gap
    from haslam.board import transform
    L = info["layer"]
    d = victim_gap(layer_height(board, L))
    gs = [pad_poly(fp, p, L) for fp in info["fps"] for p in fp.pads if p.net == info.get("sw")]
    ind = next((fp for fp in info["fps"] if fp.uuid == info.get("inductor")), None)
    if ind is not None:
        c = transform.courtyard(ind, which="extent")
        gs += list(c) if c else [pad_poly(ind, p, L) for p in ind.pads]
    sw = net_tree(board, info, info.get("sw"), R, grid)      # the switch node's tree between its pads
    if sw is not None:
        gs.append(sw)
    gs = [g for g in gs if g is not None and not g.is_empty]
    return unary_union(gs).buffer(d) if gs else None


def layer_floors(board, nets, layers):
    """Resolve layer and class minima before searching. KiCad still judges the emitted geometry."""
    from .poses import _RuleBook
    from haslam.route.rules import strictest
    book = _RuleBook(board, layers[0])
    widths, gaps = {}, {}
    for net in nets:
        for layer in layers:
            book.layer = layer
            track = book.item("Track", net, width=_spec(board, net)[0])
            widths[net, layer] = board.rules.track_min or _spec(board, net)[0]
            gaps[net, layer] = 0.
            if book.custom:
                for name, target in (("track_width", widths), ("clearance", gaps)):
                    limit = strictest(book.rb, name, track, layer=layer).min
                    target[net, layer] = max(target[net, layer], limit or 0.)
    return widths, gaps


def compact_via(rules, size, drill):
    """Only use a smaller barrel where all manufacturing minima are explicit."""
    if not all((rules.via_min, rules.via_drill_min, rules.annular_min)):
        return size, drill
    d = rules.via_drill_min
    s = max(rules.via_min, d + 2*rules.annular_min)
    return (s, d) if s < size and d <= drill else (size, drill)


def channels(board, info, R, fills=None, grid=0.05, internal=(), removed=(), extra=(), held=None, currents=None,
             victims=(), price_nets=(), soft=(), skip=(), connected=None, copper_price=None, shared_perimeter=False,
             approach=None, allow_vip=True, joint=False, priced=None, pair_gaps=None, min_widths=None, planar=(), compact=False, copper_limit=None):
    """Reserve a way out for every signal pad of the stage's members (signal_pads) before the stage's pours are drawn.

    Each net's pads among the members are joined to each other and, unless the net is `internal` (every pad of it on a
    stage member: bootstrap, an external switch's gate), led beyond the stage region R, by the centre line of a
    track of the net's class width that keeps KiCad's clearance from every other net's copper (pads, staying tracks
    and vias, other nets' pours, rule areas, holes, the edge, and the channels reserved before it), on any copper
    layer, changing layer through the net's via where one fits. Nothing is written: the caller keeps the stage's own
    copper off these lines as it does off another net's track (haslam.stage.copper), so the room stays for the
    router. A net that already has tracks or vias in the region is left alone (it is routed; haslam.stage.copper's
    satellite plan looks after it).

    Which way: the one that takes the least copper from the stage, in mm^2: a track takes (w + 2 clearance) x its
    length on its layer, a via the disc of its size plus clearance on every copper layer. Before that, the length
    inside priced_area on the stage's own layer is minimised (there a channel cuts the hot loop's or the switch
    node's copper): it is crossed only when the pad has no other way. On the other layers the priced area costs its
    copper like anywhere, so a signal that has to cross the switch node changes layer for it instead of going round
    the stage; the record says how far each channel runs there (priced_mm on the stage layer, priced_other_mm under
    or over; no exchange rate between that length and copper is known, and the pose search is what avoids it).

    Lane width: lane_width (the net's class width, or what its current needs, `currents` {net: A}); the stage keeps
    the net's clearance from it on each side. A sensitive net (`victims`, names) also keeps out of victim_area (the
    switch node's copper and the inductor, grown by the crosstalk distance) on every layer where it has another way:
    that length is minimised after the stage-layer priced length and before copper (victim_mm in the record).
    Each net with an exit records its port: where the lane leaves the stage (x, y, layer, w_mm, current_A).

    `skip`: nets given no lane. `soft`: nets laid last (another cell's stage nets: that cell's synthesis draws them).
    `price_nets`: stage nets whose own tree is priced like the switch node's (priced_area).
    `held`: signal_pads' (the members whose pads get a channel; default all).
    `removed`: uuids of tracks and vias the synthesis deletes (no obstacle). `extra`: [(layer or None, geometry)] of
    other copper the synthesis adds first (None: every layer).
    `connected`: optional {net: {layer: geometry}} of already connected copper on a DRC-checked stage. Reserve an
    exit for each of these nets, including power nets, using the existing copper as the source and keeping all
    other nets' fills as obstacles.
    `copper_price`: optional {net: {layer: [geometry]}}: another net's copper (a fill) a lane may cut through, KiCad
    refilling around it. In the search's currency (copper taken, one unit = a track step's band (w + 2 clearance) x
    grid, via_px in the same unit) a step through it costs the band it removes from that copper as well,
    (w + 2 max(clearance, its net's clearance)) / (w_min + 2 clearance) units. An entry (geometry, price) prices a
    step by the caller's own number instead.
    `grid`: the raster pitch; None derives it from the lanes' clearances (raster_pitch).
    `priced`: optional geometry used as priced_area (taken only where no other way exists) instead of the one
    channels derives from `info` (e.g. every cell's hot loop of a multi-cell stage).
    `shared_perimeter`: extend lanes to a common rectangle outside the stage's copper.
    `allow_vip`: the via-in-pad policy for the lanes' vias in their own net's pads (obstacles; True: as any via).
    Returns dict(tracks=[(net, layer, w, a, b)], vias=[(net, x, y, size, drill)], nets=[dict(net, pads, status
    "reserved" | "walled" | "routed", exit, length_mm, vias, priced_mm, walled=[what was not reached])])."""
    from scipy.sparse.csgraph import dijkstra
    from shapely.geometry import LineString, Point
    from shapely.ops import unary_union
    from .copper import _track_geom, net_clearance
    stage = set(info["nets"])
    removed = set(removed or ())
    internal = set(internal or ())
    sig = {n: v for n, v in signal_pads(board, dict(info, nets=[]) if connected is not None else info, held, all_named=joint).items()
           if (connected is None or n in connected) and n not in set(skip or ())}
    if grid is None:
        grid = raster_pitch(board, sig)
    out = dict(tracks=[], vias=[], nets=[], slack=SLACK_PX * grid)
    if not sig:
        return out
    cu = list(board.stackup.copper) if board.stackup else ["F.Cu", "B.Cu"]
    currents = currents or {}
    victims = set(victims or ())
    spec = {n: (*_spec(board, n), net_clearance(board, n)) for n in sig}
    if compact and joint:
        spec = {n: (w, *compact_via(board.rules, size, drill), gap)
                for n, (w, size, drill, gap) in spec.items()}
    if isinstance(allow_vip,dict):
        for n,(w,size,drill,gap) in spec.items():
            dims = {(r["diameter_mm"],r["drill_mm"]) for key,r in allow_vip.items() if key[2]==n}
            if len(dims)==1:
                spec[n] = (w,*next(iter(dims)),gap)
    floors, gaps = layer_floors(board, sig, cu) if joint else ({}, {})
    minimum = {n: {l: max(_current_width(board, currents.get(n), l), (min_widths or {}).get(n, 0.),
                          floors.get((n, l), 0.))
                   for l in cu} for n in sig}
    widths = {n: {l: max(spec[n][0], w) for l, w in minimum[n].items()} for n in sig}
    if compact and joint and connected is None:
        widths = minimum
    m = max(c + max(vs, *widths[n].values()) for n, (_w, vs, _vd, c) in spec.items()) + 4 * grid
    perimeter = R.envelope.buffer(m, join_style=2) if shared_perimeter else None
    window = (R.buffer(m, join_style=2) if perimeter is None else perimeter.buffer(4 * grid)).envelope
    Rr = Raster(window, grid, segment_guard=joint)
    bounds = inside(board, window)
    if copper_limit is not None:
        # Real edge clearance was already applied to the board. This hull
        # constrains copper only, including the swept radius on every layer.
        if not joint or copper_limit.is_empty or not copper_limit.equals(copper_limit.convex_hull):
            raise ValueError("need a convex copper envelope for joint routing")
        limit = copper_limit.buffer(-.0001)  # endpoint serialization
        bounds = limit if bounds is None else bounds.intersection(limit)
    F = priced if priced is not None else None if joint else priced_area(board, info, R, grid, nets=price_nets)
    Fm = Rr.mask(F) if F is not None else np.zeros((Rr.ny, Rr.nx), bool)
    Vm = None
    if victims & set(sig):
        V = victim_area(board, info, R, grid)
        Vm = Rr.mask(V) if V is not None else None
    fills_ = (fills or {}) if connected is not None else {n: v for n, v in (fills or {}).items() if n not in stage}
    hc = float(getattr(board.rules, "hole_clearance", 0.0) or 0.0) if board.rules else 0.0
    edge = R.exterior if hasattr(R, "exterior") else R.convex_hull.exterior
    soft = set(soft or ())          # another cell's stage nets: after every other net (that cell pours them)
    order = sorted(sig, key=lambda n: (n in soft, min(edge.distance(Point(p.x, p.y)) for _f, p in sig[n]), n))
    if planar:
        order.sort(key=lambda n: n not in planar)
    laid = []                                 # (net, layer or None, geometry) of the channels reserved so far

    def route(net):
        rec, t, v = route_w(net, widths[net])
        wmin = float(getattr(board.rules, "track_min", 0.0) or 0.0)
        wn = {l: min(widths[net][l], max(wmin, w)) for l, w in minimum[net].items()}
        if rec["status"] == "walled" and wn != widths[net]:
            rec2, t2, v2 = route_w(net, wn)
            if len(rec2["walled"]) < len(rec["walled"]):
                rec2["necked_mm"] = rec2["w_mm"]
                return rec2, t2, v2
        return rec, t, v

    def route_w(net, w):
        _w0, vs, vd, clr = spec[net]
        pads = sig[net]
        rec = dict(net=net, pads=[f"{fp.ref}.{p.number}" for fp, p in pads], status="reserved",
                   exit=net not in internal, length_mm=0.0, vias=0, priced_mm=0.0, priced_other_mm=0.0, walled=[],
                   w_mm=round(w[info["layer"]], 4), clearance_mm=round(clr, 4), current_A=currents.get(net),
                   victim=net in victims)
        vic = Vm is not None and net in victims
        if vic:
            rec["victim_mm"] = 0.0
        if connected is None and (
            any(t.net == net and t.uuid not in removed and _track_geom(t).intersects(window) for t in board.tracks)
            or any(v.net == net and v.uuid not in removed and window.contains(Point(v.x, v.y)) for v in board.vias)
        ):
            rec["status"] = "routed"
            return rec, [], []
        obst = obstacles(board, fills_, net, window, allow_vip=allow_vip, via_spec=(vs,vd))
        if joint:
            for layer, entries in obst.items():
                obst[layer] = [(k, obj, max(c, gaps[net, layer]) if k in ("pad", "track", "fill", "via", "copper")
                                else c, shape) for k, obj, c, shape in entries]
        ex = {l: [] for l in cu}
        for n2, lay, g in laid:
            for l in cu:
                if lay is None or lay == l:
                    gap = (pair_gaps or {}).get(frozenset((net, n2)), 0.)
                    if joint:
                        # Copper-to-hole and hole-to-hole can bind even when
                        # the edge clearance between both annuli is legal.
                        gap = max(gap, gaps[net, l], gaps[n2, l], hc - (vs-vd)/2)
                        if lay is None:
                            _, size, drill, _ = spec[n2]
                            gap = max(gap, hc - (size-drill)/2,
                                      (board.rules.hole_to_hole or 0.) - (size-drill+vs-vd)/2)
                    ex[l].append((max(clr, net_clearance(board, n2), gap), g))
        for lay, g in extra or ():
            for l in cu:
                if lay is None or lay == l:
                    ex[l].append((clr, g))
        start = {}
        for fp, p in pads:
            for l, g in pad_start(fp, p, cu).items():
                start[l] = g if l not in start else start[l].union(g)
        ok_t, ok_v = _masks(Rr, obst, {} if joint else start, w, (vs, vd), bounds,
                            lambda k, o, l: getattr(o, "uuid", None) in removed, hc, ex)
        if joint:
            # A via barrel can violate the hole-to-copper clearance even
            # where both copper lands satisfy their netclass constraints.
            if hc > (vs - vd)/2:
                foreign = [g for entries in obst.values() for k, _, _, g in entries
                           if k in ("pad", "track", "fill", "copper")]
                if foreign:
                    ok_v &= ~Rr.near(foreign, hc + vd/2)
            # Same-net PTH holes remain mechanical obstacles.
            hole_gap = board.rules.hole_to_hole or 0.
            holes = [Point(p.x, p.y).buffer(p.drill/2) for f in board.footprints for p in f.pads if p.drill]
            if holes:
                ok_v &= ~Rr.near(holes, hole_gap + vd/2)
        if net in planar:
            ok_v.fill(False)
        n_nodes = sum(int(mk.sum()) for mk in ok_t.values())
        via_px = len(cu) * math.pi * (vs / 2 + clr) ** 2 / ((min(w.values()) + 2 * clr) * grid)
        K = n_nodes * math.sqrt(2) + via_px * len(cu) + 1.0     # above any path's cost outside the priced area
        # in the priced area on the stage's own layer the channel would cut the hot loop's or the switch node's
        # copper, and power current would have to change layer for a signal's sake: the least length there comes
        # before everything. Under or over it on another layer nothing is cut: there the channel costs its copper
        # like anywhere (a signal that must cross the switch node dives under it rather than go round the stage),
        # and the length is reported (priced_other_mm)
        # a sensitive net near the aggressors: after the priced length, before copper (one tier below K)
        if vic:
            Kv = K
            K = Kv * (n_nodes * math.sqrt(2) + via_px * len(cu) + 1.0)
        cost = {l: 1.0 + (K if l == info["layer"] else 0.0) * Fm + (Kv * Vm if vic else 0.0) for l in cu}
        unit = min(w.values()) + 2 * clr            # the band of one track step: the cost unit (as in via_px)
        for n, layers in (copper_price or {}).items():
            if n != net:
                gap = max(clr, net_clearance(board, n))
                for l, regions in layers.items():
                    if l in cost:
                        for region in regions:
                            geometry, price = region if isinstance(region, tuple) else \
                                (region, (w[l] + 2 * gap) / unit)       # the band the lane cuts from that copper
                            cost[l] += price * Rr.mask(geometry.buffer(clr + w[l] / 2))
        implicit = None
        if joint:
            # the joint search's grid (numba, a dependency): it re-reads ok_v, so each via laid below closes the
            # hole-to-hole disc around it for the next branch; _grid3's prebuilt graph could not
            from .wave import grid as implicit
        G, offs, idxs, flats = (implicit or _grid3)(ok_t, ok_v, cost, via_px)

        def nodes(geoms_by_layer):
            ns = []
            for i, l in enumerate(cu):
                g = geoms_by_layer.get(l)
                if g is None or g.is_empty:
                    continue
                k = idxs[i][Rr.mask(g)]
                ns.append(k[k >= 0] + offs[i])
            return np.concatenate(ns) if ns else np.zeros(0, np.int64)

        def where(k):
            i = int(np.searchsorted(offs, k, side="right") - 1)
            f = flats[i][k - offs[i]]
            return i, int(f // Rr.nx), int(f % Rr.nx)

        tree = nodes(pad_start(*pads[0], cu) if connected is None else connected[net])
        goals = ([] if connected is not None else
                 [(f"{fp.ref}.{p.number}", nodes(pad_start(fp, p, cu))) for fp, p in pads[1:]])
        if net not in internal:
            targets = {l: window.difference(
                perimeter if perimeter is not None else R.buffer(clr + w[l] / 2, join_style=2)) for l in cu}
            if copper_limit is not None:
                # Allow contact from inside the perimeter. External approach
                # is verified independently on the actual refill.
                targets = {l: g.union(limit.difference(limit.buffer(-w[l]/2 - 1.5*grid)))
                           for l, g in targets.items()}
                # A zero-length path into a pad face has no trace endpoint
                # for the exported port. Require a real escape edge.
                sources = start if connected is None else connected[net]
                for l, face in sources.items():
                    if l in targets:
                        targets[l] = targets[l].difference(face.buffer(.0001))
            goals.append(("exit", nodes(targets)))
        # Prefer exits facing the external pads. Charge only at the terminal so an
        # approach preference cannot make an otherwise reachable port infeasible.
        exit_cost = None
        if goals and goals[-1][0] == "exit" and (hint := (approach or {}).get(net)):
            targets = goals[-1][1]
            if len(targets):
                exit_cost = _approach_cost(targets, offs, flats, Rr, R.centroid.coords[0], hint)
        tracks, vias = [], []
        while goals and len(tree):
            if implicit:
                best, pred = G(tree, goals, exit_cost)
            else:
                # _grid3 emits both directions, so SciPy need not build a second transpose.
                dist, pred, _s = dijkstra(G, directed=True, indices=tree, min_only=True, return_predecessors=True)
                best = None
                for gi, (name, tg) in enumerate(goals):
                    if len(tg) and np.isfinite(dist[tg]).any():
                        ranked = dist[tg] + exit_cost if name == "exit" and exit_cost is not None else dist[tg]
                        k = tg[np.argmin(ranked)]
                        # pads before the exit (the exit leaves from the joined tree); among pads the nearest
                        key = (name == "exit", dist[k])
                        if best is None or key < best[0]:
                            best = (key, gi, k)
            if best is None:
                break
            _key, gi, k = best
            gname, contact = goals.pop(gi)
            # After a branch touches a terminal, its entire copper face can
            # launch the next branch. A plated pad also joins the other faces.
            # Never confer that property on the disconnected exit target set.
            if joint and gname != "exit":
                tree = np.union1d(tree, contact)
            path = []
            while k >= 0:
                path.append(where(int(k)))
                k = pred[k]
            if gname == "exit":                 # path[0]: the lane's outer end, beyond the stage
                i0, iy0, ix0 = path[0]
                rec["port"] = dict(x=round(Rr.x0 + (ix0 + 0.5) * grid, 4), y=round(Rr.y0 + (iy0 + 0.5) * grid, 4),
                                   layer=cu[i0], w_mm=round(w[cu[i0]], 4), current_A=currents.get(net))
                rec["w_mm"] = rec["port"]["w_mm"]
            tree = np.unique(np.concatenate([tree, np.array([offs[i] + idxs[i][iy, ix] for i, iy, ix in path])]))
            run = []
            for q, (i, iy, ix) in enumerate(path):
                xy = (Rr.x0 + (ix + 0.5) * grid, Rr.y0 + (iy + 0.5) * grid)
                if run and run[0][0] != i:
                    vias.append((net, xy[0], xy[1], vs, vd))
                    rec["vias"] += 1
                    if joint:
                        ok_v &= ~Rr.near([Point(*xy)], vd + hole_gap)
                    _emit(run, net, cu, w[cu[run[0][0]]], grid, tracks, exact=joint)
                    run = []
                run.append((i, xy))
                if q and path[q - 1][0] == i:
                    step = math.dist(xy, (Rr.x0 + (path[q - 1][2] + 0.5) * grid, Rr.y0 + (path[q - 1][1] + 0.5) * grid))
                    rec["length_mm"] += step
                    if Fm[iy, ix] and Fm[path[q - 1][1], path[q - 1][2]] and not _in_start(start, cu[i], xy):
                        rec["priced_mm" if cu[i] == info["layer"] else "priced_other_mm"] += step
                    if vic and Vm[iy, ix] and Vm[path[q - 1][1], path[q - 1][2]] and not _in_start(start, cu[i], xy):
                        rec["victim_mm"] += step
            if run:
                _emit(run, net, cu, w[cu[run[0][0]]], grid, tracks, exact=joint)
        rec["walled"] = [name for name, _tg in goals]
        if rec["walled"]:
            rec["status"] = "walled"
        for kk in ("length_mm", "priced_mm", "priced_other_mm", "victim_mm"):
            if kk in rec:
                rec[kk] = round(rec[kk], 3)
        return rec, tracks, vias

    def run_all(seq):
        laid.clear()
        recs, tr, vi = [], [], []
        for net in seq:
            rec, t, v = route(net)
            recs.append(rec)
            tr += t
            vi += v
            laid.extend((net, lay, LineString([a, b]).buffer(w / 2)) for _n, lay, w, a, b in t)
            laid.extend((net, None, Point(x, y).buffer(sz / 2)) for _n, x, y, sz, _d in v)
        return recs, tr, vi

    recs, tr, vi = run_all(order)
    tried = {tuple(order)}
    trial = recs
    for _ in range(5 if connected is not None or joint else 1):
        bad = [r["net"] for r in trial if r["status"] == "walled"]
        if not bad:
            break
        order = bad + [n for n in order if n not in bad]
        if tuple(order) in tried:
            break
        tried.add(tuple(order))
        trial, tr2, vi2 = run_all(order)
        if sum(len(r["walled"]) for r in trial) < sum(len(r["walled"]) for r in recs):
            recs, tr, vi = trial, tr2, vi2
    out["tracks"], out["vias"], out["nets"] = tr, vi, recs
    return out


def _in_start(start, layer, xy):
    from shapely.geometry import Point
    g = start.get(layer)
    return g is not None and g.contains(Point(xy))


def _emit(run, net, cu, w, grid, tracks, *, exact=False):
    from shapely.geometry import LineString
    if len(run) < 2:
        return
    line = LineString([xy for _i, xy in run])
    cs = list(line.simplify(1e-9 if exact else grid * 0.5).coords) if len(run) > 2 else list(line.coords)
    for a, b in zip(cs[:-1], cs[1:]):
        if math.dist(a, b) > 1e-6:
            tracks.append((net, cu[run[0][0]], w, tuple(a), tuple(b)))


def channel_geoms(ch, layer=None):
    """The reserved channels as the copper the stage keeps clear of: the tracks on `layer` (None: every layer) and
    every via's disc, each grown by the channels' `slack` (SLACK_PX raster pixels: the pours' raster edge; more
    would close the room between two channels of neighbouring pins, where a stage net's own pin must still be
    reached)."""
    from shapely.geometry import LineString, Point
    s = float(ch.get("slack") or 0.0)
    gs = [LineString([a, b]).buffer(w / 2 + s) for _n, lay, w, a, b in ch.get("tracks") or [] if layer in (None, lay)]
    return gs + [Point(x, y).buffer(sz / 2 + s) for _n, x, y, sz, _d in ch.get("vias") or []]


def honoured(board, ch, clearance_of, prefix=None, fills=None):
    """The reserved channels `ch` the board's stage copper does not keep clear of: [dict(net, layer, gap_mm,
    clearance_mm)]. Exact (no raster): each channel line at its own width must be at least the net's clearance from
    every stage-net zone outline (zones named `prefix`..., or every zone of another net), track and via on its
    layer. A channel that is kept clear is a way the router can take; one that is not has been closed.
    `fills` (KiCad's fill of `board`, haslam.route.critical_recheck.fills_of): a zone counts by its fill inside its
    outline (an outline is larger than its copper: KiCad keeps the clearance from other nets' pads in the fill)."""
    from shapely.geometry import LineString, Point
    from shapely.ops import unary_union
    from .copper import _track_geom
    out = []
    by = {}
    for n, lay, w, a, b in ch.get("tracks") or []:
        by.setdefault((n, lay), []).append(LineString([a, b]).buffer(w / 2))
    cu = list(board.stackup.copper) if board.stackup else ["F.Cu", "B.Cu"]
    for n, x, y, sz, _d in ch.get("vias") or []:
        for lay in cu:
            by.setdefault((n, lay), []).append(Point(x, y).buffer(sz / 2))
    from haslam.route.critical_recheck import pad_poly
    for (n, lay), gs in sorted(by.items()):
        # the lane's end inside its own pads is the pad (the raster starts it at the pad's edge pixel, which on a fine
        # pitch reaches into the neighbour's clearance; a track leaves the pad along its own axis)
        own = [pad_poly(fp, p, lay) for fp in board.footprints for p in fp.pads if p.net == n and _on(p, lay)]
        g = unary_union(gs)
        if own:
            g = g.difference(unary_union(own).buffer(clearance_of(n)))
            if g.is_empty:
                continue
        zs = [z for z in board.zones if z.net and z.net != n and z.outline is not None and lay in (z.layers or [])
              and (prefix is None or (z.name or "").startswith(prefix))]
        if fills is not None:
            foes = [f.intersection(z.outline) for z in zs for f in ((fills.get(z.net) or {}).get(lay) or [])
                    if f.intersects(z.outline)]
        else:
            foes = [z.outline for z in zs]
        foes += [_track_geom(t) for t in board.tracks if t.net != n and t.layer == lay]
        foes += [Point(v.x, v.y).buffer(v.size / 2) for v in board.vias if v.net != n]
        foes = [f for f in foes if f.distance(g) < 5.0]
        if not foes:
            continue
        gap = unary_union(foes).distance(g)
        c = clearance_of(n)
        if gap < c - 1e-3:
            out.append(dict(net=n, layer=lay, gap_mm=round(gap, 4), clearance_mm=c))
    return out


def walled(board, fills, info, R, internal=(), grid=0.05, held=None, allow_vip=True):
    """The stage's signal pads that can no longer be connected on `board` as it stands (its real pours in `fills`):
    [dict(net, pad, missing=[pad or "exit"])]. Per net: from its first pad, each other pad of it on a stage member,
    and (unless `internal`) the area beyond the stage region R, must be within reach of a track of the net's class
    width with its via (reach); `allow_vip`: the via-in-pad policy (obstacles)."""
    from shapely.ops import unary_union
    from .copper import net_clearance
    sig = signal_pads(board, info, held)
    cu = list(board.stackup.copper) if board.stackup else ["F.Cu", "B.Cu"]
    out = []
    hc = float(getattr(board.rules, "hole_clearance", 0.0) or 0.0) if board.rules else 0.0
    for net, pads in sorted(sig.items()):
        w0, vs, vd = _spec(board, net)
        clr = net_clearance(board, net)
        window = R.buffer(clr + max(w0, vs) + 4 * grid, join_style=2).envelope
        obst = obstacles(board, fills, net, window, allow_vip=allow_vip, via_spec=(vs, vd))
        start = pad_start(*pads[0], cu)
        # at its class width, else necked to the board's legal minimum (as the lanes and the router neck at pins)
        wmin = float(getattr(board.rules, "track_min", 0.0) or 0.0) if board.rules else 0.0
        missing = None
        for w in [w0] + ([wmin] if 0.0 < wmin < w0 - 1e-9 else []):
            res = reach(obst, start, w, window, via=(vs, vd), grid=grid, bounds=inside(board, window),
                        hole_clearance=hc)
            miss = [f"{fp.ref}.{p.number}" for fp, p in pads[1:] if not reaches(res, pad_start(fp, p, cu))]
            if net not in set(internal or ()) and \
                    not reaches(res, window.difference(R.buffer(clr + w / 2, join_style=2))):
                miss.append("exit")
            if missing is None or len(miss) < len(missing):
                missing = miss
            if not missing:
                break
        if missing:
            out.append(dict(net=net, pad=f"{pads[0][0].ref}.{pads[0][1].number}", missing=missing))
    return out
