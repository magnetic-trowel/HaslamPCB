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
VIA_COST * (1 + the overuse its keep-out disc adds to the used portals around it). Capacity is per group: a
portal, or a chain of collinear portals joined at open (cell-grid) vertices, which together span one wall-to-wall
gap. A via site is exclusive: it blocks the sites within one via pitch.

Negotiation (PathFinder). Pass 0 at k = K0; then up to `rounds` rounds that raise history on overfull groups and
re-route every band through one (or with a via next to one) or with a conflict, k and CROSS doubling per round.

Taut path. Each portal is split into lanes, one per pass in its order (packed by width + clearance, the slack
shared evenly), so lanes of neighbours never overlap and taut paths keep the planned order. Each leg is
string-pulled (funnel algorithm) through the pad wall it leaves, its lanes and the pad wall it reaches.

Warm start (`plan(design, prev)`). A plan carries `memory`: per band and leg, each gap it passes as the gap's two
wall points tied to the bodies they belong to (body-local coordinates; board points for the edge and open space)
plus the band's lane centre as a fraction across it, and its vias (where they stand, and tied to the nearest
body). The next plan rebuilds every gate at the new poses, threads the polyline through the new mesh (portal chain
and side from geometry; order in each portal by position, ties by the old order) and keeps the band if the line
stays in free space and starts and ends at its pads or vias. It cannot carry over a band whose line now crosses a
wall (a body moved across it, a gap closed), whose via has lost its room on some layer, or a net whose needs
changed (pads served by a pour, bonded or loose differ): those are dirty and searched again. Kept bands that the
move gave new crossings or clearly more overflow (OVER_TOL, OVER_REL) are searched again too; everything else
holds its slots, and later searches route around it. Same poses give the same plan.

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
the two wall points that limit each (owner body, board point), capacity, load and the bands through it.

