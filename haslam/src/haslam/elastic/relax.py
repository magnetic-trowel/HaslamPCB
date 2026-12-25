# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Body poses: seed from connectivity, then relax under band tension, pressure, overlap and containment.

Method. Each movable body has variables (x, y, u) with u = theta (radians) x the body's radius, so a turn and a slide
of the same size cost alike. One energy with an analytic gradient is minimised by L-BFGS in stages; between stages
the overlap weight grows (bodies pass through each other early, are apart at the end), spanning trees are rebuilt
and discrete escapes (turn 90/180/270 or to another allowed angle, swap two bodies of one outline) are kept when the
energy drops. All terms act on points that ride the bodies (pads, contact points, push points), so forces give torque.

Terms
    tension      weight x length per connection. Without a plan: a spanning tree of each net's pads, rebuilt per
                 stage. With a plan: each band's taut path with its interior held fixed; only the end segments follow
                 the pads, so the force at a pad is the tangent towards the path's next point.
    pressure     K_PUSH x max(0, wanted - current)^2 per Push, current measured along the original pa->pb direction.
    overlap      weight x depth^2 per touching pair of convex pieces (separating-axis depth, `margin` included);
                 outlines of bodies sharing a side; copper of different nets on a shared layer, kept the wider of the
                 margin and its clearance apart (only pieces that can come that close while the outlines are apart:
                 through copper, and lands less than half a clearance inside their outline); rule areas a body
                 carries against the other bodies' outlines or pads.
    containment  weight x distance^2 of outline corners outside the outline (shrunk by edge_clearance); cut-outs and
                 footprint keep-outs are fixed convex pieces in the overlap term.
    physics      only with `design.physics` (haslam.elastic.physics.attach): place_terms structures as
                 - tension: a structure's connections pull with a weight from its utilisation u (replaces x3);
                 - keep-aways: Huber hinges (K_KEEP) holding coupling victims off their aggressor's terminals;
                 - protection order: hinge connector -> protector -> protected part (K_ORDER);
                 - intent near / keep_away relations: hinges weighted by the relation's strength (K_REL);
                 - forces: the drive terms' finite-difference gradient on the bodies of over-budget structures,
                   refreshed every PHYS_EVERY steps, capped at PHYS_FMAX per body;
                 - escapes and the seed's best-of-angles priced with Terms.delta (mm per unit cost: physics.weight).
                 Every physics force stays below the standing gaps' constant force, and small-step rounds scale them
                 by PHYS_STEP: the plan's room wins over physics pulls.

Seed: the quadratic placement is spread by local density (target SEED_DENSITY of part outline area per local area,
ePlace-style overflow stop), not over the whole board: free board area stays free, and the plan's gaps open what the
routing needs. Legality repair jumps (`_relocate`) sample spots within RELOCATE_MM of the body, not anywhere, for the same reason.

Looks. ANGLE_GRID (opt-in): free single parts turn only to multiples of the grid (Body.angles, from the seed on).
INLINE (on): two-pad series parts (`inline_parts`) are pulled onto the line through their two far pins (K_INLINE, in the
second half of the seed stages and in small steps) and then put exactly on it where that adds no overlap and no
physics cost (`_inline_snap`).

