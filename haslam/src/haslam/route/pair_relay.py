# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Differential pairs re-laid as one object on a routed board (finish part `pairs`).

    python -m haslam.route.pair_relay IN OUT [--report R.json]

Freerouting routes a pair as two unrelated nets. This pass runs after routing, so it cannot cost completion: per pair
(haslam.route.pairs tiers `rule` and `interface`) it takes the two nets' unlocked copper out, searches one route for
both legs in the room the board has left, and keeps it only when the pair is no worse in every measure (`measure`,
`better`); otherwise the old copper goes back. Each kept pair is one journal entry, so finish's KiCad gate reverts a
pair that adds an error or an open. Nothing is laid or locked before the router
(that opened x1.34: docs/research/dead-ends-2611b.md section 5).

What a pair is worth is its signal loop (`loop_width`: the area between the legs, saturating at twice the height over
a plane), then skew over the interface's limit, vias and the legs' via counts apart; not a share of coupled length.

**Ends.** Each pad of P is matched to the nearest pad of N (same footprint first); the ends are joined by a tree.

Two ways to lay a pair (`_candidates`), every one tried, the smallest loop that is `better` kept:

- **beside**: one leg as it lies (or laid anew), the other searched on the plain grid with each step priced by its
  distance to that leg (`FollowGrid`), then the first along the second, while the loop shrinks. It needs no room for
  the whole pair, so the legs part round an obstacle and meet again behind it.
- **spine**: one A* (haslam.route.critical_grid) for the envelope 2w + g, the two nets taken as one (`merged`), from a
  disc round each end (`radii`); the legs are the centreline +- (w + g)/2, mitred; at a layer change they flare to two
  vias side by side, so both change layer at one place, and may swap sides there. Each leg end then fans in to its pad.

Either way the nets' other pads are joined to their leg, every piece is checked against the board's rules
(critical_space.Space), and **skew** is taken up by triangles on the shorter leg, near where it arises, down to the
interface's limit (haslam.bus.limits) or, without one, to the skew the pair had.

