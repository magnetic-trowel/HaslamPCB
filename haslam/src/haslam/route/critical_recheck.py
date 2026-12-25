# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Routed physics of a finished board, the recheck, and the re-tweak loop.

`board_physics(board)` evaluates every module of the brief on a board's real copper,
whoever routed it (us, the bridge, a human), with the module stage's models
(critical_physics.Loop over haslam.physics.fastloop):

- each net's copper is a graph (haslam.route.copper.NetGraph), connected as KiCad connects
  it: pads, vias, round-ended tracks and the refilled zone regions (kicad-cli's fill,
  pcbnew_io.zone_fills) touch where their shapes collide on a shared layer, and a track
  is split where it touches; contacts in a pour are joined through it;
- a hop between two terminals follows the path of least L'(w)-weighted length (the HF
  current's path), as strips, vias and pour pieces; a part's internal path is its body;
- each strip's reference plane is the nearest layer whose refilled copper (any net: every
  plane images the current) lies under it, so tracks of other nets that cut a plane, or
  antipads that perforate it, raise the loop exactly where they are; pieces on the ground
  plane itself are its image current and drop out;
- a decap loop's plane is the nearest ground fill that meets its capacitor's ground pad (a
  through-hole pad's centre is its drill), and its return between two pads that both join
  that fill is the image current there; capacitors the brief gives to no one load are measured
  as the place terms price them, to the nearest load's power pins (`nearest_value`).

`recheck(board, brief, stage)` compares each module's utilization with its value at the
module stage (`stage`: {module id: u}); a module whose u grew by more than `rise`
(default 15 %) or crossed its budget is returned for a second tweak.

`retweak_loop(...)` runs the second tweak on a board routed by the bridge: the flagged
module's surroundings are cleared of other nets' copper on its reference plane and around
its own copper, a guard pour (`haslam-crit:`, a hard obstacle for other nets in the bridge)
covers the plane under the module, the module keeps its own copper (optimal at the module
stage; what worsened it is its neighbours' copper), and the bridge routes what was ripped
up; rounds repeat until nothing is flagged or `rounds` is reached, each
round judged by KiCad's DRC and kept only if it is no worse.
"""
from __future__ import annotations

import os

from haslam import budget
from haslam.budget import now as clock_now
import math
import time
from pathlib import Path

import shapely
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union

from haslam.board import transform
from haslam.board.kicad_file import load
from haslam.physics import exact as EX
from haslam.physics.boardview import body_z
from haslam.physics.kernels import lprime_hj

from .copper import NetGraph
from .critical_physics import ER_DEFAULT, INF, Loop, dielectric_er, r_track, r_via, trace_capacitance_pf

GND_HINT = ("GND", "VSS", "GROUND", "EARTH")


# ----------------------------------------------------------------------------- geometry
def pad_poly(fp, pad, layer=None):
    """The pad's copper in the board frame, on `layer` when its padstack differs per layer."""
    from haslam.place.legalize import pad_shape
    return transform.place_geom(pad_shape(pad, layer), fp.x, fp.y, fp.rot, fp.side)


def _z_of(board):
    st = board.stackup
    cu = list(st.copper)
    z = [0.0]
    for k in range(1, len(cu)):
        z.append(z[-1] + st.cu_thickness[k - 1] / 2 + st.gaps[k - 1] + st.cu_thickness[k] / 2)
    return cu, dict(zip(cu, z))


# ----------------------------------------------------------------------------- the routed board
class RoutedBoard:
    """A finished board's copper per net, with refilled zones (see the module docstring)."""

    def __init__(self, board, fills=None, brief=None):
        self.board = board if not isinstance(board, (str, Path)) else load(board)
        self.cu, self.z = _z_of(self.board)
        self.fp = {f.uuid: f for f in self.board.footprints}
        self.fills = fills          # {net: {layer: [Polygon]}} or None (zone outlines)
        if brief is None:
            from haslam.circuit.brief import build
            brief = build(self.board)
        self.brief = brief
        nets = brief.get("nets") or {}
        self.gnd = {n for n, r in nets.items() if (r or {}).get("role") == "ground"}
        self._graphs = {}
        self._pads = {}
        self._drill = {}
        self.assumed = set()          # values the board does not give, estimated (board_physics: '_assumed')
        self._planes = None
        self.thickness = self.z[self.cu[-1]] if self.cu else 1.6
        self.er = (self.board.stackup.er or [ER_DEFAULT])[0] if self.board.stackup else ER_DEFAULT

    # ---- vias
    def via_drill(self, net=None):
        """Drill (mm) of the via a connection of `net` uses: the median of the board's vias on the net, else its
        net class's via drill, else the median of all the board's vias, else the JLCPCB standard via for the
        layer count (haslam.route.fab, recorded in self.assumed). The barrel's length is the stackup's layer
        separation; a stackup the board does not give (KiCad's default over its thickness) is recorded too."""
        key = net or ""
        if key in self._drill:
            return self._drill[key]
        b = self.board
        if b.stackup is None or getattr(b.stackup, "source", "file") != "file":
            self.assumed.add(f"layer separation: KiCad's default stackup over {self.thickness:g} mm "
                             "(the board gives none)")
        ds = sorted(v.drill for v in b.vias if v.net == net and v.drill > 0)
        if not ds and net and b.rules is not None:
            nc = (getattr(b.rules, "netclasses", {}) or {}).get(getattr((b.nets or {}).get(net), "netclass", None)
                                                                  or "Default")
            if nc is not None and nc.via_drill:
                ds = [nc.via_drill]
        if not ds:
            ds = sorted(v.drill for v in b.vias if v.drill > 0)
        if ds:
            d = ds[len(ds) // 2]
        else:
            from .fab import PROFILES, classes
            d = classes(PROFILES["jlcpcb"], len(self.cu))[0][1]["via"][1]
            self.assumed.add(f"via drill {d:g} mm: JLCPCB standard (the board has no vias or via rules)")
        self._drill[key] = d
        return d

    # ---- pads
    def pads(self, net):
        if net not in self._pads:
            out = []
            for f in self.board.footprints:
                for p in f.pads:
                    if p.net == net:
                        out.append((f, p, pad_poly(f, p)))
            self._pads[net] = out
        return self._pads[net]

    def terminal(self, fp_uuid, numbers):
        f = self.fp.get(fp_uuid)
        if f is None:
            return None
        if isinstance(numbers, (str, int)):
            numbers = [numbers]
        want = {str(n) for n in numbers}
        ps = [p for p in f.pads if p.number in want]
        if not ps:
            return None
        geoms = [pad_poly(f, p) for p in ps]
        g = unary_union(geoms)
        xs = [transform.pad_xy(f, p) for p in ps]
        x = sum(a for a, _ in xs) / len(xs)
        y = sum(b for _, b in xs) / len(xs)
        layers = sorted({l for p in ps for l in p.layers if l in self.cu} or {self.cu[0] if f.side == "F" else self.cu[-1]},
                        key=self.cu.index)
        from .critical_space import _dims
        w, ln = _dims(geoms[0])
        return dict(fp=fp_uuid, pad=",".join(sorted(want)), net=ps[0].net, x=x, y=y, geom=g, layers=layers, width=w,
                    numbers=[p.number for p in ps])

    # ---- planes (any net) for image heights
    def planes(self):
        """{layer: union of copper fills (any net)}; zone outlines when no fills are known; and
        the board-level copper shapes that carry a net."""
        if self._planes is None:
            per = {}
            for byl in (getattr(self.board, "copper", {}) or {}).values():
                for l, polys in byl.items():
                    per.setdefault(l, []).extend(polys)
            if self.fills is not None:
                for net, byl in self.fills.items():
                    for l, polys in byl.items():
                        per.setdefault(l, []).extend(polys)
            else:
                for z in self.board.zones:
                    if not z.net or z.outline is None or z.outline.is_empty:
                        continue
                    for l in z.layers:
                        per.setdefault(l, []).append(z.outline)
            self._planes = {l: unary_union(v) for l, v in per.items() if v}
            for g in self._planes.values():
                shapely.prepare(g)
        return self._planes

    def h_at(self, layer, x, y, ref=None):
        """Height above the nearest plane layer whose copper lies under (x, y) (any net),
        or above `ref` (a layer) when given and covered; inf without."""
        p = Point(x, y)
        zl = self.z[layer]
        best = INF
        for l, g in self.planes().items():
            if l == layer:
                continue
            d = abs(self.z[l] - zl)
            if d < best and g.contains(p):
                best = d
        return best

    def strip_h(self, layer, a, b, n=5):
        """Median plane height under a strip (sampled), inf when mostly uncovered."""
        hs = []
        for k in range(n):
            t = (k + 0.5) / n
            hs.append(self.h_at(layer, a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])))
        hs.sort()
        return hs[len(hs) // 2]

    # ---- graphs
    def graph(self, net):
        g = self._graphs.get(net)
        if g is None:
            fills = (self.fills or {}).get(net) if self.fills is not None else None
            g = NetGraph(self.board, net, self.cu, self.pads(net), fills)
            self._graphs[net] = g
        return g


# ----------------------------------------------------------------------------- net graphs
# haslam.route.copper.NetGraph: connected as KiCad connects copper (shapes that collide on a shared layer)


# ----------------------------------------------------------------------------- loops on real copper
def _orient(piece, frm_xy):
    kind, l, a, c, w = piece
    if math.dist(a, frm_xy) <= math.dist(c, frm_xy):
        return kind, l, a, c, w
    return kind, l, c, a, w


def hop_pieces(rb, net, ta, tb):
    """The path of a hop's current from terminal ta to tb on net's copper: a list of
    ('strip'|'pour', layer, a, b, w) pieces and ('via', layer_from, layer_to, x, y)
    transitions, or None when the terminals are not connected."""
    g = rb.graph(net)
    srcs = [k for num in ta["numbers"] for k in g.pad_node.get((ta["fp"], num), [])]
    dsts = [k for num in tb["numbers"] for k in g.pad_node.get((tb["fp"], num), [])]
    if not srcs or not dsts:
        return None
    if set(srcs) & set(dsts):
        return []
    p = g.path(srcs, dsts)
    if p is None:
        return None
    out = []
    cur = (ta["x"], ta["y"])
    cur_l = None
    for piece, u, v in p:
        kind, l, a, c, w = _orient(piece, cur)
        if cur_l is not None and l != cur_l:
            out.append(("via", cur_l, l, a[0], a[1]))
        out.append((kind, l, a, c, w))
        cur = c
        cur_l = l
    return out


def _free_verticals(V):
    """Partial inductance (nH) of vertical pieces (x, y, z0, z1, r) in free space: self terms and the mutuals of
    the pairs that overlap in z (fastloop._vertical_terms without the plane images)."""
    import haslam.physics.fastloop as FL
    L = 0.0
    for a, (xa, ya, za0, za1, ra) in enumerate(V):
        la = abs(za1 - za0)
        if la < 1e-12:
            continue
        sa = 1.0 if za1 > za0 else -1.0
        L += FL.m_self(la, ra)
        for xb, yb, zb0, zb1, rb_ in V[a + 1:]:
            lb = abs(zb1 - zb0)
            if lb < 1e-12:
                continue
            sb = 1.0 if zb1 > zb0 else -1.0
            d = max(math.hypot(xa - xb, ya - yb), ra, rb_)
            L += 2.0 * sa * sb * FL.m_par(la, lb, min(zb0, zb1) - min(za0, za1), d)
    return L


class LoopBuilder:
    """Builds critical_physics.Loop from terminals and hop paths on a RoutedBoard, with each
    strip's own plane height (see the module docstring)."""

    def __init__(self, rb, ref_layer, gnd_layer=None):
        self.rb = rb
        self.ref = ref_layer          # the cell's own layer
        self.gl = gnd_layer           # the ground plane's layer (pieces on it are the image)
        self.lp = Loop()
        self.open = 0
        self.vfree = []               # vias without a plane: (x, y, z0, z1, r) in board z

    def h(self, layer, a, b):
        return self.rb.strip_h(layer, a, b)

    def hz(self, layer):
        """Height of a layer above the ground plane layer (vias), inf without one."""
        if self.gl is None:
            return INF
        return abs(self.rb.z[layer] - self.rb.z[self.gl])

    def via(self, x, y, la, lb, net, el="A"):
        """A via of `net` from layer la to lb at (x, y): its barrel (the board's via drill for the net,
        RoutedBoard.via_drill) as a vertical piece over the ground plane, or, without a plane, as a free vertical
        whose partial inductance adds to the planar loop's (a vertical and a horizontal filament have none)."""
        if la == lb or la not in self.rb.z or lb not in self.rb.z:
            return
        r = 0.5 * self.rb.via_drill(net)
        za, zb = self.hz(la), self.hz(lb)
        if za != INF and zb != INF:
            self.lp.vert(x, y, za, zb, r, el)
        elif el == "A":
            self.vfree.append((x, y, self.rb.z[la], self.rb.z[lb], r))

    def hop(self, pieces, ta, tb, el="A"):
        if pieces is None:
            # unrouted: a straight strip on ta's layer, and where the terminals share no layer the via the missing
            # copper needs to reach tb's layer, so an open hop never reads cheaper than the routed one would
            self.open += 1
            la = ta["layers"][0]
            h = self.rb.strip_h(la, (ta["x"], ta["y"]), (tb["x"], tb["y"]))
            self.lp.strip((ta["x"], ta["y"]), (tb["x"], tb["y"]), max(min(ta["width"], tb["width"]), 0.25), h, el)
            if la not in tb["layers"] and la in self.rb.z:
                lb = min((l for l in tb["layers"] if l in self.rb.z), key=lambda l: abs(self.rb.z[l] - self.rb.z[la]),
                         default=None)
                if lb is not None:
                    self.via(tb["x"], tb["y"], la, lb, ta.get("net"), el)
            return
        for pc in pieces:
            if pc[0] == "via":
                _, la, lb, x, y = pc
                self.via(x, y, la, lb, ta.get("net"), el)
                continue
            kind, l, a, c, w = pc
            if l == self.gl:
                continue                      # on the ground plane: the image current
            h = self.h(l, a, c)
            self.lp.strip(a, c, w, h, el)

    def value(self):
        """The loop's inductance (nH): the Loop's, plus the free verticals' partial inductance (no plane)."""
        v = self.lp.value()
        if self.vfree and v is not None:
            v += _free_verticals(self.vfree)
        return v

    def body(self, ta, tb, zb, w, el="A"):
        h = self.rb.strip_h(ta["layers"][0], (ta["x"], ta["y"]), (tb["x"], tb["y"]))
        self.lp.body((ta["x"], ta["y"]), (tb["x"], tb["y"]), h, zb, w, el)


def cell_ret(rb, s):
    """The nets a cell's loop returns through, as the router reads them (critical_modules.cell_return): the board's
    grounds, except an inverting cell whose input capacitor returns to its negative rail (`ret` not a ground)."""
    from haslam.circuit.structures import loops_of
    ret = loops_of(s)[0][2]
    return {ret} if s.get("class") == "inverting" and ret and ret not in rb.gnd else rb.gnd


def _gnd_layer(rb, layer, x, y, outlines=False, nets=None):
    """The nearest layer below `layer` with ground fill under (x, y) (with outlines: with a
    ground zone outline there, filled or not); `nets`: the return nets when not the grounds."""
    best = None
    p = Point(x, y)
    for g in (rb.gnd if nets is None else nets):
        if rb.fills is not None and not outlines:
            byl = rb.fills.get(g) or {}
            items = [(l, unary_union(v)) for l, v in byl.items() if v]
        else:
            items = [(l, z.outline) for z in rb.board.zones if z.net == g and not (z.name or "").startswith("haslam-crit:")
                     for l in z.layers]
        for l, geom in items:
            if l == layer or geom is None:
                continue
            d = abs(rb.z[l] - rb.z[layer])
            if geom.contains(p) and (best is None or d < best[0]):
                best = (d, l)
    return best[1] if best else None


def plane_cover(rb, layer, region, nets=None):
    """Share of `region` covered by ground fill on `layer`, out of the part of it inside the
    ground zones' outlines there (so a planned cut-out does not count): 1.0 for a whole
    plane, less where other nets' tracks, vias and their clearances perforate it. `nets`: the
    return nets when not the grounds."""
    if layer is None or region is None or region.is_empty or rb.fills is None:
        return None
    nets = rb.gnd if nets is None else nets
    outl = [z.outline for z in rb.board.zones if z.net in nets and layer in z.layers and z.outline is not None
            and not (z.name or "").startswith("haslam-crit:")]
    if not outl:
        return None
    den = region.intersection(unary_union(outl))
    if den.area < 1e-6:
        return None
    fill = [g for n in nets for g in (rb.fills.get(n) or {}).get(layer, [])]
    if not fill:
        return 0.0
    return min(1.0, den.intersection(unary_union(fill)).area / den.area)


class _T(dict):
    """A recheck terminal with attribute access for critical_modules.cell_variants."""
    __getattr__ = dict.get


def cell_value(rb, s):
    """Hot-loop inductance (nH) of a commutation cell on the board's copper: the brief loop and the
    loops through the cell's other owned input capacitors (critical_modules.cell_variants) as one
    network: the path they share (the switches' terminals and bodies) in series with the capacitors'
    branches in parallel, the energy-minimising current split with every mutual. Only closed loops are
    measured: each capacitor's own loop L_i and, per pair, the loop the two branches close between
    themselves L_ij (first switch terminal -> one capacitor -> the other -> last switch terminal);
    haslam.physics.place_terms.loop_network turns them into M_ij = (L_i + L_j - L_ij) / 2 and
    1 / (1^T M^-1 1), never above the best single loop. (Combining whole loops as uncoupled parallel
    inductors divided the shared path by the number of capacitors; a Loop of open branch elements gave
    partial inductances from a closed-loop formula and read above every single loop.) Plane cover and
    the other extras are the brief loop's."""
    import itertools
    from haslam.physics.place_terms import loop_network
    from .critical_modules import cell_variants
    T = [rb.terminal(m[0], m[1]) for m in s.get("loop") or []]
    if len(T) < 3 or any(t is None for t in T):
        return None, dict(note="terminals not found")
    T = [_T(t) for t in T]

    def term_of(c, net):
        f = rb.fp.get(c)
        num = next((p.number for p in f.pads if p.net == net), None) if f is not None else None
        t = rb.terminal(c, [num]) if num is not None else None
        return _T(t) if t is not None else None
    R = cell_ret(rb, s)
    vs = [Tv for Tv, _cap in cell_variants(s, T, term_of)]
    v, out = _cell_loop(rb, vs[0], R)
    if len(vs) > 1 and v is not None and math.isfinite(v) and v > 1e-9:
        loops = [v] + [_cell_loop(rb, Tv, R)[0] for Tv in vs[1:]]
        pairs = [_cell_loop(rb, [a[0], T[1], b[0], b[-1], T[-2], a[-1]], R)[0]
                 for a, b in itertools.combinations(vs, 2)]
        bad = lambda x: x is None or not math.isfinite(x) or x <= 1e-9
        if not any(bad(x) for x in loops):
            pairs = [math.inf if bad(x) else x for x in pairs]
            out = dict(out, loops_nH=[round(x, 4) for x in loops])
            v = loop_network(loops + pairs)
    if v is None or not math.isfinite(v) or v <= 1e-9:
        return None, out or {}
    return v, dict(out, variants=len(vs))


def _cell_loop(rb, T, nets=None):
    n = len(T)
    side = rb.fp[T[0]["fp"]].side
    layer = rb.cu[0] if side == "F" else rb.cu[-1]
    cx = sum(t["x"] for t in T) / n
    cy = sum(t["y"] for t in T) / n
    # the ground plane layer: filled under the loop, else the one whose zone should be there
    # (a cut plane is still the loop's reference, and its cover shows the cut)
    gl = _gnd_layer(rb, layer, cx, cy, nets=nets) or _gnd_layer(rb, layer, cx, cy, outlines=True, nets=nets)
    lb = LoopBuilder(rb, layer, gl)
    for k in range(n):
        ta, tb = T[k], T[(k + 1) % n]
        if ta["fp"] == tb["fp"]:
            f = rb.fp[ta["fp"]]
            w = 0.3 if len(f.pads) > 4 else max(min(ta["width"], tb["width"]), 0.2)
            lb.body(ta, tb, body_z(f.lib_id, f.value), w)
            continue
        lb.hop(hop_pieces(rb, ta["net"], ta, tb), ta, tb)
    pts = [(t["x"], t["y"]) for t in T] + [p for H, _ in lb.lp.el.values() for h in H for p in (h[:2], h[2:4])]
    region = shapely.MultiPoint(pts).convex_hull.buffer(0.5)
    cover = plane_cover(rb, gl, region, nets)
    return lb.value(), dict(open_hops=lb.open, gnd_layer=gl,
                               plane_cover=round(cover, 4) if cover is not None else None)


def cell_body_floor(rb, s):
    """Inductance (nH) of a cell's loop through its parts' internal paths alone, with no copper
    between them: a floor no layout of these parts can go below (copper only adds to it, apart
    from small mutual terms). None without the loop's terminals."""
    T = [rb.terminal(m[0], m[1]) for m in s.get("loop") or []]
    if len(T) < 3 or any(t is None for t in T):
        return None
    T = [_T(t) for t in T]
    side = rb.fp[T[0]["fp"]].side
    layer = rb.cu[0] if side == "F" else rb.cu[-1]
    cx = sum(t["x"] for t in T) / len(T)
    cy = sum(t["y"] for t in T) / len(T)
    R = cell_ret(rb, s)
    gl = _gnd_layer(rb, layer, cx, cy, nets=R) or _gnd_layer(rb, layer, cx, cy, outlines=True, nets=R)
    lb = LoopBuilder(rb, layer, gl)
    for k in range(len(T)):
        ta, tb = T[k], T[(k + 1) % len(T)]
        if ta["fp"] == tb["fp"]:
            f = rb.fp[ta["fp"]]
            w = 0.3 if len(f.pads) > 4 else max(min(ta["width"], tb["width"]), 0.2)
            lb.body(ta, tb, body_z(f.lib_id, f.value), w)
    v = lb.lp.value()
    return v if v is not None and math.isfinite(v) else None


def decap_values(rb, s, structs=(), fallback=None):
    """A decap structure's routed loops priced like the place terms (decap_spend: per pin
    cluster or capacitor structure `structs`; without them the worst pin). Returns (value,
    extra) with extra['_alloc'] the allocation of the structure that sets the value."""
    from .critical_modules import decap_spend
    pairs, extra = decap_pairs(rb, s)
    if not pairs:
        return None, extra
    val, alloc, ex2 = decap_spend(pairs, structs, lambda u: rb.fp[u].ref if u in rb.fp else None, fallback)
    return val, dict(extra, **ex2, _alloc=alloc, _pairs=pairs)


def decap_pairs(rb, s):
    """[(pin, cap uuid, routed loop nH)] of a decap structure, and extra (open hops). Only the capacitors the
    structure owns (caps_p >= 0.5); the place terms price the others as nearest-load structures (nearest_value)."""
    ic = s.get("ic")
    rail = s.get("rail")
    gnet = s.get("ground")
    cp = s.get("caps_p") or {}
    owned = [c for c in (s.get("caps") or []) if cp.get(c, 1.0) >= 0.5]      # p < 0.5: not this IC's
    caps = [c for c in (s.get("hf_caps") or s.get("caps") or []) if c in owned]
    pins = [str(p) for p in s.get("power_pins") or []]
    pc = s.get("pin_caps") or {}
    pairs = [(str(p), c) for p, cs in pc.items() for c in cs if c in caps or c in owned]
    fic = rb.fp.get(ic)
    if fic is None:
        return [], dict(note="ic not found")
    # an unpaired capacitor serves the power pin nearest it, as the module stage
    # (critical_modules._decap_pairs) and the place terms (nearest_pin) pair it; pricing it
    # at power_pins[0] measured every cap of a multi-pin IC across the package (helios U4:
    # C9/C11/C13 0.9 mm from their pins, priced at pin 1 6-8 mm away)
    for c in caps:
        if any(c == x for _, x in pairs) or not pins:
            continue
        fc = rb.fp.get(c)
        rp = next((p.number for p in fc.pads if p.net == rail), None) if fc is not None else None
        tr = rb.terminal(c, [rp]) if rp is not None else None
        best = None
        for p in pins:
            tp = rb.terminal(ic, [p]) if tr is not None else None
            if tp is None:
                continue
            d = math.dist((tp["x"], tp["y"]), (tr["x"], tr["y"]))
            if best is None or d < best[0]:
                best = (d, p)
        pairs.append((best[1] if best is not None else pins[0], c))
    out = []
    opens = 0
    gpins = [str(x) for x in s.get("ground_pins") or []]
    for pin, cap in pairs:
        v, op = pair_loop(rb, ic, [pin], cap, rail, gnet, gpins)
        if v is None:
            continue
        opens += op
        out.append((pin, cap, v))
    ok = [x for x in out if x[2] > 1e-9 and math.isfinite(x[2])]
    if not ok:
        return [], dict(note="no pairs" if not out else "degenerate loops (all copper on the plane layer)")
    return ok, dict(open_hops=opens)


def _plane_layer(rb, layer, t):
    """The ground plane layer under terminal t (decap loops): the nearest layer other than `layer` whose ground fill
    touches t's pad copper, else (_gnd_layer) the one with fill under its centre. A through-hole pad's centre is its
    drill, which no fill covers, and the plane meets the pad only at its thermal spokes or around its antipad: tested
    at the centre, a through-hole capacitor had no plane under it and its loop was measured in free space."""
    best = None
    if rb.fills is not None and t.get("geom") is not None:
        for g in rb.gnd:
            for l, polys in (rb.fills.get(g) or {}).items():
                if l == layer or l not in rb.z or not polys:
                    continue
                d = abs(rb.z[l] - rb.z[layer])
                if (best is None or d < best[0]) and any(p.intersects(t["geom"]) for p in polys):
                    best = (d, l)
    return best[1] if best else _gnd_layer(rb, layer, t["x"], t["y"])


def _in_plane(rb, gl, net, ta, tb):
    """Whether the return between terminals ta and tb (both on net) is the image current in the plane layer gl: both
    terminals have copper on gl and one fill piece of the net there touches both. The HF return then flows in that
    plane under the forward path, whatever layer the least-length path through the net's copper takes (through-hole
    pads join every layer's pour)."""
    if gl is None or rb.fills is None or gl not in ta["layers"] or gl not in tb["layers"]:
        return False
    return any(p.intersects(ta["geom"]) and p.intersects(tb["geom"]) for p in (rb.fills.get(net) or {}).get(gl) or [])


def pair_loop(rb, ic, pins, cap, rail, gnet=None, gpins=()):
    """Routed loop (nH) of one capacitor and one power-pin cluster of a load: power pin(s) -> cap rail pad
    (the rail's copper), the cap's body, cap ground pad -> the load's return pin nearest the power pin (the
    ground's copper, or the plane under them as image current), the load's body. Returns (nH, open hops), or
    (None, 0) when a terminal is missing."""
    from .critical_modules import GND_RE
    fic, fc = rb.fp.get(ic), rb.fp.get(cap)
    if fic is None or fc is None:
        return None, 0
    tp = rb.terminal(ic, [str(p) for p in pins])
    rp = next((p.number for p in fc.pads if p.net == rail), None)
    gp = next((p.number for p in fc.pads if p.net and p.net != rail and (p.net == gnet or p.net in rb.gnd
                                                                          or GND_RE.search(p.net))), None)
    if tp is None or rp is None or gp is None:
        return None, 0
    tr, tg = rb.terminal(cap, [rp]), rb.terminal(cap, [gp])
    gpins = [str(x) for x in gpins or ()] or [p.number for p in fic.pads if p.net and (p.net == tg["net"])]
    tG = None
    for g in gpins:
        t = rb.terminal(ic, [g])
        if t is not None and (tG is None or math.dist((t["x"], t["y"]), (tp["x"], tp["y"])) <
                              math.dist((tG["x"], tG["y"]), (tp["x"], tp["y"]))):
            tG = t
    layer = rb.cu[0] if fc.side == "F" else rb.cu[-1]
    gl = _plane_layer(rb, layer, tg)
    lb = LoopBuilder(rb, layer, gl)
    lb.hop(hop_pieces(rb, rail, tp, tr), tp, tr)
    # a part body between pads whose own clearances perforate the plane under it (through-hole pads: drill,
    # antipad, thermal gap): it still runs over that plane, at its layer's height above it
    hb = rb.strip_h(tr["layers"][0], (tr["x"], tr["y"]), (tg["x"], tg["y"]))
    if hb == INF and gl is not None:
        hb = lb.hz(layer)
    lb.lp.body((tr["x"], tr["y"]), (tg["x"], tg["y"]), hb, body_z(fc.lib_id, fc.value),
               max(min(tr["width"], tg["width"]), 0.2))
    if tG is not None:
        if not _in_plane(rb, gl, tg["net"], tg, tG):
            lb.hop(hop_pieces(rb, tg["net"], tg, tG), tg, tG)
        hi = rb.strip_h(tG["layers"][0], (tG["x"], tG["y"]), (tp["x"], tp["y"]))
        if hi == INF and gl is not None:
            hi = lb.hz(rb.cu[0] if fic.side == "F" else rb.cu[-1])
        lb.lp.body((tG["x"], tG["y"]), (tp["x"], tp["y"]), hi, body_z(fic.lib_id, fic.value),
                   0.3 if len(fic.pads) > 4 else 0.5)
    elif gl is None:
        # no return pin (inductor, diode, connector, a split-supply op-amp) and no plane: the return closes
        # under the power pin, straight back
        h = rb.strip_h(layer, (tg["x"], tg["y"]), (tp["x"], tp["y"]))
        lb.lp.strip((tg["x"], tg["y"]), (tp["x"], tp["y"]), 0.5, h)
    # else: no return pin over a plane: the return is the plane's image current under the strips (a strip
    # back along them at the same height cancelled the forward path: an in-line capacitor's loop read <= 0)
    v = lb.value()
    return v, lb.open


def nearest_value(rb, st):
    """Routed loop (nH) of a nearest-load capacitor structure of the place terms (haslam.physics.build._decap_nearest:
    a capacitor the brief gives to no one load, info cap/cap_pads/loads): its loop to the load pin cluster whose power
    pins are nearest its rail pad at the board's poses, as NearestLoopComp picks it. Returns (value, extra)."""
    info = st.info or {}
    cap, rail = info.get("cap"), info.get("rail")
    fc = rb.fp.get(cap)
    if fc is None or not info.get("loads"):
        return None, dict(note="capacitor or loads not found")
    tr = rb.terminal(cap, [(info.get("cap_pads") or [None])[0]])
    if tr is None:
        return None, dict(note="capacitor rail pad not found")
    best = None
    for ld in info["loads"]:
        tp = rb.terminal(ld["ic"], ld["pins"])
        if tp is None:
            continue
        d = math.dist((tp["x"], tp["y"]), (tr["x"], tr["y"]))
        if best is None or d < best[0]:
            best = (d, ld)
    if best is None:
        return None, dict(note="no load found")
    ld = best[1]
    v, op = pair_loop(rb, ld["ic"], ld["pins"], cap, rail, ld.get("ground"), ld.get("ground_pins"))
    ref = rb.fp[ld["ic"]].ref if ld["ic"] in rb.fp else None
    if v is None or not math.isfinite(v) or v <= 1e-9:
        return None, dict(note="degenerate loop", load=ref)
    return v, dict(open_hops=op, load=ref, pins=list(ld["pins"]))


def crystal_value(rb, s):
    """Pulling (ppm) of the trace capacitance of the crystal nets' copper."""
    from haslam.physics import priors as PR
    _, S = PR.crystal_budget(s.get("f_Hz"), c_load_pf=PR.crystal_cl(s))
    nets = list(s.get("nets") or [])
    C = 0.0
    for t in rb.board.tracks:
        if t.net in nets:
            h = rb.strip_h(t.layer, t.start, t.end, n=3)
            # the dielectric between the track and that plane (the copper layer h away), not the top one
            zl = rb.z.get(t.layer, 0.0)
            pl = min(rb.cu, key=lambda l: abs(abs(rb.z[l] - zl) - h)) if h != INF else None
            er = dielectric_er(rb.cu, rb.z, list(rb.board.stackup.er or []) if rb.board.stackup else [], t.layer, pl)
            C += trace_capacitance_pf(math.dist(t.start, t.end), t.width, h if h != INF else rb.thickness, er)
    # each net's C adds to one load capacitor: C_L = C1 C2 / (C1 + C2) moves by C / 4 (place
    # terms' CrystalComp)
    return S * C / 4.0, dict(c_trace_pf=round(C, 4))


def chain_value(rb, s):
    """Surge-path L (nH): connector pin to the protector along the copper, plus its via."""
    ch = [x for x in (s.get("chain") or []) if x]
    prot = set(s.get("protection") or [])
    if len(ch) < 2 or not prot:
        return None, {}
    T = [rb.terminal(m[0], m[1]) for m in ch]
    if any(t is None for t in T):
        return None, {}
    import haslam.physics.fastloop as FL
    total = 0.0
    length = 0.0
    tprot = None
    for k in range(len(T) - 1):
        ta, tb = T[k], T[k + 1]
        if ta["fp"] == tb["fp"]:
            continue
        pcs = hop_pieces(rb, ta["net"], ta, tb)
        if pcs is None:
            pcs = [("strip", ta["layers"][0], (ta["x"], ta["y"]), (tb["x"], tb["y"]), 0.25)]
        for pc in pcs:
            if pc[0] == "via":
                continue
            _, l, a, c, w = pc
            h = rb.strip_h(l, a, c, n=3)
            hh = h if h != INF else rb.thickness
            total += lprime_hj(w, hh) * math.dist(a, c)
            length += math.dist(a, c)
        if tb["fp"] in prot:
            tprot = tb
            break
    # the protector's via runs down to the plane under it, as in the place terms' EsdComp
    # (the board thickness only where no plane is under it)
    hh = rb.thickness
    if tprot is not None:
        lay = tprot["layers"][0]
        h = rb.h_at(lay, tprot["x"], tprot["y"])
        hh = h if h != INF else rb.thickness
    lv = FL.m_self(hh, 0.15) + FL._collinear(hh, hh, 0.0)
    return total + lv, dict(surge_path_mm=round(length, 3))


def clamp_value(rb, s):
    """Shunt-path L (nH) of a protected line, what the whole surge current runs through between the line and the plane
    (haslam.physics.priors.esd_clamp_budget): the copper to the protector's line pad that the connector -> protected pin
    path does not share (nothing when the line runs through the pad), the copper from its ground pad to the
    nearest via or through-hole pad that reaches the plane, and that barrel. (None, {}) where the criterion does not
    apply (no protector from the connector's net to ground); (None, a note) where its copper is missing."""
    import haslam.physics.fastloop as FL
    ch = [x for x in (s.get("chain") or []) if x]
    prot = set(s.get("protection") or [])
    tc = rb.terminal(ch[0][0], ch[0][1]) if ch else None
    if tc is None or not prot:
        return None, {}
    tp = next((t for t in (rb.terminal(u, [p.number for p in rb.fp[u].pads if p.net == tc["net"]])
                           for u in sorted(prot) if u in rb.fp) if t is not None), None)
    if tp is None:
        return None, {}

    def nh(strips):
        L = 0.0
        for l, g, w in strips:
            for part in getattr(g, "geoms", [g]):
                if part.length > 0:
                    h = rb.strip_h(l, part.coords[0], part.coords[-1], n=3)
                    L += lprime_hj(w, h if h != INF else rb.thickness) * part.length
        return L
    from shapely.geometry import LineString

    def strips(pcs):
        return [(l, LineString([a, c]), w) for k, l, a, c, w in (p for p in pcs or [] if p[0] != "via")]
    # the tap: where the protector's branch leaves the line to the protected pin
    td = next((t for t in (rb.terminal(m[0], m[1]) for m in ch[1:] if m[0] not in prot)
               if t is not None and t["net"] == tc["net"]), None)
    to_prot, to_pin = hop_pieces(rb, tc["net"], tc, tp), hop_pieces(rb, tc["net"], tc, td) if td is not None else None
    pads = [p for p in rb.fp[tp["fp"]].pads if p.net in rb.gnd]
    if not pads:
        return None, {}
    if to_prot is None:
        return None, dict(note="no copper from the connector to the protector")
    tap = 0.0
    if to_pin is not None:
        line = {}
        for l, g, _ in strips(to_pin):
            line[l] = g.buffer(1e-3) if l not in line else line[l].union(g.buffer(1e-3))
        own = tp["geom"]                      # the pad itself is the clamp
        tap = nh([(l, g.difference(own).difference(line[l]) if l in line else g.difference(own), w)
                  for l, g, w in strips(to_prot)])
    # the ground: from the protector's ground pads to the plane
    best = None
    f = rb.fp[tp["fp"]]
    for p in pads:
        tg = rb.terminal(f.uuid, [p.number])
        layer = tg["layers"][0]
        gl = _plane_layer(rb, layer, tg)
        hh = abs(rb.z[gl] - rb.z[layer]) if gl is not None else rb.thickness
        lv = FL.m_self(hh, 0.15) + FL._collinear(hh, hh, 0.0)
        g = rb.graph(p.net)
        srcs = g.pad_node.get((f.uuid, p.number)) or []
        far = {gl} if gl is not None else {rb.cu[-1] if layer == rb.cu[0] else rb.cu[0]}
        if any(far & set(g.nodes[k][1]) for k in srcs):
            v = lv                            # a through-hole pad is its own barrel
        else:
            dsts = [k for k, n in enumerate(g.nodes) if n[0] in ("via", "pad") and layer in n[1] and far & set(n[1])]
            path = g.path(srcs, dsts) if srcs and dsts else None
            if path is None:
                continue
            v = lv + nh([(pc[1], LineString([a, c]).difference(tg["geom"]), pc[4])
                         for pc, a, c in ((pc, pc[2], pc[3]) for pc, _, _ in path)])
        best = v if best is None else min(best, v)
    if best is None:
        return None, dict(note="the protector's ground pad has no copper to the plane")
    return tap + best, dict(tap_nH=round(tap, 4))


VALUES = {"cell": cell_value, "path": cell_value, "decap": decap_values, "crystal": crystal_value, "chain": chain_value}


# ----------------------------------------------------------------------------- rails (DC)
def rail_drops(rb, brief):
    """Per routed rail: the copper resistance (mOhm) of the least-resistance path from the
    source to each load (tracks R_s l / w, vias, pours as 2 mm strips) and the drop at the
    E5 design current; the DC passport (tools/research/physics/suite_passports.py) is the
    exact check."""
    out = {}
    nets = brief.get("nets") or {}
    for net, r in nets.items():
        if (r or {}).get("role") != "rail":
            continue
        src = (r.get("source") or {}).get("part")
        if src not in rb.fp:
            continue
        g = rb.graph(net)
        ks = [k for (fu, num), kk in g.pad_node.items() if fu == src for k in kk]
        if not ks:
            continue
        loads = {fu for (fu, num) in g.pad_node if fu != src}
        res = {}
        for u in loads:
            kd = [k for (fu, num), kk in g.pad_node.items() if fu == u for k in kk]
            p = g.path(ks, kd)
            if p is None:
                res[rb.fp[u].ref] = None
                continue
            R = 0.0
            last = None
            for piece, a, b in p:
                kind, l, pa, pb, w = piece
                if last is not None and l != last:
                    R += r_via(rb.thickness, 0.3)
                R += r_track(math.dist(pa, pb), w)
                last = l
            res[rb.fp[u].ref] = round(1e3 * R, 3)
        out[net] = res
    return out


# ----------------------------------------------------------------------------- board physics
def _in_window(rb, m, window):
    """Whether any member part of module m has its origin inside `window` (a shapely
    geometry, or (x0, y0, x1, y1))."""
    if not hasattr(window, "contains"):
        from shapely.geometry import box
        window = box(*window)
    from shapely.geometry import Point
    for u in m.parts:
        f = rb.fp.get(u)
        if f is not None and window.intersects(Point(f.x, f.y)):
            return True
    return False


@EX.final_fidelity          # --physics-fidelity exact / multi: loops by PEEC (haslam.physics.exact)
def board_physics(board, brief=None, fills="kicad", kinds=("cell", "path", "decap", "crystal", "chain"), terms=None,
                  window=None, rails=True, pdn=False):
    """Every module's routed value, allocation and u on a finished board (see the module
    docstring), priced against the place terms' allocations (`terms`, built when None).
    fills: 'kicad' (refill with KiCad), None (zone outlines) or a dict. window (a shapely
    geometry or (x0, y0, x1, y1), mm): only the modules with a member part there; rails:
    also the rail drops ('_rails'); pdn: also haslam.excite.pdn's screen with the routed decap
    loops ('_pdn', its hazards inside; report-only, so the guards and rechecks leave it off)."""
    b = board if not isinstance(board, (str, Path)) else load(board)
    if brief is None:
        from haslam.circuit.brief import build
        brief = build(b)
    fl = None
    if fills == "kicad":
        fl = fills_of(b.path)
    elif isinstance(fills, dict):
        fl = fills
    rb = RoutedBoard(b, fills=fl, brief=brief)
    from haslam.physics import priors as PR
    from .critical_modules import allocation, modules_from_brief, place_structs, place_terms
    if terms is None:
        terms = place_terms(b, brief)
    out = {}
    loops = {}
    actx = _AllocCtx(rb, brief, terms)
    # capacitors the place terms give to whichever load they sit next to (unowned, rail groups, low ownership): one
    # structure each (decap:<rail>:<ref>:nearest), measured as such; a brief decap whose every capacitor is one of
    # them has no structure of its own in the place terms, so it is not a module here either (it was counted as a
    # module without a value: missing). out['_pooled'] lists those, with the structures that price their caps.
    near = [st for st in getattr(terms, "structs", None) or () if st.kind == "decap" and (st.info or {}).get("nearest")
            and (st.info or {}).get("cap")] if "decap" in kinds else []
    by_cap = {st.info["cap"]: st.id for st in near}
    pooled = {}
    for m in modules_from_brief(brief, kinds):
        if window is not None and not _in_window(rb, m, window):
            continue
        if m.kind == "decap" and by_cap and not place_structs(terms, m.id):
            caps = [c for c in (m.spec.get("hf_caps") or m.spec.get("caps") or []) if c in rb.fp]
            if caps and all(c in by_cap for c in caps):
                pooled[m.id] = sorted({by_cap[c] for c in caps})
                continue
        fn = VALUES.get(m.kind)
        if fn is None and m.kind != "decap":
            out[m.id] = dict(kind=m.kind, error=f"no routed value for kind {m.kind!r}")
            continue
        try:
            if m.kind == "decap":
                v, extra = decap_values(rb, m.spec, place_structs(terms, m.id), allocation(actx, m))
            else:
                v, extra = fn(rb, m.spec)
        except Exception as e:  # noqa: BLE001
            out[m.id] = dict(kind=m.kind, error=f"{type(e).__name__}: {e}")
            continue
        a = extra.pop("_alloc", None) if isinstance(extra, dict) else None
        for _, cap, lv in (extra.pop("_pairs", None) or []) if isinstance(extra, dict) else ():
            ref = rb.fp[cap].ref if cap in rb.fp else None
            if ref:
                loops[ref] = min(loops.get(ref, INF), lv)
        if v is None:
            out[m.id] = dict(kind=m.kind, **extra)
            continue
        a = a or allocation(actx, m)
        out[m.id] = dict(kind=m.kind, value=round(v, 4), unit=a.unit, alloc=round(a.value, 4),
                         u=round(v / a.value, 4) if a.value > 0 else None, **extra)
        if m.kind == "chain":
            # the same chain's second criterion (the place terms' <id>:clamp): what the protected pin sees
            a = PR.esd_clamp_budget()
            try:
                v, extra = clamp_value(rb, m.spec)
            except Exception as e:  # noqa: BLE001
                v, extra = None, dict(error=f"{type(e).__name__}: {e}")
            if v is not None:
                extra = dict(value=round(v, 4), unit=a.unit, alloc=round(a.value, 4), u=round(v / a.value, 4), **extra)
            if extra:                             # (None, {}): the criterion does not apply to this chain
                out[f"{m.id}:clamp"] = dict(kind="clamp", **extra)
    for st in near:
        if window is not None and not _in_window(rb, _Members([st.info["cap"]] + [ld["ic"] for ld in st.info["loads"]]),
                                                 window):
            continue
        try:
            v, extra = nearest_value(rb, st)
        except Exception as e:  # noqa: BLE001
            out[st.id] = dict(kind="decap", error=f"{type(e).__name__}: {e}")
            continue
        if v is None:
            out[st.id] = dict(kind="decap", **extra)
            continue
        ref = rb.fp[st.info["cap"]].ref
        loops[ref] = min(loops.get(ref, INF), v)
        a = st.alloc
        out[st.id] = dict(kind="decap", value=round(v, 4), unit=a.unit, alloc=round(a.value, 4),
                          u=round(v / a.value, 4) if a.value > 0 else None, pairing="nearest_load", **extra)
    if pooled:
        out["_pooled"] = pooled
    if rb.assumed:
        out["_assumed"] = sorted(rb.assumed)
    if rails:
        out["_rails"] = rail_drops(rb, brief)
    if pdn:
        try:
            from haslam.excite import pdn as PDN
            out["_pdn"] = PDN.compact(PDN.screen(b, brief, loops=loops, stage="routed"))
        except Exception as e:  # noqa: BLE001 - a report-only screen
            out["_pdn"] = dict(error=f"{type(e).__name__}: {e}")
    return out


class _Members:
    """A module's member parts, for _in_window."""

    def __init__(self, parts):
        self.parts = parts


class _AllocCtx:
    """What critical_modules.allocation needs: volts, rail_volts, npins, terms."""

    def __init__(self, rb, brief, terms):
        self.rb, self.terms = rb, terms
        self.nets = brief.get("nets") or {}

    def volts(self, net):
        from .critical_modules import Ctx
        return Ctx.volts(self, net)

    def rail_volts(self, net, what=""):
        from .critical_modules import Ctx
        return Ctx.rail_volts(self, net, what)

    def npins(self, u):
        from .critical_modules import pin_count
        f = self.rb.fp.get(u)
        return pin_count(f) if f is not None else 2


def fills_of(board_path):
    """{net: {layer: [Polygon]}} of KiCad's refill of a board (pcbnew_io.zone_fills)."""
    from haslam.board import pcbnew_io
    # HASLAM_ZONE_FILL_TIMEOUT: a heavily poured board's refill can take longer than the default (USB armory: > 15 min)
    mb = os.path.getsize(board_path) / 1e6
    try:
        d = pcbnew_io.zone_fills(board_path, timeout=float(os.environ.get("HASLAM_ZONE_FILL_TIMEOUT", "900")))
    finally:
        budget.charge("fill_run", 1)            # units: KiCad zone refills (pcbnew subprocess)
        budget.charge("fill_mb", mb)            # units: MB of the refilled board file
    out = {}
    for z in d.get("zones") or []:
        if not z.get("net") or (z.get("name") or "").startswith("haslam-crit:"):
            continue                    # guard pours are the bridge's hint, not copper (teardrops are copper)
        for l, rings_list in (z.get("layers") or {}).items():
            for rings in rings_list:
                if rings and len(rings[0]) >= 3:
                    pg = Polygon(rings[0], [h for h in rings[1:] if len(h) >= 3])
                    if not pg.is_valid:
                        pg = pg.buffer(0)
                    out.setdefault(z["net"], {}).setdefault(l, []).append(pg)
    return out


# ----------------------------------------------------------------------------- recheck
def recheck(board_routed, brief, stage, rise=0.15, fills="kicad", terms=None, cover_drop=0.10, window=None):
    """Modules whose routed utilization rose by more than `rise` over `stage` ({id: u} or
    {id: {u, plane_cover}}), crossed the budget, or whose ground plane under the loop lost
    more than `cover_drop` of its cover (other nets' copper perforating it). window (shapely
    geometry or (x0, y0, x1, y1)): only the modules with a member part there (and no rail
    drops). Returns dict(modules={id: {u_stage, u_routed, ...}}, retweak=[ids], rails)."""
    phys = board_physics(board_routed, brief=brief, fills=fills, terms=terms, window=window, rails=window is None)
    if window is not None:
        stage = {k: v for k, v in (stage or {}).items() if k in phys}
    mods = {}
    flagged = []
    for mid, st in (stage or {}).items():
        st = st if isinstance(st, dict) else dict(u=st)
        u0, c0 = st.get("u"), st.get("plane_cover")
        r = phys.get(mid) or {}
        u1, c1 = r.get("u"), r.get("plane_cover")
        rec = dict(u_stage=u0, u_routed=u1, value=r.get("value"), unit=r.get("unit"), cover_stage=c0, cover_routed=c1)
        worse = u0 is not None and u1 is not None and (u1 > u0 * (1.0 + rise) or (u0 <= 1.0 < u1))
        cut = c0 is not None and c1 is not None and c1 < c0 - cover_drop
        rec["flag"] = bool(worse or cut)
        if cut:
            rec["why"] = "plane perforated"
        if worse or cut:
            flagged.append(mid)
        mods[mid] = rec
    return dict(modules=mods, retweak=flagged, rails=phys.get("_rails"))


# ----------------------------------------------------------------------------- stage values
def locked_only(board_routed, dst):
    """dst = the routed board with its unlocked routing removed (the critical copper alone)."""
    from . import critical_write as W
    items = W.routing(board_routed)
    W.edit(board_routed, dst, remove=[r["uuid"] for r in items if not r["locked"]])
    for ext in (".kicad_pro", ".kicad_dru", ".kicad_prl", ".haslam_intent.json"):
        s = Path(board_routed).with_suffix(ext)
        if s.exists():
            import shutil
            shutil.copy2(s, Path(dst).with_suffix(ext))
    return dst


def stage_values(board, brief, fills="kicad", terms=None, window=None):
    """{module id: {u, plane_cover}} on a board (the module stage: its critical copper alone)."""
    ph = board_physics(board, brief=brief, fills=fills, terms=terms, window=window, rails=False)
    return {k: dict(u=v["u"], plane_cover=v.get("plane_cover")) for k, v in ph.items()
            if k != "_rails" and isinstance(v, dict) and v.get("u") is not None}


def routed_stage(stage, sess):
    """The stage values of the modules the critical stage routed: the rest (doubtful
    pairings, skipped kinds) never had critical copper to protect."""
    mine = {m.id for m in sess.modules if m.status in ("routed", "partial")}
    return {k: v for k, v in stage.items() if k in mine}


def modules_to_retweak(board_routed, brief, stage=None, rise=0.15, workdir=None, terms=None, window=None):
    """The joint loop's interface: module ids whose routed physics worsened (see recheck);
    without `stage`, the module stage is the routed board's locked (critical) copper alone.
    window: as in recheck."""
    import tempfile
    if stage is None:
        with tempfile.TemporaryDirectory(prefix="haslam-recheck-", dir=workdir) as d:
            lo = locked_only(board_routed, Path(d) / "locked.kicad_pcb")
            stage = stage_values(lo, brief, terms=terms, window=window)
    return recheck(board_routed, brief, stage, rise=rise, terms=terms, window=window)


# ----------------------------------------------------------------------------- re-tweak
def module_region(sess, mid, margin=1.0):
    """The board region a module's physics lives in: hull of its copper and terminals."""
    geoms = []
    for it in sess.space.routed:
        if it.owner and it.owner[0] == mid:
            geoms.append(it.geom.buffer(it.r))
    m = next((x for x in sess.modules if x.id == mid), None)
    if m is not None:
        for u in m.parts:
            for it in sess.space.pads_by_fp.get(u, []):
                if it.net:
                    geoms.append(it.geom)
    if not geoms:
        return None
    return unary_union(geoms).convex_hull.buffer(margin)


def guard_zones(board, region, net, layer, name, min_area=0.5):
    """Guard pours [(net, layer, rings, name, priority)] over `region` on `layer`: inside the
    zones of `net` there (the plane they guard), outside every other net's zone on the
    layer, one priority above every zone on it (KiCad reports overlapping zones of equal
    priority as zones_intersect, even of one net)."""
    from shapely.geometry import Polygon as _Poly
    own = [z.outline for z in board.zones if z.net == net and layer in z.layers and z.outline is not None
           and not (z.name or "").startswith("haslam-crit:")]
    if not own or region is None or region.is_empty:
        return []
    g = region.intersection(unary_union(own))
    other = [z.outline for z in board.zones if z.net and z.net != net and layer in z.layers and z.outline is not None]
    if other:
        g = g.difference(unary_union(other).buffer(0.05))
    prio = 1 + max([int(z.priority or 0) for z in board.zones if layer in z.layers] or [0])
    out = []
    for part in getattr(g, "geoms", [g]):
        if isinstance(part, _Poly) and part.area > min_area:
            for piece in _hole_free(part):          # a zone is written as one outline
                if piece.area > min_area:
                    out.append((net, layer, [list(piece.exterior.coords)], name, prio))
    return out


def merge_guards(guards, min_area=0.5):
    """Guards of one net and layer united into non-overlapping hole-free pieces, so two
    modules' guards never overlap each other at one priority (zones_intersect); each piece
    keeps the highest priority and the first name of what it merges."""
    from shapely.geometry import Polygon as _Poly
    groups = {}
    for g in guards:
        net, layer, rings, name = g[:4]
        prio = g[4] if len(g) > 4 else 0
        e = groups.setdefault((net, layer), dict(polys=[], prio=prio, names=[]))
        e["polys"].append(_Poly(rings[0]))
        e["prio"] = max(e["prio"], prio)
        e["names"].append(name)
    out = []
    for (net, layer), e in groups.items():
        u = unary_union(e["polys"])
        names = list(dict.fromkeys(e["names"]))
        name = names[0] + (f"+{len(names) - 1}" if len(names) > 1 else "")
        for part in getattr(u, "geoms", [u]):
            if isinstance(part, _Poly) and part.area > min_area:
                for piece in _hole_free(part):
                    if piece.area > min_area:
                        out.append((net, layer, [list(piece.exterior.coords)], name, e["prio"]))
    return out


def _hole_free(poly):
    """Pieces of a polygon without holes: cut through each hole's centroid until none is left."""
    from shapely.geometry import Polygon as _Poly
    from shapely.ops import split
    out, todo = [], [poly]
    while todo:
        p = todo.pop()
        if not p.interiors:
            out.append(p)
            continue
        c = _Poly(p.interiors[0]).centroid
        x0, y0, x1, y1 = p.bounds
        parts = [q for q in split(p, LineString([(c.x, y0 - 1.0), (c.x, y1 + 1.0)])).geoms
                 if isinstance(q, _Poly) and q.area > 1e-9]
        if len(parts) < 2:
            continue                                # cannot be cut: leave it out (never over-cover)
        todo += parts
    return out


def _plane_layers(sess, mid, region):
    """Layers of the planes under a module (where foreign copper perforates its return)."""
    m = next((x for x in sess.modules if x.id == mid), None)
    out = set()
    if m is None or region is None:
        return out
    c = region.centroid
    for u in m.parts:
        side = sess.ctx.side_layer(u)
        h, pl, pn = sess.ctx.plane(side, c.x, c.y, gnd=True)
        if pl is not None:
            out.add((pl, pn))
        h, pl, pn = sess.ctx.plane(side, c.x, c.y, gnd=False)
        if pl is not None:
            out.add((pl, pn))
    return out


def conflicts(board_routed, sess, mid, region, whole_nets=True, max_nets=4):
    """Unlocked routing of other nets that cuts the module's planes inside its region, or
    crowds its own layer there: [uuid]. With `whole_nets`, all the unlocked routing of the
    (at most `max_nets`, shortest first) nets that do: a net ripped whole is re-routed from
    its pins, while a fragment left behind is fixed copper the general router must join
    in its middle, which Freerouting does not do (every partial rip-up lost connections)."""
    from haslam.board.kicad_file import load as _load
    b = _load(board_routed)
    m = next((x for x in sess.modules if x.id == mid), None)
    nets = {it.net for it in sess.space.routed if it.owner and it.owner[0] == mid}
    planes = _plane_layers(sess, mid, region)
    players = {l for l, _ in planes}
    own_layers = {sess.ctx.side_layer(u) for u in (m.parts if m else [])}
    out = []
    for t in b.tracks:
        if t.locked or t.net in nets:
            continue
        if t.layer not in players and t.layer not in own_layers:
            continue
        if LineString([t.start, t.end]).buffer(t.width / 2).intersects(region):
            out.append(t.uuid)
    for v in b.vias:
        if v.locked or v.net in nets:
            continue
        if Point(v.x, v.y).buffer(v.size / 2).intersects(region):
            out.append(v.uuid)
    if whole_nets and out:
        hit = {x.net for x in list(b.tracks) + list(b.vias) if x.uuid in set(out)}
        length = {n: sum(math.dist(t.start, t.end) for t in b.tracks if t.net == n and not t.locked) for n in hit}
        keep = sorted(hit, key=lambda n: length[n])[:max_nets]
        out = [x.uuid for x in list(b.tracks) + list(b.vias) if x.net in keep and not x.locked]
    return out, planes


def retweak_loop(sess, routed, input_path, output_path, wd, rounds=3, seed=0, deadline=None, bridge_opts=None,
                 rise=0.15, log=print):
    """Recheck the routed board; for flagged modules rip up the conflicting copper of other
    nets in their region, guard their planes, let the bridge re-route, keep the round when
    KiCad's DRC is no worse; repeat up to `rounds` (see the module docstring)."""
    from . import bridge as BR
    from . import critical_write as W
    from . import drc as D
    wd = Path(wd)
    brief = sess.brief
    w0 = wd / "crit.kicad_pcb"
    hist = []
    t0 = clock_now()

    def left():
        return (deadline - clock_now()) if deadline else 1e9

    def score(board):
        st = D.stage_board(board, input_path, wd / f"drc_{Path(board).stem}")
        rep = D.run(st, st.with_suffix(".json"), timeout=max(30, min(300, left())))
        s_ = D.summary(rep)
        return s_
    try:
        stage = stage_values(w0, brief)
    except Exception as e:  # noqa: BLE001
        return dict(error=f"stage values: {type(e).__name__}: {e}")
    stage = routed_stage(stage, sess)
    cur = Path(routed)
    cur_s = score(cur)
    cur_rc = recheck(cur, brief, stage, rise=rise)
    hist.append(dict(round=0, errors=cur_s["errors"], unconnected=cur_s["unconnected"],
                     u={k: (v.get("u_stage"), v.get("u_routed")) for k, v in cur_rc["modules"].items()},
                     cover={k: (v.get("cover_stage"), v.get("cover_routed")) for k, v in cur_rc["modules"].items()
                            if v.get("cover_stage") is not None},
                     flagged=cur_rc["retweak"]))
    log(f"recheck 0: flagged {cur_rc['retweak']}; {cur_s['errors']} errors, {cur_s['unconnected']} unconnected")
    for k in range(1, rounds + 1):
        if not cur_rc["retweak"] or left() < 90:
            break
        work = wd / f"rt{k}.kicad_pcb"
        W.stage(cur, wd, f"rt{k}")
        rip, guards = [], []
        bcur = load(cur)        # its zones include the first pass's guards: new ones go above them
        for mid in cur_rc["retweak"]:
            region = module_region(sess, mid)
            if region is None:
                continue
            uu, planes = conflicts(cur, sess, mid, region)
            rip += uu
            for (pl, pn) in planes:
                if pn and region.area > 0:
                    guards += guard_zones(bcur, region, pn, pl, f"{W.GUARD_PREFIX}{mid}")
        guards = merge_guards(guards)
        if not rip:
            hist.append(dict(round=k, note="nothing to rip up"))
            break
        W.edit(cur, work, remove=rip, lock="all")
        tmp = wd / f"rt{k}_g.kicad_pcb"
        W.append_items(work, tmp, zones=guards)
        W.stage(tmp, wd, f"rt{k}_g")
        out = wd / f"rt{k}_routed.kicad_pcb"
        b = BR.route(tmp, out, seed=seed + k, time_s=max(30.0, 0.8 * left() - 20.0), workdir=wd / f"bridge_rt{k}",
                     opts=dict(bridge_opts or {}, keep=True), log=log)
        if not out.exists():
            hist.append(dict(round=k, ripped=len(rip), note=f"bridge: {b.get('status')}"))
            break
        clean = wd / f"rt{k}_clean.kicad_pcb"
        # unlock what this round locked (everything but the critical copper), drop the guards
        crit = {r["uuid"] for r in W.routing(w0) if r["locked"]}
        allr = W.routing(out)
        W.edit(out, clean, unlock=[r["uuid"] for r in allr if r["uuid"] not in crit and r["locked"]], drop_guards=True)
        W.stage(clean, wd, f"rt{k}_clean")
        s_ = score(clean)
        rc = recheck(clean, brief, stage, rise=rise)
        def badness(r, ms):
            return sum((r["modules"].get(m, {}).get("u_routed") or 0.0)
                       - (r["modules"].get(m, {}).get("cover_routed") or 0.0) for m in ms)
        better_phys = badness(rc, cur_rc["retweak"]) < badness(cur_rc, cur_rc["retweak"]) - 1e-6
        # kept only when neither completion nor legality gets worse and the physics improves
        keep = s_["unconnected"] <= cur_s["unconnected"] and s_["errors"] <= cur_s["errors"] and better_phys
        hist.append(dict(round=k, ripped=len(rip), guards=len(guards), errors=s_["errors"], unconnected=s_["unconnected"],
                         u={m: (v.get("u_stage"), v.get("u_routed")) for m, v in rc["modules"].items()},
                         cover={m: (v.get("cover_stage"), v.get("cover_routed")) for m, v in rc["modules"].items()
                                if v.get("cover_stage") is not None},
                         flagged=rc["retweak"], kept=keep))
        log(f"retweak {k}: ripped {len(rip)}, {s_['errors']} errors, {s_['unconnected']} unconnected, "
            f"flagged {rc['retweak']} ({'kept' if keep else 'discarded'})")
        if keep:
            cur, cur_s, cur_rc = clean, s_, rc
            W.transplant(cur, input_path, output_path)
        else:
            break
    return dict(rounds=hist, final=dict(errors=cur_s["errors"], unconnected=cur_s["unconnected"]),
                seconds=round(clock_now() - t0, 1))