Approximations: convex pieces are conservative hulls (a non-convex outline is split into convex parts); the overlap
gradient ignores the turn of the separating axis; containment tests corners and edge midpoints only (a body edge can
clip a reflex corner of the board); `legal` is the exact check.
"""
from __future__ import annotations

import math
import zlib
import time

import numpy as np

from haslam import budget
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import minimum_spanning_tree
from scipy.sparse.linalg import spsolve
from scipy.spatial import cKDTree
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import nearest_points, unary_union

from .model import ALL, Design, Plan

PLANE_W = 0.1      # length weight of a pour-served net: its pads join the pour locally, distance barely matters
K_PUSH = 20.0      # pressure stiffness, energy per mm^2 of missing gap: well above unit tension per mm
K_GAP = 200.0      # standing-gap stiffness: a few nets pulling (~5 per mm) leave the gap ~0.01 mm short
GAP_HUBER = 0.25   # mm: beyond this shortfall a gap pulls with a constant force (2 K_GAP GAP_HUBER = 100), so a
                   # gap needing millimetres cannot drive bodies into each other (W_STEP x margin overlap beats it)
W_STEP = 2000.0    # overlap weight of a small step: the board is legal before it and must stay so throughout
W_REF = 100.0      # overlap / containment weight that `energy` reports with
EPS_LEN = 0.05     # mm, smooths |d| so a zero-length connection still has a gradient
SLACK = 0.01       # mm kept from walls so the penalty's residual depth stays legal
MAX_V = 16         # vertices per convex piece
SUPPORT_TOL = 0.02  # mm: vertices this close to the extreme form the contact feature
# physics (design.physics, haslam.elastic.physics): soft terms, all below the standing gaps' constant force
K_KEEP = 20.0      # coupling keep-away stiffness per mm^2 short
KEEP_HUBER = 0.5   # mm: beyond this a keep-away pushes with a constant force 2 K_KEEP KEEP_HUBER = 20 (gaps: 100)
K_ORDER = 20.0     # protection-order hinge stiffness
ORDER_HUBER = 0.5
ORDER_MARGIN = 0.5  # mm, as the old annealer's protection-order margin
K_REL = 20.0       # intent near / keep_away stiffness per unit of the relation's weight (rel_w_<strength>)
REL_HUBER = 0.5
K_REGION = 500.0   # intent region keep-in: per mm^2 outside, per unit of the relation weight (required 10): as hard as overlap
PHYS_FMAX = 20.0   # cap of a body's finite-difference physics force (energy per mm)
PHYS_EVERY = 10    # FIRE iterations between finite-difference refreshes
JUMP_MM = (2.0, 5.0, 10.0)   # seed-phase escape jumps of the worst structures' bodies
JUMP_WL = float("inf")      # tension-weighted mm a jump may add to the wire (inf: no bound)
PHYS_STEP = 0.5    # physics scale in small-step rounds (trust): the plan's room comes first
# seed spread (seed): 'compact' spreads only as far as the target local density asks; 'board' fills the whole board
SEED_SPREAD = "compact"
SEED_DENSITY = 0.5   # target share of local area covered by part outlines (courtyards)
SEED_ESCAPE_MM = 10.0  # mm of track each connected pad's net needs to leave it (`_pin_room`): a 0.25 / 0.15 mm
                       # signal asks for 4 mm^2, a 2 mm power net for 21 mm^2, a via-served ground pad ~0.6 mm^2.
                       # Not a price but the seed's routing-demand estimate. Tried instead (2026-12-06, tag
                       # dead-end/elastic-rudy-seed-room): RUDY at a fixed point, each net's (width + clearance) x
                       # its spanning-tree length at the spread: about half this room on bme280-array / obd-solar
                       # and worse boards (bme280 opens 0 -> 2, physics 15 -> 29; obd-solar physics 412 -> 549,
                       # 3 seeds): a spanning tree undercounts what routing needs
SEED_PIN_AREA = None   # flat mm^2 per pad instead (round 1 measured 0 / 2 / 4: bme280-array signal opens 23 / 20 / 8)
SEED_TAU = 0.1       # density overflow at which the spreading stops (share of the movable area)
INLINE = True         # two-pad series parts pulled in line with their two far pins (`inline_parts`), after physics.
                      # Measured (4 boards x 3 seeds, 2026-12-05, against the same snapshot): collinear (<= 3 deg,
                      # <= 0.3 mm) 1 -> 10 of ~50 candidates; opens 2 -> 2; track +7 / +1 / -8 / +2 %, score level
K_INLINE = 5.0        # energy per mm^2 of a pad's distance to the line through the two far pins
INLINE_SNAP_MM = 2.0  # seed phase: an inline part may jump at most this far onto its line (`_inline_snap`)
INLINE_MAX_PINS = 3   # pins of each of its nets (a pull-up or test point beside the series part allowed)
INLINE_MIN_MM = 3.0   # far pins at least this far from the part (a long connection)
INLINE_OPP = 120.0    # degrees: the far pins roughly opposite
ANGLE_GRID = None     # degrees: free single parts turn only to multiples of it (e.g. 15, 22.5, 30, 45, 90); None free
SEED_PLAN_TRIES = 1   # seed-phase tries (perturbed seed + full relax) scored by a fresh plan (`relax`); 1 = off.
                      # Measured 4 tries (3 boards x 3 seeds): the unperturbed first try won 8 of 9 (bme280-array plan
                      # crossings 34/45/31 first, perturbed tries 33-92) at 2-4x the seed time: off
SEED_TRY_PHYS = 0.1   # a try may raise the physics drive by at most this share over the first
SEED_TRIES = 1        # seed tries scored by the ratsnest before relaxing (seed); 1 = the plain seed. Measured 6
                      # tries: bme280-array first-plan crossings 79/50/42 against 34/45/31 without: the pre-relax
                      # ratsnest does not predict the plan's crossings; off
SEED_TRY_SIGMA = 1.0  # perturbation of the quadratic solution in later tries, x the median part size
SEED_TRY_MM = 5.0     # ratsnest score: mm per crossing
RAT_MAX_PINS = 12     # nets counted by the ratsnest crossings (haslam.place.crossings.MAX_PINS)
UNTANGLE = True       # seed phase: the untangle pass after the legal relaxation (`_untangle`). Measured: bme280-array
                      # first-plan crossings 52/43/64 -> 34/45/31; with it its KiCad signal opens 0/0/0 (3 seeds)
UNTANGLE_MM = 2.0     # tension-weighted ratsnest mm one removed crossing may cost (haslam.place.crossings' x_mm)
UNTANGLE_S = 15.0     # seconds
UNTANGLE_SWEEPS = 6
_ALL_LAYERS = (1 << 62) - 1    # piece mask: every copper layer
RELOCATE_LOCAL = True          # _relocate tries spots near the stuck body (else anywhere on the board)
RELOCATE_MM = (1.0, 2.0, 4.0, 8.0, 16.0, 32.0)


# ---- geometry helpers ------------------------------------------------------------------------------------

def _polys(g):
    if g is None or g.is_empty:
        return []
    if g.geom_type == "Polygon":
        return [g]
    if hasattr(g, "geoms"):
        return [p for q in g.geoms for p in _polys(q)]
    return []


def _solid(g):
    """A geometry with area: lines, points and zero-area polygons get a thin buffer."""
    if g is None or g.is_empty:
        return None
    if not g.is_valid:
        g = g.buffer(0)
    if g.area < 1e-9:
        g = g.buffer(0.01)
    return None if g.is_empty else g


def _merge_convex(parts):
    """Greedy union of edge-sharing convex parts while the union stays convex (fewer pieces, same cover)."""
    parts = list(parts)
    if len(parts) > 150:
        return parts
    bounds = np.asarray([p.bounds for p in parts]).reshape(-1, 4)
    changed = True
    while changed:
        changed = False
        for i in range(len(parts)):
            lo_x, lo_y, hi_x, hi_y = bounds[i]
            rest = bounds[i + 1:]
            # A disjoint bounding box cannot share an edge. Recompute the
            # merged hull's bounds because the convexity tolerance allows growth.
            nearby = ((rest[:, 0] <= hi_x) & (rest[:, 1] <= hi_y) &
                      (rest[:, 2] >= lo_x) & (rest[:, 3] >= lo_y))
            for j in np.flatnonzero(nearby) + i + 1:
                a, b = parts[i], parts[j]
                if a.intersection(b).length <= 1e-9:
                    continue
                u = unary_union([a, b])
                hull = u.convex_hull
                if u.geom_type == "Polygon" and hull.area - u.area <= 1e-9 * max(1.0, u.area):
                    parts[i] = hull
                    del parts[j]
                    bounds[i] = hull.bounds
                    bounds = np.delete(bounds, j, axis=0)
                    changed = True
                    break
            if changed:
                break
    return parts


def _bound_verts(poly):
    """Vertices (<= MAX_V) of a convex polygon containing `poly`."""
    h = poly.convex_hull
    v = np.asarray(h.exterior.coords)[:-1]
    if len(v) > MAX_V:
        # simplify moves the boundary in by at most tol; the mitre buffer moves it back out, so the cover holds
        tol = 0.02
        h2 = h.simplify(tol).buffer(tol, join_style="mitre").convex_hull
        v = np.asarray(h2.exterior.coords)[:-1]
        if len(v) > MAX_V:
            v = np.asarray(h.minimum_rotated_rectangle.exterior.coords)[:-1]
    return v


def _convex_pieces(geom):
    """Conservative convex cover of a geometry: list of (k, 2) vertex arrays."""
    g = _solid(geom)
    if g is None:
        return []
    out = []
    for p in _polys(g):
        hull = p.convex_hull
        if p.area >= 0.97 * hull.area:
            out.append(_bound_verts(p))
            continue
        tris = [t for t in _polys(shapely.constrained_delaunay_triangles(p)) if t.area > 1e-12]
        for q in _merge_convex(tris) or [hull]:
            out.append(_bound_verts(q))
    return out


def _eff(geom, side):
    """Local geometry in the 'effective' frame: y mirrored for a back-side body, so board = R(theta) p + t."""
    return affinity.scale(geom, xfact=1, yfact=-1, origin=(0, 0)) if side == "B" else geom


def _eff_pts(pts, side):
    p = np.asarray(pts, float).reshape(-1, 2).copy()
    if side == "B":
        p[:, 1] = -p[:, 1]
    return p


def _tf(X, bi, loc):
    """Effective-local points -> board. X (N+1, 3) poses (x, y, theta rad); bi (n,) body; loc (n, 2) or (n, k, 2)."""
    th = X[bi, 2]
    c, s = np.cos(th), np.sin(th)
    if loc.ndim == 3:
        c, s = c[:, None], s[:, None]
        tx, ty = X[bi, 0][:, None], X[bi, 1][:, None]
    else:
        tx, ty = X[bi, 0], X[bi, 1]
    lx, ly = loc[..., 0], loc[..., 1]
    return np.stack([c * lx + s * ly + tx, -s * lx + c * ly + ty], axis=-1)


def _acc(G, X, bi, pts, g):
    """Add dE/dpoint (n, 2) at board points riding bodies bi to the pose gradient G (x, y, theta)."""
    n = G.shape[0]
    G[:, 0] += np.bincount(bi, g[:, 0], n)
    G[:, 1] += np.bincount(bi, g[:, 1], n)
    r = pts - X[bi, :2]
    # d(point)/d(theta) = (r_y, -r_x) for the KiCad rotation sense
    G[:, 2] += np.bincount(bi, g[:, 0] * r[:, 1] - g[:, 1] * r[:, 0], n)


class _Pieces:
    """Convex pieces padded to a common vertex count (padding repeats the last vertex)."""

    def __init__(self, items):
        # items: [(verts (k,2) eff-local or board for the world body, body, side mask, through flag)]
        self.n = len(items)
        K = max([len(v) for v, *_ in items], default=3)
        self.V = np.zeros((self.n, K, 2))
        self.valid = np.zeros((self.n, K), bool)
        self.body = np.array([b for _, b, *_ in items], int)
        self.mask = np.array([m for _, _, m, _ in items], int)
        self.through = np.array([t for *_, t in items], bool)
        self.area = np.zeros(self.n, bool)      # a rule area: keeps other bodies out, not other rule areas
        self.net = np.zeros(self.n, int)        # copper: net number, 0 = none
        self.clr = np.zeros(self.n)             # copper: clearance it asks for
        self.hole = np.zeros(self.n, bool)      # copper on every layer (it may not meet its own net's either)
        self.hgap = np.full(self.n, -np.inf)    # copper with a hole: _hole_gaps
        self.reach = 0.0                        # copper: the largest gap any pair keeps
        for i, (v, *_) in enumerate(items):
            k = len(v)
            self.V[i, :k] = v
            self.V[i, k:] = v[-1]
            self.valid[i, :k] = True
        self.c = (self.V * self.valid[..., None]).sum(1) / np.maximum(self.valid.sum(1), 1)[:, None]
        self.r = np.linalg.norm(self.V - self.c[:, None], axis=2).max(1) if self.n else np.zeros(0)


def _normals(V):
    E = np.roll(V, -1, axis=1) - V
    L = np.linalg.norm(E, axis=2)
    n = np.stack([-E[..., 1], E[..., 0]], -1) / np.maximum(L, 1e-12)[..., None]
    bad = L < 1e-9
    if bad.any():
        # padded (zero) edges reuse the first edge's normal: a duplicate axis is harmless
        n = np.where(bad[..., None], n[:, :1, :], n)
    return n


def _sat(VA, mA, VB, mB, margin, contacts=True):
    """Separating-axis penetration of convex pairs. Returns (hit index, depth, direction B should move, contact)."""
    axes = np.concatenate([_normals(VA), _normals(VB)], axis=1)
    PA = np.einsum("mad,mkd->mak", axes, VA)
    PB = np.einsum("mad,mkd->mak", axes, VB)
    minA, maxA, minB, maxB = PA.min(2), PA.max(2), PB.min(2), PB.max(2)
    o1, o2 = maxA - minB, maxB - minA
    o = np.minimum(o1, o2) + margin[:, None]
    ia = o.argmin(1)
    ar = np.arange(len(ia))
    depth = o[ar, ia]
    hit = np.nonzero(depth > 0)[0]
    if not contacts:
        return hit, depth[hit], None, None
    if len(hit) == 0:
        return hit, depth[hit], np.zeros((0, 2)), np.zeros((0, 2))
    ia, depth = ia[hit], depth[hit]
    n = axes[hit, ia]
    plus = o1[hit, ia] <= o2[hit, ia]
    pa, pb = PA[hit, ia], PB[hit, ia]
    selA = np.where(plus[:, None], pa >= maxA[hit, ia][:, None] - SUPPORT_TOL, pa <= minA[hit, ia][:, None] + SUPPORT_TOL)
    selB = np.where(plus[:, None], pb <= minB[hit, ia][:, None] + SUPPORT_TOL, pb >= maxB[hit, ia][:, None] - SUPPORT_TOL)
    selA &= mA[hit]
    selB &= mB[hit]
    cA = (VA[hit] * selA[..., None]).sum(1) / np.maximum(selA.sum(1), 1)[:, None]
    cB = (VB[hit] * selB[..., None]).sum(1) / np.maximum(selB.sum(1), 1)[:, None]
    d = n * np.where(plus, 1.0, -1.0)[:, None]
    return hit, depth, d, 0.5 * (cA + cB)


def _side_mask(body):
    return 3 if body.both_sides else (2 if body.side == "B" else 1)


def _keepout_mask(design, layers):
    if ALL in layers:
        return 3
    m = (1 if design.layers and design.layers[0] in layers else 0) | (2 if design.layers and design.layers[-1] in layers else 0)
    return m or 3


def _layer_mask(design, layers):
    """Bits of the copper layers (bit k: the k-th from the top; the outlines' two bits are the outer layers')."""
    if ALL in layers:
        return _ALL_LAYERS
    n = len(design.layers)
    bit = {ly: 1 if k == 0 else 2 if k == n - 1 else 2 << k for k, ly in enumerate(design.layers)}
    return sum(bit.get(ly, 0) for ly in set(layers))


def _body_mask(design, body, layers):
    """_layer_mask of layers named with the body on the front, at the side it is on."""
    if body.side == "B" and ALL not in layers:
        layers = [design.flip_layer(ly) for ly in layers if ly in design.layers]
    return _layer_mask(design, layers)


def _net_clearance(design, net):
    ns = design.nets.get(net)
    return max(ns.clearance if ns is not None else 0.0, design.min_clearance)


def _piece_clearance(design, p):
    """What a pad or a piece of module copper asks of other nets' copper: its own clearance or its net's."""
    return max(_net_clearance(design, p.net), getattr(p, "clearance", 0.0))


def _hole_gaps(design, body):
    """Per piece of the body's pads + copper: its half of the hole-to-hole distance less the ring around its hole, -inf
    without a hole. Two such pieces keep the sum of theirs apart, whatever their nets."""
    hr = getattr(design, "hole_rules", None) or {}
    half = max(hr.get("hole_to_hole_via") or 0.0, hr.get("hole_to_hole_pad") or 0.0) / 2
    drill = {s["copper"][0]: s["drill"] for s in getattr(body, "ground_slots", None) or []}
    for v in getattr(body, "module_vias", None) or []:
        k = next((k for k, c in enumerate(body.copper) if ALL in c.layers and k not in drill
                  and c.shape.centroid.distance(shapely.Point(v.x, v.y)) < v.drill / 2), None)
        if k is not None:
            drill[k] = v.drill
    out = []
    for p, d in [(p, p.drill) for p in body.pads] + [(c, drill.get(k, 0.0)) for k, c in enumerate(body.copper)]:
        s = _solid(p.shape) if d and half else None
        out.append(-math.inf if s is None else half - max(0.0, s.boundary.distance(s.centroid) - d / 2))
    return out


def _region(design, extra=0.0):
    o = design.outline
    if o is None or o.is_empty or o.area <= 0:
        return None
    r = o.buffer(-(design.edge_clearance + extra)) if design.edge_clearance + extra > 0 else o
    return None if r.is_empty else r


def _width_factor(w):
    return math.sqrt(max(w, 0.05) / 0.2)


# ---- the energy model --------------------------------------------------------------------------------------

class _Model:
    def __init__(self, design: Design, plan: Plan | None, pushes, margin: float, gaps=None):
        self.d = design
        self.plan = plan
        self.margin = margin
        B = design.bodies
        self.N = N = len(B)
        self.W = N                                       # index of the world (walls), a fixed body at the origin
        self.fixed = np.array([b.fixed for b in B] + [True], bool)
        self.X0 = np.zeros((N + 1, 3))
        for i, b in enumerate(B):
            self.X0[i] = (b.x, b.y, math.radians(b.theta))
        # pads: effective-local centres
        self.pad_loc = []
        for b in B:
            pts = [(p.shape.centroid.x, p.shape.centroid.y) if not p.shape.is_empty else (0.0, 0.0) for p in b.pads]
            self.pad_loc.append(_eff_pts(pts, b.side) if pts else np.zeros((0, 2)))
        # outline pieces of bodies + walls
        items, areas, self.radius = [], [], np.ones(N + 1)
        outl = []
        for i, b in enumerate(B):
            g = _solid(b.outline)
            if g is None:
                g = _solid(unary_union([p.shape for p in b.pads] + [c.shape for c in b.copper]))
            if g is None:
                g = Point(0, 0).buffer(0.1)
            g = _eff(g, b.side)
            outl.append(g)
            m = _side_mask(b)
            for v in _convex_pieces(g):
                items.append((v, i, m, False))
            for kp, kl, kinds in b.keepouts:
                if "footprints" in kinds:         # other bodies stay out of the rule area this one carries
                    for v in _convex_pieces(_eff(kp, b.side)):
                        areas.append((v, i, _body_mask(design, b, kl), False))
            env = np.asarray(g.envelope.exterior.coords) if g.envelope.geom_type == "Polygon" else np.zeros((1, 2))
            self.radius[i] = max(0.5, float(np.hypot(env[:, 0], env[:, 1]).max()))
        self.region = _region(design, SLACK)
        if self.region is not None:
            for p in _polys(self.region):
                for ring in p.interiors:
                    for v in _convex_pieces(Polygon(ring)):
                        items.append((v, self.W, 3, False))
        for kp, kl, kinds in design.keepouts:
            if "footprints" in set(kinds or ()):
                for v in _convex_pieces(_solid(kp).buffer(SLACK) if _solid(kp) is not None else None):
                    items.append((v, self.W, _keepout_mask(design, kl), False))
        self.O = _Pieces(items + areas)
        self.O.area[len(items):] = True
        # copper pieces, only when some can meet another body's copper before the outlines meet. `through` marks those
        # (one of them is in every pair tested): through copper, lands near or past their outline, walls
        cu, nets, clrs, area, hole, hgap = [], [], [], [], [], []

        def add(g, i, mask, near, net, clr, is_area=False, is_hole=False, gap=-math.inf):
            for v in _convex_pieces(g):
                hgap.append(gap)
                hole.append(is_hole)
                cu.append((v, i, mask, near))
                nets.append(net)
                clrs.append(clr)
                area.append(is_area)
        for i, b in enumerate(B):
            g = _solid(b.outline)
            for p, hg in zip(list(b.pads) + list(b.copper), _hole_gaps(design, b)):
                s = _solid(p.shape)
                if s is None:
                    continue
                t = ALL in p.layers
                c = _piece_clearance(design, p)
                near = t or g is None or not g.buffer(-c / 2, join_style="mitre").contains(s)
                add(_eff(s, b.side), i, 3 if t else _body_mask(design, b, p.layers), near, p.net, c, is_hole=t,
                    gap=hg)
            for kp, kl, kinds in b.keepouts:
                if "pads" in kinds:
                    add(_eff(kp, b.side), i, _body_mask(design, b, kl), True, "", 0.0, True)
        for g, net, ly in design.board_copper:
            add(g, self.W, _layer_mask(design, (ly,)), True, net, _net_clearance(design, net))
        for kp, kl, kinds in design.keepouts:
            if "pads" in kinds:
                add(kp, self.W, _layer_mask(design, kl), True, "", 0.0, True)
        self.C = None
        if any(near for *_, near in cu):
            self.C = _Pieces(cu)
            ids = {n: k for k, n in enumerate(sorted(set(nets)), 1)}
            self.C.net = np.array([ids[n] if n else 0 for n in nets], int)
            self.C.clr = np.array(clrs, float)
            self.C.area[:], self.C.hole[:], self.C.hgap[:] = area, hole, hgap
            self.C.reach = SLACK + max(float(self.C.clr.max()), 2 * float(self.C.hgap.max()))
        # containment points: outline piece corners and edge midpoints, plus copper corners outside the outline
        self.reg_ext = self.reg_bnd = None
        if self.region is not None:
            ob = (self.O.body < N) & ~self.O.area
            V, M = self.O.V[ob], self.O.valid[ob]
            mid = 0.5 * (V + np.roll(V, -1, axis=1))
            mm = M & np.roll(M, -1, axis=1)
            pts = np.concatenate([V[M], mid[mm]])
            bis = np.concatenate([np.repeat(self.O.body[ob], M.sum(1)), np.repeat(self.O.body[ob], mm.sum(1))])
            extra_p, extra_b = [], []
            for i, b in enumerate(B):
                for p in b.pads:
                    s = _solid(p.shape)
                    if s is not None and not outl[i].contains(_eff(s, b.side)):
                        for v in _convex_pieces(_eff(s, b.side)):
                            extra_p.append(v)
                            extra_b.append(np.full(len(v), i))
            if extra_p:
                pts = np.concatenate([pts] + extra_p)
                bis = np.concatenate([bis] + extra_b)
            self.cpt, self.cbi = pts, bis.astype(int)
            ext = unary_union([Polygon(p.exterior) for p in _polys(self.region)])
            self.reg_ext = ext
            self.reg_bnd = ext.boundary
            shapely.prepare(ext)
        # pushes: points converted to effective-local frames now, so they ride the bodies
        self.push = []
        for q in pushes or ():
            a = q.a if 0 <= q.a < N else self.W
            b = q.b if 0 <= q.b < N else self.W
            if a == b:
                continue
            pa, pb = np.asarray(q.pa, float), np.asarray(q.pb, float)
            la, lb = self._to_local(a, pa), self._to_local(b, pb)
            u = pb - pa
            d0 = float(np.linalg.norm(u))
            if d0 < 1e-9:
                u = self.X0[b, :2] - self.X0[a, :2] if a != self.W and b != self.W else np.array([1.0, 0.0])
                if np.linalg.norm(u) < 1e-9:
                    u = np.array([1.0, 0.0])
                u = u / np.linalg.norm(u)
            else:
                u = u / d0
            self.push.append((a, b, la, lb, u, d0 + float(q.mm)))
        if self.push:
            self.pa_b = np.array([p[0] for p in self.push])
            self.pb_b = np.array([p[1] for p in self.push])
            self.pa_l = np.array([p[2] for p in self.push])
            self.pb_l = np.array([p[3] for p in self.push])
            self.pu = np.array([p[4] for p in self.push])
            self.pwant = np.array([p[5] for p in self.push])
        self.gap = gaps.arrays(N) if gaps is not None and len(gaps) else None
        self.inline = None
        self.inline_on = False
        self.seg = None
        self.tension_scale = 1.0
        self.trust = None
        self._phys_init(design)

    # -- physics (haslam.elastic.physics): keep-aways, protection order, finite-difference forces --
    def _phys_init(self, design):
        ph = getattr(design, "physics", None)
        self.ph = ph
        self.phys_scale = 1.0
        self.phys_every = PHYS_EVERY
        self.keep = self.order = self.lin = self.rel = None
        self.lin_off = False
        self._lin_it = -10 ** 9
        if ph is None:
            return
        N = self.N
        if ph.on["keep"] and ph.keep:
            ks = [k for k in ph.keep if not (self.fixed[k[0]] and self.fixed[k[2]])]
            if ks:
                self.keep = (np.array([k[0] for k in ks], int), np.array([k[1] for k in ks], float).reshape(-1, 2),
                             np.array([k[2] for k in ks], int), np.array([k[3] for k in ks], float).reshape(-1, 2),
                             np.array([k[4] for k in ks], float))
        if ph.on["order"] and ph.order:
            rs = ph.order
            self.order = tuple(np.array([r[j][0] for r in rs], int) for j in range(3)) + \
                tuple(np.array([r[j][1] for r in rs], float).reshape(-1, 2) for j in range(3))
        rl = [r for r in (getattr(ph, "rel", None) or []) if not (self.fixed[r[0]] and self.fixed[r[2]])]
        if ph.on.get("relations") and rl:
            self.rel = (np.array([r[0] for r in rl], int), np.array([r[1] for r in rl], float).reshape(-1, 2),
                        np.array([r[2] for r in rl], int), np.array([r[3] for r in rl], float).reshape(-1, 2),
                        np.array([r[4] for r in rl], float), np.array([r[5] for r in rl], float),
                        np.array([r[6] for r in rl], float))
        self.regs = []
        if ph.on.get("relations"):
            for g, bs, w, _id in getattr(ph, "regions", None) or []:
                sel = np.isin(self.O.body, bs)
                if not sel.any():
                    continue
                V, M = self.O.V[sel], self.O.valid[sel]
                pts = V[M]
                bis = np.repeat(self.O.body[sel], M.sum(1))
                ext = g.buffer(-0.05) if g.buffer(-0.05).area > 0 else g.buffer(0)   # a hair inside: rounding
                shapely.prepare(ext)
                self.regs.append((ext, ext.boundary, pts, bis.astype(int), float(w)))
        if ph.on["fd"] and ph.weight:
            fb = [b for b in ph.fd_bodies() if b < N and not self.fixed[b]]
            self.lin_bodies = np.array(fb, int)
            if len(fb):
                self.lin = True

    def phys_lin(self, X):
        """Refresh the finite-difference physics forces at X (a linear term about X)."""
        if self.lin is None:
            return
        G = self.ph.gradient(self.d, X, list(self.lin_bodies), self.radius) * self.ph.weight
        f = np.linalg.norm(G[:, :2], axis=1)
        sc = np.minimum(1.0, PHYS_FMAX / np.maximum(f, 1e-12))
        G[:, :2] *= sc[:, None]
        R = self.radius[self.lin_bodies]
        G[:, 2] = np.clip(G[:, 2], -PHYS_FMAX * R, PHYS_FMAX * R)
        self.lin_g, self.lin_x = G, X[self.lin_bodies].copy()
        self._lin_it = getattr(self, "nit", 0)

    def _phys_eval(self, X, G, E):
        s = self.phys_scale
        e = 0.0
        if self.keep is not None:
            ab, al, bb, bl, need = self.keep
            Pa, Pb = _tf(X, ab, al), _tf(X, bb, bl)
            dv = Pb - Pa
            dist = np.sqrt((dv * dv).sum(1) + 1e-12)
            de = np.maximum(0.0, need - dist)
            h = KEEP_HUBER
            e += s * K_KEEP * float(np.where(de < h, de ** 2, h * (2 * de - h)).sum())
            if G is not None and de.any():
                g = (s * 2 * K_KEEP * np.minimum(de, h) / dist)[:, None] * dv
                if _keep_mode() != "local":
                    _acc(G, X, bb, Pb, -g)      # the first form pushed the aggressor's end too
                _acc(G, X, ab, Pa, g)
        if self.order is not None:
            cb, pb, tb, cl, pl, tl = self.order
            C, P, T = _tf(X, cb, cl), _tf(X, pb, pl), _tf(X, tb, tl)
            vcp, vtc, vtp = P - C, T - C, T - P
            dcp = np.sqrt((vcp * vcp).sum(1) + 1e-12)
            dtc = np.sqrt((vtc * vtc).sum(1) + 1e-12)
            dtp = np.sqrt((vtp * vtp).sum(1) + 1e-12)
            use_c = dtc <= dtp
            over = np.maximum(0.0, dcp + ORDER_MARGIN - np.minimum(dtc, dtp))
            h = ORDER_HUBER
            e += s * K_ORDER * float(np.where(over < h, over ** 2, h * (2 * over - h)).sum())
            if G is not None and over.any():
                k = s * 2 * K_ORDER * np.minimum(over, h)
                gcp = (k / dcp)[:, None] * vcp           # d dcp / d P; the connector end takes the opposite
                _acc(G, X, pb, P, gcp)
                _acc(G, X, cb, C, -gcp)
                # - min(dtc, dtp): the active pair
                gm = (k / np.where(use_c, dtc, dtp))[:, None] * np.where(use_c[:, None], vtc, vtp)
                _acc(G, X, tb, T, -gm)
                _acc(G, X, np.where(use_c, cb, pb), np.where(use_c[:, None], C, P), gm)
        if self.rel is not None:
            ab, al, bb, bl, t, sg, w = self.rel
            Pa, Pb = _tf(X, ab, al), _tf(X, bb, bl)
            dv = Pb - Pa
            dist = np.sqrt((dv * dv).sum(1) + 1e-12)
            over = np.maximum(0.0, sg * (dist - t))         # near: too far; keep_away: too close
            h = REL_HUBER
            e += s * K_REL * float((w * np.where(over < h, over ** 2, h * (2 * over - h))).sum())
            if G is not None and over.any():
                g = (s * 2 * K_REL * w * np.minimum(over, h) * sg / dist)[:, None] * dv
                _acc(G, X, bb, Pb, g)
                _acc(G, X, ab, Pa, -g)
        for ext, bnd, pts, bis, w in getattr(self, "regs", ()):
            P = _tf(X, bis, pts)
            out = ~shapely.contains_xy(ext, P[:, 0], P[:, 1])
            if out.any():
                Po = P[out]
                Q = shapely.get_coordinates(shapely.shortest_line(shapely.points(Po), bnd)).reshape(-1, 2, 2)[:, 1]
                v = Q - Po
                e += K_REGION * w * float((v * v).sum())       # a keep-in is not scaled down: the user's floor
                if G is not None:
                    _acc(G, X, bis[out], Po, -2 * K_REGION * w * v)
        if self.lin is not None and not self.lin_off and hasattr(self, "lin_g"):
            dX = X[self.lin_bodies] - self.lin_x
            e += s * float((self.lin_g * dX).sum())
            if G is not None:
                G[self.lin_bodies] += s * self.lin_g
        E["physics"] = e

    def _to_local(self, bi, p):
        if bi == self.W:
            return p.copy()
        x, y, th = self.X0[bi]
        c, s = math.cos(th), math.sin(th)
        dx, dy = p[0] - x, p[1] - y
        return np.array([c * dx - s * dy, s * dx + c * dy])

    def _pin(self, bi, pi):
        if not (0 <= bi < self.N) or not (0 <= pi < len(self.pad_loc[bi])):
            return None
        return self.pad_loc[bi][pi]

    # -- tension segments, rebuilt per stage (trees follow the bodies; band paths are fixed per call) --
    def set_wires(self, X):
        ea_b, ea_l, eb_b, eb_l, w, grp = [], [], [], [], [], []
        g_const, g_target, g_ten = [], [], []
        gid = {}
        d = self.d

        def group(net):
            spec = d.nets.get(net)
            if spec is None or spec.target_len is None:
                return -1
            if net not in gid:
                gid[net] = len(g_const)
                g_const.append(0.0)
                g_target.append(float(spec.target_len))
                g_ten.append(float(spec.tension))
            return gid[net]

        if self.plan is not None:
            for band in self.plan.bands:
                if tuple(band.a) == tuple(band.b):
                    continue           # plane stub: pulls nothing
                la, lb = self._pin(*band.a), self._pin(*band.b)
                if la is None or lb is None:
                    continue
                spec = d.nets.get(band.net)
                ten = band.tension if band.tension is not None else spec.tension if spec is not None else 1.0
                if self.ph is not None and band.tension is None:
                    ten = self.ph.tension_of(band.net, band.a[0], band.b[0], ten)
                wt = ten * _width_factor(spec.width if spec and spec.power_limits else (band.width or (spec.width if spec else 0.2)))
                pts = []
                for _, leg in band.path or ():
                    for p in leg:
                        p = (float(p[0]), float(p[1]))
                        if not pts or (abs(pts[-1][0] - p[0]) + abs(pts[-1][1] - p[1])) > 1e-9:
                            pts.append(p)
                inner = np.asarray(pts[1:-1], float).reshape(-1, 2)
                g = group(band.net)
                if len(inner):
                    if g >= 0:
                        g_const[g] += float(np.linalg.norm(np.diff(inner, axis=0), axis=1).sum())
                    ea_b += [band.a[0], self.W]
                    ea_l += [la, inner[-1]]
                    eb_b += [self.W, band.b[0]]
                    eb_l += [inner[0], lb]
                    w += [wt, wt]
                    grp += [g, g]
                else:
                    ea_b.append(band.a[0]); ea_l.append(la); eb_b.append(band.b[0]); eb_l.append(lb)
                    w.append(wt); grp.append(g)
        else:
            for name, spec in d.nets.items():
                pins = [(bi, pi) for bi, pi in spec.pins if self._pin(bi, pi) is not None]
                if len(pins) < 2:
                    continue
                wt = spec.tension * _width_factor(spec.width) * (PLANE_W if spec.plane else 1.0)
                bi = np.array([p[0] for p in pins])
                loc = np.array([self._pin(*p) for p in pins])
                P = _tf(X, bi, loc)
                if len(pins) == 2:
                    edges = [(0, 1)]
                else:
                    D = np.linalg.norm(P[:, None] - P[None], axis=2) + 1e-9
                    T = minimum_spanning_tree(D).tocoo()
                    edges = list(zip(T.row, T.col))
                g = group(name)
                for i, j in edges:
                    wij = wt
                    if self.ph is not None:
                        wij = self.ph.tension_of(name, pins[i][0], pins[j][0], spec.tension) * \
                            _width_factor(spec.width) * (PLANE_W if spec.plane else 1.0)
                    ea_b.append(pins[i][0]); ea_l.append(loc[i]); eb_b.append(pins[j][0]); eb_l.append(loc[j])
                    w.append(wij); grp.append(g)
            links = getattr(d, "ground_links", None)      # ground hook: local ground groups pull before a plan
            for a, b, ten, wd in (links() if links is not None else []):
                la, lb = self._pin(*a), self._pin(*b)
                if la is None or lb is None:
                    continue
                ea_b.append(a[0]); ea_l.append(la); eb_b.append(b[0]); eb_l.append(lb)
                w.append(ten * _width_factor(wd)); grp.append(-1)
        self.seg = (np.array(ea_b, int), np.array(ea_l, float).reshape(-1, 2), np.array(eb_b, int),
                    np.array(eb_l, float).reshape(-1, 2), np.array(w, float), np.array(grp, int))
        self.g_const = np.array(g_const)
        self.g_target = np.array(g_target)
        self.g_ten = np.array(g_ten)
        self.inline = inline_parts(self.d, X, self) if self.inline_on else None

    # -- energy and gradient --
    def eval(self, X, wo, wc, grad=True, moving_pairs=None):
        # counted work (haslam.budget): one evaluation over its tension segments, pushes and bodies
        budget.charge("el_relax_eval", 1 + (len(self.seg[0]) if self.seg is not None else 0)
                      + len(self.push or ()) + len(X) / 3.0)
        G = np.zeros_like(X) if grad else None
        E = {"tension": 0.0, "length": 0.0, "pressure": 0.0, "gaps": 0.0, "overlap": 0.0, "containment": 0.0,
             "physics": 0.0}
        # tension
        if self.seg is not None and len(self.seg[0]):
            ab, al, bb, bl, w, grp = self.seg
            Pa, Pb = _tf(X, ab, al), _tf(X, bb, bl)
            dv = Pb - Pa
            L = np.sqrt((dv * dv).sum(1) + EPS_LEN ** 2)
            free = grp < 0
            coef = np.where(free, w, 0.0)
            E["length"] = float(L.sum())
            et = float((w[free] * L[free]).sum())
            if (~free).any():
                Lg = np.bincount(grp[~free], L[~free], len(self.g_target)) + self.g_const
                T = np.maximum(self.g_target, 1.0)
                dev = Lg - self.g_target
                et += float((self.g_ten * dev ** 2 / (2 * T)).sum())
                coef[~free] = (self.g_ten * dev / T)[grp[~free]]
            E["tension"] = et * self.tension_scale
            if grad:
                gb = (coef * self.tension_scale / L)[:, None] * dv
                _acc(G, X, bb, Pb, gb)
                _acc(G, X, ab, Pa, -gb)
        # pressure
        if self.push:
            Pa, Pb = _tf(X, self.pa_b, self.pa_l), _tf(X, self.pb_b, self.pb_l)
            cur = ((Pb - Pa) * self.pu).sum(1)
            de = np.maximum(0.0, self.pwant - cur)
            E["pressure"] = float(K_PUSH * (de ** 2).sum())
            if grad:
                g = (2 * K_PUSH * de)[:, None] * self.pu
                _acc(G, X, self.pb_b, Pb, -g)
                _acc(G, X, self.pa_b, Pa, g)
        # standing gaps: |Pb - Pa| >= need between features that ride the bodies
        if self.gap is not None:
            ab, al, bb, bl, need = self.gap
            Pa, Pb = _tf(X, ab, al), _tf(X, bb, bl)
            dv = Pb - Pa
            dist = np.sqrt((dv * dv).sum(1) + 1e-12)
            de = np.maximum(0.0, need - dist)
            h = GAP_HUBER
            E["gaps"] = float(K_GAP * np.where(de < h, de ** 2, h * (2 * de - h)).sum())
            if grad and de.any():
                g = (2 * K_GAP * np.minimum(de, h) / dist)[:, None] * dv
                _acc(G, X, bb, Pb, -g)
                _acc(G, X, ab, Pa, g)
        # overlap of outlines (and walls)
        self._last_c = None
        ov, ct = self._pairs(X, self.O, outline=True, moving=None if moving_pairs is None else moving_pairs[0])
        cu = (0.0, 0.0)
        if self.C is not None:
            cu = self._pairs(X, self.C, outline=False, moving=None if moving_pairs is None else moving_pairs[1])
        if grad:
            for res in (self._last_o, self._last_c):
                if res is None:
                    continue
                ia, ib, dep, dirv, cp, wts = res
                g = (2 * wts * dep)[:, None] * dirv
                _acc(G, X, ia, cp, g)
                _acc(G, X, ib, cp, -g)
        E["overlap"] = ov + cu[0]
        E["containment"] = ct + cu[1]
        # containment against the outline's exterior
        if self.reg_ext is not None and len(self.cpt):
            mv = ~self.fixed[self.cbi]
            bi, loc = self.cbi[mv], self.cpt[mv]
            P = _tf(X, bi, loc)
            out = ~shapely.contains_xy(self.reg_ext, P[:, 0], P[:, 1])
            if out.any():
                Po = P[out]
                lines = shapely.shortest_line(shapely.points(Po), self.reg_bnd)
                Q = shapely.get_coordinates(lines).reshape(-1, 2, 2)[:, 1]
                v = Q - Po
                E["containment"] += float((v * v).sum())
                if grad:
                    _acc(G, X, bi[out], Po, -2 * wc * v)
        E["inline"] = 0.0
        if self.inline is not None and len(self.inline[0]):
            bi, la, lb, fa, fla, fb, flb = self.inline
            F1, F2 = _tf(X, fa, fla), _tf(X, fb, flb)
            u = F2 - F1
            u = u / (np.linalg.norm(u, axis=1)[:, None] + 1e-12)
            n = np.stack([-u[:, 1], u[:, 0]], axis=1)
            for loc in (la, lb):
                P = _tf(X, bi, loc)
                dd = ((P - F1) * n).sum(1)
                E["inline"] += K_INLINE * float((dd * dd).sum())
                if grad:
                    _acc(G, X, bi, P, (2 * K_INLINE * dd)[:, None] * n)   # the part only: its neighbours stay
        if self.ph is not None:
            self._phys_eval(X, G, E)
        E["total"] = E["tension"] + E["pressure"] + E["gaps"] + E["physics"] + E["inline"] + wo * E["overlap"] + \
            wc * E["containment"]
        if grad:
            G[self.fixed] = 0.0
        return E, G

    def relocation_pairs(self, X, body):
        """The stationary geometry for trials of one body."""
        out = []
        for pc in (self.O, self.C):
            if pc is None:
                out.append(None)
                continue
            local = np.flatnonzero(pc.body == body)
            rest = np.flatnonzero(pc.body != body)
            centres = _tf(X, pc.body[rest], pc.c[rest])
            out.append((local, rest, centres, cKDTree(centres) if len(rest) else None,
                        pc.r[rest].max(initial=0.0)))
        return out

    def _pairs(self, X, Pc, outline, moving=None):
        """Broad phase + SAT for one piece set. Returns (overlap depth^2 sum, wall depth^2 sum); keeps the contacts."""
        store = "_last_o" if outline else "_last_c"
        setattr(self, store, None)
        if Pc.n < 2:
            return 0.0, 0.0
        if moving is not None:
            local, rest, centres, tree, radius = moving
            if not len(local) or tree is None:
                return 0.0, 0.0
            cm = _tf(X, Pc.body[local], Pc.c[local])
            seen = tree.query_ball_point(cm, Pc.r[local] + radius + max(self.margin, Pc.reach) + 1e-6)
            lengths = [len(row) for row in seen]
            if not any(lengths):
                return 0.0, 0.0
            k, q = np.repeat(np.arange(len(local)), lengths), np.concatenate(seen).astype(np.intp)
            i, j = local[k], rest[q]
            sep = cm[k] - centres[q]
            if outline:
                swap = i > j
            else:
                # Use the same side of each pair as the full through-copper query.
                swap = Pc.through[j] & (~Pc.through[i] | (j < i))
            i, j = np.where(swap, j, i), np.where(swap, i, j)
        elif outline:
            C = _tf(X, Pc.body, Pc.c)
            tree = cKDTree(C)
            pr = tree.query_pairs(2 * Pc.r.max() + max(self.margin, Pc.reach) + 1e-6, output_type="ndarray")
        else:
            ti = np.nonzero(Pc.through)[0]
            if not len(ti):
                return 0.0, 0.0
            C = _tf(X, Pc.body, Pc.c)
            tree = cKDTree(C)
            lst = tree.query_ball_point(C[ti], Pc.r[ti] + Pc.r.max() + max(self.margin, Pc.reach) + 1e-6)
            pr = np.array([(t, j) for t, js in zip(ti, lst) for j in js], int).reshape(-1, 2)
        if moving is None:
            if not len(pr):
                return 0.0, 0.0
            i, j = pr[:, 0], pr[:, 1]
            sep = C[i] - C[j]
        bi, bj = Pc.body[i], Pc.body[j]
        keep = (bi != bj) & ~(self.fixed[bi] & self.fixed[bj]) & ~(Pc.area[i] & Pc.area[j])
        keep &= (Pc.mask[i] & Pc.mask[j]) != 0
        if not outline:
            keep &= Pc.hole[i] | Pc.hole[j] | (Pc.net[i] != Pc.net[j]) | (Pc.net[i] == 0)
        if outline:
            pass
        elif moving is None:
            # a through pair is seen from both ends: keep one
            keep &= ~(Pc.through[j] & (j < i))
        else:
            keep &= Pc.through[i] | Pc.through[j]
        keep &= np.linalg.norm(sep, axis=1) <= Pc.r[i] + Pc.r[j] + max(self.margin, Pc.reach) + 1e-6
        i, j = i[keep], j[keep]
        if not len(i):
            return 0.0, 0.0
        wall = (Pc.body[i] == self.W) | (Pc.body[j] == self.W)
        area = Pc.area[i] | Pc.area[j]
        marg = np.where(wall | area, 0.0, self.margin)
        if not outline:
            other = ~area & ((Pc.net[i] != Pc.net[j]) | (Pc.net[i] == 0))
            marg = np.where(other, np.maximum(marg, np.maximum(Pc.clr[i], Pc.clr[j]) + SLACK), marg)
            marg = np.maximum(marg, Pc.hgap[i] + Pc.hgap[j] + SLACK)
        VA, VB = _tf(X, Pc.body[i], Pc.V[i]), _tf(X, Pc.body[j], Pc.V[j])
        hit, dep, dirv, cp = _sat(VA, Pc.valid[i], VB, Pc.valid[j], marg, contacts=moving is None)
        if not len(hit):
            return 0.0, 0.0
        wl = wall[hit]
        if moving is None:
            wts = np.where(wl, self._wc, self._wo)
            setattr(self, store, (Pc.body[i[hit]], Pc.body[j[hit]], dep, dirv, cp, wts))
        return float((dep[~wl] ** 2).sum()), float((dep[wl] ** 2).sum())

    def total(self, X, wo, wc, grad=True, moving_pairs=None):
        self._wo, self._wc = wo, wc
        return self.eval(X, wo, wc, grad, moving_pairs=moving_pairs)


def inline_parts(design, X=None, m=None):
    """Two-pad parts in series on a long connection (a series resistor, ferrite, fuse): a single part with exactly two
    pads, each on a net of at most INLINE_MAX_PINS pins whose farthest other pin is on another body at least
    INLINE_MIN_MM from the part, the two far pins roughly opposite (the angle at the part over INLINE_OPP degrees). Returns arrays (part, pad a local,
    pad b local, far body a, far local a, far body b, far local b) in relax's effective frames, or None."""
    if m is None:
        m = _Model(design, None, (), 0.25)
    if X is None:
        X = m.X0
    B = design.bodies
    pin_of = {}
    for name, spec in design.nets.items():
        pin_of[name] = list(spec.pins)
    rows = []
    for i, b in enumerate(B):
        if b.fixed or len(b.refs) != 1 or len(b.pads) != 2 or any(not p.net for p in b.pads):
            continue
        far = []
        for pi, p in enumerate(b.pads):
            spec = design.nets.get(p.net)
            others = [(bj, pj) for bj, pj in pin_of.get(p.net, ()) if bj != i]
            if spec is None or spec.plane or not others or len(pin_of.get(p.net, ())) > INLINE_MAX_PINS:
                break
            # the net leads mainly to one far pin: the farthest of its other pins
            P = np.array([_tf(X, np.array([bj]), m._pin(bj, pj)[None])[0] for bj, pj in others])
            far.append(others[int(np.argmax(np.linalg.norm(P - X[i, :2], axis=1)))])
        if len(far) != 2 or far[0][0] == far[1][0]:
            continue
        c = X[i, :2]
        F = [_tf(X, np.array([bj]), m._pin(bj, pj)[None])[0] for bj, pj in far]
        va, vb = F[0] - c, F[1] - c
        na, nb = float(np.linalg.norm(va)), float(np.linalg.norm(vb))
        if min(na, nb) < INLINE_MIN_MM:
            continue
        if float(va @ vb) / (na * nb) > math.cos(math.radians(INLINE_OPP)):
            continue
        rows.append((i, m._pin(i, 0), m._pin(i, 1), far[0][0], m._pin(*far[0]), far[1][0], m._pin(*far[1])))
    if not rows:
        return None
    return (np.array([r[0] for r in rows], int), np.array([r[1] for r in rows], float),
            np.array([r[2] for r in rows], float), np.array([r[3] for r in rows], int),
            np.array([r[4] for r in rows], float), np.array([r[5] for r in rows], int),
            np.array([r[6] for r in rows], float))