Width and gap are the board's (`_rule_width_gap`): a custom rule's, else the net class's diff_pair_width and
diff_pair_gap, inside what KiCad requires. Return vias are left to finish's `return_vias` part. Another net's copper is
never moved: a track between the legs keeps them apart.
"""
from __future__ import annotations
from haslam import settings as _settings

import argparse
import json
import math
import shutil
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from shapely.geometry import LineString, MultiLineString, Point

from haslam import budget as _budget
from haslam.budget import now as clock_now

from . import constraints as CN
from . import critical_write as W
from . import pairs as PAIRS
from . import rules as R
from .critical_grid import Anchor, GridRouter
from .critical_space import TOL, Space

DEFAULTS = dict(
    tiers=("rule", "interface"),    # which pairs to lay (haslam.route.pairs tiers)
    envelope_res=0.1,               # envelope grid (mm)
    fan_res=0.05,                   # fan-in grid (mm)
    end_mm=6.0,                     # a P pad and an N pad farther apart than this are not an end
    radii=(0.4, 0.7, 1.0, 1.5, 2.0, 3.0, 4.5),          # discs around an end the spine may start in (tried in turn)
    end_group_mm=1.6,               # pads of the same net this close to an end are also landing sites
)


def _log(msg):
    import sys
    print(f"[pairs] {msg}", file=sys.stderr, flush=True)


OTHER = "\0pair"         # the owner a pair's pads outside the spine's two ends get during the envelope's search


@contextmanager
def merged(sp, p, n, ends=()):
    """Within this block N's copper and the pads `ends` are P's, so the envelope's search takes the two legs as one net;
    the pair's other pads are nobody's (either leg would run over the partner's)."""
    keep = {id(x) for x in ends}
    its = {id(it): it for lst in sp.items.values() for it in lst if it.net == n or (it.kind == "pad" and it.net == p)}
    was = [(it, it.net) for it in its.values()]
    for it, _ in was:
        it.net = p if it.kind != "pad" or id(it) in keep else OTHER
    try:
        yield
    finally:
        for it, net in was:
            it.net = net


class LegGrid(GridRouter):
    """GridRouter for one leg at each layer's own rule width (`full`). With `neck` ({layer: narrowest allowed width}) a leg may
    be that narrow at its pads only: in the cells the rule width does not fit in, as far as they reach from a pad of `at`
    without a break, each priced by the impedance step of the neck. Charges the cells its rasters cover (haslam.budget): on
    a long pair they are most of a search."""

    def __init__(self, space, **kw):
        super().__init__(space, pad_entry="centre", **kw)
        self.full, self.neck, self.at, self.pitch, self._necked = {}, None, [], 1.0, {}

    def _raster(self, grid, net, layer, w, layer_factor, skip):
        _budget.charge("pair_cells", grid.nx * grid.ny)
        return super().cost_layer(grid, net, layer, w, layer_factor, skip)

    def cost_layer(self, grid, net, layer, w, layer_factor=1.0, skip=()):
        full = self.full.get(layer, w)
        c = self._raster(grid, net, layer, full, layer_factor, skip)
        thin = (self.neck or {}).get(layer, full)
        if thin >= full - 1e-6:
            return c
        from scipy import ndimage
        t = self._raster(grid, net, layer, thin, layer_factor, skip)
        only = np.isfinite(t) & ~np.isfinite(c)
        pads = np.zeros(c.shape, bool)
        for a in self.at:
            if layer in a.layers:
                grid.within(a.geom_on(layer), grid.res, pads)
        lab, _n = ndimage.label(only, structure=np.ones((3, 3), bool))
        m = np.isin(lab, np.setdiff1d(np.unique(lab[pads & only]), [0]))
        h = min((float(_plane_gap(self.sp, layer, np.array([a.geom.centroid.coords[0]]))[0]) for a in self.at), default=math.inf)
        c[m] = t[m] * (1.0 + width_step(thin, full, h, self.pitch))
        self._necked[layer] = (grid, m)
        return c

    def _in_neck(self, layer, p):
        if self.neck is None or layer not in self._necked:
            return False
        if any(layer in a.layers and a.geom_on(layer).distance(Point(p)) <= 1e-6 for a in self.at):
            return True
        grid, m = self._necked[layer]
        i, j = grid.ij(*p)
        return grid.inside(i, j) and bool(m[j, i])

    def _nearer(self, net, layer, pts, i, j):
        """Whether the leg may cut straight from pts[i] to pts[j]."""
        return True

    def _pull(self, net, layer, w, pts, tol=TOL, keep=()):
        """String pulling at the layer's rule width; at the neck width only from neck cell to neck cell."""
        full = self.full.get(layer, w)
        neck = [self._in_neck(layer, p) for p in pts]
        out, i = pts[:1], 0
        while i < len(pts) - 1:
            j = len(pts) - 1
            while j > i + 1:
                if self._nearer(net, layer, pts, i, j) \
                        and not any(g.distance(LineString([pts[i], pts[j]])) < k - 1e-6 for g, k in keep) \
                        and (not self.sp.track_violations(net, layer, full, pts[i], pts[j], first=True, tol=tol)
                             or all(neck[i:j + 1]) and not self.sp.track_violations(net, layer, w, pts[i], pts[j], first=True, tol=tol)):
                    break
                j -= 1
            out.append(pts[j])
            i = j
        return out


class PairGrid(GridRouter):
    """GridRouter for the pair's envelope: a pair-via site is a cell where two real vias fit side by side."""

    AXES = ((1.0, 0.0), (0.7071, 0.7071), (0.0, 1.0), (0.7071, -0.7071))

    def __init__(self, space, pitch_vv, **kw):
        super().__init__(space, pad_entry="centre", **kw)
        self.pitch_vv = pitch_vv
        self._axes = None               # (grid, ndarray of allowed-axis bitmasks) of the last via_allowed

    def cost_layer(self, grid, *a, **kw):
        _budget.charge("pair_cells", grid.nx * grid.ny)
        return super().cost_layer(grid, *a, **kw)

    def via_allowed(self, grid, net, layers_all):
        base = super().via_allowed(grid, net, layers_all)
        h = self.pitch_vv / 2.0
        bits = np.zeros(base.shape, np.uint8)
        for k, (ax, ay) in enumerate(self.AXES):
            dx, dy = int(round(h * ax / grid.res)), int(round(h * ay / grid.res))
            a = np.zeros(base.shape, bool)
            b = np.zeros(base.shape, bool)
            for arr, sx, sy in ((a, dx, dy), (b, -dx, -dy)):
                src = base[max(0, sy):base.shape[0] + min(0, sy), max(0, sx):base.shape[1] + min(0, sx)]
                arr[max(0, -sy):base.shape[0] + min(0, -sy), max(0, -sx):base.shape[1] + min(0, -sx)] = src
            bits[a & b] |= 1 << k
        self._axes = (grid, bits)
        return bits > 0

    def axes_at(self, x, y):
        """Unit vectors along which a via pair centred at (x, y) fits, from the last via_allowed."""
        if self._axes is None:
            return list(self.AXES)
        grid, bits = self._axes
        i, j = grid.ij(x, y)
        if not grid.inside(i, j):
            return list(self.AXES)
        return [a for k, a in enumerate(self.AXES) if bits[j, i] >> k & 1] or list(self.AXES)


class FollowGrid(LegGrid):
    """LegGrid for one leg beside its partner's copper: a cell costs the loop the two legs make there (loop_width of
    the distance to the partner, over the board's planes), in units of the closest the rules let them run. So the leg runs
    at the pair's gap where there is room, leaves it only as far as an obstacle asks, and always has a way (its old one).
    `partner`: [(layer, coords)] of the partner's tracks, set by the caller; none: the plain shortest way."""

    def __init__(self, space, **kw):
        super().__init__(space, halo_cost=0.0, **kw)
        self.via_cost = space.thickness        # a via's length, at the price of a coupled piece
        self.partner, self.near, self._of = [], 1.0, None

    def _field(self, grid):
        """(ny, nx) mm from every cell to the partner's centreline on each layer it uses."""
        key = (grid.x0, grid.y0, grid.nx, grid.ny, grid.res)
        if getattr(self, "_fkey", None) != key or self._fof is not self.partner:
            from scipy.ndimage import distance_transform_edt
            self._fkey, self._fof, self._f = key, self.partner, {}
            for l in {l for l, _ in self.partner}:
                free = np.ones((grid.ny, grid.nx), bool)
                for m, pts in self.partner:
                    for a, b in zip(pts[:-1], pts[1:]) if m == l else ():
                        k = max(1, int(math.dist(a, b) / (0.5 * grid.res)))
                        i = np.rint((np.linspace(a[0], b[0], k + 1) - grid.x0) / grid.res).astype(int)
                        j = np.rint((np.linspace(a[1], b[1], k + 1) - grid.y0) / grid.res).astype(int)
                        ok = (i >= 0) & (i < grid.nx) & (j >= 0) & (j < grid.ny)
                        free[j[ok], i[ok]] = False
                self._f[l] = distance_transform_edt(free) * grid.res if not free.all() else np.full(free.shape, np.inf)
        return self._f

    def cost_layer(self, grid, net, layer, w, layer_factor=1.0, skip=()):
        c = super().cost_layer(grid, net, layer, w, layer_factor, skip)
        if not self.partner:
            return c
        sp = self.sp
        s = np.full(c.shape, np.inf)
        for l, d in self._field(grid).items():
            np.minimum(s, np.hypot(d, sp.z[l] - sp.z[layer]), out=s)
        h = np.full(c.shape, np.inf)
        i = sp.cu.index(layer)
        for j in (i - 1, i + 1):
            if 0 <= j < len(sp.cu):
                m = np.zeros(c.shape, bool)
                for _n, l, g, _r in sp.zones:
                    if l == sp.cu[j]:
                        grid.within(g, 0.0, m)
                h[m] = np.minimum(h[m], abs(sp.z[sp.cu[i]] - sp.z[sp.cu[j]]))
        s[~np.isfinite(s)] = grid.res * max(c.shape)       # a partner outside the window
        return c * np.maximum(1.0, loop_width(s, h) / self.near)

    def _loop(self, net, layer, pts):
        """Sum of the distance to the partner along `pts` (mm2), what _pull must not raise."""
        from shapely import distance, points
        n = [max(1, int(math.dist(a, b) / self.res)) for a, b in zip(pts[:-1], pts[1:])]
        xy = np.concatenate([np.linspace(a, b, k, endpoint=False) + (np.subtract(b, a) / (2 * k)) for a, b, k in zip(pts[:-1], pts[1:], n)])
        ds = np.concatenate([np.full(k, math.dist(a, b) / k) for a, b, k in zip(pts[:-1], pts[1:], n)])
        if self._of is not self.partner:
            self._of, self._line = self.partner, MultiLineString([LineString(c) for _l, c in self.partner])
        return float((distance(points(xy), self._line) * ds).sum())

    def _nearer(self, net, layer, pts, i, j):
        """Corners cut only where that brings the leg no farther from its partner."""
        return not self.partner or self._loop(net, layer, [pts[i], pts[j]]) <= self._loop(net, layer, pts[i:j + 1]) + 1e-9


def _unit(a, b):
    dx, dy = b[0] - a[0], b[1] - a[1]
    d = math.hypot(dx, dy)
    return (dx / d, dy / d) if d > 1e-9 else (1.0, 0.0)


def _left(u):
    return (-u[1], u[0])


def _dedup(pts):
    out = []
    for p in pts:
        if not out or math.dist(out[-1], p) > 1e-6:
            out.append((float(p[0]), float(p[1])))
    return out


def offset_polyline(pts, d):
    """pts offset by d to the left (mitred at vertices; a corner that folds back is dropped)."""
    pts = _dedup(pts)
    if len(pts) < 2:
        return pts
    norm = [_left(_unit(a, b)) for a, b in zip(pts[:-1], pts[1:])]
    out = [(pts[0][0] + d * norm[0][0], pts[0][1] + d * norm[0][1])]
    for i in range(1, len(pts) - 1):
        n0, n1 = norm[i - 1], norm[i]
        bx, by = n0[0] + n1[0], n0[1] + n1[1]
        bl = math.hypot(bx, by)
        if bl < 1e-6:
            bx, by, s = n0[0], n0[1], d
        else:
            bx, by = bx / bl, by / bl
            cos = bx * n0[0] + by * n0[1]
            s = d / max(cos, 0.33)
        out.append((pts[i][0] + s * bx, pts[i][1] + s * by))
    out.append((pts[-1][0] + d * norm[-1][0], pts[-1][1] + d * norm[-1][1]))
    # drop a vertex whose offset piece runs against its centre piece (the inside of a tight corner)
    i = 1
    while i < len(out) - 1:
        c0 = _unit(pts[i - 1], pts[i])
        o0 = _unit(out[i - 1], out[i])
        if o0[0] * c0[0] + o0[1] * c0[1] < 0:
            del out[i]
            del pts[i]
        else:
            i += 1
    return out


def _cut(pts, f, end):
    """Shorten polyline `pts` by length f at its end (end=True) or start."""
    pts = list(pts)
    if end:
        pts = pts[::-1]
    left = f
    i = 0
    while i < len(pts) - 1:
        L = math.dist(pts[i], pts[i + 1])
        if L > left:
            t = left / L
            q = (pts[i][0] + (pts[i + 1][0] - pts[i][0]) * t, pts[i][1] + (pts[i + 1][1] - pts[i][1]) * t)
            out = [q] + pts[i + 1:]
            return out[::-1] if end else out
        left -= L
        i += 1
    return (pts[::-1] if end else pts)


def _runs(rt):
    """Route segments as [(layer, pts)] in route order."""
    runs = []
    for (l, a, b) in rt.segs:
        if runs and runs[-1][0] == l and math.dist(runs[-1][1][-1], a) < 1e-6:
            runs[-1][1].append(b)
        else:
            runs.append((l, [a, b]))
    return runs


def _clear_ends(sp, net, other, runs, w, step=0.25, tries=12):
    """Shorten each run's outer end until the end piece clears the partner net's pads (the fan-in starts there).
    Only the first and last run have a free end; inner run ends are via sites and stay. `w`: a width or
    a function of the layer."""
    runs = [list(r) for r in runs]
    wf = w if callable(w) else (lambda layer: w)

    def bad(a, b, layer):
        v = sp.track_violations(net, layer, wf(layer), a, b, first=False)
        return any(getattr(x[0], "kind", "") == "pad" and getattr(x[0], "net", "") == other for x in v)

    for idx, is_end in ((0, False), (len(runs) - 1, True)):
        if not runs:
            continue
        layer, pts = runs[idx][0], runs[idx][1]
        pts = list(pts)
        for _ in range(tries):
            if len(pts) < 2:
                break
            a, b = (pts[-2], pts[-1]) if is_end else (pts[0], pts[1])
            if not bad(a, b, layer):
                break
            q = _cut([a, b], step, end=is_end)
            pts = pts[:-2] + q if is_end else q + pts[2:]
        runs[idx] = (layer, pts)
    return runs


def _why(viol, net, layer):
    """A one-line reason for a violation tuple (item or 'edge', distance, needed)."""
    it, dist, need = viol
    owner = f"{getattr(it, 'kind', it)} {getattr(it, 'net', '')!r} {getattr(it, 'owner', '') or ''}"
    return f"{net} on {layer}: {owner} at {dist:.3f}, needs {need:.3f}"


def _with_empty_ends(runs, vias, la, lb):
    """A route that changes layer on its first or last cell has no run on the end layer: add it as a
    one-point run, so len(runs) == len(vias) + 1 and each via joins consecutive runs."""
    runs = [(l, list(p)) for l, p in runs]
    if vias and runs:
        if math.dist(runs[0][1][0], vias[0]) < 1e-6 and (len(runs) <= len(vias)):
            other = next((l for l in la if l != runs[0][0]), runs[0][0])
            runs.insert(0, (other, [runs[0][1][0]]))
        if len(runs) <= len(vias) and math.dist(runs[-1][1][-1], vias[-1]) < 1e-6:
            other = next((l for l in lb if l != runs[-1][0]), runs[-1][0])
            runs.append((other, [runs[-1][1][-1]]))
    return runs


def _bump(a, b, h, side):
    """Straight piece a-b with a 45-degree triangle of height h on `side` (+1 left) at its middle, which adds
    bump_gain(h). No piece of it is parallel to the partner leg, so KiCad sees no coupled stretch at gap g + h."""
    u, L, n = _unit(a, b), math.dist(a, b), _left(_unit(a, b))
    at = lambda x, y: (a[0] + u[0] * x + side * n[0] * y, a[1] + u[1] * x + side * n[1] * y)   # noqa: E731
    return _dedup([a, at(L / 2 - h, 0.0), at(L / 2, h), at(L / 2 + h, 0.0), b])


def bump_gain(h):
    return 2.0 * h * (math.sqrt(2.0) - 1.0)


GAP_EPS = 0.0005   # mm: a coupled gap this far inside its rule's edge counts as at it (nm rounding of offsets)


def coupled_gaps(segs_p, segs_n):
    """KiCad 10's diff-pair coupling (pcbnew/drc/drc_test_provider_diff_pair_coupling.cpp): each track of one leg is
    coupled with the nearest track of the other leg on its layer that is parallel to it (SEG::ApproxParallel, 1 nm) and
    shares a stretch of parallel projection. Segments are (layer, width, a, b). Yields (i, j, gap, overlap) per coupled
    track of `segs_p`, gap = centre distance less the half widths. Obstacles between the two, which make KiCad drop a
    coupling, are not modelled: this is the stricter reading."""
    for i, (lp, wp, a, b) in enumerate(segs_p):
        L = math.dist(a, b)
        if L < 1e-6:
            continue
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        best = None
        for j, (ln, wn, c, d) in enumerate(segs_n):
            if ln != lp or math.dist(c, d) < 1e-6:
                continue
            dc = (c[0] - a[0]) * -uy + (c[1] - a[1]) * ux
            dd = (d[0] - a[0]) * -uy + (d[1] - a[1]) * ux
            if abs(dc - dd) > 1e-6:
                continue
            tc = (c[0] - a[0]) * ux + (c[1] - a[1]) * uy
            td = (d[0] - a[0]) * ux + (d[1] - a[1]) * uy
            ov = min(L, max(tc, td)) - max(0.0, min(tc, td))
            if ov <= 1e-6:
                continue
            gap = abs(dc) - (wp + wn) / 2.0
            if best is None or gap < best[2]:
                best = (i, j, gap, ov)
        if best is not None:
            yield best


def gap_violations(segs_p, segs_n, limits):
    """Coupled tracks of the pair (both legs' view) whose gap lies outside limits(layer) = (min, max), either None:
    what KiCad reports as diff_pair_gap_out_of_range. [(layer, gap, min, max)]."""
    out = []
    for sp_, sn_ in ((segs_p, segs_n), (segs_n, segs_p)):
        for i, j, gap, ov in coupled_gaps(sp_, sn_):
            layer = sp_[i][0]
            mn, mx = limits(layer)
            if (mn is not None and gap < mn - GAP_EPS) or (mx is not None and gap > mx + GAP_EPS):
                out.append((layer, round(gap, 4), mn, mx))
    return out


def _ceil_um(x):
    """x rounded up to whole micrometres (a float of exactly n um stays n um)."""
    return math.ceil(x * 1000.0 - 1e-6) / 1000.0


def _width_bounds(sp, net, layer):
    """(min, max) track width KiCad accepts for `net` on `layer` (board, net class and custom rules; max may be
    None)."""
    mn, _, mx = sp.width_limits(net, layer)
    try:
        tw = R.strictest(sp.rb, "track_width", CN.net_item(sp.info, net, "track", layer), None, layer)
    except Exception:  # noqa: BLE001
        tw = None
    lo = max(mn or 0.0, (tw.min if tw is not None and tw.min else 0.0))
    his = [x for x in (mx, tw.max if tw is not None else None) if x is not None]
    return lo, (min(his) if his else None)


def _rule_width_gap(sp, net_p, net_n, layer):
    """(width, gap) of a pair on `layer` by the board's rules (KiCad's own resolution, haslam.route.rules): the width a
    custom track_width rule or the net class's diff_pair_width asks for on this layer, inside its [min, max]; the gap
    a diff_pair_gap rule (custom, else the net class's) asks for, at least KiCad's clearance between the two legs,
    inside the rule's [min, max]. Neither is rounded past a rule's edge (a 0.1521 mm rule is 0.1521, not 0.153)."""
    nets = sp.board.nets if isinstance(sp.board.nets, dict) else {n.name: n for n in sp.board.nets}
    nc = (getattr(sp.board.rules, "netclasses", {}) or {}).get(getattr(nets.get(net_p), "netclass", ""))
    mn, opt, mx = sp.width_limits(net_p, layer)
    ta = CN.net_item(sp.info, net_p, "track", layer)
    try:
        tw = R.strictest(sp.rb, "track_width", ta, None, layer)
    except Exception:  # noqa: BLE001
        tw = None
    w = (tw.opt if tw is not None and tw.opt else None) or getattr(nc, "diff_pair_width", None) or opt
    lo = max(mn or 0.0, (tw.min if tw is not None and tw.min else 0.0))
    hi = min(x for x in (mx, tw.max if tw is not None else None, 1e9) if x is not None)
    w = round(min(max(w, lo), hi), 6)
    ta, tb = CN.net_item(sp.info, net_p, "track", layer, width=w), CN.net_item(sp.info, net_n, "track", layer, width=w)
    try:
        rule = R.strictest(sp.rb, "diff_pair_gap", ta, tb, layer)
    except Exception:  # noqa: BLE001
        rule = None
    g = (getattr(rule, "opt", None) or getattr(rule, "min", None)) if rule is not None else None
    g = g or getattr(nc, "diff_pair_gap", None)
    try:
        floor = R.strictest(sp.rb, "clearance", ta, tb, layer).min or 0.0
    except Exception:  # noqa: BLE001
        floor = sp._generic_need(net_p, "track", layer)
    g = _ceil_um(max(g or 0.0, floor + 2.5 * TOL))
    if rule is not None and rule.max is not None:
        g = min(g, rule.max)
    if rule is not None and rule.min is not None:
        g = max(g, rule.min)
    return w, round(g, 6)


def _gap_limits(sp, net_p, net_n, layer, w):
    """(min, max) of the diff_pair_gap KiCad checks between the two legs on `layer` (either None)."""
    ta, tb = CN.net_item(sp.info, net_p, "track", layer, width=w), CN.net_item(sp.info, net_n, "track", layer, width=w)
    try:
        rule = R.strictest(sp.rb, "diff_pair_gap", ta, tb, layer)
    except Exception:  # noqa: BLE001
        return (None, None)
    return (rule.min, rule.max)


def _track_allowed(sp, net, layer):
    """False where a custom rule disallows this net's tracks on `layer` (KiCad's items_not_allowed)."""
    try:
        return not R.disallowed(sp.rb, CN.net_item(sp.info, net, "track", layer), layer, "track")
    except Exception:  # noqa: BLE001
        return True


@dataclass
class PairResult:
    p: str
    n: str
    tier: str
    interface: str
    status: str = "pending"                      # laid | failed | skipped; plan() adds kept | no_better
    reason: str = ""
    rules: dict = field(default_factory=dict)    # layer -> [width, gap, gap min, gap max] the pair was laid with
    tracks: list = field(default_factory=list)   # (net, layer, width, a, b)
    via_rec: list = field(default_factory=list)  # (net, x, y, size, drill, uuid)
    radius: int = 99                             # smallest start disc used (index in `radii`)
    items: list = field(default_factory=list)    # Space items committed (rollback)


def end_tree(ends):
    """The ends joined nearest-first (Prim): [(index, index)]."""
    rem, done, edges = list(range(1, len(ends))), [0], []
    while rem:
        i, j = min(((a, b) for a in done for b in rem), key=lambda t: math.dist(ends[t[0]][2], ends[t[1]][2]))
        edges.append((i, j))
        done.append(j)
        rem.remove(j)
    return edges


class Router:
    """Lays one pair at a time in a Space (see the module docstring)."""

    def __init__(self, space, opts=None):
        self.o = _settings.merge("pair_relay", DEFAULTS, opts)
        self.sp, self.board = space, space.board
        self.fan = LegGrid(self.sp, res=self.o["fan_res"], max_cells=MAX_CELLS)
        self.follow = FollowGrid(self.sp, res=self.o["fan_res"], max_cells=MAX_CELLS)
        self.wg, self.gap_lim, self.layers, self.other = {}, {}, list(self.sp.cu), {}
        self._pc = {}
        self.skew_to = 0.0              # mm: the tuner stops here (plan sets it per pair)

    def _w(self, layer):
        """The pair's track width on `layer`."""
        v = self.wg.get(layer)
        return v[0] if v else max((x[0] for x in self.wg.values()), default=0.2)

    def _offs(self, layer):
        """Centreline to leg centre on `layer`: (w + g) / 2."""
        v = self.wg.get(layer) or (max(x[0] for x in self.wg.values()), max(x[1] for x in self.wg.values()))
        return (v[0] + v[1]) / 2.0

    def _viol(self, net, layer, w, a, b):
        """Space.track_violations of a leg piece, where the partner leg's tracks and vias count at KiCad's
        clearance between the two nets: the pair's gap is the diff_pair_gap rule's, checked by _gap_bad (Space
        holds coupled nets to the gap itself, which a gap rule with max = min leaves no room for)."""
        other = self.other.get(net)
        v = self.sp.track_violations(net, layer, w, a, b, first=False)
        if not v or not other:
            return v
        keep = []
        for x in v:
            it = x[0]
            if getattr(it, "kind", "") in ("track", "via") and getattr(it, "net", "") == other:
                if x[1] >= self._partner_clearance(net, other, layer) + TOL:
                    continue
            keep.append(x)
        return keep

    def _partner_clearance(self, net, other, layer):
        key = (net, other, layer)
        c = self._pc.get(key)
        if c is None:
            sp = self.sp
            try:
                c = R.strictest(sp.rb, "clearance", CN.net_item(sp.info, net, "track", layer, width=self._w(layer)),
                                CN.net_item(sp.info, other, "track", layer, width=self._w(layer)), layer).min or 0.0
            except Exception:  # noqa: BLE001
                c = sp._generic_need(net, "track", layer)
            self._pc[key] = c
        return c

    def _gap_bad(self, res, pr, tracks=None):
        """The pair's coupled pieces whose gap breaks its diff_pair_gap rule (gap_violations), on `tracks`
        (default the pair's tracks so far)."""
        tr = res.tracks if tracks is None else tracks
        P = [(l, w, a, b) for n, l, w, a, b in tr if n == pr.p]
        N = [(l, w, a, b) for n, l, w, a, b in tr if n == pr.n]
        return gap_violations(P, N, lambda l: self.gap_lim.get(l, (None, None)))

    def _pads_of(self, net):
        return [it for it in self.sp.pads if it.net == net and it.pos is not None]

    def ends(self, p, n):
        """Ends of the pair: [(pad P, pad N, midpoint)]. A pad of N matched by at most one pad of P."""
        A, B = self._pads_of(p), self._pads_of(n)
        used = set()
        out = []
        for a in sorted(A, key=lambda it: (it.fp or "", it.owner)):
            best = None
            for b in B:
                if id(b) in used:
                    continue
                d = math.dist(a.pos, b.pos)
                same = a.fp == b.fp
                cost = d + (0.0 if same else 2.0)
                if d <= self.o["end_mm"] and (best is None or cost < best[0]):
                    best = (cost, b)
            if best is not None:
                used.add(id(best[1]))
                b = best[1]
                out.append((a, b, ((a.pos[0] + b.pos[0]) / 2.0, (a.pos[1] + b.pos[1]) / 2.0)))
        # ends that sit on top of each other (a USB-C receptacle's A and B rows: the same two
        # nets on both rows) are one end: the spine lands on the first, the bridge ties the other
        kept = []
        for e in out:
            if all(math.dist(e[2], k[2]) > max(1.0, 1.5 * math.dist(e[0].pos, e[1].pos)) for k in kept):
                kept.append(e)
        # each end may land on any same-net pad within reach (a USB-C row has the partner on both sides)
        r = self.o["end_group_mm"]
        return [(a, b, m, [a] + [x for x in A if x is not a and math.dist(x.pos, m) <= r],
                 [b] + [x for x in B if x is not b and math.dist(x.pos, m) <= r]) for a, b, m in kept]

    def plane_layers(self):
        """Inner copper layers one net's zones fill mostly: not for pairs."""
        sp = self.sp
        out = set()
        if sp.outline is None:
            return out
        area = sp.outline.area or 1.0
        by = {}
        for n, l, g, _ in sp.zones:
            by.setdefault(l, {}).setdefault(n, []).append(g)
        from shapely.ops import unary_union
        for l in sp.cu[1:-1]:
            for n, gs in by.get(l, {}).items():
                if unary_union(gs).area >= 0.5 * area:
                    out.add(l)
                    break
        return out

    def order(self, pairs):
        """High-speed tiers first, short pairs before long ones within a tier."""
        rank = dict(rule=0, interface=1, name=2)
        def span(pr):
            ends = self.ends(pr.p, pr.n)
            if len(ends) < 2:
                return 1e9
            return max(math.dist(a[2], b[2]) for a in ends for b in ends)
        return sorted(pairs, key=lambda pr: (rank.get(pr.tier, 3), span(pr)))

    def _rules(self, pr):
        """The layers the pair may run on and its width and gap on each, by the board's rules; False without a layer."""
        sp = self.sp
        planes = self.plane_layers()
        self.layers = [l for l in sp.cu if l not in planes and _track_allowed(sp, pr.p, l) and _track_allowed(sp, pr.n, l)]
        self.wg = {l: _rule_width_gap(sp, pr.p, pr.n, l) for l in self.layers}
        self.gap_lim = {l: _gap_limits(sp, pr.p, pr.n, l, self.wg[l][0]) for l in self.layers}
        self.other = {pr.p: pr.n, pr.n: pr.p}
        return bool(self.layers)

    def beside(self, res, pr, net, vias):
        """`net` laid along its partner's copper as it stands in the space (FollowGrid), its pads joined end by end.
        None when committed (into res), else why not (nothing committed)."""
        sp, k = self.sp, 0 if net == pr.p else 1
        g = self.follow
        g.partner = [(next(iter(it.layers)), list(it.geom.coords)) for it in sp.existing + sp.routed
                     if it.kind == "track" and it.net == self.other[net]]
        g.near = min(v[0] + v[1] for v in self.wg.values())
        ends, n0 = self.ends(pr.p, pr.n), len(res.items)
        why = None
        for i, j in end_tree(ends):
            src, dst = ([Anchor(x.geom, tuple(sorted(x.layers)), x.pos, kind="pad") for x in ends[e][3 + k]] for e in (i, j))
            if not self._connect(g, res, res.items, net, src, dst, self.layers, vias):
                why = f"no way for {net} from {ends[i][k].owner} to {ends[j][k].owner}"
                break
        why = why or self._join(res, net, self._pads_of(net), vias)
        if why is None and self._gap_bad(res, pr, self._all_tracks(pr)):
            why = "coupled pieces break the pair's gap rule"
        if why is not None:
            drop = res.items[n0:]
            del res.items[n0:]
            self._undo_keep(res, drop)
        return why

    def _all_tracks(self, pr):
        return [(it.net, next(iter(it.layers)), it.width, a, b) for it in self.sp.existing + self.sp.routed
                if it.kind == "track" and it.net in (pr.p, pr.n) for a, b in zip(it.geom.coords[:-1], it.geom.coords[1:])]

    def route(self, pr, vias=True, first=0):
        """The pair laid as one object, committed to the space (PairResult.items), or a failed result with nothing
        committed. `vias`: False keeps the whole pair free of vias; `first`: the smallest start disc tried (index in
        `radii`); the smallest one used comes back in `res.radius`, so a caller can ask for the next candidate."""
        sp = self.sp
        res = PairResult(pr.p, pr.n, pr.tier, pr.interface)
        ends = self.ends(pr.p, pr.n)
        if len(ends) < 2:
            res.status, res.reason = "skipped", f"{len(ends)} pad ends found"
            return res
        if not self._rules(pr):
            res.status, res.reason = "skipped", "no layer allows the pair's tracks"
            return res
        layers = self.layers
        w = max(v[0] for v in self.wg.values())
        g = max(v[1] for v in self.wg.values())
        res.rules = {l: [v[0], v[1], *self.gap_lim[l]] for l, v in self.wg.items()}
        D, d = sp.via_size(pr.p)
        try:
            pitch_vv = D + sp.eff.clearance(pr.p, pr.n, sp.cu[0]).via_via
        except Exception:  # noqa: BLE001
            pitch_vv = D + sp._generic_need(pr.n, "via", sp.cu[0])
        pitch_vv = max(pitch_vv, d + (sp.settings.get("hole_to_hole") or 0.0)) + 2 * TOL
        env = PairGrid(sp, pitch_vv=pitch_vv, res=self.o["envelope_res"], max_cells=MAX_CELLS)
        # the pads beside an end (the second row of a USB-C receptacle) are joined after the legs, or, where the legs
        # then shut them in, before
        groups = any(len(e[3]) + len(e[4]) > 2 for e in ends)
        for before in (False, True) if groups else (False,):
            res.radius = 99
            why = next((x for e in ends for net, pads in ((pr.p, e[3]), (pr.n, e[4]))
                        if (x := self._join(res, net, pads, vias))), None) if before else None
            for i, j in end_tree(ends) if why is None else ():
                got = self._spine(res, pr, ends[i], ends[j], w, g, env, layers, pitch_vv, D, d, vias, first)
                if got != "ok":
                    why = got
                    break
            if why is None:
                why = self._join(res, pr.p, self._pads_of(pr.p), vias) or self._join(res, pr.n, self._pads_of(pr.n), vias)
            if why is None and self._gap_bad(res, pr):
                why = "coupled pieces break the pair's gap rule"
            if why is None:
                res.status = "laid"
                return res
            self._rollback(res)
            res.status, res.reason = "failed", why
        return res

    def _join(self, res, net, pads, vias):
        """The `pads` of `net` joined to one another over the net's copper (the first pad's part grows). None, or why a pad
        stays open."""
        sp = self.sp
        for pad in pads[1:]:
            trunk = sp.component(net, [(pads[0].geom, pads[0].layers)])
            if any(it is pad for it in trunk):
                continue
            src = Anchor(pad.geom, tuple(sorted(pad.layers)), pad.pos, kind="pad")
            tgt = [Anchor(it.geom, tuple(sorted(it.layers)), it.pos if it.kind == "pad" else None, kind=it.kind)
                   for it in trunk]
            near = min(tgt, key=lambda a: a.geom.distance(pad.geom))
            win = self.fan.window([src, near])
            if not self._connect(self.fan, res, res.items, net, [src], tgt, self.layers, vias, win):
                return f"pad {pad.owner} of {net} not joined"
        return None

    def _connect(self, grid, res, added, net, src, dst, layers, vias, window=None, start=None):
        """One route of `grid` (LegGrid) from `src` to `dst`, committed: at the rule width, else necked at the pads. False
        without one (what was added stays in `added`: the caller undoes it). `start`: (layer, point) the route must begin at."""
        full = {l: self._w(l) for l in layers}
        thin = {l: min(_width_bounds(self.sp, net, l)[0] or w, w) for l, w in full.items()}
        grid.full, grid.pitch = full, 2.0 * self._offs(layers[0]) if layers else 1.0
        grid.at = [a for a in [*src, *dst] if a.kind == "pad"]
        for neck in (None, thin) if any(thin[l] < full[l] - 1e-6 for l in full) else (None,):
            grid.neck, grid._necked = neck, {}
            rt = grid.connect(net, src, dst, min((neck or full).values()), list(layers), via=vias and len(layers) > 1, window=window,
                              count=False) if layers else None
            if rt is not None and rt.segs:
                if start is not None and math.dist(start[1], rt.segs[0][1]) > 1e-6:
                    rt.segs = [(start[0], tuple(start[1]), rt.segs[0][1]), *rt.segs]
                return self._commit(res, added, net, rt, full, neck)
        return False

    def _pieces(self, net, layer, a, b, full, thin):
        """The piece a-b as [(width, a, b)]: the rule width wherever it fits, else `thin`; None where neither does."""
        if not self._viol(net, layer, full, a, b):
            return [(full, a, b)]
        if thin is None or thin >= full - 1e-6 or self._viol(net, layer, thin, a, b):
            return None
        n = max(1, math.ceil(math.dist(a, b) / self.o["fan_res"]))
        at = [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n + 1)]
        out = []
        for u, v in zip(at[:-1], at[1:]):
            w = thin if self._viol(net, layer, full, u, v) else full
            if out and out[-1][0] == w:
                out[-1] = (w, out[-1][1], v)
            else:
                out.append((w, u, v))
        return out

    def _commit(self, res, added, net, rt, full, neck=None):
        """A route's tracks and vias checked and added to the space and `added`; False at the first violation (what
        was added stays in `added`: the caller undoes it). `full`, `neck`: {layer: width}, the neck only where the full
        width does not fit."""
        sp = self.sp
        for l, a, b in rt.segs:
            pieces = self._pieces(net, l, a, b, full[l], (neck or {}).get(l))
            if pieces is None:
                return False
            added += [self._add_track(res, net, l, w, u, v) for w, u, v in pieces]
        D, d = sp.via_size(net)
        for (x, y) in rt.vias:
            if sp.via_violations(net, x, y, size=D, drill=d, first=True):
                return False
            added.append(self._add_via(res, net, x, y, D, d))
        return True

    def _spine(self, res, pr, e1, e2, w, g, env, layers, pitch_vv, D, d, vias, first):
        sp, o = self.sp, self.o
        w_env = 2.0 * w + g
        offs = (w + g) / 2.0
        # end layers: where both pads of each end have copper
        la = sorted(set(e1[0].layers) & set(e1[1].layers) & set(layers))
        lb = sorted(set(e2[0].layers) & set(e2[1].layers) & set(layers))
        if not la or not lb:
            return "end pads not on a usable layer"
        reasons = []
        for k, r in enumerate(o["radii"]):
            if k < first:
                continue
            got = self._try_radius(res, pr, e1, e2, w, g, env, layers, pitch_vv, D, d, la, lb, offs, w_env, r, vias)
            if got == "ok":
                res.radius = min(res.radius, k)
                return "ok"
            reasons.append(f"r={r}: {got}")
        # only a very short pair, where a spine cannot start and end clear of the pads, goes without one;
        # a longer pair the spine cannot close stays with the bridge, uncoupled is not better locked
        if math.dist(e1[2], e2[2]) < 2 * max(o["radii"]) and self._short(res, pr, e1, e2, w, vias):
            return "ok"
        return "; ".join(reasons)

    def _short(self, res, pr, e1, e2, w, vias):
        """A pair whose ends lie too close for a spine between them: each leg from pad to pad, the second beside the first."""
        for order in ((pr.p, pr.n), (pr.n, pr.p)):
            added = []
            if all(self._leg(res, added, net, e1[k], e2[k], w, vias) for net in order for k in (0 if net == pr.p else 1,)) \
                    and not self._gap_bad(res, pr):
                self._tune(res, added, pr)
                res.items += added
                return True
            self._undo_keep(res, added)
        return False

    def _leg(self, res, added, net, a, b, w, vias):
        """Pad a to pad b on their layers, at the pair's width or its neck."""
        src, tgt = (Anchor(x.geom, tuple(sorted(x.layers)), x.pos, kind="pad") for x in (a, b))
        ls = [l for l in self.sp.cu if (l in a.layers or l in b.layers) and l in self.layers]
        return self._connect(self.fan, res, added, net, [src], [tgt], ls, vias)

    def _try_radius(self, res, pr, e1, e2, w, g, env, layers, pitch_vv, D, d, la, lb, offs, w_env, r, vias_ok):
        """One spine with its legs and fan-ins at start radius r; "ok" when committed, else the reason."""
        sp = self.sp
        r0 = max(r, 0.6 * math.dist(e1[0].pos, e1[1].pos))
        r1 = max(r, 0.6 * math.dist(e2[0].pos, e2[1].pos))
        with merged(sp, pr.p, pr.n, e1[3] + e1[4] + e2[3] + e2[4]):
            src = [Anchor(Point(e1[2]).buffer(r0, quad_segs=6), (l,), None, kind="free") for l in la]
            dst = [Anchor(Point(e2[2]).buffer(r1, quad_segs=6), (l,), None, kind="free") for l in lb]
            rt = env.connect(pr.p, src, dst, w_env, layers, via=vias_ok and len(layers) > 1, skip=(), count=False)
        if rt is None or not rt.segs:
            return f"no spine path (r={r})"
        runs = _runs(rt)
        runs = _with_empty_ends(runs, rt.vias, la, lb)
        why = "legs do not verify"
        for start, swaps in self._sides(runs, offs, e1, e2):
            for margin in (0.0, D / 2, D):       # straight run between the legs' coupled part and the vias
                legs, via_sites = self._legs(pr, runs, list(rt.vias), start, swaps, pitch_vv, D, margin, env)
                if legs is None:
                    continue
                why = self._lay(res, pr, legs, via_sites, e1, e2, w, D, d, vias_ok)
                if why == "ok" or not rt.vias:
                    break
            if why == "ok":
                return "ok"
        return why

    def _lay(self, res, pr, legs, via_sites, e1, e2, w, D, d, vias_ok):
        """Both legs, their vias and fan-ins, checked and committed; "ok", or the first rule broken (nothing left)."""
        sp, added = self.sp, []
        # the legs' first and last pieces run over the end pads; a piece the partner's pad would clear only
        # narrowly is left to the fan-in
        other = {pr.p: pr.n, pr.n: pr.p}
        for net in (pr.p, pr.n):
            legs[net] = _clear_ends(sp, net, other[net], legs[net], self._w)
        if any(not pts for net in (pr.p, pr.n) for layer, pts in legs[net]):
            return "legs do not verify"
        for net in (pr.p, pr.n):
            for (layer, pts) in legs[net]:
                wl = self._w(layer)
                for a, b in zip(pts[:-1], pts[1:]):
                    v = self._viol(net, layer, wl, a, b)
                    if v:
                        self._undo_keep(res, added)
                        return "legs break a rule: " + _why(v[0], net, layer)
                    added.append(self._add_track(res, net, layer, wl, a, b))
        bad = self._gap_bad(res, pr)
        if bad:
            self._undo_keep(res, added)
            return f"legs break the gap rule: {bad[0]}"
        for net in (pr.p, pr.n):
            for (x, y) in via_sites[net]:
                v = sp.via_violations(net, x, y, size=D, drill=d, first=True)
                if v:
                    self._undo_keep(res, added)
                    return "via pair breaks a rule: " + _why(v[0], net, "")
                added.append(self._add_via(res, net, x, y, D, d))
        for e, end_idx in ((e1, 0), (e2, -1)):
            pts = {net: (legs[net][end_idx][0], legs[net][end_idx][1][0 if end_idx == 0 else -1]) for net in (pr.p, pr.n)}
            pad = {pr.p: e[3], pr.n: e[4]}
            order = sorted((pr.p, pr.n), key=lambda net: -min(math.dist(pts[net][1], x.pos) for x in pad[net]))   # the farther pad first
            done = False
            for attempt in (order, order[::-1]):
                n0 = len(added)
                good = all(self._fan_in(res, added, net, pad[net], pts[net][0], pts[net][1], w, vias_ok) for net in attempt)
                if good and self._gap_bad(res, pr):
                    good = False          # the two fan-ins run parallel at a gap the pair's rule does not allow
                if good:
                    done = True
                    break
                for rec in added[n0:]:
                    self.sp.remove([rec[1]])
                    self._forget(res, rec)
                del added[n0:]
            if not done:
                self._undo_keep(res, added)
                return f"fan-in at {e[0].owner}"
        self._tune(res, added, pr)
        res.items += added
        return "ok"

    def _forget(self, res, rec):
        if rec[0] == "t":
            res.tracks.remove(rec[2])
        else:
            res.via_rec = [v for v in res.via_rec if v[5] != rec[3]]

    def _undo_keep(self, res, added):
        for rec in added:
            self.sp.remove([rec[1]])
            self._forget(res, rec)
        added.clear()

    def _sides(self, runs, offs, e1, e2):
        """[(side of P at the start: +1 left, via indices where the legs change sides)], best first: the sides with the
        shortest fan-ins at each end. Ends that want opposite sides need one crossing, which a pair of vias placed along
        the route gives without either leg taking a via more; else the side with the shorter fan-ins in total."""
        pts = _dedup([p for _, run in runs for p in run])
        def cost(at, u, e, side):
            n = _left(u)
            q = [(at[0] + k * side * n[0] * offs, at[1] + k * side * n[1] * offs) for k in (1, -1)]
            return sum(min(math.dist(a, x.pos) for x in pads) for a, pads in zip(q, (e[3], e[4])))
        a = {k: cost(pts[0], _unit(pts[0], pts[1]), e1, k) for k in (1.0, -1.0)}
        b = {k: cost(pts[-1], _unit(pts[-2], pts[-1]), e2, k) for k in (1.0, -1.0)}
        s0, s1 = min(a, key=a.get), min(b, key=b.get)
        both = min((1.0, -1.0), key=lambda k: a[k] + b[k])
        out = [(s0, (i,)) for i in range(len(runs) - 1)] if s0 != s1 else []
        return out + [(both, ()), (-both, ())]

    def _legs(self, pr, runs, vias, start, swaps, pitch_vv, D, margin, env):
        """Per net, [(layer, polyline)] along the route, ending in via sites: (legs, via sites), or (None, None). P runs
        on side `start` (+1 left) until a via in `swaps`. A pair of vias stands across the route, or at a swap along it:
        there the leg that takes the far via passes the near one on its own side, and on the next layer the other leg
        passes the far one, so both legs keep one length."""
        if len(vias) != len(runs) - 1:
            return None, None
        half = pitch_vv / 2.0
        sites = []                                      # per via: (centre, axis, along?)
        for i, v in enumerate(vias):
            a = _dedup([p for _, pts in runs[:i + 1] for p in pts])
            b = _dedup([p for _, pts in runs[i + 1:] for p in pts])
            d0 = _unit(a[-2], a[-1]) if len(a) >= 2 else _unit(b[0], b[1])
            d1 = _unit(b[0], b[1]) if len(b) >= 2 else d0
            if d0[0] * d1[0] + d0[1] * d1[1] < -1e-6:   # the route turns back over itself
                return None, None
            t = _unit((0.0, 0.0), (d0[0] + d1[0], d0[1] + d1[1]))
            ideal = t if i in swaps else _left(t)
            # the axis the raster found room for that is nearest the ideal one, turned at most half its 45-degree step
            ax = max((k for c in env.axes_at(*v) for k in (c, (-c[0], -c[1]))), key=lambda c: c[0] * ideal[0] + c[1] * ideal[1])
            if ax[0] * ideal[0] + ax[1] * ideal[1] < math.cos(math.pi / 8) - 1e-6:
                return None, None
            sites.append((v, ax, i in swaps))
        legs, via_sites = {pr.p: [], pr.n: []}, {pr.p: [], pr.n: []}
        for net, sign in ((pr.p, 1.0), (pr.n, -1.0)):
            s = sign * start
            for k, (layer, pts) in enumerate(runs):
                offs = self._offs(layer)
                by = pitch_vv - D / 2.0 + self._w(layer) / 2.0      # centre distance a leg keeps from the partner's via
                c = _dedup(pts)
                for i, end in ((k - 1, False), (k, True)):
                    if 0 <= i < len(sites) and len(c) >= 2:
                        c = _cut(c, margin + (half + by * math.tan(math.pi / 8) + max(by - offs, 0.0) if sites[i][2] else max(0.0, half - offs)), end=end)
                leg = offset_polyline(c, s * offs) if len(c) >= 2 else []
                for i, end in ((k - 1, False), (k, True)):
                    if not 0 <= i < len(sites):
                        continue
                    v, ax, along = sites[i]
                    # which of the two vias this net takes: side P holds before a swap decides, so it is the same on
                    # both layers (s here is the side on this layer; after a swap it has the other sign)
                    side0 = s if end or not along else -s
                    at = (v[0] + side0 * ax[0] * half, v[1] + side0 * ax[1] * half)
                    tip = [at]
                    if along and (side0 > 0) == end:    # this leg passes the partner's via on this layer
                        # at centre distance `by` all the way: aside at 45 degrees, straight past it, then down the
                        # tangent of that circle into its own via
                        u, f = _left(ax), (side0 * ax[0], side0 * ax[1])
                        near = (v[0] - f[0] * half, v[1] - f[1] * half)
                        past = by * math.tan((math.pi / 2 - math.acos(min(1.0, by / pitch_vv))) / 2)
                        tip = [(near[0] + f[0] * x + s * u[0] * by, near[1] + f[1] * x + s * u[1] * by)
                               for x in (-by * math.tan(math.pi / 8), past)] + [at]
                    leg = leg + tip if end else tip[::-1] + leg
                    if end:
                        via_sites[net].append(at)
                        if along:
                            s = -s
                            break
                leg = _dedup(leg)
                if not leg:
                    return None, None
                legs[net].append((layer, leg))
        return legs, via_sites

    def _add_track(self, res, net, layer, w, a, b):
        uid = W.new_uuid()
        it = self.sp.add_track(net, layer, w, a, b, owner="pair", uuid=uid)
        rec = (net, layer, w, a, b)
        res.tracks.append(rec)           # the same object as the record returned: fan-in tags and the tuner use identity
        return ("t", it, rec, uid)

    def _add_via(self, res, net, x, y, D, d):
        uid = W.new_uuid()
        it = self.sp.add_via(net, x, y, owner="pair", size=D, drill=d, uuid=uid)
        res.via_rec.append((net, x, y, D, d, uid))
        return ("v", it, (net, x, y, D, d), uid)

    def _rollback(self, res):
        for kind, it, rec, uid in res.items:
            self.sp.remove([it])
        res.items = []
        res.tracks, res.via_rec = [], []

    def _fan_in(self, res, added, net, pad, layer, end_pt, w, vias_ok):
        """Join leg end `end_pt` on `layer` to `pad`."""
        sp = self.sp
        pads = pad if isinstance(pad, (list, tuple)) else [pad]
        if any(layer in x.layers and x.geom.distance(Point(end_pt)) <= 1e-6 for x in pads):
            return True
        src = Anchor(Point(end_pt).buffer(0.02, quad_segs=4), (layer,), end_pt, kind="free")
        tgt = [Anchor(x.geom, tuple(sorted(x.layers)), x.pos, kind="pad") for x in pads]
        win = self.fan.window([src] + tgt, margin=2.0)
        # the pad on this leg's layer first; through another layer (a twist) when the plane is blocked
        for vias in (False, True) if vias_ok else (False,):
            ls = [layer] if not vias else [l for l in sp.cu if l == layer or any(l in x.layers for x in pads) or l in (sp.cu[0], sp.cu[-1])]
            ls = [l for l in ls if l == layer or l in self.layers]
            n0 = len(added)
            if self._connect(self.fan, res, added, net, [src], tgt, ls, vias, win, start=(layer, end_pt)):
                return True
            drop = added[n0:]
            del added[n0:]
            self._undo_keep(res, drop)
        return False

    # ------------------------------------------------------------------ skew
    def _tune(self, res, added, pr, fixed=None):
        """Lengthen the shorter leg by triangles in the pieces laid last-to-first by length (the short pieces lie near
        the corners and fan-ins the mismatch comes from), until the skew is `skew_to` or no piece takes one. `fixed`: {net: mm} of its copper
        not in `added`."""
        def length(net):
            return (fixed or {}).get(net, 0.0) + sum(math.dist(e[2][3], e[2][4]) for e in added if e[0] == "t" and e[2][0] == net)
        while True:
            skew = length(pr.p) - length(pr.n)
            need = abs(skew) - self.skew_to
            if need <= self.o["fan_res"]:
                return
            short = pr.n if skew > 0 else pr.p
            # low triangles first (n of height h/n open 1/n of the loop one of height h does), higher where none fits
            full = need / bump_gain(1.0)
            h = min(full, self._offs(self.layers[0]) * 2.0)
            while not self._bump_in(res, added, pr, short, h):
                if h >= full:
                    return
                h = min(full, 2.0 * h)

    def _bump_in(self, res, added, pr, net, h):
        """One triangle of height h in a straight piece of `net`; True when one was placed."""
        cand = [e for e in added if e[0] == "t" and e[2][0] == net and math.dist(e[2][3], e[2][4]) > 2.5 * h]
        for e in sorted(cand, key=lambda e: math.dist(e[2][3], e[2][4])):
            _, it, rec, _uid = e
            _n, layer, wd, a, b = rec
            for side in (1.0, -1.0):
                pts = _bump(a, b, h, side)
                pieces = list(zip(pts[:-1], pts[1:]))
                if self._gap_bad(res, pr, [t for t in res.tracks if t is not rec] + [(net, layer, wd, u, v) for u, v in pieces]):
                    continue
                if any(self._viol(net, layer, wd, u, v) for u, v in pieces):
                    continue
                self.sp.remove([it])
                self._forget(res, e)
                added.remove(e)
                added += [self._add_track(res, net, layer, wd, u, v) for u, v in pieces]
                return True
        return False


