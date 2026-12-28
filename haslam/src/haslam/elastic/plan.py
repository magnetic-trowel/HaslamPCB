# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Band planner: route every connection over the portals of each layer's free-space mesh, planar per layer, with
negotiated prices.

Connections. Per net a spanning tree over its pads (pads of one part included: a part does not join them);
pads the footprint bonds (same pad number, overlapping copper on a shared layer) count as one. A plane net with a
known pour layer gets a stub band (pad -> via) per surface-mount pad off its pour layers; one without is planned
like any other net.

Ordered portals (the topological sketch). Every portal keeps the left-to-right order of the band passes through
it (`pband`, tokens). A search state is (portal, gap between two of its passes, side entered); a step through
triangle t is a chord of t from a gap of one portal to a gap of another, a pad wall, or a via site in t. Conflicts
of a chord: every chord of another net in t whose ends interleave with it (exact, the order is topological), and
t holding another net's via. A triangle with a via belongs to the via's net alone (on every layer: a via is copper
on all of them), so chords to an interior point never meet other nets and the sketch stays planar. A via site in
a pad's exit triangles is reserved to that pad's net. A conflict costs CROSS, more than a via pair and its detour,
so a band changes layer where a via fits and crosses only where none does. Over-filling a hard portal (both ends
on one body or on fixed walls: no move can widen it) costs the same.

Prices. Entering a portal costs the step length times the layer factor (plane_cost on a plane layer) times
(1 + history) * (1 + k * overuse-if-added / capacity) * (1 + KFIT * overfit / capacity); a via adds
via_mm(net) (price.py) * (1 + the overuse its keep-out disc adds to the used portals around it). Capacity is per
group: a
portal, or a chain of collinear portals joined at open (cell-grid) vertices, which together span one wall-to-wall
gap. A via site is exclusive: it blocks the sites within one via pitch.

Negotiation (PathFinder). Pass 0 at k = K0; then up to `rounds` rounds that raise history on overfull groups and
re-route every band through one (or with a via next to one) or with a conflict, k and CROSS doubling per round.

Taut path. Each portal is split into lanes, one per pass in its order (packed by width plus the pair clearance to
each neighbour and wall plus the drawer's DRAW_MARGIN, the slack shared evenly), so lanes of neighbours never
overlap and taut paths keep the planned order. Each leg is string-pulled (funnel algorithm) through the pad wall it
leaves, its lanes and the pad wall it reaches. Then `legalise` checks every path against fixed copper with the
drawer's own obstacle model (pair clearance + MARGIN, hole clearances, edge, keep-outs, kept thermal spokes) at the
width it is planned at (neck within NECK_REACH of its pads), moves stretches that cut a corner back into that room,
and counts what still does not fit as overflow on the band's nearest portal (`summary()['path_shortfall']`).

Thermal spokes. Two of the four spokes of every pad served by a pour of its net (not solid-connected) are walls in the
mesh (mesh.spokes: the drawer's geometry, the two farthest from other nets' fixed copper); `Plan.spokes` lists them
per layer as (body, pad, k), k the drawer's spoke index, so the drawer can keep the same two.

Warm start (`plan(design, prev)`). A plan carries `memory`: per band and leg, each gap it passes as the gap's two
wall points tied to the bodies they belong to (body-local coordinates; board points for the edge and open space)
plus the band's lane centre as a fraction across it, and its vias (where they stand, and tied to the nearest
body). The next plan rebuilds every gate at the new poses, threads the polyline through the new mesh (portal chain
and side from geometry, reduced: a portal crossed and at once crossed back drops out) and keeps the band if the
line stays in free space and starts and ends at its pads or vias.

Order of carried passes (topological, not geometric). The rebuilt lines of two bands can cross where their gates
ride on different bodies, so positions along a portal are not used to order them. A pass is placed in a portal by
its relation to each pass already there: walk both along their common run of portals, forwards and backwards, to
where they part (a different exit of a triangle, or their end points); the side they part to says which of the two
lies nearer which end of the portal (the order a planar sketch must have; Leiserson-Maley / Hershberger-Snoeyink
crossing sequences). Two passes that part to opposite sides at the two ends of the run must cross: only then (and
between passes of one net, which cannot conflict) do the old order and position decide. So a carried plan gains a
crossing only when the homotopy of a band changed (a body passed through its line) or its crossing sequence goes
round a grid vertex in open space the other way than its neighbour's.

Repair. Kept bands never move by themselves, so a warm plan would inherit every conflict it was given. After the
carry-over, a few bands in conflicts (REPAIR_SHARE of the bands, at least REPAIR_MIN searches) are searched again
freely, alone and then pairwise, and kept only when the plan's conflicts drop without more real crossings and with
at most REPAIR_OVER mm of overflow per conflict removed (`repair_crossings`); it moves at most REPAIR_CHURN of the
bands, counting those the round had to search freely anyway, and conflicts of those come first.

Pairs. A band searched again in a warm round (dirty or hurt) that only gets through by crossing a kept band takes
that band with it: both are removed and routed again in both orders, kept when they no longer cross each other and
the plan's crossings dropped (`pair_fix`); else the crossing stays and the loop gets its push. Same churn budget.

Module ends. A real pad joined by its body's own copper of its net (a module's pour or tracks on a layer the pad is
on, `_metal`) may be left from anywhere on that copper's wall: a pad sunk in its own pour is reached through the
pour. A port pad (`PadShape.port`) is left from itself only. A net with copper on a module but no pin there gets one
of the module's pads of the net as a pin (a port first, `_module_pins`).

Carry-over limits. A band whose line now crosses a wall (a body moved across it, a gap closed), whose via has
lost its room on some layer, or whose net's needs changed (pads served by a pour, bonded or loose differ) is
dirty and searched again. Kept bands that the move gave new crossings or clearly more overflow (OVER_TOL, OVER_REL)
are searched again too; everything else holds its slots, and later searches route around it. Same poses give the
same plan.

Re-pull (topology carry). A band that no longer threads, or that the move hurt, is first searched again inside
its sleeve: the union of the quadrilaterals between consecutive gates (each gate = its two wall features, moved
with their bodies), through its old vias or sites within 1 mm of them. That keeps it on the same side of every
obstacle and on the same layers. Only when the sleeve holds no way, or more crossings than before, is the band
dirty and searched freely (guided towards its old route).

Room a band takes in a portal (`_Planner.foot`): width plus clearance against the two walls' nets, except that a
wall of its own net (its own pad, a pad of the same net) needs no clearance, and within NECK_REACH of either of its
pads the band counts at its neck width (the drawer necks it there).

Overflow is counted per physical gap: the parallel portals the mesh cuts between one pair of wall features count
once, at the worst of them (the others are reported at most full). `plan.overfull()` lists the overfull gaps with
the two wall points that limit each (owner body, board point), capacity, load, the bands through it and `stuck`, the
reason no body move can open it ('board edge': both walls are the outline, e.g. a bridge between the edge and a
milled slot, edge clearance taken on both sides; 'one body'; 'fixed walls'), None when a move can.

