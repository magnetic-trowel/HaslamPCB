# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Ground as a planned net: the pour as a conducting sheet on a triangle mesh, solved at the planner's state.

    state = solve(design, plan)       # after plan.plan (or a routed board's tracks, from_board)
    attach(design, state)             # design.ground_field(layer, xs, ys), design.ground_keep for the planner
    state.report()                    # islands, bridges, DC drop, return breaks, vias, remaining pour
    strategy(design, plan)            # which ground scheme the design should use, and its numbers
    metrics(design, routed_path)      # the ground numbers of a routed board (grounds.metrics)

    python -m haslam.elastic.ground BOARD_IN [--routed BOARD_OUT] [--kicad] [--json]

Copper (per layer a net pours). The pour as KiCad fills it at this state: the pour outline inside the edge
clearance, minus other nets' pads, module copper, band centre lines (width / 2) and vias grown by the larger of the
pour's clearance and the pair's clearance, minus holes grown by the hole clearance, minus the net's own pads grown by
the thermal gap (thermal connection), then opened by the pour's minimum thickness (KiCad drops what is narrower).
The fill is meshed with the planner's mesher (mesh.triangulate, same cell size). The planner's own triangles cover
free space only: the pour also fills pad margins and the edge strip they leave out, and a graph on them loses
or shorts connections there (tried: the strip along the board edge joined everything).

Graph. Nodes: fill triangles, the net's pads, its vias (planned stubs, part-attached slots from io, through-hole
pads count as pads on every layer) and its band segments. Edges, conductance in siemens:
  triangle - triangle   shared edge length / (R_sheet x centroid distance)
  pad - triangle        through each thermal spoke that is not blocked by other copper and lands on the fill
                        (solid connection: the pad's overlap with the fill); a pad with no live spoke is isolated
  via - triangle        2 / VIA_OHM per layer (so layer to layer is VIA_OHM), shared by the triangles it touches
  pad - slot via        through the strap, width / (R_sheet x length)
  band segment          width / (R_sheet x length / 2) to each triangle, pad, via or segment it overlaps
Components: the main one has the most fill area; ground pads outside it are islands, with the other nets' bands
whose corridors touch both the island's copper and the main copper (the cut: removing one would rejoin it).
Single points of failure: links that are a group of pads' only way (a last spoke, the one via or track), and necks:
a minimum cut (max flow over shared triangle edge lengths) narrower than NECK_MAX between a pad and the core of its
layer (the largest piece left after eroding the fill by NECK_MAX / 2). Bridges of the triangle graph itself are
not used: inside one mesh cell the dual of a triangulation is a tree, and a cell-grid vertex splits a neck in two.

Physics and proxies.
  DC        a real resistive solve (sparse Laplacian, scipy) of the plan's DC currents (io: design.pad_currents,
            from haslam.excite.dc; DEFAULT_PIN_A per IC ground pin when the plan has none for the net) on a coarse
            mesh: triangles are 1-10 mm, so |J| is a cell average, drops are good to tens of percent and only where
            the current really flows in the pour (bands of the net are lumped segments).
  HF        a proxy for return-path inductance. A band of a hot net (tension >= HF_TENSION) returns in the ground
            nearest its path: directly opposite when that layer is poured there, else beside it on its own layer.
            The shadow is the filament spread I / (1 + (d/h)^2) within REACH (fields-si-emi.md section 1: 80 %
            within 3h). A stretch of the path whose return copper is cut (the straight line under it leaves the fill)
            is a return break; its detour = graph distance between the copper on both sides minus their straight
            distance, the loop-inductance proxy (a slot adds ~mu0 l / (2 ln(4l/g)), section 2). Not an inductance,
            not a dB figure: it ranks breaks, it does not size them.
  Field     price multiplier offset for the planner (cost x (1 + field)): a base per poured layer (the reference
            plane more), |J| normalised, the HF shadow, a large term on bridges (necks whose cut strands pads,
            weighted by the pads behind them) and on the corridors of bands that cut islands off now. Its scale
            (BASE_*, K_*) is a first guess: one replan with it on two boards cut the reference-layer hop length by
            a third and the return breaks by up to a third, but island counts moved both ways; the loop must
            calibrate it.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time

import numpy as np

from haslam import budget
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse import csgraph
from scipy.sparse.linalg import spsolve
from shapely.geometry import LineString, Point, Polygon

from . import mesh as meshmod
from .model import Band, Plan, ViaSite

SHEET_OHM = 0.5e-3       # ohm per square: 1 oz (35 um) copper at 20 C, used when the stackup says nothing
VIA_OHM = 0.4e-3         # ohm, one plated through via layer to layer: barrel (~0.3 mOhm, 0.3 mm drill, 25 um
                         # plating, 1.6 mm) plus spreading into the two pours
BOARD_MM = 1.6           # board thickness when the design gives none (JLC default)
SPOKE_W = 0.5            # KiCad's default thermal spoke width, mm
SPOKE_GAP = 0.5          # KiCad's default thermal gap, mm
DEFAULT_PIN_A = 0.01     # A per IC ground pin when the DC plan has nothing for the net
HF_TENSION = 3.0         # nets at or above this tension (io: hot loops, switch nodes, crystals, decoupling) care
HF_AMPS = 0.1            # A, a hot band's current when the net has none
REACH_K, REACH_MAX = 3.0, 5.0   # HF shadow reach: 3 x the layer separation (80 % of the return), capped, mm
SAMPLE_MM = 0.5          # spacing of return-path probes along a hot band, mm
BREAK_MIN = 0.5          # detour below this (mm) is mesh zigzag, not a break
DETOUR_LIMIT = 60.0      # Dijkstra radius past the straight distance, mm: farther counts as no path
LOOK_MM = 1.0            # field at a point off the fill (under a band): the nearest triangle within this, mm
BASE_REF, BASE_FILL = 1.0, 0.25   # field base on the reference plane / on other poured layers
K_DC, K_HF, K_BRIDGE, K_CUT = 1.0, 2.0, 4.0, 4.0
CAP = 3.0                # normalised DC and HF terms are capped at this many references
J_FLOOR = 0.01           # A/mm: sheet current below which the DC term is negligible (0.5 mV per 100 mm at 1 oz)
PAD_CAP = 5              # bridge and cut terms count at most this many pads behind
NECK_MAX = 2.5           # mm: a cut of the sheet narrower than this is a neck (other nets may use wider ones, priced)
NECK_REACH = 15.0        # mm: necks are looked for between each pad and the core this close to it
KEEP_MAX = 16            # at most this many keep polygons
CUT_BUDGET = 1.0         # strategy: reference-layer cut length budget, in board diagonals (uncalibrated)
HOP_MAX = 10.0           # strategy: a hop on the reference layer longer than this is a slot, mm (uncalibrated)
GRID_FILL = 0.45         # strategy: part fill above which a 2-layer board has no room for a plane (uncalibrated)


# ------------------------------------------------------------------------------------------------ inputs
def _pours(design):
    """[(net, layer, polygon)]: design.pours (io), else each plane layer's net over the whole outline."""
    ps = [(n, L, g) for n, L, g in getattr(design, "pours", None) or [] if L in design.layers]
    if ps:
        return ps
    return [(n, L, design.outline) for L, n in design.plane_layers.items() if L in design.layers]


def _rule(design, net, layer):
    pr = (getattr(design, "pour_rules", None) or {}).get((net, layer)) or {}
    ns = design.nets.get(net)
    clr = float(pr.get("clearance") or 0.0) or (ns.clearance if ns else design.min_clearance)
    mt = float(pr.get("min_thickness") or 0.0) or design.min_width
    mode = str(pr.get("connect") or "thermal").lower()
    solid = "solid" in mode or "full" in mode or "yes" in mode
    return clr, mt, solid


class _Pair:
    def __init__(self, design):
        self.d, self.cache = design, {}
        self.f = getattr(design, "pair_clearance", None)

    def __call__(self, a, b):
        k = (a, b) if a <= b else (b, a)
        v = self.cache.get(k)
        if v is None:
            ns = [self.d.nets[n].clearance for n in (a, b) if n in self.d.nets] or [self.d.min_clearance]
            v = max(ns)
            if callable(self.f) and a and b:
                try:
                    v = max(v, float(self.f(a, b)))
                except Exception:       # noqa: BLE001 - a rule failure falls back to the classes
                    pass
            self.cache[k] = v
        return v


def _hole_clr(design):
    hr = getattr(design, "hole_rules", None) or {}
    base = float(getattr(design, "hole_clearance", 0.0) or 0.0)
    return float(hr.get("hole_clearance_pth") or base), float(hr.get("hole_clearance_npth")
                                                              or hr.get("hole_clearance_pth") or base)


def _edge(design):
    hr = getattr(design, "hole_rules", None) or {}
    return max(design.edge_clearance, float(hr.get("edge_clearance") or 0.0))