# ----------------------------------------------------------------------------- the pair's measures
def loop_width(s, h):
    """Effective width (mm) of the loop two legs s apart carry their current round, h above a plane (inf: none): the
    inductance per length of two wires over a plane is (mu0 / pi) ln(s_eff / r), s_eff = s / sqrt(1 + (s / 2h)^2) (images),
    so near legs count their spacing and far legs saturate at 2h, each returning in the plane under it."""
    return s / np.sqrt(1.0 + (s / (2.0 * h)) ** 2)


def width_step(w, w0, h, s):
    """Relative step of the characteristic impedance where a track w0 wide, h above its plane, becomes w wide (microstrip in
    air, Hammerstad-Jensen: the dielectric scales both widths nearly alike). Without a plane (h inf) the partner s away is
    the return: two strips, each a wire of radius w / 4."""
    from haslam.physics.kernels import z0_air_hj
    if math.isinf(h):
        a, b = math.log(4.0 * s / min(w, 2.0 * s)), math.log(4.0 * s / min(w0, 2.0 * s))
    else:
        a, b = z0_air_hj(w, h), z0_air_hj(w0, h)
    return abs(a / b - 1.0)


def tree_skew(edges, diff):
    """The largest length difference between the legs from one end of the pair to another, over the tree `edges` of its ends
    with `diff` (leg P less leg N, mm, from the first end to the second) per edge. Ends a chain only passes (an ESD part)
    do not count by themselves."""
    near = {}
    for (i, j), d in zip(edges, diff):
        near.setdefault(i, []).append((j, d))
        near.setdefault(j, []).append((i, d))
    tips = [i for i, n in near.items() if len(n) != 2]
    worst = 0.0
    for a in tips:
        todo = [(a, None, 0.0)]
        while todo:
            i, back, d = todo.pop()
            if i in tips:
                worst = max(worst, abs(d))
            todo += [(j, i, d + x) for j, x in near[i] if j != back]
    return worst