Ground hook. `design.ground_field(layer, xs, ys)` (prices >= 0) replaces plane_cost: other nets' steps cost
length * (1 + field at the triangle's centroid); `design.ground_keep` [(layer, polygon)] closes the portals and
via sites inside those areas to other nets (approximation of a wall: a pad of another net inside one can still
start there). `plan.portal_free(layer)` gives the width left per portal for the ground module. The other ground
hooks (haslam.elastic.grounds lists them all) read here: ground_update (start of every plan), ground_via_cost,
ground_dir, ground_served / ground_tree / ground_conns (_plan_nets), ground_band (a band's own width, tension, rank:
rank leads the band order), ground_dirty (bands searched again).
"""
from __future__ import annotations

import math

import numpy as np
import shapely
import shapely.ops
from numba import njit
from scipy.spatial import cKDTree
from shapely.geometry import LineString

from . import mesh as meshmod
from .mesh import _seg_dist
from .model import Band, Plan, Portal, Push, ViaSite

VIA_COST = 3.0      # via as a length equivalent, mm
K0 = 0.5            # present-congestion factor of pass 0, doubles each round
NECK_REACH = 2.0    # mm from a pad within which the drawer may neck a band down to NetSpec.neck
GUIDE = 0.6         # step-cost factor near a dirty band's previous route: re-searched bands keep their topology
HIST = 0.5          # history added per round to an overfull portal (plus its relative overuse)
KFIT = 4.0          # price of a band wider than a portal on its own
CROSS = 50.0        # same-layer crossing with another net, mm equivalent (> a via pair and its detour); doubles
                    # per round: a big price from the start would make every forced crossing search the whole board
CROSS_MAX = 4 * CROSS
K_MAX = 16.0
MAXPOP = 6000       # search work cap (closed states) per band: forced conflicts would otherwise sweep the board
OVER_TOL = 1.0      # mm: overflow a kept band may gain from a body move before it is searched again ...
OVER_REL = 0.5      # ... or this share of what it had, whichever is more (a move changes every gap a little)
BOND_TREE = 200     # pins of one net above which _bonded_groups finds overlaps with a spatial tree
TREE_CACHE = 30     # pin groups above which _tree computes the closest pair of every two groups once
STUB_REACH = 3.0    # mm: a plane pad farther than this from a pour it could drop a via into joins by a band
REROUTES = 4        # at most this many re-routes per band over all rounds (on average)
WARM_ROUNDS = True  # negotiate dirty and hurt bands again after a warm start (kept bands never move)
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
    return shapely.union_all(gs) if gs else None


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
        # via price of other nets' bands (a hop onto a plane layer is two of them)
        self.via_cost_other = float(getattr(design, "ground_via_cost", None) or VIA_COST)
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
        """`design.ground_keep` [(layer, polygon)]: regions other nets may not enter. Portals touching one are closed
        to them (keep_mask), and so are via sites inside one on any layer (keep_sites)."""
        self.keep_mask, self.keep_sites = None, None
        keep = getattr(design, "ground_keep", None)
        if not keep or not self.P:
            return
        mask = np.zeros(self.P, bool)
        sites = np.zeros(len(self.vxy), bool)
        for li, (L, M) in enumerate(zip(self.layers, self.meshes)):
            polys = [poly for lay, poly in keep if lay == L]
            if not polys or not M.n_portals:
                continue
            area = shapely.union_all(polys)
            segs = shapely.linestrings(np.stack([M.pa, M.pb], axis=1))
            mask[self.off[li]:self.off[li + 1]] = shapely.intersects(segs, area)
            if len(self.vxy):
                sites |= shapely.intersects_xy(area, self.vxy[:, 0], self.vxy[:, 1])
        self.keep_mask, self.keep_sites = mask, sites

    def _groups(self, design):
        """Capacity groups. A portal with an end in open space (a cell-grid vertex) is only a piece of the
        wall-to-wall gap along its line: collinear portals joined at open vertices form one chain whose capacity is
        their summed length. Every other portal is its own group."""
        P = self.P
        parent = np.arange(P)

        def find(i):
            while parent[i] != i:
                parent[i] = parent[parent[i]]
                i = parent[i]
            return i

        geo = np.hypot(*(self.pb - self.pa).T) if P else np.zeros(0)
        for li, M in enumerate(self.meshes):
            off = self.off[li]
            inc = {}
            for j in range(M.n_portals):
                for v, o in ((M.pva[j], M.owner_a[j]), (M.pvb[j], M.owner_b[j])):
                    if o == meshmod.OPEN:
                        inc.setdefault(int(v), []).append(j)
            for v, js in inc.items():
                for x in range(len(js)):
                    for y in range(x + 1, len(js)):
                        a, b = js[x], js[y]
                        da = M.pb[a] - M.pa[a]
                        db = M.pb[b] - M.pa[b]
                        cr = abs(da[0] * db[1] - da[1] * db[0])
                        if cr <= 1e-6 * (geo[off + a] * geo[off + b] + 1e-12):
                            parent[find(off + a)] = find(off + b)
        roots = np.array([find(i) for i in range(P)], np.int64) if P else np.zeros(0, np.int64)
        uniq, grp = np.unique(roots, return_inverse=True)
        self.grp = grp.astype(np.int64)
        self.G = len(uniq)
        size = np.bincount(self.grp, minlength=self.G)
        gsum = np.bincount(self.grp, weights=geo, minlength=self.G)
        cap = gsum + design.min_clearance + design.min_width
        single = size[self.grp] == 1
        cap_single = np.zeros(self.G)
        cap_single[self.grp[single]] = self.plen[single]
        self.gcap = np.where(size == 1, cap_single, cap)
        self.ghard = np.zeros(self.G, bool)
        self.ghard[self.grp[single]] = self.hard[single]
        self.gshare = np.where(single, 1.0, geo / np.maximum(gsum[self.grp], 1e-12))
        self.gmembers = {int(gi): np.nonzero(self.grp == gi)[0] for gi in np.nonzero(size > 1)[0]}

    def _build_reach(self, design):
        """Per via site the portals (every layer) passing within its keep-out disc (largest via asked + margin),
        with the stretch of each the disc covers: CSR vr_ptr / vr_p / vr_cut."""
        V = len(self.vxy)
        rho = max((_via_dims(design, n)[0] for n in design.nets.values()), default=0.6) / 2 + meshmod.margin(design)
        ps_all, cut_all, ptr = [], [], [0]
        if self.P and V:
            tree = cKDTree(self.mid)
            half = float(np.max(np.hypot(*(self.pb - self.pa).T)) / 2)
            cand = tree.query_ball_point(self.vxy, rho + half)
            for v in range(V):
                ps = np.array(sorted(cand[v]), np.int64)
                if len(ps):
                    d = _seg_dist(np.repeat(self.vxy[v][None, :], len(ps), 0), self.pa[ps], self.pb[ps])
                    ok = d < rho
                    ps_all.append(ps[ok])
                    cut_all.append(2.0 * np.sqrt(rho * rho - d[ok] ** 2))
                    ptr.append(ptr[-1] + int(ok.sum()))
                else:
                    ptr.append(ptr[-1])
        else:
            ptr += [0] * V
        self.vr_ptr = np.array(ptr, np.int64)
        self.vr_p = np.concatenate(ps_all).astype(np.int64) if ps_all else np.zeros(0, np.int64)
        self.vr_cut = np.concatenate(cut_all).astype(float) if cut_all else np.zeros(0)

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
           guide):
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
            for j in range(nq + 1):
                yx, yy = _frac_pt(pa, pb, q, (2.0 * j + 1.0) / (2.0 * nq + 2.0))
                nc = _ncross(t, wx, wy, yx, yy, net, chords, cn, cxy, tvnet)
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
                 + via_cost * (1.0 + _via_price(v, vr_ptr, vr_p, vr_cut, plen, load, hist, k, pn, grp)))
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
                for j in range(nq + 1):
                    node = 2 * (soff[q] + j) + s2
                    if closed[node]:
                        continue
                    yx, yy = _frac_pt(pa, pb, q, (2.0 * j + 1.0) / (2.0 * nq + 2.0))
                    nc = _ncross(t, X0, X1, yx, yy, net, chords, cn, cxy, tvnet)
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
                         + via_cost * (1.0 + _via_price(v, vr_ptr, vr_p, vr_cut, plen, load, hist, k, pn, grp)))
                    if c < g[node]:
                        g[node] = c
                        parent[node] = u
                        cx[node] = cx[u] + nc
                        hk, hv, n = _hpush(hk, hv, n, c + hscale * math.hypot(vxy[v, 0] - bx, vxy[v, 1] - by),
                                           node)
    return best, last, aux, bestcx, parent, sp, si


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
        pins = list(net.pins)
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
    """A band's tension: its own (a ground scheme's band) or its net's."""
    return design.nets[band.net].tension if band.tension is None else band.tension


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