def plan_items(design, plan):
    """Copper the state adds to the bodies: ([track dict], [ViaSite]) of every routed band's taut legs and vias,
    plus the part-attached ground-via slots (io.slot_items) at the current poses."""
    from . import io as iomod
    tracks, vias = [], []
    for bi, b in enumerate(plan.bands if plan is not None else []):
        if not b.routed:
            continue
        for L, pts in b.path:
            for p, q in zip(pts[:-1], pts[1:]):
                if math.dist(p, q) > 1e-9:
                    tracks.append({"net": b.net, "layer": L, "a": [float(p[0]), float(p[1])],
                                   "b": [float(q[0]), float(q[1])], "width": float(b.width), "band": bi})
        vias += list(b.vias)
    for body in design.bodies:
        sv, st = iomod.slot_items(design, body)
        vias += sv
        tracks += st
    return tracks, vias


# ------------------------------------------------------------------------------------------------ fill
def _fill(design, pair, net, layer, area, tracks, vias, holes):
    """(fill polygon, obstacle union) of the pour of `net` on `layer` as KiCad fills it (module docstring)."""
    clr, mt, solid = _rule(design, net, layer)
    edge = _edge(design)
    area = area.intersection(shapely.buffer(design.outline, -edge, join_style="mitre", mitre_limit=1.0))
    if area.is_empty:
        return Polygon(), Polygon()
    parts, own = [], []
    reach = area.buffer(clr + 2.0)
    for g, n, bi, pi in design.copper_on(layer):
        if n == net and n:
            if pi >= 0:
                own.append(g)       # pads take a thermal relief; module copper and slot vias join solid
        elif g.intersects(reach):
            parts.append(shapely.buffer(g, max(clr, pair(net, n), design.local_clearance(bi, pi)), quad_segs=4))
    for t in tracks:
        if t["layer"] == layer and t["net"] != net:
            seg = LineString([tuple(t["a"]), tuple(t["b"])])
            parts.append(shapely.buffer(seg, t["width"] / 2 + max(clr, pair(net, t["net"])), quad_segs=4))
    for v in vias:
        if v.net != net:
            parts.append(Point(v.x, v.y).buffer(v.size / 2 + max(clr, pair(net, v.net)), quad_segs=4))
    hpth, hnpth = _hole_clr(design)
    for (x, y, r, hn) in holes:
        if hn != net or not hn:
            parts.append(Point(x, y).buffer(r + max(clr, hpth if hn else hnpth), quad_segs=4))
    obst = shapely.union_all(parts) if parts else Polygon()
    fill = area.difference(obst) if parts else area
    if not solid and own:
        # thermal relief: the pour keeps the gap around the net's own pads; spokes join them (below)
        fill = fill.difference(shapely.union_all([shapely.buffer(g, SPOKE_GAP, quad_segs=4) for g in own]))
    if mt > 0 and not fill.is_empty:
        fill = shapely.buffer(shapely.buffer(fill, -mt / 2 + 1e-6, join_style="mitre", mitre_limit=1.0),
                              mt / 2 - 1e-6, join_style="mitre", mitre_limit=1.0)
    return shapely.make_valid(fill) if not fill.is_empty else Polygon(), obst


def _holes(design):
    out = []
    for b in design.bodies:
        for p in b.pads:
            if p.drill and p.drill > 0:
                c = b.place(p.shape).centroid
                out.append((c.x, c.y, p.drill / 2, p.net))
    return out


def _spoke_rects(g):
    """KiCad's four thermal spokes of a pad: along its axes, 45 degrees off for round pads."""
    c = np.asarray(g.centroid.coords[0])
    pts = np.asarray(g.exterior.coords)[:, :2]
    rmax = float(np.hypot(*(pts - c).T).max())
    rc = np.asarray(g.minimum_rotated_rectangle.exterior.coords)
    a0 = math.atan2(rc[1, 1] - rc[0, 1], rc[1, 0] - rc[0, 0])
    if g.area > 0.85 * math.pi * rmax * rmax:
        a0 += math.pi / 4
    out = []
    for k in range(4):
        u = np.array([math.cos(a0 + k * math.pi / 2), math.sin(a0 + k * math.pi / 2)])
        ext = float(((pts - c) @ u).max())
        out.append(LineString([c, c + u * (ext + SPOKE_GAP + SPOKE_W)]).buffer(SPOKE_W / 2, cap_style="flat"))
    return out


# ------------------------------------------------------------------------------------------------ mesh
def _seg(design):
    b = design.outline.bounds
    return max(1.0, min(4.0, 0.03 * max(b[2] - b[0], b[3] - b[1])))


