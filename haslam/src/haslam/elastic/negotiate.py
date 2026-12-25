# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The finish: negotiated rip-up and reroute of what the drawer (realise.py) left open, in the drawer's own geometry.

    drawn = negotiate.finish(design, plan, drawn, budget_s)

Input: the draw phase's final drawing. Output: a Drawn with the same contract (tracks with their band, vias with
via_bands/via_origin, failed, pushes) and `drawn.finish` = the report. Nothing outside the drawing changes (poses
stay).

What is routed. A connection is open when the two pads of a band lie in different pieces of their net's drawn copper
(pads, tracks, vias touching on a layer; vias and through pads join layers). An open band is routed from any copper of
its first piece to any copper of its second (a T onto a track of the piece counts), so a net that is half drawn is
joined where it is nearest, not only at the planned pads.

Pre-pass: pin straps. Two pads of one part on the same net (not a pour-served net), on one layer, with nothing of the
part between them and centres at most STRAP_REACH apart, get a straight strap (the narrower of the net's width and
the smaller land) before anything is rerouted: what a person draws across a power pin row. A strap that keeps every
clearance is drawn when the pads are in different pieces; one that is blocked only by rippable copper is drawn as
fixed copper and the bands it hits are rerouted (round 0 below).

Negotiation (PathFinder, McMurchie and Ebeling, FPGA 1995; the schedule of "Revisiting PathFinder", Murray et al.,
FPGA 2022, as in VTR and nextpnr's router2): copper of other rippable bands is not an obstacle but a price. A band's
search region is the drawer's free space (fixed copper, holes, thermal spokes, keep-outs, edge: exact clearances plus
realise.MARGIN) with the copper of every rippable band of another net taken out; the centre line pays
    cost = length x layer price + sum over other bands' copper zones of pres x weight x length inside the zone
           + sum over history discs of h x length inside the disc