def _apply_grid(design):
    """ANGLE_GRID: free single parts may turn only to multiples of it (Body.angles), from the seed on. Fixed bodies,
    modules and parts that already carry their own angles keep their rules."""
    g = ANGLE_GRID
    if not g:
        return
    n = int(round(360.0 / float(g)))
    grid = tuple(round(k * 360.0 / n, 6) for k in range(n))
    for b in design.bodies:
        if b.fixed or b.angles or len(b.refs) != 1 or getattr(b, "stage", None) is not None:
            continue
        b.angles = grid


def _turn_options(b, theta_rad):
    """Allowed angles to try from the present one (radians): all of them when few, else the neighbours on the grid
    (+-1, +-2 steps) and the quarter turns."""
    a = list(b.angles)
    if len(a) <= 8:
        return [math.radians(float(x)) for x in a]
    step = 360.0 / len(a)
    t = math.degrees(theta_rad)
    out = []
    for dd in (-2 * step, -step, step, 2 * step, 90.0, 180.0, 270.0):
        out.append(math.radians(_snap(t + dd, a)))
    return out


def _keep_mode():
    from . import physics
    return physics.KEEP_MODE


def _restricted(design):
    return [i for i, b in enumerate(design.bodies) if not b.fixed and b.angles]


def _snap(theta_deg, angles):
    a = np.asarray(angles, float)
    diff = np.abs((a - theta_deg + 180.0) % 360.0 - 180.0)
    return float(a[int(diff.argmin())]) % 360.0