Ground hook. `design.ground_field(layer, xs, ys)` (prices >= 0) replaces plane_cost: other nets' steps cost
length * (1 + field at the triangle's centroid); `design.ground_keep` [(layer, polygon[, nets])] closes the portals
and via sites inside those areas to other nets (to nets outside `nets` when an area lists them; approximation of a
wall: a pad of another net inside one can still start there). `plan.portal_free(layer)` gives the width left per
portal for the ground module. The other ground hooks (haslam.elastic.grounds lists them all) read here:
ground_update (start of every plan), ground_via_cost, ground_dir, ground_served / ground_tree / ground_conns
(_plan_nets), ground_band (a band's own width, tension, rank: rank leads the band order), ground_dirty (bands
searched again).
"""
from __future__ import annotations

import math
from itertools import chain

import numpy as np
import shapely
import shapely.ops
from numba import njit
from scipy.spatial import cKDTree
from shapely.geometry import LineString

from haslam import budget

from . import mesh as meshmod
from . import price
from .mesh import _seg_dist
from .model import Band, Plan, Portal, Push, ViaSite

CLOSED_GAP = 0.05   # mm: a portal with less usable length than this, or than the thinnest band's necked footprint,
                    # is closed (no band fits a gap that narrow)
DRAW_MARGIN = 0.005  # mirrors realise.MARGIN: the drawer keeps this over every clearance (lanes and capacity too)
CHECK_SLACK = 0.002  # mirrors realise.CHECK_SLACK: its own check wants this much more
LEGAL_NEAR = 1.0     # mm: bodies this near a leg's room decide whether last plan's legalised leg still holds
SHORT_MIN = 0.02     # mm: a path stretch less than this outside its room is not counted as overflow (noise)
LEGAL_ITERS = 4      # rounds of pushing taut path points out of fixed copper's clearance (legalise)
K0 = 0.5            # present-congestion factor of pass 0, doubles each round
NECK_REACH = 2.0    # mm from a pad within which the drawer may neck a band down to NetSpec.neck
GUIDE = 0.6         # step-cost factor near a dirty band's previous route: re-searched bands keep their topology
HIST = 0.5          # history added per round to an overfull portal (plus its relative overuse)
KFIT = 4.0          # price of a band wider than a portal on its own
CROSS = 50.0        # same-layer crossing with another net, mm equivalent (> a via pair and its detour); doubles
                    # per round: a big price from the start would make every forced crossing search the whole board
CROSS_MAX = 4 * CROSS
K_MAX = 16.0
K_GROW = 2.0        # present-congestion factor per negotiation round
CROSS_GROW = 2.0    # crossing price per negotiation round
MAXPOP = 6000       # search work cap (closed states) per band: forced conflicts would otherwise sweep the board
OVER_TOL = 1.0      # mm: overflow a kept band may gain from a body move before it is searched again ...
OVER_REL = 0.5      # ... or this share of what it had, whichever is more (a move changes every gap a little)
BOND_TREE = 200     # pins of one net above which _bonded_groups finds overlaps with a spatial tree
TREE_CACHE = 30     # pin groups above which _tree computes the closest pair of every two groups once
STUB_REACH = 3.0    # mm: a plane pad farther than this from a pour it could drop a via into joins by a band
REROUTES = 4        # at most this many re-routes per band over all rounds (on average)
WARM_ROUNDS = True  # negotiate dirty and hurt bands again after a warm start (kept bands never move)
REPAIR_SHARE = 0.05  # warm start: free searches per round spent on bands in a crossing (share of the bands) ...
REPAIR_MIN = 3       # ... or at least this many
REPAIR_CHURN = 0.08  # ... and it moves at most this share of the bands, counting those searched freely anyway
RESERVE_MAX_EXITS = 1000  # ... only for pads with at most this many exit triangles (pins in a fine-pitch row)
RESERVE_EXITS = False # each band end's outward pad exit triangle belongs to its net (_reserve_exits)
GEODESIC = 0        # warm start: open-vertex turns a carried leg may be straightened round (_geodesic); 0: off
FLIP_TRIES = 0      # warm start: turns round open grid vertices tried per round (flip_open); 0: off, see flip_open
REPAIR_OVER = 0.1    # mm of overflow a repair may add per conflict it removes
STALE = 3           # rounds without a better (conflicts, overflow) before negotiation stops
_INF = 1e300
_LAST = (2.0, 0, None)   # order key of a pass with none (searched, not carried over): after every carried one
_TOK = 1 << 20      # a band's passes through portals are tokens bi * _TOK + k, so a band may pass a portal twice


def _via_dims(design, net):
    """(size, drill, room, pitch) of a via of `net` under the board's hole rules: room = how far its centre must
    be from other copper (copper clearance to its pad, hole clearance to its hole); pitch = least distance to
    another via (copper clearance, hole to hole)."""
    hr = getattr(design, "hole_rules", None) or {}
    size = max(net.via_size, hr.get("via_diameter_min") or 0.0)
    drill = max(net.via_drill, hr.get("via_drill_min") or 0.0)
    hc = hr.get("hole_clearance_via") or getattr(design, "hole_clearance", 0.0) or 0.0
    room = max(size / 2 + net.clearance, drill / 2 + hc)
    pitch = max(size + net.clearance, drill + (hr.get("hole_to_hole_via") or 0.0))
    return size, drill, room, pitch


def _pour_union(design, net, layers=None):
    """Union of the pour areas of `net` (on `layers` if given), None when the design lists none."""
    pours = getattr(design, "pours", None)
    if not pours:
        return None
    gs = [poly for n, L, poly in pours if n == net and (layers is None or L in layers)]
    if not gs:
        return None
    area = shapely.union_all(gs)
    # no-pour rule areas (keep-outs of kind "pours") on those layers: KiCad pours nothing there (realise._pour_fill)
    nopour = [k[0] for k in getattr(design, "keepouts", None) or [] if len(k) == 3 and "pours" in k[2]
              and (layers is None or "*" in k[1] or any(L in k[1] for L in layers))]
    return shapely.difference(area, shapely.union_all(nopour)) if nopour else area


# ---- static graph ----------------------------------------------------------------------------------------------

class _Graph:
    """Meshes of every layer with global portal and triangle ids, and the via sites (built once per plan)."""

    def __init__(self, design, meshes, extra=None):
        self.layers = list(design.layers)
        self.meshes = [meshes[L] for L in self.layers]
        nL = len(self.layers)
        self.fac = np.array([design.plane_cost if L in design.plane_layers else 1.0 for L in self.layers])
        po, to = [0], [0]
        for M in self.meshes:
            po.append(po[-1] + M.n_portals)
            to.append(to[-1] + len(M.tris))
        self.off, self.toff = np.array(po, np.int64), np.array(to, np.int64)
        self.P, self.T = int(po[-1]), int(to[-1])

        def cat(f, shape, dt=float):
            parts = [f(li, M) for li, M in enumerate(self.meshes)]
            return np.concatenate(parts).astype(dt) if parts else np.zeros(shape, dt)

        self.pa = cat(lambda li, M: M.pa, (0, 2))
        self.pb = cat(lambda li, M: M.pb, (0, 2))
        self.plen = cat(lambda li, M: M.length, (0,))
        self.player = cat(lambda li, M: np.full(M.n_portals, li), (0,), np.int64)
        self.ptri = cat(lambda li, M: M.ptri + self.toff[li], (0, 2), np.int64)
        self.tport = cat(lambda li, M: np.where(M.tri_portal >= 0, M.tri_portal + self.off[li], -1), (0, 3), np.int64)
        self.tlayer = cat(lambda li, M: np.full(len(M.tris), li), (0,), np.int64)
        self.tfac = self.fac[self.tlayer] if self.T else np.zeros(0)
        if getattr(design, "pours", None) and self.T:
            # a band cuts a pour only where the pour is: price plane_cost there, plain length elsewhere
            for li, (L, M) in enumerate(zip(self.layers, self.meshes)):
                if L not in design.plane_layers or not len(M.tris):
                    continue
                area = _pour_union(design, design.plane_layers[L], [L])
                sl = slice(self.toff[li], self.toff[li + 1])
                inside = (shapely.contains_xy(area, M.centroid[:, 0], M.centroid[:, 1]) if area is not None
                          else np.zeros(len(M.tris), bool))
                self.tfac[sl] = np.where(inside, self.fac[li], 1.0)
        self._ground(design)
        self._direction(design)
        self.mid = (self.pa + self.pb) / 2
        self.wnet_a = np.concatenate([M.net_a for M in self.meshes]) if self.P else np.zeros(0, object)
        self.wnet_b = np.concatenate([M.net_b for M in self.meshes]) if self.P else np.zeros(0, object)
        names = sorted({n for n in list(self.wnet_a) + list(self.wnet_b) if n})
        idx = {n: i for i, n in enumerate(names)}
        self.wnet_names = names
        self.wnet_a_id = np.array([idx.get(n, -1) if n else -1 for n in self.wnet_a], np.int64)
        self.wnet_b_id = np.array([idx.get(n, -1) if n else -1 for n in self.wnet_b], np.int64)
        # hard portals: both ends on walls no body move can part (one body, or fixed walls): filling one over its
        # width is as undrawable as a crossing and is priced like one
        oa = cat(lambda li, M: M.owner_a, (0,), np.int64)
        ob = cat(lambda li, M: M.owner_b, (0,), np.int64)
        fixed = np.array([b.fixed for b in design.bodies] + [True], bool)   # index -1: walls

        def wall_fixed(o):
            return np.where(o >= 0, fixed[np.clip(o, 0, None)], o != meshmod.OPEN)
        self.hard = ((oa == ob) & (oa >= 0)) | (wall_fixed(oa) & wall_fixed(ob))
        self._groups(design)
        self._sites(design, extra)
        self._keep(design)
        V = len(self.vxy)
        # vias per global triangle (a via sits in one triangle on every layer)
        hosts = self.vhost.ravel() if V else np.zeros(0, np.int64)
        vids = np.repeat(np.arange(V), nL) if V else np.zeros(0, np.int64)
        o = np.argsort(hosts, kind="stable")
        self.tv_idx = vids[o].astype(np.int64)
        self.tv_ptr = np.searchsorted(hosts[o], np.arange(self.T + 1)).astype(np.int64)
        self.hscale = min(1.0, float(self.fac.min())) if nL else 1.0
        self._build_reach(design)

    def _ground(self, design):
        """Ground price hook. `design.ground_field(layer, xs, ys)` (extra cost per mm for another net's band)
        replaces the flat plane_cost: a step through a triangle costs its length * (1 + field at the centroid).
        Ground nets themselves pay no plane price (tfac_ground)."""
        nets = getattr(design, "ground_nets", None)
        if nets is None:
            nets = set(design.plane_layers.values()) | {n for n, s in design.nets.items() if s.plane}
        self.ground_nets = set(nets)
        self.tfac_ground = np.ones(self.T)
        field = getattr(design, "ground_field", None)
        if field is None or not self.T:
            return
        for li, (L, M) in enumerate(zip(self.layers, self.meshes)):
            if not len(M.tris):
                continue
            v = np.asarray(field(L, M.centroid[:, 0], M.centroid[:, 1]), float).reshape(-1)
            if v.shape[0] != len(M.tris):
                continue
            self.tfac[self.toff[li]:self.toff[li + 1]] = 1.0 + np.maximum(np.nan_to_num(v), 0.0)

    def _direction(self, design):
        """`design.ground_dir` {layer: (wx, wy)}, both >= 1: a step (dx, dy) on that layer costs hypot(wx dx, wy dy)
        instead of its length (a preferred direction per layer)."""
        self.tdx, self.tdy = np.ones(self.T), np.ones(self.T)
        for li, L in enumerate(self.layers):
            w = (getattr(design, "ground_dir", None) or {}).get(L)
            if w is not None:
                self.tdx[self.toff[li]:self.toff[li + 1]] = max(1.0, float(w[0]))
                self.tdy[self.toff[li]:self.toff[li + 1]] = max(1.0, float(w[1]))

    def _keep(self, design):
        """`design.ground_keep` [(layer, polygon)] or [(layer, polygon, nets)]: regions closed to bands. Without
        `nets` an area is closed to every net outside ground_nets (keep_mask, keep_sites); with `nets` (a collection
        of net names) it is closed to every net not in it, ground nets included (keep_areas: [(portal mask, site
        mask, allowed nets)]). Portals touching an area are closed, and so are via sites inside one on any layer."""
        self.keep_mask, self.keep_sites, self.keep_areas = None, None, []
        # via sites inside a no-pour rule area (keep-out of kind "pours", any layer): closed to pour nets' vias,
        # which would join no fill there (realise keeps them out too)
        nopour = [k[0] for k in getattr(design, "keepouts", None) or [] if len(k) == 3 and "pours" in k[2]]
        self.pour_nets = {n for n, _L, _g in getattr(design, "pours", None) or []}
        self.nopour_sites = (shapely.intersects_xy(shapely.union_all(nopour), self.vxy[:, 0], self.vxy[:, 1])
                             if nopour and len(self.vxy) else None)
        keep = getattr(design, "ground_keep", None)
        if not keep or not self.P:
            return

        def masks(polys_of):
            mask = np.zeros(self.P, bool)
            sites = np.zeros(len(self.vxy), bool)
            for li, (L, M) in enumerate(zip(self.layers, self.meshes)):
                polys = polys_of(L)
                if not polys or not M.n_portals:
                    continue
                area = shapely.union_all(polys)
                segs = shapely.linestrings(np.stack([M.pa, M.pb], axis=1))
                mask[self.off[li]:self.off[li + 1]] = shapely.intersects(segs, area)
                if len(self.vxy):
                    sites |= shapely.intersects_xy(area, self.vxy[:, 0], self.vxy[:, 1])
            return mask, sites

        plain = [k for k in keep if len(k) < 3 or k[2] is None]
        if plain:
            self.keep_mask, self.keep_sites = masks(lambda L: [k[1] for k in plain if k[0] == L])
        per = {}
        for k in keep:
            if len(k) >= 3 and k[2] is not None:
                per.setdefault(frozenset(k[2]), []).append(k)
        for nets, ks in sorted(per.items(), key=lambda x: sorted(x[0])):
            m, st = masks(lambda L, _ks=ks: [k[1] for k in _ks if k[0] == L])
            self.keep_areas.append((m, st, nets))

    def _groups(self, design):
        """Capacity groups. A portal with an end in open space (a cell-grid vertex) is only a piece of the
        wall-to-wall gap along its line: collinear portals joined at open vertices form one chain whose capacity is
        their summed length. Every other portal is its own group."""
        P = self.P
        geo = np.hypot(*(self.pb - self.pa).T) if P else np.zeros(0)
        ea, eb = [], []
        for li, M in enumerate(self.meshes):
            off = self.off[li]
            # portal ends at open vertices, grouped by vertex; collinear pairs at one vertex are joined
            js = np.concatenate([np.nonzero(M.owner_a == meshmod.OPEN)[0], np.nonzero(M.owner_b == meshmod.OPEN)[0]])
            vs = np.concatenate([M.pva[M.owner_a == meshmod.OPEN], M.pvb[M.owner_b == meshmod.OPEN]])
            if not len(js):
                continue
            o = np.argsort(vs, kind="stable")
            js, vs = js[o], vs[o]
            starts = np.nonzero(np.r_[True, vs[1:] != vs[:-1]])[0]
            stops = np.r_[starts[1:], len(vs)]
            d = M.pb - M.pa
            # Vertices of equal degree use the same unordered pairs. Batch
            # them without ever pairing portals from different vertices.
            degree = stops - starts
            for count in np.unique(degree[degree >= 2]):
                at = starts[degree == count, None]
                x, y = np.triu_indices(count, 1)
                a, b = js[at + x].ravel(), js[at + y].ravel()
                cr = np.abs(d[a, 0] * d[b, 1] - d[a, 1] * d[b, 0])
                ok = cr <= 1e-6 * (geo[off + a] * geo[off + b] + 1e-12)
                ea.append(off + a[ok])
                eb.append(off + b[ok])
        if P:
            from scipy.sparse import coo_matrix
            from scipy.sparse.csgraph import connected_components
            ea = np.concatenate(ea) if ea else np.zeros(0, np.int64)
            eb = np.concatenate(eb) if eb else np.zeros(0, np.int64)
            A = coo_matrix((np.ones(len(ea)), (ea, eb)), shape=(P, P))
            _n, lab = connected_components(A, directed=False)
            first = np.full(_n, P, np.int64)
            np.minimum.at(first, lab, np.arange(P))
            roots = first[lab]                      # each chain named by its lowest portal
        else:
            roots = np.zeros(0, np.int64)
        uniq, grp = np.unique(roots, return_inverse=True)
        self.grp = grp.astype(np.int64)
        self.G = len(uniq)
        size = np.bincount(self.grp, minlength=self.G)
        gsum = np.bincount(self.grp, weights=geo, minlength=self.G)
        if meshmod.MESH == "cells":
            # a chain of the cell grid's collinear portals spans one wall-to-wall gap: their summed length
            cap = gsum + 2 * meshmod.wall_margin(design) - design.min_clearance - DRAW_MARGIN
            cap = np.where(size == 1, 0.0, cap)
            single1 = size[self.grp] == 1
            cap[self.grp[single1]] = self.plen[single1]
        else:
            # a chain is one wall-to-wall chord: each member's length (mesh._open_chords) is that chord's already
            cap = np.zeros(self.G)
            np.maximum.at(cap, self.grp, self.plen)
        # a gap narrower than any band (a raw-wall portal between two pins) is closed: its own triangle and exits
        # exist, but no band passes it
        nets = list(design.nets.values())
        thinnest = min((min(n.width, n.neck) if n.neck and n.neck > 0 else n.width) + n.clearance for n in nets) \
            if nets else design.min_width + design.min_clearance
        self.closed = self.plen < max(CLOSED_GAP, thinnest + DRAW_MARGIN - 1e-9)
        if meshmod.wall_margin(design) > 0:
            self.closed[:] = False      # inflated walls: every portal already holds the thinnest band
        self.gcap = np.maximum(cap, CLOSED_GAP)
        single = size[self.grp] == 1
        self.ghard = np.zeros(self.G, bool)
        self.ghard[self.grp[single]] = self.hard[single]
        self.gshare = np.where(single, 1.0, geo / np.maximum(gsum[self.grp], 1e-12))
        self.gmembers = {int(gi): np.nonzero(self.grp == gi)[0] for gi in np.nonzero(size > 1)[0]}

    def _build_reach(self, design):
        """Per via site the portals (every layer) passing within its keep-out disc (largest via asked + margin),
        with the stretch of each the disc covers: CSR vr_ptr / vr_p / vr_cut."""
        V = len(self.vxy)
        rho = max((_via_dims(design, n)[0] for n in design.nets.values()), default=0.6) / 2 + meshmod.margin(design)
        if self.P and V:
            # A site within rho of a segment is within rho + half length
            # of its midpoint. Group similar radii so one long portal cannot
            # make the query near-quadratic. Still check exact distances.
            radii = rho + np.hypot(*(self.pb - self.pa).T) / 2
            split = V * self.P > 65536 and radii.max() > 2 * radii.mean()
            bucket = np.frexp(radii)[1] if split else np.zeros(self.P, int)
            site_ids, ports, cuts = [], [], []
            for key in np.unique(bucket):
                group = np.flatnonzero(bucket == key)
                tree = cKDTree(self.mid[group])
                radius = float(radii[group].max())
                # Count first on large groups. Sparse boards can process
                # many sites together without allocating dense pair arrays.
                ends = None
                if V * len(group) > 65536:
                    ends = np.cumsum(tree.query_ball_point(self.vxy, radius, return_length=True))
                stop = 0
                while stop < V:
                    start = stop
                    stop = min(V, start + 2048)
                    if ends is not None:
                        limit = (ends[start - 1] if start else 0) + 65536
                        stop = min(stop, max(start + 1, int(ends.searchsorted(limit, side="right"))))
                    sites = self.vxy[start:stop]
                    cand = tree.query_ball_point(sites, radius, return_sorted=False)
                    lens = np.fromiter(map(len, cand), np.int64, count=len(sites))
                    vs = np.repeat(np.arange(len(sites)), lens)
                    if not len(vs):
                        continue
                    ps = group[np.fromiter(chain.from_iterable(cand), np.int64, count=len(vs))]
                    d = _seg_dist(sites[vs], self.pa[ps], self.pb[ps])
                    ok = d < rho
                    site_ids.append(vs[ok] + start)
                    ports.append(ps[ok])
                    cuts.append(2.0 * np.sqrt(rho * rho - d[ok] ** 2))
            # Preserve deterministic order across buckets and query batches.
            if ports:
                vs, ps = np.concatenate(site_ids), np.concatenate(ports)
                order = np.lexsort((ps, vs))
                self.vr_ptr = np.r_[0, np.cumsum(np.bincount(vs, minlength=V))]
                self.vr_p = ps[order]
                self.vr_cut = np.concatenate(cuts)[order]
                return
        self.vr_ptr = np.zeros(V + 1, np.int64)
        self.vr_p = np.zeros(0, np.int64)
        self.vr_cut = np.zeros(0)

    def _sites(self, design, extra=None):
        """Via sites: triangle in-centres of every layer where a through via of the smallest asked size fits on
        every layer, after `extra` sites (the vias of the plan being continued, kept where they stand).
        `vroom`: via radius plus clearance that fits there. `vhost`: global triangle per layer. `site_of`: extra
        point -> site index."""
        pts = np.concatenate([M.incentre for M in self.meshes]) if self.meshes else np.zeros((0, 2))
        if len(pts):
            key = np.round(pts / 0.2).astype(np.int64)
            pts = pts[np.unique(key, axis=0, return_index=True)[1]]
            pts = pts[np.lexsort((pts[:, 1], pts[:, 0]))]
        ex = np.asarray(extra if extra is not None else [], float).reshape(-1, 2)
        if len(ex) and len(pts):
            dist, _ = cKDTree(ex).query(pts)
            pts = pts[dist > 0.05]
        need = min((_via_dims(design, n)[2] for n in design.nets.values()), default=0.45)

        def room_of(q):
            r = np.full(len(q), np.inf)
            for M in self.meshes:
                r = np.minimum(r, M.clearance(q)) if len(q) else r
            return r
        room = room_of(pts)
        keep = room >= need
        pts, room = pts[keep], room[keep]
        exroom = room_of(ex)
        n_ex = len(ex)
        pts, room = np.concatenate([ex, pts]), np.concatenate([exroom, room])
        host = (np.stack([M.locate_many(pts) for M in self.meshes], axis=1) if len(pts)
                else np.zeros((0, len(self.meshes)), np.int64))
        ok = (host >= 0).all(axis=1) if len(pts) else np.zeros(0, bool)
        idx = np.cumsum(ok) - 1
        self.site_of = {(float(ex[i, 0]), float(ex[i, 1])): int(idx[i])
                        for i in range(n_ex) if ok[i] and exroom[i] > 0}
        self.vxy, self.vroom = pts[ok].reshape(-1, 2), room[ok]
        self.vhost = (host[ok] + self.toff[:-1][None, :]).astype(np.int64).reshape(-1, len(self.meshes))
        self.vtree = cKDTree(self.vxy) if len(self.vxy) else None


# ---- numba kernels ---------------------------------------------------------------------------------------------

@njit(cache=True)
def _hpush(hk, hv, n, key, val):
    if n >= hk.shape[0]:
        k2 = np.empty(hk.shape[0] * 2)
        v2 = np.empty(hk.shape[0] * 2, np.int64)
        k2[:n] = hk[:n]
        v2[:n] = hv[:n]
        hk, hv = k2, v2
    i = n
    hk[i] = key
    hv[i] = val
    while i > 0:
        p = (i - 1) >> 1
        if hk[p] <= hk[i]:
            break
        hk[p], hk[i] = hk[i], hk[p]
        hv[p], hv[i] = hv[i], hv[p]
        i = p
    return hk, hv, n + 1


@njit(cache=True)
def _hpop(hk, hv, n):
    key, val = hk[0], hv[0]
    n -= 1
    hk[0], hv[0] = hk[n], hv[n]
    i = 0
    while True:
        l = 2 * i + 1
        if l >= n:
            break
        c = l
        if l + 1 < n and hk[l + 1] < hk[l]:
            c = l + 1
        if hk[i] <= hk[c]:
            break
        hk[c], hk[i] = hk[i], hk[c]
        hv[c], hv[i] = hv[i], hv[c]
        i = c
    return key, val, n


@njit(cache=True)
def _price(v, plen, load, hist, f, k):
    L = plen[v]
    over = load[v] + f - L
    fit = f - L
    pr = 1.0 + hist[v]
    if over > 0.0:
        pr *= 1.0 + k * over / L
    if fit > 0.0:
        pr *= 1.0 + KFIT * fit / L
    return pr


@njit(cache=True)
def _via_price(v, vr_ptr, vr_p, vr_cut, plen, load, hist, k, pn, grp):
    """Extra cost factor of a via at site v: the overuse it adds to the portals around it that bands use."""
    x = 0.0
    for z in range(vr_ptr[v], vr_ptr[v + 1]):
        if pn[vr_p[z]] == 0:
            continue
        p = grp[vr_p[z]]
        over = load[p] + vr_cut[z] - plen[p]
        if over > 0.0:
            x += (hist[p] + k * over) / plen[p]
    return x


@njit(cache=True)
def _frac_pt(pa, pb, p, fr):
    return pa[p, 0] + fr * (pb[p, 0] - pa[p, 0]), pa[p, 1] + fr * (pb[p, 1] - pa[p, 1])


@njit(cache=True)
def _end_xy(kind, ref, pa, pb, pband, pn, fixedpt):
    """Point of a stored chord end: kind < 0 a fixed point (pad wall, via site); else kind is the token of one
    pass of a band through portal `ref`, placed at its order position there."""
    if kind < 0:
        return fixedpt[ref, 0], fixedpt[ref, 1]
    n = pn[ref]
    m = 0
    for q in range(n):
        if pband[ref, q] == kind:
            m = q
            break
    return _frac_pt(pa, pb, ref, (2.0 * m + 2.0) / (2.0 * n + 2.0))


@njit(cache=True)
def _orient(ax, ay, bx, by, cx, cy):
    return (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)


@njit(cache=True)
def _proper(ax, ay, bx, by, cx, cy, dx, dy):
    """Segments ab and cd cross properly (touching or sharing an end does not count)."""
    e = 1e-12
    d1 = _orient(cx, cy, dx, dy, ax, ay)
    d2 = _orient(cx, cy, dx, dy, bx, by)
    d3 = _orient(ax, ay, bx, by, cx, cy)
    d4 = _orient(ax, ay, bx, by, dx, dy)
    return ((d1 > e and d2 < -e) or (d1 < -e and d2 > e)) and ((d3 > e and d4 < -e) or (d3 < -e and d4 > e))


@njit(cache=True)
def _ncross(t, ax, ay, bx, by, net, chords, cn, cxy, tvnet):
    """Conflicts of a chord ab of `net` in triangle t: chords of other nets it crosses, plus one when t holds
    another net's via (a via triangle belongs to its net alone: its chords end at an interior point whose side
    cannot be kept stable as the portal orders grow)."""
    c = 0
    if tvnet[t] == -2 or (tvnet[t] >= 0 and tvnet[t] != net):
        c += 1
    for r in range(cn[t]):
        if chords[t, r, 1] == net:
            continue
        if _proper(ax, ay, bx, by, cxy[t, r, 0], cxy[t, r, 1], cxy[t, r, 2], cxy[t, r, 3]):
            c += 1
    return c


@njit(cache=True)
def _ncross_gaps(t, ax, ay, q, nq, net, chords, cn, cxy, tvnet, pa, pb, out):
    """_ncross for the chords from (ax, ay) to every gap j = 0..nq of portal q at once (out[j]): the four
    orientations of the proper-crossing test are linear along the portal, so each chord is set up once and each
    gap costs a few multiply-adds."""
    base = 0
    if tvnet[t] == -2 or (tvnet[t] >= 0 and tvnet[t] != net):
        base = 1
    for j in range(nq + 1):
        out[j] = base
    e = 1e-12
    qax, qay, qbx, qby = pa[q, 0], pa[q, 1], pb[q, 0], pb[q, 1]
    for r in range(cn[t]):
        if chords[t, r, 1] == net:
            continue
        cx, cy, dx, dy = cxy[t, r, 0], cxy[t, r, 1], cxy[t, r, 2], cxy[t, r, 3]
        d1 = _orient(cx, cy, dx, dy, ax, ay)
        if -e <= d1 <= e:
            continue
        o2a = _orient(cx, cy, dx, dy, qax, qay)
        o2b = _orient(cx, cy, dx, dy, qbx, qby)
        o3a = _orient(ax, ay, qax, qay, cx, cy)
        o3b = _orient(ax, ay, qbx, qby, cx, cy)
        o4a = _orient(ax, ay, qax, qay, dx, dy)
        o4b = _orient(ax, ay, qbx, qby, dx, dy)
        for j in range(nq + 1):
            f = (2.0 * j + 1.0) / (2.0 * nq + 2.0)
            d2 = o2a + f * (o2b - o2a)
            if not ((d1 > e and d2 < -e) or (d1 < -e and d2 > e)):
                continue
            d3 = o3a + f * (o3b - o3a)
            d4 = o4a + f * (o4b - o4a)
            if (d3 > e and d4 < -e) or (d3 < -e and d4 > e):
                out[j] += 1


@njit(cache=True)
def _refresh(ts, chords, cn, cxy, pa, pb, pband, pn, fixedpt):
    """Recompute the end points of the chords in triangles ts (after the portal orders there changed): the search
    reads them per step, the order lookup would be too slow there."""
    for z in range(ts.shape[0]):
        t = ts[z]
        for r in range(cn[t]):
            x, y = _end_xy(chords[t, r, 2], chords[t, r, 3], pa, pb, pband, pn, fixedpt)
            cxy[t, r, 0] = x
            cxy[t, r, 1] = y
            x, y = _end_xy(chords[t, r, 4], chords[t, r, 5], pa, pb, pband, pn, fixedpt)
            cxy[t, r, 2] = x
            cxy[t, r, 3] = y


@njit(cache=True)
def _via_conflict(v, net, vhost, chords, cn, tvnet):
    """A via of `net` at site v conflicts with each host triangle (one per layer) that holds another net's chord
    or via."""
    c = 0
    for li in range(vhost.shape[1]):
        t = vhost[v, li]
        if tvnet[t] == -2 or (tvnet[t] >= 0 and tvnet[t] != net):
            c += 1
            continue
        for r in range(cn[t]):
            if chords[t, r, 1] != net:
                c += 1
                break
    return c


@njit(cache=True)
def _astar(pa, pb, grp, plen, hard, ptri, tport, tfac, tdx, tdy, vxy, vroom, vhost, tv_ptr, tv_idx, vr_ptr, vr_p,
           vr_cut, load, hist, vblock, vpadnet, pband, pn, chords, cn, cxy, fixedpt, tvnet,
           fport, k, pen, net, need, ax, ay, bx, by, st_tri, st_wall, gmap, g_wall, stub, hscale, via_cost, maxpop,
           guide, row_room=0.0):
    """Planar-aware A* from pad a to pad b (or, `stub`, to any via site). Node ids: 2 * state + side for a
    (portal, gap) state entered into triangle ptri[portal, side]; 2 * S + v for via site v.
    Returns best cost, last node (-1 none, -2 direct), aux (start index for direct, goal layer for a via end),
    crossings on the best path, parent, state portal and gap arrays."""
    P = pa.shape[0]
    V = vxy.shape[0]
    nL = vhost.shape[1]
    soff = np.empty(P + 1, np.int64)
    soff[0] = 0
    for p in range(P):
        soff[p + 1] = soff[p] + pn[p] + 1
    S = soff[P]
    mx = 1
    for p in range(P):
        if pn[p] + 1 > mx:
            mx = pn[p] + 1
    ncg = np.zeros(mx, np.int64)
    sp = np.empty(S, np.int64)
    si = np.empty(S, np.int64)
    for p in range(P):
        for i in range(pn[p] + 1):
            sp[soff[p] + i] = p
            si[soff[p] + i] = i
    N = 2 * S + V
    g = np.full(N, 1e300)
    parent = np.full(N, -1, np.int64)
    cx = np.zeros(N, np.int64)
    closed = np.zeros(N, np.bool_)
    hk = np.empty(1024)
    hv = np.empty(1024, np.int64)
    n = 0
    best = 1e300
    last = -1
    aux = -1
    bestcx = 0
    ts = 0
    for kk in range(st_tri.shape[0]):
        t = st_tri[kk]
        wx, wy = st_wall[kk, 0], st_wall[kk, 1]
        fac = tfac[t]
        for e in range(3):
            q = tport[t, e]
            if q < 0 or guide[q] < 0.0:
                continue
            s2 = 1 if ptri[q, 0] == t else 0
            gq = grp[q]
            pr = _price(gq, plen, load, hist, fport[q], k)
            hq = pen if hard[gq] and load[gq] + fport[q] > plen[gq] else 0.0
            nq = pn[q]
            _ncross_gaps(t, wx, wy, q, nq, net, chords, cn, cxy, tvnet, pa, pb, ncg)
            for j in range(nq + 1):
                yx, yy = _frac_pt(pa, pb, q, (2.0 * j + 1.0) / (2.0 * nq + 2.0))
                nc = ncg[j]
                c = math.hypot((ax - yx) * tdx[t], (ay - yy) * tdy[t]) * fac * pr * guide[q] + pen * nc + hq
                node = 2 * (soff[q] + j) + s2
                if c < g[node]:
                    g[node] = c
                    parent[node] = -10 - kk
                    cx[node] = nc
                    hk, hv, n = _hpush(hk, hv, n, c + hscale * math.hypot(yx - bx, yy - by), node)
        for z in range(tv_ptr[t], tv_ptr[t + 1]):
            v = tv_idx[z]
            if vroom[v] < need or vblock[v] > 0 or (vpadnet[v] != -1 and vpadnet[v] != net):
                continue
            nc = _ncross(t, wx, wy, vxy[v, 0], vxy[v, 1], net, chords, cn, cxy, tvnet)
            nc += _via_conflict(v, net, vhost, chords, cn, tvnet)
            c = (math.hypot((ax - vxy[v, 0]) * tdx[t], (ay - vxy[v, 1]) * tdy[t]) * fac + pen * nc
                 + via_cost * (1.0 + (vroom[v] < row_room) + _via_price(v, vr_ptr, vr_p, vr_cut, plen, load, hist, k, pn, grp)))
            node = 2 * S + v
            if c < g[node]:
                g[node] = c
                parent[node] = -10 - kk
                cx[node] = nc
                hk, hv, n = _hpush(hk, hv, n, c + hscale * math.hypot(vxy[v, 0] - bx, vxy[v, 1] - by), node)
        if not stub and gmap[t] >= 0:
            gi = gmap[t]
            nc = _ncross(t, wx, wy, g_wall[gi, 0], g_wall[gi, 1], net, chords, cn, cxy, tvnet)
            c = math.hypot((ax - bx) * tdx[t], (ay - by) * tdy[t]) * fac + pen * nc
            if c < best:
                best, last, aux, bestcx = c, -2, kk, nc
    pops = 0
    while n > 0:
        key, u, n = _hpop(hk, hv, n)
        if key >= best:
            break
        if closed[u]:
            continue
        closed[u] = True
        pops += 1
        if pops > maxpop and last != -1:
            break           # work cap: keep the best route found so far
        if pops > 4 * maxpop:
            break
        if u < 2 * S:
            st = u >> 1
            p = sp[st]
            X0, X1 = _frac_pt(pa, pb, p, (2.0 * si[st] + 1.0) / (2.0 * pn[p] + 2.0))
            ts = ptri[p, u & 1]
        else:
            v = u - 2 * S
            X0, X1 = vxy[v, 0], vxy[v, 1]
            if stub:
                if g[u] < best:
                    best, last, aux, bestcx = g[u], u, -1, cx[u]
                continue
        # triangles this node can step into: one for a portal state, the host on every layer for a via
        for li in range(nL if u >= 2 * S else 1):
            if u >= 2 * S:
                t = vhost[u - 2 * S, li]
            else:
                t = ts
            fac = tfac[t]
            if not stub and gmap[t] >= 0:
                gi = gmap[t]
                nc = _ncross(t, X0, X1, g_wall[gi, 0], g_wall[gi, 1], net, chords, cn, cxy, tvnet)
                c = g[u] + math.hypot((X0 - bx) * tdx[t], (X1 - by) * tdy[t]) * fac + pen * nc
                if c < best:
                    best, last, bestcx = c, u, cx[u] + nc
                    aux = li if u >= 2 * S else -1
            for e in range(3):
                q = tport[t, e]
                if q < 0 or guide[q] < 0.0 or (u < 2 * S and q == sp[u >> 1]):
                    continue
                s2 = 1 if ptri[q, 0] == t else 0
                gq = grp[q]
                pr = _price(gq, plen, load, hist, fport[q], k)
                hq = pen if hard[gq] and load[gq] + fport[q] > plen[gq] else 0.0
                nq = pn[q]
                _ncross_gaps(t, X0, X1, q, nq, net, chords, cn, cxy, tvnet, pa, pb, ncg)
                for j in range(nq + 1):
                    node = 2 * (soff[q] + j) + s2
                    if closed[node]:
                        continue
                    yx, yy = _frac_pt(pa, pb, q, (2.0 * j + 1.0) / (2.0 * nq + 2.0))
                    nc = ncg[j]
                    c = g[u] + math.hypot((X0 - yx) * tdx[t], (X1 - yy) * tdy[t]) * fac * pr * guide[q] + pen * nc + hq
                    if c < g[node]:
                        g[node] = c
                        parent[node] = u
                        cx[node] = cx[u] + nc
                        hk, hv, n = _hpush(hk, hv, n, c + hscale * math.hypot(yx - bx, yy - by), node)
            if u < 2 * S:
                for z in range(tv_ptr[t], tv_ptr[t + 1]):
                    v = tv_idx[z]
                    node = 2 * S + v
                    if closed[node] or vroom[v] < need or vblock[v] > 0 or (vpadnet[v] != -1 and vpadnet[v] != net):
                        continue
                    nc = _ncross(t, X0, X1, vxy[v, 0], vxy[v, 1], net, chords, cn, cxy, tvnet)
                    nc += _via_conflict(v, net, vhost, chords, cn, tvnet)
                    c = (g[u] + math.hypot((X0 - vxy[v, 0]) * tdx[t], (X1 - vxy[v, 1]) * tdy[t]) * fac + pen * nc
                         + via_cost * (1.0 + (vroom[v] < row_room) + _via_price(v, vr_ptr, vr_p, vr_cut, plen, load, hist, k, pn, grp)))
                    if c < g[node]:
                        g[node] = c
                        parent[node] = u
                        cx[node] = cx[u] + nc
                        hk, hv, n = _hpush(hk, hv, n, c + hscale * math.hypot(vxy[v, 0] - bx, vxy[v, 1] - by),
                                           node)
    return best, last, aux, bestcx, parent, sp, si, pops


@njit(cache=True)
def _band_crossings(chords, cn, cxy, tvnet, tvband, out, with_vias):
    """Count each conflict (two chords of different nets crossing, or a chord in another net's via triangle) on
    both bands of the pair (both are re-routed: the one placed first is often the one that should yield)."""
    for t in range(cn.shape[0]):
        m = cn[t]
        for r in range(m):
            b1 = chords[t, r, 0]
            if with_vias and (tvnet[t] == -2 or (tvnet[t] >= 0 and tvnet[t] != chords[t, r, 1])):
                out[b1] += 1
                if tvband[t] >= 0:
                    out[tvband[t]] += 1
            for s in range(r + 1, m):
                if chords[t, s, 1] == chords[t, r, 1]:
                    continue
                b2 = chords[t, s, 0]
                if _proper(cxy[t, r, 0], cxy[t, r, 1], cxy[t, r, 2], cxy[t, r, 3],
                           cxy[t, s, 0], cxy[t, s, 1], cxy[t, s, 2], cxy[t, s, 3]):
                    out[b1] += 1
                    out[b2] += 1


@njit(cache=True)
def _cross_rows(chords, cn, cxy):
    """(triangle, band, band) rows for every two chords of different nets that cross, as an (n, 3) array."""
    cap = 0
    for t in range(cn.shape[0]):
        cap += cn[t] * (cn[t] - 1) // 2
    out = np.empty((cap, 3), np.int64)
    n = 0
    for t in range(cn.shape[0]):
        m = cn[t]
        for r in range(m):
            for s in range(r + 1, m):
                if chords[t, s, 1] == chords[t, r, 1]:
                    continue
                if _proper(cxy[t, r, 0], cxy[t, r, 1], cxy[t, r, 2], cxy[t, r, 3],
                           cxy[t, s, 0], cxy[t, s, 1], cxy[t, s, 2], cxy[t, s, 3]):
                    out[n, 0] = t
                    out[n, 1] = chords[t, r, 0]
                    out[n, 2] = chords[t, s, 0]
                    n += 1
    return out[:n]


def _cross_list(chords, cn, cxy):
    return [tuple(r) for r in _cross_rows(chords, cn, cxy).tolist()]


# ---- connections -----------------------------------------------------------------------------------------------

def _bonded_groups(design, pins):
    """Pins of one net grouped where the footprint itself joins them: the same pad number repeated on one part,
    copper that overlaps on a shared layer, or a body's own copper of the net (a module's tracks and vias, a
    part-attached ground via and its straps) touching both. Each group needs no band inside it. Above BOND_TREE pins
    the overlap pairs come from a spatial tree (the same groups, found faster; their order may differ)."""
    n = len(pins)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    shapes, lays = [], []
    for bi, pi in pins:
        b = design.bodies[bi]
        p = b.pads[pi]
        shapes.append(b.place(p.shape))
        lays.append(set(design.pad_layers(b, p)))
    if n <= BOND_TREE:
        for i in range(n):
            for j in range(i + 1, n):
                (bi, pi), (bj, pj) = pins[i], pins[j]
                pa_, pb_ = design.bodies[bi].pads[pi], design.bodies[bj].pads[pj]
                same_pad = bi == bj and pa_.ref == pb_.ref and pa_.number and pa_.number == pb_.number
                if same_pad or (lays[i] & lays[j] and shapes[i].intersects(shapes[j])):
                    parent[find(i)] = find(j)
    else:
        first = {}
        for i, (bi, pi) in enumerate(pins):
            p = design.bodies[bi].pads[pi]
            if p.number:
                k = (bi, p.ref, p.number)
                if k in first:
                    parent[find(i)] = find(first[k])
                else:
                    first[k] = i
        qa, qb = shapely.STRtree(shapes).query(shapes, predicate="intersects")
        for i, j in zip(qa.tolist(), qb.tolist()):
            if i < j and lays[i] & lays[j]:
                parent[find(i)] = find(j)
    for i, j in _module_bonds(design, pins):
        parent[find(i)] = find(j)
    groups = {}
    for i in range(n):
        groups.setdefault(find(i), []).append(pins[i])
    return [groups[k] for k in sorted(groups)]


def _module_bonds(design, pins):
    """Pairs (i, j) of `pins` (one net) that one body's own copper of the net already joins (module tracks and
    vias, part-attached ground vias and straps): pads and copper touching on a shared layer."""
    out = []
    by_body = {}
    for k, (bi, pi) in enumerate(pins):
        if design.bodies[bi].copper:
            by_body.setdefault(bi, []).append(k)
    for bi, ks in by_body.items():
        if len(ks) < 2:
            continue
        b = design.bodies[bi]
        net = b.pads[pins[ks[0]][1]].net
        items = [(b.pads[pins[k][1]].shape, set(b.pads[pins[k][1]].layers)) for k in ks]
        items += [(c.shape, set(c.layers)) for c in b.copper if c.net == net]
        if len(items) == len(ks):
            continue
        parent = list(range(len(items)))

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i
        for i in range(len(items)):
            for j in range(i + 1, len(items)):
                li, lj = items[i][1], items[j][1]
                if ("*" in li or "*" in lj or li & lj) and items[i][0].intersects(items[j][0]):
                    parent[find(i)] = find(j)
        for x in range(len(ks)):
            for y in range(x + 1, len(ks)):
                if find(x) == find(y):
                    out.append((ks[x], ks[y]))
    return out


def _metal(design, bi, pi):
    """Indices of body bi's own copper pieces of pad pi's net joined to the pad (directly or through each other) on
    a shared layer: one piece of metal with it."""
    b = design.bodies[bi]
    pad = b.pads[pi]
    cu = [(k, c) for k, c in enumerate(b.copper) if pad.net and c.net == pad.net]
    out, front = set(), [(pad.shape, set(pad.layers))]
    while front:
        shp, lays = front.pop()
        for k, c in cu:
            if k in out:
                continue
            cl = set(c.layers)
            if ("*" in lays or "*" in cl or lays & cl) and shp.intersects(c.shape):
                out.add(k)
                front.append((c.shape, cl))
    return sorted(out)


@njit(cache=True)
def _prim_order(D):
    """The joins [(a, b)] of the Prim below on a distance matrix: the same scan order and the same 1e-12 tie rule,
    so the tree is the same edge for edge."""
    G = D.shape[0]
    inside = np.zeros(G, np.int64)
    rest = np.arange(1, G)
    n_in, n_rest = 1, G - 1
    out = []
    while n_rest > 0:
        found, bv, ba, bk = False, 0.0, 0, 0
        for x in range(n_in):
            a = inside[x]
            for y in range(n_rest):
                v = D[a, rest[y]]
                if not found or v < bv - 1e-12:
                    found, bv, ba, bk = True, v, a, y
        b = rest[bk]
        out.append((ba, b))
        inside[n_in] = b
        n_in += 1
        for y in range(bk, n_rest - 1):
            rest[y] = rest[y + 1]
        n_rest -= 1
    return out


def _tree(design, name, groups, out):
    """Prim over pin groups (closest pads join two groups); appends (net, a, b) to out. Above TREE_CACHE groups the
    closest pair of every two groups is computed once (same tree, found faster)."""
    if len(groups) < 2:
        return
    pts = [np.array([design.pad_point(*p) for p in gr]) for gr in groups]
    inside, rest = [0], list(range(1, len(groups)))
    if len(groups) > TREE_CACHE:
        G = len(groups)
        D = np.full((G, G), np.inf)
        IJ = {}
        for a in range(G):
            for b in range(a + 1, G):
                d = np.linalg.norm(pts[a][:, None, :] - pts[b][None, :, :], axis=2)
                i, j = np.unravel_index(np.argmin(d), d.shape)
                D[a, b] = D[b, a] = d[i, j]
                jj, ii = np.unravel_index(np.argmin(d.T), d.T.shape)    # the pair a scan from b would pick
                IJ[(a, b)], IJ[(b, a)] = (i, j), (jj, ii)
        for a, b in _prim_order(D):
            i, j = IJ[(int(a), int(b))]
            out.append((name, groups[a][i], groups[b][j]))
        return
    while rest:
        best = None
        for a in inside:
            for b in rest:
                d = np.linalg.norm(pts[a][:, None, :] - pts[b][None, :, :], axis=2)
                i, j = np.unravel_index(np.argmin(d), d.shape)
                if best is None or d[i, j] < best[0] - 1e-12:
                    best = (d[i, j], a, b, i, j)
        _, a, b, i, j = best
        out.append((name, groups[a][i], groups[b][j]))
        inside.append(b)
        rest.remove(b)


def _module_pins(design, name, pins):
    """Pins a net needs on module bodies that carry its copper but none of its pins (their pads dropped because the
    module's copper joins them): one pad of the body on that net per body, a port pad first, else a real pad its
    copper joins (the band may then end anywhere on that copper, _Planner.ends). Only when the net has pins
    elsewhere."""
    if not pins:
        return []
    have = {bi for bi, _pi in pins}
    out = []
    for bi, b in enumerate(design.bodies):
        if bi in have or not any(c.net == name for c in b.copper):
            continue
        cand = [pi for pi, p in enumerate(b.pads) if p.net == name and p.port]
        cand += [pi for pi, p in enumerate(b.pads) if p.net == name and not p.port and _metal(design, bi, pi)]
        if cand:
            out.append((bi, cand[0]))
    return out


def _near_pour(design, net, layers, shape):
    """True when the pour of `net` on one of `layers` comes within STUB_REACH of the pad: a stub there is short;
    farther away the pad joins the net by a band like an ordinary pin."""
    area = _pour_union(design, net, layers) if layers else None
    return area is not None and shape.distance(area) <= STUB_REACH


def _plan_nets(design):
    """What every net needs: ([(net, a, b)] connections, [(net, pad, pour layers or None)] stubs, pour-served
    pad count, {net: signature}). Two plans may share a net's bands only when its signature (which pads are
    bonded, served, stubbed, loose) is the same.

    Ordinary nets: a spanning tree over their pads (pads of one part too: a part does not join them), pads the
    footprint bonds counted as one. Plane nets (NetSpec.plane):
      - with pour areas known (design.pours): a pad over its net's pour on one of its layers is served; a
        surface-mount pad within STUB_REACH of its net's pour on another layer gets a stub (pad -> via landing in
        the pour); the rest join by a spanning tree in which all served and stubbed pads count as one group;
      - with only pour layers known (design.plane_layers, the pour taken as covering the board): pads on a pour
        layer and through-hole pads are served, the others get a stub to any via;
      - with no pour: planned as an ordinary net.
    Ground hooks (haslam.elastic.grounds): `ground_served(body, pad)` overrides how a plane net's pad joins
    ('served', 'skip': through its group only, [stub layers]); `ground_tree(name, groups, out)` replaces a net's
    spanning tree; `ground_conns(name)` adds connections (local ground groups) and their signature."""
    conns, stubs, served, sig = [], [], 0, {}
    pours_known = bool(getattr(design, "pours", None))
    how_of = getattr(design, "ground_served", None)
    tree_of = getattr(design, "ground_tree", None)
    extra_of = getattr(design, "ground_conns", None)
    for name in sorted(design.nets):
        net = design.nets[name]
        pins = list(net.pins) + ([] if net.plane else _module_pins(design, name, net.pins))
        n_stubs = len(stubs)
        pour_layers = [L for L, n in design.plane_layers.items() if n == name]
        if pours_known and net.plane:
            pour_layers = sorted({L for n, L, _g in design.pours if n == name})
        extra, esig = extra_of(name) if extra_of is not None else ([], ())
        if not net.plane or not pour_layers:
            groups = _bonded_groups(design, pins)
            if len(pins) >= 2 and not (tree_of is not None and tree_of(name, groups, conns)):
                _tree(design, name, groups, conns)
            _add_conns(conns, extra)
            sig[name] = ("net", tuple(sorted(tuple(sorted(gr)) for gr in groups))) + ((esig,) if esig else ())
            continue
        anchor, loose = [], []
        for bi, pi in pins:
            b = design.bodies[bi]
            p = b.pads[pi]
            lays = design.pad_layers(b, p)
            how = how_of(bi, pi) if how_of is not None else None
            if how == "skip":
                continue
            if how == "served":
                served += 1
                anchor.append((bi, pi))
                continue
            if isinstance(how, (list, tuple)) and pours_known and not p.through:
                stubs.append((name, (bi, pi), list(how)))
                anchor.append((bi, pi))
                continue
            if not pours_known:
                if p.through or any(L in lays for L in pour_layers):
                    served += 1
                else:
                    stubs.append((name, (bi, pi), None))
                continue
            shape = b.place(p.shape)
            on = [L for L in lays if L in pour_layers]
            area = _pour_union(design, name, on) if on else None
            if area is not None and shape.intersects(area):
                served += 1
                anchor.append((bi, pi))
            elif not p.through and _near_pour(design, name, [L for L in pour_layers if L not in lays], shape):
                stubs.append((name, (bi, pi), [L for L in pour_layers if L not in lays]))
                anchor.append((bi, pi))
            else:
                loose.append((bi, pi))
        loose_groups = _bonded_groups(design, loose) if loose else []
        if loose:
            groups = ([anchor] if anchor else []) + loose_groups
            _tree(design, name, groups, conns)
        _add_conns(conns, extra)
        sig[name] = ("plane", tuple(sorted(anchor)), tuple(sorted(x[1] for x in stubs[n_stubs:])),
                     tuple(sorted(tuple(sorted(gr)) for gr in loose_groups))) + ((esig,) if esig else ())
    return conns, stubs, served, sig


def _add_conns(conns, extra):
    """Append the connections of `extra` that `conns` does not already make (either direction)."""
    if not extra:
        return
    have = {(c[0], frozenset((tuple(c[1]), tuple(c[2])))) for c in conns}
    for c in extra:
        k = (c[0], frozenset((tuple(c[1]), tuple(c[2]))))
        if k not in have and tuple(c[1]) != tuple(c[2]):
            have.add(k)
            conns.append(c)


def _tension(design, band):
    """A band's worth (price.py): one mm of its copper in mm of a plain band; orders the bands after rank and width."""
    return price.of(design).worth(band)