def _plane_gap(sp, layer, xy):
    """Distance (mm) from `layer` to the nearest adjacent copper layer with a zone over each point; inf without one."""
    import shapely
    out = np.full(len(xy), np.inf)
    i = sp.cu.index(layer)
    for j in (i - 1, i + 1):
        if 0 <= j < len(sp.cu):
            h = abs(sp.z[sp.cu[i]] - sp.z[sp.cu[j]])
            for _n, l, g, _r in sp.zones:
                if l == sp.cu[j]:
                    out[shapely.contains_xy(g, xy[:, 0], xy[:, 1]) & (out > h)] = h
    return out


def measure(sp, router, pr, board, limit_mm=None):
    """What the pair's copper in the space is worth; None when the pair has fewer than two ends. opens: groups of pads
    not joined by the nets' copper (zones not counted), less one a net. With the ends joined also: loop_mm2, the
    pair's signal loop, the sum over its pad-to-pad length of loop_width(distance to the partner), which is
    what it radiates and picks up by; skew_mm, the legs' length difference between two ends over `limit_mm`
    (tree_skew); off_width_mm, the copper's length off the rule width, each piece times its impedance step (width_step);
    vias; via_diff, the legs' via counts
    apart; length_mm, the mean leg (a description)."""
    from scipy.spatial import cKDTree
    from haslam.bus import copper as C
    ends = router.ends(pr.p, pr.n)
    if len(ends) < 2:
        return None
    pads = [p for f in board.footprints for p in f.pads]
    graph, nv, opens, off = {}, {}, 0, 0.0
    for net in (pr.p, pr.n):
        segs, vias = [], []
        for it in (it for it in sp.existing + sp.routed if it.net == net):
            if it.kind == "track":
                c = list(it.geom.coords)
                l = next(iter(it.layers))
                segs += [(a[0], a[1], b[0], b[1], l, it.width) for a, b in zip(c[:-1], c[1:])]
                w0, g0 = router.wg.get(l, (it.width, 0.0))
                if abs(it.width - w0) > 1e-6 and it.geom.length > 0:
                    n = max(1, int(it.geom.length / C.SAMPLE))
                    at = np.array([it.geom.interpolate((k + 0.5) / n, normalized=True).coords[0] for k in range(n)])
                    off += sum(width_step(it.width, w0, float(h), w0 + g0) for h in _plane_gap(sp, l, at)) * it.geom.length / n
            elif it.kind == "via":
                vias.append(SimpleNamespace(x=it.geom.x, y=it.geom.y, size=it.width))
        nv[net] = len(vias)
        graph[net] = C.NetGraph(segs, vias, [p for p in pads if p.net == net])
        left = router._pads_of(net)
        opens -= 1
        while left:
            opens += 1
            got = {id(it) for it in sp.component(net, [(left[0].geom, left[0].layers)])} | {id(left[0])}
            left = [x for x in left if id(x) not in got]
    out = dict(opens=opens, off_width_mm=off)
    tree, diff = end_tree(ends), []
    length, loop = {pr.p: 0.0, pr.n: 0.0}, 0.0
    for i, j in tree:
        pts, leg = [], []
        for k, net in ((0, pr.p), (1, pr.n)):
            at = []
            for e in (ends[i], ends[j]):
                x0, y0, x1, y1 = e[k].geom.bounds
                at.append(graph[net].attach(e[k].pos[0], e[k].pos[1], sorted(e[k].layers), x1 - x0, y1 - y0))
            path = graph[net].dijkstra(*at)
            if path is None:
                return out
            m = C.lane_metrics([C.polyline_from(graph[net], path)])
            length[net] += m["length"]
            leg.append(m["length"])
            pts.append((m, np.array([(x, y, sp.z[l]) for x, y, l, _s in m["samples"]]).reshape(-1, 3)))
        diff.append(leg[0] - leg[1])
        for (m, a), (_m, b) in (pts, pts[::-1]):
            if not len(a) or not len(b):
                continue
            s = cKDTree(b).query(a)[0]
            h = np.full(len(a), np.inf)
            lay = np.array([l for _x, _y, l, _s in m["samples"]])
            for l in set(lay):
                h[lay == l] = _plane_gap(sp, l, a[lay == l])
            loop += float(loop_width(s, h).mean()) * m["length"] / 2.0
    skew = tree_skew(tree, diff)
    out.update(loop_mm2=loop, skew_mm=skew if limit_mm is None else max(0.0, skew - limit_mm), vias=sum(nv.values()),
               via_diff=abs(nv[pr.p] - nv[pr.n]), length_mm=sum(length.values()) / 2.0)
    return out