def _write(design, X, snapped):
    for i, b in enumerate(design.bodies):
        if b.fixed:
            continue
        b.x, b.y = float(X[i, 0]), float(X[i, 1])
        b.theta = snapped.get(i, math.degrees(X[i, 2]) % 360.0)


def _minimize(m, X, wo, wc, maxiter, free=None, max_step=0.25):
    """FIRE (damped dynamics that drops velocity on an uphill step) on (x, y, theta x radius).

    Chosen over L-BFGS: the contact torques are an approximate gradient and the depth is only piecewise smooth, which
    breaks line searches; FIRE only needs forces that point downhill on average. Each body moves at most `max_step`
    mm (arc length for turns) per step, so large weights cannot throw bodies across the board."""
    N = m.N
    mov = ~m.fixed[:N]
    if free is not None:
        mov &= free
    idx = np.nonzero(mov)[0]
    if not len(idx) or maxiter <= 0:
        return X
    X = X.copy()
    rot = np.array([m.d.bodies[i].angles is None for i in idx], float)
    R = m.radius[idx]
    o = m.d.outline
    box = o.bounds if o is not None and not o.is_empty else None
    v = np.zeros((len(idx), 3))
    dt = dt_max = None
    alpha, npos = 0.1, 0
    best_e, best_x = math.inf, X.copy()
    for _ in range(int(maxiter)):
        if m.lin is not None and (m.nit - m._lin_it >= m.phys_every or not hasattr(m, "lin_g")):
            m.phys_lin(X)
            best_e = math.inf          # the linear term moved its origin: energies before are not comparable
        E, G = m.total(X, wo, wc)
        m.nit += 1
        e = E["total"]
        if e < best_e:
            best_e, best_x = e, X.copy()
        F = -np.stack([G[idx, 0], G[idx, 1], G[idx, 2] / R * rot], axis=1)
        fn = np.linalg.norm(F)
        if fn < 1e-9:
            break
        if dt is None:
            # first step moves the hardest-pushed body by a fifth of max_step, whatever the weights' scale
            fmax = float(np.linalg.norm(F, axis=1).max())
            dt = math.sqrt(0.2 * max_step / fmax)
            dt_max, dt_min = 10 * dt, 0.01 * dt
        if (F * v).sum() > 0:
            vn = np.linalg.norm(v)
            v = (1 - alpha) * v + alpha * vn * F / fn
            npos += 1
            if npos > 5:
                dt = min(dt * 1.1, dt_max)
                alpha *= 0.99
        else:
            v[:] = 0.0
            dt *= 0.5
            alpha, npos = 0.1, 0
        v += dt * F
        dz = dt * v
        n = np.linalg.norm(dz, axis=1)
        big = n > max_step
        if big.any():
            dz[big] *= (max_step / n[big])[:, None]
            v[big] *= (max_step / n[big])[:, None]
        X[idx, 0] += dz[:, 0]
        X[idx, 1] += dz[:, 1]
        X[idx, 2] += dz[:, 2] / R
        if m.trust is not None:
            # trust region: a plan's tangents and gaps are only valid near the poses it was made for
            ref, r = m.Xref[idx], m.trust
            off = X[idx, :2] - ref[:, :2]
            n = np.linalg.norm(off, axis=1)
            far = n > r
            if far.any():
                X[idx[far], :2] = ref[far, :2] + off[far] * (r / n[far])[:, None]
            X[idx, 2] = ref[:, 2] + np.clip(X[idx, 2] - ref[:, 2], -r / R, r / R)
        if box is not None:
            X[idx, 0] = np.clip(X[idx, 0], box[0], box[2])
            X[idx, 1] = np.clip(X[idx, 1], box[1], box[3])
        dt = max(dt, dt_min)
    E = m.total(X, wo, wc, grad=False)[0]["total"]
    return X if E <= best_e else best_x