def _before(a, b):
    """Order of two carried passes in one portal: passes that crossed the same old portal keep their old order
    (a move must not swap them by a hair); others go by position along the new portal."""
    if a[2] is not None and a[2] == b[2]:
        return a[1] < b[1]
    return (a[0], a[1]) < (b[0], b[1])


# ---- anchors: points that ride with the bodies ----------------------------------------------------------------

def _anchor(design, owner, xy):
    """A board point tied to body `owner` (its local frame) or, for walls that do not move, to the board."""
    x, y = float(xy[0]), float(xy[1])
    if owner is None or owner < 0 or owner >= len(design.bodies):
        return ("a", x, y)
    b = design.bodies[owner]
    t = math.radians(b.theta)
    c, s = math.cos(t), math.sin(t)
    qx, qy = x - b.x, y - b.y
    lx, ly = c * qx - s * qy, s * qx + c * qy       # inverse of Body.to_board's rotation
    if b.side == "B":
        ly = -ly
    return ("b", int(owner), lx, ly)


def _from_anchor(design, a):
    if a[0] == "a":
        return (a[1], a[2])
    (x, y), = design.bodies[a[1]].to_board([(a[2], a[3])])
    return (float(x), float(y))


def _gate_points(design, gates):
    """_gate_point for every gate of a leg at once (anchors on one body transformed together): [(x, y)]."""
    if not gates:
        return []
    anchors = [a for ga, gb, _t, _m in gates for a in (ga, gb)]
    xy = np.empty((len(anchors), 2))
    by = {}
    for k, a in enumerate(anchors):
        if a[0] == "a":
            xy[k] = (a[1], a[2])
        else:
            by.setdefault(a[1], []).append(k)
    for bi, ks in by.items():
        xy[ks] = design.bodies[bi].to_board([(anchors[k][2], anchors[k][3]) for k in ks])
    t = np.array([g[2] for g in gates], float)[:, None]
    q = xy[0::2] + t * (xy[1::2] - xy[0::2])
    return [(float(x), float(y)) for x, y in q]


def _gate_point(design, ga, gb, t):
    pa_, pb_ = np.asarray(_from_anchor(design, ga)), np.asarray(_from_anchor(design, gb))
    q = pa_ + t * (pb_ - pa_)
    return (float(q[0]), float(q[1]))


# ---- planner ---------------------------------------------------------------------------------------------------

