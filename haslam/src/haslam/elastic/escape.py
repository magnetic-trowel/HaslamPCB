# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A stage module's interface to the board: every pin that must reach the rest of the board leaves the module as copper
of the module, ending in a port just outside it (haslam.elastic.stages calls `escapes` from attach).

Why. A stage is synthesized alone (haslam.stage), where nothing else needs to reach the controller's other pins: its
pours wall in FB, EN, RUN, ILIM, SS, BOOT, VCC and any member pad its copper does not join. The planner then finds
no corridor to them (plan 0 "unrouted"). Here, in the module's own frame, before the board is seen:

- a group is a pad and everything of its net the module's copper joins to it; a group of a net with pins outside the
  module and no port yet gets an escape to the module's edge, and so does each piece of a net with no pin outside that
  the module splits (a bootstrap capacitor away from its pin: a join inside would cross the loop's copper or wrap
  around the module; the planner joins the two ports outside);
- the search runs on a raster (PITCH) of the pad's layer: other nets' pads, the module's vias, earlier escapes and
  other-net stage copper outside the hot loops' keep hulls may be cut at a price per mm (CUT_COST), copper inside a
  hull (the loop's own copper between its terminals) at ten times that (LOOP_CUT_COST: a pin that sits inside the
  hull, e.g. a bootstrap pin between the IC's VIN and SW pins, has no other way out), so a channel goes through a pour
  where it narrows the loop's path least; cells near a loop hull cost more (LOOP_COST within
  LOOP_REACH: exits leave on the side away from the loop), and a sensitive net (feedback, sense, compensation) pays
  SENS_COST near the switch node's copper and the inductor;
- a piece of a net another piece of which already has a port may join that piece inside the module instead
  (whichever is cheaper);