def _shape_key(b):
    o = b.outline
    if o is None or o.is_empty:
        return None
    return (round(o.area, 4), tuple(round(v, 4) for v in o.bounds), len(b.pads), b.side, b.angles, b.both_sides)


def _escapes(m, X, wo, wc, rng, budget=24):
    """Discrete moves kept only when the stage energy drops."""
    B = m.d.bodies
    mov = [i for i in range(m.N) if not B[i].fixed]
    if not mov:
        return X, 0
    ph = m.ph if (m.ph is not None and m.ph.on["escapes"] and m.ph.weight) else None
    m.lin_off = ph is not None         # the physics is priced exactly below, not by its linear forces
    E0d = m.total(X, wo, wc, grad=False)[0]
    E0, T0 = E0d["total"], E0d["tension"]
    acc = 0
    cands = []
    vict = [i for i in sorted(getattr(m.ph, "keep_victims", None) or ()) if 0 <= i < m.N and not B[i].fixed] \
        if m.ph is not None and m.ph.on["keep"] else []
    for i in list(rng.permutation(mov)[:budget]) + vict:
        i = int(i)
        if B[i].angles:
            for a in _turn_options(B[i], X[i, 2]):
                cands.append(("turn_to", i, a))
        else:
            for dt in (90.0, 180.0, 270.0):
                cands.append(("turn", i, math.radians(dt)))
    groups = {}
    for i in mov:
        k = _shape_key(B[i])
        if k is not None:
            groups.setdefault(k, []).append(i)
    pairs = [(a, b) for g in groups.values() if len(g) > 1 for ai, a in enumerate(g) for b in g[ai + 1:]]
    if pairs:
        for k in rng.permutation(len(pairs))[:budget]:
            cands.append(("swap",) + pairs[int(k)])
        vs = set(vict)
        cands += [("swap",) + pr for pr in pairs if pr[0] in vs or pr[1] in vs]
    if ph is not None:
        # jumps: the bodies of the worst structures leave a local minimum (a victim behind its aggressor)
        for i in ph.jump_bodies():
            if 0 <= i < m.N and not B[i].fixed:
                for r in JUMP_MM:
                    for k in range(8):
                        a = k * math.pi / 4 + rng.uniform(0, math.pi / 4)
                        cands.append(("jump", i, r * math.cos(a), r * math.sin(a)))
    for c in cands:
        Y = X.copy()
        if c[0] == "turn":
            Y[c[1], 2] += c[2]
        elif c[0] == "jump":
            Y[c[1], 0] += c[2]
            Y[c[1], 1] += c[3]
        elif c[0] == "turn_to":
            if abs((Y[c[1], 2] - c[2] + math.pi) % (2 * math.pi) - math.pi) < 1e-9:
                continue
            Y[c[1], 2] = c[2]
        else:
            a, b = c[1], c[2]
            Y[[a, b]] = X[[b, a]]
        Ed = m.total(Y, wo, wc, grad=False)[0]
        E = Ed["total"]
        if c[0] == "jump" and Ed["tension"] - T0 > JUMP_WL:
            continue           # a physics jump may not buy its structure with more than JUMP_WL of wire
        if ph is not None and E < E0 + 50.0 * ph.weight:
            moved = [c[1]] if c[0] != "swap" else [c[1], c[2]]
            E += m.phys_scale * ph.weight * ph.delta(m.d, X, moved, Y)
        if E < E0 - 1e-9:
            X = Y
            E0d = m.total(X, wo, wc, grad=False)[0]
            E0, T0 = E0d["total"], E0d["tension"]
            acc += 1
    m.lin_off = False
    return X, acc


def _relocate(m, X, bodies, wo, wc, rng, n=48):
    """Jump each stuck body to the best of n random spots and turns (kept only when the energy drops): a body wedged
    between walls has no downhill path out."""
    B = m.d.bodies
    o = m.region if m.region is not None else m.d.outline
    if o is None or o.is_empty:
        return X, 0
    x0, y0, x1, y1 = o.bounds
    acc = 0
    for i in bodies:
        if B[i].fixed:
            continue
        # Collisions between stationary bodies contribute the same constant to
        # every trial of this body, including its incumbent pose.
        moving = m.relocation_pairs(X, i)
        E0 = m.total(X, wo, wc, grad=False, moving_pairs=moving)[0]["total"]
        angs = [math.radians(a) for a in B[i].angles] if B[i].angles else [X[i, 2] + k * math.pi / 2 for k in range(4)]
        best = None
        for _ in range(n):
            Y = X.copy()
            if m.trust is not None:
                # inside the trust region: keep the angle, jump within the radius
                a, r = rng.uniform(0, 2 * math.pi), m.trust * math.sqrt(rng.uniform())
                Y[i, 0], Y[i, 1] = m.Xref[i, 0] + r * math.cos(a), m.Xref[i, 1] + r * math.sin(a)
            elif RELOCATE_LOCAL:
                # near the body first, farther only when the near spots are taken: a jump to the board's empty
                # far side would always be legal and would undo the compaction (radii RELOCATE_MM, cycled)
                r = RELOCATE_MM[_ % len(RELOCATE_MM)] * math.sqrt(rng.uniform())
                a = rng.uniform(0, 2 * math.pi)
                Y[i, 0] = min(max(X[i, 0] + r * math.cos(a), x0), x1)
                Y[i, 1] = min(max(X[i, 1] + r * math.sin(a), y0), y1)
                Y[i, 2] = angs[int(rng.integers(len(angs)))]
            else:
                Y[i, 0], Y[i, 1] = rng.uniform(x0, x1), rng.uniform(y0, y1)
                Y[i, 2] = angs[int(rng.integers(len(angs)))]
            E = m.total(Y, wo, wc, grad=False, moving_pairs=moving)[0]["total"]
            if E < E0 - 1e-9 and (best is None or E < best[0]):
                best = (E, Y)
        if best is not None:
            _, X = best
            acc += 1
    return X, acc


class _Ratsnest:
    """Ratsnest crossings without a plan (haslam.place.crossings' measure on the elastic bodies): every net that is
    planned as bands with 2..RAT_MAX_PINS pins is its minimum spanning tree over its pads; two segments of different
    nets that cross properly count one. A crossing is an obligation the planner can only meet with a via or a
    detour, and the plan phase's small steps cannot undo it (bme280-array: the first plan's crossings stay)."""

    def __init__(self, m):
        d = m.d
        self.nets = []
        for name, spec in d.nets.items():
            if spec.plane:
                continue
            pins = [(bi, pi) for bi, pi in spec.pins if m._pin(bi, pi) is not None]
            if 2 <= len(pins) <= RAT_MAX_PINS:
                self.nets.append((np.array([p[0] for p in pins], int), np.array([m._pin(*p) for p in pins], float),
                                  spec.tension * _width_factor(spec.width)))

    def segments(self, X):
        S, net, w = [], [], []
        for k, (bi, loc, t) in enumerate(self.nets):
            P = _tf(X, bi, loc)
            if len(P) == 2:
                e = [(0, 1)]
            else:
                D = np.linalg.norm(P[:, None] - P[None], axis=2) + 1e-9
                T = minimum_spanning_tree(D).tocoo()
                e = list(zip(T.row, T.col))
            for i, j in e:
                S.append((*P[i], *P[j]))
                net.append(k)
                w.append(t)
        return np.asarray(S, float).reshape(-1, 4), np.asarray(net, int), np.asarray(w, float)

    def score(self, X):
        """(crossings, tension-weighted ratsnest length)."""
        S, net, w = self.segments(X)
        if len(S) < 2:
            return 0, 0.0
        L = float((w * np.hypot(S[:, 2] - S[:, 0], S[:, 3] - S[:, 1])).sum())
        A, B = S[:, None, :2], S[:, None, 2:]
        C, D = S[None, :, :2], S[None, :, 2:]

        def orient(p, q, r):
            return (q[..., 0] - p[..., 0]) * (r[..., 1] - p[..., 1]) - (q[..., 1] - p[..., 1]) * (r[..., 0] - p[..., 0])
        o1, o2 = orient(A, B, C), orient(A, B, D)
        o3, o4 = orient(C, D, A), orient(C, D, B)
        eps = 1e-9
        x = (o1 * o2 < -eps) & (o3 * o4 < -eps) & (net[:, None] != net[None, :])
        return int(np.triu(x, 1).sum()), L


def _inline_snap(m, X, wo, wc):
    """Put each inline part (`inline_parts`) exactly on the line through its two far pins: centre projected onto it,
    axis along it (the pad order that faces its own far pin; the nearest allowed angle for a restricted body). Kept
    per part only when it adds no overlap or wall depth, moves the part at most INLINE_SNAP_MM (the trust radius in
    small steps), and does not worsen the physics."""
    B = m.d.bodies
    bi, la, lb, fa, fla, fb, flb = m.inline
    ph = m.ph if (m.ph is not None and m.ph.weight) else None
    m.lin_off = True

    def bad(Y):
        E = m.total(Y, wo, wc, grad=False)[0]
        return E["overlap"] + E["containment"]
    b0 = bad(X)
    reach = m.trust if m.trust is not None else INLINE_SNAP_MM
    for k in range(len(bi)):
        i = int(bi[k])
        F1 = _tf(X, fa[k:k + 1], fla[k:k + 1])[0]
        F2 = _tf(X, fb[k:k + 1], flb[k:k + 1])[0]
        u = F2 - F1
        L = float(np.linalg.norm(u))
        if L < 1e-6:
            continue
        u = u / L
        # local pad axis a -> b; its board direction at angle t is R(t) (la -> lb), wanted along +u (pad a faces F1)
        dl = lb[k] - la[k]
        ang_l = math.atan2(dl[1], dl[0])
        # board direction of a local vector at theta: (c lx + s ly, -s lx + c ly) -> angle(local) - theta
        t = ang_l - math.atan2(u[1], u[0])
        if B[i].angles:
            t = math.radians(_snap(math.degrees(t), B[i].angles))
        Y = X.copy()
        Y[i, 2] = t
        Pa = _tf(Y, np.array([i]), la[k:k + 1])[0]
        Pb = _tf(Y, np.array([i]), lb[k:k + 1])[0]
        c = 0.5 * (Pa + Pb)
        proj = F1 + float((c - F1) @ u) * u
        Y[i, :2] += proj - c
        if float(np.hypot(*(Y[i, :2] - X[i, :2]))) > reach:
            continue
        b1 = bad(Y)
        if b1 > b0 + 1e-9:
            continue
        if ph is not None and i in ph.body_set and ph.delta(m.d, X, [i], Y) > 1e-9:
            continue
        X, b0 = Y, b1
    m.lin_off = False
    return X