class _Planner:
    def __init__(self, design, bands, extra_sites=None):
        self.d = design
        self.meshes = {L: meshmod.build(design, L) for L in design.layers}
        budget.charge("el_mesh_tri", sum(len(M.tris) for M in self.meshes.values()))
        g = self.g = _Graph(design, self.meshes, extra_sites)
        self.bands = bands
        self.load = np.zeros(g.G)          # per capacity group (a portal, or a chain of open portals)
        self.hist = np.zeros(g.G)
        self.vblock = np.zeros(len(g.vxy), np.int64)
        self.w0, self.c0 = design.min_width, design.min_clearance
        self.m = meshmod.wall_margin(design)     # how far the mesh's walls stand off the copper
        self.pband = np.full((g.P, 8), -1, np.int64)      # band order per portal, from end a to end b
        self.pn = np.zeros(g.P, np.int64)
        self.chords = np.zeros((g.T, 8, 6), np.int64)    # per triangle: band, net, kind a, ref a, kind b, ref b
        self.cxy = np.zeros((g.T, 8, 4))                 # their end points at the current orders
        self.cn = np.zeros(g.T, np.int64)
        self.tvnet = np.full(g.T, -1, np.int64)          # net of the via(s) in each triangle, -1 none, -2 mixed
        self.tvband = np.full(g.T, -1, np.int64)
        self._tvias = {}                                 # triangle -> [(band, net)] of the vias it holds
        V = len(g.vxy)
        self.fixed = np.zeros((V + 64, 2))               # chord end points: via sites, then pad wall points
        self.fixed[:V] = g.vxy
        self.nfixed = V
        self._wall_ids = {}
        net_ids = {n: i for i, n in enumerate(sorted(design.nets))}
        self.band_net = np.array([net_ids[b.net] for b in bands], np.int64)
        self.band_w = np.array([b.width for b in bands], float)
        self.band_c = np.array([design.nets[b.net].clearance for b in bands], float)
        self._ends = {}
        self._tokkey = {}
        self._lanes = {}                   # portal -> (its order, the lanes of that order) (_lane)
        self._tokpass = {}                 # token -> (legs, leg index, crossing index) of the pass it stands for
        self._side_geo = None              # per portal and side: (opposite corner, pa is on the left) (_order)
        self._div_open = False
        self.guide_of = {}
        self.why = {}                      # warm start: why carried bands could not be kept (counts)
        self.searched = {}                 # warm start: band -> (why it was searched again, its conflicts and overflow then)
        self._pcache = {}
        self._feet = {}
        self.stub_goal = {}
        self.vpadnet = self._site_pad_nets(design, net_ids)
        self._raw = [None] * len(bands)     # per band: (legs, via ids, crossings [(p, gap, side)], chord tris)
        self.cross = np.zeros(len(bands), np.int64)
        self.unrouted_why = {}             # band -> why it has no route (_why_unrouted)
        self._reserved = self._reserve_exits() if RESERVE_EXITS else {}
        self._res_net = np.full(g.T, -1, np.int64)
        for t, n in self._reserved.items():
            self._res_net[t] = n
        for t in self._reserved:
            self._tv_update(t)

    def _site_pad_nets(self, design, net_ids):
        """Per via site: the net of the pads whose exit triangles it sits in (-1 none, -2 several). A via there
        would trap those pads (its triangles belong to its net alone), so only their own net may use it."""
        g = self.g
        tnet = {}
        for bi, b in enumerate(design.bodies):
            if getattr(b, "ghost", False):
                continue        # a ground lattice's strips (grounds/grid.py) are not pads a via could trap
            for pi, p in enumerate(b.pads):
                if not p.net or p.net not in net_ids:
                    continue
                nid = net_ids[p.net]
                for t, _seg, _w in self.ends((bi, pi)):
                    old = tnet.get(t, nid)
                    tnet[t] = nid if old == nid else -2
        out = np.full(len(g.vxy), -1, np.int64)
        for v in range(len(g.vxy)):
            for t in g.vhost[v]:
                n = tnet.get(int(t))
                if n is None:
                    continue
                out[v] = n if out[v] in (-1, n) else -2
        return out

    # pad ends: per layer the start triangles (global ids) with their wall segment
    def ends(self, bp):
        """Where a band of pad bp may leave it: [(global triangle, wall segment, wall id)] on the pad's layers. A
        real pad joined by its body's own copper of its net (a module's pour or tracks, on a layer the pad is on)
        may also be left from anywhere on that copper's wall: the pad is one piece of metal with it (a pad walled
        in by its own net's pour is reached through the pour). A port pad is left from itself only."""
        if bp not in self._ends:
            b = self.d.bodies[bp[0]]
            pad = b.pads[bp[1]]
            metal = [] if pad.port else _metal(self.d, bp[0], bp[1])
            out = []
            for L in self.d.pad_layers(b, pad):
                if L not in self.meshes:
                    continue
                li = self.g.layers.index(L)
                keys = [bp[1]] + [-(k + 1) for k in metal if L in self.d.pad_layers(b, b.copper[k])]
                for key in keys:
                    for t, seg in self.meshes[L].entries(bp[0], key):
                        out.append((int(t + self.g.toff[li]), seg, self._wall_id(seg)))
            self._ends[bp] = sorted(set(out), key=lambda e: (e[0], e[1]))
        return self._ends[bp]

    def _wall_id(self, seg):
        key = seg                     # mesh vertex coordinates: exact within one plan
        if key not in self._wall_ids:
            if self.nfixed >= len(self.fixed):
                self.fixed = np.concatenate([self.fixed, np.zeros((len(self.fixed), 2))])
            self.fixed[self.nfixed] = ((seg[0][0] + seg[1][0]) / 2, (seg[0][1] + seg[1][1]) / 2)
            self._wall_ids[key] = self.nfixed
            self.nfixed += 1
        return self._wall_ids[key]

    def route(self, bi, k, pen, maxpop=None, sleeve=None, only_vias=None):
        """Route band bi at present-congestion factor k and crossing price pen: sets legs, vias, routed and the
        planner's raw record (path and length: finish).

        With `sleeve` (portal ids) the search may cross only those portals and use only the via sites in
        `only_vias`: a band re-pulled along its old route. Then a failure returns False and leaves the band
        uncommitted (no fallback); otherwise the return value is True."""
        d, g = self.d, self.g
        band = self.bands[bi]
        net = d.nets[band.net]
        vsize, vdrill, need, _pitch = _via_dims(d, net)
        pr = price.of(d)
        ten = pr.worth(band)          # one mm of this band in mm of a plain band (price.py): its congestion is k / w
        vpadnet = self.vpadnet
        if band.a == band.b and bi in self.stub_goal:
            # a stub must land its via in the pour: every other site is closed to it
            vpadnet = np.where(self.stub_goal[bi], self.vpadnet, -2)
        if only_vias is not None:
            keep = np.zeros(len(vpadnet), bool)
            keep[np.asarray(only_vias, np.int64)] = True
            vpadnet = np.where(keep, vpadnet, -2)
        if sleeve is not None:
            guide = np.full(g.P, -1.0)
            guide[np.asarray(sleeve, np.int64)] = 1.0
        else:
            guide = self._guide(bi)
        guide[g.closed] = -1.0
        if self._reserved:
            # pin exits are hard: no other net passes through a triangle that is another pin's reserved exit
            nid = int(self.band_net[bi])
            r0, r1 = self._res_net[g.ptri[:, 0]], self._res_net[g.ptri[:, 1]]
            guide[((r0 >= 0) & (r0 != nid)) | ((r1 >= 0) & (r1 != nid))] = -1.0
        if g.keep_mask is not None and band.net not in g.ground_nets:
            guide[g.keep_mask] = -1.0                 # ground arteries: closed to other nets
            if g.keep_sites is not None:
                vpadnet = np.where(g.keep_sites, -2, vpadnet)
        if g.nopour_sites is not None and band.net in g.pour_nets:
            vpadnet = np.where(g.nopour_sites, -2, vpadnet)
        for kmask, ksites, allowed in g.keep_areas:
            if band.net not in allowed:               # an area with its own list of nets allowed inside
                guide[kmask] = -1.0
                vpadnet = np.where(ksites, -2, vpadnet)
        tfac = g.tfac if band.net not in g.ground_nets else g.tfac_ground
        # [ground hook, plane=phys] the field is in mm of a plain band; a band whose own mm is worth w (its copper
        # plus its own budget spend, grounds/plane.py) pays field / w per mm in its own unit
        worth = getattr(d, "ground_worth", None)
        if worth is not None and band.net not in g.ground_nets:
            w = float(worth(band))
            if w > 1.0 + 1e-9:
                tfac = 1.0 + (tfac - 1.0) / w
        vcost = pr.via_mm(band.net)
        # Prefer sites with radial clearance for a parallel row. Keep the single-site fallback
        # when the final orientation or a one-sided array can still make a tight site work.
        row_room = 0.
        if net.power_limits:
            from .power import row_need
            count = min(row_need(net, vdrill), net.power_limits.get("max_parallel_vias", 4))
            if count > 1:
                row_room = need + (count // 2) * (max(vsize, _pitch) + .01)
        pa = np.array(d.pad_point(*band.a))
        stub = band.a == band.b
        starts = self.ends(band.a)
        goals = [] if stub else self.ends(band.b)
        pb = pa if stub else np.array(d.pad_point(*band.b))
        if not starts or (not stub and not goals):
            if sleeve is not None:
                return False
            walled = [e for e, ok in (("a", starts), ("b", goals if not stub else True)) if not ok]
            return self._unrouted(bi, pa, pb, ("walled in", walled))
        gmap = np.full(g.T, -1, np.int64)
        gw = np.zeros((max(1, len(goals)), 2))
        for j, (t, _seg, wid) in enumerate(goals):
            gmap[t] = j
            gw[j] = self.fixed[wid]
        st_tri = np.array([t for t, _s, _w in starts], np.int64)
        st_wall = np.array([self.fixed[w] for _t, _s, w in starts], float).reshape(-1, 2)
        # the heuristic must stay below the cheapest step: guided portals cost GUIDE per mm
        hs = 0.0 if stub else g.hscale * (GUIDE if bi in self.guide_of and sleeve is None else 1.0)
        best, last, aux, ncr, parent, sp, si, pops = _astar(
            g.pa, g.pb, g.grp, g.gcap, g.ghard, g.ptri, g.tport, tfac, g.tdx, g.tdy, g.vxy, g.vroom, g.vhost, g.tv_ptr,
            g.tv_idx, g.vr_ptr, g.vr_p, g.vr_cut, self.load, self.hist, self.vblock, vpadnet, self.pband, self.pn,
            self.chords, self.cn, self.cxy, self.fixed, self.tvnet,
            self.foot(bi), k / ten, pen, int(self.band_net[bi]), need, pa[0], pa[1], pb[0], pb[1], st_tri, st_wall, gmap, gw,
            stub, hs, vcost, MAXPOP if maxpop is None else maxpop, guide, row_room)
        budget.charge("el_pop", pops)             # counted work (haslam.budget): heap pops of this search
        if last == -1 and sleeve is not None:
            return False
        if last == -1 and pen > 0.0:
            # nothing found within the work cap: route ignoring conflicts, without a cap, and let them count
            self.why["search: over the work cap"] = self.why.get("search: over the work cap", 0) + 1
            return self.route(bi, k, 0.0, 1 << 40)
        if last == -1:
            return self._unrouted(bi, pa, pb, ("no corridor", []) if not stub else ("no via site", []))
        S2 = 2 * len(sp)
        if last == -2:
            kk = int(aux)
            nodes = []
        else:
            nodes = []
            u = int(last)
            while u >= 0:
                nodes.append(u)
                u = int(parent[u])
            nodes.reverse()
            kk = -10 - u
        t0, seg0, wid0 = starts[kk]
        legs = []          # [layer, [(p, gap, side)], first tri, start, end]; start/end ('pad', seg, wid) | ('via', v)
        vias = []
        cur = [int(g.tlayer[t0]), [], t0, ("pad", seg0, wid0)]
        for idx, u in enumerate(nodes):
            if u < S2:
                st = u >> 1
                cur[1].append((int(sp[st]), int(si[st]), u & 1))
                continue
            v = u - S2
            legs.append(cur + [("via", v)])
            vias.append(v)
            if idx + 1 < len(nodes):
                nl = int(g.player[sp[nodes[idx + 1] >> 1]])
            elif not stub:
                nl = int(aux)
            else:
                cur = None
                break
            cur = [nl, [], int(g.vhost[v, nl]), ("via", v)]
        if cur is not None:
            if cur[1]:
                p, _i, s = cur[1][-1]
                tg = int(g.ptri[p, s])
            else:
                tg = cur[2]
            j = int(gmap[tg])
            _t, segb, widb = goals[j]
            legs.append(cur + [("pad", segb, widb)])
        self._commit(bi, legs, vias)
        band.legs = [(g.layers[lg[0]], [p for p, _i, _s in lg[1]]) for lg in legs]
        band.vias = [ViaSite(band.net, float(g.vxy[v, 0]), float(g.vxy[v, 1]), vsize, vdrill)
                     for v in vias]
        band.routed = True
        self.cross[bi] = int(ncr)
        return band

    def _unrouted(self, bi, pa, pb, why=("no corridor", [])):
        band = self.bands[bi]
        self.unrouted_why[bi] = self._why_unrouted(bi, *why)
        b = self.d.bodies[band.a[0]]
        L = self.d.pad_layers(b, b.pads[band.a[1]])[0]
        band.legs, band.vias = [], []
        self._raw[bi] = None
        band.path = [(L, [tuple(map(float, pa)), tuple(map(float, pb))])]
        band.length = float(np.hypot(*(pa - pb)))
        band.routed = False
        self.cross[bi] = 0
        return band

    def _why_unrouted(self, bi, reason, ends):
        """Why band bi has no route: {'reason': 'walled in' (an end pad has no exit triangle on any of its layers)
        | 'no corridor' (its ends lie in parts of the free space no portal joins) | 'no via site' (a stub found
        no via in its pour), 'ends': [{'end', 'pad', 'layers', 'walls': bodies (names, 'edge', 'keep-out') whose
        inflated copper closes the pad in}]}."""
        d = self.d
        band = self.bands[bi]
        out = dict(band=int(bi), net=band.net, reason=reason, ends=[])
        for e in ends:
            bp = band.a if e == "a" else band.b
            body = d.bodies[bp[0]]
            pad = body.pads[bp[1]]
            lays = [L for L in d.pad_layers(body, pad) if L in self.meshes]
            walls = set()
            ring = meshmod.inflate(d, body.place(pad.shape), 1e-3)
            for L in lays:
                for poly, net, ob, opi in d.copper_on(L):
                    if (ob, opi) == tuple(bp) or (net and net == band.net):
                        continue
                    if meshmod.inflate(d, poly).intersects(ring):
                        walls.add(d.bodies[ob].name)
                for poly, klays, kinds in d.keepouts:
                    if "tracks" in kinds and (L in klays or "*" in klays) and meshmod.inflate(d, poly).intersects(ring):
                        walls.add("keep-out")
                if not walls and not self.meshes[L].free.buffer(1e-6).intersects(ring):
                    walls.add("edge" if not d.outline.buffer(-d.edge_clearance).contains(body.place(pad.shape))
                              else "no free space")
            out["ends"].append(dict(end=e, pad=f"{pad.ref}.{pad.number}", layers=lays, walls=sorted(walls)))
        return out

    # ---- occupancy: portal orders, chords, loads, via blocks
    def _pc(self, a, b):
        """Clearance between copper of nets a and b (custom rules included when the loader resolved them)."""
        key = (a, b) if a <= b else (b, a)
        v = self._pcache.get(key)
        if v is None:
            fn = getattr(self.d, "pair_clearance", None)
            if fn is not None and a and b:
                v = float(fn(a, b))
            else:
                ns = self.d.nets
                v = max(ns[a].clearance if a in ns else self.c0, ns[b].clearance if b in ns else self.c0)
            self._pcache[key] = v
        return v

    def _gap(self, wall_net, net, bi):
        """Clearance between band bi (of `net`) and copper of wall_net: none to its own net, its own clearance to a
        wall without a net (edge, open space), else the pair's."""
        if wall_net == net:
            return 0.0
        if not wall_net:
            return float(self.band_c[bi])
        return max(float(self.band_c[bi]), self._pc(net, wall_net))

    def _foot(self, bi, p):
        return float(self.foot(bi)[p])

    def foot(self, bi):
        """Room band bi takes in each portal, mm (the fit is: sum of feet <= portal length).

        Full width plus the larger of its clearance and its pair clearance to the nets owning the two walls,
        except: a wall of its own net (its own pad, a neighbour pad of the net) needs no clearance, which credits
        the one clearance the portal length already holds for a wall; within NECK_REACH of either of its pads
        the drawer necks the band down, so it takes the neck width there."""
        f = self._feet.get(bi)
        if f is not None:
            return f
        d, g = self.d, self.g
        band = self.bands[bi]
        net = band.net
        ns = d.nets[net]
        w, c = float(self.band_w[bi]), float(self.band_c[bi])
        neck = min(w, ns.neck) if ns.neck and ns.neck > 0 else w
        # clearance each wall asks for: own net none, unknown (edge, open, no net) the band's own, else the pair's
        pcs = np.array([0.0 if n == net else (max(c, self._pc(net, n)) if n else c) for n in g.wnet_names])
        ca = np.where(g.wnet_a_id >= 0, pcs[np.maximum(g.wnet_a_id, 0)], c)
        cb = np.where(g.wnet_b_id >= 0, pcs[np.maximum(g.wnet_b_id, 0)], c)
        own = (ca == 0.0) | (cb == 0.0)
        ceff = np.maximum(ca, cb) - np.where(own, self.c0, 0.0)
        wid = np.full(g.P, w)
        if neck < w and g.P:
            for pad in {tuple(band.a), tuple(band.b)}:
                b = d.bodies[pad[0]]
                shp = b.place(b.pads[pad[1]].shape)
                cx, cy = shp.centroid.x, shp.centroid.y
                x0, y0, x1, y1 = shp.bounds
                r = 0.5 * math.hypot(x1 - x0, y1 - y0)
                if not hasattr(g, "_midtree"):
                    g._midtree = cKDTree(g.mid)
                    g._halfmax = float(np.max(np.hypot(*(g.pb - g.pa).T))) / 2 if g.P else 0.0
                near = np.asarray(g._midtree.query_ball_point([cx, cy], NECK_REACH + r + g._halfmax), np.int64)
                if len(near):
                    dist = _seg_dist(np.tile([cx, cy], (len(near), 1)), g.pa[near], g.pb[near]) - r
                    wid[near[dist <= NECK_REACH]] = neck
        f = np.maximum(wid + ceff + DRAW_MARGIN, 0.0)     # the drawer keeps MARGIN over every clearance
        self._feet[bi] = f
        return f

    def _commit(self, bi, legs, vias, keys=None):
        g = self.g
        net = int(self.band_net[bi])
        tris, toks = [], []
        feet = self.foot(bi)
        done = {}                     # portal -> gaps (as the search saw them) this band was already put in
        n = 0
        for lj, lg in enumerate(legs):
            for k in range(len(lg[1])):
                self._tokpass[bi * _TOK + n] = (legs, lj, k)
                n += 1
        for li, cross, t0, start, end in legs:
            tk = []
            for p, i, _s in cross:
                tok = bi * _TOK + sum(len(x) for x in toks) + len(tk)
                if keys is not None:
                    # carried-over band: its place in the portal follows from the topology of the passes there
                    # (where it and each other pass part ways), the key only breaks ties (_order)
                    key = keys[sum(len(x) for x in toks) + len(tk)]
                    self._tokkey[tok] = key
                    self._insert(p, self._place(p, tok), tok)
                else:
                    prev = done.setdefault(p, [])
                    self._insert(p, i + sum(1 for j in prev if j <= i), tok)
                    prev.append(i)
                tk.append(tok)
            toks.append(tk)
            ends = [(-1, start[2]) if start[0] == "pad" else (-1, start[1])]
            ends += [(tok, p) for tok, (p, _i, _s) in zip(tk, cross)]
            ends.append((-1, end[2]) if end[0] == "pad" else (-1, end[1]))
            ts = [t0] + [int(g.ptri[p, s]) for p, _i, s in cross]
            for (ka, ra), (kb, rb), t in zip(ends[:-1], ends[1:], ts):
                self._add_chord(t, (bi, net, ka, ra, kb, rb))
                tris.append(t)
            for p, _i, _s in cross:
                self.load[g.grp[p]] += feet[p]
        own = {p for lg in legs for p, _i, _s in lg[1]}
        dn = self.d.nets[self.bands[bi].net]
        for v in vias:
            self._via_load(v, own, dn, bi, +1)
        for v in vias:
            for t in g.vhost[v]:
                self._tvias.setdefault(int(t), []).append((bi, net))
                self._tv_update(int(t))
        self._raw[bi] = (legs, vias, tris, toks)
        self._touch(legs, tris)

    def _reserve_exits(self):
        """Pin exits as hard constraints: per pad that ends a band, the exit triangle facing away from its own body
        (the wall segment farthest from the body's centre) belongs to the pad's net, like a via's triangle: another
        net's chord or via there is a conflict. A triangle two nets would claim stays open. {triangle: net id}.

        Off by default (RESERVE_EXITS): on obd-solar it raised conflicts 7 -> 19 and crossings 7 -> 10 and did not
        keep /USB/BB_VCC (U301.12-14) farther from U301.13. The pins of that 0.5 mm row merge into one inflated wall,
        so each pin "exits" from about 22 triangles along the whole row: the plan cannot tell one pin's exit from its
        neighbour's. Per-pin exits need the pins kept apart in the mesh (walls at their true clearance, not merged)."""
        d = self.d
        net_ids = {n: i for i, n in enumerate(sorted(d.nets))}
        claim = {}
        for band in self.bands:
            for bp in {tuple(band.a), tuple(band.b)}:
                ex = self.ends(bp)
                if len(ex) < 1 or len(ex) > RESERVE_MAX_EXITS:
                    continue                 # a pad with many ways out is not fenced in
                b = d.bodies[bp[0]]
                cx, cy = b.x, b.y
                t, _seg, _w = max(ex, key=lambda e: (math.hypot(self.fixed[e[2]][0] - cx, self.fixed[e[2]][1] - cy),
                                                     -e[0]))
                claim.setdefault(int(t), set()).add(net_ids[band.net])
        return {t: next(iter(ns)) for t, ns in claim.items() if len(ns) == 1}

    def _tv_update(self, t):
        users = self._tvias.get(t, [])
        nets = {n for _b, n in users}
        if t in self._reserved:
            nets.add(self._reserved[t])
        self.tvnet[t] = -1 if not nets else (nets.pop() if len(nets) == 1 else -2)
        self.tvband[t] = users[0][0] if users else -1

    def remove(self, bi):
        raw = self._raw[bi]
        if raw is None:
            return
        legs, vias, tris, _toks = raw
        feet = self.foot(bi)
        for _li, cross, _t0, _s, _e in legs:
            for p, _i, _s2 in cross:
                n = self.pn[p]
                row = self.pband[p, :n]
                w = np.nonzero(row // _TOK == bi)[0]
                if len(w):
                    j = w[0]
                    row[j:n - 1] = row[j + 1:n].copy()
                    self.pband[p, n - 1] = -1
                    self.pn[p] = n - 1
                self.load[self.g.grp[p]] -= feet[p]
        for t in set(tris):
            n = self.cn[t]
            keep = self.chords[t, :n, 0] != bi
            m = int(keep.sum())
            self.chords[t, :m] = self.chords[t, :n][keep]
            self.cn[t] = m
        own = {p for lg in legs for p, _i, _s in lg[1]}
        dn = self.d.nets[self.bands[bi].net]
        for v in vias:
            self._via_load(v, own, dn, bi, -1)
            for t in self.g.vhost[v]:
                t = int(t)
                self._tvias[t] = [x for x in self._tvias.get(t, []) if x[0] != bi]
                self._tv_update(t)
        self._raw[bi] = None
        self._touch(legs, tris)

    def _touch(self, legs, tris):
        """Refresh chord end points in every triangle whose portal orders or chords just changed."""
        g = self.g
        ts = set(int(t) for t in tris)
        for lg in legs:
            for p, _i, _s in lg[1]:
                ts.add(int(g.ptri[p, 0]))
                ts.add(int(g.ptri[p, 1]))
        if ts:
            _refresh(np.fromiter(ts, np.int64), self.chords, self.cn, self.cxy, g.pa, g.pb, self.pband, self.pn,
                     self.fixed)

    def _via_load(self, v, own, dn, bi, sign):
        """A via is copper on every layer: each portal (but the band's own) that passes within reach of it loses
        the stretch the via's keep-out disc covers, on every layer. Nearby via sites are blocked."""
        g = self.g
        for z in range(g.vr_ptr[v], g.vr_ptr[v + 1]):
            p = int(g.vr_p[z])
            if p not in own:
                self.load[g.grp[p]] += sign * g.vr_cut[z]
        near = g.vtree.query_ball_point(g.vxy[v], _via_dims(self.d, dn)[3] + 1e-9)
        self.vblock[near] += sign

    def _insert(self, p, i, bi):
        n = self.pn[p]
        if n + 1 > self.pband.shape[1]:
            self.pband = np.concatenate([self.pband, np.full_like(self.pband, -1)], axis=1)
        i = min(i, n)
        self.pband[p, i + 1:n + 1] = self.pband[p, i:n].copy()
        self.pband[p, i] = bi
        self.pn[p] = n + 1

    # ---- topological order of carried passes (the sketch's order relation)
    def _sides(self):
        """Per portal and side s (the band enters triangle ptri[p, s]): the corner of that triangle opposite the
        portal, and whether end pa is on the band's left."""
        if self._side_geo is None:
            g = self.g
            corner = np.zeros((g.P, 2, 2))
            self._corner_open = np.zeros((g.P, 2), bool)
            for li, M in enumerate(g.meshes):
                if not M.n_portals:
                    continue
                sl = slice(g.off[li], g.off[li + 1])
                for s in (0, 1):
                    tri = M.tris[M.ptri[:, s]]
                    mask = (tri != M.pva[:, None]) & (tri != M.pvb[:, None])
                    first = np.argmax(mask, axis=1)
                    cv = tri[np.arange(len(tri)), first]
                    corner[sl, s] = M.verts[cv]
                    self._corner_open[sl, s] = M.vert_owner[cv] == meshmod.OPEN
            ab = g.pb - g.pa
            left = np.zeros((g.P, 2), bool)
            for s in (0, 1):
                ac = corner[:, s] - g.pa
                left[:, s] = ab[:, 0] * ac[:, 1] - ab[:, 1] * ac[:, 0] > 0.0
            self._side_geo = (corner, left)
        return self._side_geo

    def _geodesic(self, li, t0, cross, a, b):
        """The crossing sequence of a leg made canonical: string-pulled from a to b through its portals, the path
        must bend only at walls; where it bends at an open-space vertex (a Steiner or grid point, no wall) the
        sequence goes round that vertex the long way, so it is turned round the vertex's other side, and again,
        GEODESIC times at most. Two legs whose classes do not cross then never straddle an open vertex the
        inconsistent way (the fake forced crossings). Entries are (portal, position, side, at) as _thread makes them;
        turned ones get position 0.5 and no gate."""
        g = self.g
        M = g.meshes[li]
        _corner, left = self._sides()
        for _ in range(GEODESIC):
            if not cross:
                return cross
            por = [(np.asarray(a, float), np.asarray(a, float))]
            for p, _pos, sd, _at in cross:
                if left[p, sd]:
                    por.append((g.pb[p], g.pa[p]))
                else:
                    por.append((g.pa[p], g.pb[p]))
            por.append((np.asarray(b, float), np.asarray(b, float)))
            pts = _string_pull(por)
            off = g.off[li]
            C = None
            for q in pts[1:-1]:
                for p, _pos, _sd, _at in cross:
                    j = p - off
                    for v in (int(M.pva[j]), int(M.pvb[j])):
                        if M.vert_owner[v] == meshmod.OPEN and abs(M.verts[v][0] - q[0]) + abs(M.verts[v][1] - q[1]) < 1e-9:
                            C = v
                            break
                    if C is not None:
                        break
                if C is not None:
                    break
            if C is None:
                return cross
            legs = [[li, [(p, 0, sd) for p, _pos, sd, _at in cross], t0, None, None]]
            tri = [t0] + [int(g.ptri[p, sd]) for p, _pos, sd, _at in cross]
            t = next((x for x in tri if C in self._tri_verts(x)[2]), None)
            span = self._around(legs, 0, C, t) if t is not None else None
            alt = self._other_way(legs, 0, C, span) if span is not None else None
            if alt is None:
                return cross
            ka, kb = span
            cross = _reduce(list(cross[:ka + 1]) + [(p, 0.5, sd, None) for p, _i, sd in alt] + list(cross[kb:]))
            self.why["geodesic: turned"] = self.why.get("geodesic: turned", 0) + 1
        return cross

    def _end_pt(self, end):
        return self.fixed[end[2]] if end[0] == "pad" else self.g.vxy[end[1]]

    def _exit(self, legs, j, k, dr):
        """Where a pass leaves the triangle it is in, walking direction dr from its crossing k of leg j:
        ('p', portal, side entered next) or ('x', terminal point)."""
        lg = legs[j]
        cross = lg[1]
        k2 = k + dr
        if 0 <= k2 < len(cross):
            p, _i, s = cross[k2]
            return ("p", int(p), int(s) if dr > 0 else 1 - int(s))
        return ("x", self._end_pt(lg[4] if dr > 0 else lg[3]))

    def _param(self, q, s, e):
        """Position of exit e on the boundary of the triangle entered through portal q (side s), from the
        portal's left end (0) over the opposite corner (1) to its right end (2)."""
        g = self.g
        corner, left = self._sides()
        L, R = (g.pa[q], g.pb[q]) if left[q, s] else (g.pb[q], g.pa[q])
        C = corner[q, s]
        if e[0] == "p":
            p2 = e[1]
            on_left = min(abs(g.pa[p2] - L).sum(), abs(g.pb[p2] - L).sum()) < 1e-9
            return 0.5 if on_left else 1.5
        X = np.asarray(e[1], float)
        Mq = (L + R) / 2
        dv = X - Mq
        if abs(dv).sum() < 1e-12:
            return 1.0
        for base, P0, P1 in ((0.0, L, C), (1.0, C, R)):
            ed = P1 - P0
            den = dv[0] * ed[1] - dv[1] * ed[0]
            if abs(den) < 1e-15:
                continue
            w = P0 - Mq
            u = (w[0] * ed[1] - w[1] * ed[0]) / den
            v = (w[0] * dv[1] - w[1] * dv[0]) / den
            if u > -1e-9 and -1e-9 <= v <= 1.0 + 1e-9:
                return base + min(max(v, 0.0), 1.0)
        return 1.0

    def _diverge(self, A, B, q, s):
        """Walk two passes that both cross portal q into side s along their common run of portals until they part
        ways: -1 when A leaves to the left of B, 1 to the right, 0 when they end at the same point."""
        la, ja, ka, da = A
        lb, jb, kb, db = B
        for _ in range(100000):
            ea = self._exit(la, ja, ka, da)
            eb = self._exit(lb, jb, kb, db)
            if ea[0] == "p" and eb[0] == "p" and ea[1] == eb[1]:
                q, s = ea[1], ea[2]
                ka += da
                kb += db
                continue
            xa, xb = self._param(q, s, ea), self._param(q, s, eb)
            if abs(xa - xb) < 1e-9:
                return 0
            # parted around the corner of an open-space grid vertex (no wall there): noted for diagnostics
            self._div_open = ea[0] == "p" and eb[0] == "p" and bool(self._corner_open[q, s])
            return -1 if xa < xb else 1
        return 0

    def _order(self, p, ta, tb):
        """True when pass ta must lie nearer end pa of portal p than pass tb for the two not to cross, False for
        the other way, None when the topology does not decide (same ends both ways, or the two must cross)."""
        if self.band_net[ta // _TOK] == self.band_net[tb // _TOK]:
            return None          # one net: no crossing to avoid between the two, the old order stands
        legs_a, ja, ka = self._tokpass[ta]
        legs_b, jb, kb = self._tokpass[tb]
        sa = int(legs_a[ja][1][ka][2])
        sb = int(legs_b[jb][1][kb][2])
        db = 1 if sa == sb else -1
        self._div_open = False
        f = self._diverge((legs_a, ja, ka, 1), (legs_b, jb, kb, db), p, sa)
        fo = self._div_open
        self._div_open = False
        b = -self._diverge((legs_a, ja, ka, -1), (legs_b, jb, kb, -db), p, 1 - sa)
        if f and b and f != b:
            # they part to opposite sides at the two ends of their run: a crossing is forced
            key = "forced: at an open grid vertex" if fo or self._div_open else "forced: between walls"
            self.why[key] = self.why.get(key, 0) + 1
            return None
        side = f or b
        if not side:
            return None
        return (side < 0) == bool(self._sides()[1][p, sa])

    def _place(self, p, tok):
        """Index in portal p's order where carried pass tok goes: before the first pass it must precede."""
        n = int(self.pn[p])
        key = self._tokkey.get(tok, _LAST)
        for i in range(n):
            t = int(self.pband[p, i])
            o = self._order(p, tok, t) if t in self._tokpass else None
            if o is None:
                kt = self._tokkey.get(t)
                if kt is None or kt is _LAST:
                    o = key[0] <= (i + 1.0) / (n + 1.0) if key is not _LAST else False
                else:
                    o = _before(key, kt)
            if o:
                return i
        return n

    def _add_chord(self, t, row):
        n = self.cn[t]
        if n + 1 > self.chords.shape[1]:
            self.chords = np.concatenate([self.chords, np.zeros_like(self.chords)], axis=1)
            self.cxy = np.concatenate([self.cxy, np.zeros_like(self.cxy)], axis=1)
        self.chords[t, n] = row
        self.cn[t] = n + 1

    def overuse(self):
        """Overuse per portal; a portal no band passes is never overfull (vias near it hurt nobody)."""
        used = np.bincount(self.g.grp, weights=self.pn, minlength=self.g.G) > 0
        return np.where(used, np.maximum(0.0, self.load - self.g.gcap), 0.0)

    def widening_room(self):
        """Extra mm per capacity group. Use the actual crossings, including repeated passes."""
        room = {}
        for band, raw in zip(self.bands, self._raw):
            ns = self.d.nets[band.net]
            if raw is None or ns.plane:
                continue
            extra = max(ns.width if ns.power_limits else 0., ns.reserve_mm) - band.width
            if extra > 1e-9:
                for leg in raw[0]:
                    for p, _, _ in leg[1]:
                        group = self.g.grp[p]
                        room[group] = room.get(group, 0.) + extra
        return room

    def reported(self, p):
        """(length, load) of portal p for Plan.portals: a chain member gets its share of the chain's figures."""
        g = self.g
        gi = g.grp[p]
        sh = g.gshare[p]
        used = self.pn[g.gmembers[gi]].sum() > 0 if gi in g.gmembers else self.pn[p] > 0
        return float(g.gcap[gi] * sh), (max(0.0, float(self.load[gi])) * sh if used else 0.0)

    def _feature(self, li, v):
        """What a mesh vertex lies on: ('pad', body, pad), ('body', body) for module copper, ('edge',), or None
        in open space."""
        M = self.g.meshes[li]
        pads = (M._vpads or {}).get(int(v))
        if pads:
            bi, pi = min(pads)
            return ("pad", int(bi), int(pi))
        o = int(M.vert_owner[v])
        if o >= 0:
            return ("body", o)
        if o == meshmod.OPEN:
            return None
        return ("edge",)

    def physical_gaps(self, figures):
        """Overfull gaps between two wall features (pads, bodies, the edge), each counted once.

        A gap between two features is often cut into several parallel portals by the mesh, and a band crossing
        it crosses all of them; summing their overflow counted it several times. Here the portals of one feature
        pair (one layer) form one gap whose overflow is that of its worst portal; an open-space chain of portals
        is one gap already (its capacity group). Returns {"list": [...], "capped": set of the other portals}."""
        g = self.g
        thru = {}
        for bi, raw in enumerate(self._raw):
            if raw is None:
                continue
            for lg in raw[0]:
                for p, _i, _s in lg[1]:
                    thru.setdefault(p, set()).add(bi)
        groups = {}
        for p in range(g.P):
            ln, ld = figures[p]
            if ld - ln <= 1e-9:
                continue
            li = int(g.player[p])
            M = g.meshes[li]
            j = p - g.off[li]
            fa, fb = self._feature(li, M.pva[j]), self._feature(li, M.pvb[j])
            if fa is None or fb is None:
                key = (li, "chain", int(g.grp[p]))
            else:
                key = (li,) + tuple(sorted([fa, fb]))
            groups.setdefault(key, []).append(p)
        out, capped = [], set()
        for key, ps in groups.items():
            worst = max(ps, key=lambda p: (figures[p][1] - figures[p][0], -p))
            capped.update(q for q in ps if q != worst)
            li = int(g.player[worst])
            M = g.meshes[li]
            j = worst - g.off[li]
            ln, ld = figures[worst]
            oa, ob = int(M.owner_a[j]), int(M.owner_b[j])
            # why no move opens it (None: a move can): both walls the board edge (a bridge between the outline and
            # a cut-out, edge clearance on both sides), one body, or fixed walls
            reason = ("board edge" if oa == meshmod.EDGE and ob == meshmod.EDGE else "one body" if oa == ob >= 0
                      else "fixed walls" if g.hard[worst] else None)
            out.append(dict(layer=g.layers[li], stuck=reason,
                            a=(int(M.owner_a[j]), (float(M.wit_a[j, 0]), float(M.wit_a[j, 1]))),
                            b=(int(M.owner_b[j]), (float(M.wit_b[j, 0]), float(M.wit_b[j, 1]))),
                            capacity=float(ln), load=float(ld), over=float(ld - ln),
                            bands=sorted(thru.get(worst, ())), portals=sorted(int(q) for q in ps), portal=int(worst)))
        out.sort(key=lambda x: -x["over"])
        return dict(list=out, capped=capped)

    def snapshot(self):
        """The occupancy state (orders, chords, loads, vias, bands' routes) for rollback()."""
        return (self.pband.copy(), self.pn.copy(), self.chords.copy(), self.cxy.copy(), self.cn.copy(),
                self.load.copy(), self.tvnet.copy(), self.tvband.copy(), self.vblock.copy(), self.cross.copy(),
                {t: list(v) for t, v in self._tvias.items()}, list(self._raw), dict(self._tokkey),
                dict(self._tokpass), [(b.legs, b.vias, b.routed) for b in self.bands])

    def rollback(self, snap):
        """Put the planner back exactly as it was at snapshot()."""
        (self.pband, self.pn, self.chords, self.cxy, self.cn, self.load, self.tvnet, self.tvband, self.vblock,
         self.cross, self._tvias, self._raw, self._tokkey, self._tokpass, routes) = snap
        for b, (legs, vias, routed) in zip(self.bands, routes):
            b.legs, b.vias, b.routed = legs, vias, routed

    def note_search(self, bi, why, unthreaded=False):
        """Record, once per band, why a warm start searches carried band bi again and its conflicts and overflow
        at that moment (summary()['searched'])."""
        if bi not in self.searched:
            self.searched[bi] = dict(why=why, unthreaded=unthreaded, cross=int(self.count_crossings()[bi]),
                                     over=self.band_over(bi))

    def repair_crossings(self, order, tries, first=(), moves=None):
        """Warm rounds inherit their conflicts: kept bands never move. Here each band in a conflict (a same-layer
        crossing, or a chord through another net's via triangle) is searched again freely,
        conflicts priced at their cap, and the new route is kept only when the plan's conflicts drop, its real
        crossings do not grow and its overflow grows by at most REPAIR_OVER per conflict removed. At most `tries`
        searches and `moves` bands moved.
        Returns the bands that moved."""
        moved, tried = [], set()
        rank = {b: r for r, b in enumerate(order)}
        moves = tries if moves is None else moves
        while tries > 0 and len(moved) < moves:
            conf = self.count_crossings()
            total, real = int(conf.sum()), int(self.count_crossings(False).sum())
            if total == 0:
                break
            # conflicts of the bands searched this round first (new ones): the pair removed together and
            # re-routed in either order; then one band of any conflict (most conflicts first); then pairs
            pairs = sorted({tuple(sorted(pr, key=rank.get)) for pr in self.conflict_pairs()}, key=lambda x: (
                rank[x[0]], rank[x[1]]))
            cand = [x for x in pairs if (x[0] in first or x[1] in first) and x not in tried]
            if not cand:
                single = [(i,) for i in order if conf[i] > 0 and (i,) not in tried]
                cand = sorted(single, key=lambda x: -conf[x[0]]) + [x for x in pairs if x not in tried]
            if not cand:
                break
            cand = [x for x in cand if len(moved) + len(x) <= moves]
            if not cand:
                break
            c = cand[0]
            tried.add(c)
            for i in c:
                self.note_search(i, "repair: conflict")
            tries -= 1
            self.why["repair: tried"] = self.why.get("repair: tried", 0) + 1
            over0 = float(self.overuse().sum())
            snap = self.snapshot()
            for i in c:
                self.remove(i)
            ok = False
            for seq in ([c] if len(c) == 1 else [c, c[::-1]]):
                for i in seq:
                    self.route(i, K0 * 4, CROSS_MAX)
                now = int(self.count_crossings().sum())
                ok = (all(self.bands[i].routed for i in c) and now < total
                      and int(self.count_crossings(False).sum()) <= real
                      and float(self.overuse().sum()) <= over0 + REPAIR_OVER * (total - now))
                if ok:
                    break
                self.rollback(snap)
                snap = self.snapshot()
                for i in c:
                    self.remove(i)
            if ok:
                moved.extend(i for i in c if i not in moved)
                self.why["repair: kept"] = self.why.get("repair: kept", 0) + 1
            else:
                self.rollback(snap)
        return moved

    def partners(self, bi):
        """Bands of other nets whose chords cross band bi's, in band order."""
        pairs = self.conflict_pairs()
        return sorted({b for a, b in pairs if a == bi} | {a for a, b in pairs if b == bi})

    def pair_fix(self, i, j):
        """Remove bands i and j and route them again, i first then j, else j first then i; keep the result only if
        both are routed, they no longer cross each other and the plan's real crossings dropped. True when kept."""
        snap = self.snapshot()
        total = int(self.count_crossings(False).sum())
        for seq in ((i, j), (j, i)):
            self.remove(i)
            self.remove(j)
            for x in seq:
                self.route(x, K0 * 4, CROSS_MAX)
            real = self.count_crossings(False)
            if (self.bands[i].routed and self.bands[j].routed and (i, j) not in self._pairs_of(i)
                    and int(real.sum()) < total):
                self.why["pair: kept"] = self.why.get("pair: kept", 0) + 1
                return True
            self.rollback(snap)
            snap = self.snapshot()
        self.why["pair: refused"] = self.why.get("pair: refused", 0) + 1
        return False

    def _pairs_of(self, bi):
        return {(min(a, b), max(a, b)) for a, b in self.conflict_pairs() if bi in (a, b)} | \
            {(max(a, b), min(a, b)) for a, b in self.conflict_pairs() if bi in (a, b)}

    def crossing_tris(self):
        """[(triangle, band, band)] for every pair of crossing chords of different nets."""
        return [(int(t), int(a), int(b)) for t, a, b in _cross_list(self.chords, self.cn, self.cxy)]

    def _tri_verts(self, t):
        li = int(self.g.tlayer[t])
        M = self.g.meshes[li]
        return li, M, M.tris[t - self.g.toff[li]]

    def _around(self, legs, j, C, t):
        """The band's leg j as it turns round grid vertex C through triangle t: (index of the crossing that enters
        the fan of C, index of the crossing that leaves it), both through edges not at C; None when the turn starts
        or ends inside the fan (an end of the leg lies there) or t is not on the leg."""
        g = self.g
        lg = legs[j]
        cross = lg[1]
        tri = [lg[2]] + [int(g.ptri[p, sd]) for p, _i, sd in cross]
        has = [C in self._tri_verts(x)[2] for x in tri]
        if t not in tri:
            return None
        k = tri.index(t)
        if not has[k]:
            return None
        a = k
        while a > 0 and has[a - 1]:
            a -= 1
        b = k
        while b + 1 < len(tri) and has[b + 1]:
            b += 1
        if a == 0 or b == len(tri) - 1:
            return None                     # the leg starts or ends next to C: nothing to turn
        return a - 1, b                     # cross[a - 1] enters triangle tri[a]; cross[b] leaves tri[b]

    def _other_way(self, legs, j, C, span):
        """The crossings of leg j between span's entry and exit, going round C the other way: [(portal, 0, side)], or
        None when a wall stops the turn."""
        g = self.g
        cross = legs[j][1]
        ka, kb = span
        t_in = int(g.ptri[cross[ka][0], cross[ka][2]])
        t_out = int(g.ptri[cross[kb][0], 1 - cross[kb][2]])
        first_spoke = cross[ka + 1][0] if ka + 1 < kb + 1 and ka + 1 <= kb else None
        out, t, came = [], t_in, cross[ka][0]
        for _ in range(64):
            if t == t_out and out:
                return out
            _li, _M, vs = self._tri_verts(t)
            nxt = None
            for e in range(3):
                q = int(g.tport[t, e])
                if vs[e] == C or q < 0 and vs[e] != C:
                    if vs[e] != C and q < 0:
                        return None         # a wall at C: it is no open vertex after all
                    continue
                if q == came or (not out and q == first_spoke):
                    continue
                nxt = q
            if nxt is None:
                return None
            side = 0 if int(g.ptri[nxt, 0]) != t else 1
            out.append((nxt, 0, side))
            came, t = nxt, int(g.ptri[nxt, side])
        return None

    def flip_open(self, tries):
        """Fake crossings round open-space grid vertices: two bands that turn round grid vertex C on opposite sides
        but must lie the other way round each other cross next to C, though nothing stands at C. For each such
        crossing, one band's turn round C is moved to C's other side (same homotopy: C is no wall), kept when the
        plan's real crossings drop and overflow does not grow by more than REPAIR_OVER per crossing removed.
        Returns the number of turns moved.

        Off by default (FLIP_TRIES = 0), measured: on obd-solar 1 turn of 24 tried lowered the crossings, on
        bme280-array none of 20 (44 more had no turn to move), for +1.5 s a warm round. The grid vertices in open
        space are the corners of the cell-grid cut, the apex of long fans of thin triangles: a turn moved round one
        crosses every band rounding it on that side. A canonical crossing sequence relative to walls only (no cell
        grid in the sketch) is what would remove these."""
        g = self.g
        done, tried = 0, set()
        while tries > 0:
            total = int(self.count_crossings(False).sum())
            if not total:
                break
            cand = []
            for t, x, y in self.crossing_tris():
                li, M, vs = self._tri_verts(t)
                for C in vs:
                    if M.vert_owner[C] == meshmod.OPEN:
                        cand += [(bi, int(C), t) for bi in (x, y) if (bi, int(C), t) not in tried]
            if not cand:
                break
            bi, C, t = cand[0]
            tried.add((bi, C, t))
            tries -= 1
            raw = self._raw[bi]
            if raw is None:
                continue
            legs, vias = raw[0], raw[1]
            for j in range(len(legs)):
                span = self._around(legs, j, C, t)
                if span is None:
                    self.why["turn: none"] = self.why.get("turn: none", 0) + 1
                    continue
                alt = self._other_way(legs, j, C, span)
                if alt is None:
                    self.why["turn: blocked"] = self.why.get("turn: blocked", 0) + 1
                    continue
                ka, kb = span
                over0 = float(self.overuse().sum())
                snap = self.snapshot()
                keys = []
                for lg, tk in zip(raw[0], raw[3]):
                    for (p, _i, _s), tok in zip(lg[1], tk):
                        n = int(self.pn[p])
                        row = [int(z) for z in self.pband[p, :n]]
                        m = row.index(tok) if tok in row else 0
                        keys.append(((m + 1.0) / (n + 1.0), m, None))
                new_legs = [list(lg) for lg in legs]
                old = new_legs[j][1]
                new_legs[j][1] = _reduce(list(old[:ka + 1]) + alt + list(old[kb:]))
                off = sum(len(lg[1]) for lg in legs[:j])
                new_keys = (keys[:off + ka + 1] + [(0.5, 0, None)] * len(alt) + keys[off + kb:off + len(old)]
                            + keys[off + len(old):])
                new_keys = new_keys[:sum(len(lg[1]) for lg in new_legs)]
                new_keys += [(0.5, 0, None)] * (sum(len(lg[1]) for lg in new_legs) - len(new_keys))
                self.remove(bi)
                self._commit(bi, new_legs, vias, new_keys)
                now = int(self.count_crossings(False).sum())
                if now < total and float(self.overuse().sum()) <= over0 + REPAIR_OVER * (total - now):
                    self.bands[bi].legs = [(g.layers[lg[0]], [p for p, _i, _s in lg[1]]) for lg in new_legs]
                    done += 1
                    break
                self.why["turn: no gain"] = self.why.get("turn: no gain", 0) + 1
                self.rollback(snap)
        return done

    def conflict_pairs(self):
        """Pairs of bands (different nets) whose chords cross in some triangle."""
        return {(int(a), int(b)) for _t, a, b in _cross_list(self.chords, self.cn, self.cxy)}

    def count_crossings(self, with_vias=True):
        """Conflicts per band; with_vias False counts only chords that cross (a via's triangle being shared is a
        rule of the search, not a crossing)."""
        out = np.zeros(len(self.bands), np.int64)
        _band_crossings(self.chords, self.cn, self.cxy, self.tvnet, self.tvband, out, with_vias)
        return out

    def crosses_over(self, bi, over):
        """True when band bi crosses an overfull portal or has a via next to one."""
        raw = self._raw[bi]
        if raw is None:
            return False
        g = self.g
        if any(over[g.grp[p]] for lg in raw[0] for p, _i, _s in lg[1]):
            return True
        return any(over[g.grp[g.vr_p[g.vr_ptr[v]:g.vr_ptr[v + 1]]]].any() for v in raw[1])

    # ---- taut paths
    def _lane(self, p, tok):
        """Lane of one band pass (token) across portal p, as (a, b) points: its share of the portal in the planned
        order. All lanes of a portal are computed together and kept while its order stands."""
        n = int(self.pn[p])
        toks = tuple(int(x) for x in self.pband[p, :n])
        hit = self._lanes.get(p)
        if hit is None or hit[0] != toks:
            hit = (toks, self._lanes_of(p, toks))
            self._lanes[p] = hit
        lanes = hit[1]
        m = toks.index(tok) if tok in toks else 0
        return lanes[m] if lanes else (self.g.pa[p], self.g.pa[p])

    def _lanes_of(self, p, toks):
        g = self.g
        n = len(toks)
        row = [t // _TOK for t in toks]
        a, b = g.pa[p], g.pb[p]
        L = float(np.hypot(*(b - a)))
        if L <= 0.0:
            return [(a, a)] * max(n, 1)
        u = (b - a) / L
        # packed from the copper of wall a (m before the portal's end) at the clearance each neighbour pair asks
        # (the wall's net, the bands' nets; own net none) plus the drawer's MARGIN, so a lane with zero slack is
        # still drawable
        nets = [self.bands[bj].net for bj in row]
        wa, wb = g.wnet_a[p], g.wnet_b[p]
        cursor, prev, centres = -self.m, wa, []
        for j, bj in enumerate(row):
            cursor += self._gap(prev, nets[j], bj) + DRAW_MARGIN
            centres.append(cursor + self.band_w[bj] / 2)
            cursor += self.band_w[bj]
            prev = nets[j]
        last = self._gap(wb, nets[-1], row[-1]) if row else self.c0
        slack = L + self.m - (cursor + last + DRAW_MARGIN)
        out = []
        for m in range(max(n, 1)):
            centre = centres[m] if m < len(centres) else 0.0
            if slack >= 0.0:
                lo, hi = centre + slack * m / n, centre + slack * (m + 1) / n
            else:
                lo = hi = L * (m + 0.5) / max(n, 1)
            lo, hi = min(max(lo, 0.0), L), min(max(hi, 0.0), L)
            out.append((a + u * lo, a + u * hi))
        return out

    # ---- warm start: carry a band over from the previous plan
    def band_over(self, bi, over=None):
        """Overuse of the capacity groups band bi passes (each once)."""
        raw = self._raw[bi]
        if raw is None:
            return 0.0
        over = self.overuse() if over is None else over
        gs = {int(self.g.grp[p]) for lg in raw[0] for p, _i, _s in lg[1]}
        return float(sum(over[gi] for gi in gs))

    def _segs(self, li):
        if not hasattr(self, "_seg_tree"):
            self._seg_tree = {}
        if li not in self._seg_tree:
            M = self.g.meshes[li]
            segs = shapely.linestrings(np.stack([M.pa, M.pb], axis=1)) if M.n_portals else np.zeros(0, object)
            self._seg_tree[li] = (segs, shapely.STRtree(segs) if len(segs) else None)
        return self._seg_tree[li]

    def _guide(self, bi):
        """Step-cost factor per portal for band bi: GUIDE on the portals its previous route passed near (a band
        that must be searched again stays close to where it was), 1 elsewhere."""
        out = np.ones(self.g.P)
        ids = self.guide_of.get(bi)
        if ids is not None and len(ids):
            out[ids] = GUIDE
        return out

    def resolve_vias(self, bi, entry, reach=1.0):
        """Via sites band bi may use when re-pulled: its old sites if still usable, else sites within `reach` of
        where they stood or of where the nearest body carried them. None when one of its vias has nowhere."""
        d, g = self.d, self.g
        band = self.bands[bi]
        need = _via_dims(d, d.nets[band.net])[2]
        out = []
        for (x, y), anc in zip(entry["vias"], entry["via_anchors"]):
            cand = set()
            for q in ((x, y), _from_anchor(d, anc)):
                if g.vtree is not None:
                    cand.update(g.vtree.query_ball_point(q, reach))
            ok = [v for v in sorted(cand) if g.vroom[v] >= need and self.vblock[v] == 0
                  and not (band.a == band.b and bi in self.stub_goal and not self.stub_goal[bi][v])]
            if not ok:
                return None
            out.extend(ok)
        return sorted(set(out))

    def sleeve_from(self, entry, vias=None, pad=0.3):
        """Portals of the sleeve around a band's old route at the current poses: per leg the union of the
        quadrilaterals between consecutive gates (each gate the segment between its two wall features, both moved
        with their bodies), closed by the start and end, grown by `pad`. A search confined to it keeps the band on
        the same side of every obstacle it passed."""
        d, g = self.d, self.g
        ids = []
        legs = entry["legs"] or []
        for k, (layer, s_anchor, gates, e_anchor) in enumerate(legs):
            if layer not in g.layers:
                return None
            li = g.layers.index(layer)
            s_pt = np.asarray(_from_anchor(d, s_anchor))
            e_pt = np.asarray(_from_anchor(d, e_anchor))
            rings = [[s_pt]]
            for ga, gb, _t, _m in gates:
                rings.append([np.asarray(_from_anchor(d, ga)), np.asarray(_from_anchor(d, gb))])
            rings.append([e_pt])
            polys = []
            for r0, r1 in zip(rings[:-1], rings[1:]):
                polys.append(shapely.convex_hull(shapely.multipoints(np.array(r0 + r1))))
            # the vias the leg may end at: around each, the sleeve takes in their triangles
            if vias:
                polys.extend(shapely.buffer(shapely.points(g.vxy[np.asarray(vias)]), 0.6))
            area = shapely.buffer(shapely.union_all(polys), pad)
            segs, tree = self._segs(li)
            if tree is None:
                continue
            hit = tree.query(area, predicate="intersects")
            ids.extend((hit + g.off[li]).tolist())
        return np.unique(np.asarray(ids, np.int64)) if ids else np.zeros(0, np.int64)

    def guide_from(self, bi, entry):
        """Portals the previous route of band bi (rebuilt at the current poses) passes within half a millimetre."""
        d, g = self.d, self.g
        ids = []
        for layer, s_anchor, gates, e_anchor in entry["legs"] or []:
            if layer not in g.layers:
                continue
            li = g.layers.index(layer)
            pts = [_from_anchor(d, s_anchor)] + _gate_points(d, gates)
            pts.append(_from_anchor(d, e_anchor))
            segs, tree = self._segs(li)
            if tree is None or len(pts) < 2:
                continue
            hit = tree.query(LineString(pts), predicate="dwithin", distance=0.5)
            ids.extend((hit + g.off[li]).tolist())
        if ids:
            self.guide_of[bi] = np.unique(np.asarray(ids, np.int64))

    def _hop(self, li, t, ends, into=False):
        """An exit triangle of the pad next to global triangle t through one portal: ((tri, seg, wall id),
        (portal, side entered)), or None."""
        g = self.g
        toff = g.toff[li]
        mine = {e[0]: e for e in ends}
        lt = t - toff
        M = g.meshes[li]
        for k in range(3):
            nb = int(M.nbr[lt, k])
            if nb >= 0 and nb + toff in mine:
                p = int(g.tport[t, k])
                if not into:          # from the exit triangle into t
                    side = 1 if g.ptri[p, 0] == nb + toff else 0
                else:                 # from t into the entry triangle
                    side = 1 if g.ptri[p, 0] == t else 0
                return mine[nb + toff], (p, side)
        return None

    def _thread(self, bi, li, pts, start, end):
        """Thread a carried-over centre line (board points, start and end exactly at its pad wall or via) through
        this mesh: [(portal, (position along it, previous order), side)] and the start triangle, or None when the
        line leaves the free space, or starts or ends where it cannot."""
        g = self.g
        M = g.meshes[li]
        toff, off = g.toff[li], g.off[li]
        pts = [np.asarray(q, float) for q in pts]
        # the end points sit on a pad wall: a neighbour's move can bury them by a hair; start (end) at the first
        # free point towards the next (previous) one instead, the triangle there decides the exit
        for k, nb in ((0, 1), (len(pts) - 1, len(pts) - 2)):
            cand = np.array([pts[k] + f * (pts[nb] - pts[k]) for f in (0.0, 0.5, 0.9, 0.99)])
            inside = np.nonzero(M.locate_many(cand) >= 0)[0]
            if len(inside):
                pts[k] = cand[inside[0]]
        line = LineString(pts)
        cum = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(np.asarray(pts), axis=0).T))])
        if line.length <= 1e-9 or len(M.tris) == 0:
            return "degenerate line"
        segs, tree = self._segs(li)
        hits = []
        if tree is not None:
            ids = tree.query(line, predicate="intersects")
            geos = shapely.intersection(line, segs[ids])
            kinds = shapely.get_type_id(geos)
            if np.any((kinds != 0) & (kinds != 4)):          # not a Point / MultiPoint: the line runs along one
                return "runs along a portal"
            qs, owner = shapely.get_coordinates(geos, return_index=True)
            if len(qs):
                js = ids[owner]
                sl = shapely.line_locate_point(line, shapely.points(qs))
                ab = M.pb[js] - M.pa[js]
                L2 = (ab * ab).sum(axis=1)
                pos = np.where(L2 > 0, ((qs - M.pa[js]) * ab).sum(axis=1) / np.where(L2 > 0, L2, 1.0), 0.5)
                hits = sorted(zip(sl.tolist(), js.tolist(), pos.tolist()))
        eps = min(1e-6, line.length / 4)
        q0 = line.interpolate(eps)
        t = M.locate(q0.x, q0.y)
        if t < 0:
            return "starts in copper"
        t0 = int(t + toff)
        cur = int(t)
        cross = []
        last = None
        for sl, j, pos in hits:
            if last is not None and last[1] == j and abs(last[0] - sl) < 1e-9:
                continue
            last = (sl, j)
            if g.closed[j + off]:
                return "passes a closed gap"
            ta, tb = M.ptri[j]
            if ta == cur:
                cur, side = int(tb), 1
            elif tb == cur:
                cur, side = int(ta), 0
            else:
                return "crosses a wall"
            # where on the carried line: at gate vertex k (1-based point index), or on the segment after point k
            kv = int(np.searchsorted(cum, sl - 1e-9))
            at = ("v", kv) if kv < len(cum) and abs(cum[kv] - sl) < 1e-9 else ("s", int(np.searchsorted(cum, sl)) - 1)
            cross.append((int(j + off), pos, side, at))
        q1 = line.interpolate(line.length - eps)
        if M.locate(q1.x, q1.y) < 0:
            return "ends in copper"
        return t0, int(cur + toff), cross

    def warm(self, bi, entry):
        """Re-create band bi from its memory at the current poses. True when it fits (then committed)."""
        why = self._warm(bi, entry)
        if why is not True:
            self.why[why] = self.why.get(why, 0) + 1
        return why is True

    def _warm(self, bi, entry):
        d, g = self.d, self.g
        band = self.bands[bi]
        net = d.nets[band.net]
        vsize, vdrill, need, _pitch = _via_dims(d, net)
        vias = []
        for (x, y), anc in zip(entry["vias"], entry["via_anchors"]):
            # where it stood; failing that, moved with the body it sits by
            why = "via site gone"
            for q in ((x, y), _from_anchor(d, anc)):
                v = g.site_of.get((float(q[0]), float(q[1])))
                if v is None:
                    continue
                if g.vroom[v] < need:
                    why = "via has no room"
                elif self.vblock[v] > 0:
                    why = "via next to another"
                elif band.a == band.b and bi in self.stub_goal and not self.stub_goal[bi][v]:
                    why = "stub via left the pour"
                else:
                    why = None
                    break
            if why is not None:
                return why
            vias.append(v)
        legs, keys = [], []
        nleg = len(entry["legs"])
        for k, (layer, s_anchor, gates, e_anchor) in enumerate(entry["legs"]):
            if layer not in g.layers:
                return "layer gone"
            li = g.layers.index(layer)
            # a leg that starts or ends at a via starts or ends where that via now is (it may have moved)
            pts = [_from_anchor(d, s_anchor) if k == 0 else tuple(g.vxy[vias[k - 1]])]
            pts += _gate_points(d, gates)
            pts.append(_from_anchor(d, e_anchor) if k == nleg - 1 and band.a != band.b else tuple(g.vxy[vias[k]])
                       if k < len(vias) else _from_anchor(d, e_anchor))
            th = self._thread(bi, li, pts, None, None)
            if isinstance(th, str):
                return th
            t0, tl, cross = th
            # start: a pad wall of this triangle, or the via this leg leaves from
            if k == 0:
                ent = [e for e in self.ends(band.a) if e[0] == t0]
                if not ent:
                    # the mesh re-cut the pad's corner: leave from a neighbouring exit triangle one portal back
                    hop = self._hop(li, t0, self.ends(band.a))
                    if hop is None:
                        return "pad a exit moved"
                    ent, (p, side) = [hop[0]], hop[1]
                    t0 = hop[0][0]
                    cross.insert(0, (p, 0.5, side, None))
                    gates = [None] + list(gates)
                start = ("pad", ent[0][1], ent[0][2])
            else:
                if g.vhost[vias[k - 1], li] != t0:
                    return "via start triangle"
                start = ("via", vias[k - 1])
            if k == nleg - 1 and band.a != band.b:
                ent = [e for e in self.ends(band.b) if e[0] == tl]
                if not ent:
                    hop = self._hop(li, tl, self.ends(band.b), into=True)
                    if hop is None:
                        return "pad b entry moved"
                    ent, (p, side) = [hop[0]], hop[1]
                    cross.append((p, 0.5, side, None))
                    gates = list(gates) + [None]
                end = ("pad", ent[0][1], ent[0][2])
            else:
                if k >= len(vias) or g.vhost[vias[k], li] != tl:
                    return "via end triangle"
                end = ("via", vias[k])
            # order in each portal by position along it; a crossing exactly at one of its old gates keeps that
            # gate's old order against others from the same gate (a move must not swap them by a hair)
            real = [gt for gt in gates if gt is not None]
            cross = _reduce(cross)
            if GEODESIC:
                cross = self._geodesic(li, t0, cross, self._end_pt(start), self._end_pt(end))
            crs = []
            for p, pos, side, at in cross:
                pid, m = None, 0
                if at is not None and at[0] == "v" and 1 <= at[1] <= len(real):
                    gt = real[at[1] - 1]
                    pid, m = hash((gt[0], gt[1])), gt[3]
                crs.append((p, 0, side))
                keys.append((pos, m, pid))
            legs.append([li, crs, t0, start, end])
        self._commit(bi, legs, vias, keys)
        band.legs = [(g.layers[lg[0]], [p for p, _i, _s in lg[1]]) for lg in legs]
        band.vias = [ViaSite(band.net, float(g.vxy[v, 0]), float(g.vxy[v, 1]), vsize, vdrill) for v in vias]
        band.routed = True
        return True

    def _near_body(self, xy):
        """Index of the body whose outline is nearest to xy (the one a via rides with), -1 for none."""
        if not hasattr(self, "_btree"):
            outl = [b.place(b.outline) for b in self.d.bodies]
            self._btree = shapely.STRtree(outl) if outl else None
        if self._btree is None:
            return -1
        return int(self._btree.nearest(shapely.Point(float(xy[0]), float(xy[1]))))

    def memory(self, order):
        """Pose-free record of every band's route for the next plan: per leg its start and end and, per portal
        it passes, the portal's two wall points (anchored to the bodies they belong to) and the band's lane
        centre as a fraction along it."""
        d, g = self.d, self.g
        over = self.overuse()
        cross = self.count_crossings()
        out = []
        for bi, band in enumerate(self.bands):
            e = dict(key=(band.net, tuple(band.a), tuple(band.b)), legs=None, vias=[], via_anchors=[],
                     over=self.band_over(bi, over), cross=int(cross[bi]))
            raw = self._raw[bi]
            if raw is not None and band.routed:
                legs, vias, _tris, toks = raw
                rec = []
                for (li, crs, t0, start, end), tk in zip(legs, toks):
                    M = g.meshes[li]
                    off = g.off[li]
                    sa = (_anchor(d, band.a[0], self.fixed[start[2]]) if start[0] == "pad"
                          else ("a", float(g.vxy[start[1], 0]), float(g.vxy[start[1], 1])))
                    ea = (_anchor(d, band.b[0], self.fixed[end[2]]) if end[0] == "pad"
                          else ("a", float(g.vxy[end[1], 0]), float(g.vxy[end[1], 1])))
                    gates = []
                    for (p, _i, _sd), tok in zip(crs, tk):
                        j = p - off
                        lo, hi = self._lane(p, tok)
                        c = (np.asarray(lo) + np.asarray(hi)) / 2
                        ab = M.pb[j] - M.pa[j]
                        L2 = float(ab @ ab)
                        t = float((c - M.pa[j]) @ ab / L2) if L2 > 0 else 0.5
                        # strictly inside the portal: a lane pushed onto its end would thread through a vertex
                        t = min(max(t, 0.02), 0.98)
                        row = list(self.pband[p, :self.pn[p]])
                        m = row.index(tok) if tok in row else 0
                        gates.append((_anchor(d, int(M.owner_a[j]), M.pa[j]), _anchor(d, int(M.owner_b[j]), M.pb[j]),
                                      t, m))
                    rec.append((g.layers[li], sa, gates, ea))
                e["legs"] = rec
                e["vias"] = [(float(g.vxy[v, 0]), float(g.vxy[v, 1])) for v in vias]
                e["via_anchors"] = [_anchor(d, self._near_body(g.vxy[v]), g.vxy[v]) for v in vias]
            out.append(e)
        return dict(bands=out, order=[int(i) for i in order])

    def legalise(self, iters=None):
        """Make every taut path legal at the width it is planned at against fixed copper, judged by the drawer's own
        model (realise._Ctx.free: other nets' pads and module copper grown by the pair clearance plus its MARGIN,
        hole clearances, the board edge, keep-outs, the thermal spokes kept free, here the mesh's choice of them):
        full width, or the neck within NECK_REACH of the band's own pads. Points outside that room are moved to its
        nearest point, and a segment that leaves it gets the nearest room point of the stretch outside as a new
        point, `iters` rounds (the funnel cuts wall corners, measures lanes along oblique portals and does not know
        hole clearances). What is still outside is added, by how far it is from the room, to the load of the band's
        nearest portal, so it shows as overflow there. Returns that shortfall in mm summed over the bands."""
        from . import realise as R            # read only: the drawer's obstacle model, so plan and drawing agree
        iters = LEGAL_ITERS if iters is None else iters
        d, g = self.d, self.g
        ctx = R._Ctx(d)
        mine = {}
        for L in g.layers:
            for rect, _n, _b, _p, k in meshmod.spokes(d, L):
                mine.setdefault(L, []).append((rect, k))
        for L, entries in ctx.spokes.items():
            for e in entries:
                keep = {k for rect, k in mine.get(L, ()) if rect.equals_exact(e["rects"][k], 1e-9)}
                e["keep"] = keep
        work = {}                             # band -> [(layer, old points, new points, bad, ports)]
        # last plan's results: a leg whose funnel path is the same and whose nearby bodies did not move keeps them
        prev = getattr(self, "legal_prev", None) or {}
        poses = [(b.x, b.y, b.theta, b.side) for b in d.bodies]
        outl = shapely.STRtree([b.place(b.outline).buffer(LEGAL_NEAR) for b in d.bodies]) if d.bodies else None
        self.legal_out = {}
        reused = 0
        # memory key per band: (net, a, b) and its occurrence among bands of the same ends (two connections of one
        # net between the same pads, or two stubs of one pad, must not share a slot)
        keys, seen = {}, {}
        for bi, band in enumerate(self.bands):
            k0 = (band.net, tuple(band.a), tuple(band.b))
            seen[k0] = seen.get(k0, -1) + 1
            keys[bi] = k0 + (seen[k0],)
        keeps = {}
        for bi, band in enumerate(self.bands):
            if not band.routed or self._raw[bi] is None:
                continue
            bkey = keys[bi]
            old_rows = prev.get(bkey)
            ns = d.nets[band.net]
            w = float(band.width)
            neck = min(w, ns.neck) if ns.neck and ns.neck > 0 else w
            c = ctx.clr(band.net)
            own = shapely.union_all([d.bodies[e[0]].place(d.bodies[e[0]].pads[e[1]].shape)
                                     for e in {tuple(band.a), tuple(band.b)}])
            near = own.buffer(NECK_REACH)
            ends = [np.asarray(d.pad_point(*band.a)), np.asarray(d.pad_point(*band.b))]
            ends += [np.array([v.x, v.y]) for v in band.vias]
            rows, keep = [], []
            for k, ((L, pts), lg) in enumerate(zip(band.path, self._raw[bi][0])):
                ports = [p for p, _i, _s in lg[1]]
                if len(pts) < 2:
                    rows.append((L, pts, pts, [], ports, None))
                    keep.append(None)
                    continue
                if old_rows is not None and len(old_rows) == len(band.path):
                    oL, opts, onew, obad, onear = old_rows[k]
                    if oL == L and opts == tuple(pts) and all(poses[j] == pz for j, pz in onear):
                        rows.append((L, pts, list(onew) if onew != opts else pts,
                                     [(np.asarray(x), dv) for x, dv in obad], ports, None))
                        keep.append(onear)
                        reused += 1
                        continue
                area = LineString(pts).buffer(w / 2 + 0.8)
                near_b = tuple((int(j), poses[int(j)]) for j in sorted(outl.query(area))) if outl is not None else ()
                keep.append(near_b)
                room = ctx.free(L, band.net, c, w / 2, area)
                if neck < w:
                    room = shapely.union(room, shapely.intersection(ctx.free(L, band.net, c, neck / 2, area), near))
                room = shapely.union(room, shapely.intersection(own, area))
                q, bad = _into_room(pts, room, ends, iters)
                rows.append((L, pts, q, bad, ports, room))
            work[bi] = rows
            keeps[bi] = keep
        # a moved stretch must not cross another net's path it did not cross before (it would push into a
        # neighbour's lane): such a band keeps its funnel path, and its stretch outside the room counts as shortfall
        def meets(which):
            """band -> bands of other nets its paths ('old' or 'new') intersect on a layer."""
            per = {}
            for bi, rows in work.items():
                for L, old, new, *_x in rows:
                    pts = new if which == "new" else old
                    if len(pts) > 1:
                        per.setdefault(L, []).append((bi, LineString(pts)))
            out = {}
            for L, items in per.items():
                tree = shapely.STRtree([x for _b, x in items])
                qa, qb = tree.query([x for _b, x in items], predicate="intersects")
                for i, j in zip(qa, qb):
                    bi, bj = items[int(i)][0], items[int(j)][0]
                    if bi != bj and self.bands[bi].net != self.bands[bj].net:
                        out.setdefault(bi, set()).add(bj)
            return out

        before = meets("old")
        for _round in range(4):
            after = meets("new")
            revert = {bi for bi, js in after.items() for bj in js - before.get(bi, set())
                      if any(new is not old for _L, old, new, *_x in work[bi])
                      or any(new is not old for _L, old, new, *_x in work[bj])}
            # of a new pair, the band that moved goes back (both, when both moved)
            revert = {bi for bi in revert if any(new is not old for _L, old, new, *_x in work[bi])}
            if not revert:
                break
            for bi in revert:
                rows = work[bi]
                band = self.bands[bi]
                for k, (L, old, new, bad, ports, room) in enumerate(rows):
                    if new is not old:
                        if room is None:
                            room = self._room(ctx, band, L, old)
                        _q, bad0 = _into_room(old, room, [], 0)
                        rows[k] = (L, old, old, bad0, ports, room)
                self.why["legalise: kept the funnel path"] = self.why.get("legalise: kept the funnel path", 0) + 1
        for bi, rows in work.items():
            band = self.bands[bi]
            bkey = keys[bi]
            near = keeps.get(bi) or [None] * len(rows)
            self.legal_out[bkey] = [(L, tuple(map(tuple, old)) if len(old) else tuple(old),
                                     tuple(map(tuple, new)) if len(new) else tuple(new),
                                     [(tuple(map(float, x)), float(dv)) for x, dv in bad], nb or ())
                                    for (L, old, new, bad, _p, _r), nb in zip(rows, near)]
        self.why["legalise: legs reused"] = reused
        total = 0.0
        for bi, rows in work.items():
            band = self.bands[bi]
            worst = {}
            for L, old, new, bad, ports, _room in rows:
                for x, deficit in bad:
                    if deficit < SHORT_MIN:
                        continue
                    total += deficit
                    if ports:
                        dist = _seg_dist(np.tile(x, (len(ports), 1)), g.pa[ports], g.pb[ports])
                        gi = int(g.grp[ports[int(np.argmin(dist))]])
                        worst[gi] = max(worst.get(gi, 0.0), deficit)
            for gi, v in worst.items():
                self.load[gi] += v
            if any(new is not old for _L, old, new, *_x in rows):
                band.path = [(L, new) for L, _old, new, *_x in rows]
                band.length = sum(float(np.sum(np.hypot(*np.diff(np.asarray(p_), axis=0).T)))
                                  for _L, p_ in band.path if len(p_) > 1) + \
                    price.of(self.d).via_mm(band.net) * len(band.vias)
        return round(total, 3)

    def _room(self, ctx, band, L, pts):
        """legalise's room for one leg (recomputed for a reused leg that must go back to its funnel path)."""
        d = self.d
        ns = d.nets[band.net]
        w = float(band.width)
        neck = min(w, ns.neck) if ns.neck and ns.neck > 0 else w
        c = ctx.clr(band.net)
        own = shapely.union_all([d.bodies[e[0]].place(d.bodies[e[0]].pads[e[1]].shape)
                                 for e in {tuple(band.a), tuple(band.b)}])
        area = LineString(pts).buffer(w / 2 + 0.8)
        room = ctx.free(L, band.net, c, w / 2, area)
        if neck < w:
            room = shapely.union(room, shapely.intersection(ctx.free(L, band.net, c, neck / 2, area),
                                                            own.buffer(NECK_REACH)))
        return shapely.union(room, shapely.intersection(own, area))

    def finish(self, bi):
        """Taut path and length of a routed band (once negotiation is over)."""
        band = self.bands[bi]
        if not band.routed or self._raw[bi] is None:
            return
        g = self.g
        legs, vias, _tris, toks = self._raw[bi]
        w, c = float(band.width), float(self.band_c[bi])
        s = max(0.0, (w - self.w0) / 2 + (c - self.c0))
        pa = np.array(self.d.pad_point(*band.a))
        pb = np.array(self.d.pad_point(*band.b))
        band.path = []
        length = 0.0
        for (li, cross, t0, start, end), tk in zip(legs, toks):
            M = g.meshes[li]
            toff = g.toff[li]
            p0 = pa if start[0] == "pad" else g.vxy[start[1]]
            pn_ = pb if end[0] == "pad" else g.vxy[end[1]]
            tl = int(g.ptri[cross[-1][0], cross[-1][2]]) if cross else t0
            segs = []
            if start[0] == "pad":
                a, b = (np.asarray(x, float) for x in start[1])
                a, b = _shrink(a, b, s)
                segs.append((a, b, _opposite(M, t0 - toff, a, b) - (a + b) / 2))
            for (p, _i, sd), tok in zip(cross, tk):
                a, b = self._lane(p, tok)
                frm = int(g.ptri[p, 1 - sd]) - toff
                # across the portal, away from the far corner of the triangle we leave
                segs.append((a, b, (g.pa[p] + g.pb[p]) / 2 - _opposite(M, frm, g.pa[p], g.pb[p])))
            if end[0] == "pad":
                a, b = (np.asarray(x, float) for x in end[1])
                a, b = _shrink(a, b, s)
                segs.append((a, b, (a + b) / 2 - _opposite(M, tl - toff, a, b)))
            portals = [(p0, p0)]
            for a, b, dvec in segs:
                if dvec[0] * (a[1] - b[1]) - dvec[1] * (a[0] - b[0]) > 0:
                    portals.append((a, b))
                else:
                    portals.append((b, a))
            portals.append((pn_, pn_))
            pts = [tuple(map(float, q)) for q in _string_pull(portals)]
            pts[0], pts[-1] = tuple(map(float, p0)), tuple(map(float, pn_))
            band.path.append((g.layers[li], pts))
            length += float(np.sum(np.hypot(*np.diff(np.asarray(pts), axis=0).T)))
        band.length = length + price.of(self.d).via_mm(band.net) * len(vias)


