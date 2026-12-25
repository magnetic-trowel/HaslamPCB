# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Close an open connection by moving the copper around it: parts stay, nothing is ripped.

The last mile (lastmile._join) takes a path that is free as the board stands, or rips what a path must cross. Between the
two lies the case a person solves by pushing: every gap on the way is a little too narrow, and the tracks and vias beside
it have room behind them. `squeeze` does that for one connection:

1. **Thread.** The grid search with the movable copper of other nets taken out as an obstacle, but its centre lines kept:
   the path may enter a movable item's clearance, never cross it. A cell costs, besides its length, the displacement it
   asks of the item there as a share of the distance the two must keep: beside a track all along the way, the length
   doubles at most per neighbour. Fixed copper (pads, the input's tracks, locked copper, edges, rule areas) keeps its full rules.
2. **Relax.** The movable tracks, cut into pieces of at most STEP, and vias in the window are points with links. Each
   pair of items too close is moved apart along the line between their closest points, half each (all of it to one side
   when the other is fixed), and the moves are spread along each track so it bends over a length instead of kinking. No
   point moves further in one pass than NO_CROSS of the distance to the nearest other centre line, so no track passes
   through another: the board keeps its topology. Points on pads, on fixed copper and outside the window do not move.
3. **Check.** The result is copper like any other: each moved or new piece is tested exactly (Space.track_violations,
   via_violations), and no net may have more parts than before. If the relaxation does not settle, everything is put
   back, the path's cells next to what stayed too tight get dearer, and the search looks for another gap (TRIES times).

A board can be sealed: tracks across every way, which no push opens. With `cross`, the path may cross a movable track at the
last mile's price of a rip; only the pieces it crosses are ripped (the last mile rips all the path's clearance touches), the
rest is pushed, and the caller joins the ripped nets again, by the same means.

An item that already sat closer than the space's requirement (a stored board KiCad passes: the space rounds pads
outwards) keeps the distance it had.