def _untangle(m, X, rng, wo, wc, time_s=None):
    """Seed-phase pass on legal poses: swaps of bodies of one outline and turns by 180 (and 90 where allowed) that
    remove ratsnest crossings (`_Ratsnest`), each kept only when it costs at most UNTANGLE_MM of tension-weighted
    ratsnest length per crossing removed, does not add overlap or wall depth, and does not worsen the physics
    (`Physics.delta`). The old placer's untangle (haslam.place.crossings, 2 mm per crossing) on the elastic bodies."""
    B = m.d.bodies
    t_end = budget.now() + (UNTANGLE_S if time_s is None else time_s)
    rat = _Ratsnest(m)
    if not rat.nets:
        return X, dict(before=0, after=0, moves=0)
    ph = m.ph if (m.ph is not None and m.ph.weight) else None
    m.lin_off = True

    def bad(Y):
        E = m.total(Y, wo, wc, grad=False)[0]
        return E["overlap"] + E["containment"]

    c0, L0 = rat.score(X)
    b0 = bad(X)
    start = c0
    mov = [i for i in range(m.N) if not B[i].fixed]
    groups = {}
    for i in mov:
        k = _shape_key(B[i])
        if k is not None:
            groups.setdefault(k, []).append(i)
    moves = 0
    for _sweep in range(UNTANGLE_SWEEPS):
        if c0 == 0 or budget.now() > t_end:
            break
        cands = [("swap", a, b) for g in groups.values() if len(g) > 1 for ai, a in enumerate(g) for b in g[ai + 1:]]
        for i in mov:
            if B[i].angles:
                cands += [("to", i, a) for a in _turn_options(B[i], X[i, 2])]
            else:
                cands += [("turn", i, math.pi), ("turn", i, math.pi / 2), ("turn", i, -math.pi / 2)]
        improved = False
        for k in rng.permutation(len(cands)):
            if budget.now() > t_end or c0 == 0:
                break
            c = cands[int(k)]
            Y = X.copy()
            if c[0] == "swap":
                Y[[c[1], c[2]]] = X[[c[2], c[1]]]
                moved = [c[1], c[2]]
            elif c[0] == "turn":
                Y[c[1], 2] += c[2]
                moved = [c[1]]
            else:
                if abs((Y[c[1], 2] - c[2] + math.pi) % (2 * math.pi) - math.pi) < 1e-9:
                    continue
                Y[c[1], 2] = c[2]
                moved = [c[1]]
            c1, L1 = rat.score(Y)
            if c1 >= c0 or L1 - L0 > UNTANGLE_MM * (c0 - c1):
                continue
            b1 = bad(Y)
            if b1 > b0 + 1e-9:
                continue
            if ph is not None and ph.on["escapes"] and any(i in ph.body_set for i in moved):
                if ph.delta(m.d, X, moved, Y) > 1e-9:
                    continue
            X, c0, L0, b0 = Y, c1, L1, b1
            moves += 1
            improved = True
        if not improved:
            break
    m.lin_off = False
    return X, dict(before=start, after=c0, moves=moves)


def _movable_items(design):
    """Violations a move can fix: those involving a movable body (a fixed connector over the edge is the design's)."""
    B = design.bodies
    return [it for it in legal(design) if not B[it[1]].fixed or (it[2] >= 0 and not B[it[2]].fixed)]


def _viol_score(items):
    return sum(d for *_, d in items)


def portal_kinds(plan, only_over=True):
    """{portal index: kind} of the plan's (overfull) portals. Kinds:
    same-part  both ends on one body (pad rows, fine pitch): no move opens it;
    pad-exit   an end on a body where every band through it starts or ends (a pad's way out);
    via        an end on a planned via;
    open       an end in open space (a piece of a longer gap);
    part-edge  a body and the board edge or a keep-out;
    part-part  two bodies.
    On real boards the plan's pad-exit and same-part overflow does not predict draw failures (obd-solar: 113 of
    122 mm pad-exit, 4 failed bands); part-part, part-edge and open gaps are the ones a move should open."""
    thru = {}
    for bi, b in enumerate(plan.bands):
        for _L, ps in b.legs:
            for p in ps:
                thru.setdefault(p, set()).add(bi)
    out = {}
    for i, p in enumerate(plan.portals):
        if only_over and p.over <= 1e-9 and p.load + p.reserve_mm <= p.length + 1e-9:
            continue
        a, b = p.owner_a, p.owner_b
        if a == b and a >= 0:
            k = "same-part"
        elif a == -2 or b == -2:
            k = "via"
        else:
            bands = thru.get(i, ())
            ends = [o for o in (a, b) if o >= 0]
            if bands and any(all(o in (plan.bands[x].a[0], plan.bands[x].b[0]) for x in bands) for o in ends):
                k = "pad-exit"
            elif a == -3 or b == -3:
                k = "open"
            elif a == -1 or b == -1:
                k = "part-edge"
            else:
                k = "part-part"
        out[i] = k
    return out


DRIVEN = ("part-part", "part-edge", "open")


def driven_overflow(plan, kinds=None):
    """Overflow of the gaps a move should open (see `portal_kinds`), mm."""
    kinds = portal_kinds(plan) if kinds is None else kinds
    return float(sum(plan.portals[i].over for i, k in kinds.items() if k in DRIVEN))


class Gaps:
    """Standing minimum separations between features of two bodies (or a body and a fixed wall), per layer.

    The rule: the gap between two parts must stay at least as wide as the bands that pass between them. Each gap
    is two body-local points (they ride the bodies) and a needed distance. It is learnt from every plan's loaded
    portals (need = portal span - usable width + load, so a full portal holds and an overfull one opens) and from
    Pushes (need = span + mm). A gap the planner keeps loading holds its largest need; one it stops loading shrinks
    by `decay` per round and is dropped after `keep` idle rounds, so room is given back slowly, not snapped shut."""

    def __init__(self, decay=0.85, keep=6, quantum=0.5):
        self.items = {}        # key -> [a, b, la, lb, need, layer, idle, fresh]
        self.decay, self.keep, self.q = decay, keep, quantum

    def __len__(self):
        return len(self.items)

    def begin(self):
        for it in self.items.values():
            it[7] = False

    def end(self):
        for k in list(self.items):
            it = self.items[k]
            if not it[7]:
                it[4] *= self.decay
                it[6] += 1
                if it[6] > self.keep:
                    del self.items[k]

    def _local(self, design, i, p):
        p = np.asarray(p, float)
        if i < 0:
            return p.copy()
        b = design.bodies[i]
        th = math.radians(b.theta)
        c, s = math.cos(th), math.sin(th)
        dx, dy = p[0] - b.x, p[1] - b.y
        return np.array([c * dx - s * dy, s * dx + c * dy])   # effective-local frame (see _eff)

    def note(self, design, a, b, pa, pb, need, layer=""):
        N = len(design.bodies)
        a = a if 0 <= a < N else -1
        b = b if 0 <= b < N else -1
        if a == b or (a < 0 or design.bodies[a].fixed) and (b < 0 or design.bodies[b].fixed):
            return
        if not math.isfinite(need) or need <= 0:
            return
        la, lb = self._local(design, a, pa), self._local(design, b, pb)
        if (a, b) > (b, a):
            a, b, la, lb = b, a, lb, la
        key = (a, b, layer, *np.round(np.concatenate([la, lb]) / self.q).astype(int).tolist())
        it = self.items.get(key)
        if it is None:
            self.items[key] = [a, b, la, lb, float(need), layer, 0, True]
        elif it[7]:
            it[4] = max(it[4], float(need))
        else:
            it[4] = max(float(need), self.decay * it[4])
            it[6], it[7] = 0, True

    def from_plan(self, design, plan, slack=0.0, reach=30.0):
        """Every loaded portal between two different owners (a planned via is not a feature: it moves with plans).

        A portal with an end in open space (mesh.OPEN, -3: a grid vertex) is one piece of a longer wall-to-wall gap
        whose capacity it reports; the walls of that gap are found by casting along the portal's line to the first
        copper on its layer (or the board edge), and the gap is held between those two hit points.
        `slack` mm is added to each loaded gap's need: room for one more band, so the next plan's small shifts fit."""
        kinds = portal_kinds(plan, only_over=False)
        open_groups = {}
        for i, p in enumerate(plan.portals):
            if p.load <= 1e-9 or p.owner_a == p.owner_b:
                continue
            if p.owner_a == -2 or p.owner_b == -2:
                continue
            load = p.load + (p.reserve_mm if kinds.get(i) in DRIVEN else 0.)
            if p.owner_a < -2 or p.owner_b < -2:
                # pieces of one gap report the same capacity and load: cast once per group
                key = (p.layer, round(p.length, 4), round(load, 4))
                open_groups.setdefault(key, (p, load))
                continue
            span = math.dist(p.a, p.b)
            need = span - p.length + load + slack
            if kinds.get(i) == "pad-exit":
                need = min(need, span)     # held at its present width, never asked to open (see portal_kinds)
            self.note(design, p.owner_a, p.owner_b, p.a, p.b, need, p.layer)
        if not open_groups:
            return
        walls = {}
        for (layer, _ln, _ld), (p, load) in open_groups.items():
            if layer not in walls:
                cu = design.copper_on(layer)
                geo = [g for g, *_ in cu]
                walls[layer] = (shapely.STRtree(geo) if geo else None, geo, [bi for _, _, bi, _ in cu],
                                design.outline.boundary if design.outline is not None else None)
            ends = []
            a, b = np.asarray(p.a, float), np.asarray(p.b, float)
            u = b - a
            n = float(np.linalg.norm(u))
            if n < 1e-9:
                continue
            u /= n
            for owner, start, d in ((p.owner_a, a, -u), (p.owner_b, b, u)):
                if owner >= -1:
                    ends.append((owner, start))
                else:
                    ends.append(self._cast(walls[layer], start, d, reach))
            if any(e is None for e in ends) or ends[0][0] == ends[1][0]:
                continue
            (oa, pa), (ob, pb) = ends
            span = float(np.linalg.norm(pb - pa))
            self.note(design, oa, ob, pa, pb, span - p.length + load + slack, layer)

    @staticmethod
    def _cast(wall, start, d, reach):
        """First wall hit from `start` along unit `d`: (body index or -1 for the board edge, point) or None."""
        tree, geo, owner, edge = wall
        ray = LineString([start + 1e-4 * d, start + reach * d])
        best = None
        cands = [(i, geo[i]) for i in tree.query(ray, predicate="intersects")] if tree is not None else []
        if edge is not None:
            cands.append((-1, edge))
        for i, g in cands:
            x = ray.intersection(g)
            if x.is_empty:
                continue
            pts = shapely.get_coordinates(x)
            t = (pts - start) @ d
            k = int(np.argmin(t))
            if best is None or t[k] < best[0]:
                best = (float(t[k]), -1 if i == -1 else owner[i], pts[k])
        return None if best is None else (best[1], best[2])

    def from_pushes(self, design, pushes):
        for q in pushes:
            self.note(design, q.a, q.b, q.pa, q.pb, math.dist(q.pa, q.pb) + float(q.mm), q.layer)

    def arrays(self, N):
        """(body a, local a, body b, local b, need) with the world (walls) as body N."""
        its = list(self.items.values())
        ab = np.array([N if it[0] < 0 else it[0] for it in its], int)
        bb = np.array([N if it[1] < 0 else it[1] for it in its], int)
        return (ab, np.array([it[2] for it in its]).reshape(-1, 2), bb, np.array([it[3] for it in its]).reshape(-1, 2),
                np.array([it[4] for it in its]))

    def short(self, design):
        """Gaps narrower than they need to be now: (count, total mm short)."""
        if not self.items:
            return 0, 0.0
        X = np.array([(b.x, b.y, math.radians(b.theta)) for b in design.bodies] + [(0.0, 0.0, 0.0)])
        ab, al, bb, bl, need = self.arrays(len(design.bodies))
        d = np.linalg.norm(_tf(X, bb, bl) - _tf(X, ab, al), axis=1)
        de = np.maximum(0.0, need - d)
        return int((de > 1e-3).sum()), float(de.sum())


# ---- public API ----------------------------------------------------------------------------------------------

def energy(design: Design, plan: Plan | None = None, pushes=(), margin: float = 0.25) -> dict:
    """Energy terms at the current poses. overlap / containment are sums of depth^2 (mm^2); total weighs them by
    W_REF; length is the plain length of the tension connections."""
    m = _Model(design, plan, pushes, margin)
    m.set_wires(m.X0)
    return m.total(m.X0, W_REF, W_REF, grad=False)[0]


def _pin_room(design, mi):
    """Routing room (mm^2) each movable body asks for beyond its outline, summed over its connected pads (cell
    inflation, RePlAce-style routability): a pad whose net is planned as bands needs the track that leaves it,
    (width + clearance) x SEED_ESCAPE_MM, so wide power nets ask for more than signals and a pin-dense part for more
    than a passive; a pour-net pad a ground scheme serves by a via (`ground_served`) needs only that via's square.
    SEED_PIN_AREA (mm^2 per pad), when set, replaces the per-pad estimate with a flat figure."""
    B = design.bodies
    served = getattr(design, "ground_served", None)
    out = np.zeros(len(mi))
    for k, i in enumerate(mi):
        for pi, p in enumerate(B[i].pads):
            if not p.net:
                continue
            if SEED_PIN_AREA is not None:
                out[k] += SEED_PIN_AREA
                continue
            ns = design.nets.get(p.net)
            if ns is None:
                continue
            h = served(i, pi) if (served is not None and ns.plane) else None
            if ns.plane and h is not None and h != "skip":
                out[k] += (ns.via_size + ns.clearance) ** 2
            elif h == "skip":
                continue
            else:
                out[k] += (max(ns.width, ns.reserve_mm) + ns.clearance) * SEED_ESCAPE_MM
    return out


def _clamp_in(region, xs, ys):
    inside = shapely.contains_xy(region, xs, ys)
    for k in np.nonzero(~inside)[0]:
        p = nearest_points(region, Point(xs[k], ys[k]))[0]
        xs[k], ys[k] = p.x, p.y
    return xs, ys