def better(old, new, tol):
    """True when the new pair dominates the old: no more opens, vias or via difference, skew and length off the
    rule width no worse by more than `tol` mm (the search's grid step), and fewer opens or a smaller loop (by more than the grid step along its length)."""
    if old is None or new is None or "vias" not in new or new["opens"] > old["opens"]:
        return False
    if "vias" not in old:
        return new["opens"] < old["opens"]
    return new["vias"] <= old["vias"] and new["via_diff"] <= old["via_diff"] and new["skew_mm"] <= old["skew_mm"] + tol \
        and new["off_width_mm"] <= old["off_width_mm"] + tol \
        and (new["opens"] < old["opens"] or new["loop_mm2"] < old["loop_mm2"] - tol * new["length_mm"])


# ----------------------------------------------------------------------------- the budget
# What one pair's candidates take (_candidates: starts, leads, turns, pads joined): searches, and rasters of the whole pads'
# window on every copper layer. The largest of 8 pairs on 3 stored boards (searches 45-233, rasters 20-79; 12 pads the most);
# the work follows the window's cells and the pads to join, hardly the copper near it.
SEARCHES = 233
RASTERS = 79
MAX_CELLS = 1_500_000           # cells of one layer of a search (the grid is coarser on a larger window)


def _wanted(board, o):
    from haslam.circuit.brief import build
    return [p for p in PAIRS.detect(board, brief=build(board)) if p.tier in tuple(o["tiers"])]