def _mesh(fill, seg):
    """(verts, tris, shared edges [(t1, t2, length)]) of a CDT of the fill polygon (planner's mesher)."""
    if fill.is_empty:
        return np.zeros((0, 2)), np.zeros((0, 3), np.int64), np.zeros((0, 3))
    parts = meshmod.triangulate(fill, seg)
    if parts is None or not len(parts):
        return np.zeros((0, 2)), np.zeros((0, 3), np.int64), np.zeros((0, 3))
    xy = shapely.get_coordinates(parts)
    nc = shapely.get_num_coordinates(parts)
    keep = nc == 4
    starts = np.concatenate([[0], np.cumsum(nc)[:-1]])
    idx = (starts[keep][:, None] + np.arange(3)[None, :]).ravel()
    xy = xy[idx]
    key = np.round(xy / 1e-7).astype(np.int64)
    _, first, inv = np.unique(key, axis=0, return_index=True, return_inverse=True)
    verts = xy[first]
    tris = inv.reshape(-1, 3).astype(np.int64)
    p0, p1, p2 = verts[tris[:, 0]], verts[tris[:, 1]], verts[tris[:, 2]]
    a2 = (p1[:, 0] - p0[:, 0]) * (p2[:, 1] - p0[:, 1]) - (p1[:, 1] - p0[:, 1]) * (p2[:, 0] - p0[:, 0])
    tris = tris[np.abs(a2) > 1e-10]
    T = len(tris)
    ea = np.stack([tris[:, 1], tris[:, 2], tris[:, 0]], axis=1).ravel()
    eb = np.stack([tris[:, 2], tris[:, 0], tris[:, 1]], axis=1).ravel()
    lo, hi = np.minimum(ea, eb), np.maximum(ea, eb)
    ekey = lo * (len(verts) + 1) + hi
    order = np.argsort(ekey, kind="stable")
    sk = ekey[order]
    same = np.nonzero(sk[1:] == sk[:-1])[0]
    e1, e2 = order[same], order[same + 1]
    ok = e1 // 3 != e2 // 3
    e1, e2 = e1[ok], e2[ok]
    ln = np.linalg.norm(verts[lo[e1]] - verts[hi[e1]], axis=1)
    edges = np.stack([e1 // 3, e2 // 3, ln], axis=1) if len(e1) else np.zeros((0, 3))
    return verts, tris, edges if T else np.zeros((0, 3))


class _LayerFill:
    """One (net, layer): fill, its triangles and their global node ids."""

    def __init__(self, net, layer, zone, fill, obst, verts, tris, off):
        self.net, self.layer, self.zone, self.fill, self.obst = net, layer, zone, fill, obst
        self.verts, self.tris, self.off = verts, tris, off
        self.polys = shapely.polygons(verts[tris]) if len(tris) else np.empty(0, dtype=object)
        self.centroid = verts[tris].mean(axis=1) if len(tris) else np.zeros((0, 2))
        q0, q1, q2 = (verts[tris[:, k]] for k in range(3)) if len(tris) else (np.zeros((0, 2)),) * 3
        self.area = 0.5 * np.abs((q1[:, 0] - q0[:, 0]) * (q2[:, 1] - q0[:, 1])
                                 - (q1[:, 1] - q0[:, 1]) * (q2[:, 0] - q0[:, 0])) if len(tris) else np.zeros(0)
        self.tree = shapely.STRtree(self.polys) if len(tris) else None
        shapely.prepare(self.fill)
        shapely.prepare(self.zone)

    def touching(self, geom, min_area):
        """[(triangle, overlap area)] of the triangles geom overlaps by at least min_area."""
        if self.tree is None or geom.is_empty:
            return []
        hit = self.tree.query(geom, predicate="intersects")
        if not len(hit):
            return []
        ov = shapely.area(shapely.intersection(self.polys[hit], geom))
        return [(int(t), float(a)) for t, a in zip(hit, ov) if a >= min_area]


# ------------------------------------------------------------------------------------------------ state
class GroundState:
    """The solved ground of a design at one plan. See the module docstring; built by solve()."""

    def __init__(self):
        self.fills = []              # [_LayerFill]
        self.nets = []
        self.node_xy = np.zeros((0, 2))
        self.node_kind = []          # 'tri' | 'pad' | 'via' | 'seg'
        self.node_net = []
        self.node_ref = []           # tri: (fill index, triangle); pad: (body, pad); via: ViaSite; seg: track dict
        self.edges = np.zeros((0, 4))   # i, j, conductance S, length mm
        self.comp = np.zeros(0, np.int64)
        self.main = {}               # net -> main component id (None: no fill)
        self.V = np.zeros(0)
        self.inj = np.zeros(0)
        self.J = {}                  # fill index -> |J| per triangle, A/mm
        self.shadow = {}             # fill index -> HF shadow weight per triangle, A
        self.bridge_w = {}           # fill index -> bridge term per triangle
        self.cut_polys = {}          # layer -> [(polygon, value)]
        self.islands, self.bridges, self.breaks, self.keep = [], [], [], []
        self.dc, self.vias, self.unreferenced = {}, {}, {}
        self.ref_layer = None
        self.spokes = {}
        self.pad_names = {}             # (body, pad, layer) -> thermal spokes that reach the fill
        self.seconds = 0.0
        self._field = {}             # fill index -> field value per triangle (without base and cuts)

    # -- price field for the planner ------------------------------------------------------------------------
    def field(self, layer, xs, ys):
        """Extra cost per mm for another net's band at (xs, ys) on `layer`, as the multiplier offset the planner
        uses (cost x (1 + field)). Zero off the pours."""
        xs = np.asarray(xs, float).reshape(-1)
        ys = np.asarray(ys, float).reshape(-1)
        out = np.zeros(len(xs))
        if not len(xs):
            return out
        pts = shapely.points(np.stack([xs, ys], axis=1))
        for fi, F in enumerate(self.fills):
            if F.layer != layer:
                continue
            inside = shapely.contains_xy(F.zone, xs, ys)
            if not inside.any():
                continue
            base = BASE_REF if layer == self.ref_layer else BASE_FILL
            val = np.where(inside, base, 0.0)
            vals = self._field.get(fi)
            if F.tree is not None and vals is not None:
                idx = np.nonzero(inside)[0]
                qi, ti = F.tree.query_nearest(pts[idx], max_distance=LOOK_MM, all_matches=False)
                add = np.zeros(len(idx))
                np.maximum.at(add, qi, vals[ti])
                val[idx] += add
            out += val
        for poly, v in self.cut_polys.get(layer, []):
            out += np.where(shapely.contains_xy(poly, xs, ys), v, 0.0)
        return out

    def _pname(self, bi, pi):
        return self.pad_names.get((bi, pi), f"{bi}.{pi}")

    # -- report ----------------------------------------------------------------------------------------------
    def report(self):
        """Plain dict (JSON-able) of the ground at this state; see the module docstring."""
        pours = {}
        for F in self.fills:
            pours[f"{F.net}@{F.layer}"] = dict(zone_mm2=round(F.zone.area, 1), fill_mm2=round(F.fill.area, 1),
                                               share=round(F.fill.area / max(F.zone.area, 1e-9), 3),
                                               triangles=int(len(F.tris)))
        br = sorted(self.breaks, key=lambda b: -(b["detour_mm"] if b["detour_mm"] is not None else 1e9))
        nets = {}
        for b in br:
            d = b["detour_mm"] if b["detour_mm"] is not None else DETOUR_LIMIT
            nets[b["net"]] = nets.get(b["net"], 0.0) + d
        return dict(
            nets=list(self.nets),
            islands=dict(count=len(self.islands), pads=sum(len(i["pads"]) for i in self.islands),
                         items=[dict(net=i["net"], pads=[f"{r}.{n}" for r, n in i["names"]], why=i["why"],
                                     cut=[dict(band=c, net=n) for c, n in i["cut"]][:6]) for i in self.islands]),
            bridges=dict(count=len(self.bridges),
                         items=[dict(net=b["net"], layer=b["layer"], kind=b["kind"], width_mm=round(b["width"], 2),
                                     at=[round(b["at"][0], 2), round(b["at"][1], 2)], pads_behind=b["pads_behind"],
                                     names=[f"{r}.{n}" for r, n in b["names"][:6]]) for b in self.bridges[:20]]),
            keep=len(self.keep),
            starved=sorted(f"{self._pname(bi, pi)}@{L}" for (bi, pi, L), v in self.spokes.items() if v == 1),
            dc=self.dc,
            breaks=dict(count=len(br), total_detour_mm=round(sum(b["detour_mm"] or 0.0 for b in br), 1),
                        open=sum(1 for b in br if b["detour_mm"] is None),
                        worst_nets=sorted(((n, round(v, 1)) for n, v in nets.items()), key=lambda x: -x[1])[:6],
                        items=[dict(net=b["net"], band=b["band"], layer=b["layer"], ref=b["ref"],
                                    at=[round(b["at"][0], 2), round(b["at"][1], 2)],
                                    detour_mm=None if b["detour_mm"] is None else round(b["detour_mm"], 1),
                                    span_mm=round(b["span_mm"], 1)) for b in br[:12]]),
            unreferenced_mm={n: round(v, 1) for n, v in sorted(self.unreferenced.items())},
            vias=self.vias,
            pours=pours,
            ref_layer=self.ref_layer,
            seconds=round(self.seconds, 3),
        )


# ------------------------------------------------------------------------------------------------ solve
INNER_PLANE_SHARE = 0.6   # an inner pour of one net over this share of the board is the reference plane (grounds)


def _ref_layer(design, pours):
    """The reference plane: the poured layer opposite most of the parts (the only poured one if just one)."""
    layers = sorted({L for _, L, _ in pours}, key=design.layers.index)
    if not layers:
        return None
    if len(layers) == 1:
        return layers[0]
    front = sum(b.outline.area for b in design.bodies if b.side == "F" and b.outline is not None)
    back = sum(b.outline.area for b in design.bodies if b.side == "B" and b.outline is not None)
    # 4-layer support (2026-12): an inner layer poured over most of the board by one net is the reference plane
    # (the one nearest the parts), not the far outer layer
    inner = [L for L in layers if L not in (design.layers[0], design.layers[-1])
             and max((shapely.union_all([g for n2, L2, g in pours if n2 == n and L2 == L]).area
                      for n in {n for n, L2, _ in pours if L2 == L}), default=0.0)
             >= INNER_PLANE_SHARE * design.outline.area]
    if inner:
        return inner[0] if front >= back else inner[-1]
    return layers[-1] if front >= back else layers[0]


def _ics_caps(design):
    try:
        from .io import _brief_parts
        return _brief_parts(design)
    except Exception:       # noqa: BLE001 - no brief: parts with many pads count as ICs
        return set(), set()


def solve(design, plan) -> GroundState:
    """The ground of `design` at `plan` (module docstring). Never raises on a design without pours: the state is
    then empty and its field zero."""
    t0 = time.time()
    st = GroundState()
    budget.charge("el_sheet", 1)                   # counted work (haslam.budget); triangles below
    pours = _pours(design)
    nets = sorted({n for n, _, _ in pours if n in design.nets})
    st.nets = nets
    st.ref_layer = _ref_layer(design, [p for p in pours if p[0] in nets])
    if not nets:
        st.seconds = time.time() - t0
        return st
    tracks, vias = plan_items(design, plan)
    holes = _holes(design)
    pair = _Pair(design)
    seg = _seg(design)
    xy, kind, nref, nnet = [], [], [], []
    ei, ej, eg, el = [], [], [], []

    def node(k, net, ref, p):
        xy.append((float(p[0]), float(p[1])))
        kind.append(k)
        nref.append(ref)
        nnet.append(net)
        return len(xy) - 1

    def edge(i, j, g, d):
        if i != j and g > 0:
            ei.append(i)
            ej.append(j)
            eg.append(g)
            el.append(max(d, 1e-3))

    # fills and their triangles
    by = {}
    for n, L, g in pours:
        if n in nets:
            by.setdefault((n, L), []).append(g)
    for (n, L) in sorted(by, key=lambda k: (k[0], design.layers.index(k[1]))):
        zone = shapely.union_all(by[(n, L)])
        fill, obst = _fill(design, pair, n, L, zone, tracks, vias, holes)
        verts, tris, sh = _mesh(fill, seg)
        F = _LayerFill(n, L, zone, fill, obst, verts, tris, len(xy))
        for t in range(len(tris)):
            node("tri", n, (len(st.fills), t), F.centroid[t])
        st.fills.append(F)
        if len(sh):
            t1, t2 = sh[:, 0].astype(np.int64), sh[:, 1].astype(np.int64)
            d = np.linalg.norm(F.centroid[t1] - F.centroid[t2], axis=1)
            g = sh[:, 2] / (SHEET_OHM * np.maximum(d, 0.02))
            ei.extend((t1 + F.off).tolist())
            ej.extend((t2 + F.off).tolist())
            eg.extend(g.tolist())
            el.extend(np.maximum(d, 1e-3).tolist())
    fill_of = {(F.net, F.layer): fi for fi, F in enumerate(st.fills)}

    def tri_node(fi, t):
        return st.fills[fi].off + t

    # pads of the nets
    pad_node = {}
    for n in nets:
        for bi, pi in design.nets[n].pins:
            b = design.bodies[bi]
            p = b.pads[pi]
            g = b.place(p.shape)
            c = g.centroid
            k = node("pad", n, (bi, pi), (c.x, c.y))
            pad_node[(bi, pi)] = k
            for L in design.pad_layers(b, p):
                fi = fill_of.get((n, L))
                if fi is None:
                    continue
                F = st.fills[fi]
                _clr, mt, solid = _rule(design, n, L)
                amin = 0.5 * mt * mt
                if solid:
                    for t, a in F.touching(g.buffer(0.01), amin):
                        edge(k, tri_node(fi, t), math.sqrt(a) / (SHEET_OHM * 0.1),
                             float(np.hypot(*(F.centroid[t] - (c.x, c.y)))))
                    continue
                live = 0
                for rect in _spoke_rects(g):
                    arm = rect.difference(g)
                    if not F.obst.is_empty and arm.intersects(F.obst):
                        # other copper eats the spoke: what is left from the pad out must still reach the fill
                        arm = shapely.union_all([q for q in shapely.get_parts(arm.difference(F.obst))
                                                 if q.distance(g) < 1e-6])
                    if arm.is_empty:
                        continue
                    hits = F.touching(arm, amin)
                    live += 1 if hits else 0
                    tot = sum(a for _, a in hits) or 1.0
                    for t, a in hits:
                        dd = float(np.hypot(*(F.centroid[t] - (c.x, c.y))))
                        edge(k, tri_node(fi, t), (a / tot) * SPOKE_W / (SHEET_OHM * (SPOKE_GAP + SPOKE_W)), dd)
                st.spokes[(bi, pi, L)] = live
    # pads one footprint joins (same number on one part)
    seen = {}
    for (bi, pi), k in sorted(pad_node.items()):
        key = (bi, design.bodies[bi].pads[pi].ref, design.bodies[bi].pads[pi].number)
        if key[2] and key in seen:
            edge(k, seen[key], 1.0 / (SHEET_OHM * 0.1), 0.0)
        seen.setdefault(key, k)

    # vias of the nets: planned stubs and tree bands, part-attached slots
    via_nodes = []
    for v in vias:
        if v.net not in nets:
            continue
        k = node("via", v.net, v, (v.x, v.y))
        via_nodes.append(k)
        disc = Point(v.x, v.y).buffer(v.size / 2, quad_segs=8)
        for L in design.layers:
            fi = fill_of.get((v.net, L))
            if fi is None:
                continue
            F = st.fills[fi]
            hits = F.touching(disc, 1e-6)
            tot = sum(a for _, a in hits) or 1.0
            for t, a in hits:
                edge(k, tri_node(fi, t), (a / tot) * 2.0 / VIA_OHM,
                     float(np.hypot(*(F.centroid[t] - (v.x, v.y)))) + BOARD_MM / 2)
    # band segments of the nets (stubs, tree bands, slot straps): lumped conductors
    seg_nodes = []
    pad_geo = {k: design.bodies[bi].place(design.bodies[bi].pads[pi].shape) for (bi, pi), k in pad_node.items()}
    pad_lay = {k: set(design.pad_layers(design.bodies[bi], design.bodies[bi].pads[pi]))
               for (bi, pi), k in pad_node.items()}
    for t in tracks:
        if t["net"] not in nets:
            continue
        a, b = np.array(t["a"]), np.array(t["b"])
        ln = float(np.hypot(*(b - a)))
        k = node("seg", t["net"], t, (a + b) / 2)
        seg_nodes.append((k, t, LineString([tuple(a), tuple(b)]).buffer(t["width"] / 2, quad_segs=4)))
        gself = t["width"] / (SHEET_OHM * max(ln / 2, 0.05))
        fi = fill_of.get((t["net"], t["layer"]))
        if fi is not None:
            F = st.fills[fi]
            _clr, mt, _solid = _rule(design, t["net"], t["layer"])
            hits = F.touching(seg_nodes[-1][2], 0.5 * mt * mt)
            tot = sum(a_ for _, a_ in hits) or 1.0
            for tt, a_ in hits:
                edge(k, tri_node(fi, tt), gself * a_ / tot, float(np.hypot(*(F.centroid[tt] - (a + b) / 2))))
    if seg_nodes:
        geos = [g for _, _, g in seg_nodes]
        tree = shapely.STRtree(geos)
        for x, (k, t, g) in enumerate(seg_nodes):
            ln = math.dist(t["a"], t["b"])
            gself = t["width"] / (SHEET_OHM * max(ln / 2, 0.05))
            for y in tree.query(g, predicate="intersects"):
                k2, t2, _ = seg_nodes[int(y)]
                if y > x and t2["layer"] == t["layer"] and t2["net"] == t["net"]:
                    edge(k, k2, gself, math.dist(xy[k], xy[k2]))
            for pk, pg in pad_geo.items():
                if nnet[pk] == t["net"] and t["layer"] in pad_lay[pk] and pg.intersects(g):
                    edge(k, pk, gself, math.dist(xy[k], xy[pk]))
            for vk in via_nodes:
                v = nref[vk]
                if v.net == t["net"] and g.distance(Point(v.x, v.y)) <= v.size / 2:
                    edge(k, vk, gself, math.dist(xy[k], xy[vk]))

    st.pad_names = {k: f"{design.bodies[k[0]].pads[k[1]].ref}.{design.bodies[k[0]].pads[k[1]].number}"
                    for k in pad_node}
    st.node_xy = np.asarray(xy, float).reshape(-1, 2)
    st.node_kind, st.node_ref, st.node_net = kind, nref, nnet
    st.edges = np.stack([ei, ej, eg, el], axis=1) if ei else np.zeros((0, 4))
    N = len(xy)
    A = _adjacency(N, st.edges)
    _, comp = csgraph.connected_components(A, directed=False) if N else (0, np.zeros(0, np.int64))
    st.comp = np.asarray(comp)
    area = np.zeros(N)
    for F in st.fills:
        area[F.off:F.off + len(F.tris)] = F.area
    for n in nets:
        ids = np.array([i for i in range(N) if nnet[i] == n and kind[i] == "tri"], np.int64)
        if len(ids):
            ca = np.bincount(st.comp[ids], weights=area[ids])
            st.main[n] = int(np.argmax(ca))
        else:
            st.main[n] = None
    st.A, st.pad_node = A, dict(pad_node)
    _islands(design, st, pad_node, tracks, pair)
    _dc(design, st, pad_node, A)
    _bridges(design, st, pad_node, A, area)
    _hf(design, st, plan)
    _field_values(st)
    st.seconds = time.time() - t0
    return st


def pair_flow(st, net, a_pads, b_pads):
    """{fill index: |J| per triangle, A/mm} of 1 A driven through `net`'s copper (every layer, its vias) from the pads
    `a_pads` to `b_pads` ([(body, pad)], the current shared equally), with the same |J| per triangle as the DC solve
    (half the current through its links per mm of each link's width). The resistive (quasi-static) flow between
    two attachment points; {} when the two sides share no piece of copper."""
    pn = getattr(st, "pad_node", None) or {}
    A = getattr(st, "A", None)
    if A is None:
        return {}
    ka = [pn[k] for k in a_pads if k in pn]
    m = int(st.comp[ka[0]]) if ka else None          # the copper a's ground pads sit on (its main piece, normally)
    ka = [k for k in ka if st.comp[k] == m]
    kb = [pn[k] for k in b_pads if k in pn and st.comp[pn[k]] == m]
    if not ka or not kb or set(ka) & set(kb):
        return {}
    ids = np.nonzero(st.comp == m)[0]
    pos = {int(k): x for x, k in enumerate(ids)}
    b = np.zeros(len(ids))
    for k in ka:
        b[pos[k]] += 1.0 / len(ka)
    for k in kb:
        b[pos[k]] -= 1.0 / len(kb)
    Lp = csgraph.laplacian(A[ids][:, ids].tocsr()).tocsr()
    ref = pos[kb[0]]
    keep = np.arange(len(ids)) != ref
    x = np.zeros(len(ids))
    x[keep] = spsolve(Lp[keep][:, keep].tocsc(), b[keep])
    V = np.zeros(len(st.node_xy))
    V[ids] = x
    E = st.edges
    mask = np.isin(E[:, 0].astype(np.int64), ids)
    Ein = E[mask]
    i, j, g = Ein[:, 0].astype(np.int64), Ein[:, 1].astype(np.int64), Ein[:, 2]
    I = g * (V[i] - V[j])
    out = {}
    for fi, F in enumerate(st.fills):
        if F.net != net or not len(F.tris):
            continue
        J = np.zeros(len(F.tris))
        sel_i = (i >= F.off) & (i < F.off + len(F.tris))
        sel_j = (j >= F.off) & (j < F.off + len(F.tris))
        width = np.ones(len(I))
        tt = sel_i & sel_j
        width[tt] = g[tt] * SHEET_OHM * Ein[tt, 3]
        other_w = np.sqrt(np.maximum(F.area, 1e-6))
        np.add.at(J, i[sel_i] - F.off, 0.5 * np.abs(I[sel_i]) / np.where(tt[sel_i], width[sel_i],
                                                                          other_w[i[sel_i] - F.off]))
        np.add.at(J, j[sel_j] - F.off, 0.5 * np.abs(I[sel_j]) / np.where(tt[sel_j], width[sel_j],
                                                                          other_w[j[sel_j] - F.off]))
        out[fi] = J
    return out


def _adjacency(N, E):
    if not len(E):
        return coo_matrix((N, N)).tocsr()
    i, j, g = E[:, 0].astype(np.int64), E[:, 1].astype(np.int64), E[:, 2]
    M = coo_matrix((np.concatenate([g, g]), (np.concatenate([i, j]), np.concatenate([j, i]))), shape=(N, N))
    return M.tocsr()        # duplicates summed: parallel links are one conductance


def _names(design, keys):
    return sorted((design.bodies[bi].pads[pi].ref, design.bodies[bi].pads[pi].number) for bi, pi in keys)


# ------------------------------------------------------------------------------------------------ islands
def _islands(design, st, pad_node, tracks, pair):
    """Ground pads outside their net's main component, grouped by component, with the cut that isolates them: the
    other nets' band segments whose corridor (as the fill removed it, plus the minimum thickness) touches both the
    island's copper and the main copper."""
    groups = {}
    for (bi, pi), k in sorted(pad_node.items()):
        n = st.node_net[k]
        if st.main.get(n) is None or st.comp[k] != st.main[n]:
            groups.setdefault((n, int(st.comp[k])), []).append((bi, pi))
    if not groups:
        return
    corr = {}       # fill index -> (STRtree, corridors, tracks)

    def corridors(fi):
        if fi not in corr:
            F = st.fills[fi]
            clr, mt, _ = _rule(design, F.net, F.layer)
            ts = [t for t in tracks if t["layer"] == F.layer and t["net"] != F.net]
            if ts:
                lines = shapely.linestrings([[tuple(t["a"]), tuple(t["b"])] for t in ts])
                r = np.array([t["width"] / 2 + max(clr, pair(F.net, t["net"])) + mt for t in ts])
                g = shapely.buffer(lines, r, quad_segs=4)
                corr[fi] = (shapely.STRtree(g), g, ts)
            else:
                corr[fi] = (None, None, [])
        return corr[fi]

    poured = {(F.net, F.layer) for F in st.fills}
    for (n, c), keys in sorted(groups.items(), key=lambda kv: _names(design, kv[1])):
        cut, why = [], "isolated"
        if st.main.get(n) is None:
            why = "no pour fill"
        else:
            if not np.any((st.comp == c) & np.array([k == "tri" for k in st.node_kind])):
                b0, p0 = keys[0]
                lays = design.pad_layers(design.bodies[b0], design.bodies[b0].pads[p0])
                why = "no live spoke" if any((n, L) in poured for L in lays) else "off its pour, no via"
            for fi, F in enumerate(st.fills):
                if F.net != n or not len(F.tris):
                    continue
                tree, geo, ts = corridors(fi)
                if tree is None:
                    continue
                cid = st.comp[F.off:F.off + len(F.tris)]
                isl = list(F.polys[cid == c]) + [design.bodies[bi].place(design.bodies[bi].pads[pi].shape)
                                                 .buffer(SPOKE_GAP + SPOKE_W, quad_segs=4) for bi, pi in keys
                                                 if F.layer in design.pad_layers(design.bodies[bi],
                                                                                 design.bodies[bi].pads[pi])]
                if not isl:
                    continue
                cand = np.unique(tree.query(np.asarray(isl, dtype=object), predicate="dwithin", distance=0.05)[1])
                for x in cand:
                    hit = F.tree.query(geo[x], predicate="dwithin", distance=0.05)
                    if len(hit) and np.any(cid[hit] == st.main[n]):
                        cut.append((F.layer, ts[x], geo[x]))
            if cut:
                why = "cut by bands"
        st.islands.append(dict(net=n, comp=c, pads=keys, names=_names(design, keys), why=why,
                               cut=sorted({(t.get("band", -1), t["net"]) for _L, t, _g in cut}),
                               cut_geo=[(L, g, t["net"]) for L, t, g in cut]))
        # the island's cut is priced: the band there is what strands these pads
        val = K_CUT * min(len(keys), PAD_CAP)
        for L, _t, g in cut:
            st.cut_polys.setdefault(L, []).append((g, val))


# ------------------------------------------------------------------------------------------------ DC
def _injections(design, st, pad_node):
    """Per node A (positive into the copper) per net, and the source-return node of each net."""
    inj = np.zeros(len(st.node_xy))
    src = {}
    cur = getattr(design, "pad_currents", None) or {}
    ics, _caps = _ics_caps(design)
    for n in st.nets:
        keys = [(bi, pi) for (bi, pi) in pad_node if st.node_net[pad_node[(bi, pi)]] == n]
        tok = {}
        for bi, pi in keys:
            p = design.bodies[bi].pads[pi]
            tok.setdefault(f"{p.ref}.{p.number}", []).append(pad_node[(bi, pi)])
        known = {t: cur[t] for t in tok if t in cur and abs(cur[t]) > 0}
        if known:
            for t, a in known.items():
                for k in tok[t]:
                    inj[k] += a / len(tok[t])
        else:
            for bi, pi in keys:
                b = design.bodies[bi]
                is_ic = b.name in ics or (not ics and len(b.pads) >= 8 and not b.pads[pi].through)
                if is_ic:
                    inj[pad_node[(bi, pi)]] += DEFAULT_PIN_A
        nodes = [pad_node[k] for k in keys]
        if not nodes:
            continue
        neg = [k for k in nodes if inj[k] < 0]
        if neg:
            s = min(neg, key=lambda k: (inj[k], k))
        else:
            # no source in the plan: the return is at a connector (fixed or through-hole part), else the first pad
            conn = [pad_node[(bi, pi)] for bi, pi in sorted(keys)
                    if design.bodies[bi].fixed or design.bodies[bi].pads[pi].through]
            s = conn[0] if conn else nodes[0]
        resid = float(inj[nodes].sum())
        inj[s] -= resid             # the plan's other returns (and defaults) balance at the source return
        src[n] = s
    return inj, src


def _dc(design, st, pad_node, A):
    inj, src = _injections(design, st, pad_node)
    st.inj = inj
    N = len(st.node_xy)
    V = np.zeros(N)
    st.dc = {}
    E = st.edges
    for n in st.nets:
        m = st.main.get(n)
        s = src.get(n)
        if m is None or s is None:
            st.dc[n] = dict(solved=False, why="no fill" if m is None else "no pads")
            continue
        ids = np.nonzero((st.comp == m) & np.array([x == n for x in st.node_net]))[0]
        stranded = float(sum(abs(inj[k]) for k in pad_node.values() if st.node_net[k] == n and st.comp[k] != m))
        note = None
        if st.comp[s] != m:
            # the source return is stranded: the main sheet is referred to its most negative pad (the return
            # the plan sends most current to), else its first pad
            inmain = [k for k in pad_node.values() if st.node_net[k] == n and st.comp[k] == m]
            if not inmain:
                st.dc[n] = dict(solved=False, why="no pad on the main fill", stranded_A=round(stranded, 4))
                continue
            note = f"source return {_pad_name(design, st, s)} is on an island"
            s = min(inmain, key=lambda k: (inj[k], k))
        # injections stranded on islands do not flow; the main sheet's own must balance: the larger side (loads
        # or returns) is scaled to the smaller, so a stranded load also removes its return current
        b = inj[ids].copy()
        pos, neg = b[b > 0].sum(), -b[b < 0].sum()
        if pos > 0 and neg > 0:
            if pos > neg:
                b[b > 0] *= neg / pos
            else:
                b[b < 0] *= pos / neg
        inj[ids] = b
        # the source return is the reference (0 V)
        Lp = csgraph.laplacian(A[ids][:, ids].tocsr()).tocsr()
        keep = ids != s
        x = np.zeros(len(ids))
        if keep.sum():
            x[keep] = spsolve(Lp[keep][:, keep].tocsc(), b[keep])
        V[ids] = x
        # stats
        mask = np.isin(E[:, 0].astype(np.int64), ids) if len(E) else np.zeros(0, bool)
        Ein = E[mask]
        i, j, g = Ein[:, 0].astype(np.int64), Ein[:, 1].astype(np.int64), Ein[:, 2]
        I = g * (V[i] - V[j])
        P = float((g * (V[i] - V[j]) ** 2).sum())
        loads = [k for k in pad_node.values() if st.node_net[k] == n and st.comp[k] == m and inj[k] > 0]
        worst = max(loads, key=lambda k: V[k] - V[s]) if loads else None
        total = float(sum(inj[k] for k in loads))
        # |J| per triangle: half the current through its links, per mm of each link's width
        for fi, F in enumerate(st.fills):
            if F.net != n or not len(F.tris):
                continue
            J = np.zeros(len(F.tris))
            sel_i = (i >= F.off) & (i < F.off + len(F.tris))
            sel_j = (j >= F.off) & (j < F.off + len(F.tris))
            width = np.ones(len(I))
            tt = sel_i & sel_j
            # tri-tri links carry their shared edge length as width: g = w / (R d)
            width[tt] = g[tt] * SHEET_OHM * Ein[tt, 3]
            other_w = np.sqrt(np.maximum(F.area, 1e-6))
            np.add.at(J, i[sel_i] - F.off, 0.5 * np.abs(I[sel_i]) / np.where(tt[sel_i], width[sel_i],
                                                                              other_w[i[sel_i] - F.off]))
            np.add.at(J, j[sel_j] - F.off, 0.5 * np.abs(I[sel_j]) / np.where(tt[sel_j], width[sel_j],
                                                                              other_w[j[sel_j] - F.off]))
            st.J[fi] = J
        # vias: the current through each one (half the current in its links: what enters leaves)
        flow = np.zeros(N)
        np.add.at(flow, i, np.abs(I))
        np.add.at(flow, j, np.abs(I))
        vk = [k for k in range(N) if st.node_net[k] == n and st.node_kind[k] == "via"]
        top = max(vk, key=lambda k: (flow[k], -k)) if vk else None
        n_tht = sum(1 for k in pad_node.values() if st.node_net[k] == n
                    and design.bodies[st.node_ref[k][0]].pads[st.node_ref[k][1]].through)
        ta = 0.5 * float(flow[top]) if top is not None else 0.0
        st.vias[n] = dict(vias=len(vk), through_pads=n_tht, largest_A=round(ta, 4),
                          largest_share=round(ta / total, 3) if total > 0 else 0.0,
                          at=None if top is None else [round(float(v), 2) for v in st.node_xy[top]])
        st.dc[n] = dict(solved=True, note=note, total_A=round(total, 4), stranded_A=round(stranded, 4),
                        worst_drop_mV=round(1e3 * float(V[worst] - V[s]), 3) if worst is not None else 0.0,
                        worst_pad=_pad_name(design, st, worst), source_pad=_pad_name(design, st, s),
                        dissipation_mW=round(1e3 * P, 4),
                        max_J_A_per_mm=round(max((float(J_.max()) for fi, J_ in st.J.items()
                                                  if st.fills[fi].net == n and len(J_)), default=0.0), 4))
    st.V = V


def _pad_name(design, st, k):
    if k is None or st.node_kind[k] != "pad":
        return None
    bi, pi = st.node_ref[k]
    p = design.bodies[bi].pads[pi]
    return f"{p.ref}.{p.number}"


# ------------------------------------------------------------------------------------------------ bridges
def _bridges(design, st, pad_node, A, area):
    """Single points of failure of each net's main component: (1) links that are the only way for some ground pads
    (Tarjan's bridges of the node graph, kept where an end is a pad, via or track: a pad's last spoke, the one via
    or track that joins a group; bridges between two triangles are mostly mesh artifacts, since inside one cell
    the dual of a triangulation is a tree); (2) necks of the sheet: for each pad a local minimum cut
    (max flow, capacities = shared triangle edge lengths, own copper links unlimited) to the sheet NECK_REACH away;
    a cut narrower than NECK_MAX is a neck. Each with the pads behind it; necks price their triangles and the
    widest-reaching ones become keep polygons."""
    N = len(st.node_xy)
    E = st.edges
    if not N or not len(E):
        return
    is_pad = np.zeros(N, bool)
    for k in pad_node.values():
        is_pad[k] = True
    st.bridge_w = {}
    _single_links(design, st, A, area, is_pad)
    _necks(design, st, pad_node, is_pad)
    st.bridges.sort(key=lambda b: (-b["pads_behind"], b["kind"] != "neck", b["at"]))
    keep, seen = [], set()
    for b in st.bridges:
        if b["kind"] == "neck" and len(keep) < KEEP_MAX:
            fi = b["fill"]
            key = (fi, tuple(b["tris"]))
            if key in seen:
                continue
            seen.add(key)
            keep.append((st.fills[fi].layer, shapely.union_all(st.fills[fi].polys[list(b["tris"])])))
    st.keep = keep


def _single_links(design, st, A, area, is_pad):
    N = len(st.node_xy)
    indptr, indices = A.indptr, A.indices
    for n in st.nets:
        m = st.main.get(n)
        if m is None:
            continue
        roots = np.nonzero((st.comp == m) & np.array([x == n for x in st.node_net]))[0]
        if not len(roots):
            continue
        root = int(roots[0])
        disc = np.full(N, -1, np.int64)
        low = np.zeros(N, np.int64)
        parent = np.full(N, -1, np.int64)
        sub_area, sub_pad, sub_n = area.copy(), is_pad.astype(np.int64), np.ones(N, np.int64)
        stack = [(root, indptr[root])]
        disc[root] = low[root] = 0
        timer, found = 1, []
        while stack:
            u, ptr = stack[-1]
            if ptr < indptr[u + 1]:
                stack[-1] = (u, ptr + 1)
                v = int(indices[ptr])
                if v == parent[u]:
                    continue
                if disc[v] < 0:
                    parent[v] = u
                    disc[v] = low[v] = timer
                    timer += 1
                    stack.append((v, indptr[v]))
                else:
                    low[u] = min(low[u], disc[v])
            else:
                stack.pop()
                p = parent[u]
                if p >= 0:
                    low[p] = min(low[p], low[u])
                    sub_area[p] += sub_area[u]
                    sub_pad[p] += sub_pad[u]
                    sub_n[p] += sub_n[u]
                    if low[u] > disc[p]:
                        found.append((int(p), u))
        tot_area, tot_pad = sub_area[root], sub_pad[root]
        for p, u in found:
            kinds = {st.node_kind[p], st.node_kind[u]}
            if kinds == {"tri"}:
                continue
            inside = sub_area[u] < tot_area / 2 or (sub_area[u] == 0 and sub_pad[u] <= tot_pad / 2)
            behind = int(sub_pad[u]) if inside else int(tot_pad - sub_pad[u])
            if behind <= 0:
                continue
            in_sub = (disc >= disc[u]) & (disc < disc[u] + sub_n[u])
            side = in_sub if inside else (disc >= 0) & ~in_sub
            keys = [st.node_ref[k] for k in np.nonzero(side & is_pad)[0]]
            kindname = "via" if "via" in kinds else "spoke" if "pad" in kinds else "track"
            at = (st.node_xy[p] + st.node_xy[u]) / 2
            st.bridges.append(dict(net=n, kind=kindname, layer=None, width=0.0, at=(float(at[0]), float(at[1])),
                                   pads_behind=behind, names=_names(design, keys)))


def _necks(design, st, pad_node, is_pad):
    N = len(st.node_xy)
    E = st.edges
    i, j = E[:, 0].astype(np.int64), E[:, 1].astype(np.int64)
    is_tri = np.array([k == "tri" for k in st.node_kind])
    tt = is_tri[i] & is_tri[j]
    BIG = 10 ** 9
    # capacity in um: a triangle edge carries its shared length, own copper (spokes, vias, tracks) is unlimited
    cap = np.where(tt, np.round(E[:, 2] * SHEET_OHM * E[:, 3] * 1000.0), BIG).astype(np.int64)
    # the core of each poured layer: its largest piece that survives an erosion by half a neck; a pad joined to
    # it only through a cut narrower than NECK_MAX sits behind a neck
    core = np.zeros(N, bool)
    for F in st.fills:
        if not len(F.tris) or st.main.get(F.net) is None:
            continue
        er = [g for g in shapely.get_parts(shapely.buffer(F.fill, -NECK_MAX / 2, quad_segs=2)) if not g.is_empty]
        if not er:
            continue
        big = max(er, key=lambda g: g.area)
        inside = shapely.contains_xy(big, F.centroid[:, 0], F.centroid[:, 1])
        ids = np.arange(F.off, F.off + len(F.tris))
        core[ids] = inside & (st.comp[ids] == st.main[F.net])
    D = _distance_graph(st)
    done = {}
    for (bi, pi), k in sorted(pad_node.items()):
        n = st.node_net[k]
        if st.main.get(n) is None or st.comp[k] != st.main[n]:
            continue
        dist = csgraph.dijkstra(D, directed=False, indices=k, limit=NECK_REACH)
        ball = np.nonzero(np.isfinite(dist))[0]
        far = ball[core[ball]]
        if not len(far):
            # no core nearby: the pad's whole sheet takes part (rare, and exactly where necks hide)
            ball = np.nonzero(st.comp == st.comp[k])[0]
            far = ball[core[ball]]
            if not len(far):
                continue
        local = {int(x): y for y, x in enumerate(ball)}
        sel = np.array([(a in local) and (b in local) for a, b in zip(i, j)]) if len(i) else np.zeros(0, bool)
        a = np.array([local[x] for x in i[sel]], np.int64)
        b = np.array([local[x] for x in j[sel]], np.int64)
        c = cap[sel]
        S, T = len(ball), len(ball) + 1
        rows = np.concatenate([a, b, [S], np.array([local[x] for x in far], np.int64)])
        cols = np.concatenate([b, a, [local[k]], np.full(len(far), T)])
        caps = np.concatenate([c, c, [BIG], np.full(len(far), BIG)])
        M = coo_matrix((np.minimum(caps, 2 ** 31 - 1).astype(np.int32), (rows, cols)), shape=(T + 1, T + 1)).tocsr()
        M.sum_duplicates()
        res = csgraph.maximum_flow(M, S, T)
        width = res.flow_value / 1000.0
        if width >= NECK_MAX:
            continue
        # the source side of the minimum cut: reachable from S through edges with residual capacity
        F = res.flow.tocsr()
        R = (M - F).tocsr()
        R.data[R.data < 0] = 0
        R.eliminate_zeros()
        Fr = (-F).tocsr()            # reverse residual: flow on (v, u) can be pushed back
        Fr.data[Fr.data < 0] = 0
        Fr.eliminate_zeros()
        reach = csgraph.breadth_first_order((R + Fr).tocsr(), S, directed=True, return_predecessors=False)
        src = np.zeros(T + 1, bool)
        src[reach] = True
        cut = [e for e, (x, y) in zip(np.nonzero(sel)[0], zip(a, b)) if src[x] != src[y] and tt[e]]
        if not cut:
            continue
        behind = [ball[x] for x in np.nonzero(src[:S])[0] if is_pad[ball[x]]]
        keys = [st.node_ref[x] for x in behind]
        # a cut may cross several fills (a neck on two layers at once): one neck per fill, its own triangles
        # (taking every cut triangle as the first edge's fill's indexed past that fill: IndexError, 2026-12-05)
        by_fill = {}
        for e in cut:
            for x in (i[e], j[e]):
                fx, tx = st.node_ref[int(x)]
                by_fill.setdefault(fx, set()).add(tx)
        for fi, ts in sorted(by_fill.items()):
            tris = sorted(ts)
            key = (fi, tuple(tris))
            if key in done:
                continue
            done[key] = True
            ce = [e for e in cut if st.node_ref[int(i[e])][0] == fi]
            at = st.node_xy[np.concatenate([i[ce], j[ce]])].mean(axis=0)
            st.bridges.append(dict(net=n, kind="neck", layer=st.fills[fi].layer, width=width, fill=fi, tris=tris,
                                   at=(float(at[0]), float(at[1])), pads_behind=len(keys),
                                   names=_names(design, keys)))
            bw = st.bridge_w.setdefault(fi, np.zeros(len(st.fills[fi].tris)))
            # price the whole narrow stretch, not only the triangles of the minimum cut: a band crossing the neck
            # anywhere along it cuts it just the same, and where the cut lands depends on the mesh
            tris = _neck_stretch(st.fills[fi], tris)
            bw[tris] = np.maximum(bw[tris], K_BRIDGE * min(len(keys), PAD_CAP))


def _neck_stretch(F, cut_tris):
    """Triangles of fill F in the narrow stretch (local width under NECK_MAX) that contains the cut's triangles."""
    if not len(cut_tris) or F.zone is None or F.zone.is_empty:
        return list(cut_tris)
    width = 2.0 * shapely.distance(shapely.points(F.centroid), F.zone.boundary)
    narrow = np.nonzero(width < NECK_MAX)[0]
    if not len(narrow):
        return list(cut_tris)
    from shapely.ops import unary_union
    region = unary_union([F.polys[k].buffer(1e-6) for k in narrow])
    seeds = unary_union([F.polys[k] for k in cut_tris])
    parts = [p for p in getattr(region, "geoms", [region]) if p.intersects(seeds)]
    if not parts:
        return list(cut_tris)
    keep = unary_union(parts)
    inside = shapely.contains_xy(keep, F.centroid[narrow, 0], F.centroid[narrow, 1])
    return sorted(set(cut_tris) | set(narrow[inside].tolist()))


# ------------------------------------------------------------------------------------------------ HF
def _layer_gap(design):
    n = max(len(design.layers), 2)
    t = float(getattr(design, "board_thickness", None) or BOARD_MM)
    return max(t - 0.07, 0.1) / (n - 1)


def _hf(design, st, plan):
    """Shadows and return breaks of the hot bands (module docstring)."""
    if plan is None or not st.fills:
        return
    h = _layer_gap(design)
    reach = min(REACH_K * h, REACH_MAX)
    Gd = None
    by_layer = {}
    for fi, F in enumerate(st.fills):
        by_layer.setdefault(F.layer, []).append(fi)
    for bi, band in enumerate(plan.bands):
        ns = design.nets.get(band.net)
        if ns is None or not band.routed or band.net in st.nets or ns.tension < HF_TENSION:
            continue
        amps = max(ns.current, HF_AMPS)
        for L, pts in band.path:
            if len(pts) < 2:
                continue
            line = LineString(pts)
            li = design.layers.index(L)
            # reference: the nearest other poured layer (directly opposite), else this layer (beside the band)
            others = sorted((fi for fi in range(len(st.fills)) if st.fills[fi].layer != L
                             and st.fills[fi].net in st.nets),
                            key=lambda fi: (abs(design.layers.index(st.fills[fi].layer) - li), fi))
            same = [fi for fi in by_layer.get(L, [])]
            probes = _samples(line, SAMPLE_MM)
            ref_fi = []
            for p in probes:
                hit = next((fi for fi in others if shapely.contains_xy(st.fills[fi].zone, p[0], p[1])), None)
                if hit is None:
                    hit = next((fi for fi in same if shapely.contains_xy(st.fills[fi].zone, p[0], p[1])), None)
                ref_fi.append(hit)
            unref = sum(1 for x in ref_fi if x is None)
            if unref:
                st.unreferenced[band.net] = st.unreferenced.get(band.net, 0.0) + unref * line.length / max(
                    len(probes), 1)
            for fi in sorted({x for x in ref_fi if x is not None}):
                F = st.fills[fi]
                if F.tree is None:
                    continue
                hit = F.tree.query(line, predicate="dwithin", distance=reach)
                if not len(hit):
                    continue
                d = shapely.distance(shapely.points(F.centroid[hit]), line)
                w = amps / (1.0 + (d / h) ** 2)
                sh = st.shadow.setdefault(fi, np.zeros(len(F.tris)))
                np.add.at(sh, hit, w)
            # breaks: probes where the return copper is cut
            if Gd is None:
                Gd = _distance_graph(st)
            _breaks(design, st, Gd, bi, band, L, line, probes, ref_fi, reach)


def _samples(line, step):
    n = max(2, int(math.ceil(line.length / step)) + 1)
    return [tuple(line.interpolate(t, normalized=True).coords[0]) for t in np.linspace(0.0, 1.0, n)]


def _distance_graph(st):
    N = len(st.node_xy)
    E = st.edges
    if not len(E):
        return coo_matrix((N, N)).tocsr()
    i, j, d = E[:, 0].astype(np.int64), E[:, 1].astype(np.int64), E[:, 3]
    M = coo_matrix((np.concatenate([d, d]), (np.concatenate([i, j]), np.concatenate([j, i]))), shape=(N, N)).tocsr()
    M.sum_duplicates()
    return M


def _nearest_tri(F, p, reach):
    if F.tree is None:
        return None
    hit = F.tree.query_nearest(Point(p), max_distance=reach, all_matches=False)
    return int(hit[0]) if len(hit) else None


def _breaks(design, st, Gd, bi, band, L, line, probes, ref_fi, reach):
    """Return breaks of one hot leg: runs of probes whose return copper under (or beside) the path is cut."""
    rails = {}

    def rail_ok(fi, a, b):
        """The return can run straight from probe a to b: under the path on another layer, or beside it on the
        same layer (either side)."""
        F = st.fills[fi]
        if F.layer != L:
            return bool(shapely.covers(F.fill, LineString([a, b])))
        off = band.width / 2 + _rule(design, F.net, F.layer)[0] + _rule(design, F.net, F.layer)[1] / 2 + 0.05
        for sgn in (1, -1):
            key = (fi, sgn)
            if key not in rails:
                try:
                    rails[key] = line.offset_curve(sgn * off)
                except Exception:       # noqa: BLE001 - a degenerate offset: that side counts as cut
                    rails[key] = None
            r = rails[key]
            if r is None or r.is_empty:
                continue
            pa, pb = r.interpolate(r.project(Point(a))), r.interpolate(r.project(Point(b)))
            if shapely.covers(F.fill, LineString([pa, pb])) if pa.distance(pb) > 1e-9 else \
                    shapely.covers(F.fill, pa):
                return True
        return False

    k = 0
    n = len(probes)
    while k < n - 1:
        fi = ref_fi[k]
        if fi is None or ref_fi[k + 1] != fi or rail_ok(fi, probes[k], probes[k + 1]):
            k += 1
            continue
        # a cut run starts at k: extend while the next steps stay cut
        j = k + 1
        while j < n - 1 and ref_fi[j + 1] == fi and not rail_ok(fi, probes[j], probes[j + 1]):
            j += 1
        F = st.fills[fi]
        span = sum(math.dist(probes[x], probes[x + 1]) for x in range(k, j))
        ta = _nearest_tri(F, probes[k], reach)
        tb = _nearest_tri(F, probes[j], reach)
        detour = None
        if ta is not None and tb is not None:
            na, nb = F.off + ta, F.off + tb
            straight = float(np.hypot(*(st.node_xy[na] - st.node_xy[nb])))
            dist = csgraph.dijkstra(Gd, directed=False, indices=na, limit=straight + DETOUR_LIMIT)[nb]
            if np.isfinite(dist):
                detour = max(0.0, float(dist) - straight)
        if detour is None or detour >= BREAK_MIN:
            mid = probes[(k + j) // 2]
            st.breaks.append(dict(net=band.net, band=bi, layer=L, ref=F.layer, at=mid, span_mm=span,
                                  detour_mm=detour))
        k = j + 1


# ------------------------------------------------------------------------------------------------ field
def _field_values(st):
    """Per fill triangle: K_DC |J|/J_ref + K_HF shadow/HF_AMPS (each capped) + the bridge term."""
    for fi, F in enumerate(st.fills):
        T = len(F.tris)
        if not T:
            continue
        v = np.zeros(T)
        J = st.J.get(fi)
        if J is not None and (J > 0).any():
            # against the area-weighted mean where current flows, floored so that microamps price nothing
            on = J > 0
            ref = max(float((J[on] * F.area[on]).sum() / F.area[on].sum()), J_FLOOR)
            v += K_DC * np.minimum(J / ref, CAP)
        sh = st.shadow.get(fi)
        if sh is not None:
            v += K_HF * np.minimum(sh / HF_AMPS, CAP)
        bw = st.bridge_w.get(fi)
        if bw is not None:
            v += bw
        st._field[fi] = v


def attach(design, state):
    """Hand the state to the planner: design.ground_field (callable (layer, xs, ys) -> array) and
    design.ground_keep ([(layer, polygon)] other nets may not enter)."""
    design.ground_field = state.field if state.fills else None
    design.ground_keep = list(state.keep)
    design.ground_state = state
    return design


# ------------------------------------------------------------------------------------------------ strategy
def strategy(design, plan=None) -> dict:
    """The ground scheme the design should use, and why, from its layers, pours, part sides, fill, currents and
    brief (module docstring of the package; numbers marked uncalibrated are first guesses, not fitted)."""
    pours = _pours(design)
    nets = sorted({n for n, _, _ in pours if n in design.nets})
    nL = len(design.layers)
    area = design.outline.area
    fill = sum(b.outline.area for b in design.bodies if b.outline is not None) / max(area, 1e-9)
    front = sum(b.outline.area for b in design.bodies if b.side == "F" and b.outline is not None)
    back = sum(b.outline.area for b in design.bodies if b.side == "B" and b.outline is not None)
    one_side = max(front, back) / max(front + back, 1e-9)
    x0, y0, x1, y1 = design.outline.bounds
    diag = math.hypot(x1 - x0, y1 - y0)
    ref = _ref_layer(design, pours) if pours else (design.layers[-1] if nL >= 2 else None)
    out = dict(layers=nL, ground_nets=nets, part_fill=round(fill, 3), one_side_share=round(one_side, 3),
               reference_layer=ref, amps={n: round(design.nets[n].current, 3) for n in nets})
    cut = dict(total_mm=0.0, hops=0, longest_mm=0.0, budget_mm=round(CUT_BUDGET * diag, 1), hop_max_mm=HOP_MAX)
    if plan is not None and ref is not None:
        for b in plan.bands:
            if not b.routed or b.net in nets:
                continue
            for L, pts in b.path:
                if L == ref and len(pts) > 1:
                    ln = LineString(pts).length
                    cut["total_mm"] += ln
                    cut["hops"] += 1
                    cut["longest_mm"] = max(cut["longest_mm"], ln)
        cut = {k: round(v, 1) if isinstance(v, float) else v for k, v in cut.items()}
    out["reference_cut"] = cut
    cut["over_budget"] = bool(plan is not None and cut["total_mm"] > cut["budget_mm"])
    cut["long_hops"] = bool(plan is not None and cut["longest_mm"] > HOP_MAX)
    if nL >= 4:
        scheme, why = "inner_plane", "4+ copper layers: an inner layer is ground, signals reference it directly"
    elif nL == 2 and one_side >= 0.9 and fill <= GRID_FILL:
        scheme = "bottom_plane_cut_budget"
        why = (f"2 layers, {one_side:.0%} of the part area on one side, fill {fill:.0%}: {ref} is the ground plane; "
               f"other nets hop there short and priced")
        if plan is not None:
            why += (f"; the plan cuts it {cut['total_mm']} mm in {cut['hops']} hops (budget {cut['budget_mm']} mm, "
                    f"longest {cut['longest_mm']} mm vs {HOP_MAX:g})")
    elif nL == 2:
        scheme = "grid"
        why = (f"2 layers, fill {fill:.0%}, {one_side:.0%} of the part area on one side: no room for a plane; ground "
               f"strips one way on top, the other way on the bottom, stitched at crossings")
    else:
        scheme, why = "single_layer", "one copper layer: ground is a routed net (a wide tree)"
    out.update(scheme=scheme, why=why)
    local = []
    brief = getattr(design, "brief", None) or {}
    ref_of = {u: r for r, u in (design.uuids or {}).items()}
    for s in brief.get("structures") or []:
        if s.get("kind") != "commutation_cell":
            continue
        refs = sorted({ref_of[u] for u in (s.get("members_ref") or {}) if u in ref_of})
        I = ((s.get("excite") or {}).get("I"))
        local.append(dict(id=s.get("id"), parts=refs, amps=I,
                          why="switching cell: its power ground stays a local island joined to the plane at one "
                              "port (the input cap's return), so its loop current does not spread in the plane"))
    for b in design.bodies:
        if len(b.refs) > 1:
            local.append(dict(id=f"module:{b.name}", parts=list(b.refs), amps=None,
                              why="module: keeps its own ground copper, one port to the plane"))
    out["local_islands"] = local
    return out


# ------------------------------------------------------------------------------------------------ routed boards
def metrics(design, routed, **kw):
    """The ground numbers every run report carries (KiCad opens, plane cuts, slots, cells, resistance to the source,
    single cuts, loop inductance, and this model's islands and return breaks): grounds.metrics.measure."""
    from .grounds import metrics as M
    return M.measure(design, routed, **kw)


def from_board(design, routed):
    """Put `design`'s bodies at the poses of the routed board `routed` (same footprints by uuid) and return a Plan
    whose bands are its tracks (one band per track, path = the track) and vias (on a band of their own), with the
    design's meshes, so solve() reads KiCad's routing like a plan."""
    from haslam.board.kicad_file import load as load_board
    bd = load_board(str(routed), rules=False)
    by_uuid = {f.uuid: f for f in bd.footprints}
    for b in design.bodies:
        if len(b.refs) != 1:
            continue
        fp = by_uuid.get(design.uuids.get(b.refs[0]))
        if fp is not None:
            b.x, b.y, b.theta, b.side = float(fp.x), float(fp.y), float(fp.rot), fp.side
    # slot vias and straps are already in the routed file: drop them from the bodies' copper (not duplicated)
    for b in design.bodies:
        if getattr(b, "ground_slots", None):
            skip = {k for s in b.ground_slots for k in s["copper"]}
            b.copper = [c for k, c in enumerate(b.copper) if k not in skip]
            b.ground_slots = []
    design.ground_slots = []
    bands = []
    for t in bd.tracks:
        if t.layer not in design.layers or not t.net:
            continue
        bands.append(Band(t.net, (-1, -1), (-1, -1), float(t.width), path=[(t.layer, [tuple(t.start), tuple(t.end)])]))
    for v in bd.vias:
        if v.net:
            bands.append(Band(v.net, (-1, -1), (-1, -1), float(v.size),
                              vias=[ViaSite(v.net, float(v.x), float(v.y), float(v.size), float(v.drill))]))
    return Plan(portals=[], bands=bands, meshes={})


def kicad_islands(routed, nets):
    """{(ref, number)} of the pads of `nets` that KiCad's connectivity (zones refilled) leaves outside the net's
    largest cluster, and every pad of those nets seen: (islands, all pads)."""
    from haslam.board import pcbnew_io
    from haslam.drc_items import item_ref
    from .io import _PADNUM
    r = pcbnew_io.copper_items(str(routed), clusters=True)
    isl, allp = set(), set()
    for n in nets:
        its = [i for i in r.get("items") or [] if i.get("net") == n]
        if not its:
            continue
        sizes = {}
        for i in its:
            sizes[i["cluster"]] = sizes.get(i["cluster"], 0) + 1
        main = max(sizes, key=lambda c: (sizes[c], -c))
        for i in its:
            if i["kind"] != "pad":
                continue
            m = _PADNUM.match(i["description"])
            key = (item_ref(i["description"]) or "", m.group(1) if m else "")
            allp.add(key)
            if i["cluster"] != main:
                isl.add(key)
    return isl, allp


# ------------------------------------------------------------------------------------------------ CLI
def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m haslam.elastic.ground")
    ap.add_argument("board", help="unplaced board (the engine's input)")
    ap.add_argument("--routed", help="a routed board of the same design: report its tracks instead of a plan")
    ap.add_argument("--kicad", action="store_true", help="with --routed: compare islands with KiCad's clusters")
    ap.add_argument("--ground-vias", default="auto", choices=("auto", "all", "none"))
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--json", help="write the report here")
    a = ap.parse_args(argv)
    from . import io as iomod
    from . import plan as planner
    from . import relax
    d = iomod.load(a.board, ground_vias="none" if a.routed else a.ground_vias)
    t = {}
    if a.routed:
        pl = from_board(d, a.routed)
    else:
        t0 = time.time()
        relax.seed(d, seed=a.seed)
        relax.relax(d, seed=a.seed, final=True)
        t["relax_s"] = round(time.time() - t0, 1)
        t0 = time.time()
        pl = planner.plan(d, seed=a.seed)
        t["plan_s"] = round(time.time() - t0, 1)
    st = solve(d, pl)
    rep = dict(board=a.board, routed=a.routed, timing=t, ground=st.report(), strategy=strategy(d, pl),
               slots=len(getattr(d, "ground_slots", []) or []))
    if a.routed and a.kicad:
        mine = {nm for i in st.islands for nm in i["names"]}
        kic, allp = kicad_islands(a.routed, st.nets)
        both = mine & kic
        rep["kicad"] = dict(kicad_island_pads=sorted(f"{r}.{n}" for r, n in kic),
                            our_island_pads=sorted(f"{r}.{n}" for r, n in mine),
                            agree=len(both), only_ours=len(mine - kic), only_kicad=len(kic - mine),
                            pads=len(allp))
    txt = json.dumps(rep, indent=1, default=str)
    if a.json:
        with open(a.json, "w") as f:
            f.write(txt)
    print(txt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