def _spread_board(region, xq, yq, area):
    """The old seed spread (SEED_SPREAD 'board'): rank by quadratic coordinate, place at area quantiles of the
    region's whole box, blend with the scaled solution. Fills the board whatever the connectivity."""
    x0, y0, x1, y1 = region.bounds

    def spread(q, lo, hi):
        o = np.argsort(q, kind="stable")
        cum = (np.cumsum(area[o]) - 0.5 * area[o]) / area.sum()
        r = np.empty_like(q)
        r[o] = lo + cum * (hi - lo)
        s = q.std()
        sc = (q - q.mean()) / s * (hi - lo) / math.sqrt(12) + 0.5 * (lo + hi) if s > 1e-9 else \
            np.full_like(q, 0.5 * (lo + hi))
        return 0.7 * r + 0.3 * np.clip(sc, lo, hi)

    return _clamp_in(region, spread(xq, x0, x1), spread(yq, y0, y1))


def _spread_compact(design, region, mi, fi, xq, yq, area):
    """Compact seed spread (SEED_SPREAD 'compact'): the quadratic solution is ranked into a box of area
    sum(area) / SEED_DENSITY (the board's aspect, centred on the solution's area-weighted centre, kept inside the
    region's box), blended half and half with the solution itself, then spread by density diffusion only where the
    local density is over SEED_DENSITY (`_diffuse`). Free board area outside stays free."""
    rho = float(SEED_DENSITY)
    x0, y0, x1, y1 = region.bounds
    W, H = max(x1 - x0, 1e-3), max(y1 - y0, 1e-3)
    Ab = min(float(area.sum()) / max(rho, 1e-3), W * H)
    bw = min(W, math.sqrt(Ab * W / H))
    bh = min(H, Ab / bw)
    bw = min(W, Ab / bh)
    cx = float((xq * area).sum() / area.sum())
    cy = float((yq * area).sum() / area.sum())
    cx = min(max(cx, x0 + bw / 2), x1 - bw / 2)
    cy = min(max(cy, y0 + bh / 2), y1 - bh / 2)

    def rank(q, lo, hi):
        o = np.argsort(q, kind="stable")
        cum = (np.cumsum(area[o]) - 0.5 * area[o]) / area.sum()
        r = np.empty_like(q)
        r[o] = lo + cum * (hi - lo)
        return 0.5 * r + 0.5 * np.clip(q, lo, hi)

    xs = rank(xq, cx - bw / 2, cx + bw / 2)
    ys = rank(yq, cy - bh / 2, cy + bh / 2)
    xs, ys = _clamp_in(region, xs, ys)
    return _diffuse(design, region, mi, fi, xs, ys, area, rho)


def _diffuse(design, region, mi, fi, xs, ys, area, rho, iters=400):
    """Density-driven spreading in the spirit of diffusion-based placement migration (Ren et al., DAC 2005) with
    ePlace's target density and overflow stop (Lu et al., TODAES 2015; RePlAce stops at overflow 0.1): bodies are
    squares of their outline area on a bin grid, fixed bodies their board boxes; a body larger than a bin counts
    at the target density over its box (ePlace-MS's macro scaling), so its own size is not overflow. Each step
    moves bodies down the gradient of the excess density max(0, D - rho) (zero flux at the outline), so bins at or
    under the target do not push. Stops when the overflow sum(max(0, D - rho)) x bin area / movable area is under
    SEED_TAU."""
    B = design.bodies
    n = len(mi)
    if n == 0:
        return xs, ys
    side = np.sqrt(area)
    bs = float(np.clip(1.5 * np.median(side), 1.0, 8.0))
    x0, y0, x1, y1 = region.bounds
    nx, ny = max(2, int(math.ceil((x1 - x0) / bs))), max(2, int(math.ceil((y1 - y0) / bs)))
    ex, ey = x0 + bs * np.arange(nx + 1), y0 + bs * np.arange(ny + 1)
    cxs, cys = 0.5 * (ex[:-1] + ex[1:]), 0.5 * (ey[:-1] + ey[1:])
    GX, GY = np.meshgrid(cxs, cys, indexing="ij")
    mask = shapely.contains_xy(region, GX.ravel(), GY.ravel()).reshape(nx, ny)
    if not mask.any():
        return xs, ys
    binA = bs * bs

    def ov1(lo, hi, e):
        return np.clip(np.minimum(hi[:, None], e[None, 1:]) - np.maximum(lo[:, None], e[None, :-1]), 0, None)

    def raster(lx, hx, ly, hy, c):
        return np.einsum("i,ix,iy->xy", c, ov1(lx, hx, ex), ov1(ly, hy, ey)) / binA

    # fixed bodies: their board boxes at their poses, at the target density when larger than a bin
    Df = np.zeros((nx, ny))
    fb = []
    for i in fi:
        o = B[i].outline
        if o is None or o.is_empty:
            continue
        fb.append(B[i].place(o).bounds)
    if fb:
        fb = np.asarray(fb, float)
        fa = (fb[:, 2] - fb[:, 0]) * (fb[:, 3] - fb[:, 1])
        Df = raster(fb[:, 0], fb[:, 2], fb[:, 1], fb[:, 3], np.where(fa > binA, rho, 1.0))
    cm = np.where(area > binA, rho, 1.0)
    h = side / 2
    tot = float(area.sum())
    xs, ys = xs.copy(), ys.copy()
    dt = 0.2 * binA
    for _ in range(iters):
        D = Df + raster(xs - h, xs + h, ys - h, ys + h, cm)
        D = np.where(mask, D, 0.0)
        Ex = np.where(mask, np.maximum(D - rho, 0.0), 0.0)
        if float(Ex.sum()) * binA / tot <= SEED_TAU:
            break
        # gradient with zero flux across the outline: an outside neighbour reads as the bin itself
        P = np.pad(Ex, 1)
        Pm = np.pad(mask, 1)
        P = np.where(Pm, P, 0.0)
        c = P[1:-1, 1:-1]
        r = np.where(Pm[2:, 1:-1], P[2:, 1:-1], c)
        l = np.where(Pm[:-2, 1:-1], P[:-2, 1:-1], c)
        u = np.where(Pm[1:-1, 2:], P[1:-1, 2:], c)
        d = np.where(Pm[1:-1, :-2], P[1:-1, :-2], c)
        vx = -(r - l) / (2 * bs) / np.maximum(D, rho)
        vy = -(u - d) / (2 * bs) / np.maximum(D, rho)
        # bilinear interpolation at the bodies' centres
        fx = np.clip((xs - cxs[0]) / bs, 0, nx - 1 - 1e-9)
        fy = np.clip((ys - cys[0]) / bs, 0, ny - 1 - 1e-9)
        ix, iy = np.minimum(fx.astype(int), nx - 2), np.minimum(fy.astype(int), ny - 2)
        tx, ty = fx - ix, fy - iy

        def interp(V):
            return ((1 - tx) * (1 - ty) * V[ix, iy] + tx * (1 - ty) * V[ix + 1, iy] + (1 - tx) * ty * V[ix, iy + 1]
                    + tx * ty * V[ix + 1, iy + 1])

        dx, dy = dt * interp(vx), dt * interp(vy)
        st = np.hypot(dx, dy)
        sc = np.minimum(1.0, 0.5 * bs / np.maximum(st, 1e-12))
        xs, ys = _clamp_in(region, xs + dx * sc, ys + dy * sc)
    return xs, ys


def seed(design: Design, seed: int = 0) -> None:
    """First poses of the movable bodies from connectivity alone: quadratic placement, then spread only as far as
    the target local density SEED_DENSITY asks (`_spread_compact`; SEED_SPREAD 'board': the old spread over the
    whole outline), then the best angle of each. With SEED_TRIES > 1 the later tries perturb the quadratic solution
    (SEED_TRY_SIGMA x the median part size) and the try with the lowest ratsnest score is kept: tension-weighted
    length + SEED_TRY_MM per crossing (`_Ratsnest`) + the physics drive at its weight."""
    _apply_grid(design)
    tries = max(1, int(SEED_TRIES))
    if tries == 1:
        _seed_once(design, seed, 0.0)
        return
    best = None
    ph = getattr(design, "physics", None)
    for k in range(tries):
        _seed_once(design, seed * 7919 + k, 0.0 if k == 0 else SEED_TRY_SIGMA)
        m = _Model(design, None, (), 0.25)
        c, L = _Ratsnest(m).score(m.X0)
        sc = L + SEED_TRY_MM * c
        if ph is not None and ph.weight:
            sc += ph.weight * ph.drive_total(design)
        if best is None or sc < best[0]:
            best = (sc, [(b.x, b.y, b.theta) for b in design.bodies])
    for b, (x, y, t) in zip(design.bodies, best[1]):
        b.x, b.y, b.theta = x, y, t


def _seed_once(design, seed, jitter):
    B = design.bodies
    N = len(B)
    mov = np.array([not b.fixed for b in B], bool)
    if not mov.any():
        return
    rng = np.random.default_rng(seed)
    region = _region(design, 0.5) or _region(design) or (design.outline if design.outline is not None
                                                         and not design.outline.is_empty else None)
    if region is None:
        region = Polygon([(0, 0), (100, 0), (100, 100), (0, 100)])
    cx, cy = region.centroid.x, region.centroid.y
    # body graph: clique per net with weight 2 w / k, plane nets weak
    rows, cols, vals = [], [], []
    for spec in design.nets.values():
        bs = sorted({bi for bi, _ in spec.pins if 0 <= bi < N})
        k = len(bs)
        if k < 2:
            continue
        w = spec.tension * _width_factor(spec.width) * (PLANE_W if spec.plane else 1.0) * 2.0 / k
        for a in range(k):
            for b in range(a + 1, k):
                rows += [bs[a], bs[b]]
                cols += [bs[b], bs[a]]
                vals += [w, w]
    links = getattr(design, "ground_seed_links", None)    # ground hook: group members start together
    for a, b, w in (links() if links is not None else []):
        rows += [a, b]
        cols += [b, a]
        vals += [w, w]
    A = coo_matrix((vals, (rows, cols)), shape=(N, N)).tocsr()
    deg = np.asarray(A.sum(1)).ravel()
    L = (coo_matrix((deg, (range(N), range(N))), shape=(N, N)) - A).tocsr()
    mi, fi = np.nonzero(mov)[0], np.nonzero(~mov)[0]
    reg = 1e-3 * max(float(deg.mean()), 1e-3)
    Lmm = L[mi][:, mi] + coo_matrix((np.full(len(mi), reg), (range(len(mi)), range(len(mi))))).tocsr()
    fx = np.array([B[i].x for i in fi]) if len(fi) else np.zeros(0)
    fy = np.array([B[i].y for i in fi]) if len(fi) else np.zeros(0)
    Lmf = L[mi][:, fi]
    rx = reg * cx - (Lmf @ fx if len(fi) else 0)
    ry = reg * cy - (Lmf @ fy if len(fi) else 0)
    try:
        xq = np.atleast_1d(spsolve(Lmm.tocsc(), rx))
        yq = np.atleast_1d(spsolve(Lmm.tocsc(), ry))
        if not (np.isfinite(xq).all() and np.isfinite(yq).all()):
            raise ValueError
    except Exception:
        xq, yq = np.full(len(mi), cx), np.full(len(mi), cy)
    area = np.array([max(B[i].outline.area if B[i].outline is not None else 1.0, 0.1) for i in mi])
    sig = 1e-3 + jitter * float(np.median(np.sqrt(area)))
    # each body's jitter from its own parts (not its index): bodies that are the same with or without other modules
    # (stage modules, a cell that is not held) get the same draws
    jit = np.array([np.random.default_rng([int(seed) & 0xFFFFFFFF, zlib.crc32("|".join(sorted(B[i].refs)).encode())])
                    .normal(0, sig, 2) for i in mi]).reshape(-1, 2)
    xq = xq + jit[:, 0]
    yq = yq + jit[:, 1]
    if SEED_SPREAD == "board":
        xs, ys = _spread_board(region, xq, yq, area)
    else:
        xs, ys = _spread_compact(design, region, mi, fi, xq, yq, area + _pin_room(design, mi))
    for k, i in enumerate(mi):
        B[i].x, B[i].y = float(xs[k]), float(ys[k])
    # angles: best of 4 (or of the allowed set) by distance of each pad to the other pins of its net
    pin_net = {}
    for name, spec in design.nets.items():
        for bi, pi in spec.pins:
            if 0 <= bi < N and 0 <= pi < len(B[bi].pads):
                pin_net.setdefault(bi, []).append((pi, spec))
    ph = getattr(design, "physics", None)
    if ph is not None and ph.on["escapes"]:
        if ph.weight is None:
            m = _Model(design, None, (), 0.25)
            m.set_wires(m.X0)
            ph.refresh(design, tension_len=m.total(m.X0, W_REF, W_REF, grad=False)[0]["tension"], keep=False)
        else:
            ph.refresh(design, keep=False)
    for i in mi:
        b = B[i]
        opts = list(b.angles) if b.angles else [0.0, 90.0, 180.0, 270.0]
        best, bt = None, opts[0]
        X0 = Y = None
        if ph is not None and ph.on["escapes"] and i in ph.body_set:
            X0 = np.array([(q.x, q.y, math.radians(q.theta)) for q in B] + [(0.0, 0.0, 0.0)])
        for t in opts:
            b.theta = float(t) % 360.0
            c = 0.0
            if X0 is not None:
                Y = X0.copy()
                Y[i, 2] = math.radians(b.theta)
                c += ph.weight * ph.delta(design, X0, [i], Y)
            for pi, spec in pin_net.get(i, ()):
                others = [design.pad_point(bj, pj) for bj, pj in spec.pins if bj != i and 0 <= bj < N
                          and 0 <= pj < len(B[bj].pads)]
                if not others:
                    continue
                p = design.pad_point(i, pi)
                o = np.mean(others, axis=0)
                c += spec.tension * (PLANE_W if spec.plane else 1.0) * math.hypot(p[0] - o[0], p[1] - o[1])
            if best is None or c < best - 1e-9:
                best, bt = c, float(t) % 360.0
        b.theta = bt