def pair_need(board, pr, o):
    """Counted seconds re-laying one pair takes at most: SEARCHES searches and RASTERS rasters of the pads' window
    (GridRouter.window's margin and cell limit) at the search's grid step on every copper layer."""
    at = [(q.x, q.y) for f in board.footprints for q in f.pads if q.net in (pr.p, pr.n)]
    if not at:
        return 0.0
    (x0, y0), (x1, y1) = np.min(at, axis=0), np.max(at, axis=0)
    m = max(2.0, 0.35 * max(x1 - x0, y1 - y0))
    cells = min((x1 - x0 + 2 * m) * (y1 - y0 + 2 * m) / o["fan_res"] ** 2, MAX_CELLS)
    return SEARCHES * _budget.RATES["crit_search"] \
        + RASTERS * _budget.RATES["pair_cells"] * cells * sum(l.endswith(".Cu") for l in board.layers)


def need(board_path, opts=None):
    """Counted seconds the part needs on `board_path` (routed or not): every pair's pair_need and the board's loading."""
    from haslam.board.kicad_file import load
    o = _settings.merge("pair_relay", DEFAULTS, opts)
    board = load(board_path)
    mb = Path(board_path).stat().st_size / 1e6
    return sum(pair_need(board, pr, o) for pr in _wanted(board, o)) \
        + _budget.RATES["pcbnew_op"] + mb * (_budget.RATES["pcbnew_mb"] + _budget.RATES["board_mb"])