Lengths are mm.
"""
from __future__ import annotations

import math
import os
from collections import defaultdict

import numpy as np
import shapely
from shapely import STRtree
from shapely.geometry import LineString, Point, box
from shapely.ops import nearest_points

from haslam.budget import charge
from haslam.budget import now as clock_now

from . import critical_write as W
from . import lastmile as LM
from .critical_grid import GridRouter
from .critical_space import EXACT_TOL, TOL, Item

STEP = 0.3          # mm: longest piece of a movable track (what bends)
PASSES = 600        # relaxation passes at most
SPREAD = 0.4        # share of the way to its neighbours' mean displacement a point goes per pass, fading to 0 at half time
OVER = 1.4          # over-relaxation of the averaged corrections (Jacobi position-based dynamics: Macklin et al. 2014, 1-2)
NO_CROSS = 0.4      # share of the distance to the nearest other centre line a point may move in one pass (< 1/2: two
                    # items moving towards each other cannot meet)
SKIN = 0.2          # mm: pairs this much further apart than they must be are watched; rebuilt when a point moved half of it
FAR = 1.0           # mm: the same for the list the watched pairs are picked from; rebuilt when a point moved half of it
SLOP = 0.003        # mm kept above each requirement besides the space's TOL: the simplified pieces may use 2/3 of it
SETTLED = 0.001     # mm: largest shortfall of a settled board (inside SLOP)
TRIES = 6           # paths tried per window
TOUCH = 2e-6        # mm: closer is the same point (KiCad stores whole nm)
HIST = 20.0         # cost added per cell, per failed try, where a path stayed too tight (the last mile's price of a rip)


# ----------------------------------------------------------------------------- 1 the path
class _ThreadRouter(GridRouter):
    """GridRouter that may press against `movable` items but not cross their centre lines."""

    def __init__(self, sp, movable, cross=None, **kw):
        super().__init__(sp, **kw)
        self.movable = movable
        self.cross = cross      # None: never across; else item -> cost per cell of its centre line (inf: never)
        self.hist = []          # (layer, x, y, radius): dearer after a failed try

    def _tree(self, layer):
        got = self.__dict__.setdefault("_trees", {})
        if layer not in got:
            its = [it for it in self.movable if layer in it.layers]
            got[layer] = (its, STRtree([it.geom for it in its]) if its else None)
        return got[layer]

    def _press(self, grid, net, layer, w, kind):
        """(the price of crossing, the largest displacement share asked at each cell) on `layer`."""
        wall = np.zeros((grid.ny, grid.nx))
        share = np.zeros((grid.ny, grid.nx))
        for it in self.movable:
            if layer not in it.layers:
                continue
            nd = self.sp.need(it, net, kind, layer)
            if nd is None:
                continue
            full = w / 2 + nd + it.r + TOL
            m = np.zeros(wall.shape, bool)
            grid.within(it.geom, 0.75 * grid.res, m)         # an 8-connected path cannot pass this band
            wall[m] += np.inf if self.cross is None else self.cross(it)
            i0, i1, j0, j1 = grid._span(it.geom.bounds, full)
            if i0 > i1 or j0 > j1:
                continue
            X, Y = grid.coords(i0, i1, j0, j1)
            d = shapely.distance(it.geom, shapely.points(X, Y))
            s = share[j0:j1 + 1, i0:i1 + 1]
            np.maximum(s, np.clip(1.0 - d / full, 0.0, 1.0), out=s)
        return wall, share

    def cost_layer(self, grid, net, layer, w, layer_factor=1.0, skip=()):
        c = super().cost_layer(grid, net, layer, w, layer_factor, skip)
        wall, share = self._press(grid, net, layer, w, "track")
        c += share * layer_factor
        for l, x, y, r in self.hist:
            if l == layer:
                m = np.zeros(c.shape, bool)
                grid.within(Point(x, y), r, m)
                c[m] += HIST * layer_factor
        return c + wall * layer_factor

    def via_allowed(self, grid, net, layers_all):
        ok = super().via_allowed(grid, net, layers_all)
        for layer in layers_all:
            wall = np.zeros(ok.shape, bool)
            for it in self.movable:
                if layer in it.layers:
                    grid.within(it.geom, 0.75 * grid.res, wall)
            ok &= ~wall
        return ok

    def _pull(self, net, layer, w, pts, tol=TOL, keep=()):
        """String pulling that also keeps every shortcut on its side of the movable centre lines, and no deeper in their
        clearance than the path was."""
        if len(pts) <= 2:
            return pts
        its, tree = self._tree(layer)
        sp = self.sp

        def depth(a, b):
            seg = LineString([a, b])
            if tree is None:
                return 0.0, set()
            worst, over = 0.0, set()
            for k in tree.query(seg.buffer(w / 2 + sp.max_need + 0.5)):
                it = its[int(k)]
                nd = sp.need(it, net, "track", layer)
                if nd is not None:
                    d = it.geom.distance(seg)
                    if d < TOUCH:
                        over.add(id(it))
                        continue
                    worst = max(worst, 1.0 - d / (w / 2 + nd + it.r + TOL))
            return worst, over
        here = [depth(a, b) for a, b in zip(pts[:-1], pts[1:])]
        out, i, n = [pts[0]], 0, len(pts)
        while i < n - 1:
            best = i + 1
            j = min(n - 1, i + 64)
            while j > i + 1:
                a, b = pts[i], pts[j]
                seg = LineString([a, b])
                deep, over = depth(a, b)
                if (all(g.distance(seg) >= r - 1e-6 for g, r in keep)
                        and deep <= max(h[0] for h in here[i:j]) + 1e-9
                        and over <= set().union(*(h[1] for h in here[i:j]))
                        and not sp.track_violations(net, layer, w, a, b, first=True, tol=tol)):
                    best = j
                    break
                j = i + 1 + (j - i - 1) // 2
            out.append(pts[best])
            i = best
        return out


# ----------------------------------------------------------------------------- 2 the elastic state
class _State:
    """Points (tracks' vertices, via centres) and links, from the movable items and one new route."""

    def __init__(self, sp, net, movable, new, win, others=()):
        self.sp, self.net, self.win = sp, net, win
        self.xy, self.fixed = [], []
        self.at = {}                    # (net, x, y) rounded -> point
        self.links = []                 # (i, j, item)
        self.via_at = []                # (i, item)
        self.items = list(movable) + list(new)
        self.new = {id(it) for it in new}
        self._build()

    def _pt(self, net, x, y):
        k = (net, round(x, 5), round(y, 5))
        i = self.at.get(k)
        if i is None:
            i = self.at[k] = len(self.xy)
            self.xy.append((x, y))
            self.fixed.append(not self.win.contains(Point(x, y)))
        return i

    def _build(self):
        """Cut the tracks where copper of their net meets them, pin what may not move, then link."""
        sp = self.sp
        cuts = defaultdict(dict)        # id(track) -> {distance along: (x, y)}
        pins = []
        by = defaultdict(list)
        for it in self.items:
            by[it.net].append(it)

        def cut(it, p):
            s = it.geom.project(Point(p))
            for s0 in (0.0, it.geom.length):
                if abs(s - s0) <= TOUCH:
                    return tuple(it.geom.coords[0 if s0 == 0.0 else -1])
            q = it.geom.interpolate(s)
            q = tuple(p) if math.dist(p, (q.x, q.y)) <= TOUCH else (q.x, q.y)
            cuts[id(it)][s] = q
            return q

        def ends(it):
            return [tuple(it.geom.coords[0]), tuple(it.geom.coords[-1])] if it.kind == "track" else [(it.geom.x, it.geom.y)]
        for net, its in by.items():
            tree = STRtree([it.geom for it in its])
            for a_i, a in enumerate(its):
                for b_i in tree.query(a.geom.buffer(a.r + max(x.r for x in its) + 1e-6)):
                    b = its[int(b_i)]
                    if int(b_i) <= a_i or not a.layers & b.layers or a.geom.distance(b.geom) > a.r + b.r + 1e-6:
                        continue
                    if any(math.dist(p, q) <= TOUCH for p in ends(a) for q in ends(b)):
                        continue            # they share a point
                    p, q = nearest_points(a.geom, b.geom)
                    pa = cut(a, (p.x, p.y)) if a.kind == "track" else (a.geom.x, a.geom.y)
                    pb = cut(b, (q.x, q.y)) if b.kind == "track" else (b.geom.x, b.geom.y)
                    if math.dist(pa, pb) > TOUCH:       # joined by width only: held as they are
                        pins += [(net, pa), (net, pb)]
            # copper that stays: pads, tracks, vias, graphics of the net
            for a in its:
                for l in a.layers:
                    for s in sp.query(l, a.bbox, 1e-6):
                        if s.net != net or s.kind not in ("pad", "track", "via", "shape"):
                            continue
                        if s.geom.distance(a.geom) > s.r + a.r + 1e-6:
                            continue
                        near = [p for p in ends(a) if s.geom.distance(Point(p)) <= s.r + a.r + 1e-6]
                        if near:
                            pins += [(net, p) for p in near]
                        else:
                            p = nearest_points(a.geom, s.geom.centroid)[0]
                            pins.append((net, cut(a, (p.x, p.y))))
        deg = defaultdict(int)
        for it in self.items:
            if it.kind == "via":
                i = self._pt(it.net, it.geom.x, it.geom.y)
                self.via_at.append((i, it))
                deg[i] += 1
                if set(it.layers) != set(sp.cu):
                    self.fixed[i] = True        # blind and buried vias stay
                continue
            L = it.geom.length
            marks = dict(cuts.get(id(it), {}))
            marks[0.0], marks[L] = tuple(it.geom.coords[0]), tuple(it.geom.coords[-1])
            ss = sorted(marks)
            prev = None
            for s0, s1 in zip(ss, ss[1:] + [None]):
                i = self._pt(it.net, *marks[s0])
                deg[i] += 1
                if prev is not None and prev != i:
                    self.links.append((prev, i, it))
                if s1 is None:
                    break
                prev = i
                part = LineString([marks[s0], marks[s1]])
                n = int(math.ceil((s1 - s0) / STEP)) if self.win.intersects(part) else 1
                for k in range(1, n):
                    f = k / n
                    m = self._pt(it.net, marks[s0][0] * (1 - f) + marks[s1][0] * f,
                                 marks[s0][1] * (1 - f) + marks[s1][1] * f)
                    self.links.append((prev, m, it))
                    prev = m
        # a loose end (copper ending in a pour) stays where it is
        ends_n = defaultdict(int)
        for i, j, _ in self.links:
            ends_n[i] += 1
            ends_n[j] += 1
        vias = {i for i, _ in self.via_at}
        for i, n in ends_n.items():
            if n == 1 and i not in vias:
                self.fixed[i] = True
        for net, p in pins:
            self.fixed[self._pt(net, *p)] = True
        self.P0 = np.array(self.xy, float).reshape(-1, 2)
        self.P = self.P0.copy()
        self.free = ~np.array(self.fixed, bool)
        self._prims()

    # ---- pairs that must keep a distance
    def _prims(self):
        """The dynamic pieces: (point, point, radius, kind, item, layer) per layer."""
        self.dyn = defaultdict(list)
        for i, j, it in self.links:
            for l in it.layers:
                self.dyn[l].append((i, j, it))
        for i, it in self.via_at:
            for l in it.layers:
                self.dyn[l].append((i, i, it))
        self._need = {}
        self._far = None
        self._static = {}

    def _req(self, a, b, layer):
        """Distance between the centre lines of movable items a, b on `layer` (None: no rule)."""
        k = (a.net, a.kind, a.r, b.net, b.kind, b.r, a.drill, b.drill, layer)
        if k in self._need:
            return self._need[k]
        sp, out = self.sp, None
        if a.net != b.net:
            n1, n2 = sp.need(b, a.net, a.kind, layer), sp.need(a, b.net, b.kind, layer)
            ns = [n for n in (n1, n2) if n is not None]
            if ns:
                out = a.r + b.r + max(ns)
        if a.kind == b.kind == "via":
            hh = sp.settings.get("hole_to_hole", 0.0) or 0.0
            if a.net == b.net:
                hh = max(hh, sp.same_net_via_pitch(a.net) - sp.via_size(a.net)[1])
            out = max(out or 0.0, (a.drill + b.drill) / 2 + hh)
        self._need[k] = out
        return out

    def _edges(self, it):
        """A fixed item as segments [(ax, ay, bx, by)] and the radius to add."""
        k = id(it)
        if k not in self._static:
            segs = []

            def add(g):
                if g.is_empty:
                    return
                if g.geom_type == "Point":
                    segs.append((g.x, g.y, g.x, g.y))
                elif g.geom_type in ("LineString", "LinearRing"):
                    c = list(g.coords)
                    segs.extend((*a[:2], *b[:2]) for a, b in zip(c[:-1], c[1:]))
                elif g.geom_type == "Polygon":
                    add(g.exterior)
                    for h in g.interiors:
                        add(h)
                else:
                    for x in g.geoms:
                        add(x)
            add(it.geom)
            self._static[k] = np.array(segs, float).reshape(-1, 4)
        return self._static[k]

    def pairs(self):
        """The pairs that can come too close before the next call: (I, J, D, ext), index pairs of points, the distance to
        keep, and the coordinates behind the movable points' indices (the fixed segments' ends)."""
        if self._far is None or np.abs(self.P - self._far[4]).max(initial=0.0) > FAR / 2 - SKIN:
            self._far = (*self._pairs(), self.P.copy())
            charge("shove_list", len(self._far[2]))
        I, J, D, ext, _ = self._far
        if len(D):
            charge("shove_near", len(D))
            m = _closest(np.concatenate([self.P, ext]), I, J)[0] < D + SKIN
            I, J, D = I[m], J[m], D[m]
        return I, J, D, ext

    def _pairs(self):
        sp, P = self.sp, self.P
        A, B, D = [], [], []
        SA, SG, SD = [], [], []
        # which items must keep the distance they had: the rule, or what the board had before
        for layer, prims in self.dyn.items():
            ends = np.array([(i, j) for i, j, _ in prims])
            seg = np.concatenate([P[ends[:, 0]], P[ends[:, 1]]], axis=1)
            bb = np.stack([np.minimum(seg[:, 0], seg[:, 2]), np.minimum(seg[:, 1], seg[:, 3]),
                           np.maximum(seg[:, 0], seg[:, 2]), np.maximum(seg[:, 1], seg[:, 3])], 1)
            rmax = max(it.r for _, _, it in prims)
            boxes = shapely.box(bb[:, 0], bb[:, 1], bb[:, 2], bb[:, 3])
            tree = STRtree(boxes)
            reach = 2 * rmax + sp.max_need + FAR
            free = self.free[ends].any(1)
            grown = shapely.box(bb[:, 0] - reach, bb[:, 1] - reach, bb[:, 2] + reach, bb[:, 3] + reach)
            qa, qb = tree.query(grown)
            m = (qa < qb) & (free[qa] | free[qb])
            for x, y in zip(qa[m].tolist(), qb[m].tolist()):
                a, b = prims[x], prims[y]
                if a[2].net == b[2].net and not (a[2].kind == b[2].kind == "via"):
                    continue
                if a[2] is b[2]:
                    continue
                r = self._req(a[2], b[2], layer)
                if r:
                    A.append((a[0], a[1]))
                    B.append((b[0], b[1]))
                    D.append(r + TOL + SLOP)
            # fixed things
            live = np.nonzero(free)[0]
            if not live.size:
                continue
            fx = bb[live]
            near = sp.query(layer, (fx[:, 0].min(), fx[:, 1].min(), fx[:, 2].max(), fx[:, 3].max()), reach)
            ltree = STRtree(boxes[live])
            for s in near:
                for k in ltree.query(box(s.bbox[0] - reach, s.bbox[1] - reach, s.bbox[2] + reach, s.bbox[3] + reach)):
                    i, j, it = prims[int(live[int(k)])]
                    for g, d in self._fixed_req(s, it, layer):
                        SA.append(np.repeat([(i, j)], len(g), 0))
                        SG.append(g)
                        SD.append(np.full(len(g), d + TOL + SLOP))
            if sp.outline is not None:
                g = self._outline()
                for k in live:
                    i, j, it = prims[int(k)]
                    e = sp.edge_need(it.net, it.kind, layer)
                    if it.kind == "via":
                        e = max(e, sp.plan.notes.get("via_edge_band") or 0.0)
                    d = e + it.r
                    b_ = bb[int(k)]
                    m = ((np.minimum(g[:, 0], g[:, 2]) <= b_[2] + d + FAR) & (np.maximum(g[:, 0], g[:, 2]) >= b_[0] - d - FAR)
                         & (np.minimum(g[:, 1], g[:, 3]) <= b_[3] + d + FAR) & (np.maximum(g[:, 1], g[:, 3]) >= b_[1] - d - FAR))
                    if m.any():
                        SA.append(np.repeat([(i, j)], int(m.sum()), 0))
                        SG.append(g[m])
                        SD.append(np.full(int(m.sum()), d + TOL + SLOP))
        A = np.array(A, int).reshape(-1, 2)
        B = np.array(B, int).reshape(-1, 2)
        D = np.array(D, float)
        SA = np.concatenate(SA) if SA else np.zeros((0, 2), int)
        SG = np.concatenate(SG) if SG else np.zeros((0, 4))
        SD = np.concatenate(SD) if SD else np.zeros(0)
        return self._pack(A, B, D, SA, SG, SD)

    def _fixed_req(self, s, it, layer):
        """[(segments, distance to keep)] of fixed item s against movable item it."""
        sp, out = self.sp, []
        h2h = sp.settings.get("hole_to_hole", 0.0) or 0.0
        same = bool(s.net) and s.net == it.net and s.kind in ("pad", "track", "via", "corridor", "shape")
        if not same:
            nd = sp.need(s, it.net, it.kind, layer)
            if nd is not None:
                out.append((self._edges(s), nd + s.r + it.r))
        elif it.kind == "via" and s.kind == "via":
            pitch = sp.same_net_via_pitch(it.net) - sp.via_size(it.net)[1]
            out.append((self._edges(s), max(h2h, pitch) + ((s.drill or it.drill) + it.drill) / 2))
        elif it.kind == "via" and s.kind == "pad" and s.smd and not sp.via_in_pad:
            out.append((self._edges(s), it.r + s.r))
        if it.kind == "via" and s.hole is not None and s.kind in ("pad", "via"):
            g, r = s.hole
            c = list(g.coords)
            e = np.array([(*a[:2], *b[:2]) for a, b in zip(c, c[1:] or c)], float).reshape(-1, 4)
            out.append((e, r + it.drill / 2 + h2h))
        return out

    def _outline(self):
        if not hasattr(self, "_out"):
            segs = []
            g = self.sp.outline_boundary
            for r in getattr(g, "geoms", [g]):
                c = list(r.coords)
                segs += [(*a[:2], *b[:2]) for a, b in zip(c[:-1], c[1:])]
            self._out = np.array(segs, float).reshape(-1, 4)
        return self._out

    def _pack(self, A, B, D, SA, SG, SD):
        """Fixed segments become fixed points behind the movable ones; a pair of the board's own copper that started
        closer than its rule keeps the distance it had."""
        n = len(self.P0)
        nS = len(SG)
        ext = np.concatenate([SG[:, :2], SG[:, 2:]]) if nS else np.zeros((0, 2))
        I = np.concatenate([A, SA])
        J = np.concatenate([B, np.stack([n + np.arange(nS), n + nS + np.arange(nS)], 1)]) if nS else B
        D = np.concatenate([D, SD])
        if len(D):
            Q0 = np.concatenate([self.P0, ext])
            d0 = _closest(Q0, I, J)[0]
            newpt = self._new_points()
            old = ~(newpt[I].any(1) | np.concatenate([newpt[B].any(1), np.zeros(nS, bool)]))
            D = np.where(old & (d0 < D), np.maximum(d0, 1e-3), D)
            near = _closest(np.concatenate([self.P, ext]), I, J)[0] < D + FAR
            I, J, D = I[near], J[near], D[near]
        return I, J, D, ext

    def _new_points(self):
        if not hasattr(self, "_newpt"):
            m = np.zeros(len(self.P0), bool)
            for i, j, it in self.links:
                if id(it) in self.new:
                    m[[i, j]] = True
            for i, it in self.via_at:
                if id(it) in self.new:
                    m[i] = True
            self._newpt = m
        return self._newpt

    # ---- the relaxation
    def relax(self, deadline=None):
        """Move until every watched pair keeps its distance. (largest shortfall, [(layer-less) places still tight])."""
        n = len(self.P0)
        w = self.free.astype(float)
        li = np.array([(i, j) for i, j, _ in self.links], int).reshape(-1, 2)
        newpt = self._new_points()
        deg = np.zeros(n)
        np.add.at(deg, li.ravel(), 1.0)
        deg[deg == 0] = 1.0
        ref = self.P.copy()
        lone = np.bincount(li.ravel(), minlength=n) == 0
        worst, last, k = math.inf, math.inf, 0
        half = PASSES // 2
        I = None
        while k < PASSES:
            if I is None or np.abs(self.P - ref).max(initial=0.0) > SKIN / 4:
                ref = self.P.copy()
                I, J, D, ext = self.pairs()
                if not len(D):
                    return 0.0, []
                if k == 0:
                    d, _s, _t, pa, _pb = _closest(np.concatenate([self.P, ext]), I, J)
                    if float(d.min()) < 1e-6:
                        return math.inf, pa[d < 1e-6].tolist()      # the path crosses something (an end piece)
            # passes until a point has moved SKIN / 4 (the list is good for SKIN / 2 of both sides) or 25 are done
            m = min(25, PASSES - k)
            self.P, done, worst = _kernel()(self.P, self.P0, ref, ext, I, J, D, w, li, deg, newpt, lone, k, m, half)
            charge("shove_pair", len(D) * done)
            k += done
            if worst <= SETTLED and k > 40:
                break
            if deadline is not None and clock_now() > deadline:
                break
            if k >= half and k % 100 < 25:
                if worst > 0.9 * last:
                    break                       # it does not settle: the room is not there
                last = worst
        I, J, D, ext = self.pairs()
        d, _s, _t, pa, _pb = _closest(np.concatenate([self.P, ext]), I, J)
        short = D - d
        worst = float(short.max(initial=0.0))
        return worst, ([] if worst <= SETTLED else pa[short > SETTLED].tolist())

    # ---- back to copper
    def copper(self):
        """(items that moved, their replacements incl. the new route's): pieces straightened within 2/3 of SLOP."""
        moved_pt = np.hypot(*(self.P - self.P0).T) > 1e-6
        by = defaultdict(list)
        for i, j, it in self.links:
            by[id(it)].append((i, j, it))
        gone, came = [], []
        joint = defaultdict(set)            # points where something else of the net meets a track: kept as corners
        for i, j, it in self.links:
            joint[i].add(id(it))
            joint[j].add(id(it))
        for i, it in self.via_at:
            joint[i].add(id(it))
        for i, it in self.via_at:
            if moved_pt[i] or id(it) in self.new:
                gone.append(it)
                came.append(_like(it, Point(*_nm(self.P[i]))))
        for ls in by.values():
            it = ls[0][2]
            if id(it) not in self.new and not any(moved_pt[i] or moved_pt[j] for i, j, _ in ls):
                continue
            gone.append(it)
            chain = [ls[0][0]] + [j for _, j, _ in ls]
            run = [chain[0]]
            for p in chain[1:]:
                run.append(p)
                if len(joint[p]) > 1 or p == chain[-1]:
                    pts = [_nm(self.P[q]) for q in run]
                    g = LineString(pts).simplify(SLOP * 2 / 3) if len(set(pts)) > 1 else None
                    if g is not None:
                        c = list(g.coords)
                        came += [_like(it, LineString([a, b])) for a, b in zip(c[:-1], c[1:]) if math.dist(a, b) > 1e-6]
                    run = [p]
        return gone, came


def _nm(p):
    return (round(float(p[0]), 6), round(float(p[1]), 6))


def _like(it, geom):
    """A copy of track or via `it` with another geometry (a new uuid; the same net, width, drill, layers, owner)."""
    c = Item(it.kind, it.net, it.layers, geom, it.r, it.cls, owner=it.owner)
    c.width, c.drill, c.locked, c.uuid = it.width, it.drill, it.locked, W.new_uuid()
    if it.kind == "via":
        c.hole = (geom, it.drill / 2.0)
    return c


def _passes(P, P0, ref, ext, I, J, D, w, li, deg, newpt, lone, k0, m, half):
    """Up to `m` relaxation passes from pass k0 (module docstring, step 2); stops early when a point has moved SKIN / 4
    from `ref` (the pair list's positions) or everything has settled. (points, passes done, largest shortfall before the
    last pass)."""
    n, nq = len(P), len(P) + len(ext)
    P = P.copy()
    mv, cnt, room = np.zeros((n, 2)), np.zeros(n), np.zeros(n)
    acc = np.zeros((n, 2))
    worst, done = 0.0, 0
    for k in range(k0, k0 + m):
        mv[:] = 0.0
        cnt[:] = 0.0
        room[:] = SKIN
        worst = 0.0
        for q in range(len(D)):
            i0, i1, j0, j1 = I[q, 0], I[q, 1], J[q, 0], J[q, 1]
            ax, ay = P[i0, 0], P[i0, 1]
            d1x, d1y = P[i1, 0] - ax, P[i1, 1] - ay
            if j0 < n:
                cx, cy, dx, dy = P[j0, 0], P[j0, 1], P[j1, 0], P[j1, 1]
            else:
                cx, cy, dx, dy = ext[j0 - n, 0], ext[j0 - n, 1], ext[j1 - n, 0], ext[j1 - n, 1]
            d2x, d2y = dx - cx, dy - cy
            rx, ry = ax - cx, ay - cy
            a, e, f = d1x * d1x + d1y * d1y, d2x * d2x + d2y * d2y, d2x * rx + d2y * ry
            c, b = d1x * rx + d1y * ry, d1x * d2x + d1y * d2y
            s, t = 0.0, 0.0
            if a > 1e-14:
                den = a * e - b * b
                s = min(1.0, max(0.0, (b * f - c * e) / den)) if den > 1e-12 * a * max(e, 1e-14) else 0.5
            if e > 1e-14:
                t = min(1.0, max(0.0, (b * s + f) / e))
            if a > 1e-14:
                s = min(1.0, max(0.0, (b * t - c) / a))
            if e > 1e-14:
                t = min(1.0, max(0.0, (b * s + f) / e))
            nx, ny = rx + d1x * s - d2x * t, ry + d1y * s - d2y * t
            d = math.sqrt(nx * nx + ny * ny)
            room[i0], room[i1] = min(room[i0], d), min(room[i1], d)
            if j0 < n:
                room[j0], room[j1] = min(room[j0], d), min(room[j1], d)
            v = D[q] - d
            if v <= 0.0:
                continue
            worst = max(worst, v)
            wi0, wi1 = w[i0] * (1.0 - s), w[i1] * s
            wj0, wj1 = (w[j0] * (1.0 - t), w[j1] * t) if j0 < n else (0.0, 0.0)
            den = wi0 * (1.0 - s) + wi1 * s + wj0 * (1.0 - t) + wj1 * t
            if den < 1e-6 or d < 1e-9:
                continue
            g = v / den / d
            for idx, wt, sg in ((i0, wi0, g), (i1, wi1, g), (j0, wj0, -g), (j1, wj1, -g)):
                if wt > 0.0:
                    mv[idx, 0] += sg * wt * nx
                    mv[idx, 1] += sg * wt * ny
                    if wt > 0.05:
                        cnt[idx] += 1.0
        done += 1
        fade = max(0.0, 1.0 - k / half)
        if worst <= SETTLED and k > 40:
            break
        if fade > 0.0:
            # the old copper spreads its displacement along the track; the new route straightens
            acc[:] = 0.0
            for q in range(len(li)):
                a_, b_ = li[q, 0], li[q, 1]
                for u, v_ in ((a_, b_), (b_, a_)):
                    if newpt[u]:
                        acc[u, 0] += P[v_, 0]
                        acc[u, 1] += P[v_, 1]
                    else:
                        acc[u, 0] += P[v_, 0] - P0[v_, 0]
                        acc[u, 1] += P[v_, 1] - P0[v_, 1]
        far = 0.0
        for i in range(n):
            if w[i] == 0.0:
                continue
            c = max(cnt[i], 1.0)
            sx, sy = OVER * mv[i, 0] / c, OVER * mv[i, 1] / c
            if fade > 0.0 and not lone[i]:
                ox, oy = (0.0, 0.0) if newpt[i] else (P0[i, 0], P0[i, 1])
                sx += SPREAD * fade * (acc[i, 0] / deg[i] - (P[i, 0] - ox))
                sy += SPREAD * fade * (acc[i, 1] / deg[i] - (P[i, 1] - oy))
            ln, cap = math.sqrt(sx * sx + sy * sy), NO_CROSS * room[i]
            if ln > cap:
                sx, sy = sx * cap / ln, sy * cap / ln
            P[i, 0] += sx
            P[i, 1] += sy
            far = max(far, abs(P[i, 0] - ref[i, 0]), abs(P[i, 1] - ref[i, 1]))
        if far > SKIN / 4:
            break
    return P, done, worst


_KERNEL = None


def _kernel():
    """_passes compiled when numba is installed (and HASLAM_NO_NUMBA unset), else as it is."""
    global _KERNEL
    if _KERNEL is None:
        try:
            if os.environ.get("HASLAM_NO_NUMBA"):
                raise ImportError
            import numba
            _KERNEL = numba.njit(cache=True)(_passes)
        except ImportError:
            _KERNEL = _passes
    return _KERNEL


def _closest(Q, I, J):
    """Closest points of segments I and J (index pairs into Q): distance, both parameters, both points."""
    p1, q1, p2, q2 = Q[I[:, 0]], Q[I[:, 1]], Q[J[:, 0]], Q[J[:, 1]]
    d1, d2, r = q1 - p1, q2 - p2, p1 - p2
    a, e, f = (d1 * d1).sum(1), (d2 * d2).sum(1), (d2 * r).sum(1)
    c, b = (d1 * r).sum(1), (d1 * d2).sum(1)
    a_, e_ = np.where(a > 1e-14, a, 1.0), np.where(e > 1e-14, e, 1.0)
    den = a * e - b * b
    s = np.where(den > 1e-12 * a_ * e_, np.clip((b * f - c * e) / np.where(den > 0, den, 1.0), 0, 1), 0.5)
    s = np.where(a > 1e-14, s, 0.0)
    t = np.where(e > 1e-14, (b * s + f) / e_, 0.0)
    tc = np.clip(t, 0, 1)
    s = np.where(a > 1e-14, np.clip((b * tc - c) / a_, 0, 1), 0.0)
    tc = np.where(e > 1e-14, np.clip((b * s + f) / e_, 0, 1), 0.0)
    pa, pb = p1 + d1 * s[:, None], p2 + d2 * tc[:, None]
    return np.hypot(*(pa - pb).T), s, tc, pa, pb


# ----------------------------------------------------------------------------- 3 one connection
def movable(sp, net, win, ok):
    """The tracks and through vias of other nets in `win` that may move (`ok(item)`); arcs stay."""
    out = {}
    for l in sp.cu:
        for it in sp.query(l, win.bounds):
            if (it.kind in ("track", "via") and it.net != net and it.net and ok(it) and it.geom.intersects(win)
                    and (it.kind == "via" or len(it.geom.coords) == 2)):
                out[id(it)] = it
    return list(out.values())


def _legal(sp, came, had):
    """Whether every piece of `came`, committed in sp, keeps every rule, but for pairs in `had` (nets and things that were
    already closer than the space's rule)."""
    for it in came:
        if it.kind == "track":
            c = list(it.geom.coords)
            vs = sp.track_violations(it.net, next(iter(it.layers)), it.width, c[0], c[-1], tol=EXACT_TOL)
        else:
            vs = sp.via_violations(it.net, it.geom.x, it.geom.y, size=it.width, drill=it.drill, layers=list(it.layers))
        for s, d, nd in vs:
            if s is it:
                continue
            if it.kind == "via" and d >= nd + EXACT_TOL:
                continue                    # via_violations keeps TOL above the rule; the rule itself decides
            if _pair_key(it, s) not in had:
                return False
    return True


def _pair_key(it, s):
    return (it.net, it.kind, s if isinstance(s, str) else (s.net, s.kind, s.owner if s.kind == "pad" else None))


def _already(sp, items):
    """Rules the board's own copper `items` breaks by the space's (outward rounded) shapes as it stands."""
    had = set()
    for it in items:
        if it.kind == "track":
            c = list(it.geom.coords)
            vs = sp.track_violations(it.net, next(iter(it.layers)), it.width, c[0], c[-1], tol=EXACT_TOL)
        else:
            vs = sp.via_violations(it.net, it.geom.x, it.geom.y, size=it.width, drill=it.drill, layers=list(it.layers))
        had |= {_pair_key(it, s) for s, _d, _n in vs if s is not it}
    return had


def squeeze(sp, fills, net, src, others, widths, win, ok, deadline=None, stats=None, cross=None):
    """Join `src` to the nearest of `others` inside `win` by pressing between other nets' copper and moving it.
    (route, the route's items, items gone, items come, items ripped) committed in `sp`, or None with `sp` as it was.
    `cross(item)`: the price per cell of crossing a track or via, which is then ripped (None: nothing is)."""
    st = stats if stats is not None else {}
    cand = movable(sp, net, win, ok)
    dst = [a for p in others for a in LM._anchors(p, max(widths) / 2 + 0.02, clip=win)]
    if not cand or not dst:
        return None
    # what the pushed copper may be pushed into: the window and as much again around it
    x0, y0, x1, y1 = win.bounds
    grow = max(1.0, 0.25 * max(x1 - x0, y1 - y0))
    room = box(x0 - grow, y0 - grow, x1 + grow, y1 + grow)
    cand = movable(sp, net, room, ok)
    had = _already(sp, cand)
    before = {n: LM._open_count(sp, fills, n) for n in {it.net for it in cand}}
    sp.remove(cand)
    done = False
    try:
        gr = _ThreadRouter(sp, cand, cross)
        from .critical_grid import Anchor
        grid = gr.window([Anchor(win, tuple(sp.cu))], margin=0.0)
        for w in widths:
            cu = [l for l in sp.cu if LM._width_ok(sp, net, l, w)]
            if not cu:
                continue
            gr.hist, vc, seen = [], None, set()
            for _ in range(TRIES):
                if deadline is not None and clock_now() > deadline:
                    return None
                charge("lastmile_try")
                charge("lastmile_cells", 2.0 * grid.nx * grid.ny * len(cu))
                rt = gr.connect(net, src, dst, w, cu, via=len(cu) > 1, window=grid, via_cost=vc)
                if rt is None or not (rt.segs or rt.vias):
                    st["no_path"] = st.get("no_path", 0) + 1
                    break
                key = tuple(rt.segs)
                if key in seen:
                    break                       # dearer cells did not turn it: this is the only way through
                seen.add(key)
                new = LM._commit(sp, rt)
                if new is None:
                    st["own_vias"] = st.get("own_vias", 0) + 1
                    if vc is not None:
                        break
                    vc = LM.VIA_COSTS[-1]       # its own vias crowd each other: once more with vias dearer
                    continue
                sp.remove(new)          # its items are part of the state; the space keeps what is fixed
                rip = _crossed(cand, new) if cross is not None else []
                if len(rip) > LM.MAX_RIP:
                    st["many"] = st.get("many", 0) + 1
                    break
                ids = {id(it) for it in rip}
                stay = [it for it in cand if id(it) not in ids]
                state = _State(sp, net, stay, new, room)
                worst, tight = state.relax(deadline)
                st["relax"] = st.get("relax", 0) + 1
                if not tight:
                    gone, came = state.copper()
                    ids = {id(it) for it in gone}
                    keep = [it for it in stay if id(it) not in ids]
                    LM._restore(sp, keep + came)
                    cut = {it.net for it in rip}
                    if _legal(sp, came, had) and all(LM._open_count(sp, fills, n) <= v for n, v in before.items()
                                                     if n not in cut):
                        news = [it for it in came if it.net == net]
                        done = True
                        st["closed"] = st.get("closed", 0) + 1
                        return rt, news, [it for it in gone if it.net != net], [it for it in came if it.net != net], rip
                    st["illegal"] = st.get("illegal", 0) + 1
                    sp.remove(keep + came)
                    return None
                st["tight"] = st.get("tight", 0) + 1
                gr.hist += _blame(rt, tight, w + sp.max_need)
        return None
    finally:
        if not done:
            LM._restore(sp, cand)


def _crossed(cand, new):
    """The movable items the new route's copper centre lines cross, each earlier join of the last mile whole."""
    out = {}
    for it in cand:
        if any(it.layers & n.layers and it.geom.distance(n.geom) < TOUCH for n in new):
            out[id(it)] = it
    joins = {it.owner for it in out.values() if LM._own(it)}
    out.update({id(it): it for it in cand if LM._own(it) and it.owner in joins})
    return list(out.values())


def _blame(rt, tight, r):
    """The places of the path nearest to what stayed too tight: [(layer, x, y, radius)]."""
    segs = [(l, LineString([a, b])) for l, a, b in rt.segs]
    out = {}
    for p in tight:
        pt = Point(p)
        if not segs:
            break
        l, g = min(segs, key=lambda s: s[1].distance(pt))
        q = g.interpolate(g.project(pt))
        out[(l, round(q.x, 1), round(q.y, 1))] = (l, q.x, q.y, r)
    return list(out.values())