def _gate_point(design, ga, gb, t):
    pa_, pb_ = np.asarray(_from_anchor(design, ga)), np.asarray(_from_anchor(design, gb))
    q = pa_ + t * (pb_ - pa_)
    return (float(q[0]), float(q[1]))


# ---- planner ---------------------------------------------------------------------------------------------------

class _Planner:
    def __init__(self, design, bands, extra_sites=None):
        self.d = design
        self.meshes = {L: meshmod.build(design, L) for L in design.layers}
        g = self.g = _Graph(design, self.meshes, extra_sites)
        self.bands = bands
        self.load = np.zeros(g.G)          # per capacity group (a portal, or a chain of open portals)
        self.hist = np.zeros(g.G)
        self.vblock = np.zeros(len(g.vxy), np.int64)
        self.w0, self.c0 = design.min_width, design.min_clearance
        self.m = meshmod.margin(design)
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
        self.guide_of = {}
        self.why = {}                      # warm start: why carried bands could not be kept (counts)
        self._pcache = {}
        self._feet = {}
        self.stub_goal = {}
        self.vpadnet = self._site_pad_nets(design, net_ids)
        self._raw = [None] * len(bands)     # per band: (legs, via ids, crossings [(p, gap, side)], chord tris)
        self.cross = np.zeros(len(bands), np.int64)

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
        if bp not in self._ends:
            b = self.d.bodies[bp[0]]
            out = []
            for L in self.d.pad_layers(b, b.pads[bp[1]]):
                if L not in self.meshes:
                    continue
                li = self.g.layers.index(L)
                for t, seg in self.meshes[L].entries(*bp):
                    out.append((int(t + self.g.toff[li]), seg, self._wall_id(seg)))
            self._ends[bp] = out
        return self._ends[bp]

    def _wall_id(self, seg):
        key = (round(seg[0][0], 7), round(seg[0][1], 7), round(seg[1][0], 7), round(seg[1][1], 7))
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
        ten = max(0.25, net.tension if band.tension is None else band.tension)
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
        if g.keep_mask is not None and band.net not in g.ground_nets:
            guide[g.keep_mask] = -1.0                 # ground arteries: closed to other nets
            if g.keep_sites is not None:
                vpadnet = np.where(g.keep_sites, -2, vpadnet)
        tfac = g.tfac if band.net not in g.ground_nets else g.tfac_ground
        vcost = g.via_cost_other if band.net not in g.ground_nets else VIA_COST
        pa = np.array(d.pad_point(*band.a))
        stub = band.a == band.b
        starts = self.ends(band.a)
        goals = [] if stub else self.ends(band.b)
        pb = pa if stub else np.array(d.pad_point(*band.b))
        if not starts or (not stub and not goals):
            return False if sleeve is not None else self._unrouted(bi, pa, pb)
        gmap = np.full(g.T, -1, np.int64)
        gw = np.zeros((max(1, len(goals)), 2))
        for j, (t, _seg, wid) in enumerate(goals):
            gmap[t] = j
            gw[j] = self.fixed[wid]
        st_tri = np.array([t for t, _s, _w in starts], np.int64)
        st_wall = np.array([self.fixed[w] for _t, _s, w in starts], float).reshape(-1, 2)
        # the heuristic must stay below the cheapest step: guided portals cost GUIDE per mm
        hs = 0.0 if stub else g.hscale * (GUIDE if bi in self.guide_of and sleeve is None else 1.0)
        best, last, aux, ncr, parent, sp, si = _astar(
            g.pa, g.pb, g.grp, g.gcap, g.ghard, g.ptri, g.tport, tfac, g.tdx, g.tdy, g.vxy, g.vroom, g.vhost, g.tv_ptr,
            g.tv_idx, g.vr_ptr, g.vr_p, g.vr_cut, self.load, self.hist, self.vblock, vpadnet, self.pband, self.pn,
            self.chords, self.cn, self.cxy, self.fixed, self.tvnet,
            self.foot(bi), k / ten, pen, int(self.band_net[bi]), need, pa[0], pa[1], pb[0], pb[1], st_tri, st_wall, gmap, gw,
            stub, hs, vcost, MAXPOP if maxpop is None else maxpop, guide)
        if last == -1 and sleeve is not None:
            return False
        if last == -1 and pen > 0.0:
            # nothing found within the work cap: route ignoring conflicts, without a cap, and let them count
            return self.route(bi, k, 0.0, 1 << 40)
        if last == -1:
            return self._unrouted(bi, pa, pb)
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

    def _unrouted(self, bi, pa, pb):
        band = self.bands[bi]
        b = self.d.bodies[band.a[0]]
        L = self.d.pad_layers(b, b.pads[band.a[1]])[0]
        band.legs, band.vias = [], []
        self._raw[bi] = None
        band.path = [(L, [tuple(map(float, pa)), tuple(map(float, pb))])]
        band.length = float(np.hypot(*(pa - pb)))
        band.routed = False
        self.cross[bi] = 0
        return band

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
                dist = _seg_dist(np.tile([cx, cy], (g.P, 1)), g.pa, g.pb) - r
                wid[dist <= NECK_REACH] = neck
        f = np.maximum(wid + ceff, 0.0)
        self._feet[bi] = f
        return f

    def _commit(self, bi, legs, vias, keys=None):
        g = self.g
        net = int(self.band_net[bi])
        tris, toks = [], []
        done = {}                     # portal -> gaps (as the search saw them) this band was already put in
        for li, cross, t0, start, end in legs:
            tk = []
            for p, i, _s in cross:
                tok = bi * _TOK + sum(len(x) for x in toks) + len(tk)
                if keys is not None:
                    # carried-over band: its place is where its key sorts among those already in the portal
                    key = keys[sum(len(x) for x in toks) + len(tk)]
                    row = self.pband[p, :self.pn[p]]
                    self._insert(p, sum(1 for t in row if _before(self._tokkey.get(int(t), _LAST), key)), tok)
                    self._tokkey[tok] = key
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
                self.load[g.grp[p]] += self._foot(bi, p)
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

    def _tv_update(self, t):
        users = self._tvias.get(t, [])
        nets = {n for _b, n in users}
        self.tvnet[t] = -1 if not nets else (nets.pop() if len(nets) == 1 else -2)
        self.tvband[t] = users[0][0] if users else -1

    def remove(self, bi):
        raw = self._raw[bi]
        if raw is None:
            return
        legs, vias, tris, _toks = raw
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
                self.load[self.g.grp[p]] -= self._foot(bi, p)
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
            out.append(dict(layer=g.layers[li],
                            a=(int(M.owner_a[j]), (float(M.wit_a[j, 0]), float(M.wit_a[j, 1]))),
                            b=(int(M.owner_b[j]), (float(M.wit_b[j, 0]), float(M.wit_b[j, 1]))),
                            capacity=float(ln), load=float(ld), over=float(ld - ln),
                            bands=sorted(thru.get(worst, ())), portals=sorted(int(q) for q in ps), portal=int(worst)))
        out.sort(key=lambda x: -x["over"])
        return dict(list=out, capped=capped)

    def untangle(self, passes=4):
        """Repair the orders of carried bands. Two bands that run side by side through a row of portals must keep
        one order along the whole run; after a move their positions can drift and flip somewhere inside it,
        which the sketch reads as a crossing. For each crossing of two portal-to-portal chords, try making the
        pair's order along their shared run equal to its order at the run's first or its last portal, and keep
        the better when it lowers the total of real crossings. Returns the number of repairs kept."""
        g = self.g
        repairs = 0

        def chain(bi):
            raw = self._raw[bi]
            return [] if raw is None else [p for lg in raw[0] for p, _i, _s in lg[1]]

        def slot(p, bi):
            ks = [k for k in range(int(self.pn[p])) if int(self.pband[p, k]) // _TOK == bi]
            return ks[0] if len(ks) == 1 else None

        def touch(ps):
            ts = np.unique(np.concatenate([g.ptri[np.asarray(ps, np.int64)].ravel()]))
            _refresh(ts.astype(np.int64), self.chords, self.cn, self.cxy, g.pa, g.pb, self.pband, self.pn,
                     self.fixed)

        for _ in range(passes):
            total = int(self.count_crossings(False).sum())
            if total == 0:
                break
            pairs = set()
            for t in range(g.T):
                m = int(self.cn[t])
                for r in range(m):
                    for s2 in range(r + 1, m):
                        a, b = self.chords[t, r], self.chords[t, s2]
                        if a[1] == b[1] or a[2] < 0 or a[4] < 0 or b[2] < 0 or b[4] < 0:
                            continue
                        if _proper(*self.cxy[t, r], *self.cxy[t, s2]):
                            shared = {int(a[3]), int(a[5])} & {int(b[3]), int(b[5])}
                            if shared:
                                pairs.add((int(a[0]), int(b[0]), min(shared)))
            changed = False
            for x, y, p0 in sorted(pairs):
                cx = chain(x)
                cy = set(chain(y))
                if p0 not in cx:
                    continue
                k0 = cx.index(p0)
                lo = k0
                while lo > 0 and cx[lo - 1] in cy:
                    lo -= 1
                hi = k0
                while hi + 1 < len(cx) and cx[hi + 1] in cy:
                    hi += 1
                run = [p for p in cx[lo:hi + 1] if slot(p, x) is not None and slot(p, y) is not None]
                if not run:
                    continue
                saved = {p: self.pband[p, :self.pn[p]].copy() for p in run}
                best = (total, None)
                # one order for the whole run: as at its first portal, as at its last, or (a run of one: where
                # the two part) the other way round
                refs = [(run[0], False), (run[-1], False)] if len(run) > 1 else [(run[0], True)]
                for ref, flip in refs:
                    want = (slot(ref, x) < slot(ref, y)) != flip
                    for p in run:
                        ix, iy = slot(p, x), slot(p, y)
                        if (ix < iy) != want:
                            self.pband[p, ix], self.pband[p, iy] = self.pband[p, iy], self.pband[p, ix]
                    touch(run)
                    now = int(self.count_crossings(False).sum())
                    if now < best[0]:
                        best = (now, {p: self.pband[p, :self.pn[p]].copy() for p in run})
                    for p in run:
                        self.pband[p, :self.pn[p]] = saved[p]
                    touch(run)
                if best[1] is not None:
                    for p, row in best[1].items():
                        self.pband[p, :self.pn[p]] = row
                    touch(run)
                    total = best[0]
                    repairs += 1
                    changed = True
            if not changed:
                break
        return repairs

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
        order."""
        g = self.g
        n = int(self.pn[p])
        row = [int(x) // _TOK for x in self.pband[p, :n]]
        toks = list(self.pband[p, :n])
        m = toks.index(tok) if tok in toks else 0
        a, b = g.pa[p], g.pb[p]
        L = float(np.hypot(*(b - a)))
        if L <= 0.0:
            return a, a
        u = (b - a) / L
        cursor, centre = -self.m, 0.0
        for j, bj in enumerate(row):
            cursor += self.band_c[bj]
            if j == m:
                centre = cursor + self.band_w[bj] / 2
            cursor += self.band_w[bj]
        slack = L + self.m - (cursor + max(self.c0, self.band_c[row[-1]] if row else self.c0))
        if slack >= 0.0:
            lo, hi = centre + slack * m / n, centre + slack * (m + 1) / n
        else:
            lo = hi = L * (m + 0.5) / max(n, 1)
        lo, hi = min(max(lo, 0.0), L), min(max(hi, 0.0), L)
        return a + u * lo, a + u * hi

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
            pts = [_from_anchor(d, s_anchor)] + [_gate_point(d, ga, gb, t) for ga, gb, t, _m in gates]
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
            for f in (0.0, 0.5, 0.9, 0.99):
                q = pts[k] + f * (pts[nb] - pts[k])
                if M.locate(q[0], q[1]) >= 0:
                    pts[k] = q
                    break
        line = LineString(pts)
        cum = np.concatenate([[0.0], np.cumsum(np.hypot(*np.diff(np.asarray(pts), axis=0).T))])
        if line.length <= 1e-9 or len(M.tris) == 0:
            return "degenerate line"
        segs, tree = self._segs(li)
        hits = []
        if tree is not None:
            ids = tree.query(line, predicate="intersects")
            for j, geo in zip(ids, shapely.intersection(line, segs[ids])):
                if geo.geom_type not in ("Point", "MultiPoint"):
                    return "runs along a portal"
                for q in shapely.get_coordinates(geo):
                    sl = line.project(shapely.Point(q))
                    ab = M.pb[j] - M.pa[j]
                    L2 = float(ab @ ab)
                    pos = float((q - M.pa[j]) @ ab / L2) if L2 > 0 else 0.5
                    hits.append((sl, int(j), pos))
        hits.sort()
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
            pts += [_gate_point(d, ga, gb, t) for ga, gb, t, _m in gates]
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
        band.length = length + VIA_COST * len(vias)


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
    rides with the bodies and is threaded through the new mesh. Only bands that no longer thread (dirty), and
    bands whose crossings or overflow got worse than in `prev`, are searched again, against the kept ones. Same
    poses give the same plan."""
    mem = None if fresh or prev is None else getattr(prev, "memory", None)
    upd = getattr(design, "ground_update", None)        # ground hook: prices and keep-outs at these poses
    if upd is not None:
        upd(design, prev)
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
        bands.append(Band(name, a, b, design.nets[name].width))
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
                                                     bands[i].a == bands[i].b, int(tie[i])))
    kept, dirty, repulled = set(), [], set()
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
            else:
                known.append((prev_rank.get(hit[0], hit[0]), i, hit[1]))
        unthreaded = []
        for _r, i, e in sorted(known, key=lambda x: (x[0], x[1])):
            base_cross[i], base_over[i] = e["cross"], e["over"]
            if pl.warm(i, e):
                kept.add(i)
            else:
                unthreaded.append((i, e))
        # the rest keep their topology: re-pulled inside the sleeve around their old route, through their old vias
        # (or ones close by), after every exactly kept band holds its slots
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

        # the rest keep their topology: re-pulled inside the sleeve around their old route, through their old vias
        # (or ones close by), after every exactly kept band holds its slots
        for i, _e in unthreaded:
            r = repull(i, K0)
            if r is True:
                repulled.add(i)
            else:
                give_up(i, r)
        swaps = pl.untangle()
        if swaps:
            pl.why["orders repaired"] = swaps
        # kept bands the move itself made worse (new conflicts, more overflow) are re-pulled too, now with
        # congestion priced; only those that cannot keep their topology join the dirty ones
        cross0, over0 = pl.count_crossings(), pl.overuse()
        hurt = [i for i in sorted(kept | repulled, key=order.index)
                if cross0[i] > base_cross[i]
                or pl.band_over(i, over0) > base_over[i] + max(OVER_TOL, OVER_REL * base_over[i])]
        # all of them leave first, so two bands that now cross can both find their places again
        info = {}
        for i in hurt:
            why = "more conflicts" if cross0[i] > base_cross[i] else "more overflow"
            pl.why["hurt: " + why] = pl.why.get("hurt: " + why, 0) + 1
            info[i] = (why, i in kept, int(cross0[i]), pl.band_over(i, over0))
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
        dirty.sort(key=order.index)
        hurt = []
        movable = set(dirty) | set(hurt)
        todo = [i for i in order if i in movable]
    else:
        movable = set(range(len(bands)))
        todo = order
    rerouted = set(todo) | freed
    # a warm round must not add crossings: its searches price them at the cap from the start
    pen0 = CROSS if mem is None else CROSS_MAX
    for i in todo:
        pl.route(i, K0, pen0)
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
        pen = min(pen * 2.0, CROSS_MAX)
        for i in redo:
            pl.remove(i)
            pl.route(i, k, pen)
            rerouted.add(i)
            kept.discard(i)
            repulled.discard(i)
        k = min(k * 2.0, K_MAX)
    for i in range(len(bands)):
        pl.finish(i)
    figures = [pl.reported(p) for p in range(g.P)]
    gaps = pl.physical_gaps(figures)
    portals = []
    for li, L in enumerate(g.layers):
        M = g.meshes[li]
        for j in range(M.n_portals):
            p = g.off[li] + j
            ln, ld = figures[p]
            if p in gaps["capped"]:
                ld = min(ld, ln)          # a parallel cross-section of a gap counted once (at its worst portal)
            portals.append(Portal(L, (float(M.pa[j, 0]), float(M.pa[j, 1])), (float(M.pb[j, 0]), float(M.pb[j, 1])),
                                  int(M.owner_a[j]), int(M.owner_b[j]), ln, ld))
    out = Plan(portals=portals, bands=bands, meshes=pl.meshes)
    out.overfull = lambda _g=gaps["list"]: [dict(x) for x in _g]
    # model.Plan has no diagnostics or memory field yet: carried as attributes, read by summary() and plan()
    out.diagnostics = dict(pour_served=served, conflicts=int(pl.count_crossings().sum()) // 2,
                           kept=len(kept), repulled=len(repulled), rerouted=len(rerouted), dirty=len(dirty),
                           dirty_why=dict(pl.why))
    out.portal_offset = {L: int(g.off[li]) for li, L in enumerate(g.layers)}
    out.portal_free = lambda layer, _p=out: portal_free(_p, layer)
    out.memory = pl.memory(order)
    out.memory["sigs"] = sig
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