# ----------------------------------------------------------------------------- the pass
def plan(board_path, opts=None, deadline=None, log=_log):
    """(uuids to remove, tracks, vias, rows): the pairs of the routed board re-laid, each kept only where `better`."""
    from haslam.board import pcbnew_io
    from haslam.board.kicad_file import load
    from haslam.bus import limits as BL
    from .arcs import fix_space_arcs
    from .bridge import severities
    from .lastmile import _restore
    o = _settings.merge("pair_relay", DEFAULTS, opts)
    path = Path(board_path).resolve()
    board = load(path)
    pairs = _wanted(board, o)
    routed = {t.net for t in board.tracks}
    pairs = [p for p in pairs if p.p in routed or p.n in routed]
    if not pairs:
        return [], [], [], []
    with tempfile.TemporaryDirectory(prefix="haslam-pairs-") as d:
        info = pcbnew_io.export_dsn(path, Path(d) / "board.dsn")
    sp = Space(board, info, sev=severities(path), opts=dict(no_corridors=False))
    fix_space_arcs(sp, board.tracks)
    r = Router(sp, o)
    remove, tracks, vias, rows = [], [], [], []
    tol = float(o["fan_res"])
    for pr in r.order(pairs):
        row = dict(p=pr.p, n=pr.n, tier=pr.tier, interface=pr.interface)
        rows.append(row)
        row["need_s"] = round(pair_need(board, pr, o), 1)
        if deadline is not None and clock_now() + row["need_s"] > deadline:
            row.update(status="skipped", reason="time")
            continue
        mine = [it for it in sp.existing if it.net in (pr.p, pr.n)]
        if any(it.locked for it in mine):
            row.update(status="skipped", reason="locked copper")
            continue
        r._rules(pr)
        lim = BL.for_bus(dict(kind="pair", iface=pr.interface), {}).skew_mm
        old = measure(sp, r, pr, board, lim)
        row["old"] = old
        if old is None:
            row.update(status="skipped", reason="fewer than two pad ends")
            continue
        r.skew_to = lim if lim is not None else old.get("skew_mm", 0.0)
        best = None
        cands = _candidates(r, pr, mine, row, bool(old.get("vias", 1)), log)
        for how in cands:
            new = measure(sp, r, pr, board, lim)
            row["tried"] = row.get("tried", 0) + 1
            ok = better(old, new, tol)
            if best is None or (ok, -new.get("loop_mm2", math.inf)) > (best[0], -best[1].get("loop_mm2", math.inf)):
                best = (ok, new, how, [it for it in sp.existing + sp.routed if it.net in (pr.p, pr.n)])
            if deadline is not None and clock_now() > deadline:
                row["reason"] = "time"
                break
        cands.close()
        if best is not None:
            row.update(status="kept" if best[0] else "no_better", new=best[1], how=best[2])
        final = best[3] if best is not None and best[0] else mine
        _restore(sp, final)
        if final is mine:
            continue
        row["rules"] = {l: [*v, *r.gap_lim[l]] for l, v in r.wg.items()}
        stay = {id(it) for it in final}
        remove += [it.uuid for it in mine if id(it) not in stay]
        row["narrow_mm"] = round(sum(it.geom.length for it in final if it.kind == "track"
                                     and it.width < r.wg.get(next(iter(it.layers)), (0.0,))[0] - 1e-6), 3)
        for it in final:
            if it.owner == "existing":
                continue
            c = list(it.geom.coords)
            if it.kind == "track":
                tracks.append((it.net, next(iter(it.layers)), it.width, c[0], c[-1], W.new_uuid(), False))
            else:
                vias.append((it.net, *c[0], it.width, it.drill, it.uuid, False))
    n = sum(1 for x in rows if x["status"] == "kept")
    log(f"[pairs] {n} of {len(rows)} pairs re-laid as one object")
    return remove, tracks, vias, rows