- one multi-source Dijkstra per net (scipy.sparse.csgraph) from a virtual source joined to every cell outside the
  module outline (and to the cells of a joinable piece); its edge to each exit cell is priced by `hint` (a direction per net in the module frame, e.g. where
  the net's other pins were after a seed: exits facing away cost EXIT_COST more);
- the path is drawn as module tracks of the net (TRACK_W; written as real tracks by io.write, `body.module_tracks`),
  the pour copper it crosses is cut back by its clearance, and a port pad (PORT_W square) is put at its outer end.
What finds no path is reported in `body.stage["escape_failed"]` and left to the planner.
"""
from __future__ import annotations

import math
import re

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from .model import ALL, Copper, PadShape

PITCH = 0.1          # mm: raster of the search
TRACK_W = 0.15       # mm: an escape track, at the neck width a 0.5 mm pitch pin row allows with CLEAR on both sides (the
                     # board's own net widths are not known at attach time; a power piece that must escape is rare)
CLEAR = 0.2          # mm: its clearance to other copper
SLACK = 0.1          # mm: added to walls for the raster's error and the drawn path's simplification
PORT_W = 0.4         # mm: the port pad's side
CUT_COST = 40.0      # per mm through another net's stage copper outside a loop hull
LOOP_CUT_COST = 400.0   # per mm through it inside a loop hull (the loop's own copper: only when nothing else exists)
LOOP_COST = 6.0      # per mm at a loop hull, falling to 0 at LOOP_REACH
LOOP_REACH = 2.0
SENS_COST = 6.0      # per mm at the switch node's copper or the inductor, falling to 0 at SENS_REACH
SENS_REACH = 2.0
EXIT_COST = 8.0      # mm equivalent for an exit facing straight away from the hint
MARGIN = 2.5         # mm of raster beyond the module outline
PORT_KEEP = 0.8      # mm: apron around another net's port that an escape keeps clear of
LANE = 0.8           # mm: a pin's own escape lane reaches this far past its end along its axis
SENSITIVE = re.compile(r"(^|[/_])(V?FB|SENSE|SNS|COMP|ISNS|ISENSE|CS[NP]?|VSENSE|ILIM|SS|TRK)\d*($|[/_])", re.I)


def _cells(shape, X, Y):
    return shapely.contains_xy(shape, X, Y) if shape is not None and not shape.is_empty else np.zeros(X.shape, bool)


def _dist(shape, X, Y):
    if shape is None or shape.is_empty:
        return np.full(X.shape, np.inf)
    return shapely.distance(shape, shapely.points(X, Y))


def _groups(body, net, layer):
    """[(pad indices, union of their joined copper on `layer`)] of `net`: pads joined by the module's copper."""
    from .stages import _connected
    pads = [k for k, p in enumerate(body.pads) if p.net == net and not p.port]
    ports = [k for k, p in enumerate(body.pads) if p.net == net and p.port]
    cu = [c for c in body.copper if c.net == net]
    items = [(body.pads[k].shape, set(body.pads[k].layers)) for k in pads + ports]
    items += [(c.shape, set(c.layers)) for c in cu]
    find = _connected(items)
    n = len(pads)
    out = {}
    for i, k in enumerate(pads):
        out.setdefault(find(i), [[], []])[0].append(k)
    for j in range(len(ports)):
        r = find(n + j)
        if r in out:
            out[r].append("port")
    for j, c in enumerate(cu):
        r = find(n + len(ports) + j)
        if r in out and (layer in c.layers or ALL in c.layers):
            out[r][1].append(c.shape)
    return [(v[0], unary_union(v[1]) if v[1] else None, "port" in v) for v in out.values()]


def escapes(body, spec, layer, notes, external, hint=None, tight=False, first=(), limits=None):
    """Escape every group of `body` (module docstring). `external`: nets with pins outside the module. Returns the
    report {escaped, failed, cut_mm2}. Adds port pads, tracks (body.module_tracks, local frame) and their
    Copper, cuts other nets' copper, grows body.outline, extends body.port_closed. `limits`: net -> (min width, max
    width or None, clearance) by the board's rules (io._track_limits): a track is TRACK_W raised to its net's
    minimum (under its maximum), its clearance CLEAR raised to the net's; the raster's walls take the widest."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import dijkstra
    rep = dict(escaped=[], failed=[], cut_mm2=0.0)
    if body.outline is None:
        return rep
    hint = hint or {}
    tracks = body.__dict__.setdefault("module_tracks", [])
    closed = set(getattr(body, "port_closed", None) or ())
    loops = unary_union([g for lays, g, _n in getattr(body, "keep_areas", None) or ()])
    roles = spec.get("roles") or {}
    sw_nets = {n for n, r in roles.items() if str(r).startswith("sw")}
    # nets to treat, the ones with fewer pads first (a lone control pin before a rail)
    nets = sorted({p.net for p in body.pads if p.net and not p.port and (layer in p.layers or ALL in p.layers)},
                  key=lambda n: (n not in first, sum(q.net == n for q in body.pads), n))
    width, W, C = {}, TRACK_W, CLEAR
    for n in nets:
        lo, hi, c = limits(n) if limits else (0.0, None, 0.0)
        w = max(TRACK_W, lo)
        width[n] = max(hi, lo) if hi is not None and w > hi else w
        W, C = max(W, width[n]), max(C, c)
    x0, y0, x1, y1 = body.outline.buffer(MARGIN).bounds
    xs = np.arange(x0, x1 + PITCH, PITCH)
    ys = np.arange(y0, y1 + PITCH, PITCH)
    X, Y = np.meshgrid(xs, ys)
    ny, nx = X.shape
    outside = ~_cells(body.outline.buffer(PORT_W), X, Y)
    loop_d = _dist(loops, X, Y) if not loops.is_empty else np.full(X.shape, np.inf)
    sw = unary_union([c.shape for c in body.copper if c.net in sw_nets and layer in c.layers]
                     + [p.shape for p in body.pads if p.net in sw_nets])
    sw_d = _dist(sw, X, Y)
    near_loop = LOOP_COST * np.clip(1.0 - loop_d / LOOP_REACH, 0.0, 1.0)
    grow = C + W / 2 + SLACK
    # earlier escapes (this call's and a previous call's), walls for the later ones: (net, polygon)
    drawn = [(c.net, c.shape) for c in body.copper if c.track]
    for net in nets:
        groups = _groups(body, net, layer)
        if net not in external and len(groups) < 2:
            continue
        # a net with no pin outside but several pieces in the module (a bootstrap capacitor the synthesis put away
        # from its pin) leaves the module like an external one: a join inside would have to cross the loop's copper
        # or wrap around the module and wall in its other ports; the planner joins the two ports outside
        todo = [g for g in groups if not g[2] and not all(k in closed for k in g[0])]
        if not todo:
            continue
        # walls and prices of this net's search
        def on(lays):
            return layer in lays or ALL in lays
        # pins: exactly their clearance (a fine-pitch pin's escape runs along the pin between its neighbours, with
        # nothing to spare); copper: plus SLACK
        pin_walls = [p.shape for p in body.pads if p.net != net and on(p.layers) and not p.port]
        # another net's port keeps a clear apron (PORT_KEEP): an escape wrapped round it would wall it in
        pin_walls += [p.shape.buffer(PORT_KEEP) for p in body.pads if p.net != net and p.port and on(p.layers)]
        hard = [c.shape for c in body.copper if c.net != net and ALL in c.layers]
        hard += [g for n, g in drawn if n != net]
        soft, loop_cu = [], []
        for c in body.copper:
            if c.net == net or ALL in c.layers or not on(c.layers):
                continue
            inside = c.shape.intersection(loops) if not loops.is_empty else None
            if inside is not None and not inside.is_empty:
                loop_cu.append(inside)
                rest = c.shape.difference(loops)
                if not rest.is_empty:
                    soft.append(rest)
            else:
                soft.append(c.shape)
        H = _cells(unary_union(hard).buffer(grow), X, Y) if hard else np.zeros(X.shape, bool)
        if pin_walls:
            # tight (the retry for what found no way): the pins' walls less a raster cell, a path the raster cannot
            # resolve at full clearance (KiCad may then see a clearance error at a pin's corner)
            H |= _cells(unary_union(pin_walls).buffer(C + W / 2 + (-PITCH if tight else 0.02)), X, Y)
        # a pin's own lane: straight out along its long axis past its end (how a fine-pitch row escapes; legal with
        # TRACK_W on the axis, but narrower than a raster cell once the neighbours' clearance is taken off)
        lanes = []
        for p in body.pads:
            if p.net != net or p.port or not on(p.layers) or p.shape.is_empty:
                continue
            rr = list(p.shape.minimum_rotated_rectangle.exterior.coords)[:4]
            e1, e2 = (rr[0], rr[1]), (rr[1], rr[2])
            (a0, a1), (b0, b1) = (e1, e2) if math.dist(*e1) >= math.dist(*e2) else (e2, e1)
            ux, uy = a1[0] - a0[0], a1[1] - a0[1]
            n = math.hypot(ux, uy) or 1.0
            ux, uy = ux / n, uy / n
            c = p.shape.centroid
            half = n / 2 + LANE
            lanes.append(LineString([(c.x - ux * half, c.y - uy * half), (c.x + ux * half, c.y + uy * half)]))
        if lanes:
            lane = unary_union(lanes).buffer(PITCH * 0.75, cap_style="flat")
            if pin_walls:
                lane = lane.difference(unary_union(pin_walls).buffer(C + W / 2 - 0.05))
            H &= ~_cells(lane, X, Y)
        S = _cells(unary_union(soft).buffer(grow), X, Y) if soft else np.zeros(X.shape, bool)
        LP = _cells(unary_union(loop_cu).buffer(grow), X, Y) if loop_cu else np.zeros(X.shape, bool)
        # a pin inside a loop's hull can only leave across the loop's copper: allowed, at LOOP_CUT_COST, so the cut
        # is the shortest one there is
        cost = 1.0 + CUT_COST * (S & ~LP) + LOOP_CUT_COST * LP + near_loop
        if SENSITIVE.search(net):
            cost = cost + SENS_COST * np.clip(1.0 - sw_d / SENS_REACH, 0.0, 1.0)
        free = ~H
        idx = -np.ones(X.shape, np.int64)
        idx[free] = np.arange(int(free.sum()))
        N = int(free.sum())
        rows, cols, w = [], [], []
        for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
            c0, c1 = max(0, -dx), nx - max(0, dx)
            a, b = idx[0:ny - dy, c0:c1], idx[dy:ny, c0 + dx:c1 + dx]
            ca, cb = cost[0:ny - dy, c0:c1], cost[dy:ny, c0 + dx:c1 + dx]
            m = (a >= 0) & (b >= 0)
            ww = PITCH * math.hypot(dx, dy) * 0.5 * (ca[m] + cb[m])
            rows += [a[m], b[m]]
            cols += [b[m], a[m]]
            w += [ww, ww]
        for td in todo:
            pads_k, cu, _has_port = td
            src = unary_union([body.pads[k].shape for k in pads_k] + ([cu] if cu is not None else []))
            S0 = _cells(src, X, Y) & free
            if not S0.any():          # a pin narrower than its walls: start from its centre cells regardless
                S0 = _cells(src, X, Y)
                for k in np.argwhere(S0):
                    if idx[k[0], k[1]] < 0:
                        S0[k[0], k[1]] = False
            if not S0.any():
                rep["failed"].append(f"{body.pads[pads_k[0]].ref}.{body.pads[pads_k[0]].number}")
                continue
            # a piece of a net whose other piece already has a port may instead join that piece inside the module
            # (a bootstrap capacitor's switch-node pad beside the switch node's copper): whichever is cheaper
            ported = [g for g in groups if g[2]]
            join_geo = unary_union([body.pads[k].shape for g in ported for k in g[0]]
                                   + [g[1] for g in ported if g[1] is not None]) if ported else None
            joinable = (_cells(join_geo, X, Y) & free) if join_geo is not None else np.zeros(X.shape, bool)
            goal = (outside | joinable) & free
            gi = np.argwhere(goal)
            gx, gy = X[goal], Y[goal]
            hx, hy = (hint.get(net) or (0.0, 0.0))[:2]
            hn = math.hypot(hx, hy)
            cx, cy = src.centroid.x, src.centroid.y
            if hn > 1e-9:
                dx_, dy_ = gx - cx, gy - cy
                dn = np.hypot(dx_, dy_) + 1e-9
                pen = EXIT_COST * 0.5 * (1.0 - (dx_ * hx + dy_ * hy) / (dn * hn))
            else:
                pen = np.zeros(len(gx))
            if not len(gi):
                rep["failed"].append(f"{body.pads[pads_k[0]].ref}.{body.pads[pads_k[0]].number}")
                continue
            s_node = N
            r_ = np.concatenate(rows + [np.full(len(gi), s_node)])
            c_ = np.concatenate(cols + [idx[gi[:, 0], gi[:, 1]]])
            w_ = np.concatenate(w + [pen + 1e-6])
            G = coo_matrix((w_, (r_, c_)), shape=(N + 1, N + 1)).tocsr()
            dist, pred = dijkstra(G, directed=True, indices=s_node, return_predecessors=True)
            starts = idx[S0]
            starts = starts[starts >= 0]
            if not len(starts) or not np.isfinite(dist[starts]).any():
                rep["failed"].append(f"{body.pads[pads_k[0]].ref}.{body.pads[pads_k[0]].number}")
                continue
            k = int(starts[np.argmin(dist[starts])])
            flat = np.argwhere(free)
            path = []
            while k != s_node and k >= 0:
                r, c = flat[k]
                path.append((float(X[r, c]), float(Y[r, c])))
                k = int(pred[k])
            if len(path) < 2:
                path = path * 2
            line = LineString(path).simplify(PITCH * 0.5)
            # start inside the pad's own copper: from the pad's centre (the neck is drawn by the track itself)
            near_pad = min(pads_k, key=lambda q: body.pads[q].shape.distance(Point(path[0])))
            p0 = body.pads[near_pad].shape.centroid
            coords = list(line.coords)
            if cu is None or not cu.buffer(1e-6).contains(Point(coords[0])):
                if math.dist(coords[0], (p0.x, p0.y)) > 1e-6 and body.pads[near_pad].shape.distance(Point(coords[0])) < 2 * PITCH:
                    coords = [(p0.x, p0.y)] + coords
            line = LineString(coords)
            tr = line.buffer(width[net] / 2, quad_segs=2)      # few vertices: every one is a collision piece in relax
            # cut the pours it crosses back by the clearance
            cutter = line.buffer(width[net] / 2 + C)
            new = []
            for c in body.copper:
                if c.net != net and ALL not in c.layers and on(c.layers) and c.shape.intersects(cutter):
                    rest = c.shape.difference(cutter)
                    rep["cut_mm2"] += c.shape.area - rest.area
                    for g in getattr(rest, "geoms", [rest]):
                        if isinstance(g, Polygon) and g.area > 1e-3:
                            new.append(Copper(c.net, g, c.layers, priority=c.priority))
                else:
                    new.append(c)
            body.copper[:] = new
            body.copper.append(Copper(net, tr, (layer,), track=True))
            for a, b in zip(coords[:-1], coords[1:]):
                tracks.append((net, layer, width[net], a, b))
            drawn.append((net, tr))
            label = f"{body.pads[pads_k[0]].ref}.{body.pads[pads_k[0]].number}"
            ex, ey = coords[-1]
            if join_geo is not None and join_geo.buffer(PITCH).contains(Point(ex, ey)):
                closed |= set(pads_k)
                rep.setdefault("joined", []).append(label)
                continue
            sq = box(ex - PORT_W / 2, ey - PORT_W / 2, ex + PORT_W / 2, ey + PORT_W / 2)
            body.pads.append(PadShape(body.name, f"port:esc:{label}", net, sq, (layer,), port="esc"))
            pi = len(body.pads) - 1
            g = unary_union([body.outline, tr.buffer(C), sq.buffer(0.05)])
            body.outline = Polygon(g.exterior) if isinstance(g, Polygon) else Polygon(g.convex_hull.exterior)
            closed |= set(pads_k)
            body.stage["ports"].append(dict(net=net, role="esc", pad=pi, joined=len(pads_k), left=0,
                                            from_pad=label, length_mm=round(line.length, 2)))
            rep["escaped"].append(label)
    body.port_closed = closed
    _tidy(body)
    rep["cut_mm2"] = round(rep["cut_mm2"], 3)
    return rep


SEPARATE = 0.01      # mm: two pieces of one stage zone closer than this are shrunk apart by it (_tidy)


def _tidy(body, tol=0.02):
    """After the cuts: each (net, layers, priority) of the stage's copper as disjoint, simplified pieces again (cut
    pieces that touch at a point are two zones that intersect for KiCad; a cut's ragged edge is many collision pieces
    for relax), and the outline simplified (never shrunk)."""
    keep, groups = [], {}
    for c in body.copper:
        if c.priority is None or ALL in c.layers or c.track:
            keep.append(c)
        else:
            groups.setdefault((c.net, tuple(c.layers), c.priority), []).append(c.shape)
    for (net, lays, prio), gs in groups.items():
        u = unary_union([g.buffer(tol / 2, join_style="mitre") for g in gs]).buffer(-tol / 2, join_style="mitre")
        u = u.simplify(tol, preserve_topology=True)
        pieces = [g if g.is_valid else g.buffer(0) for g in getattr(u, "geoms", [u])
                  if isinstance(g, Polygon) and g.area > 1e-3]
        # pieces still touching (at a point, or along an edge after the simplification) are two zones of one net and
        # priority that intersect for KiCad (solar-small: a lane cutting a pour on the other layer): those pieces are
        # shrunk apart by SEPARATE (they were joined at a point at most: no copper that carried current is lost)
        out = []
        for i, g in enumerate(pieces):
            if any(j != i and g.distance(h) < SEPARATE for j, h in enumerate(pieces)):
                g = g.buffer(-SEPARATE, join_style="mitre")
            out += list(getattr(g, "geoms", [g]))
        for g in out:
            if isinstance(g, Polygon) and not g.is_empty and g.area > 1e-3:
                keep.append(Copper(net, g, lays, priority=prio))
    body.copper[:] = keep
    g = body.outline.buffer(0.05, join_style="mitre").simplify(0.05, preserve_topology=True)
    if isinstance(g, Polygon):
        body.outline = Polygon(g.exterior)