def _reduce(cross):
    """A crossing sequence without immediate returns (portal p crossed and at once crossed back): the reduced
    sequence of the same homotopy class, the form the topological order is read from."""
    out = []
    for c in cross:
        if out and out[-1][0] == c[0] and out[-1][2] != c[2]:
            out.pop()
        else:
            out.append(c)
    return out


def _into_room(pts, room, ends, iters):
    """Polyline `pts` (its first and last point fixed, as are points at `ends`) moved into polygon `room`: points
    outside go to the room's nearest point; a segment leaving the room gets the nearest room point of the stretch
    outside as a new point. Returns (points, [(where, how far outside)] still outside), the input list itself when
    nothing moved."""
    if room.is_empty:
        return pts, []
    shapely.prepare(room)
    if room.covers(LineString(pts)):
        return pts, []
    tgt = []

    def target():
        if not tgt:
            inner = room.buffer(-1e-4)
            tgt.append(inner if not inner.is_empty else room)
        return tgt[0]
    P = [np.asarray(q, float) for q in pts]
    moved = False

    def pinned(k):
        return k == 0 or k == len(P) - 1 or any(np.abs(P[k] - e).sum() < 1e-9 for e in ends)

    for _ in range(iters):
        line = LineString(P)
        out = line.difference(room)
        if out.is_empty or out.length < 1e-6:
            break
        work = False
        inside = shapely.covers(room, shapely.points(np.asarray(P)))
        for k in range(len(P)):
            if not inside[k] and not pinned(k):
                P[k] = np.asarray(shapely.ops.nearest_points(target(), shapely.Point(P[k]))[0].coords[0])
                work = True
        A = np.asarray(P)
        ok = np.abs(A[1:] - A[:-1]).sum(axis=1) > 1e-9
        segcov = np.ones(len(A) - 1, bool)
        if ok.any():
            segcov[ok] = shapely.covers(room, shapely.linestrings(np.stack([A[:-1][ok], A[1:][ok]], axis=1)))
        new = [P[0]]
        for k, (a, b) in enumerate(zip(P[:-1], P[1:])):
            seg = LineString([a, b]) if ok[k] and not segcov[k] else None
            if seg is not None:
                bad = seg.difference(room)
                for piece in (getattr(bad, "geoms", None) or [bad]):
                    if piece.is_empty or piece.length < 1e-6:
                        continue
                    m = piece.interpolate(0.5, normalized=True)
                    new.append(np.asarray(shapely.ops.nearest_points(target(), m)[0].coords[0]))
                    work = True
            new.append(b)
        # keep the inserted points in order along the segment they came from
        P = new
        moved = moved or work
        if not work:
            break
    line = LineString(P)
    out = line.difference(room)
    bad = []
    for piece in (getattr(out, "geoms", None) or [out]):
        if piece.is_empty or piece.length < 1e-6:
            continue
        m = piece.interpolate(0.5, normalized=True)
        bad.append((np.asarray(m.coords[0]), float(room.distance(m))))
    if not moved:
        return pts, bad
    return [tuple(map(float, q)) for q in P], bad


