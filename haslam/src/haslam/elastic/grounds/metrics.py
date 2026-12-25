# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Ground metrics of a routed board: one flat, JSON-able dict that every run report carries.

    from haslam.elastic.grounds import metrics
    m = metrics.measure(design, routed_board_path, judge=None, physics=True, fills="auto")

    python -m haslam.elastic.grounds.metrics INPUT ROUTED [--no-physics] [--fills auto|kicad|model] [--json OUT]

`design` is io.load(...) of the unplaced input board. It is deep-copied and its bodies are put at the routed board's
poses (ground.from_board, by footprint uuid; module bodies keep their pose); the caller's design is not changed.
Tracks and vias are read from the routed file. `judge`: the dict io.judge(routed, design) already returned (else
it is run here). Every block is failure-tolerant: when one raises, the dict gets `<block>_error` and the others go
on; `seconds` holds each block's wall time.

Names. Plane nets: nets served by a pour (NetSpec.plane, design.plane_layers). The reference layer `ref_layer` is
the poured layer opposite most of the part area (ground._ref_layer at the routed poses). The ground net `gnd_net`
is the net poured on the reference layer (the largest pour there), else the plane net with the most pads. The plane
is the union of that net's pours on the reference layer (design.pours), else the board outline. Hot nets: tension
>= 3 (io: hot loops, switch nodes, crystals, decoupling), not plane nets.

Fill (`fill_source`). 'kicad': KiCad's refill of the routed board (critical_recheck.fills_of, the copper as built:
thermal spokes, removed islands); 'model': ground.solve's modelled pour (no KiCad; pads have no spokes there, so a
pad joins a piece within the thermal gap: optimistic for starved thermals). fills='auto' takes KiCad's when it
runs, else the model.

Block kicad (io.judge, KiCad DRC with zone refill)
  sig_unc         unconnected items whose net is not a plane net
  gnd_unc         unconnected items whose net is a plane net
  starved         starved_thermal errors
  clearance       clearance-kind errors (io.CLEARANCE_KINDS)
  other           every other DRC error (starved excluded); `other_kinds` {type: n}
Block copper (the routed file)
  vias, gnd_vias  vias; vias on the ground net
  track_mm        track length, all nets, mm (arcs as the chord through their mid point); `track_mm_<layer>` per layer
  gnd_track_mm    track length of the ground net, mm
Block plane (the reference layer; cut geometry as the bottom-plane experiment defined it)
  cut_mm          length of other nets' tracks on the reference layer inside the plane, mm
  hops            separate cuts: connected pieces of those tracks (drawn at their width)
  longest_slot_mm the longest merged slot: cut tracks grown by width/2 + max(pour clearance, 0.2) + min_thickness/2
                  (fill between two closer than that is gone), merged; a slot's length is the long side of its
                  minimum rotated rectangle minus twice that growth, mm
  plane_left      ground fill on the reference layer inside the plane / plane area (fill_source)
  plane_pieces    fill pieces of the ground net on the reference layer larger than 0.05 mm2
  hot_cross       hot-net runs off the reference layer that cross a slot. A run is a connected piece of one hot
                  net's drawn tracks on one layer, split at that net's own pads: one pad-to-pad stretch, the
                  routed file's stand-in for a band (the experiment counted the planner's bands)
  hot_cross_mm    sum over those runs of the lengths of the slots each crosses, mm
Block conductor (ground copper connected to the source return: its pads, tracks, vias and fill pieces; items join
when they touch on a layer, vias and through pads join layers)
  r_source        the source return pad: the ground pad of a connector (J/CN/X) with the largest |DC injection|
                  (design.pad_currents), else the first connector ground pad, else the first ground pad. When it
                  joins less than half the ground pads, the component with the most pads counts (`source_isolated`)
  max_cell_mm2    largest ground loop cell: the largest piece of the board (inside the edge clearance) covered by no
                  main ground copper on either layer, projected; `max_cell_inscribed_mm` its inscribed diameter
  r_source_med_mohm, r_source_max_mohm
                  effective DC resistance from each load's ground pad to the source pad, median and max over the
                  loads reached, mOhm: raster solve on 0.25 mm cells of the main copper (each layer's copper grown
                  by 0.0875 mm, thin copper to at least MIN_RASTER_W), 0.49 mOhm/sq (35 um), a via or through
                  pad = its barrel rho*T/(pi*drill*25 um); per layer the stackup's copper (`sheet_ohm`)
                  between adjacent layers. Loads: ground pads with a DC injection (design.pad_currents, |I| > 0),
                  else every ground pad the DC plan lists, else IC ground pads. `r_loads`, `r_unreached`
  spof_pads       ground pads behind a shared single point of failure: a track or via whose loss cuts two or more
                  ground pads off the source (an articulation point of the item graph). `spof_single_pads`: pads
                  behind any track or via articulation point (every pad hanging on its own last link)