plus two of the band's own vias (price.py via_mm) times the same coefficient for every graph edge that enters a zone
or disc (a crossing is priced like the hop over it that would replace it), and a via via_mm plus the same terms for
its disc. All prices are in the searching band's own mm (price.py): an owner's zone pays pres x w_owner / w_self.
A zone is that band's copper grown by the pair clearance and the searching band's half width (realise._grow_segment, the drawer's conservative offset). Round 0 routes the open
bands with pres = 0 (shortest paths, overlaps allowed); every later round rips up only the bands in conflict (exact
clearance check of the committed copper, both sides of each conflict) and routes them again with pres = PRES0 x
PRES_MULT^(round - 1); each conflict adds HIST to the history disc (HIST_R mm, per layer) where it happened. Copper
that is not in conflict is never touched. Locality: only bands whose copper lies within RADII[0] mm of an open
connection (its pads and the line between them) are rippable at first; when a band finds no path the radius grows to
the next value after GROW_AFTER rounds, within the same negotiation (growing at once to every band let one
unroutable band on bme280-array start a cascade: 8 -> 33 open in the legal state, 240 s for one round). Without it a global negotiation from the drawer's
packed drawing cascaded (obd-solar seed 0: 26 conflicts after round 0, 110 after round 6). Not rippable (fixed): plane stubs (pad to pour), rank-0 ground-scheme bands
(commutation cells), module and stage copper (bodies' copper), stitches, ground vias, straps. A band's copper is
rippable at its worth w (price.py) times the price.

The schedule (PRES0, PRES_MULT, HIST, HIST_R, PRES_LAST, PRES_MAX, ROUNDS) is the negotiation's step size, not a price:
it sets how fast present congestion and history grow toward a legal state (PathFinder; Murray et al. 2022), and the
state it settles on is ranked by the physics price (rank_key), not by these numbers.

The search (lifted from realise._hop): a visibility graph over the region's reflex vertices, the zones' corners (just
outside them), via candidates where a via is legal on every layer against fixed copper, and the terminals; one stage
per layer at the band's width, plus a neck stage per layer near the pads the full width cannot reach (realise.NECK_
REACH, NECK_COST), so wide nets stay wide except a neck at fine pins. Dijkstra from a super source on the first piece
to a super sink on the second; runs string-pulled inside the region minus the zones.

Speed: prices are read from a RASTER grid of the zones (grown by RASTER_GROW, so a graze is priced too: without
it obd-solar seed 1 kept a 0.04 mm clearance shortfall at U301 pin 19 for 25 rounds); a band's free regions, its
stage's static nodes and their visible pairs are cached across rounds (only zone corners and terminals change); a
band without a path is not searched again until the rippable or last-resort set changes; bands with disjoint search
areas are searched in forked workers. Last resort: a band without a path at the largest radius, or still in
conflict at PRES_LAST, may use pad-edge vias (LAST_VIA) and the plane layer at its price; otherwise a plane layer is
open to a band only where the drawer already put its copper. A pair still in conflict at PRES_MAX is routed one
after the other, the second against the first as a hard obstacle, in both orders (_settle_pair).

Ground price. With a published price field (`design.ground_field`, grounds/plane.py; plane=phys under 'auto') a
band of a net that is not a ground net pays, on every layer, its length x field / `design.ground_worth(band)` (the
planner's rule, plan.py), every via `design.ground_via_cost`, and every layer is open to it (the field, not a rule,
keeps it off the plane). Without a field the drawer's flat factor (`ground_draw_cost`) and the plane-layer rule above
apply. `plane_audit` measures a delivered board in the same currency (spend, slots, victims' dL and u, EMI) on
every priced plane and flags a slot that breaks a victim's budget at that budget's own severity; `rank_key` ranks
boards by opens, errors, then plane spend plus the hot loops at the scheme's mm per nH.

The bridge (`bridge`, `--finish bridge` / `negotiate+bridge` in __main__): the engine's placement with its plane
stubs, cell bands, hot bands and every band a commutation cell's or decoupling pair's loop carries (_keep, from
grounds.local.find_groups) written locked, the rest routed by haslam.route.cli as the design pipeline does.

Every round ends with a legal state: the bands still in conflict, greedily the one with the most conflicts first, are
dropped (open); the best legal state (fewest open, then length) is kept. The result is checked with realise.check; a
band whose copper takes part in a new violation is dropped, so the finish never adds a clearance error. Pour islands
are stitched again (realise._stitch) on the result. Bounded by `budget_s` and ROUNDS.
"""
from __future__ import annotations

import json
import math
import os
import time

import numpy as np
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from shapely.geometry import LineString, Point, Polygon

from haslam import budget

from . import realise as R
from .price import of as price_of
from haslam.physics import return_path as RP
from .model import Drawn, ViaSite

FINISH_SHARE = 1.0      # of the run's budget the finish may take when the draw phase left less (loop.py hook)
ROUNDS = 40
PRES0 = 0.5             # present-congestion price per mm inside another band's zone, round 1 (round 0: 0)
PRES_MULT = 1.5         # per round
PRES_LAST = 100.0       # bands still in conflict at this price become last-resort bands
PRES_MAX = 1e4
HIST = 1.0              # history added per conflict, per mm inside the disc
HIST_R = 0.6            # history disc radius, mm
HOT_TENSION = 3.0
GROWS = (1.5, 3.0, 6.0, 12.0)   # search regions: these many times the drawer's corridor half width, tried in turn
STRAP_REACH = 3.0       # longest pin strap, centre to centre, mm
RADII = (2.0, 5.0, 10.0)   # rippable: bands within this many mm of the open connections; the next radius when a
                           # band has found no path for GROW_AFTER rounds (None would be every band)
GROW_AFTER = 2
WORKERS_MAX = 8         # forked search workers at most (HASLAM_NEGOTIATE_WORKERS overrides)
LAST_VIA = 50.0         # a pad-edge via of a last-resort band, as mm of track
FIELD_RES = 0.25        # grid of the ground price field (design.ground_field), mm
RASTER = 0.1            # cell of the price raster (zones' coefficients summed per cell), mm
RASTER_GROW = 0.75 * RASTER   # zones are grown by this before rasterising (a cell's half diagonal is 0.71 cells)
SAMPLE_TERM = 0.4       # spacing of terminal points along a piece's tracks, mm
MAX_TERMS = 80          # terminal points per piece and layer
ZONE_PAD = 0.03         # zone corners are moved this far out (and simplified), so a path along a zone pays
                        # nothing and the graph stays small, mm
REACH = 3.0             # longest graph edge between inner nodes, mm (realise.HOP_REACH is 5; runs are string-pulled)
SLACK = R.CHECK_SLACK


# ---- copper store ---------------------------------------------------------------------------------------------

class _Store:
    """The drawing as owned items in a realise._Ctx: tracks per layer and vias, each with an owner (band index,
    or -1 fixed). Rippable bands' copper can be hidden from the context (a price instead of an obstacle)."""

    def __init__(self, design, plan, drawn):
        self.d = design
        self.bands = list(plan.bands)
        self.plan = plan
        self.ctx = R._Ctx(design)
        self.ctx.keep_spokes(self.bands)
        self.t = {ly: [] for ly in design.layers}      # layer -> [track dict] parallel to ctx.tracks[ly]
        self.vsite = []                                # parallel to ctx.vias: ViaSite
        self.vorigin = []
        self.vowner = []
        self.own = {}                                  # band -> dict(tracks=[(layer, idx)], vias=[idx])
        self.local = None                              # rippable bands of this attempt (None: every band)
        self.hit = set()                               # bands a forced strap hit
        self._saved = None                             # bounds of the hidden copper (hide), for live_t/live_v
        self.last_resort = set()                       # fenced bands: pad-edge vias and plane layers allowed
        self.nopath_seen = set()                       # _find keys that found no path (see there)
        self.region_cache = {}                         # _search: free regions per band, area and rippable set
        self.vis_cache = {}                            # _search: static stage nodes and their visible pairs
        self._fgrid = {}                               # layer -> the ground price field on a grid (field_grid)
        self.orig_layers = {}                          # band -> layers the drawer gave it
        for t in drawn.tracks:
            if t.get("band", -1) is not None and t.get("band", -1) >= 0:
                self.orig_layers.setdefault(t["band"], set()).add(t["layer"])
        for t in drawn.tracks:
            if t["layer"] in self.t:
                self.add_track(t, t.get("band", -1))
        vb = list(getattr(drawn, "via_bands", []) or [])
        vo = list(getattr(drawn, "via_origin", []) or [])
        for k, v in enumerate(drawn.vias):
            self.add_via(v, vb[k] if k < len(vb) else -1, vo[k] if k < len(vo) else "plan")

    # ownership
    def rippable(self, j):
        if j is None or j < 0 or j >= len(self.bands):
            return False
        bd = self.bands[j]
        return tuple(bd.a) != tuple(bd.b) and bd.rank != 0 and (self.local is None or j in self.local)

    def weight(self, j):
        """Band j's copper in plain mm per mm (price.py worth): what ripping it up spends."""
        return price_of(self.d).worth(self.bands[j])

    def add_track(self, t, owner):
        ly = t["layer"]
        a, b = (float(t["a"][0]), float(t["a"][1])), (float(t["b"][0]), float(t["b"][1]))
        t = dict(t, a=[a[0], a[1]], b=[b[0], b[1]], band=owner)
        idx = len(self.t[ly])
        self.t[ly].append(t)
        self.ctx.tracks[ly].add(LineString([a, b]) if a != b else Point(a), t["width"] / 2, t["net"],
                                (a, b) if a != b else None, band=owner)
        self.ctx.maxhw = max(self.ctx.maxhw, t["width"] / 2)
        if owner is not None and owner >= 0:
            self.own.setdefault(owner, dict(tracks=[], vias=[]))["tracks"].append((ly, idx))
        return idx

    def add_via(self, v, owner, origin="plan"):
        idx = len(self.vsite)
        self.vsite.append(ViaSite(v.net, float(v.x), float(v.y), float(v.size), float(v.drill)))
        self.vorigin.append(origin)
        self.vowner.append(owner)
        self.ctx.vias.add(Point(v.x, v.y), v.size / 2, v.net, drill=v.drill, band=owner)
        self.ctx.maxhw = max(self.ctx.maxhw, v.size / 2)
        if owner is not None and owner >= 0:
            self.own.setdefault(owner, dict(tracks=[], vias=[]))["vias"].append(idx)
        return idx

    def tracks_of(self, j):
        return [self.t[ly][k] for ly, k in self.own.get(j, {}).get("tracks", ()) if self.ctx.tracks[ly].alive(k)]

    def vias_of(self, j):
        return [k for k in self.own.get(j, {}).get("vias", ()) if self.ctx.vias.alive(k)]

    def rip(self, j):
        """Remove band j's copper. A via another band of the net still ends on is handed to that band."""
        rec = self.own.pop(j, None)
        if rec is None:
            return
        for ly, k in rec["tracks"]:
            self.ctx.tracks[ly].remove(k)
        for k in rec["vias"]:
            if not self.ctx.vias.alive(k):
                continue
            v = self.vsite[k]
            heir = self._via_user(v, exclude=j)
            if heir is not None:
                self.vowner[k] = heir
                self.ctx.vias.band[k] = heir
                self.own.setdefault(heir, dict(tracks=[], vias=[]))["vias"].append(k)
            else:
                self.ctx.vias.remove(k)

    def _via_user(self, v, exclude):
        r = v.size / 2
        for ly, ts in self.t.items():
            tr = self.ctx.tracks[ly]
            for k in tr.near((v.x - r, v.y - r, v.x + r, v.y + r), 0.0):
                t = ts[k]
                if t["net"] != v.net or t["band"] == exclude or not tr.alive(k):
                    continue
                for p in (t["a"], t["b"]):
                    if math.hypot(p[0] - v.x, p[1] - v.y) <= r + 1e-6:
                        return t["band"] if t["band"] is not None else -1
        return None

    def commit(self, j, runs, vias):
        """runs: [(layer, pts, width)]; vias: [(x, y)] new vias of band j."""
        ns = self.d.nets.get(self.bands[j].net)
        net = self.bands[j].net
        for x, y in vias:
            # a via of the net already standing there is shared, not doubled (KiCad: hole to hole)
            if any(self.vsite[k].net == net and self.ctx.vias.alive(k) and
                   math.hypot(self.vsite[k].x - x, self.vsite[k].y - y) < 1e-6
                   for k in self.ctx.vias.near((x, y, x, y), 0.0)):
                continue
            self.add_via(ViaSite(net, x, y, ns.via_size if ns else 0.6, ns.via_drill if ns else 0.3), j, "hop")
        for ly, pts, wd in runs:
            pts = R._clean(pts)
            for a, b in zip(pts[:-1], pts[1:]):
                self.add_track({"net": net, "layer": ly, "a": [a[0], a[1]], "b": [b[0], b[1]], "width": wd}, j)

    # hiding: rippable copper of other nets becomes a price
    def hide(self, net):
        saved = {ly: self.ctx.tracks[ly]._b.copy() for ly in self.t}
        saved["_v"] = self.ctx.vias._b.copy()
        self._saved = saved
        for ly, ts in self.t.items():
            tr = self.ctx.tracks[ly]
            for k, t in enumerate(ts):
                if t["net"] != net and self.rippable(t["band"]) and tr.alive(k):
                    tr._b[k] = np.nan
        for k, v in enumerate(self.vsite):
            if v.net != net and self.rippable(self.vowner[k]) and self.ctx.vias.alive(k):
                self.ctx.vias._b[k] = np.nan
        return saved

    def live_t(self, ly, k):
        """Track k on ly exists (hidden or not)."""
        b = self._saved[ly] if self._saved is not None else self.ctx.tracks[ly]._b
        return not np.isnan(b[k, 0])

    # -- the ground scheme's price (grounds/plane.py; plan.py reads it the same way) ---------------------------
    def priced(self, net):
        """True-ish when the design publishes a price field and `net` pays it (not a ground net), else None."""
        if getattr(self.d, "ground_field", None) is None:
            return None
        gn = getattr(self.d, "ground_nets", None)
        if gn is None:
            gn = set(self.d.plane_layers.values()) | {n for n, s in self.d.nets.items() if s.plane}
        return None if net in gn else True

    def via_cost(self, net):
        """A via's price in the net's own mm: its barrel's inductance over the net's L' (price.py)."""
        return price_of(self.d).via_mm(net)

    def field_grid(self, ly):
        """design.ground_field on a FIELD_RES grid over the board, per layer: (x0, y0, grid) or None (all zero)."""
        if ly in self._fgrid:
            return self._fgrid[ly]
        out = None
        f = getattr(self.d, "ground_field", None)
        if f is not None:
            x0, y0, x1, y1 = self.d.outline.bounds
            xs = np.arange(x0, x1 + FIELD_RES, FIELD_RES) + FIELD_RES / 2
            ys = np.arange(y0, y1 + FIELD_RES, FIELD_RES) + FIELD_RES / 2
            X, Y = np.meshgrid(xs, ys)
            try:
                v = f(ly, X.ravel(), Y.ravel())
                v = None if v is None else np.maximum(np.nan_to_num(np.asarray(v, float)), 0.0).reshape(X.shape)
            except Exception:       # a price, never a failure
                v = None
            if v is not None and v.max() > 0:
                out = (x0, y0, v)
        self._fgrid[ly] = out
        return out

    def field_cost(self, ly, j):
        """Edge price of band j on ly: length x the field / the band's worth (plan.py: tfac = 1 + field / w)."""
        g = self.field_grid(ly)
        if g is None:
            return None
        x0, y0, grid = g
        wf = getattr(self.d, "ground_worth", None)
        w = 1.0
        if wf is not None:
            try:
                w = max(1.0, float(wf(self.bands[j])))
            except Exception:
                w = 1.0

        def cost(P, i, jj, dd):
            if not len(i):
                return np.zeros(0)
            a, b = P[i], P[jj]
            k = np.maximum(1, np.ceil(dd / FIELD_RES)).astype(np.int64)
            rep = np.repeat(np.arange(len(i)), k)
            t = (np.arange(len(rep)) - np.repeat(np.cumsum(k) - k, k) + 0.5) / np.repeat(k, k)
            pts = a[rep] + (b[rep] - a[rep]) * t[:, None]
            ix = np.clip(((pts[:, 0] - x0) / FIELD_RES).astype(np.int64), 0, grid.shape[1] - 1)
            iy = np.clip(((pts[:, 1] - y0) / FIELD_RES).astype(np.int64), 0, grid.shape[0] - 1)
            mean = np.bincount(rep, weights=grid[iy, ix], minlength=len(i)) / k
            return mean * dd / w
        return cost

    def near_t(self, ly, bounds, d):
        """Indices of live tracks on ly (hidden or not) whose bounds come within d of `bounds`."""
        b = self._saved[ly] if self._saved is not None else self.ctx.tracks[ly]._b
        if not len(b):
            return []
        m = (b[:, 0] <= bounds[2] + d) & (b[:, 2] >= bounds[0] - d) & (b[:, 1] <= bounds[3] + d) & \
            (b[:, 3] >= bounds[1] - d)
        return list(np.nonzero(m)[0])

    def live_v(self, k):
        b = self._saved["_v"] if self._saved is not None else self.ctx.vias._b
        return not np.isnan(b[k, 0])

    def unhide(self, saved):
        self._saved = None
        for ly in self.t:
            self.ctx.tracks[ly]._b = saved[ly]
        self.ctx.vias._b = saved["_v"]

    def snapshot(self):
        """Every live item (tracks with their band, vias with owner and origin): a Drawn-like record."""
        tr = [dict(t) for ly, ts in self.t.items() for k, t in enumerate(ts) if self.ctx.tracks[ly].alive(k)]
        vs = [(self.vsite[k], self.vowner[k], self.vorigin[k]) for k in range(len(self.vsite))
              if self.ctx.vias.alive(k)]
        return tr, vs

    def to_drawn(self, drawn, failed):
        """A Drawn of the current copper (live items), the rest of `drawn`'s attributes kept."""
        out = Drawn()
        for ly, ts in self.t.items():
            tr = self.ctx.tracks[ly]
            for k, t in enumerate(ts):
                if tr.alive(k):
                    out.tracks.append(dict(t))
        out.via_bands, out.via_origin = [], []
        for k, v in enumerate(self.vsite):
            if self.ctx.vias.alive(k):
                out.vias.append(v)
                out.via_bands.append(self.vowner[k])
                out.via_origin.append(self.vorigin[k])
        out.failed = sorted(failed)
        out.pushes = [q for q in drawn.pushes if getattr(q, "band", None) is None or q.band in failed]
        for attr in ("stages", "borrowed", "timing", "stitch", "ground", "ripped", "retried", "sketch_error"):
            if hasattr(drawn, attr):
                setattr(out, attr, getattr(drawn, attr))
        return out


# ---- connectivity -----------------------------------------------------------------------------------------------

def _pieces(st, net):
    """Connected pieces of a net's drawn copper: (root of each pad (bi, pi), items by root). An item is
    ('pad', bi, pi), ('track', layer, idx), ('via', idx). Pour fill is not counted. Joins follow realise.check's
    dangling rule: a track joins what one of its end points lies on (another track's centre line within 1e-5 mm, a
    pad, a via); pads and vias join what their copper touches on a layer."""
    d, ctx = st.d, st.ctx
    items, solid, ends, lines = [], {ly: [] for ly in d.layers}, {ly: [] for ly in d.layers}, \
        {ly: [] for ly in d.layers}
    for bi, pi in (d.nets[net].pins if net in d.nets else []):
        b = d.bodies[bi]
        p = b.pads[pi]
        g = b.place(p.shape)
        g = g if g.is_valid else g.buffer(0)
        k = len(items)
        items.append(("pad", bi, pi))
        for ly in d.pad_layers(b, p):
            if ly in solid:
                solid[ly].append((g.buffer(1e-5), k))
    for k, v in enumerate(st.vsite):
        if v.net == net and ctx.vias.alive(k):
            n = len(items)
            items.append(("via", k))
            g = Point(v.x, v.y).buffer(v.size / 2 + 1e-5, quad_segs=8)
            for ly in d.layers:
                solid[ly].append((g, n))
    for ly, ts in st.t.items():
        tr = ctx.tracks[ly]
        for k, t in enumerate(ts):
            if t["net"] == net and tr.alive(k):
                n = len(items)
                items.append(("track", ly, k))
                lines[ly].append((tr.geom[k], n))
                ends[ly] += [(Point(t["a"]), n), (Point(t["b"]), n)]
    uf = R._UF()
    for k in range(len(items)):
        uf.find(k)
    for ly in d.layers:
        sl, el, ll = solid[ly], ends[ly], lines[ly]
        if len(sl) > 1:
            gs = [g for g, _ in sl]
            a, b = shapely.STRtree(gs).query(gs, predicate="intersects")
            for x, y in zip(a, b):
                if x < y:
                    uf.join(sl[x][1], sl[y][1])
        if not el:
            continue
        pts = [p for p, _ in el]
        if sl:
            a, b = shapely.STRtree([g for g, _ in sl]).query(pts, predicate="intersects")
            for x, y in zip(a, b):
                uf.join(el[x][1], sl[y][1])
        a, b = shapely.STRtree([g for g, _ in ll]).query(pts, predicate="dwithin", distance=1e-5)
        for x, y in zip(a, b):
            uf.join(el[x][1], ll[y][1])
    by = {}
    pad_root = {}
    for k, it in enumerate(items):
        r = uf.find(k)
        by.setdefault(r, []).append(it)
        if it[0] == "pad":
            pad_root[(it[1], it[2])] = r
    return pad_root, by


def _open(st, j, cache=None):
    """(piece of end a, piece of end b) when band j's ends are in different pieces, else None."""
    bd = st.bands[j]
    if cache is not None and bd.net in cache:
        pr, by = cache[bd.net]
    else:
        pr, by = _pieces(st, bd.net)
        if cache is not None:
            cache[bd.net] = (pr, by)
    ra, rb = pr.get(tuple(bd.a)), pr.get(tuple(bd.b))
    if ra is None or rb is None or ra == rb:
        return None
    return by[ra], by[rb]


# ---- prices ---------------------------------------------------------------------------------------------------

class _Price:
    """Zones of other rippable bands' copper (hidden from the region) and history discs near one search, per layer and
    half width: [(polygon, coefficient per mm)]."""

    def __init__(self, st, net, area, pres, hist):
        self.st, self.net, self.area, self.pres, self.hist = st, net, area, pres, hist
        self.cache = {}
        pr = price_of(st.d)
        # in the searching band's own mm (price.py): an owner's copper is worth w_owner plain mm, this band's w_self;
        # entering a zone pays a hop over it, two of this net's vias (the legal alternative to crossing)
        self.w_self = pr.worth_net(net)
        self.cross = 2.0 * pr.via_mm(net)

    def zones(self, layer, hw):
        key = (layer, round(hw, 5))
        z = self.cache.get(key)
        if z is not None:
            return z
        st, ctx, net = self.st, self.st.ctx, self.net
        x0, y0, x1, y1 = self.area.bounds
        reach = hw + ctx.maxclr + ctx.maxhw + R.MARGIN + 1.0
        per = {}
        if self.pres > 0:
            tr = ctx.tracks[layer]
            for k in st.near_t(layer, (x0, y0, x1, y1), reach):
                t = st.t[layer][k]
                if t["net"] == net or not st.rippable(t["band"]):
                    continue
                dd = t["width"] / 2 + ctx.pair(net, t["net"]) + hw + R.MARGIN
                per.setdefault(t["band"], []).append(tr.grown(k, dd))
            for k, v in enumerate(st.vsite):
                if v.net == net or not st.rippable(st.vowner[k]) or not st.live_v(k):
                    continue
                if v.x < x0 - reach or v.x > x1 + reach or v.y < y0 - reach or v.y > y1 + reach:
                    continue
                dd = v.size / 2 + ctx.pair(net, v.net) + hw + R.MARGIN
                if ctx.hr["via"] > 0:
                    dd = max(dd, v.drill / 2 + ctx.hr["via"] + hw + R.MARGIN)
                per.setdefault(st.vowner[k], []).append(R._disc(v.x, v.y, dd))
        out = []
        for j, gs in per.items():
            u = shapely.union_all(gs)
            if not u.is_empty:
                out.append((u, self.pres * st.weight(j) / self.w_self))
        for (ly, cx, cy), h in self.hist.items():
            if ly == layer and x0 - 2 <= cx <= x1 + 2 and y0 - 2 <= cy <= y1 + 2 and h > 0:
                out.append((Point(cx, cy).buffer(HIST_R, quad_segs=2), h))
        for g, _ in out:
            shapely.prepare(g)
        self.cache[key] = out
        return out

    def corners(self, layer, hw):
        """Zone corners just outside the zones (free graph nodes), (n, 2)."""
        pts = []
        for g, _ in self.zones(layer, hw):
            gg = g.buffer(ZONE_PAD + RASTER_GROW, join_style="mitre", mitre_limit=1.0).simplify(ZONE_PAD / 3)
            for p in R._polys(gg):
                for ring in [p.exterior, *p.interiors]:
                    pts.append(np.asarray(ring.coords)[:-1, :2])
        return np.vstack(pts) if pts else np.zeros((0, 2))

    def raster(self, layer, hw):
        """The zones' coefficients summed on a RASTER mm grid over the search area: (x0, y0, grid) or None."""
        key = ("r", layer, round(hw, 5))
        if key in self.cache:
            return self.cache[key]
        zs = self.zones(layer, hw)
        out = None
        if zs:
            x0, y0, x1, y1 = shapely.union_all([g for g, _ in zs]).bounds
            ax0, ay0, ax1, ay1 = self.area.bounds
            x0, y0, x1, y1 = max(x0, ax0 - 1), max(y0, ay0 - 1), min(x1, ax1 + 1), min(y1, ay1 + 1)
            if x1 > x0 and y1 > y0:
                nx, ny = int(math.ceil((x1 - x0) / RASTER)) + 1, int(math.ceil((y1 - y0) / RASTER)) + 1
                grid = np.zeros((ny, nx), np.float32)
                for g, coef in zs:
                    # grown by RASTER_GROW so a cell whose centre misses a zone it overlaps still counts (a path
                    # grazing a zone by less than a cell would otherwise pay nothing and break the clearance)
                    g = g.buffer(RASTER_GROW, quad_segs=2)
                    gx0, gy0, gx1, gy1 = g.bounds
                    i0, i1 = max(0, int((gx0 - x0) / RASTER)), min(nx, int((gx1 - x0) / RASTER) + 2)
                    j0, j1 = max(0, int((gy0 - y0) / RASTER)), min(ny, int((gy1 - y0) / RASTER) + 2)
                    if i1 <= i0 or j1 <= j0:
                        continue
                    xs = x0 + (np.arange(i0, i1) + 0.5) * RASTER
                    ys = y0 + (np.arange(j0, j1) + 0.5) * RASTER
                    X, Y = np.meshgrid(xs, ys)
                    grid[j0:j1, i0:i1] += coef * shapely.contains_xy(g, X, Y)
                out = (x0, y0, grid)
        self.cache[key] = out
        return out

    def _sample(self, r, pts):
        x0, y0, grid = r
        ix = ((pts[:, 0] - x0) / RASTER).astype(np.int64)
        iy = ((pts[:, 1] - y0) / RASTER).astype(np.int64)
        ok = (ix >= 0) & (iy >= 0) & (ix < grid.shape[1]) & (iy < grid.shape[0])
        v = np.zeros(len(pts), np.float32)
        v[ok] = grid[iy[ok], ix[ok]]
        return v

    def edge_cost(self, layer, hw, P, i, j):
        """Extra cost of the edges (P[i], P[j]): length inside zones times their coefficients, sampled on the raster,
        plus `cross` mm times the largest coefficient met (an edge that enters a zone pays for a hop over it)."""
        out = np.zeros(len(i))
        r = self.raster(layer, hw)
        if r is None or not len(i):
            return out
        x0, y0, grid = r
        a, b = P[i], P[j]
        gx1, gy1 = x0 + grid.shape[1] * RASTER, y0 + grid.shape[0] * RASTER
        lo, hi = np.minimum(a, b), np.maximum(a, b)
        m = np.nonzero((hi[:, 0] >= x0) & (lo[:, 0] <= gx1) & (hi[:, 1] >= y0) & (lo[:, 1] <= gy1))[0]
        if not len(m):
            return out
        a, b = a[m], b[m]
        dd = np.hypot(*(b - a).T)
        k = np.maximum(1, np.ceil(dd / RASTER)).astype(np.int64)
        rep = np.repeat(np.arange(len(m)), k)
        start = np.cumsum(k) - k
        t = (np.arange(len(rep)) - np.repeat(start, k) + 0.5) / np.repeat(k, k)
        v = self._sample(r, a[rep] + (b[rep] - a[rep]) * t[:, None])
        mean = np.bincount(rep, weights=v, minlength=len(m)) / k
        mx = np.maximum.reduceat(v, start) if len(v) else np.zeros(len(m))
        out[m] = mean * dd + self.cross * mx
        return out

    def point_cost(self, layer, rad, pts):
        out = np.zeros(len(pts))
        r = self.raster(layer, rad)
        if r is None or not len(pts):
            return out
        return (2 * rad + self.cross) * self._sample(r, np.asarray(pts, float)).astype(float)

    def blocked_test(self, layer, hw, test):
        """The region minus the zones (string-pulling stays out of what the search avoided)."""
        zs = [g for g, _ in self.zones(layer, hw)]
        if not zs:
            return test
        t = test.difference(shapely.union_all(zs))
        shapely.prepare(t)
        return t


class _PStage(R._Stage):
    """A drawer stage whose edges also pay the negotiation prices."""

    def __init__(self, region, cost, layer, hw, price, extra=None):
        super().__init__(region, cost, extra)
        self.layer, self.hw, self.price = layer, hw, price

    def weight(self, i, j, d):
        w = d * self.cost + self.price.edge_cost(self.layer, self.hw, self.P, i, j)
        f = getattr(self, "field", None)
        if f is not None:
            w = w + f(self.P, i, j, d)
        return w


# ---- the search -------------------------------------------------------------------------------------------------

def _terminals(st, piece, layer, reg, area):
    """Points of a piece on `layer` inside the region: pad centres (or the legal pad point nearest), points along its
    tracks, via centres. [(x, y)]"""
    d, ctx = st.d, st.ctx
    out = []
    test = reg.buffer(R.EPS, quad_segs=1)
    for it in piece:
        if it[0] == "pad":
            _, bi, pi = it
            b = d.bodies[bi]
            p = b.pads[pi]
            if layer not in d.pad_layers(b, p):
                continue
            T = b.place(p.shape)
            T = T if T.is_valid else T.buffer(0)
            if not T.intersects(area):
                continue
            e = R._endpoint(reg, T, d.pad_point(bi, pi))
            if e is not None:
                out.append(e)
        elif it[0] == "track":
            _, ly, k = it
            if ly != layer:
                continue
            g = ctx.tracks[ly].geom[k]
            if not g.intersects(area) or g.geom_type != "LineString":
                continue
            L = g.length
            n = max(2, int(math.ceil(L / SAMPLE_TERM)) + 1)
            pts = shapely.get_coordinates(shapely.line_interpolate_point(g, np.linspace(0, L, n)))
            out += [tuple(map(float, q)) for q in pts]
        else:
            v = st.vsite[it[1]]
            if area.covers(Point(v.x, v.y)):
                out.append((v.x, v.y))
    if not out:
        return []
    P = np.asarray(out, float)
    P = P[shapely.covers(test, shapely.points(P))]
    if len(P) > MAX_TERMS:
        P = P[np.linspace(0, len(P) - 1, MAX_TERMS).astype(int)]
    return [tuple(map(float, q)) for q in P]


def _neck_pads(st, piece, layer, full, area):
    """Pads of the piece on `layer` near `area` that the full width cannot reach: [(T, centre)]."""
    d = st.d
    out = []
    for it in piece:
        if it[0] != "pad":
            continue
        _, bi, pi = it
        b = d.bodies[bi]
        p = b.pads[pi]
        if layer not in d.pad_layers(b, p):
            continue
        T = b.place(p.shape)
        T = T if T.is_valid else T.buffer(0)
        if not T.intersects(area):
            continue
        if R._endpoint(full, T, d.pad_point(bi, pi)) is None:
            out.append((T, d.pad_point(bi, pi)))
    return out


def _visible_cached(stg, lat):
    """realise._visible(stg, True, lat, REACH) with the pairs among the stage's static nodes (cached on the first
    search of the band in this region) reused: only pairs with a node added since (zone corners, terminals, neck
    links) are tested."""
    ns, hit = getattr(stg, "static", (0, None))
    if hit is None or ns < 2:
        return R._visible(stg, True, lat, REACH)
    if hit["pairs"] is None:
        i, j, d = R._visible(stg, True, lat, REACH)
        keep = (i < ns) & (j < ns)
        hit["pairs"] = (i[keep], j[keep], d[keep])
        return i, j, d
    si, sj, sd = hit["pairs"]
    N = len(stg.P)
    if N == ns:
        return si, sj, sd
    from scipy.spatial import cKDTree
    dyn = np.arange(ns, N)
    tree = cKDTree(stg.P)
    pr = []
    for a, nb in zip(dyn, tree.query_ball_point(stg.P[dyn], REACH)):
        if nb:
            pr.append(np.stack([np.full(len(nb), a), np.asarray(nb)], 1))
    ends = np.nonzero(~lat)[0]
    others = np.arange(N)
    pr += [np.stack([np.full(N, e), others], 1) for e in ends]
    if not pr:
        return si, sj, sd
    pr = np.sort(np.vstack(pr).astype(np.int64), axis=1)
    pr = pr[pr[:, 0] != pr[:, 1]]
    pr = pr[pr[:, 1] >= ns]                     # static-static pairs are the cached ones
    key = np.unique(pr[:, 0] * N + pr[:, 1]) if len(pr) else np.zeros(0, np.int64)
    i, j = key // N, key % N
    d = np.hypot(*(stg.P[j] - stg.P[i]).T)
    ok = (d > 1e-9) & R._tangent(stg.P, stg.A, stg.B, i, j)
    i, j, d = i[ok], j[ok], d[ok]
    if len(i):
        vis = shapely.covers(stg.test, shapely.linestrings(np.stack([stg.P[i], stg.P[j]], 1)))
        i, j, d = i[vis], j[vis], d[vis]
    return np.concatenate([si, i]), np.concatenate([sj, j]), np.concatenate([sd, d])


def _search(st, j, pa, pb, half, price):
    """Route band j from piece pa to piece pb inside the band's widened region. Returns (runs [(layer, pts, width)],
    vias [(x, y)], cost) or None."""
    d, ctx = st.d, st.ctx
    bd = st.bands[j]
    net = bd.net
    ns = d.nets.get(net)
    w = float(bd.width) if bd.width and bd.width > 0 else (ns.width if ns else d.min_width)
    c = ctx.clr(net)
    neck = R._neck_of(d, ns, w, bd)
    ca, cb = d.pad_point(*bd.a), d.pad_point(*bd.b)
    pts = [tuple(map(float, p)) for _, ps in bd.path for p in ps]
    line = LineString([ca] + pts + [cb])
    area = line.buffer(half, quad_segs=2)
    price.area = area
    r = (ns.via_size if ns else 0.6) / 2
    drill = ns.via_drill if ns else 0.3
    # regions depend on the fixed copper and the rippable set only (rippable copper is hidden): cached per band
    vkey = (j, round(half, 3), len(st.local) if st.local is not None else -1, j in st.last_resort)

    def free(ly, hw):
        k = (vkey, ly, round(hw, 5))
        g = st.region_cache.get(k)
        if g is None:
            g = st.region_cache[k] = ctx.free(ly, net, c, hw, area)
        return g
    k = (vkey, "via")
    if k not in st.region_cache:
        vreg = R._via_region(ctx, net, c, r, area, drill)
        st.region_cache[k] = vreg.buffer(-1e-4) if not vreg.is_empty else vreg
    vin = st.region_cache[k]
    cands = R._lattice(vin, R.HOP_CANDIDATES, max(2 * r, 0.5))
    extra = []
    ang = np.linspace(0, 2 * math.pi, 16, endpoint=False)
    ring = np.stack([np.cos(ang), np.sin(ang)], 1)
    for cc in (ca, cb):
        for k in (1.5, 2.5, 3.5):
            extra.append(np.asarray(cc) + ring * k * (r + c))
    if line.length > 0:
        extra.append(np.array([line.interpolate(x).coords[0] for x in np.arange(0.25, line.length, 0.5)]).reshape(-1, 2))
    extra = np.vstack(extra)
    if not vin.is_empty and len(extra):
        extra = extra[shapely.covers(vin, shapely.points(extra))]
        cands = np.vstack([cands, extra]) if len(cands) else extra
    last = j in st.last_resort
    n_plain = len(cands)
    edge_pads = []
    if last:
        # last resort for a fenced pin: a via just off the edge of each pad of the two pieces (via-in-pad needs a
        # fab class the board does not ask for: JLCPCB 2-layer standard has none), priced LAST_VIA
        for piece in (pa, pb):
            for it in piece:
                if it[0] != "pad":
                    continue
                b_ = d.bodies[it[1]]
                T = b_.place(b_.pads[it[2]].shape)
                T = T if T.is_valid else T.buffer(0)
                if not T.intersects(area):
                    continue
                edge_pads.append(T)
                ringT = T.buffer(r + c + R.MARGIN, quad_segs=4).exterior
                q = shapely.get_coordinates(shapely.line_interpolate_point(
                    ringT, np.arange(0.0, ringT.length, 0.1)))
                if len(q) and not vin.is_empty:
                    q = q[shapely.covers(vin, shapely.points(q))]
                    if len(q):
                        cands = np.vstack([cands, q]) if len(cands) else q
    stages, s_nodes, t_nodes, cand_nodes, links = [], [], [], [], []
    planned = {ly for ly, _ in bd.path}
    dc = getattr(d, "ground_draw_cost", None)
    phys = st.priced(net)      # the ground scheme's physical price field (grounds/plane.py), as the planner reads it
    for ly in d.layers:
        if phys is None and ly in d.plane_layers and not last and ly not in st.orig_layers.get(j, ()):
            continue       # no price field: a plane layer only where the drawer already used it, or as a last resort
        full = free(ly, w / 2)
        if phys is not None:
            cost = 1.0     # the field prices the plane layer per point (field / worth per mm, plan.py's rule)
        else:
            cost = ((dc(net, ly) if dc is not None else d.plane_cost if ly in d.plane_layers else 1.0)
                    * (1.0 if ly in planned or not planned else R.OFF_LAYER))
        specs = []
        if not full.is_empty:
            specs.append((full, w, cost))
        if neck < w - 1e-9:
            near = _neck_pads(st, pa, ly, full, area) + _neck_pads(st, pb, ly, full, area)
            if last and edge_pads:
                near = near + [(T, None) for T in edge_pads]     # the via's far side may need the neck too
            if near:
                nreg = free(ly, neck / 2)
                zone = R._area(nreg.intersection(shapely.union_all([T.buffer(R.NECK_REACH, quad_segs=2)
                                                                    for T, _ in near])))
                if not zone.is_empty:
                    specs.append((zone, neck, cost * R.NECK_COST))
        first = len(stages)
        for reg, wd, cst in specs:
            # static part of the stage (region, its reflex vertices, the via candidates): cached per band and region
            sk = (vkey, ly, round(wd / 2, 5), round(reg.area, 6), tuple(round(v, 4) for v in reg.bounds), len(cands))
            hit = st.vis_cache.get(sk)
            if hit is None:
                stg = _PStage(reg, cst, ly, wd / 2, price)
                m = stg.covers(cands) if len(cands) else np.zeros(0, bool)
                ids = np.nonzero(m)[0]
                base = stg.add(cands[ids]) if len(ids) else len(stg.P)
                hit = st.vis_cache[sk] = dict(test=stg.test, P=stg.P.copy(), A=stg.A.copy(), B=stg.B.copy(),
                                              ids=ids, base=base, pairs=None)
            else:
                stg = _PStage.__new__(_PStage)
                stg.region, stg.test, stg.cost, stg.soft = reg, hit["test"], cst, None
                stg.P, stg.A, stg.B = hit["P"].copy(), hit["A"].copy(), hit["B"].copy()
                stg.layer, stg.hw, stg.price = ly, wd / 2, price
                ids, base = hit["ids"], hit["base"]
            stg.width = wd
            stg.static = (len(hit["P"]), hit)
            stg.field = st.field_cost(ly, j) if phys is not None else None
            cand_nodes.append({int(g): base + k for k, g in enumerate(ids)})
            cn = price.corners(ly, wd / 2)
            if len(cn):
                cn = cn[stg.covers(cn)]
                if len(cn):
                    stg.add(cn)
            for piece, lst in ((pa, s_nodes), (pb, t_nodes)):
                tp = _terminals(st, piece, ly, reg, area)
                if tp:
                    b0 = stg.add(np.asarray(tp, float))
                    lst += [(len(stages), b0 + k) for k in range(len(tp))]
            stages.append(stg)
        if len(stages) - first == 2:
            # neck <-> full on one layer: nodes of the neck stage that the full region covers
            fs, nk = stages[first], stages[first + 1]
            near_full = R._nearest(fs.region, ca)
            near_full = np.vstack([near_full, R._nearest(fs.region, cb)]) if len(near_full) else R._nearest(
                fs.region, cb)
            if len(near_full):
                nk.add(near_full)
            fP = np.vstack([np.asarray(p.exterior.coords)[:-1, :2] for p in R._polys(fs.region)] or
                           [np.zeros((0, 2))])
            if len(fP):
                fP = fP[nk.covers(fP)]
                if len(fP):
                    nk.add(fP)
            m = np.nonzero(fs.covers(nk.P))[0]
            if len(m):
                b0 = fs.add(nk.P[m].copy())
                links += [(first + 1, int(a), first, b0 + q) for q, a in enumerate(m)]
    if not s_nodes or not t_nodes:
        return None
    offs = np.cumsum([0] + [len(s.P) for s in stages])
    N = int(offs[-1])
    S, T = N, N + 1
    rows, cols, wts = [], [], []
    for k, stg in enumerate(stages):
        if len(stg.P) < 2:
            continue
        lat = np.ones(len(stg.P), bool)
        lat[[n for kk, n in s_nodes + t_nodes if kk == k]] = False
        i, jj, dd = _visible_cached(stg, lat)
        ww = stg.weight(i, jj, dd)
        rows += [i + offs[k], jj + offs[k]]
        cols += [jj + offs[k], i + offs[k]]
        wts += [ww, ww]
    vcost = {}
    for k, stg in enumerate(stages):
        if len(cands):
            vcost[k] = price.point_cost(stg.layer, r, cands)
    for g in range(len(cands)):
        on = [(k, cn[g]) for k, cn in enumerate(cand_nodes) if g in cn]
        for x in range(len(on)):
            for y in range(len(on)):
                kx, ky = on[x][0], on[y][0]
                if x != y and stages[kx].layer != stages[ky].layer:
                    rows.append(np.array([on[x][1] + offs[kx]]))
                    cols.append(np.array([on[y][1] + offs[ky]]))
                    base_v = (st.via_cost(net) if g < n_plain else LAST_VIA)
                    wts.append(np.array([base_v + sum(float(vcost[kk][g]) for kk in (kx, ky)) / 2]))
    for ka, a, kb, b in links:
        rows += [np.array([a + offs[ka]]), np.array([b + offs[kb]])]
        cols += [np.array([b + offs[kb]]), np.array([a + offs[ka]])]
        wts += [np.array([1e-9]), np.array([1e-9])]
    for k, n in s_nodes:
        rows.append(np.array([S]))
        cols.append(np.array([n + offs[k]]))
        wts.append(np.array([1e-12]))
    for k, n in t_nodes:
        rows.append(np.array([n + offs[k]]))
        cols.append(np.array([T]))
        wts.append(np.array([1e-12]))
    g = coo_matrix((np.concatenate(wts), (np.concatenate(rows), np.concatenate(cols))), shape=(N + 2, N + 2)).tocsr()
    budget.charge("el_dijk_edge", g.nnz)
    dist, pred = dijkstra(g, directed=True, indices=S, return_predecessors=True)
    if not np.isfinite(dist[T]):
        return None
    allP = np.vstack([s.P for s in stages])
    stage_of = np.repeat(np.arange(len(stages)), [len(s.P) for s in stages])
    seq, v = [], pred[T]
    while v >= 0 and v != S:
        seq.append((int(stage_of[v]), float(allP[v, 0]), float(allP[v, 1])))
        v = pred[v]
    seq.reverse()
    runs, vias = [], []
    cur_k, cur = seq[0][0], [seq[0][1:]]
    for k, x, y in seq[1:]:
        if k == cur_k:
            cur.append((x, y))
            continue
        runs.append((cur_k, cur))
        if stages[k].layer != stages[cur_k].layer and (not vias or vias[-1] != (x, y)):
            vias.append((x, y))
        cur_k, cur = k, [(x, y)]
    runs.append((cur_k, cur))
    out = []
    for k, p in runs:
        stg = stages[k]
        p = R._clean(R._pull(p, price.blocked_test(stg.layer, stg.hw, stg.test)) if len(p) > 2 else p)
        if len(p) >= 2:
            out.append((stg.layer, p, stg.width))
    return out, vias, float(dist[T])


# ---- conflicts --------------------------------------------------------------------------------------------------

def _conflicts(st, j):
    """Bands (other nets, or holes of any net) whose live copper breaks a clearance with band j's copper:
    {band: (layer, x, y)} (band -1: fixed copper)."""
    ctx, d = st.ctx, st.d
    out = {}
    net = st.bands[j].net
    hr = ctx.hr
    mine = []
    for ly, k in st.own.get(j, {}).get("tracks", ()):
        if ctx.tracks[ly].alive(k):
            t = st.t[ly][k]
            mine.append((ly, ctx.tracks[ly].geom[k], t["width"] / 2, 0.0))
    for k in st.vias_of(j):
        v = st.vsite[k]
        for ly in d.layers:
            mine.append((ly, ctx.vias.geom[k], v.size / 2, v.drill / 2))
    for ly, g, hw, dr in mine:
        bx = g.bounds
        reach = hw + ctx.maxclr + ctx.maxhw + 0.5
        tr = ctx.tracks[ly]
        for k in tr.near(bx, reach):
            t = st.t[ly][k]
            if t["net"] == net or t["band"] == j:
                continue
            need = hw + t["width"] / 2 + ctx.pair(net, t["net"])
            if dr > 0 and hr["via"] > 0:
                need = max(need, dr + hr["via"] + t["width"] / 2)
            if g.distance(tr.geom[k]) < need + SLACK - 1e-9:
                q = tr.geom[k].interpolate(tr.geom[k].project(g.centroid))
                out.setdefault(t["band"], (ly, q.x, q.y, f"track w{t['width']:.3f} d{g.distance(tr.geom[k]):.4f} "
                                                         f"need {need:.4f} mine hw{hw:.3f} dr{dr:.2f}"))
        if ly != d.layers[0] and dr == 0:
            pass
        for k in ctx.vias.near(bx, reach):
            v = st.vsite[k]
            if st.vowner[k] == j:
                continue
            dd = g.distance(ctx.vias.geom[k])
            bad = False
            if v.net != net:
                need = hw + v.size / 2 + ctx.pair(net, v.net)
                if hr["via"] > 0:
                    need = max(need, v.drill / 2 + hr["via"] + (hw if dr == 0 else 0.0))
                bad = dd < need + SLACK - 1e-9
            if dr > 0 and hr["h2h_via"] > 0 and dd > 1e-6:
                bad = bad or dd < dr + v.drill / 2 + hr["h2h_via"] + SLACK - 1e-9
            if bad:
                out.setdefault(st.vowner[k], (ly, v.x, v.y, f"via {v.net} d{dd:.4f} mine hw{hw:.3f} dr{dr:.2f}"))
    return out


# ---- pin straps ---------------------------------------------------------------------------------------------------

def _straps(st, log):
    """Pre-pass (module docstring). Returns (straps drawn, bands hit by forced straps)."""
    d, ctx = st.d, st.ctx
    planes = {n for n, ns in d.nets.items() if ns.plane} | set(d.plane_layers.values())
    served = {n for n, _ly, _ in getattr(d, "pours", []) or []}
    made, hit = 0, set()
    cache = {}
    for bi, b in enumerate(d.bodies):
        by_net = {}
        for pi, p in enumerate(b.pads):
            if p.net and p.net not in planes and p.net not in served and not p.port:
                by_net.setdefault(p.net, []).append(pi)
        for net, pis in by_net.items():
            if len(pis) < 2:
                continue
            ns = d.nets.get(net)
            for x in range(len(pis)):
                for y in range(x + 1, len(pis)):
                    p, q = b.pads[pis[x]], b.pads[pis[y]]
                    la, lb = d.pad_layers(b, p), d.pad_layers(b, q)
                    common = [ly for ly in d.layers if ly in la and ly in lb]
                    if not common:
                        continue
                    A, B = d.pad_point(bi, pis[x]), d.pad_point(bi, pis[y])
                    if math.hypot(A[0] - B[0], A[1] - B[1]) > STRAP_REACH:
                        continue
                    seg = LineString([A, B])
                    # nothing else of the part between them
                    if any(k not in (pis[x], pis[y]) and b.place(o.shape).intersects(seg)
                           for k, o in enumerate(b.pads)):
                        continue
                    if net not in cache:
                        cache[net] = _pieces(st, net)
                    pr, _ = cache[net]
                    joined = pr.get((bi, pis[x])) == pr.get((bi, pis[y]))
                    if joined:
                        continue
                    wd = min(ns.width if ns else d.min_width, R._land_width(d, (bi, pis[x])),
                             R._land_width(d, (bi, pis[y])))
                    wd = max(wd, d.min_width)
                    ly = common[0]
                    area = seg.buffer(wd)
                    fits = ctx.free(ly, net, ctx.clr(net), wd / 2, area).buffer(R.EPS).covers(seg)
                    forced = False
                    if not fits:
                        saved = st.hide(net)
                        try:
                            forced = ctx.free(ly, net, ctx.clr(net), wd / 2, area).buffer(R.EPS).covers(seg)
                        finally:
                            st.unhide(saved)
                        if not forced:
                            continue
                    st.add_track({"net": net, "layer": ly, "a": [A[0], A[1]], "b": [B[0], B[1]], "width": wd,
                                  "strap": True}, -1)
                    made += 1
                    cache.pop(net, None)
                    log(f"finish: strap {b.name} {p.number}-{q.number} {net} {wd:.2f} mm"
                        + (" (forced)" if forced else ""))
    if made:
        # bands now in conflict with a forced strap
        for ly, ts in st.t.items():
            tr = ctx.tracks[ly]
            for k, t in enumerate(ts):
                if not t.get("strap") or not tr.alive(k):
                    continue
                g = tr.geom[k]
                for k2 in tr.near(g.bounds, t["width"] / 2 + ctx.maxclr + ctx.maxhw):
                    t2 = ts[k2]
                    if t2["net"] != t["net"] and st.rippable(t2["band"]) and tr.alive(k2) and \
                            g.distance(tr.geom[k2]) < t["width"] / 2 + t2["width"] / 2 + \
                            ctx.pair(t["net"], t2["net"]) + SLACK:
                        hit.add(t2["band"])
                for k2 in ctx.vias.near(g.bounds, t["width"] / 2 + ctx.maxclr + ctx.maxhw):
                    v = st.vsite[k2]
                    if v.net != t["net"] and st.rippable(st.vowner[k2]) and ctx.vias.alive(k2) and \
                            g.distance(ctx.vias.geom[k2]) < t["width"] / 2 + v.size / 2 + \
                            ctx.pair(t["net"], v.net) + SLACK:
                        hit.add(st.vowner[k2])
    return made, hit


# ---- the finish -----------------------------------------------------------------------------------------------------

def _length(st):
    return sum(math.hypot(t["b"][0] - t["a"][0], t["b"][1] - t["a"][1])
               for ly, ts in st.t.items() for k, t in enumerate(ts) if st.ctx.tracks[ly].alive(k))


def _find(st, j, pres, hist, half0):
    """Search band j (its copper already ripped) with the prices: 'joined' when its ends are in one piece, None
    when no path, else (runs, vias)."""
    op = _open(st, j)
    if op is None:
        return "joined"
    pa, pb = op
    # with every rippable band hidden, whether a path exists depends only on the fixed copper, the rippable set and
    # the last-resort set, not on the prices: a band with no path is not searched again until one of them changes
    key = _nopath_key(st, j, pa, pb)
    if key in st.nopath_seen:
        return None
    res = None
    saved = st.hide(st.bands[j].net)
    try:
        for grow in GROWS:
            price = _Price(st, st.bands[j].net, None, pres, hist)
            try:
                res = _search(st, j, pa, pb, half0(j) * grow, price)
            except Exception:
                res = None
            if res is not None:
                break
    finally:
        st.unhide(saved)
    if res is None:
        st.nopath_seen.add(key)
        return None
    return res[0], res[1]


def _nopath_key(st, j, pa=None, pb=None):
    if pa is None:
        op = _open(st, j)
        if op is None:
            return None
        pa, pb = op
    return (j, len(st.local) if st.local is not None else -1, j in st.last_resort,
            tuple(sorted(it[1:] for it in pa + pb if it[0] == "pad")))


def _route(st, j, pres, hist, half0):
    """Rip band j and route it again with the prices. 'joined' when its ends are already in one piece, True when
    routed, False when no path."""
    st.rip(j)
    res = _find(st, j, pres, hist, half0)
    if res is None or res == "joined":
        return False if res is None else res
    st.commit(j, *res)
    return True


# ---- parallel rounds: bands whose search areas are disjoint are searched at once (forked workers) ---------------

_FORK = None      # (store, pres, hist, half0) for the forked workers


def _fork_find(j):
    """A worker's search; returns the caches it filled too, so the next round's searches (in the parent's store,
    forked again) reuse them."""
    st, pres, hist, half0 = _FORK
    before = (set(st.region_cache), {k for k, v in st.vis_cache.items() if v["pairs"] is not None},
              set(st.nopath_seen))
    try:
        res = _find(st, j, pres, hist, half0)
    except Exception:
        res = None
    new = ({k: v for k, v in st.region_cache.items() if k not in before[0]},
           {k: v for k, v in st.vis_cache.items() if k not in before[1] and v["pairs"] is not None},
           st.nopath_seen - before[2])
    return j, res, new


def _workers():
    try:
        n = len(os.sched_getaffinity(0))
    except Exception:
        n = os.cpu_count() or 1
    env = os.environ.get("HASLAM_NEGOTIATE_WORKERS") or os.environ.get("HASLAM_WORKERS")
    if budget.work_mode():
        return 1        # counted work: a forked worker's charges would not reach this process's clock
    return max(1, int(env)) if env else max(1, min(WORKERS_MAX, n))


def _batches(st, order, half0):
    """Greedy batches of bands whose first search areas (bounding boxes, grown by the zones' reach) are disjoint;
    the order is kept inside each batch and between batches."""
    d = st.d
    boxes = {}
    for j in order:
        bd = st.bands[j]
        pts = [d.pad_point(*bd.a), d.pad_point(*bd.b)] + [p for _, ps in bd.path for p in ps]
        for t in st.tracks_of(j):
            pts += [tuple(t["a"]), tuple(t["b"])]
        P = np.asarray(pts, float)
        h = half0(j) * GROWS[0] + st.ctx.maxclr + st.ctx.maxhw + 1.0
        boxes[j] = (P[:, 0].min() - h, P[:, 1].min() - h, P[:, 0].max() + h, P[:, 1].max() + h)
    out = []
    for j in order:
        bj = boxes[j]
        for bt in out:
            if all(bj[2] < boxes[k][0] or boxes[k][2] < bj[0] or bj[3] < boxes[k][1] or boxes[k][3] < bj[1]
                   for k in bt):
                bt.append(j)
                break
        else:
            out.append([j])
    return out


def _round(st, order, pres, hist, half0, end, workers):
    """Route the bands of `order` again: {band: True | False | 'joined'}. With workers > 1, batches of bands with
    disjoint areas are ripped together and searched in forked workers, then committed in order (the same result
    as one by one, as no band of a batch can see another's area)."""
    global _FORK
    out = {}
    if workers <= 1 or len(order) < 2:
        for j in order:
            if budget.now() > end:
                break
            out[j] = _route(st, j, pres, hist, half0)
        return out
    import multiprocessing as mp
    from concurrent.futures import ProcessPoolExecutor
    for batch in _batches(st, order, half0):
        if budget.now() > end:
            break
        for j in batch:
            st.rip(j)
        if len(batch) == 1:
            res = {batch[0]: _find(st, batch[0], pres, hist, half0)}
        else:
            _FORK = (st, pres, hist, half0)
            try:
                with ProcessPoolExecutor(max_workers=min(workers, len(batch)),
                                         mp_context=mp.get_context("fork")) as ex:
                    res = {}
                    for j, r, (rc, vc, nps) in ex.map(_fork_find, batch):
                        res[j] = r
                        st.region_cache.update(rc)
                        for k, v in vc.items():
                            if k not in st.vis_cache or st.vis_cache[k]["pairs"] is None:
                                shapely.prepare(v["test"])      # preparation does not survive the pickle
                                st.vis_cache[k] = v
                        st.nopath_seen |= nps
            except Exception:       # no fork here: one by one
                res = {j: _find(st, j, pres, hist, half0) for j in batch}
            finally:
                _FORK = None
        for j in batch:
            r = res.get(j)
            if r is None:
                key = _nopath_key(st, j)
                if key is not None:
                    st.nopath_seen.add(key)
                out[j] = False
            elif r == "joined":
                out[j] = "joined"
            else:
                st.commit(j, *r)
                out[j] = True
    return out


def _settle_pair(st, a, b, hist, half0):
    """A pair that stays in conflict at the highest price (each one's best answer to the other is to cross it): rip
    both and route them one after the other, the second against the first as a hard obstacle, in both orders. True
    when an order leaves neither in any conflict; else both get their copper back."""
    saved = {j: ([dict(t) for t in st.tracks_of(j)], [st.vsite[k] for k in st.vias_of(j)]) for j in (a, b)}

    def put_back():
        for j in (a, b):
            st.rip(j)
        for j, (ts, vs) in saved.items():
            for v in vs:
                st.add_via(v, j, "hop")
            for t in ts:
                st.add_track(t, j)
    for x, y in ((a, b), (b, a)):
        st.rip(x)
        st.rip(y)
        ok = _route(st, x, PRES_MAX, hist, half0) is not False
        if ok:
            keep = st.local
            st.local = (set(range(len(st.bands))) if keep is None else set(keep)) - {x}
            try:
                ok = _route(st, y, PRES_MAX, hist, half0) is not False
            finally:
                st.local = keep
        if ok and not _conflicts(st, x) and not _conflicts(st, y):
            return True
        put_back()
    return False


def _local(st, opens, radius):
    """Bands whose copper comes within `radius` of an open band's ends or of the straight line between them (None:
    every band): the rippable set of one attempt."""
    if radius is None:
        return None
    d = st.d
    zone = shapely.union_all([LineString([d.pad_point(*st.bands[j].a), d.pad_point(*st.bands[j].b)]).buffer(radius)
                              for j in opens])
    shapely.prepare(zone)
    out = set(opens)
    for ly, ts in st.t.items():
        tr = st.ctx.tracks[ly]
        for k, t in enumerate(ts):
            if t["band"] is not None and t["band"] >= 0 and tr.alive(k) and zone.intersects(tr.geom[k]):
                out.add(t["band"])
    for k, v in enumerate(st.vsite):
        if st.vowner[k] is not None and st.vowner[k] >= 0 and zone.intersects(Point(v.x, v.y)):
            out.add(st.vowner[k])
    return out


def _negotiate(st, opens, end, rounds, rep, log, t0, radii=RADII, cand=None):
    """PathFinder over the store (module docstring) until no conflict, `rounds` or `end`. The rippable set starts at
    the bands within radii[0] of the open connections and grows to the next radius whenever a band finds no path.
    Returns the best legal state of a round: ((open, length), snapshot, dropped bands)."""
    bands, design = st.bands, st.d
    workers = _workers()
    rep["workers"] = workers
    for ly in design.layers:
        st.field_grid(ly)          # once, before any worker is forked
    ri = 0
    stuck = 0
    st.local = _local(st, opens, radii[0]) if radii else None
    if st.local is not None:
        st.local |= set(st.hit)

    def half0(j):
        bd = bands[j]
        ns = design.nets.get(bd.net)
        w = float(bd.width) if bd.width and bd.width > 0 else (ns.width if ns else design.min_width)
        return max(1.5, 4 * (w + st.ctx.clr(bd.net)))

    cache = {}
    need = {j for j in opens if _open(st, j, cache) is not None} | set(getattr(st, "hit", ()))
    need = {j for j in need if st.rippable(j)}
    hist = {}
    best = None
    nopath = set()
    pres = 0.0
    for rnd in range(rounds):
        if budget.now() > end:
            break
        rep["rounds"] += 1
        order = sorted(need, key=lambda j: (j in st.own, -float(bands[j].width or 0), j))
        rep["ripped"] += sum(1 for j in order if j in st.own)
        for j, res in _round(st, order, pres, hist, half0, end, workers).items():
            if res is True:
                rep["routed"] += 1
                nopath.discard(j)
            elif res is False:
                nopath.add(j)
        # conflicts (only rippable bands can be in one: fixed copper is an obstacle to every search)
        pairs = {}
        for j in list(st.own):
            if not st.rippable(j):
                continue
            for o, at in _conflicts(st, j).items():
                if o != j:
                    pairs[(min(j, o), max(j, o))] = at
        for (_a, _b), (ly, x, y, *_w) in pairs.items():
            key = (ly, round(x / HIST_R) * HIST_R, round(y / HIST_R) * HIST_R)
            hist[key] = hist.get(key, 0.0) + HIST
        # the legal state of this round: drop the most conflicted bands until no conflict is left
        deg = {}
        for e in pairs:
            for x in e:
                deg[x] = deg.get(x, 0) + 1
        live = set(pairs)
        drop = set()
        while live:
            k = max((x for x in deg if st.rippable(x)), key=lambda x: (deg[x], -x))
            drop.add(k)
            for e in [e for e in live if k in e]:
                live.discard(e)
                for x in e:
                    deg[x] -= 1
            deg.pop(k, None)
        stuck = stuck + 1 if nopath else 0
        if stuck >= GROW_AFTER and (not radii or ri >= len(radii) - 1) and not nopath <= st.last_resort:
            # fenced: the largest radius did not help either; pad-edge vias and the plane layer, priced
            st.last_resort |= nopath
            stuck = 0
            log(f"finish: last resort (pad-edge via, plane layer) for {sorted(nopath)}")
        if stuck >= GROW_AFTER and radii and ri < len(radii) - 1:
            stuck = 0
            ri += 1
            st.local = _local(st, opens, radii[ri])
            if st.local is not None:
                st.local |= set(st.hit)
            log(f"finish: {len(nopath)} without a path, rippable radius {radii[ri]} mm "
                f"({'all' if st.local is None else len(st.local)} bands)")
        # bands left open by this round (a T onto copper that was rerouted): routed again next round
        cache = {}
        broken = {j for j in (cand or opens) if st.rippable(j) and j not in nopath and _open(st, j, cache) is not None}
        # the legal state, counted exactly: the snapshot with the dropped bands ripped
        snap = st.snapshot()
        tmp = _restore(design, st.plan, snap, drop)
        cache = {}
        n_open = sum(1 for j in (cand or opens) if _open(tmp, j, cache) is not None)
        key = (n_open, round(_length(tmp), 1))
        log(f"finish round {rnd}: pres {pres:.2f}, rerouted {len(order)}, conflicts {len(pairs)}, no path "
            f"{len(nopath)}, broken {len(broken)}, legal state {n_open} open, t {time.time() - t0:.0f}s")
        if best is None or key < best[0]:
            best = (key, snap, set(drop))
        if 0 < len(pairs) <= 3 and pres > 100:
            log("finish: conflicts " + "; ".join(
                f"{a_}:{bands[a_].net if a_ >= 0 else 'fixed'}|{b_}:{bands[b_].net if b_ >= 0 else 'fixed'} "
                f"{ly} ({x:.2f}, {y:.2f}) {w_}" for (a_, b_), (ly, x, y, *w_) in pairs.items()))
        if pairs and pres >= PRES_LAST:
            hard = {x for e in pairs for x in e if st.rippable(x)} - st.last_resort
            if hard:
                # still in conflict at a price no detour beats: fenced as well (pad-edge vias, plane layer)
                st.last_resort |= hard
                if st.local is not None:
                    st.local = None        # what fences them may lie outside the radius: every band is rippable
                log(f"finish: last resort for {sorted(hard)} (in conflict at pres {pres:.0f}); every band rippable")
        settled = set()
        if pairs and pres >= PRES_MAX:
            for (a_, b_) in list(pairs):
                if a_ >= 0 and b_ >= 0 and st.rippable(a_) and st.rippable(b_) and budget.now() < end \
                        and not ({a_, b_} & settled) and _settle_pair(st, a_, b_, hist, half0):
                    settled |= {a_, b_}
            if settled:
                log(f"finish: settled deadlocked pairs one after the other: {sorted(settled)}")
                pairs = {e: v for e, v in pairs.items() if not set(e) & settled}
        exhausted = (not radii or ri >= len(radii) - 1) and nopath <= st.last_resort and stuck >= GROW_AFTER
        if not pairs and not broken and (not nopath or exhausted) and not settled:
            break
        need = ({x for e in pairs for x in e if st.rippable(x)} | nopath | broken) - settled
        pres = PRES0 if rnd == 0 else min(PRES_MAX, pres * PRES_MULT)
    return best


def _restore(design, plan, snap, drop):
    """A fresh store holding a snapshot, with the bands in `drop` ripped (shared vias go to their other users)."""
    tr, vs = snap
    d = Drawn(tracks=[dict(t) for t in tr], vias=[v for v, _o, _g in vs])
    d.via_bands = [o for _v, o, _g in vs]
    d.via_origin = [g for _v, _o, g in vs]
    st = _Store(design, plan, d)
    for j in sorted(drop):
        st.rip(j)
    # bands that lost their connection with a dropped band (a T onto its copper) leave no dangling copper
    for _ in range(3):
        cache = {}
        gone = [j for j in list(st.own) if st.rippable(j) and _open(st, j, cache) is not None]
        if not gone:
            break
        for j in gone:
            st.rip(j)
    return st


def finish(design, plan, drawn, budget_s, log=print, rounds=ROUNDS, radii=RADII):
    """Close the open bands of `drawn` (module docstring). Returns the new Drawn (or `drawn` itself when nothing
    is open); `.finish` holds the report."""
    t0 = time.time()
    end = budget.now() + max(1.0, float(budget_s or 0))     # on the run's clock (counted work under HASLAM_BUDGET=work)
    rep = dict(open_before=None, open_after=None, straps=0, rounds=0, routed=0, ripped=0, seconds=0.0, reverted=0,
               radius=None, schedule=dict(pres0=PRES0, mult=PRES_MULT, hist=HIST, cross="2 via_mm", rounds=rounds))
    try:
        st = _Store(design, plan, drawn)
    except Exception as e:      # the finish is a repair: never lose the drawing over it
        rep["error"] = f"{type(e).__name__}: {e}"
        drawn.finish = rep
        return drawn
    cand = [j for j in range(len(st.bands)) if tuple(st.bands[j].a) != tuple(st.bands[j].b)]
    cache = {}
    opens0 = [j for j in cand if _open(st, j, cache) is not None]
    rep["open_before"] = len(opens0)
    if not opens0:
        rep["seconds"] = time.time() - t0
        drawn.finish = rep
        return drawn
    rep["straps"], st.hit = _straps(st, log)
    best = _negotiate(st, opens0, end, rounds, rep, log, t0, radii, cand)
    rep["radius"] = "all" if st.local is None else max((r for r in radii if r is not None), default=None)
    if best is None:
        rep["seconds"] = time.time() - t0
        drawn.finish = rep
        return drawn
    if best[0][0] >= len(opens0):
        # no better than the drawing it was given: keep that drawing
        rep["open_after"] = len(opens0)
        rep["kept_input"] = True
        rep["seconds"] = time.time() - t0
        drawn.finish = rep
        log(f"finish: open {len(opens0)}, best legal state {best[0][0]}: drawing kept")
        return drawn
    st = _restore(design, plan, best[1], best[2])
    out = _result(st, drawn, design, cand, rep, log)
    if len(out.failed) > len(drawn.failed):
        rep["kept_input"] = True
        rep["open_after"] = len(opens0)
        out = drawn
    rep["seconds"] = time.time() - t0
    out.finish = rep
    return out


def _result(st, drawn, design, cand, rep, log):
    """The Drawn of the store, with failed recomputed, checked against the input drawing's violations; bands in a new
    violation are dropped. Pour islands stitched again."""
    stubs = [j for j in drawn.failed if j not in set(cand)]      # failed plane stubs: not the finish's to close

    def failed_now():
        cache = {}
        return sorted(stubs + [j for j in cand if _open(st, j, cache) is not None])

    def key(v):
        return (v[0], v[1], v[2], round(v[3][0], 2), round(v[3][1], 2))
    before = {key(v) for v in R.check(design, drawn)}
    out = st.to_drawn(drawn, failed_now())
    for _ in range(4):
        new = [v for v in R.check(design, out) if key(v) not in before]
        if not new:
            break
        for v in new[:6]:
            log(f"finish: new {v[0]} {v[1]}|{v[2]} at ({v[3][0]:.3f}, {v[3][1]:.3f}) {v[4]:.3f} mm")
        bad = set()
        for kind, na, nb, (x, y), _s in new:
            p = Point(x, y)
            best = None
            for ly, ts in st.t.items():
                tr = st.ctx.tracks[ly]
                for k in tr.near((x - 1, y - 1, x + 1, y + 1), 0.5):
                    t = ts[k]
                    if tr.alive(k) and t["net"] in (na, nb) and st.rippable(t["band"]) and \
                            t.get("band") is not None:
                        dd = tr.geom[k].distance(p)
                        if best is None or dd < best[0]:
                            best = (dd, t["band"])
            for k in st.ctx.vias.near((x - 1, y - 1, x + 1, y + 1), 0.5):
                v = st.vsite[k]
                if st.ctx.vias.alive(k) and v.net in (na, nb) and st.rippable(st.vowner[k]):
                    dd = Point(v.x, v.y).distance(p)
                    if best is None or dd < best[0]:
                        best = (dd, st.vowner[k])
            if best is not None:
                bad.add(best[1])
        if not bad:
            break
        for j in bad:
            st.rip(j)
        rep["reverted"] += len(bad)
        log(f"finish: dropped {len(bad)} bands in new violations {sorted({v[0] for v in new})}")
        out = st.to_drawn(drawn, failed_now())
    left = [v for v in R.check(design, out) if key(v) not in before]
    rep["new_violations"] = len(left)
    rep["open_after"] = len(out.failed)
    if getattr(design, "pours", None):
        try:
            out.stitch = R._stitch(st.ctx, design, out)
        except Exception as e:     # stitching is a repair: never lose the drawing over it
            out.stitch = dict(error=f"{type(e).__name__}: {e}")
    log(f"finish: open {rep['open_before']} -> {rep['open_after']}, new violations {len(left)}, "
        f"straps {rep['straps']}, rounds {rep['rounds']}")
    return out


# ---- the bridge finish: the engine's placement and critical copper, the rest routed by haslam.route.cli ----------

BRIDGE_TIME = 900.0     # route.cli --time (HASLAM_BUDGET=work units), as the control that measured it


def _loop_sets(design):
    """[(bodies, nets)] of every commutation cell and owned decoupling pair in the brief (grounds.local.find_groups):
    the parts of its loop (loop terminals, owned input capacitors, low-side switch; the capacitor and its IC) and the
    nets the loop carries (its hot nets and its ground)."""
    cached = getattr(design, "_negotiate_loops", None)
    if cached is not None:
        return cached
    out = []
    try:
        from .grounds import local
        for g in local.find_groups(design, decap=True):
            if g.kind not in ("cell", "decap"):
                continue
            bodies = {bp[0] for bp in list(g.loop) + list(g.pads)}
            out.append((bodies, set(g.hot_nets) | {g.net}))
    except Exception:          # no brief: rank and tension decide alone
        out = []
    design._negotiate_loops = out
    return out


def _keep(design, plan, j):
    """Band j's copper goes to the bridge as locked copper: not a band (stitch, strap, ground slot), a plane stub,
    a ground scheme's rank-0 band (commutation cell), a hot band (tension >= HOT_TENSION), or a band of a net that a
    commutation cell's or decoupling pair's loop carries with an end on one of that loop's parts (_loop_sets): the
    loops' copper as the engine drew it."""
    bands = plan.bands
    if j is None or j < 0 or j >= len(bands):
        return True
    bd = bands[j]
    if tuple(bd.a) == tuple(bd.b) or bd.rank == 0:
        return True
    ns = design.nets.get(bd.net)
    ten = bd.tension if bd.tension is not None else ns.tension if ns else 1.0
    if ten >= HOT_TENSION:
        return True
    for bodies, nets in _loop_sets(design):
        if bd.net in nets and (bd.a[0] in bodies or bd.b[0] in bodies):
            return True
    return False


def _lock_all(path):
    """Mark every track, arc and via of a written board locked (the bridge exports locked copper as fixed wiring).
    Returns how many were marked."""
    import re
    txt = open(path).read()
    out, last, n = [], 0, 0
    for m in re.finditer(r"\((segment|arc|via)\s", txt):
        i, depth, k = m.start(), 0, m.start()
        while k < len(txt):
            ch = txt[k]
            if ch == "(":
                depth += 1
            elif ch == ")":
                depth -= 1
                if depth == 0:
                    break
            elif ch == '"':
                k = txt.index('"', k + 1)
            k += 1
        if i < last:
            continue
        blk = txt[i:k + 1]
        if "(locked" not in blk:
            key = "(layers " if m.group(1) == "via" else "(layer "
            j = blk.find(key)
            if j > 0:
                blk = blk[:j] + "(locked yes) " + blk[j:]
                n += 1
        out.append(txt[last:i])
        out.append(blk)
        last = k + 1
    out.append(txt[last:])
    open(path, "w").write("".join(out))
    return n


def bridge(design, plan, drawn, out_path, seed=0, time_s=BRIDGE_TIME, log=print, keep_critical=True, keep_all=False,
           tag="bridge", fanout=False, probe=False, reserve_s=0.0):
    """Write the engine's placement with only its kept copper (_keep; every band's copper when keep_critical is
    False is dropped instead; with keep_all every drawn track and via is kept: the router then only closes the opens,
    the 'close' bridge), locked, and route the rest with `python -m haslam.route.cli route` under the design
    pipeline's environment (HASLAM_BUDGET=work, the pinned Freerouting fork), in OUT.<tag>/. Returns {'board': routed
    path or None, 'kept_tracks', 'kept_vias', 'locked', 'seconds', 'rc', 'log'}. A probe only routes
    the placed board and its module copper, with one autorouter pass and no repair rounds. `reserve_s`: wall seconds
    the caller needs after the bridge before this run's hard deadline (its judge of the routed board): the router is
    stopped that much earlier, and does not start when the deadline leaves it nothing ('skipped')."""
    import shutil
    import subprocess
    import sys
    from pathlib import Path
    from . import io as _io
    t0 = time.time()
    out_path = Path(out_path).absolute()         # the router runs in its own folder
    wd = out_path.parent / (out_path.stem + "." + tag)
    wd.mkdir(parents=True, exist_ok=True)
    src = Path(design.source)
    stem = src.stem
    kept = Drawn()
    vb = list(getattr(drawn, "via_bands", []) or [])
    for t in drawn.tracks:
        if keep_all or (keep_critical and _keep(design, plan, t.get("band", -1))):
            kept.tracks.append(t)
    for k, v in enumerate(drawn.vias):
        if keep_all or (keep_critical and _keep(design, plan, vb[k] if k < len(vb) else -1)):
            kept.vias.append(v)
    kept.via_bands = [-1] * len(kept.vias)
    kept.via_origin = ["kept"] * len(kept.vias)
    inp = wd / f"{stem}.kicad_pcb"
    _io.write(design, kept, inp)
    locked = _lock_all(inp)
    for ext in ("kicad_pro", "kicad_dru", "haslam_intent.json"):
        f = src.with_suffix("." + ext) if ext != "haslam_intent.json" else src.parent / f"{stem}.haslam_intent.json"
        if f.exists():
            shutil.copy2(f, wd / f.name)
    lib = src.parent / "fp-lib-table"
    if lib.exists():
        (wd / "fp-lib-table").write_text(lib.read_text().replace("${KIPRJMOD}", str(src.parent)))
    routed = wd / "routed" / f"{stem}.kicad_pcb"
    routed.parent.mkdir(exist_ok=True)
    for f in wd.glob(f"{stem}.*"):
        if f.suffix != ".kicad_pcb" and f.is_file():
            shutil.copy2(f, routed.parent / f.name)
    env = dict(os.environ, HASLAM_BUDGET="work", PYTHONHASHSEED="0", HASLAM_WORKERS="1", OMP_NUM_THREADS="1",
               NUMBA_CACHE_DIR=str(wd / "numba"))
    pin = Path(os.environ.get("HASLAM_HOME", str(Path.home() / ".cache/haslambench"))) / "haslam-freerouting.pin"
    if "HASLAM_BRIDGE_FREEROUTING" not in env and pin.exists():
        env["HASLAM_BRIDGE_FREEROUTING"] = pin.read_text().strip()
    src_root = str(Path(__file__).resolve().parents[2])
    env["PYTHONPATH"] = src_root + (os.pathsep + env["PYTHONPATH"] if env.get("PYTHONPATH") else "")
    cmd = [sys.executable, "-m", "haslam.route.cli", "route", str(inp), str(routed), "--seed", str(int(seed)),
           "--time", str(float(time_s)), "--report", str(wd / "route.json")]
    if fanout:
        cmd += ["--fanout", "--set", "bridge.neckdown=1"]
    if probe:
        cmd += ["--passes", "1", "--rounds", "0", "--no-finish", "--no-last-mile", "--no-thermal",
                "--router-share", "0.45", "--set", "bridge.thermal_via_s=0"]
    logf = wd / "route.log"
    # every bridge runs through haslam.proc, so the router inherits this run's hard deadline as HASLAM_DEADLINE (its
    # own clock winds its stages down before it) and past that deadline its whole process group is stopped. The
    # probe keeps its stage limit (budget.stage_wall); the full and 'close' bridges are bounded by the hard deadline
    # only, so a bridge that finishes is never cut short. Before, those ran with no limit: a router stuck before its
    # first deadline check (a 7 h rule evaluation in constraints.plan) outlived the run and lost its result.
    from haslam import proc
    limit = budget.stage_wall(time_s) if probe else None
    if reserve_s:
        # the caller's own need after the bridge (the judge's DRC) is kept from the hard deadline, not left to
        # whatever the router leaves (warmstart-ab2: an 11 h run lost to a judge DRC given the last 24 s)
        room = budget.wall_left() - float(reserve_s)
        if room <= 0:
            log(f"bridge {tag}: skipped: {budget.wall_left():.0f} s to the hard deadline, {reserve_s:.0f} s needed after it")
            return dict(board=None, skipped=f"time: {reserve_s:.0f} s kept for the judge, "
                                            f"{max(0.0, budget.wall_left()):.0f} s to the hard deadline",
                        kept_tracks=len(kept.tracks), kept_vias=len(kept.vias), locked=locked,
                        seconds=round(time.time() - t0, 1), rc=None, log=str(logf), input=str(inp))
        limit = room if limit is None else min(limit, room)
    with open(logf, "w") as lf:
        try:
            rc = proc.run("elastic.fanout" if probe else "elastic.bridge", cmd, cwd=str(routed.parent), env=env,
                          stdout=lf, stderr=subprocess.STDOUT, timeout=limit).returncode
        except subprocess.TimeoutExpired:
            budget.note_wall_stop("elastic.fanout" if probe else "elastic.bridge")
            rc = 124
    # counted work: the router's own clock (it runs under HASLAM_BUDGET=work) charged to this run's, so the bridge
    # spends the run's one budget; its last '[haslam.budget]' report says what it charged
    charged = None
    try:
        for line in reversed(logf.read_text(errors="replace").splitlines()):
            if line.startswith("[haslam.budget] "):
                charged = float(json.loads(line[len("[haslam.budget] "):]).get("charged_s") or 0.0)
                budget.charge("child_s", charged)
                break
    except (OSError, ValueError, TypeError):   # a missing or unreadable report charges nothing (the wall ceiling still holds)
        pass
    if probe and charged is None:
        budget.charge("child_s", time_s)
    ok = routed.exists() and routed.stat().st_size > 0
    rep = dict(board=str(routed) if ok else None, kept_tracks=len(kept.tracks), kept_vias=len(kept.vias),
               locked=locked, seconds=round(time.time() - t0, 1), rc=rc, log=str(logf),
               report=str(wd / "route.json"), input=str(inp))
    log(f"bridge: kept {len(kept.tracks)} tracks, {len(kept.vias)} vias (locked {locked}), route.cli rc {rc}, "
        f"{rep['seconds']} s")
    return rep


def _plane_scheme(design):
    """The plane scheme with a physical price (grounds/plane.py, its `shadow`), or None."""
    for sc in getattr(design, "ground_schemes", None) or []:
        if getattr(sc, "shadow", None) is not None and getattr(sc, "layer", None):
            return sc
    return None


def plane_audit(design, board_path):
    """The ground scheme's price on a delivered board, in its own currency (mm of a plain band), summed over every
    priced plane (the scheme's own and, on 4+ layers, the further inner planes, each with the routing layers whose
    return it carries: plane.Plane._more_planes):
    spend_mm   the field integrated over other nets' tracks on the plane layer plus the net's via_mm (price.py) per
               via of another net that pierces the plane (the quantity the planner minimises);
    slots      other nets' plane copper grown by the pour clearance + half its minimum width and merged (KiCad drops
               fill narrower than that, metrics' rule): per slot its plane, length l and width g, the victims (other
               nets' tracks on the layers it carries crossing it), each victim's dL = slot_dl(l, g) and, where the
               victim has a return-inductance budget (the scheme's stakes: allocation a, utilisation u0),
               u = u0 + dL / a;
    dl_nH      sum of the victims' dL; emi_mm the common-mode term: per slot and victim W_E dL_slot(l) l |J_ab| mean
               (the scheme's _Phys: WE per net, _je the cable pairs' flow) - 0 without cable pairs;
    hazards    one per slot with a victim whose budget the cut breaks, at the budget owner's own severity: a
               structure's (place terms) at u > 1; an edge budget (the return-path critic's info line, a = DV_INFO Z0
               t_r) where the critic would warn (dV/V >= DV_WARN). Rows below that keep their u and severity.
    Returns {} without a physical plane price."""
    from haslam.board.kicad_file import load as load_board
    from .grounds import plane as GP
    sc = _plane_scheme(design)
    if sc is None:
        return {}
    G = sc.G
    bd = load_board(str(board_path), rules=False)
    f = getattr(design, "ground_field", None)
    pr = price_of(design)
    gn = set(getattr(design, "ground_nets", None) or ()) | {G}
    more = getattr(sc, "more", None) or {}
    planes = [(sc.shadow, sc.layer, sc.area)] + [(sh, L, ar) for L, (sh, ar) in more.items()]
    tracks = []
    for t in bd.tracks:
        if not t.net or t.net in gn:
            continue
        g = LineString([tuple(t.start), tuple(t.end)])
        if g.length > 0:
            tracks.append((t.layer, t.net, g, float(t.width)))
    vias = [v for v in bd.vias if v.net and v.net not in gn]
    spend, cut, slots = 0.0, 0.0, []
    for ph, L, plane in planes:
        grow = ph.pc + ph.mt / 2.0
        on = [(n, g, w) for LL, n, g, w in tracks if LL == L]
        off = [(n, g, w) for LL, n, g, w in tracks if LL != L and LL not in design.plane_layers
               and (ph.refs is None or LL in ph.refs)]
        if f is not None:
            for _n, g, _w in on:
                k = max(2, int(math.ceil(g.length / FIELD_RES)))
                pts = shapely.get_coordinates(shapely.line_interpolate_point(g, np.linspace(0, g.length, k)))
                v = f(L, pts[:, 0], pts[:, 1])
                if v is not None:
                    spend += float(np.mean(np.maximum(np.nan_to_num(np.asarray(v, float)), 0.0))) * g.length
        pv = [v for v in vias if plane.covers(Point(v.x, v.y))]
        spend += sum(pr.via_mm(v.net) for v in pv) / len(planes)   # a through via pierces every plane: once in all
        cut += sum(g.intersection(plane).length for _n, g, _w in on)
        pieces = [g.buffer(w / 2 + grow, quad_segs=2) for _n, g, w in on if g.intersects(plane)]
        pieces += [Point(v.x, v.y).buffer(float(v.size) / 2 + grow, quad_segs=2) for v in pv]
        if not pieces:
            continue
        u = shapely.union_all(pieces)
        polys = [q for q in getattr(u, "geoms", [u]) if q.area > 0]
        tree = shapely.STRtree([g for _n, g, _w in off]) if off else None
        for q in polys:
            c = np.asarray(q.minimum_rotated_rectangle.exterior.coords)
            lq = float(np.hypot(*np.diff(c, axis=0).T).max())
            l = max(lq - 2 * grow, 1e-3)
            gw = max(q.area / max(lq, 1e-9) - ph.mt, ph.g)
            dl = float(GP.slot_dl(l, gw))
            jbar = 0.0
            if ph.JE:
                xy = np.asarray(shapely.get_coordinates(q.exterior.segmentize(1.0)))
                jbar = float(np.mean(ph._je(xy[:, 0], xy[:, 1])))
            vict = sorted({off[int(i)][0] for i in (tree.query(q, predicate="intersects") if tree is not None else [])})
            rows = []
            for n in vict:
                st_ = [s_ for s_ in ph.stake.get(n, ()) if s_[0] > 0]
                uu = max((s_[1] + dl / s_[0] for s_ in st_), default=None)
                # severity as the budget's owner states it: a structure's budget (place terms) is broken at u > 1;
                # an edge budget is the return-path critic's info line (a = DV_INFO Z0 t_r), so the cut's dV/V =
                # u DV_INFO and the critic's own severity applies (warn at DV_WARN)
                us = max((s_[1] + dl / s_[0] for s_ in st_ if s_[3] is not None), default=None)
                ue = max((dl / s_[0] for s_ in st_ if s_[3] is None), default=None)
                sev = "warn" if (us is not None and us > 1.0) else None
                if ue is not None:
                    sev = sev or RP.severity(ue * RP.DV_INFO)
                rows.append(dict(net=n, dL_nH=round(dl, 3), u=None if uu is None else round(uu, 3), severity=sev,
                                 emi_mm=round(ph.WE.get(n, 0.0) * dl * l * jbar, 3)))
            cx, cy = q.centroid.coords[0]
            slots.append(dict(layer=L, at=[round(cx, 2), round(cy, 2)], l_mm=round(l, 2), g_mm=round(gw, 3),
                              victims=rows))
    hz = [dict(code="plane_cut_over_budget", severity="warn", layer=s_["layer"], slot=s_["at"], l_mm=s_["l_mm"],
               victims=[r for r in s_["victims"] if r["severity"] == "warn"],
               message=f"a slot of {s_['l_mm']} mm in {s_['layer']} at {s_['at']} breaks the return budget of "
                       + ", ".join(r["net"] for r in s_["victims"] if r["severity"] == "warn"))
          for s_ in slots if any(r["severity"] == "warn" for r in s_["victims"])]
    ph = sc.shadow
    return dict(spend_mm=round(spend, 1), cut_mm=round(cut, 1),
                longest_slot_mm=round(max((s_["l_mm"] for s_ in slots), default=0.0), 2),
                dl_nH=round(sum(r["dL_nH"] for s_ in slots for r in s_["victims"]), 3),
                emi_mm=round(sum(r["emi_mm"] for s_ in slots for r in s_["victims"]), 3),
                mm_per_nH=round(1.0 / GP.lprime(ph.w_typ, ph.h), 3), slots=slots, hazards=hz)


def rank_key(judge, metrics=None, audit=None):
    """Lower is better: integrity problems first (io.integrity, judge['invalid']: a board the benchmark's scorer
    rejects is worth nothing, whatever it routes), KiCad opens (signal + plane), KiCad errors (every error-level
    type, starved_thermal included, as the scorer counts them), then the physics in one currency (mm of a plain
    band, the plane price's): the plane price's spend on the delivered copper plus the hot loops' nH (all cells)
    at the scheme's mm per nH (1 / L' of a typical trace); without a price field the worst hot-loop nH; then track
    length. The audit's hazards are reported, not ranked: counted with the opens (2026-12-06, tag
    dead-end/elastic-hazards-in-rank) they let the full bridge, which does not see the plane price, win on
    solar-small with 2-3x the plane cut (its slots break fewer budgets only because fewer victims cross them)."""
    s = (judge or {}).get("summary") or {}
    opens = s.get("signal_unconnected", 0) + s.get("plane_unconnected", 0)
    errors = sum((judge or {}).get("counts", {}).values())
    m = metrics or {}
    if audit:
        nh = sum((m.get("hot_loop_nH") or {}).values())
        phys = float(audit.get("spend_mm") or 0.0) + float(audit.get("mm_per_nH") or 0.0) * nh
    else:
        nh = m.get("hot_loop_nH_max")
        phys = float(nh) if nh is not None else 0.0
    invalid = len((judge or {}).get("invalid") or ())
    return (invalid, opens, errors, round(phys, 2), float(m.get("track_mm") or 0.0))