def _plan_score(design, seed):
    """A fresh plan's (illegal, unrouted, driven overflow + via pitch x crossings) at the present poses: what the
    loop's plan phase starts from (loop._plan_key without the length)."""
    from . import plan as planner
    p = planner.plan(design, seed=seed)
    s = planner.summary(p)
    nets = list(design.nets.values())
    pitch = sum(n.via_size + n.clearance for n in nets) / len(nets) if nets else 1.0
    ill = bool(_movable_items(design))
    return (ill, s.get("unrouted", 0), driven_overflow(p) + pitch * s.get("crossings", 0)), s.get("crossings", 0)


def relax(design: Design, plan: Plan | None = None, pushes=(), iters: int = 400, seed: int = 0, margin: float = 0.25,
          final: bool = False, gaps: Gaps | None = None, trust: float | None = None, tension: float = 1.0,
          _tries: bool = True) -> dict:
    """Minimise the energy over the movable bodies' poses, in place. See the module docstring.

    gaps: standing minimum separations (`Gaps`) the loop carries between rounds. trust: mm; when given, no body
    moves farther than this (turns: arc length at its radius) and the discrete escapes are off, so a round stays
    where its plan is valid. tension: scale of the tension term (0 = bands pull nothing)."""
    t0 = time.time()
    B = design.bodies
    m = _Model(design, plan, pushes, margin, gaps)
    m.nit = 0
    X = m.X0.copy()
    if trust is not None:
        m.trust, m.Xref = float(trust), X.copy()
    m.tension_scale = float(tension)
    ph = getattr(design, "physics", None)
    if ph is not None:
        if ph.weight is None:
            m.set_wires(X)
            ph.refresh(design, tension_len=m.total(X, W_REF, W_REF, grad=False)[0]["tension"])
        else:
            ph.refresh(design, keep=trust is None or ph.refreshes % 5 == 0)
        m._phys_init(design)
        m.phys_scale = PHYS_STEP if trust is not None else 1.0
        m.phys_every = PHYS_EVERY if trust is None else 3 * PHYS_EVERY   # small steps: the forces change little
    snapped = {}
    for i in _restricted(design):
        snapped[i] = _snap(B[i].theta, B[i].angles)
        X[i, 2] = math.radians(snapped[i])
    m.set_wires(X)
    before = m.total(X, W_REF, W_REF, grad=False)[0]
    rng = np.random.default_rng(seed)
    n_st = 8
    per = max(4, iters // n_st)
    # start soft only when bodies overlap a lot (a fresh seed); a settled board keeps its order
    crowded = before["overlap"] > 0.05 * max(1, m.N)
    ws = list(np.geomspace(0.05 if crowded else 2.0, 50.0, n_st))
    if final:
        ws += [300.0, 2000.0]
    if trust is not None and not crowded:
        # a small step from legal poses: no ramp (bodies must not pass through each other), one stage
        ws, per = [W_STEP], max(4, iters)
    accepted = 0
    m.inline_on = INLINE and trust is not None    # small steps: after the physics settled in the seed phase
    for k, wo in enumerate(ws):
        wc = max(5.0, 2.0 * wo)     # walls win a squeeze against bodies: they cannot give way
        if INLINE and trust is None:
            m.inline_on = k >= len(ws) // 2
        if ph is not None and trust is None and k:
            # the seed phase moves far: utilisations, multipliers and keep-aways follow each stage
            _write(design, X, snapped)
            ph.refresh(design)
            m._phys_init(design)
        m.set_wires(X)
        X = _minimize(m, X, wo, wc, per)
        if k < len(ws) - 2 and trust is None:
            X, a = _escapes(m, X, wo, wc, rng)
            accepted += a
    if INLINE and m.inline is not None:
        X = _inline_snap(m, X, ws[-1], max(5.0, 2.0 * ws[-1]))
    for i in snapped:
        snapped[i] = _snap(math.degrees(X[i, 2]), B[i].angles)
        X[i, 2] = math.radians(snapped[i])
    _write(design, X, snapped)
    items = _movable_items(design)
    note = ""
    if final and items:
        best = (_viol_score(items), X.copy())
        wo = 2000.0
        for t in range(8):
            involved = {a for _, a, b, _ in items if a >= 0} | {b for _, a, b, _ in items if b >= 0}
            free = np.zeros(m.N, bool)
            free[list(involved)] = True
            if t >= 2:
                free[:] = True          # neighbours have to give way too
            if t >= 4 and m.trust is not None:
                m.trust *= 2.0          # legality beats staying near the plan
            wo *= 2.5
            m.tension_scale = 0.2 * tension   # legality first; tension only steers where the room is taken
            m.phys_scale = 0.2 * (PHYS_STEP if trust is not None else 1.0)
            if t % 2 == 1:
                X, a = _relocate(m, X, sorted(involved), wo, 4 * wo, rng)
                accepted += a
            X = _minimize(m, X, wo, 4 * wo, per, free=free)
            _write(design, X, snapped)
            items = _movable_items(design)
            if _viol_score(items) < best[0]:
                best = (_viol_score(items), X.copy())
            if not items:
                break
        m.tension_scale = float(tension)
        m.phys_scale = PHYS_STEP if trust is not None else 1.0
        if items:
            X = best[1]
            _write(design, X, snapped)
            items = _movable_items(design)
            note = "board too full or blocked: returned the least illegal poses found"
    unt = None
    if UNTANGLE and final and plan is None and trust is None and not items:
        X0u, s0u = X.copy(), dict(snapped)
        X, unt = _untangle(m, X, rng, W_STEP, 2 * W_STEP)
        if unt["moves"]:
            for i in snapped:
                snapped[i] = _snap(math.degrees(X[i, 2]), B[i].angles)
                X[i, 2] = math.radians(snapped[i])
            _write(design, X, snapped)
            items = _movable_items(design)
            if items:                     # the exact check disagrees with the convex pieces: keep the legal poses
                X, snapped = X0u, s0u
                _write(design, X, snapped)
                items = _movable_items(design)
                unt["reverted"] = True
    tries = None
    if _tries and SEED_PLAN_TRIES > 1 and final and plan is None and trust is None:
        # seed tries scored by a fresh plan: the plan phase's small steps keep the first plan's crossings, so the
        # seed is the place to choose them; a try must not raise the physics drive by more than SEED_TRY_PHYS
        ph_ = getattr(design, "physics", None)
        snap0 = [(b.x, b.y, b.theta) for b in B]
        k0, c0 = _plan_score(design, seed)
        d0 = ph_.drive_total(design) if ph_ is not None else 0.0
        best_t = (k0, snap0, 0)
        tries = [dict(key=[bool(k0[0]), k0[1], round(k0[2], 2)], crossings=c0, drive=round(d0, 2))]
        for t in range(1, int(SEED_PLAN_TRIES)):
            for b, (x, y, th) in zip(B, snap0):
                b.x, b.y, b.theta = x, y, th
            _seed_once(design, seed * 7919 + t, SEED_TRY_SIGMA)
            relax(design, seed=seed + t, final=True, iters=iters, margin=margin, _tries=False)
            k, c = _plan_score(design, seed)
            dd = ph_.drive_total(design) if ph_ is not None else 0.0
            tries.append(dict(key=[bool(k[0]), k[1], round(k[2], 2)], crossings=c, drive=round(dd, 2)))
            if k < best_t[0] and dd <= d0 * (1 + SEED_TRY_PHYS) + 1e-9:
                best_t = (k, [(b.x, b.y, b.theta) for b in B], t)
        for b, (x, y, th) in zip(B, best_t[1]):
            b.x, b.y, b.theta = x, y, th
        X = np.array([(b.x, b.y, math.radians(b.theta)) for b in B] + [(0.0, 0.0, 0.0)])
        items = _movable_items(design)
        tries = dict(tries=tries, chosen=best_t[2])
    m.set_wires(X)
    after = m.total(X, W_REF, W_REF, grad=False)[0]
    out = {"before": before, "after": after, "moves": accepted, "untangle": unt, "tries": tries, "iterations": m.nit, "legal": not items,
           "violations": len(items), "note": note, "seconds": time.time() - t0}
    if ph is not None:
        out["physics"] = dict(drive=round(ph.drive_total(design), 2), keep=len(ph.keep), order=len(ph.order),
                              fd_bodies=int(len(m.lin_bodies)) if m.lin is not None else 0)
    return out


def legal(design: Design, margin: float = 0.0) -> list:
    """Exact check at the current poses: [(kind, body a, body b or -1, depth mm)]; kinds overlap, copper, outside,
    keepout. Overlap/copper pairs closer than `margin` count (touching counts only when margin > 0). Copper: a hole
    against any copper of another body or nearer to another hole than the board's hole-to-hole distance, and copper of different nets sharing a layer closer than its clearance
    (`design.pair_clearance`, a pad's own), the board's copper graphics included. Courtyards may overlap by what
    KiCad takes them in (`max_error` each, `courtyard_shrink`). haslam.elastic.settle holds the staged flow's full
    check; this one is fast enough to run every round."""
    B = design.bodies
    out = []
    outs, cop = [], []
    for b in B:
        g = _solid(b.outline)
        outs.append(b.place(g) if g is not None else None)
        cop.append([(b.place(s), ALL in p.layers, p.net, getattr(p, "clearance", 0.0), _body_mask(design, b, p.layers), hg)
                    for p, hg in zip(list(b.pads) + list(b.copper), _hole_gaps(design, b)) if (s := _solid(p.shape)) is not None])
    lap = 2 * (design.max_error + design.courtyard_shrink)

    def depth(a, c):
        dist = a.distance(c)
        if dist > 0:
            return margin - dist
        inter = a.intersection(c)
        if inter.area <= 1e-9:
            return margin if margin > 0 else 0.0
        r = inter.minimum_rotated_rectangle
        v = np.asarray(r.exterior.coords)
        s = np.linalg.norm(np.diff(v, axis=0), axis=1)
        return margin + float(s.min())

    idx = [i for i, g in enumerate(outs) if g is not None]
    if idx:
        tree = shapely.STRtree([outs[i] for i in idx])
        qa, qb = tree.query([outs[i] for i in idx], predicate="dwithin", distance=margin) if margin > 0 else \
            tree.query([outs[i] for i in idx], predicate="intersects")
        for a, b in zip(qa, qb):
            i, j = idx[a], idx[b]
            if i >= j:
                continue
            bi, bj = B[i], B[j]
            if not (bi.both_sides or bj.both_sides or bi.side == bj.side):
                continue
            dp = depth(outs[i], outs[j])
            if dp > margin + lap:
                out.append(("overlap", i, j, dp))
    flat = [(i, *c) for i, lst in enumerate(cop) for c in lst]
    flat += [(-1, g, False, net, 0.0, _layer_mask(design, (ly,)), -math.inf)
             for g, net, ly in design.board_copper]
    if flat:
        geoms = [c[1] for c in flat]
        tree = shapely.STRtree(geoms)
        pair = getattr(design, "pair_clearance", None)
        clr = [max(_net_clearance(design, c[3]), c[4]) for c in flat]
        qa, qb = tree.query(geoms, predicate="dwithin", distance=max(margin, _reach(design, clr), 2 * max(c[6] for c in flat)))
        for a, b in zip(qa, qb):
            i, ga, ta, na, _, ma, ha = flat[a]
            j, gb, tb, nb, _, mb, hb = flat[b]
            if a >= b or i == j or not (ma & mb) or all(k < 0 or B[k].fixed for k in (i, j)):
                continue
            if i < 0:
                i, j = j, i
            if ta or tb:
                dp = depth(ga, gb)
                if dp > 1e-9:
                    out.append(("copper", i, j, dp))
                    continue
            if ha + hb - ga.distance(gb) > design.max_error:       # their holes
                out.append(("copper", i, j, ha + hb - ga.distance(gb)))
                continue
            if na == nb and na:
                continue
            need = max(clr[a], clr[b], margin)
            if callable(pair) and na and nb:
                need = max(need, float(pair(na, nb)))
            short = need - ga.distance(gb)
            if short > design.max_error:
                out.append(("copper", i, j, max(short, depth(ga, gb) + need - margin)))
    region = _region(design)
    if design.outline is not None and not design.outline.is_empty:
        for i, b in enumerate(B):
            parts = ([outs[i]] if outs[i] is not None else []) + [c[0] for c in cop[i]]
            if not parts:
                continue
            if region is None:
                out.append(("outside", i, -1, 1.0))
                continue
            # The union is only needed to measure a violation. Verified
            # converter modules can carry hundreds of copper shapes.
            if shapely.covers(region, parts).all():
                continue
            g = unary_union(parts)
            diff = g.difference(region)
            if diff.area > 1e-9:
                pts = shapely.points(shapely.get_coordinates(g))
                dmax = float(shapely.distance(region, pts).max()) if len(pts) else 0.0
                out.append(("outside", i, -1, max(dmax, math.sqrt(diff.area))))
    for kp, kl, kinds, owner in design.rule_areas():
        kinds = set(kinds or ())
        if not kinds & {"footprints", "pads"}:
            continue
        km = _keepout_mask(design, kl)
        lm = _layer_mask(design, kl)
        for i, b in enumerate(B):
            if i == owner or (b.fixed and (owner < 0 or B[owner].fixed)):
                continue
            hit = []
            if "footprints" in kinds and outs[i] is not None and _side_mask(b) & km:
                hit = [outs[i]]
            if "pads" in kinds:
                hit += [c[0] for c in cop[i] if c[4] & lm]
            for g in hit:
                if g.intersects(kp) and g.intersection(kp).area > 1e-9:
                    out.append(("keepout", i, owner, depth(g, kp)))
                    break
    return out


def _reach(design, clr):
    """The largest clearance any pair of copper can ask for: the pieces' own and every custom clearance rule's."""
    rb = getattr(design, "rule_board", None)
    return max(list(clr) + [float(c.min) for r in getattr(rb, "rules", None) or [] for c in r.constraints
                            if c.type == "clearance" and (c.min or 0) > 0] + [0.0])