def _opposite(M, t, a, b):
    """The vertex of triangle t farthest from the line ab (the corner opposite edge ab)."""
    v = M.verts[M.tris[t]]
    ab = np.asarray(b, float) - np.asarray(a, float)
    cr = np.abs(ab[0] * (v[:, 1] - a[1]) - ab[1] * (v[:, 0] - a[0]))
    return v[int(np.argmax(cr))]


def _shrink(a, b, s):
    a, b = np.asarray(a, float), np.asarray(b, float)
    L = math.hypot(*(b - a))
    if L <= 2 * s or L == 0.0:
        m = (a + b) / 2
        return m, m
    u = (b - a) / L
    return a + u * s, b - u * s


def _area2(a, b, c):
    return (c[0] - a[0]) * (b[1] - a[1]) - (b[0] - a[0]) * (c[1] - a[1])


def _string_pull(portals):
    """Simple stupid funnel algorithm over [(left, right)], first and last degenerate (start, end)."""
    def eq(p, q):
        return abs(p[0] - q[0]) < 1e-9 and abs(p[1] - q[1]) < 1e-9

    apex, left, right = portals[0][0], portals[0][0], portals[0][1]
    ai = li = ri = 0
    pts = [apex]
    i = 1
    n = len(portals)
    guard = 0
    while i < n and guard < 4 * n * n + 16:
        guard += 1
        l, r = portals[i]
        if _area2(apex, right, r) <= 0.0:
            if eq(apex, right) or _area2(apex, left, r) > 0.0:
                right, ri = r, i
            else:
                apex, ai = left, li
                pts.append(apex)
                left = right = apex
                li = ri = ai
                i = ai + 1
                continue
        if _area2(apex, left, l) >= 0.0:
            if eq(apex, left) or _area2(apex, right, l) < 0.0:
                left, li = l, i
            else:
                apex, ai = right, ri
                pts.append(apex)
                left = right = apex
                li = ri = ai
                i = ai + 1
                continue
        i += 1
    end = portals[-1][0]
    if not eq(pts[-1], end):
        pts.append(end)
    return pts