def _candidates(r, pr, mine, row, vias, log):
    """The pair's candidates, each standing in the space (in place of its old copper `mine`) while it is yielded: how it was laid.

    spine   both legs from one search, from each start disc in turn;
    beside  one leg as it was, or laid anew by itself, and the other laid along it; then the first along the second, and
            so on in turn while the loop shrinks.
    Without vias first, then with (when `vias`: the old pair had some). At the end no copper of the pair is in the space."""
    sp = r.sp

    def clear():
        sp.remove([it for it in sp.existing + sp.routed if it.net in (pr.p, pr.n)])

    def put(net):
        from .lastmile import _restore
        _restore(sp, [it for it in mine if it.net == net])

    def fail(why):
        if "tried" not in row:
            row.update(status="failed", reason=f"{row['reason']}; {why}"[-400:] if row.get("reason") else why)

    try:
        for via in (False, True) if vias else (False,):
            first = 0
            while first < len(r.o["radii"]):
                clear()
                res = r.route(pr, vias=via, first=first)
                if res.status != "laid":
                    fail(res.reason)
                    break
                yield "spine"
                first = res.radius + 1
        clear()
        if not r._rules(pr):
            return fail("no layer allows the pair's tracks")
        for via in (False, True) if vias else (False,):
            for lead in (pr.p, pr.n):
                for anew in (False, True):
                    clear()
                    res = PairResult(pr.p, pr.n, pr.tier, pr.interface)
                    if anew:
                        why = r.beside(res, pr, lead, via)       # no partner in the space: the shortest way
                        if why:
                            fail(why)
                            continue
                    else:
                        put(lead)
                    net, last = r.other[lead], math.inf
                    while True:
                        sp.remove([it for it in sp.existing + sp.routed if it.net == net])
                        keep = {id(it) for it in sp.routed}
                        res.items = [e for e in res.items if id(e[1]) in keep]
                        res.tracks = [e[2] for e in res.items if e[0] == "t"]
                        why = r.beside(res, pr, net, via)
                        if why:
                            fail(why)
                            break
                        fixed = {n: sum(it.geom.length for it in sp.existing if it.net == n and it.kind == "track") for n in (pr.p, pr.n)}
                        r._tune(res, res.items, pr, fixed)
                        yield "beside"
                        length = sum(math.dist(a, b) for _n, _l, _w, a, b in r._all_tracks(pr))
                        now = _loop_of(r, pr)
                        if now >= last - r.o["fan_res"] * length:
                            break
                        last, net = now, r.other[net]
    except Exception as e:  # noqa: BLE001 - the pair keeps its old copper
        log(f"{pr.p}/{pr.n}: {type(e).__name__}: {e}")
        fail(f"{type(e).__name__}: {e}"[:200])
    finally:
        clear()


def _loop_of(r, pr):
    """Distance to the partner summed over both legs' copper (mm2): whether another turn of `beside` still helps."""
    tr = r._all_tracks(pr)
    line = {n: MultiLineString([LineString([a, b]) for m, _l, _w, a, b in tr if m == n]) for n in (pr.p, pr.n)}
    return sum(math.dist(a, b) * line[r.other[n]].distance(Point((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)) for n, _l, _w, a, b in tr)


def run(input_path, output_path, opts=None, workdir=None, timeout=900, log=print):
    """Plan and write the re-laid pairs; no KiCad DRC here (haslam.route.finish gates the entries in rep["_entries"],
    one per pair)."""
    from . import journal as J
    t0 = clock_now()
    inp = Path(input_path).resolve()
    wd = Path(workdir or tempfile.mkdtemp(prefix="haslam-pairs-"))
    wd.mkdir(parents=True, exist_ok=True)
    staged = W.stage(inp, wd / "in", "board")
    remove, tracks, vias, rows = plan(staged, opts, deadline=t0 + timeout, log=log)
    cand = wd / "out.kicad_pcb"
    if tracks:
        W.edit(staged, wd / "cut.kicad_pcb", remove=remove)
        W.append_items(wd / "cut.kicad_pcb", cand, tracks=tracks, vias=vias)
    else:
        shutil.copy2(staged, cand)
    text, new = staged.read_text(encoding="utf-8"), cand.read_text(encoding="utf-8")
    J.write(new, output_path, inp)
    (wd / "rows.json").write_text(json.dumps(rows))
    kept = [x for x in rows if x["status"] == "kept"]
    key = {net: f"pair:{x['p']}|{x['n']}" for x in kept for net in (x["p"], x["n"])}
    return dict(board=str(inp), planned=len(rows), kept=len(kept), rows=rows, total_s=round(clock_now() - t0, 2),
                _entries=J.diff_entries("pairs", text, new, net_keys=key))


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m haslam.route.pair_relay", description=__doc__.split("\n\n")[0])
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--report")
    a = ap.parse_args(argv)
    rep = run(a.input, a.output)
    rep["entries"] = len(rep.pop("_entries"))
    if a.report:
        Path(a.report).write_text(json.dumps(rep, indent=1))
    print(json.dumps({k: v for k, v in rep.items() if k != "rows"}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