Block sheet (ground.solve on ground.from_board, the engine's own conducting-sheet model)
  sheet_islands, sheet_island_pads     islands (ground pads cut off the main sheet) and their pads
  sheet_breaks, sheet_break_detour_mm, sheet_breaks_open
                  hot-band return breaks, their summed detour (open breaks count 0) and breaks with no path
  sheet_bridges   single links / necks a group of pads hangs on
  sheet_starved   pad-layers with exactly one live thermal spoke
Block physics (skipped with physics=False; the repo's evaluators on the routed board with the fill above)
  hot_loop_nH     {commutation cell id: routed hot-loop inductance, nH} (critical_recheck.board_physics);
                  `hot_loop_nH_max`
  decap_loop_nH   {decap module id: routed decap loop, nH}; `decap_loop_nH_med`, `decap_loop_nH_max`
  return_path_score, return_path_warn, return_path_judged, return_path_by_kind
                  haslam.physics.return_path.analyze: sum of dV/V over its findings (lower is better), warn count,
                  nets judged, findings per kind
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import re
import sys
import time
from collections import Counter

import numpy as np
import shapely
from shapely.geometry import LineString, Point

from haslam import materials as MAT

RS_OHM = 0.49e-3          # ohm per square, 35 um copper at 20 C
RHO = MAT.RHO_CU_OHM_MM * 1e-3   # ohm m, copper
PLATING_MM = 0.025        # via barrel plating
CELL_MM = 0.25            # DC raster pitch
GROW_K = 0.35             # raster: copper grown by this many cells so thin tracks stay 4-connected
MIN_RASTER_W = 0.4        # mm: thin copper grown at least to this width on the raster (diagonals stay connected)
SLOT_CLR_MIN = 0.2        # slot growth uses at least this pour clearance, mm
PIECE_MIN_MM2 = 0.05
HOT_TENSION = 3.0
CONNECTOR = re.compile(r"^(J|CN|X)\d", re.I)


# ------------------------------------------------------------------------------------------------ helpers
def _line(t):
    pts = [tuple(t.start)] + ([tuple(t.mid)] if getattr(t, "mid", None) else []) + [tuple(t.end)]
    return LineString(pts) if pts[0] != pts[-1] or len(pts) > 2 else Point(pts[0])


def _geoms(g):
    if g is None or g.is_empty:
        return []
    return [p for p in getattr(g, "geoms", [g]) if not p.is_empty]


def _r(v, k=1):
    return None if v is None else round(float(v), k)


class _Ctx:
    """What the blocks share, built lazily; an error building one piece fails only the blocks that need it."""

    def __init__(self, design, routed, judge, fills):
        self.design0, self.routed, self.judge_in, self.fills_mode = design, str(routed), judge, fills
        self._c = {}

    def get(self, name):
        if name not in self._c:
            try:
                self._c[name] = (True, getattr(self, "_" + name)())
            except Exception as e:      # noqa: BLE001 - recorded by the block that needed it
                self._c[name] = (False, e)
        ok, v = self._c[name]
        if not ok:
            raise v
        return v

    # -- setup ----------------------------------------------------------------------------------------
    def _setup(self):
        from .. import ground
        from haslam.board.kicad_file import load as load_board
        d = copy.deepcopy(self.design0)
        plan = ground.from_board(d, self.routed)
        bd = load_board(self.routed, rules=False)
        planes = {n for n, s in d.nets.items() if s.plane} | {n for n in d.plane_layers.values() if n in d.nets}
        pours = [p for p in ground._pours(d) if p[0] in planes]
        ref = ground._ref_layer(d, pours)
        gnd = None
        if ref is not None:
            on = Counter()
            for n, L, g in pours:
                if L == ref:
                    on[n] += g.area
            gnd = max(on, key=on.get) if on else d.plane_layers.get(ref)
        if gnd is None and planes:
            gnd = max(sorted(planes), key=lambda n: len(d.nets[n].pins))
        if gnd is None:
            roles = (getattr(d, "brief", None) or {}).get("nets") or {}
            gs = [n for n, r in roles.items() if (r or {}).get("role") == "ground" and n in d.nets]
            gnd = max(sorted(gs), key=lambda n: len(d.nets[n].pins)) if gs else None
        gp = [g for n, L, g in pours if n == gnd and L == ref]
        plane = shapely.union_all(gp) if gp else d.outline
        return dict(d=d, plan=plan, bd=bd, planes=planes, ref=ref, gnd=gnd, plane=plane)

    def _sheet(self):
        from .. import ground
        s = self.get("setup")
        return ground.solve(s["d"], s["plan"])

    def _fills(self):
        """({net: {layer: [Polygon]}}, source)."""
        mode = self.fills_mode
        if isinstance(mode, dict):
            return mode, "given"
        err = None
        if mode in ("auto", "kicad"):
            try:
                from haslam.route.critical_recheck import fills_of
                return fills_of(self.routed), "kicad"
            except Exception as e:      # noqa: BLE001 - KiCad not configured or failed: the model
                if mode == "kicad":
                    raise
                err = e
        st = self.get("sheet")
        out = {}
        for F in st.fills:
            out.setdefault(F.net, {}).setdefault(F.layer, []).extend(_geoms(F.fill))
        self._fill_note = f"{type(err).__name__}: {err}"[:200] if err else None
        return out, "model"


# ------------------------------------------------------------------------------------------------ blocks
def _b_kicad(ctx, out):
    from .. import io
    s = ctx.get("setup")
    j = ctx.judge_in if ctx.judge_in is not None else io.judge(ctx.routed, s["d"])
    sm, cnt = j["summary"], j.get("counts") or {}
    st = int(cnt.get("starved_thermal", 0))
    out.update(sig_unc=int(sm["signal_unconnected"]), gnd_unc=int(sm["plane_unconnected"]), starved=st,
               clearance=int(sm["clearance"]), other=int(sm["other"]) - st,
               other_kinds={k: v for k, v in sorted(cnt.items())
                            if k != "starved_thermal" and k not in io.CLEARANCE_KINDS})


def _b_copper(ctx, out):
    s = ctx.get("setup")
    bd, gnd = s["bd"], s["gnd"]
    per = Counter()
    g_len = 0.0
    for t in bd.tracks:
        ln = _line(t).length
        per[t.layer] += ln
        if t.net == gnd:
            g_len += ln
    out.update(gnd_net=gnd, ref_layer=s["ref"], vias=len(bd.vias), gnd_vias=sum(1 for v in bd.vias if v.net == gnd),
               track_mm=_r(sum(per.values())), gnd_track_mm=_r(g_len))
    for L in s["d"].layers:
        out[f"track_mm_{L}"] = _r(per.get(L, 0.0))


def _slot_growth(d, gnd, ref):
    pr = (getattr(d, "pour_rules", None) or {}).get((gnd, ref)) or {}
    pc = float(pr.get("clearance") or 0.0)
    mt = float(pr.get("min_thickness") or 0.0) or 0.25
    return max(pc, SLOT_CLR_MIN) + mt / 2


def _b_plane(ctx, out):
    s = ctx.get("setup")
    d, bd, gnd, ref, plane = s["d"], s["bd"], s["gnd"], s["ref"], s["plane"]
    if ref is None or gnd is None:
        out.update(cut_mm=0.0, hops=0, longest_slot_mm=0.0, hot_cross=0, hot_cross_mm=0.0, plane_left=None,
                   plane_pieces=0)
        return
    shapely.prepare(plane)
    segs = [(t, _line(t)) for t in bd.tracks if t.layer == ref and t.net and t.net != gnd]
    segs = [(t, g) for t, g in segs if g.intersects(plane)]
    out["cut_mm"] = _r(sum(g.intersection(plane).length for _, g in segs))
    drawn = [g.buffer(t.width / 2) for t, g in segs]
    out["hops"] = len(_geoms(shapely.union_all(drawn))) if drawn else 0
    grow = _slot_growth(d, gnd, ref)
    near = plane.buffer(1.0)
    sl = [g.buffer(t.width / 2 + grow) for t, g in segs if g.length > 0]
    slots = [x.intersection(near) for x in _geoms(shapely.union_all(sl))] if sl else []
    slots = [x for x in slots if not x.is_empty and x.area > 0]

    def slen(x):
        c = np.asarray(x.minimum_rotated_rectangle.exterior.coords)
        return max(0.0, float(np.hypot(*np.diff(c, axis=0).T).max()) - 2 * grow)
    lens = [slen(x) for x in slots]
    out["longest_slot_mm"] = _r(max(lens) if lens else 0.0)
    # hot runs off the reference layer crossing a slot
    hot = {n for n, ns in d.nets.items() if ns.tension >= HOT_TENSION and n not in s["planes"] and n != gnd}
    runs = {}
    for t in bd.tracks:
        if t.net in hot and t.layer != ref:
            runs.setdefault((t.net, t.layer), []).append(_line(t).buffer(t.width / 2, quad_segs=2))
    pads = {}
    for bi, b in enumerate(d.bodies):
        for p in b.pads:
            if p.net in hot:
                for L in d.pad_layers(b, p):
                    pads.setdefault((p.net, L), []).append(b.place(p.shape).buffer(0.05))
    n_cross, crossed = 0, 0.0
    if slots:
        tree = shapely.STRtree(slots)
        for key, gs in runs.items():
            u = shapely.union_all(gs)
            if key in pads:     # split at the net's own pads: a run is one pad-to-pad stretch (about one band)
                u = u.difference(shapely.union_all(pads[key]))
            for run in _geoms(u):
                hit = tree.query(run, predicate="intersects")
                if len(hit):
                    n_cross += 1
                    crossed += sum(lens[int(i)] for i in hit)
    out["hot_cross"] = n_cross
    out["hot_cross_mm"] = _r(crossed)
    out["hot_nets"] = len(hot)
    # fill left on the plane
    fd, src = ctx.get("fills")
    out["fill_source"] = src
    if getattr(ctx, "_fill_note", None):
        out["fill_note"] = ctx._fill_note
    f = shapely.union_all((fd.get(gnd) or {}).get(ref) or [])
    f = f.intersection(plane) if not f.is_empty else f
    out["plane_left"] = round(f.area / max(plane.area, 1e-9), 3)
    out["plane_pieces"] = sum(1 for p in _geoms(f) if p.area > PIECE_MIN_MM2)


def _b_sheet(ctx, out):
    rep = ctx.get("sheet").report()
    out.update(sheet_islands=rep["islands"]["count"], sheet_island_pads=rep["islands"]["pads"],
               sheet_breaks=rep["breaks"]["count"], sheet_break_detour_mm=rep["breaks"]["total_detour_mm"],
               sheet_breaks_open=rep["breaks"]["open"], sheet_bridges=rep["bridges"]["count"],
               sheet_starved=len(rep["starved"]))


# -- conductor: cell, DC resistance, single points of failure ------------------------------------------------
def _board_mm(bd):
    st = getattr(bd, "stackup", None)
    try:
        t = float(sum(st.cu_thickness) + sum(st.gaps))
        return t if t > 0.2 else 1.6
    except Exception:       # noqa: BLE001 - no stackup: JLC default
        return 1.6


def sheet_ohm(bd, layer):
    """Sheet resistance of `layer`, ohm per square: RS_OHM scaled from 35 um to the stackup's copper thickness there
    (a 4-layer JLC board's inner layers are 15.2 um: 2.3x RS_OHM); RS_OHM without a stackup. 4-layer support."""
    st = getattr(bd, "stackup", None)
    try:
        t = float(st.cu_thickness[list(st.copper).index(layer)])
    except Exception:       # noqa: BLE001 - no stackup or layer: 35 um
        return RS_OHM
    return RS_OHM * 0.035 / t if t > 0 else RS_OHM


def _items(d, bd, gnd, fd, grow_pads):
    """[(key, layer, geometry)] of the ground net's copper. Keys: ('pad', bi, pi), ('track', k), ('via', k, drill),
    ('fill', layer, i). One key on several layers is one conductor (via, through pad)."""
    out = []
    for bi, b in enumerate(d.bodies):
        for pi, p in enumerate(b.pads):
            if p.net == gnd:
                g = b.place(p.shape).buffer(grow_pads)
                for L in d.pad_layers(b, p):
                    out.append((("pad", bi, pi), L, g))
    for k, t in enumerate(bd.tracks):
        if t.net == gnd and t.layer in d.layers:
            out.append((("track", k), t.layer, _line(t).buffer(t.width / 2, quad_segs=4)))
    for k, v in enumerate(bd.vias):
        if v.net == gnd:
            g = Point(v.x, v.y).buffer(v.size / 2, quad_segs=6)
            for L in [x for x in (v.layers or d.layers) if x in d.layers] or d.layers:
                out.append((("via", k, float(v.drill or 0.3)), L, g))
    for L, ps in (fd.get(gnd) or {}).items():
        if L in d.layers:
            for i, g in enumerate(p for q in ps for p in _geoms(q)):
                out.append((("fill", L, i), L, g))
    return out


def _graph(its):
    keys = sorted({k for k, _, _ in its}, key=str)
    idx = {k: i for i, k in enumerate(keys)}
    edges = set()
    for L in sorted({L for _, L, _ in its}):
        sub = [(k, g) for k, l2, g in its if l2 == L]
        tree = shapely.STRtree([g for _, g in sub])
        qa, qb = tree.query([g for _, g in sub], predicate="intersects")
        for a, b in zip(qa, qb):
            i, j = idx[sub[a][0]], idx[sub[b][0]]
            if i < j:
                edges.add((i, j))
    adj = [[] for _ in keys]
    for a, b in edges:
        adj[a].append(b)
        adj[b].append(a)
    return keys, idx, adj


def _component(adj, root, removed=-1):
    seen = np.zeros(len(adj), bool)
    if removed >= 0:
        seen[removed] = True
    seen[root] = True
    st = [root]
    while st:
        u = st.pop()
        for v in adj[u]:
            if not seen[v]:
                seen[v] = True
                st.append(v)
    if removed >= 0:
        seen[removed] = False
    return seen


def _articulation(adj, root):
    """Articulation points of root's component (iterative Tarjan)."""
    n = len(adj)
    disc, low, parent = [-1] * n, [0] * n, [-1] * n
    ap, kids = set(), 0
    disc[root] = low[root] = 0
    t = 1
    stack = [(root, 0)]
    while stack:
        u, i = stack[-1]
        if i < len(adj[u]):
            stack[-1] = (u, i + 1)
            v = adj[u][i]
            if disc[v] == -1:
                parent[v] = u
                disc[v] = low[v] = t
                t += 1
                if u == root:
                    kids += 1
                stack.append((v, 0))
            elif v != parent[u]:
                low[u] = min(low[u], disc[v])
        else:
            stack.pop()
            if stack:
                p = stack[-1][0]
                low[p] = min(low[p], low[u])
                if p != root and low[u] >= disc[p]:
                    ap.add(p)
    if kids > 1:
        ap.add(root)
    return ap


def _source_loads(d, gnd):
    """(source (bi, pi), [(bi, pi)] loads, how the loads were chosen)."""
    pins = {}
    for bi, b in enumerate(d.bodies):
        for pi, p in enumerate(b.pads):
            if p.net == gnd:
                pins.setdefault(f"{p.ref}.{p.number}", (bi, pi))
    inj = {k: float(a) for k, a in (getattr(d, "pad_currents", None) or {}).items() if k in pins}
    con = sorted(k for k in pins if CONNECTOR.match(k))
    cand = [(abs(inj.get(k, 0.0)), k) for k in con if abs(inj.get(k, 0.0)) > 0]
    src = max(cand)[1] if cand else (con[0] if con else sorted(pins)[0])
    loads = [k for k, a in inj.items() if abs(a) > 0 and k != src]
    how = "dc"
    if not loads:
        loads, how = [k for k in inj if k != src], "dc_pins"
    if not loads:
        from ..io import _brief_parts
        ics = _brief_parts(d)[0] or {k.split(".")[0] for k in pins if k.upper().startswith("U")}
        loads, how = [k for k in pins if k.split(".")[0] in ics and k != src], "ic_pins"
    return pins[src], [pins[k] for k in sorted(set(loads))], how


def _grow(g):
    """Raster growth of one piece of copper: GROW_K cells, and at least enough that a thin track (est. width
    2 area / perimeter) is MIN_RASTER_W wide, so a diagonal run stays 4-connected on the CELL_MM raster (a 0.15 mm
    branch grown by GROW_K cells alone breaks into islands; its resistance is then underestimated, not lost)."""
    w = 2.0 * g.area / g.length if g.length > 0 else 0.0
    return max(CELL_MM * GROW_K, (MIN_RASTER_W - w) / 2.0)


def _resistance(d, bd, its, main_keys, src, loads):
    """{(bi, pi): ohm or None} effective resistance of each load pad to the source pad through `main_keys`."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    from scipy.sparse.linalg import splu
    main = [(k, L, g) for k, L, g in its if k in main_keys]
    minx, miny, maxx, maxy = d.outline.bounds
    nx, ny = int((maxx - minx) / CELL_MM) + 2, int((maxy - miny) / CELL_MM) + 2
    X, Y = np.meshgrid(minx + (np.arange(nx) + 0.5) * CELL_MM, miny + (np.arange(ny) + 0.5) * CELL_MM)
    layers = list(d.layers)
    nid, count = {}, 0
    for L in layers:
        gs = [g for k, l2, g in main if l2 == L]
        m = np.zeros((ny, nx), bool)
        if gs:
            u = shapely.union_all([shapely.buffer(g, _grow(g)) for g in gs])
            shapely.prepare(u)
            m = shapely.contains_xy(u, X, Y)
        ids = np.full((ny, nx), -1, np.int64)
        ids[m] = np.arange(count, count + int(m.sum()))
        count += int(m.sum())
        nid[L] = ids
    if count < 2:
        return {lp: None for lp in loads}
    ra, rb, gv = [], [], []
    for L in layers:
        ids = nid[L]
        for a, b in ((ids[:, :-1], ids[:, 1:]), (ids[:-1, :], ids[1:, :])):
            m = (a >= 0) & (b >= 0)
            ra.append(a[m])
            rb.append(b[m])
            gv.append(np.full(int(m.sum()), 1.0 / sheet_ohm(bd, L)))

    def cell(x, y):
        return int((y - miny) / CELL_MM), int((x - minx) / CELL_MM)
    thick = _board_mm(bd) * 1e-3
    seen = set()
    for k, L, g in main:
        if k in seen:
            continue
        lays = [l2 for kk, l2, _ in main if kk == k]
        if k[0] not in ("via", "pad") or len(lays) < 2:
            continue
        seen.add(k)
        drill = k[2] if k[0] == "via" else 1.0
        if k[0] == "pad":
            b = d.bodies[k[1]]
            drill = b.pads[k[2]].drill or 1.0
        r_barrel = RHO * thick / (math.pi * drill * 1e-3 * PLATING_MM * 1e-3)
        lays = sorted(set(lays), key=layers.index)
        c = g.centroid
        r, cc = cell(c.x, c.y)
        if not (0 <= r < ny and 0 <= cc < nx):
            continue
        for l0, l1 in zip(lays, lays[1:]):
            a, b2 = nid[l0][r, cc], nid[l1][r, cc]
            if a >= 0 and b2 >= 0:
                ra.append(np.array([a]))
                rb.append(np.array([b2]))
                gv.append(np.array([(len(layers) - 1) / r_barrel]))
    ra, rb, gv = np.concatenate(ra), np.concatenate(rb), np.concatenate(gv)
    A = coo_matrix((np.concatenate([gv, gv, -gv, -gv]), (np.concatenate([ra, rb, ra, rb]),
                                                          np.concatenate([ra, rb, rb, ra]))),
                   shape=(count, count)).tocsr()

    def node_of(bp):
        b = d.bodies[bp[0]]
        p = b.pads[bp[1]]
        c = b.place(p.shape).centroid
        r, cc = cell(c.x, c.y)
        if 0 <= r < ny and 0 <= cc < nx:
            for L in d.pad_layers(b, p):
                if nid[L][r, cc] >= 0:
                    return int(nid[L][r, cc])
        return None
    s = node_of(src)
    if s is None:
        return {lp: None for lp in loads}
    _n, lab = connected_components(A, directed=False)
    keep = lab == lab[s]
    keep[s] = False
    mp = -np.ones(count, np.int64)
    mp[keep] = np.arange(int(keep.sum()))
    out = {}
    qs = []
    for lp in loads:
        q = node_of(lp)
        if q is None or mp[q] < 0:
            out[lp] = None
        else:
            qs.append((lp, int(mp[q])))
    if not qs or not keep.any():
        return {lp: out.get(lp) for lp in loads}
    lu = splu(A[keep][:, keep].tocsc())
    for i in range(0, len(qs), 16):
        chunk = qs[i:i + 16]
        E = np.zeros((int(keep.sum()), len(chunk)))
        for j, (_, q) in enumerate(chunk):
            E[q, j] = 1.0
        V = lu.solve(E)
        for j, (lp, q) in enumerate(chunk):
            out[lp] = float(V[q, j])
    return out


def _b_conductor(ctx, out, timing):
    s = ctx.get("setup")
    d, bd, gnd = s["d"], s["bd"], s["gnd"]
    if gnd is None:
        out["conductor_note"] = "no ground net"
        return
    fd, src_kind = ctx.get("fills")
    from .. import ground
    t0 = time.time()
    its = _items(d, bd, gnd, fd, 0.01 if src_kind == "kicad" else ground.SPOKE_GAP + 0.05)
    keys, idx, adj = _graph(its)
    src, loads, how = _source_loads(d, gnd)
    root = idx[("pad",) + tuple(src)]
    comp = _component(adj, root)
    pad_ids = [i for i, k in enumerate(keys) if k[0] == "pad"]
    out["r_source"] = "%s.%s" % (d.bodies[src[0]].pads[src[1]].ref, d.bodies[src[0]].pads[src[1]].number)
    out["source_isolated"] = False
    if sum(comp[i] for i in pad_ids) * 2 < len(pad_ids):
        # the source sits on an island: the component with the most ground pads stands for the ground
        best, bc = -1, None
        done = np.zeros(len(keys), bool)
        for i in pad_ids:
            if done[i]:
                continue
            c = _component(adj, i)
            done |= c
            n = sum(c[j] for j in pad_ids)
            if n > best:
                best, bc, root = n, c, i
        comp = bc
        out["source_isolated"] = True
    out["gnd_pads"] = len(pad_ids)
    out["gnd_pads_joined"] = int(sum(comp[i] for i in pad_ids))
    main_keys = {keys[i] for i in np.nonzero(comp)[0]}
    # largest cell
    cond = shapely.union_all([g for k, _, g in its if k in main_keys])
    free = d.outline.buffer(-d.edge_clearance).difference(cond)
    cells = _geoms(free)
    if cells:
        big = max(cells, key=lambda p: p.area)
        out["max_cell_mm2"] = _r(big.area)
        try:
            out["max_cell_inscribed_mm"] = _r(2 * shapely.maximum_inscribed_circle(big, 0.05).length)
        except Exception:       # noqa: BLE001 - shapely < 2.1
            out["max_cell_inscribed_mm"] = None
    else:
        out["max_cell_mm2"] = 0.0
    timing["cell"] = round(time.time() - t0, 2)
    # single points of failure
    t0 = time.time()
    ap = _articulation(adj, root)
    single, shared = set(), set()
    for a in ap:
        if keys[a][0] not in ("track", "via"):
            continue
        reach = _component(adj, root, removed=a)
        cut = {keys[j][1:] for j in pad_ids if comp[j] and not reach[j]}
        single |= cut
        if len(cut) >= 2:
            shared |= cut
    out["spof_pads"] = len(shared)
    out["spof_single_pads"] = len(single)
    timing["spof"] = round(time.time() - t0, 2)
    # DC resistance
    t0 = time.time()
    out["r_loads_from"] = how
    out["r_loads"] = len(loads)
    if out["source_isolated"]:
        # measured from the pad that stands for the ground instead; the cut-off source counts as unreached
        src = keys[root][1:]
        out["r_source"] = "%s.%s" % (d.bodies[src[0]].pads[src[1]].ref, d.bodies[src[0]].pads[src[1]].number)
        loads = [lp for lp in loads if lp != src]
    R = _resistance(d, bd, its, main_keys, src, loads)
    vals = sorted(v for v in R.values() if v is not None)
    out["r_unreached"] = sum(1 for v in R.values() if v is None)
    out["r_source_med_mohm"] = _r(1e3 * float(np.median(vals)), 2) if vals else None
    out["r_source_max_mohm"] = _r(1e3 * vals[-1], 2) if vals else None
    timing["resistance"] = round(time.time() - t0, 2)


def _b_physics(ctx, out, timing):
    from haslam.route import critical_recheck as CR
    s = ctx.get("setup")
    fd, _src = ctx.get("fills")
    brief = getattr(s["d"], "brief", None) or None
    t0 = time.time()
    try:
        phys = CR.board_physics(s["bd"], brief=brief, fills=fd, kinds=("cell", "decap"), rails=False)
        cells, decs = {}, {}
        for k, v in phys.items():
            if not isinstance(v, dict) or k.startswith("_") or v.get("value") is None:
                continue
            if v.get("unit") not in (None, "nH"):
                continue
            (cells if v.get("kind") == "cell" else decs if v.get("kind") == "decap" else {})[k] = v["value"]
        out["hot_loop_nH"] = {k: _r(v, 2) for k, v in sorted(cells.items())}
        out["hot_loop_nH_max"] = _r(max(cells.values()), 2) if cells else None
        out["decap_loop_nH"] = {k: _r(v, 2) for k, v in sorted(decs.items())}
        dv = sorted(decs.values())
        out["decap_loop_nH_med"] = _r(float(np.median(dv)), 2) if dv else None
        out["decap_loop_nH_max"] = _r(dv[-1], 2) if dv else None
        errs = {k: v["error"] for k, v in phys.items() if isinstance(v, dict) and v.get("error")}
        if errs:
            out["loop_errors"] = dict(list(errs.items())[:8])
    except Exception as e:      # noqa: BLE001
        out["loops_error"] = f"{type(e).__name__}: {e}"[:300]
    timing["loops"] = round(time.time() - t0, 2)
    t0 = time.time()
    try:
        from haslam.physics import return_path as RP
        sm = RP.analyze(s["bd"], brief=brief, fills=fd)["summary"]
        out.update(return_path_score=sm.get("score"), return_path_warn=sm.get("warn"),
                   return_path_judged=sm.get("judged_nets"), return_path_by_kind=sm.get("by_kind"))
    except Exception as e:      # noqa: BLE001
        out["return_path_error"] = f"{type(e).__name__}: {e}"[:300]
    timing["return_path"] = round(time.time() - t0, 2)


# ------------------------------------------------------------------------------------------------ entry
def measure(design, routed_board_path, judge=None, physics=True, fills="auto") -> dict:
    """Ground metrics of `routed_board_path` (module docstring). `fills`: 'auto' | 'kicad' | 'model' or a
    {net: {layer: [Polygon]}} dict. Never raises: a failing block leaves `<block>_error`."""
    ctx = _Ctx(design, routed_board_path, judge, fills)
    out = dict(board=str(routed_board_path))
    timing = {}
    blocks = [("setup", lambda: ctx.get("setup")), ("kicad", lambda: _b_kicad(ctx, out)),
              ("copper", lambda: _b_copper(ctx, out)), ("sheet", lambda: _b_sheet(ctx, out)),
              ("fills", lambda: ctx.get("fills")), ("plane", lambda: _b_plane(ctx, out)),
              ("conductor", lambda: _b_conductor(ctx, out, timing))]
    if physics:
        blocks.append(("physics", lambda: _b_physics(ctx, out, timing)))
    for name, fn in blocks:
        t0 = time.time()
        try:
            fn()
        except Exception as e:      # noqa: BLE001 - one block's failure does not lose the others
            out[f"{name}_error"] = f"{type(e).__name__}: {e}"[:300]
        timing[name] = round(time.time() - t0, 2)
    out["seconds"] = timing
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m haslam.elastic.grounds.metrics",
                                 description="Ground metrics of a routed board (module docstring).")
    ap.add_argument("input", help="the unplaced input board (the engine's input)")
    ap.add_argument("routed", help="the routed board")
    ap.add_argument("--no-physics", action="store_true", help="skip the loop-inductance and return-path evaluators")
    ap.add_argument("--fills", default="auto", choices=("auto", "kicad", "model"))
    ap.add_argument("--ground-vias", default="none", choices=("auto", "all", "none"),
                    help="io.load ground_vias of the input (slots already in the routed file are not doubled)")
    ap.add_argument("--json", help="write the dict here")
    a = ap.parse_args(argv)
    from .. import io
    d = io.load(a.input, ground_vias=a.ground_vias)
    m = measure(d, a.routed, physics=not a.no_physics, fills=a.fills)
    txt = json.dumps(m, indent=1, default=str)
    if a.json:
        with open(a.json, "w") as f:
            f.write(txt)
    print(txt)
    return 0


if __name__ == "__main__":
    sys.exit(main())