def plan(design, prev=None, rounds=16, seed=0, fresh=False):
    """Plan every band of `design` at the current poses.

    Warm start (`prev` a plan made by this module, `fresh` False): every band whose net still needs the same
    connections is carried over from `prev`: its route (side of each obstacle, layer, vias, order in each gap)
    rides with the bodies and is threaded through the new mesh. Only bands that no longer thread (dirty), bands
    whose crossings or overflow got worse than in `prev` (checked again after the searches), and bands in a
    conflict (carried or new, which the repair works off a few per round) are searched again, against the kept
    ones; a band kept on its carried route without being searched does not end worse than it carried (a hurt band
    the searches cannot improve keeps its old route). Why each band was searched:
    summary()['searched']; the kept ones against what they carried: summary()['carried']. Same poses give the same
    plan."""
    mem = None if fresh or prev is None else getattr(prev, "memory", None)
    round_limit = rounds
    upd = getattr(design, "ground_update", None)        # ground hook: prices and keep-outs at these poses
    if upd is not None:
        upd(design, prev)
    pr = price.of(design)
    if getattr(pr, "own", False):                       # the plane scheme updates its own (ground_update)
        pr.update(prev)
    conns, stubs, served, sig = _plan_nets(design)
    if mem is not None:
        # nets whose needs did not change keep their previous connections (the spanning tree would otherwise
        # flip between near-equal choices as bodies move)
        same = {n for n in sig if mem.get("sigs", {}).get(n) == sig[n]}
        conns = [c for c in conns if c[0] not in same] + [
            (e["key"][0], e["key"][1], e["key"][2]) for e in mem["bands"]
            if e["key"][0] in same and e["key"][1] != e["key"][2]]
    conns.sort(key=lambda c: (c[0], c[1], c[2]))
    bands = []
    for name, a, b in conns:
        ns = design.nets[name]
        # Reserve a legal connected seed through chokes. Placement and via prices use the electrical
        # target, then PowerCopper can allocate parallel paths on the actual free copper.
        bands.append(Band(name, a, b, ns.seed_width if ns.power_limits and not ns.plane else ns.width))
    first_stub = len(bands)
    for name, a, _lays in stubs:
        bands.append(Band(name, a, a, design.nets[name].width))
    shape = getattr(design, "ground_band", None)        # ground hook: a band's own width, tension, rank
    if shape is not None:
        for b in bands:
            r = shape(b)
            if r is not None:
                b.width, b.tension, b.rank = float(r[0]), r[1], int(r[2])
    extra = None
    if mem is not None:
        extra = [v for e in mem["bands"] for v in e["vias"]]
        extra += [_from_anchor(design, a) for e in mem["bands"] for a in e.get("via_anchors", [])]
        extra = sorted(set((float(x), float(y)) for x, y in extra))
    pl = _Planner(design, bands, extra)
    g = pl.g
    for k, (name, _a, lays) in enumerate(stubs):
        if lays is not None:
            area = _pour_union(design, name, lays)
            pl.stub_goal[first_stub + k] = (shapely.contains_xy(area, g.vxy[:, 0], g.vxy[:, 1])
                                           if area is not None and len(g.vxy) else np.zeros(len(g.vxy), bool))
    rng = np.random.default_rng(seed)
    tie = rng.permutation(len(bands))
    order = sorted(range(len(bands)), key=lambda i: (bands[i].rank, -bands[i].width, -_tension(design, bands[i]),
                                                     -design.nets[bands[i].net].marginal_cost,
                                                     bands[i].a == bands[i].b, int(tie[i])))
    kept, dirty, repulled = set(), [], set()
    stage_x = {}              # warm start: real crossings after each stage (diagnostics)
    fallback = {}
    freed = set()             # kept bands searched freely because that lost a crossing the move brought
    base_cross = np.zeros(len(bands), np.int64)
    base_over = np.zeros(len(bands))
    if mem is not None:
        by_key = {e["key"]: (n, e) for n, e in enumerate(mem["bands"])}
        prev_rank = {k: r for r, k in enumerate(mem["order"])}
        known = []
        force = getattr(design, "ground_dirty", None) or set()   # ground hook: bands to search again
        for i, b in enumerate(bands):
            hit = by_key.get((b.net, tuple(b.a), tuple(b.b)))
            if hit is None or hit[1]["legs"] is None or (b.net, tuple(b.a), tuple(b.b)) in force:
                dirty.append(i)
                pl.searched[i] = dict(why="new connection" if hit is None else "no carried route"
                                      if hit[1]["legs"] is None else "forced", unthreaded=True)
            else:
                known.append((prev_rank.get(hit[0], hit[0]), i, hit[1]))
        unthreaded = []
        for _r, i, e in sorted(known, key=lambda x: (x[0], x[1])):
            base_cross[i], base_over[i] = e["cross"], e["over"]
            if pl.warm(i, e):
                kept.add(i)
            else:
                unthreaded.append((i, e))
                pl.searched[i] = dict(why="no longer threads", unthreaded=True)
        # the rest keep their topology: re-pulled inside the sleeve around their old route, through their old vias
        # (or ones close by), after every exactly kept band holds its slots
        stage_x['carried'] = int(pl.count_crossings(False).sum()) // 2
        flips = pl.flip_open(FLIP_TRIES)
        if flips:
            pl.why["open-vertex turns moved"] = flips
        stage_x['flipped'] = int(pl.count_crossings(False).sum()) // 2
        entries = {i: e for _r, i, e in known}
        # (fallback: band -> sleeve, vias and real crossings of a re-pull refused only for crossings)

        def repull(i, k):
            """Search band i again inside the sleeve of its old route; True when it fits as well as it did."""
            e = entries[i]
            vs = pl.resolve_vias(i, e) if e["vias"] else []
            if vs is None:
                return "re-pull: no via"
            sl = pl.sleeve_from(e, vs)
            if sl is None or not len(sl):
                return "re-pull: no sleeve"
            if not pl.route(i, k, CROSS_MAX, sleeve=sl, only_vias=vs):
                return "re-pull: no way in the sleeve"
            if len(pl.bands[i].vias) != len(e["vias"]):
                why = "re-pull: other layers"
            elif pl.cross[i] > base_cross[i] and pl.count_crossings()[i] > base_cross[i]:
                # (the search also counts sharing a via's triangle; only real crossings decide here)
                why = "re-pull: more conflicts"
                fallback[i] = (sl, vs, int(pl.count_crossings()[i]))
            else:
                return True
            pl.remove(i)
            return why

        def give_up(i, why):
            pl.bands[i].routed = False
            pl.why[why] = pl.why.get(why, 0) + 1
            dirty.append(i)
            pl.guide_from(i, entries[i])

        hurt_done = set()         # bands that went through the hurt handling (settle), each at most once

        def is_hurt(i, cross, over):
            """Band i has more conflicts, or more overflow beyond the allowance, than it carried from `prev`."""
            return cross[i] > base_cross[i] or pl.band_over(i, over) > base_over[i] + max(OVER_TOL, OVER_REL * base_over[i])

        def settle(hurt, cross0, over0, late=False):
            """Hurt kept bands (in order): re-pulled in their sleeve with congestion priced; one that cannot keep
            its topology is searched freely when a crossing hurt it, else keeps its old route or joins the dirty
            ones (give_up)."""
            # all of them leave first, so two bands that now cross can both find their places again
            info = {}
            hurt_done.update(hurt)
            for i in hurt:
                why = "more conflicts" if cross0[i] > base_cross[i] else "more overflow"
                tag = "hurt: " + why + (" (after the searches)" if late else "")
                pl.why[tag] = pl.why.get(tag, 0) + 1
                info[i] = (why, i in kept, int(cross0[i]), pl.band_over(i, over0))
                pl.searched.setdefault(i, dict(why=tag, unthreaded=False, cross=info[i][2], over=info[i][3]))
                pl.searched[i]["hurt"] = tag              # (a band first searched for a conflict can be hurt later)
                pl.remove(i)
                kept.discard(i)
                repulled.discard(i)
            for i in hurt:
                why, was_kept, had, had_over = info[i]
                r = repull(i, K0 * 4)
                if r is True:
                    now = int(pl.count_crossings()[i])
                    if now < had or (now == had and why == "more overflow" and pl.band_over(i) < had_over - 1e-6) \
                            or now <= base_cross[i]:
                        repulled.add(i)
                        continue
                    pl.remove(i)
                if why == "more conflicts":
                    # a crossing the move brought: a free search may lose it (another layer); kept only if it does
                    pl.route(i, K0 * 4, CROSS_MAX)
                    if pl.bands[i].routed and int(pl.count_crossings()[i]) < had:
                        freed.add(i)
                        continue
                    if pl._raw[i] is not None:
                        pl.remove(i)
                # nothing better: it keeps its old route (the gap stays marked for the loop)
                if was_kept and pl.warm(i, entries[i]):
                    kept.add(i)
                else:
                    give_up(i, r if r is not True else "re-pull: no better")

        # the rest keep their topology: re-pulled inside the sleeve around their old route, through their old vias
        # (or ones close by), after every exactly kept band holds its slots
        for i, _e in unthreaded:
            r = repull(i, K0)
            if r is True:
                repulled.add(i)
            else:
                give_up(i, r)
        stage_x['unthreaded re-pulled'] = int(pl.count_crossings(False).sum()) // 2
        # kept bands the move itself made worse (new conflicts, more overflow) are re-pulled too, now with
        # congestion priced; only those that cannot keep their topology join the dirty ones
        stage_x['hurt check'] = int(pl.count_crossings(False).sum()) // 2
        cross0, over0 = pl.count_crossings(), pl.overuse()
        settle([i for i in sorted(kept | repulled, key=order.index) if is_hurt(i, cross0, over0)], cross0, over0)
        dirty.sort(key=order.index)
        hurt = []
        movable = set(dirty) | set(hurt)
        todo = [i for i in order if i in movable]
    else:
        movable = set(range(len(bands)))
        todo = order
    if mem is not None:
        stage_x['hurt'] = int(pl.count_crossings(False).sum()) // 2
    rerouted = set(todo) | freed
    # a warm round must not add crossings: its searches price them at the cap from the start
    pen0 = CROSS if mem is None else CROSS_MAX
    paired = set()
    for i in todo:
        pl.route(i, K0, pen0)
        if mem is not None and pl.bands[i].routed and pl.count_crossings(False)[i]:
            # a re-decided band that only got through by crossing a kept one: rip that one too and route the two
            # in both orders; the pair is kept only if neither crosses anything (else the crossing stays and the
            # loop gets its push)
            budget = int(REPAIR_CHURN * len(bands)) - len(set(todo) | freed | paired)
            for j in pl.partners(i):
                if budget < 1 or not (j in kept or j in repulled):
                    continue
                pl.note_search(j, "pair: crossed by a searched band")
                if pl.pair_fix(i, j):
                    paired.add(j)
                    kept.discard(j)
                    repulled.discard(j)
                    budget -= 1
                if not pl.count_crossings(False)[i]:
                    break
    rerouted |= paired
    if mem is not None:
        # a free search that crosses more than the refused re-pull did gives way to the re-pull: a band keeps
        # its topology rather than trade it for more crossings
        real = pl.count_crossings()
        for i, (sl, vs, ncon) in sorted(fallback.items()):
            if real[i] > ncon:
                pl.remove(i)
                if pl.route(i, K0, CROSS, sleeve=sl, only_vias=vs):
                    repulled.add(i)
                    rerouted.discard(i)
                else:
                    pl.route(i, K0, CROSS)
                real = pl.count_crossings()
        stage_x['searched'] = int(pl.count_crossings(False).sum()) // 2
        # crossings carried over (or forced by a body that passed through a band) are worked off a few per round
        # the bands it may move: REPAIR_CHURN of all, less those this round already had to search freely (a long
        # move spends the round on the bands it displaced, a short one on the conflicts it inherited)
        # (nothing moved since the previous plan: it stands as it was, the same poses give the same plan)
        moved = mem.get("poses") != [(b.x, b.y, b.theta, b.side) for b in design.bodies]
        for i in pl.repair_crossings(order, max(REPAIR_MIN, int(REPAIR_SHARE * len(bands))), set(rerouted),
                                     int(REPAIR_CHURN * len(bands)) - len(rerouted)) if moved else []:
            rerouted.add(i)
            kept.discard(i)
            repulled.discard(i)
        stage_x['repaired'] = int(pl.count_crossings(False).sum()) // 2
        # warm rounds stop here: negotiating again would re-decide kept bands; the loop moves bodies instead
        rounds = rounds if WARM_ROUNDS else 0

    def worse(i, cross, over):
        return i in movable

    budget = REROUTES * len(bands)
    k, pen = K0, CROSS
    best, stale = None, 0
    for _r in range(rounds):
        over_amt = pl.overuse()
        over = over_amt > 1e-9
        cross = pl.count_crossings()
        if not over.any() and not cross.any():
            break
        score = (int(cross.sum()), round(float(over_amt.sum()), 3))
        if best is None or score < best:
            best, stale = score, 0
        else:
            stale += 1
            if stale >= STALE:
                break        # negotiation has stalled: more rounds only cost time
        pl.hist[over] += HIST + over_amt[over] / g.gcap[over]
        redo = [i for i in order if (cross[i] > 0 or pl.crosses_over(i, over)) and worse(i, cross, over_amt)]
        if not redo or budget <= 0:
            break            # a deterministic work cap: the planner runs inside a loop that calls it often
        budget -= len(redo)
        # prices rise to a cap: past it a forced conflict only makes each search sweep a wider area
        pen = min(pen * CROSS_GROW, CROSS_MAX)
        for i in redo:
            pl.remove(i)
            pl.route(i, k, pen)
            rerouted.add(i)
            kept.discard(i)
            repulled.discard(i)
        k = min(k * K_GROW, K_MAX)
    if mem is not None:
        # the searches above can fill a kept band's gaps after its hurt check: the bands still on their carried route
        # are checked again and any now hurt is treated the same way, until none is or the rounds run out
        for _r in range(round_limit):
            cross0, over0 = pl.count_crossings(), pl.overuse()
            late = [i for i in sorted(kept, key=order.index) if i not in hurt_done and is_hurt(i, cross0, over0)]
            if not late:
                break
            n_dirty = len(dirty)
            settle(late, cross0, over0, late=True)
            for i in dirty[n_dirty:]:
                pl.route(i, K0, pen0)
                rerouted.add(i)
                kept.discard(i)
                repulled.discard(i)
            rerouted |= freed
    for i in range(len(bands)):
        pl.finish(i)
    # one category per band (a band can reach two by separate paths, e.g. repulled for a hurt crossing and also left
    # dirty): searched freely wins over re-pulled, re-pulled over kept
    repulled -= rerouted
    kept -= rerouted | repulled
    # the memory's overflow per band is the plan's own (before path shortfalls, which follow the drawing's geometry
    # and would let a carried band's overflow ratchet up round by round)
    mem_out = pl.memory(order)
    pl.legal_prev = mem.get("legal") if mem is not None else None
    short = pl.legalise()
    mem_out["legal"] = getattr(pl, "legal_out", {})
    figures = [pl.reported(p) for p in range(g.P)]
    gaps = pl.physical_gaps(figures)
    room = pl.widening_room()
    reserve = {}
    if room:
        # Reuse the physical-gap deduplication so parallel sections get only one vote.
        expanded = [(ln, ld + room.get(g.grp[p], 0.) * g.gshare[p]) for p, (ln, ld) in enumerate(figures)]
        capped = pl.physical_gaps(expanded)["capped"]
        reserve = {p: float(ld - figures[p][1]) for p, (_, ld) in enumerate(expanded)
                   if p not in capped and ld > figures[p][1]}
    portals = []
    for li, L in enumerate(g.layers):
        M = g.meshes[li]
        for j in range(M.n_portals):
            p = g.off[li] + j
            ln, ld = figures[p]
            if p in gaps["capped"]:
                ld = min(ld, ln)          # a parallel cross-section of a gap counted once (at its worst portal)
            portals.append(Portal(L, (float(M.pa[j, 0]), float(M.pa[j, 1])), (float(M.pb[j, 0]), float(M.pb[j, 1])),
                                  int(M.owner_a[j]), int(M.owner_b[j]), ln, ld, reserve.get(p, 0.)))
    out = Plan(portals=portals, bands=bands, meshes=pl.meshes)
    out.overfull = lambda _g=gaps["list"]: [dict(x) for x in _g]
    # model.Plan has no diagnostics or memory field yet: carried as attributes, read by summary() and plan()
    out.diagnostics = dict(pour_served=served, conflicts=int(pl.count_crossings().sum()) // 2,
                           kept=len(kept), repulled=len(repulled), rerouted=len(rerouted), dirty=len(dirty),
                           dirty_why=dict(pl.why), stage_crossings=stage_x, path_shortfall=short,
                           carried=[dict(band=i, cross=int(mem_out["bands"][i]["cross"]),
                                         over=float(mem_out["bands"][i]["over"]), base_cross=int(base_cross[i]),
                                         base_over=float(base_over[i])) for i in sorted(kept)],
                           searched=[dict(band=i, key=(bands[i].net, tuple(bands[i].a), tuple(bands[i].b)),
                                          base_cross=int(base_cross[i]), base_over=float(base_over[i]),
                                          ended="rerouted" if i in rerouted else "repulled" if i in repulled
                                          else "kept", **r) for i, r in sorted(pl.searched.items())],
                           unrouted_why=[pl.unrouted_why[i] for i in range(len(bands))
                                         if not bands[i].routed and i in pl.unrouted_why])
    out.portal_offset = {L: int(g.off[li]) for li, L in enumerate(g.layers)}
    # the thermal spokes the mesh kept free as walls (two per pour-served pad): the drawer should keep these
    out.spokes = {L: [(bi, pi, k) for _r, _n, bi, pi, k in meshmod.spokes(design, L)] for L in g.layers}
    out.portal_free = lambda layer, _p=out: portal_free(_p, layer)
    out.memory = mem_out
    out.memory["sigs"] = sig
    out.memory["poses"] = [(b.x, b.y, b.theta, b.side) for b in design.bodies]
    return out


# ---- read-outs -------------------------------------------------------------------------------------------------

def portal_free(plan, layer):
    """Usable width left in each portal of `layer` after the bands through it, mm (negative when overfull), in
    the order of `plan.meshes[layer]`'s portals: entry j is `plan.portals[plan.portal_offset[layer] + j]`.
    Triangle adjacency of the layer is `plan.meshes[layer].nbr` (neighbour across edge k, -1 a wall) and
    `.tri_portal` (portal index of edge k, -1 a wall)."""
    off = getattr(plan, "portal_offset", {}).get(layer)
    M = plan.meshes.get(layer)
    if off is None or M is None:
        return np.zeros(0)
    ps = plan.portals[off:off + M.n_portals]
    return np.array([p.length - p.load for p in ps], float)


def crossings(plan):
    """[(band i, band j, layer, (x, y))]: taut paths of different nets that cross on one layer (one entry per
    pair and layer, at the first crossing point)."""
    out = []
    bands = plan.bands
    layers = sorted({L for b in bands if b.routed for L, _ in b.path})
    for L in layers:
        geo, own = [], []
        for i, b in enumerate(bands):
            if not b.routed:
                continue
            for LL, pts in b.path:
                if LL == L and len(pts) > 1:
                    geo.append(LineString(pts))
                    own.append(i)
        if len(geo) < 2:
            continue
        tree = shapely.STRtree(geo)
        qa, qb = tree.query(geo, predicate="intersects")
        seen = set()
        for x, y in zip(qa, qb):
            i, j = own[x], own[y]
            if i >= j or bands[i].net == bands[j].net or (i, j) in seen:
                continue
            ip = geo[x].intersection(geo[y])
            if ip.is_empty:
                continue
            seen.add((i, j))
            c = shapely.get_coordinates(ip)[0]
            out.append((i, j, L, (float(c[0]), float(c[1]))))
    return out


def _movable(p):
    """True when the two ends of a portal are walls a body move can part (not one body, not two fixed walls,
    not a point in open space, where re-routing is the cure)."""
    a, b = p.owner_a, p.owner_b
    if a == meshmod.OPEN or b == meshmod.OPEN:
        return False
    if a < 0 and b < 0:
        return False
    return a != b


def _stuck(p):
    return p.owner_a != meshmod.OPEN and p.owner_b != meshmod.OPEN and not _movable(p)


def pressure(design, plan):
    """One Push per overfull portal whose ends can move apart, and one per same-layer crossing the planner could
    not resolve (no via room): between the bodies around the triangle where it happens, by one via pitch."""
    out = []
    for p in plan.portals:
        ov = p.over
        if ov <= 1e-9 or not _movable(p):
            continue
        out.append(Push(p.owner_a if p.owner_a >= 0 else -1, p.owner_b if p.owner_b >= 0 else -1,
                        p.a, p.b, float(ov), p.layer, "plan"))
    for i, j, L, (x, y) in crossings(plan):
        M = plan.meshes.get(L)
        uniq = {}
        t = M.locate(x, y) if M is not None and len(M.tris) else -1
        if t >= 0:
            for o, v in zip(M.vert_owner[M.tris[t]], M.tris[t]):
                if o >= 0:
                    uniq.setdefault(int(o), M.verts[v])
        if len(uniq) < 2:
            # open region: the bodies nearest to the crossing bound it
            pt = shapely.Point(x, y)
            near = sorted((b.place(b.outline).distance(pt), k) for k, b in enumerate(design.bodies) if k not in uniq)
            for _dist, k in near[:2 - len(uniq)]:
                q = shapely.ops.nearest_points(design.bodies[k].place(design.bodies[k].outline), pt)[0]
                uniq[k] = np.array([q.x, q.y])
        if not uniq:
            continue
        items = sorted(uniq.items())
        (a, pa_), (b, pb_) = (items[0], items[1]) if len(items) > 1 else (items[0], (-1, np.array([x, y])))
        nets = design.nets
        mm = max(nets[plan.bands[k].net].via_size + nets[plan.bands[k].net].clearance for k in (i, j))
        out.append(Push(a, b, (float(pa_[0]), float(pa_[1])), (float(pb_[0]), float(pb_[1])), float(mm), L, "plan"))
    return out


def summary(plan):
    """Plan figures: overflow mm, overfull portals, same-layer crossings (pairs of different-net bands), unrouted
    bands, taut length, vias, per-layer length; plus the overflow no body move can relieve (`stuck_overflow`)."""
    over = [p for p in plan.portals if p.over > 1e-9]
    per_layer = {}
    taut = 0.0
    nv = 0
    for b in plan.bands:
        nv += len(b.vias)
        for L, pts in b.path:
            a = np.asarray(pts, float)
            ln = float(np.sum(np.hypot(*np.diff(a, axis=0).T))) if len(a) > 1 else 0.0
            if b.routed:
                per_layer[L] = per_layer.get(L, 0.0) + ln
                taut += ln
    cr = crossings(plan)
    return dict(overflow=float(sum(p.over for p in over)), overfull=len(over),
                crossings=len({(i, j) for i, j, _L, _p in cr}),
                unrouted=sum(1 for b in plan.bands if not b.routed), bands=len(plan.bands), length=taut,
                vias=nv, per_layer=per_layer,
                stuck_overflow=float(sum(p.over for p in over if _stuck(p))),
                **getattr(plan, "diagnostics", {}))
