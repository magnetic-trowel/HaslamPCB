# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Reference planes: the circuit's ground as the plane every signal returns in, made by the default flow itself.

    from haslam.route import ref_planes
    got = ref_planes.pre_route(input_path, workdir)                 # inner planes, before routing (bridge)
    rep = ref_planes.run("routed.kicad_pcb", "out.kicad_pcb", gate=False)   # outer pours + stitching (finish part)

    python -m haslam.route.ref_planes IN OUT [--report R.json] [--pre-route]

Since task spec 12 a task gives no pours: a board's planes are the method's to make. The rules this module follows
(docs/topics/rules/si-fundamentals.md, docs/topics/physics/rule-genealogy-routing-style-dfm.md R25-R29,
docs/topics/physics/fields-si-emi.md section 5):

1. Which net. The return of a signal flows in the reference copper next to it (si-fundamentals rule 1). The reference
   is the circuit's primary ground (haslam.circuit.roles: role "ground", subrole "ground"; chassis and secondary
   grounds are not signal references). A board whose brief names no ground gets nothing.
2. Inner planes, before routing (`pre_route`). On a board with inner copper layers, every inner layer next to an outer
   layer (In1 under F.Cu, the last inner layer over B.Cu) becomes a solid plane of the reference: each outer layer's
   signals then have continuous reference copper one dielectric away, and a signal via between the outer layers
   changes between two planes of one net, which a return via joins (haslam.route.return_vias), never between two
   nets (a reference change crosses through a capacitor, ~1 nH more). Human four-layer boards do the same (corpus
   sample of 400: 85 % have a plane on both inner layers). A layer that already has a copper zone on a net keeps the
   designer's copper and gets none. The planes go in before routing so the bridge's own plane machinery applies to
   them as to a human plane: pads reach the plane by a stub and via (lastmile.plane_escapes), and a trace on the plane
   layer costs plane_cost x (bridge planes "cost"), so the routing layer the plane takes is priced, not forbidden.
   A through-hole pad of the plane's net whose neighbours leave too little room for its relief's spokes gets the
   thermal gap all round instead (relieve_reference, by KiCad's DRC on the unrouted board), and is routed.
   Middle layers of six or more (stripline between the planes) stay routing layers: ground fill on multilayer is
   no default (R28).
   What the two layers become is chosen per board (plane_choice, setting ref_planes.inner "choose"): no plane,
   ground on both, or ground and a power plane of one rail, ranked as the joint loop ranks boards: connections the
   remaining routing layers cannot carry (routing_room: global-routing cut capacity of each boundary between regions
   one median connection long, against the minimum spanning tree demand crossing it), then budgets exceeded, then
   budgets spent (each rail routed as a track: its drop over its loads' supply tolerance; each signal that changes
   between a ground and a power plane: its return's dV over its receivers' noise margin). A plane takes a routing
   layer, and on a dense board the connections it costs outweigh the return paths it gives; no plane is taken only
   when its lead is larger than the estimate's measured uncertainty (ROOM_SIGMA).
3. Outer pours, after routing (`run`, finish part "planes"). On a two-layer board the reference pours both outer
   layers in the room the routing left (R27: the pour becomes the return plane where it is stitched and continuous),
   below every other zone; KiCad's fill keeps the clearances. It comes after routing: a pour drawn first is cut into
   pieces by the routing it does not know, while a pour added to a routed ground only adds copper.
4. Stitching. Vias of the reference join its fills on two layers: (a) each fill piece no copper of the net touches
   (an island KiCad would remove) to fill of the net on another layer, one via; (b) a lattice whose pitch keeps the
   parallel-plate cavity between the fills cut off up to the board's knee frequency: Belov's wire-medium cut-off,
   k_p^2 a^2 = 2 pi / (ln(a / 2 pi r) + 0.5275), solved for the pitch a at f_p = 0.5 / t_r of the fastest edge
   the brief knows (haslam.physics.return_path.net_edges: stated, driver family or interface, each marked assumed
   where it is a family default). No known edge: no lattice (there is no frequency to cut off). Every via is legal
   by the bridge's rules (critical_space.Space) and keeps out of other nets' fills (a via there would hole their pour).

Zone settings come from the board's rules: clearance the reference's net-class clearance (at least the widest
solder-mask expansion on the layer, so a pour never shows in another net's mask opening), minimum width the board's
minimum track width (else the class width), thermal gap the clearance, spoke width the reference's class track width.
Pads: solid on surface-mount pads (reflow: a relief has no physical basis, R25), thermal reliefs on through-hole
pads (hand and wave soldering); thermal reliefs on every pad when the operating facts say hand soldering.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import tempfile
from pathlib import Path

from shapely.geometry import Point, box
from shapely.ops import unary_union

from haslam import settings as _settings
from haslam.budget import now as clock_now

from . import critical_write as W

NAME = "haslam-ref:"         # zone name prefix: haslam-ref:<net>
C0 = 299792458.0             # m/s
BELOV_K = 0.5275             # wire-medium constant of Belov's cut-off (fields-si-emi.md section 5)

# JEDEC supply ranges and LVTTL/LVCMOS noise margins by nominal supply (V): (supply min, supply max, noise margin, standard).
# A load's supply tolerance below nominal is the budget of its rail's drop; a receiver's noise margin (the smaller of
# V_OH min - V_IH min and V_IL max - V_OL max) the budget of the noise a reference change adds to its signal. Used where
# no datasheet states the part's range, marked "assumed"; a rail between standards takes the nearest one's fractions.
IO_STANDARDS = {
    5.0: (4.5, 5.5, 0.4, "5 V TTL levels (V_OH 2.4/V_IH 2.0, V_IL 0.8/V_OL 0.4), supply +-10 %"),
    3.3: (3.0, 3.6, 0.4, "JESD8-C LVTTL/LVCMOS (V_OH 2.4/V_IH 2.0, V_IL 0.8/V_OL 0.4)"),
    2.5: (2.3, 2.7, 0.3, "JESD8-5 (V_OH 2.0/V_IH 1.7, V_IL 0.7/V_OL 0.4)"),
    1.8: (1.65, 1.95, 0.18, "JESD8-7 (V_OH VDD-0.45/V_IH 0.65 VDD, V_IL 0.35 VDD/V_OL 0.45)"),
    1.5: (1.4, 1.6, 0.15, "JESD8-11 (V_OH 0.75 VDD/V_IH 0.65 VDD, V_IL 0.35 VDD/V_OL 0.25 VDD)"),
    1.2: (1.14, 1.26, 0.12, "JESD8-12 (V_OH 0.75 VDD/V_IH 0.65 VDD, V_IL 0.35 VDD/V_OL 0.25 VDD)"),
}

# routing_room's uncertainty on the difference of two estimates (no plane against a plane configuration): its error,
# actual minus estimated difference in open connections, scales as sqrt(sum of the two estimates) (counting noise of
# the overflowing connections), with this factor: the median absolute standardised error over 80 route runs of
# plane-choice30-e1a2 and plane-continuum30b (30 four-layer boards, seeds 0-1; no plane against two ground planes, a
# ground and a power plane and one ground plane with a filled routed layer; both estimates > 0) over the normal
# distribution's median absolute deviation (0.6745): 2.083 / 0.6745. Plain mean error is dominated by router outliers
# and is no estimate of the spread.
ROOM_SIGMA = 3.088

DEFAULTS = dict(
    inner="choose",          # inner layers made planes before routing: "choose" (plane_choice: no plane, two ground
                             # planes or a ground and a power plane, whichever ranks first: open connections, then
                             # budgets exceeded, then budgets spent), and test switches "adjacent" (two ground
                             # planes), "one" (one ground plane next to the outer layer with the most pads),
                             # "gnd-pwr" (a ground and a power plane, the rail by plane_choice), "off"
    outer=True,              # test switch: two-layer boards get reference pours on both outer layers after routing
    stitch_fills=True,       # test switch: stitching vias between the reference's fills (islands, cavity lattice)
)


# ----------------------------------------------------------------------------- pure rules
def copper_order(board):
    """Copper layers top to bottom: the stackup's, else the board's layer table (F.Cu, In1.Cu.., B.Cu)."""
    st = getattr(board, "stackup", None)
    if st is not None and getattr(st, "copper", None):
        return list(st.copper)
    cu = [l for l in (getattr(board, "layers", None) or {}) if str(l).endswith(".Cu")]

    def key(l):
        if l == "F.Cu":
            return 0
        if l == "B.Cu":
            return 10 ** 6
        m = re.match(r"In(\d+)\.Cu$", l)
        return int(m.group(1)) if m else 10 ** 5
    return sorted(cu, key=key)


def reference_net(brief, board_nets=None):
    """(net, why) of the board's signal reference: the brief's primary ground, else its ground with the most evidence
    that is not chassis; (None, why) without one."""
    nets = (brief or {}).get("nets") or {}
    have = set(board_nets) if board_nets is not None else set(nets)
    grounds = [(n, r) for n, r in nets.items() if (r or {}).get("role") == "ground" and n in have]
    if not grounds:
        return None, "the brief names no ground net"
    prim = [n for n, r in grounds if r.get("subrole") == "ground"]
    if prim:
        return sorted(prim)[0], "primary ground (haslam.circuit.roles)"
    rest = [(n, r) for n, r in grounds if r.get("subrole") != "chassis"]
    if not rest:
        return None, "only chassis grounds"
    n, _r = max(rest, key=lambda t: (float(t[1].get("confidence") or 0.0), t[0]))
    return n, "ground with the most evidence (no primary ground)"


def inner_plane_layers(cu, mode="adjacent", pads_per_layer=None):
    """Inner layers that become reference planes: those next to an outer layer ("adjacent"), or only the one next to
    the outer layer with the most pads ("one"), none ("off") or when the board has no inner layers."""
    if mode == "off" or len(cu) < 4:
        return []
    top, bot = cu[1], cu[-2]
    if mode in ("one", "gnd-pwr", "choose"):
        pp = pads_per_layer or {}
        first = top if pp.get(cu[0], 0) >= pp.get(cu[-1], 0) else bot
        if mode == "one":
            return [first]
        return list(dict.fromkeys([first, bot if first == top else top]))
    return list(dict.fromkeys([top, bot]))


def tree_drop(points, inj, r_per_mm):
    """Worst DC drop (V) from the sources to the loads of one rail laid as its shortest tree: the minimum spanning tree
    of the rail's pads that carry current (`points` {token: (x, y)}, `inj` {token: A}, positive into the copper),
    rooted at its largest source; each edge carries the sum of what its subtree injects, at `r_per_mm` ohm per mm.
    The shortest copper the router could lay, so a lower bound of the routed drop, the same for every rail."""
    toks = [t for t in points if abs(inj.get(t, 0.0)) > 0]
    if len(toks) < 2:
        return 0.0
    root = max(toks, key=lambda t: (inj[t], t))
    dist = lambda a, b: math.hypot(points[a][0] - points[b][0], points[a][1] - points[b][1])
    parent, best, done = {}, {t: (dist(root, t), root) for t in toks if t != root}, {root}
    while best:
        t = min(best, key=lambda k: best[k][0])
        parent[t] = best.pop(t)[1]
        done.add(t)
        for k in best:
            d = dist(t, k)
            if d < best[k][0]:
                best[k] = (d, t)
    order = [t for t in toks if t != root]
    depth = {root: 0}
    def dep(t):
        if t not in depth:
            depth[t] = dep(parent[t]) + 1
        return depth[t]
    order.sort(key=dep, reverse=True)
    sub = {t: inj[t] for t in toks}
    for t in order:
        sub[parent[t]] += sub[t]
    drop = {root: 0.0}
    for t in sorted(order, key=dep):
        drop[t] = drop[parent[t]] + abs(sub[t]) * dist(t, parent[t]) * r_per_mm
    return max(drop.values())


def rail_drops(path, board, brief):
    """{net: (drop V, assumed)} of the rails (haslam.route.power_copper.classify, switch nodes excluded) under the
    evaluator's DC plan of the board (haslam.excite.dc.planned_injections: each load estimated from its part,
    "assumed" where it rests on a class prior) laid as the rail's shortest tree (tree_drop) in its net class's track
    width of 1 oz copper; a rail no planned load draws from is left out. -> (drops, why): why says what is missing
    when drops is empty."""
    from haslam import materials as MAT
    from haslam.board.kicad_file import netclass_of
    from haslam.excite import dc as DC
    from haslam.excite.beliefs import board_facts
    from .power_copper import classify, _operating
    power, _g, _sw, _v = classify(brief, board.nets)
    if not power:
        return {}, "the brief names no rail"
    pos, net_of = {}, {}
    for f in board.footprints:
        for p in f.pads:
            if p.net in power:
                tok = f"{f.ref}.{p.number}"
                pos[tok], net_of[tok] = (p.x, p.y), p.net
    src = {}
    try:
        inj = DC.planned_injections(board, board_facts(_operating(path), str(path)), sources=src, per_net=True) or {}
    except Exception as e:      # noqa: BLE001 - no plan: no rail plane, never a failed pass
        return {}, f"no DC plan ({type(e).__name__}: {e})"
    r = board.rules
    drops = {}
    for n in power:
        pts = {t: xy for t, xy in pos.items() if net_of[t] == n}
        nc = r.netclasses.get(netclass_of(r, n)) if r is not None else None
        dflt = r.netclasses.get("Default") if r is not None else None
        w = next((float(c.track_width) for c in (nc, dflt) if c is not None and getattr(c, "track_width", None)),
                 float(getattr(r, "track_min", 0.0) or 0.0) if r is not None else 0.0)
        if w <= 0:
            continue
        d = tree_drop(pts, inj, MAT.RHO_CU_OHM_MM / (MAT.CU_1OZ_MM * w))
        if d > 0:
            drops[n] = (d, any(not ((src.get(t) or {"intent"}) <= {"intent", "part_table"}) for t in pts if inj.get(t)))
    return drops, ("" if drops else "no rail carries a planned load")


def plane_rail(path, board, brief):
    """(net, volts, why) of the rail whose shortest tree under the DC plan spends the most of its loads' supply
    tolerance (rail_drops over supply_headroom); (None, 0, why) without one. plane_choice picks the power plane's
    rail by routing room as well; this is the drop ranking alone."""
    drops, why = rail_drops(path, board, brief)
    if not drops:
        return None, 0.0, why
    heads = {n: supply_headroom(board, brief, n) for n in drops}
    u = {n: drops[n][0] / heads[n][0] if heads[n][0] else 0.0 for n in drops}
    n = max(drops, key=lambda k: (u[k], drops[k][0], k))
    return n, drops[n][0], ("the rail whose shortest tree under the DC plan spends the most of its loads' supply "
                            f"tolerance ({u[n]:.3g} of {heads[n][0] * 1e3:.3g} mV: {heads[n][1]})"
                            + (" (assumed: class priors of the parts)" if drops[n][1] else ""))


def io_standard(volts):
    """(supply min, supply max, noise margin, name) scaled to `volts` from the nearest IO_STANDARDS entry (by ratio)."""
    v = abs(float(volts))
    nom = min(IO_STANDARDS, key=lambda s: abs(math.log(v / s)))
    lo, hi, nm, name = IO_STANDARDS[nom]
    k = v / nom
    return lo * k, hi * k, nm * k, name if abs(k - 1) < 1e-6 else f"{name}, scaled from {nom:g} V to {v:.3g} V"


def _rail_parts(board, rail):
    """The footprints with a pad on `rail` that are not two-pad parts (the loads, not the capacitors)."""
    return [f for f in board.footprints if len(f.pads) > 2 and any(p.net == rail for p in f.pads)]


def supply_headroom(board, brief, rail):
    """(volts, why) the rail may drop before a load on it leaves its supply range: the rail's voltage minus the highest
    supply minimum of its loads, each from its datasheet (haslam.stage.ledger's library, V_supply_V) or else assumed
    from the IO standard of the rail's voltage (IO_STANDARDS). (0, why) for a rail without a known voltage."""
    from haslam.stage import ledger as L
    volts = abs(float(((brief.get("nets") or {}).get(rail) or {}).get("volts") or 0.0))
    if volts <= 0:
        return 0.0, f"no voltage known for {rail}"
    lo_std, _hi, _nm, name = io_standard(volts)
    lib = L.library()
    mins, cited = [], []
    for f in _rail_parts(board, rail):
        d = L.datasheet_for(f"{f.value} {getattr(f, 'lib_id', '') or ''}", f.value, lib) if lib else None
        v = L.ds_value(d, "V_supply_V") if d else None
        if v and v[1] < volts <= v[2] * 1.001:
            mins.append(v[1])
            cited.append(f"{f.ref} {v[1]:g} V ({v[3]})")
    if mins:
        lo = max(mins)
        return max(volts - lo, 0.0), f"{rail} {volts:g} V, highest load minimum {lo:g} V: " + "; ".join(cited[:3])
    return volts - lo_std, f"{rail} {volts:g} V, assumed: load supply minimum {lo_std:.3g} V of {name}"


def _net_class(board, net):
    """(track width, clearance) mm of `net`'s net class, else the Default class's, else the board minimums."""
    from haslam.board.kicad_file import netclass_of
    r = board.rules
    if r is None:
        return 0.2, 0.2
    cs = [r.netclasses.get(netclass_of(r, net)), r.netclasses.get("Default")]
    w = next((float(c.track_width) for c in cs if c is not None and getattr(c, "track_width", None)),
             float(getattr(r, "track_min", 0.0) or 0.2))
    s = next((float(c.clearance) for c in cs if c is not None and getattr(c, "clearance", None)),
             float(getattr(r, "clearance", 0.0) or 0.2))
    return w, s


def _mst(pts):
    """[(i, j)] edges of the Euclidean minimum spanning tree of `pts` (Prim)."""
    if len(pts) < 2:
        return []
    left = set(range(1, len(pts)))
    best = {i: (math.dist(pts[0], pts[i]), 0) for i in left}
    out = []
    while left:
        i = min(left, key=lambda k: best[k][0])
        out.append((best[i][1], i))
        left.discard(i)
        for j in left:
            d = math.dist(pts[i], pts[j])
            if d < best[j][0]:
                best[j] = (d, i)
    return out


def layer_changes(board, skip):
    """{net: 1.0} for the nets that must change outer layers: SMD pads on both outer layers. Other nets may change
    too (where they cross), but the share that do is a fact of the routed board, which does not exist yet when the
    planes are chosen, so they are not counted (the bounded case). `skip`: the plane nets (their pads reach the plane
    by vias)."""
    cu = copper_order(board)
    sides = {}
    for f in board.footprints:
        for p in f.pads:
            if p.net and p.net not in skip and not p.drill:
                sides.setdefault(p.net, set()).update(l for l in p.layers or [] if l in (cu[0], cu[-1]))
    return {n: 1.0 for n, s in sides.items() if len(s) >= 2}


def _pad_shape(p):
    o = getattr(p, "outline", None)
    if o is not None and not o.is_empty:
        return o
    w, h = p.size
    return box(p.x - w / 2, p.y - h / 2, p.x + w / 2, p.y + h / 2)


def _octilinear(a, b):
    """Length of the shortest 0/45/90-degree path between two points (the router's track directions)."""
    dx, dy = abs(a[0] - b[0]), abs(a[1] - b[1])
    return max(dx, dy) + (math.sqrt(2.0) - 1.0) * min(dx, dy)


def _run_tracks(free, r, pitch, s):
    """Tracks of pitch `pitch` that pass through each row of `free` (2-D bool, cells of `r` mm along the row): each run
    of free cells of length g (copper on both sides, or the row's end) passes floor((g - s) / pitch) of them (a track
    of width w keeps s from the copper on each side: n tracks need n (w + s) + s). -> per-row sums."""
    import numpy as np
    n, m = free.shape
    if n == 0 or m == 0:
        return np.zeros(n)
    f = np.zeros((n, m + 2), dtype=np.int8)
    f[:, 1:-1] = free
    d = np.diff(f, axis=1)
    rs, cs = np.nonzero(d == 1)
    re_, ce = np.nonzero(d == -1)
    tracks = np.maximum(0, np.floor(((ce - cs) * r - s) / pitch + 1e-9))
    return np.bincount(rs, weights=tracks, minlength=n)


def router_costs(cu, width, height):
    """{layer: (cost of a horizontal track, cost of a vertical track)} per unit length, relative to the cheapest, as
    the router prices them (the Freerouting fork's RouterSettings.applyBoardSpecificOptimizations, for the layer
    order `cu` and a board `width` x `height` mm): the preferred direction alternates over the signal layers (every
    copper layer: the bridge keeps planes as costed signal layers), the first one's along the board's longer side;
    a track costs 1 per mm in its layer's preferred direction and 1 + the board's aspect ratio (that direction's
    width over the other's, to 0.1) against it; with more than two signal layers the outer ones cost 0.2 per signal
    layer more in both directions."""
    n = len(cu)
    if width <= 0 or height <= 0:
        return {l: (1.0, 1.0) for l in cu}
    out, horiz = {}, width < height
    for i, l in enumerate(cu):
        horiz = not horiz
        add = 0.2 * n if n > 2 and i in (0, n - 1) else 0.0
        against = 1.0 + 0.1 * round(10 * (width / height if horiz else height / width))
        out[l] = ((1.0 if horiz else against) + add, (against if horiz else 1.0) + add)
    return out


def routing_room(board, plane_nets=(), plane_layers=(), maps=False):
    """Pre-route congestion: the connections a board's routing layers cannot carry when `plane_layers` are planes of
    `plane_nets`, as a global router counts them (each crossing between two regions takes one track of a cut's
    capacity). -> dict(open: expected open connections, bin_mm, connections, overflow: tracks over capacity).
    - Regions: square bins of the board's median connection length B (the octilinear length of its nets' minimum
      spanning tree edges; a connection then spans about one boundary).
    - Capacity of the boundary between two bins, per routing layer: a track from one to the other crosses every line
      between the two bins' centres, so the cut is the line of fewest tracks in that band, each line passing
      floor((g - s) / (w + s)) tracks through each free stretch g (_run_tracks; w, s the Default class's), counted
      at the router's price of a track in that direction on that layer (router_costs: Freerouting's preferred
      direction per layer and its trace costs), relative to the cheapest track: a layer carries what the router
      routes there before it pays for a detour elsewhere. Copper on
      a line: every pad on its layers (a through-hole pad on all), rule areas that forbid tracks, and, when there are
      planes, the escape via each surface-mount pad of a plane net needs next to it on every routing layer (its
      class's via diameter, one clearance off the pad's long side; through vias), as the bridge's plane escapes place
      them.
    - Demand: each minimum spanning tree edge of every net but the plane nets (their pads reach the plane by vias)
      crosses each boundary between its pads' bins once in x and once in y, spread evenly over the rows (columns) of
      its box (RUDY, Spindler and Johannes 2007).
    - Expected open: per connection, the largest share of demand over capacity among the boundaries it crosses (the
      least-loaded row or column it could use, at its most loaded step), summed."""
    import numpy as np
    from shapely import contains_xy
    cu = copper_order(board)
    plane_nets, plane_layers = set(plane_nets or ()), set(plane_layers or ())
    sig = [l for l in cu if l not in plane_layers]
    outline = [g for g in (board.outline or []) if g is not None and not g.is_empty]
    pads = [p for f in board.footprints for p in f.pads]
    if not outline or not sig or not pads:
        return dict(open=0.0, bin_mm=0.0, connections=0, overflow=0.0)
    shape = unary_union(outline)
    w0, s0 = _net_class(board, "")
    pitch = w0 + s0
    r = min(w0, s0) / 2.0                      # raster: half the finest feature the rules allow
    x0, y0, x1, y1 = shape.bounds
    nx, ny = int(math.ceil((x1 - x0) / r)), int(math.ceil((y1 - y0) / r))
    xs, ys = x0 + (np.arange(nx) + 0.5) * r, y0 + (np.arange(ny) + 0.5) * r
    outside = np.ones((ny, nx), bool)
    for j in range(ny):
        outside[j] = ~contains_xy(shape, xs, np.full(nx, ys[j]))
    blk = {l: outside.copy() for l in sig}

    def stamp(geom, layers):
        a, b, c, d = geom.bounds
        i0, i1 = max(0, int((a - x0) // r)), min(nx - 1, int((c - x0) // r))
        j0, j1 = max(0, int((b - y0) // r)), min(ny - 1, int((d - y0) // r))
        if i1 < i0 or j1 < j0:
            return
        X, Y = np.meshgrid(xs[i0:i1 + 1], ys[j0:j1 + 1])
        sub = contains_xy(geom, X, Y)
        for l in layers:
            if l in blk:
                blk[l][j0:j1 + 1, i0:i1 + 1] |= sub
    for p in pads:
        stamp(_pad_shape(p), cu if p.drill else [l for l in (p.layers or []) if l in cu])
    for k in getattr(board, "keepouts", None) or []:
        if getattr(k, "tracks", False) and k.outline is not None and not k.outline.is_empty:
            stamp(k.outline, [l for l in (k.layers or []) if l in cu])
    if plane_layers:
        for p in pads:
            if p.net in plane_nets and not p.drill:
                D = _via_dia(board, p.net) or 0.0
                if D <= 0:
                    continue
                _w, s = _net_class(board, p.net)
                w_, h_ = p.size
                off = max(w_, h_) / 2.0 + s + D / 2.0
                dx, dy = (off, 0.0) if w_ >= h_ else (0.0, off)
                stamp(Point(p.x + dx, p.y + dy).buffer(D / 2.0, 16), sig)
    pts_of = {}
    for p in pads:
        if p.net and p.net not in plane_nets:
            pts_of.setdefault(p.net, set()).add((p.x, p.y))
    edges = []
    for n, pts in pts_of.items():
        pts = sorted(pts)
        edges += [(pts[i], pts[j]) for i, j in _mst(pts)]
    allpts = {}
    for p in pads:
        if p.net:
            allpts.setdefault(p.net, set()).add((p.x, p.y))
    lens = sorted(_octilinear(pts[i], pts[j]) for ps in allpts.values() for pts in [sorted(ps)] for i, j in _mst(pts))
    if not edges or not lens:
        return dict(open=0.0, bin_mm=0.0, connections=0, overflow=0.0)
    k = max(1, int(round(lens[len(lens) // 2] / r)))
    B = k * r
    bx, by = int(math.ceil(nx / k)), int(math.ceil(ny / k))
    capV, capH = np.zeros((by, max(bx - 1, 0))), np.zeros((max(by - 1, 0), bx))
    price = router_costs(cu, x1 - x0, y1 - y0)
    for l in sig:
        free = np.zeros((by * k, bx * k), bool)
        free[:ny, :nx] = ~blk[l]
        # tracks across each vertical line x (columns), per bin row: column segments of k cells
        colseg = free.reshape(by, k, bx * k).transpose(0, 2, 1).reshape(by * bx * k, k)
        tv = _run_tracks(colseg, r, pitch, s0).reshape(by, bx * k)
        rowseg = free.reshape(by * k, bx, k).reshape(by * k * bx, k)
        th = _run_tracks(rowseg, r, pitch, s0).reshape(by * k, bx)
        for c in range(bx - 1):
            lo, hi = c * k + k // 2, min(nx, (c + 1) * k + k // 2 + 1)
            capV[:, c] += (tv[:, lo:hi].min(axis=1) if hi > lo else 0) / price[l][0]
        for q in range(by - 1):
            lo, hi = q * k + k // 2, min(ny, (q + 1) * k + k // 2 + 1)
            capH[q, :] += (th[lo:hi, :].min(axis=0) if hi > lo else 0) / price[l][1]
    dV, dH = np.zeros_like(capV), np.zeros_like(capH)
    boxes = []
    for a, b in edges:
        ia, ja = min(bx - 1, int((a[0] - x0) // B)), min(by - 1, int((a[1] - y0) // B))
        ib, jb = min(bx - 1, int((b[0] - x0) // B)), min(by - 1, int((b[1] - y0) // B))
        i0, i1, j0, j1 = min(ia, ib), max(ia, ib), min(ja, jb), max(ja, jb)
        if i1 > i0:
            dV[j0:j1 + 1, i0:i1] += 1.0 / (j1 - j0 + 1)
        if j1 > j0:
            dH[j0:j1, i0:i1 + 1] += 1.0 / (i1 - i0 + 1)
        boxes.append((i0, i1, j0, j1))
    oV = np.where(dV > 0, np.maximum(dV - capV, 0.0) / np.maximum(dV, 1e-12), 0.0)
    oH = np.where(dH > 0, np.maximum(dH - capH, 0.0) / np.maximum(dH, 1e-12), 0.0)
    total = 0.0
    for i0, i1, j0, j1 in boxes:
        m = 0.0
        if i1 > i0:
            m = max(m, float(oV[j0:j1 + 1, i0:i1].min(axis=0).max()))
        if j1 > j0:
            m = max(m, float(oH[j0:j1, i0:i1 + 1].min(axis=1).max()))
        total += m
    if maps:
        return dict(open=total, bin_mm=round(B, 3), connections=len(edges), origin=(x0, y0), capV=capV, capH=capH,
                    dV=dV, dH=dH, overflow=float(np.maximum(dV - capV, 0).sum() + np.maximum(dH - capH, 0).sum()))
    return dict(open=total, bin_mm=round(B, 3), connections=len(edges),
                overflow=float(np.maximum(dV - capV, 0).sum() + np.maximum(dH - capH, 0).sum()))


def _io_margin(board, brief, net, edge):
    """(noise margin as a fraction of the signal's swing, why) of `net`'s receivers: the IO standard (io_standard) of
    the lowest margin among its driver's supply rails, else among all the board's rails (assumed)."""
    nets = brief.get("nets") or {}
    rails = {n: abs(float(v.get("volts"))) for n, v in nets.items()
             if v.get("role") == "rail" and v.get("volts") and 0.5 <= abs(float(v.get("volts"))) <= 5.5}
    ref = edge.get("driver_ref")
    mine = sorted({rails[p.net] for f in board.footprints if f.ref == ref for p in f.pads if p.net in rails})
    pool, how = (mine, f"driver {ref}'s rails") if mine else (sorted(set(rails.values())), "assumed: the board's rails")
    if not pool:
        lo, hi, nm, name = io_standard(3.3)
        return nm / 3.3, f"assumed: no logic rail known, {name}"
    v = min(pool, key=lambda x: io_standard(x)[2] / x)
    return io_standard(v)[2] / v, f"{how}, {v:g} V: {io_standard(v)[3]}"


def _reference_changes(board, brief, gnd, rail, pwr_layer, gnd_layer):
    """[{net, u, ...}] of the signal nets that change reference between a ground plane on `gnd_layer` and a power
    plane of `rail` on `pwr_layer`: every net the brief knows an edge of that must change outer layers
    (layer_changes: SMD pads on both) spends the dV/V of its return through the nearest capacitor between the planes
    (haslam.physics.return_path: plane-pair inductance to it plus mounting, over Z0 t_r) of its receivers' noise
    margin (_io_margin: the IO standard of its driver's supply, assumed)."""
    from haslam.physics import return_path as RP
    st = board.stackup
    cu = list(st.copper)
    i, j = sorted((cu.index(gnd_layer), cu.index(pwr_layer)))
    t_pp = sum(st.gaps[k] for k in range(i, j))
    caps = [(f.x, f.y) for f in board.footprints
            if len(f.pads) == 2 and {p.net for p in f.pads if p.net} == {gnd, rail}]
    edges = RP.net_edges(brief)[0]
    sides = {}
    for f in board.footprints:
        for p in f.pads:
            if p.net in edges and not p.drill:
                for l in p.layers or []:
                    if l in (cu[0], cu[-1]):
                        sides.setdefault(p.net, []).append((p.x, p.y))
    bnets = brief.get("nets") or {}
    change = layer_changes(board, {gnd, rail})
    out = []
    for n, pts in sides.items():
        p_n = change.get(n, 0.0)
        dia = _via_dia(board, n)
        if p_n <= 0 or not dia:
            continue
        d = min((math.dist(c, q) for c in caps for q in pts), default=RP.RAY_MM)
        x = RP.dv(RP.plane_pair_l(max(t_pp, 0.02), d, dia / 2) + RP.MOUNT_L, float(edges[n]["t_r_ns"]))
        m, mwhy = _io_margin(board, brief, n, (bnets.get(n) or {}).get("edge") or {})
        out.append(dict(net=n, u=p_n * x / m, dv=round(x, 4), margin=round(m, 4), p_change=round(p_n, 3),
                        cap_mm=round(d, 2), why=mwhy))
    return out


def _fill_hops(board, brief, room, fill_layer, plane_layer, carries="HV"):
    """[{net, u, ...}] of the judged signal nets on the outer layer next to `fill_layer` when that layer routes and is
    filled with the reference after routing (the "gnd-fill" candidate): where a track on the fill layer cuts the fill
    under one of their tracks, the return moves to the plane on `plane_layer` (return_path's "hop"):
    dL = (L'(w, h_far) - L'(w, h_near)) x the cut's width (a fill-layer track and its two clearances).
    How much the fill layer carries: the connections the outer layers cannot (`room`: routing_room with both inner
    layers taken, its boundary overflow), each one bin long, in the directions `carries` ("H": the tracks across
    vertical boundaries, "V", or both: a layer that routes alone carries both, one of two routed inner layers its
    preferred direction, router_costs); a net's expected crossings with it are Buffon's
    2 L_net L_fill / (pi A) for its minimum spanning tree length L_net on that side (all of it for surface-mount
    pads on that side only, half for pads on both sides or through-hole only: assumed). Each crossing's dV/V over
    the net's receivers' noise margin (_io_margin), summed."""
    import numpy as np
    from haslam.physics import return_path as RP
    cu = copper_order(board)
    st = board.stackup
    side = cu[0] if cu.index(fill_layer) < cu.index(plane_layer) else cu[-1]
    i_s, i_f, i_p = cu.index(side), cu.index(fill_layer), cu.index(plane_layer)
    gaps = list(st.gaps) if st is not None and getattr(st, "gaps", None) else None
    if not gaps:
        return []
    h1 = sum(gaps[k] for k in range(min(i_s, i_f), max(i_s, i_f)))
    hf = sum(gaps[k] for k in range(min(i_s, i_p), max(i_s, i_p)))
    over = (float(np.maximum(room["dV"] - room["capV"], 0).sum()) if "H" in carries else 0.0) + \
        (float(np.maximum(room["dH"] - room["capH"], 0).sum()) if "V" in carries else 0.0)
    l_fill = over * room["bin_mm"]
    area = sum(o.area for o in board.outline or [])
    if l_fill <= 0 or area <= 0 or h1 <= 0 or hf <= h1:
        return []
    w_in, s_in = _net_class(board, "")
    edges = RP.net_edges(brief)[0]
    bnets = brief.get("nets") or {}
    pts, sides = {}, {}
    for f in board.footprints:
        for p in f.pads:
            if p.net in edges:
                pts.setdefault(p.net, set()).add((p.x, p.y))
                sides.setdefault(p.net, set()).update(["tht"] if p.drill else [l for l in p.layers or [] if l in (cu[0], cu[-1])])
    out = []
    for n, ps in pts.items():
        sd = sides.get(n) or set()
        if side not in sd and "tht" not in sd:
            continue
        share = 1.0 if sd == {side} else 0.5
        ps = sorted(ps)
        l_net = share * sum(_octilinear(ps[i], ps[j]) for i, j in _mst(ps))
        if l_net <= 0:
            continue
        w, _s = _net_class(board, n)
        dl = (RP.lprime(w, hf) - RP.lprime(w, h1)) * (w_in + 2 * s_in) * 1e-3
        k = 2.0 * l_net * l_fill / (math.pi * area)
        x = k * RP.dv(dl, float(edges[n]["t_r_ns"]))
        m, mwhy = _io_margin(board, brief, n, (bnets.get(n) or {}).get("edge") or {})
        out.append(dict(net=n, u=x / m, crossings=round(k, 2), dv=round(x, 5), margin=round(m, 4), why=mwhy))
    return out


def _plane_physics(board, planes, pbrief):
    """[{id, u}] of the board's physics structures (haslam.physics.place_terms: decap loops, return paths, coupling,
    thermal, ...: the placer's model, its budgets) with `planes` [(layer, net)] as whole-board pours of those nets,
    at the current poses; None when the terms cannot be built."""
    import copy
    from types import SimpleNamespace
    from haslam.physics.place_terms import Terms
    shape = unary_union([g for g in board.outline or [] if g is not None and not g.is_empty])
    b2 = copy.copy(board)
    b2.zones = list(board.zones or []) + [SimpleNamespace(net=n, outline=shape, layers=[l], name=NAME + n)
                                          for l, n in planes]
    try:
        return [dict(id=d["id"], u=float(d["util"])) for d in Terms(b2, pbrief).breakdown({})]
    except Exception:  # noqa: BLE001 - no physics terms: the candidates are ranked without them
        return None


def plane_choice(path, board, brief, gnd, free, mode="choose"):
    """(config, why): what the free inner layers `free` (inner_plane_layers order: the one next to the outer layer
    with the most pads first) become before routing, each candidate scored by what it spends against its own budgets
    and ranked as the joint loop ranks boards: open connections first, then the budgets exceeded, then the budgets
    spent. config: {"planes": [(layer, net)], "name": ...}.
    Candidates: "none" (no inner plane; all layers route), "gnd" (ground planes on all free layers) and, with two
    free layers, "gnd-fill:<layer>" (a ground plane on that layer, either of the two; the other routes and is filled
    with ground after routing, plan) and "gnd-pwr:<rail>" (ground on the first, a power plane of the rail on the
    other) for every rail with a planned load (rail_drops). Every free layer that gets no plane is filled with ground
    after routing (plan). mode "gnd-pwr" restricts the candidates to the gnd-pwr ones (the rail by the same
    objective).
    - open connections: routing_room with the candidate's plane nets and layers, rounded to whole connections (the
      router's preferred direction per layer makes which layer a single plane takes matter);
    - the board's physics with the candidate's pours, a fill layer counted as a whole pour (_plane_physics: the
      placer's structures, each against its own budget): a power plane's decap loops and a fill's returns are priced
      by the same model;
    - rails routed as tracks (every rail but a power plane's): its shortest-tree drop (rail_drops) over its loads'
      supply tolerance (supply_headroom: datasheets, else the IO standard of its voltage, assumed);
    - reference changes (ground and power planes only; with ground planes on both, return_vias gives each change a
      return via within return_path's tolerance): _reference_changes;
    - returns that hop under the fill layer's tracks, the fill's slots ("gnd-fill"): _fill_hops;
    - "none" with two free layers: both route and are filled with ground after routing, priced as a fill (the
      board's physics with both fills, each fill's slots by _fill_hops in its preferred direction); with one, it has
      no reference to price returns against (exceeded and spent infinite);
    - "none" against the best plane configuration: taken when it leaves fewer connections open by more than
      routing_room's uncertainty on that difference (ROOM_SIGMA x sqrt(sum of the two estimates)); within it, when
      its budgets rank first (exceeded, then spent). An estimate's lead within its own error is no evidence either
      way about the routing layers, so the physics decides.
    Ties on all three go to "gnd", then by name.
    A budget's spend u = spend / budget; exceeded counts max(0, u - 1)."""
    drops, dwhy = rail_drops(path, board, brief)
    u_rail, heads = {}, {}
    for n, (d, assumed) in drops.items():
        h, hwhy = supply_headroom(board, brief, n)
        if h > 0:
            u_rail[n] = d / h
            heads[n] = dict(drop_mv=round(d * 1e3, 3), headroom_mv=round(h * 1e3, 2), u=round(d / h, 4),
                            why=hwhy + (" (drop assumed: class priors of the parts)" if assumed else ""))
    cands, fills = {}, {}
    if mode != "gnd-pwr":
        cands["none"] = ([], set())
        cands["gnd"] = ([(l, gnd) for l in free], {gnd})
        if len(free) == 2:
            for a, b in ((0, 1), (1, 0)):
                k = f"gnd-fill:{free[a]}"
                cands[k], fills[k] = ([(free[a], gnd)], {gnd}), (free[b], free[a])
    if len(free) == 2:
        for r in u_rail:
            cands[f"gnd-pwr:{r}"] = ([(free[0], gnd), (free[1], r)], {gnd, r})
    score, detail = {}, {}
    taken = routing_room(board, {gnd}, list(free), maps=True) if fills else None
    pbrief = None
    try:
        from haslam.physics.provisional_brief import provisional_brief
        pbrief = provisional_brief(board)
    except Exception:  # noqa: BLE001 - no physics brief: the candidates are ranked without the physics terms
        pass
    for k, (planes, nets) in cands.items():
        room = taken if k == "gnd" and taken is not None else routing_room(board, nets, [l for l, _n in planes])
        if k == "none" and not (len(free) == 2 and taken is not None):
            ex = sp = math.inf
            info = {}
        elif k == "none":
            # no plane: both inner layers route and are filled with ground after routing (plan); each carries its
            # preferred direction's share (router_costs) and its slots move returns to the other fill (taken as
            # whole: assumed)
            us = list(u_rail.values())
            phys = _plane_physics(board, [(l, gnd) for l in free], pbrief) if pbrief is not None else None
            info = {}
            if phys:
                us += [c["u"] for c in phys]
                info["u_physics"] = round(sum(c["u"] for c in phys), 4)
            x0, y0, x1, y1 = unary_union([g for g in board.outline or [] if g is not None]).bounds
            cost = router_costs(copper_order(board), x1 - x0, y1 - y0)
            hops = []
            for a, b in ((0, 1), (1, 0)):
                ch, cv = cost[free[a]]
                hops += _fill_hops(board, brief, taken, free[a], free[b], "H" if ch <= cv else "V")
            us += [c["u"] for c in hops]
            info.update(hop_nets=len(hops), u_hops=round(sum(c["u"] for c in hops), 4))
            ex, sp = sum(max(0.0, u - 1.0) for u in us), sum(us)
        else:
            us = [u for n, u in u_rail.items() if n not in nets]
            info = {}
            # the board's physics with these pours (a fill layer counted as a whole pour; its slots are the hops)
            pours = planes + ([(fills[k][0], gnd)] if k in fills else [])
            phys = _plane_physics(board, pours, pbrief) if pbrief is not None else None
            if phys:
                us += [c["u"] for c in phys]
                info["u_physics"] = round(sum(c["u"] for c in phys), 4)
            if k in fills:
                fl, pl = fills[k]
                hops = _fill_hops(board, brief, taken, fl, pl)
                us += [c["u"] for c in hops]
                info.update(fill_layer=fl, hop_nets=len(hops), u_hops=round(sum(c["u"] for c in hops), 4),
                            worst=sorted(hops, key=lambda c: -c["u"])[:3])
            if k.startswith("gnd-pwr:"):
                ch = _reference_changes(board, brief, gnd, k.split(":", 1)[1], free[1], free[0])
                us += [c["u"] for c in ch]
                info.update(ref_changes=len(ch), u_ref_changes=round(sum(c["u"] for c in ch), 4),
                            worst=sorted(ch, key=lambda c: -c["u"])[:3])
            ex, sp = sum(max(0.0, u - 1.0) for u in us), sum(us)
        score[k] = (int(round(room["open"])), round(ex, 6), round(sp, 6))
        detail[k] = dict(open=round(room["open"], 2), bin_mm=room["bin_mm"], connections=room["connections"], **info)
    if not score:
        return dict(planes=[], name="none"), dict(why=dwhy or "no candidate")
    planed = [k for k in score if k != "none"]
    pick = min(planed, key=lambda k: (score[k], k != "gnd", k)) if planed else "none"
    lead = sigma = None
    if "none" in score and planed:
        # no plane when it leads the best plane configuration by more than routing_room's uncertainty on a
        # difference of two estimates (ROOM_SIGMA x sqrt of their sum); within it the two leave the same connections
        # open as far as the estimate can tell, and the budgets decide
        o_n, o_p = detail["none"]["open"], detail[pick]["open"]
        lead, sigma = o_p - o_n, ROOM_SIGMA * math.sqrt(o_n + o_p)
        if lead > sigma or (lead >= -sigma and score["none"][1:] < score[pick][1:]):
            pick = "none"
    planes = cands[pick][0]
    return dict(planes=planes, name=pick), dict(choice=pick, rails=heads, rails_why=dwhy,
                                                 score={k: list(v) for k, v in score.items()}, detail=detail,
                                                 none_lead=lead, none_sigma=None if sigma is None else round(sigma, 2))


def _via_dia(board, net):
    from haslam.board.kicad_file import netclass_of
    r = board.rules
    if r is None:
        return None
    cs = [r.netclasses.get(netclass_of(r, net)), r.netclasses.get("Default")]
    return next((float(c.via_diameter) for c in cs if c is not None and getattr(c, "via_diameter", None)), None)


def belov_fp(a_mm, r_mm, er):
    """Wire-medium cut-off frequency (Hz) of a square via lattice of pitch a (mm), barrel radius r (mm), in a
    dielectric of relative permittivity er: k_p^2 a^2 = 2 pi / (ln(a / 2 pi r) + 0.5275), f_p = k_p c / (2 pi sqrt er)."""
    x = math.log(a_mm / (2 * math.pi * r_mm)) + BELOV_K
    if x <= 0:
        return math.inf
    kp = math.sqrt(2 * math.pi / x) / (a_mm * 1e-3)
    return kp * C0 / (2 * math.pi * math.sqrt(er))


def lattice_pitch(f_hz, r_mm, er, a_max=1e4):
    """The largest lattice pitch (mm) whose wire-medium cut-off is at least f_hz (belov_fp decreases with the pitch)."""
    if not f_hz or f_hz <= 0:
        return None
    lo, hi = 2.0 * math.pi * r_mm * math.exp(-BELOV_K) * 1.0001, a_max
    if belov_fp(hi, r_mm, er) >= f_hz:
        return hi
    for _ in range(80):
        mid = math.sqrt(lo * hi)
        if belov_fp(mid, r_mm, er) >= f_hz:
            lo = mid
        else:
            hi = mid
    return lo


def knee(brief, board=None):
    """(f_knee Hz, basis) of the board's fastest known edge: 0.5 / t_r (si-fundamentals rule 3), the edge from
    return_path.net_edges (intent, driver family, interface; `assumed` when a family default). (None, why) without one."""
    from haslam.physics import return_path as RP
    edges = RP.net_edges(brief)[0] if brief else {}
    best = None
    for net, e in edges.items():
        t = (e or {}).get("t_r_ns")
        if t and t > 0 and (best is None or t < best[1]):
            best = (net, float(t), e)
    if best is None:
        return None, dict(why="no net with a known edge rate (stated, driver family or interface)")
    net, t, e = best
    return 0.5 / (t * 1e-9), dict(net=net, t_r_ns=t, source=e.get("source") or e.get("family") or e.get("interface"),
                                  assumed=bool(e.get("assumed", True)))


def board_er(board):
    """(er, assumed) of the board's dielectric: the stackup's highest stated er, else FR-4's (assumed)."""
    from haslam.circuit.edges import ER_DEFAULT
    st = getattr(board, "stackup", None)
    ers = [e for e in (getattr(st, "er", None) or []) if e]
    if ers and getattr(st, "source", "default") == "file":
        return max(ers), False
    return ER_DEFAULT, True


def zone_params(board, net, layer, hand=False):
    """The pour's settings from the board's rules (see the module docstring), with where each came from."""
    from haslam.board.kicad_file import netclass_of
    r = board.rules
    nc = r.netclasses.get(netclass_of(r, net)) if r is not None else None
    dflt = r.netclasses.get("Default") if r is not None else None

    def cls(attr):
        for c in (nc, dflt):
            v = getattr(c, attr, None) if c is not None else None
            if v:
                return float(v)
        return None
    clr = max(cls("clearance") or 0.0, float(getattr(r, "clearance", 0.0) or 0.0))
    mask = []
    for fp in board.footprints:
        for p in fp.pads:
            if p.net != net and layer in (p.layers or []):
                m = p.mask_margin if p.mask_margin is not None else float(getattr(r, "mask_margin", 0.0) or 0.0)
                mask.append(m)
    clr = max(clr, max(mask, default=0.0))
    width = cls("track_width")
    tmin = float(getattr(r, "track_min", 0.0) or 0.0) or width or clr
    return dict(clearance=round(clr, 4), min_thickness=round(tmin, 4), thermal_gap=round(clr, 4),
                spoke_width=round(max(width or tmin, tmin), 4),
                connect="thermal" if hand else "thru_hole_only")


def _forbids_pour(k, layer):
    from .power_copper import _area_on
    return bool(getattr(k, "copperpour", False)) and _area_on(k, layer)


def pour_regions(board, layer, net, clearance):
    """[Polygon] a reference pour of `net` on `layer` covers: each board outline piece shrunk by the edge clearance
    (KiCad's fill keeps that clearance itself; the shrink keeps the outline inside the board for every scorer),
    less the rule areas that forbid pours there and, grown by the clearance, the zones of other nets on the layer
    at priority 0 (the pour sits below every zone; a tie with another net is not allowed)."""
    r = board.rules
    edge = max(float(getattr(r, "edge_clearance", 0.0) or 0.0) if r is not None else 0.0, 0.01)
    pieces = [p for p in (board.outline or []) if p is not None and not p.is_empty and p.area > 0]
    if not pieces:
        return []
    region = unary_union([p.buffer(-edge) for p in pieces])
    cut = [k.outline for k in board.keepouts or [] if k.outline is not None and _forbids_pour(k, layer)]
    cut += [z.outline.buffer(clearance) for z in board.zones or []
            if getattr(z, "outline", None) is not None and z.net and z.net != net and layer in (z.layers or [])
            and int(z.priority or 0) <= 0]
    if cut:
        region = region.difference(unary_union(cut))
    region = region.simplify(0.002)
    out = [g for g in getattr(region, "geoms", [region]) if g.geom_type == "Polygon" and g.area > 1.0]
    return sorted(out, key=lambda g: -g.area)


def zone_chunks(net, layer, polys, params, island_removal=None):
    """[(uuid, zone s-expression)] of the reference pour pieces."""
    out = []
    for g in polys:
        uid = W.new_uuid()
        s = W.zone_sexpr(net, layer, [list(g.exterior.coords)[:-1]] + [list(h.coords)[:-1] for h in g.interiors],
                         NAME + net, uid=uid, clearance=params["clearance"], min_thickness=params["min_thickness"],
                         priority=0, connect=params["connect"], thermal_gap=params["thermal_gap"],
                         spoke_width=params["spoke_width"])
        if island_removal is not None:
            s = s.replace("\t\t\t(thermal_bridge_width", f"\t\t\t(island_removal_mode {int(island_removal)})\n"
                          "\t\t\t(thermal_bridge_width", 1)
        out.append((uid, s))
    return out


def _hand(board_path):
    from .power_copper import _operating, process_of
    try:
        op = _operating(Path(board_path), None)
    except Exception:  # noqa: BLE001 - unreadable facts: the default process
        op = None
    return process_of(((op or {}).get("requirements") or {}).get("assembly")) == "hand"


def _brief(board):
    from haslam.circuit.brief import build
    return build(board)


# ----------------------------------------------------------------------------- before routing
def strip_own(input_path, workdir):
    """A work copy of `input_path` without the reference zones (named haslam-ref:...) an earlier pass drew on it (a
    plane before routing, the fill after it), so a later routing of the same board chooses from the same candidates
    as the first: `workdir`/unplanned.kicad_pcb, else None when the board has none."""
    text = Path(input_path).read_text(encoding="utf-8")
    if f'(name "{NAME}' not in text:
        return None
    cut = [(a, b) for _h, a, b in W._blocks(text, ("zone",)) if f'(name "{NAME}' in text[a:b]]
    for a, b in reversed(cut):
        e = b + 1 if text[b:b + 1] == "\n" else b
        text = text[:a] + text[e:]
    out = W.stage(input_path, Path(workdir), "unplanned")
    out.write_text(text, encoding="utf-8")
    return out


def pre_route(input_path, workdir, opts=None, log=print, board=None, brief=None):
    """Inner reference planes on a work copy of `input_path` (see the module docstring, rule 2). Returns
    {board: path or None, net, layers, skipped, params}; board None when nothing was added."""
    from haslam.board.kicad_file import load
    o = _settings.merge("ref_planes", DEFAULTS, opts)
    rep = dict(board=None, layers=[], skipped={})
    board = board or load(input_path)
    cu = copper_order(board)
    if len(cu) < 4 or o.get("inner") in (None, "off", False):
        rep["skipped"]["all"] = "no inner layers" if len(cu) < 4 else "inner planes off"
        return rep
    bare = strip_own(input_path, workdir)
    if bare is not None:
        # an earlier pass's planes and fills (the joint loop routes its kept board again): the choice starts from
        # the board without them, and the routing gets this copy, with the chosen planes or without any
        rep["board"] = rep["stripped"] = str(bare)
        input_path, board = bare, load(bare)
    brief = brief or _brief(board)
    net, why = reference_net(brief, board.nets)
    rep.update(net=net, why=why)
    if net is None:
        return rep
    pads = {}
    for fp in board.footprints:
        for p in fp.pads:
            for l in p.layers or []:
                pads[l] = pads.get(l, 0) + 1
    zoned = {l for z in board.zones or [] if z.net for l in (z.layers or [])}
    chunks = []
    mode = str(o.get("inner"))
    free = [l for l in inner_plane_layers(cu, mode, pads) if l not in zoned]
    for layer in inner_plane_layers(cu, mode, pads):
        if layer in zoned:
            rep["skipped"][layer] = "the layer already has copper zones"
    want = [(l, net) for l in free]
    if mode in ("gnd-pwr", "choose") and free:
        cfg, rep["choice"] = plane_choice(input_path, board, brief, net, free, mode)
        want = cfg["planes"] if (cfg["planes"] or mode == "choose") else want[:1]
        if mode == "choose" and not want:
            log(f"[ref-planes] no inner planes: {rep['choice'].get('score')}")
    for layer, n in want:
        prm = zone_params(board, n, layer, hand=False)
        polys = pour_regions(board, layer, n, prm["clearance"])
        if not polys:
            rep["skipped"][layer] = "no outline to pour"
            continue
        chunks += [s for _u, s in zone_chunks(n, layer, polys, prm)]
        rep["layers"].append(layer)
        rep.setdefault("nets", {})[layer] = n
        if n == net:
            rep["params"] = prm
    if not chunks:
        return rep
    staged = W.stage(input_path, Path(workdir), "board")
    text = staged.read_text(encoding="utf-8")
    W.require_kicad10(text, staged)
    staged.write_text(W._insert(text, chunks), encoding="utf-8")
    rep["board"] = str(staged)
    _w, rrep = relieve_reference(staged, log)
    rep.update(rrep)
    log(f"[ref-planes] planes before routing: {', '.join(f'{rep['nets'][l]} on {l}' for l in rep['layers'])} ({why}"
        + (f"; {rep['choice']['choice']}: {rep['choice']['score']}" if rep.get("choice") else "")
        + ")")
    return rep


# ----------------------------------------------------------------------------- after routing
def _fill_pieces(fills, net):
    """{layer: [Polygon]} of `net`'s fills (critical_recheck.fills_of)."""
    out = {}
    for l, gs in (fills.get(net) or {}).items():
        for g in gs:
            out.setdefault(l, []).extend(x for x in getattr(g, "geoms", [g]) if x.geom_type == "Polygon")
    return out


def _owned(pieces, sp, net):
    """{(layer, i): bool}: whether copper of `net` (a pad, a track, a via: critical_space.Space items) touches each fill
    piece on its layer. KiCad keeps those; the rest are islands."""
    out = {}
    for l, gs in pieces.items():
        mine = [it.geom.buffer(it.r) if it.r else it.geom for it in sp.items.get(l) or []
                if it.net == net and it.kind in ("pad", "track", "via")]
        items = unary_union(mine) if mine else None
        for i, g in enumerate(gs):
            out[(l, i)] = items is not None and g.intersects(items)
    return out


POWER_POUR = "haslam-pc:"     # name prefix of the finish part "power"'s rail pours (haslam.route.power_copper)


def fill_layers(board, opts=None):
    """The layers the reference fills after routing: both outer layers of a two-layer board (outer); on four or more
    layers, each inner layer next to an outer one that got no plane before routing (plane_choice "none" or
    "gnd-fill"; inner not off): the reference fills the room the routing left, the outer layer's nearest reference
    where it is. A layer with a plane of any net (a pre-route plane, a designer's zone) keeps it; a rail pour of the
    power part (POWER_POUR) is no plane: the fill goes below it, as on the outer layers."""
    o = _settings.merge("ref_planes", DEFAULTS, opts)
    cu = copper_order(board)
    if len(cu) == 2:
        return list(cu) if o.get("outer") else []
    if len(cu) < 4 or o.get("inner") in (None, "off", False):
        return []
    planes = {l for z in board.zones or [] if z.net and not str(getattr(z, "name", "") or "").startswith(POWER_POUR)
              for l in (z.layers or [])}
    return [l for l in dict.fromkeys([cu[1], cu[-2]]) if l not in planes]


def plan(board_path, opts=None, log=print, deadline=None):
    """The finish part's plan on a routed board: (zones [(uuid, sexpr, layer)], vias [(net, x, y, D, d, uuid, False)],
    report)."""
    from haslam.board import pcbnew_io
    from haslam.board.kicad_file import load
    from .arcs import fix_space_arcs
    from .bridge import severities
    from .critical_recheck import fills_of
    from .critical_space import Space
    from . import pour_stitch as PS
    o = _settings.merge("ref_planes", DEFAULTS, opts)
    path = Path(board_path).resolve()
    board = load(path)
    brief = _brief(board)
    net, why = reference_net(brief, board.nets)
    rep = dict(net=net, why=why, zones=[], vias=dict(islands=0, lattice=0), lattice=None)
    if net is None:
        return [], [], rep
    cu = copper_order(board)
    hand = _hand(path)
    zones = []
    planned = []        # (layer, polys, params) of the pours, for relieve_starved
    fill = fill_layers(board, o)
    if fill:
        have = {l for z in board.zones or [] if z.net == net for l in (z.layers or [])}
        for layer in fill:
            if layer in have:
                rep["zones"].append(dict(layer=layer, skipped="the net already has a zone there"))
                continue
            prm = zone_params(board, net, layer, hand=hand)
            polys = pour_regions(board, layer, net, prm["clearance"])
            planned.append((layer, polys, prm))
            for uid, s in zone_chunks(net, layer, polys, prm):
                zones.append((uid, s, layer))
            rep["zones"].append(dict(layer=layer, pieces=len(polys), **prm))
    # reliefs first: the stitching below is planned on the fills of the pours as they will be written (a pour cut
    # after the vias are placed strands the vias that joined the pieces it removes)
    holes = []
    zones, _none, rep = relieve_starved(path, board, net, planned, zones, [], rep, log, deadline, holes)
    if not o.get("stitch_fills"):
        return zones, [], rep

    def stitch(zones):
        rep["vias"] = dict(islands=0, lattice=0)
        # the fills as KiCad makes them with every planned pour and island kept (island_removal_mode 1), to see the islands
        with tempfile.TemporaryDirectory(prefix="haslam-ref-") as d:
            probe = W.stage(path, Path(d), "board")
            if zones:
                text = probe.read_text(encoding="utf-8")
                probe.write_text(W._insert(text, [s.replace("\t\t\t(thermal_bridge_width", "\t\t\t(island_removal_mode 1)\n"
                                                           "\t\t\t(thermal_bridge_width", 1) for _u, s, _l in zones]),
                                 encoding="utf-8")
            fills = fills_of(probe)
            info = pcbnew_io.export_dsn(probe, Path(d) / "board.dsn")
            pboard = load(probe)
        pieces = _fill_pieces(fills, net)
        if sum(1 for gs in pieces.values() if gs) < 2:
            rep["stitch"] = "the reference has fill on fewer than two layers"
            return []
        sp = Space(pboard, info, sev=severities(path), opts=dict(no_corridors=False))
        fix_space_arcs(sp, pboard.tracks)
        D, dr = sp.via_size(net)
        rv = D / 2.0
        other = unary_union([g for n, by in fills.items() if n != net for gs in by.values() for g in gs])
        owned = _owned(pieces, sp, net)
        keep = {l: unary_union([g for i, g in enumerate(gs) if owned.get((l, i))]) for l, gs in pieces.items()}
        vias = []

        def place(region, want, tag):
            if region is None or region.is_empty:
                return []
            region = region.buffer(-rv)
            if not other.is_empty:
                region = region.difference(other.buffer(rv + sp.max_need))
            if region.is_empty:
                return []
            got = PS.spread(region, sp, net, want=want, pitch=2 * D, owner=("ref-stitch", tag))
            for x, y in got:
                vias.append((net, x, y, D, dr, W.new_uuid(), False))
            return got

        # (a) islands: a piece no copper of the net touches, joined to kept fill on another layer
        for l, gs in pieces.items():
            for i, g in enumerate(gs):
                if owned.get((l, i)) or g.area < math.pi * rv * rv * 4:
                    continue
                over = unary_union([g.intersection(k) for m, k in keep.items() if m != l and not k.is_empty])
                if place(over, 1, f"island:{l}:{i}"):
                    rep["vias"]["islands"] += 1
                    keep[l] = keep[l].union(g)
        # (b) the cavity lattice at the knee frequency of the fastest known edge
        f, basis = knee(brief, pboard)
        er, er_assumed = board_er(pboard)
        rep["lattice"] = dict(basis, er=er, er_assumed=er_assumed)
        if f:
            a = lattice_pitch(f, dr / 2.0, er)
            rep["lattice"].update(f_knee_GHz=round(f / 1e9, 3), pitch_mm=round(a, 2))
            both = unary_union([keep[l].intersection(keep[m]) for i, l in enumerate(cu) for m in cu[i + 1:]
                                if l in keep and m in keep])
            if not both.is_empty:
                have = [Point(v.x, v.y) for v in pboard.vias if v.net == net]
                have += [Point(p.x, p.y) for fp in pboard.footprints for p in fp.pads if p.net == net and p.drill]
                have += [Point(x, y) for _n, x, y, *_r in vias]
                x0, y0, x1, y1 = both.bounds
                nx, ny = max(1, math.ceil((x1 - x0) / a)), max(1, math.ceil((y1 - y0) / a))
                for ix in range(nx):
                    for iy in range(ny):
                        cell = box(x0 + ix * a, y0 + iy * a, x0 + (ix + 1) * a, y0 + (iy + 1) * a)
                        if any(cell.contains(p) for p in have):
                            continue
                        if place(both.intersection(cell), 1, f"lattice:{ix}:{iy}"):
                            rep["vias"]["lattice"] += 1
        log(f"[ref-planes] {net}: {len(zones)} pour pieces, {rep['vias']['islands']} island vias, "
            f"{rep['vias']['lattice']} lattice vias"
            + (f" (pitch {rep['lattice'].get('pitch_mm')} mm for {rep['lattice'].get('f_knee_GHz')} GHz)"
               if rep["lattice"].get("pitch_mm") else ""))
        return vias

    # a via can change which fill pieces KiCad keeps, and so which pads' spokes reach an island: DRC with the vias,
    # and where it finds a pad starved again, the cut grows and the stitching is planned anew (each round clears at
    # least one more pad of the finite set)
    while True:
        vias = stitch(zones)
        if not vias:
            return zones, vias, rep
        n0 = len(holes)
        zones, vias, rep = relieve_starved(path, board, net, planned, zones, vias, rep, log, deadline, holes)
        if len(holes) == n0:
            return zones, vias, rep


def relieve_starved(path, board, net, planned, zones, vias, rep, log=print, deadline=None, holes=None):
    """(zones, vias, rep) with the pours cleared around every pad of `net` whose thermal relief KiCad's DRC finds
    starved on the board with the pours written (fewer spokes than it needs: routing crowds the pad, or its spokes
    reach only a piece the fill removes); before the stitching is planned on the fills. Such a pad is already joined to
    its net by its routing; a relief it cannot have would fail the board, and a solid joint would sink the heat a
    through-hole joint's soldering needs (R25), so the pour keeps its thermal gap around the whole pad instead. A cut
    changes the fill near it, so DRC runs again on the cut pours until no pad is starved (each pass clears at least
    one more pad of the finite set, so it ends). A further pass starts only while `deadline` (clock_now seconds) holds
    the time the last pass took; past it the remaining starved pads are left to the finish gate."""
    if not planned:
        return zones, vias, rep
    from . import drc
    pads = [p for fp in board.footprints for p in fp.pads if p.net == net]
    holes = [] if holes is None else holes        # (x, y, r) already cut; extended in place
    passes, last_s = 0, 0.0
    while True:
        if passes and deadline is not None and clock_now() + last_s > deadline:
            rep["relief_stopped"] = f"deadline: {deadline - clock_now():.0f} s left, a pass takes {last_s:.0f} s"
            log(f"[ref-planes] {net}: relief passes stopped ({rep['relief_stopped']})")
            break
        passes += 1
        t_pass = clock_now()
        with tempfile.TemporaryDirectory(prefix="haslam-ref-drc-") as d:
            cand = W.stage(path, Path(d), "board")
            text = cand.read_text(encoding="utf-8")
            cand.write_text(W._insert(text, [s for _u, s, _l in zones] +
                                      [W.via_sexpr(*v[:5], uid=v[5], locked=False) for v in vias]), encoding="utf-8")
            report = drc.run(cand, Path(d) / "drc.json", timeout=1800)
        last_s = clock_now() - t_pass
        pts = [i.get("pos") for v in drc.errors(report) if v.get("type") == "starved_thermal"
               for i in v.get("items") or [] if i.get("pos") and not (i.get("description") or "").startswith("Zone")]
        new = []
        for q in pts:
            near = min(pads, key=lambda p: math.hypot(p.x - q["x"], p.y - q["y"]), default=None)
            if near is not None and math.hypot(near.x - q["x"], near.y - q["y"]) < 0.05:
                h = (near.x, near.y, math.hypot(*near.size) / 2.0)
                if h not in holes and h not in new:
                    new.append(h)
        if not new:
            break
        holes += new
        zones = []
        for layer, polys, prm in planned:
            cut = unary_union([Point(x, y).buffer(r + prm["thermal_gap"], 32) for x, y, r in holes])
            kept = [g for p in polys for g in getattr(p.difference(cut), "geoms", [p.difference(cut)])
                    if g.geom_type == "Polygon" and g.area > 1.0]
            zones += [(uid, s, layer) for uid, s in zone_chunks(net, layer, kept, prm)]
    if holes:
        rep["starved_relieved"] = len(holes)
        rep["relief_drc_passes"] = rep.get("relief_drc_passes", 0) + passes
        log(f"[ref-planes] {net}: pours cleared around {len(holes)} pads whose thermal relief would starve "
            f"({passes} DRC passes)")
    return zones, vias, rep


def relieve_reference(path, log=print, deadline=None):
    """The planes pre_route pours (zones named haslam-ref:<net>) relieved on the board at `path` before routing,
    rewritten in place: where the pads around a through-hole pad of the plane's net leave room for fewer spokes than
    its relief needs (KiCad's starved_thermal; a connector's pin field, sfunderbots baseplate J11/J14), the pour keeps
    its thermal gap around the whole pad instead, as relieve_starved does for the outer pours (a relief it cannot have
    would fail the board, a solid joint would sink the heat its soldering needs, R25). Done before routing, so the
    router sees the pad off the plane and joins it with a track. DRC runs again until no pad of a plane's net is
    starved, a further pass only while `deadline` holds the last pass's time. Each zone keeps its uuid (a piece a cut
    splits off gets a new one). -> ({uuid: layer} of the zones written, report)."""
    from haslam.board.kicad_file import load
    from . import drc
    path = Path(path)
    board = load(path)
    refs = {z.uuid: z for z in board.zones or [] if (z.name or "").startswith(NAME) and z.net and z.uuid
            and len(z.layers or []) == 1 and z.outline is not None and not z.outline.is_empty}
    rep = {}
    if not refs:
        return {}, rep
    nets = {z.net for z in refs.values()}
    pads = [p for fp in board.footprints for p in fp.pads if p.net in nets]
    prm = {u: zone_params(board, z.net, z.layers[0], hand=False) for u, z in refs.items()}
    text0 = path.read_text(encoding="utf-8")
    holes, written = [], {}          # (net, x, y, r) cut so far
    passes, last_s = 0, 0.0
    while True:
        if passes and deadline is not None and clock_now() + last_s > deadline:
            rep["relief_stopped"] = f"deadline: {deadline - clock_now():.0f} s left, a pass takes {last_s:.0f} s"
            log(f"[ref-planes] planes: relief passes stopped ({rep['relief_stopped']})")
            break
        passes += 1
        t_pass = clock_now()
        with tempfile.TemporaryDirectory(prefix="haslam-ref-drc-") as d:
            report = drc.run(W.stage(path, Path(d), "board"), Path(d) / "drc.json", timeout=1800)
        last_s = clock_now() - t_pass
        new = []
        for v in drc.errors(report):
            items = v.get("items") or []
            if v.get("type") != "starved_thermal" or not any(
                    (i.get("description") or "").startswith(f"Zone '{NAME}") for i in items):
                continue
            for i in items:
                q = i.get("pos")
                if not q or (i.get("description") or "").startswith("Zone"):
                    continue
                near = min(pads, key=lambda p: math.hypot(p.x - q["x"], p.y - q["y"]), default=None)
                if near is not None and math.hypot(near.x - q["x"], near.y - q["y"]) < 0.05:
                    h = (near.net, near.x, near.y, math.hypot(*near.size) / 2.0)
                    if h not in holes and h not in new:
                        new.append(h)
        if not new:
            break
        holes += new
        out, pos, written = [], 0, {}
        for _h, a, b in W._blocks(text0, ("zone",)):
            uid = W._uuid_of(text0[a:b])
            z = refs.get(uid)
            if z is None:
                continue
            pr, layer = prm[uid], z.layers[0]
            cut = unary_union([Point(x, y).buffer(r + pr["thermal_gap"], 32) for n, x, y, r in holes if n == z.net])
            g = z.outline.difference(cut) if not cut.is_empty else z.outline
            parts = sorted((x for x in getattr(g, "geoms", [g]) if x.geom_type == "Polygon" and x.area > 1.0),
                           key=lambda x: -x.area)
            chunk = []
            for k, piece in enumerate(parts):
                u = uid if k == 0 else W.new_uuid()
                rings = [list(piece.exterior.coords)[:-1]] + [list(r.coords)[:-1] for r in piece.interiors]
                chunk.append(W.zone_sexpr(z.net, layer, rings, z.name, uid=u, clearance=pr["clearance"],
                                          min_thickness=pr["min_thickness"], priority=z.priority,
                                          connect=pr["connect"], thermal_gap=pr["thermal_gap"],
                                          spoke_width=pr["spoke_width"]))
                written[u] = layer
            out += [text0[pos:a], "".join(chunk)]
            pos = W._eat_newline(text0, b)
        out.append(text0[pos:])
        path.write_text("".join(out), encoding="utf-8")
    if holes:
        rep.update(starved_relieved=len(holes), relief_drc_passes=passes)
        log(f"[ref-planes] planes cleared around {len(holes)} through-hole pads whose relief would starve "
            f"({passes} DRC passes)")
    return written, rep


def run(input_path, output_path, opts=None, workdir=None, timeout=1800, log=print, gate=True):
    """Plan and write the outer pours and stitching. gate=False (haslam.route.finish): no DRC; rep["_entries"] holds one
    journal entry per pour piece and per via. gate=True: KiCad DRC before and after, kept only when no type gets worse."""
    from . import journal as J
    t0 = clock_now()
    inp = Path(input_path).resolve()
    wd = Path(workdir or tempfile.mkdtemp(prefix="haslam-ref-"))
    wd.mkdir(parents=True, exist_ok=True)
    staged = W.stage(inp, wd / "in", "board")
    zones, vias, rep = plan(staged, opts, log, deadline=clock_now() + timeout if timeout else None)
    rep.update(board=str(inp), planned=len(zones) + len(vias))
    cand = wd / "out" / "board.kicad_pcb"
    cand.parent.mkdir(parents=True, exist_ok=True)
    text = staged.read_text(encoding="utf-8")
    new = text
    if zones or vias:
        W.require_kicad10(text, staged)
        new = W._insert(text, [s for _u, s, _l in zones] +
                        [W.via_sexpr(*v[:5], uid=v[5], locked=False) for v in vias])
    cand.write_text(new, encoding="utf-8")
    out = Path(output_path)
    if not gate:
        J.write(new, out, inp)
        keys = {u: f"pour:{l}:{u[:8]}" for u, _s, l in zones}
        keys.update({v[5]: f"via:{v[5][:8]}" for v in vias})
        rep.update(kept=len(zones) + len(vias), gate=False, total_s=round(clock_now() - t0, 2),
                   _entries=J.diff_entries("planes", text, new, keys))
        return rep
    from . import drc
    worse = False
    if zones or vias:
        for ext in (".kicad_pro", ".kicad_dru"):
            if staged.with_suffix(ext).exists():
                shutil.copy2(staged.with_suffix(ext), cand.with_suffix(ext))
        s0 = drc.summary(drc.run(staged, wd / "in.drc.json", timeout=timeout))
        s1 = drc.summary(drc.run(cand, wd / "out.drc.json", timeout=timeout))
        worse = s1["unconnected"] > s0["unconnected"] or any(n > s0["by_type"].get(k, 0)
                                                             for k, n in s1["by_type"].items())
        rep.update(drc_in=s0, drc_out=s1)
    shutil.copy2(staged if worse else cand, out)
    for ext in (".kicad_pro", ".kicad_dru", ".haslam_intent.json"):
        s_ = inp.with_suffix(ext)
        if s_.exists() and s_.resolve() != out.with_suffix(ext).resolve():
            shutil.copy2(s_, out.with_suffix(ext))
    rep.update(kept=0 if worse else len(zones) + len(vias), gate=True, total_s=round(clock_now() - t0, 2))
    return rep


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python -m haslam.route.ref_planes", description=__doc__.split("\n\n")[0])
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--report")
    ap.add_argument("--pre-route", action="store_true", help="only the inner planes a routing would start from")
    ap.add_argument("--no-gate", action="store_true")
    a = ap.parse_args(argv)
    if a.pre_route:
        d = Path(tempfile.mkdtemp(prefix="haslam-ref-"))
        rep = pre_route(a.input, d)
        shutil.copy2(rep["board"] or a.input, a.output)
    else:
        rep = run(a.input, a.output, gate=not a.no_gate)
        rep.pop("_entries", None)
    if a.report:
        Path(a.report).write_text(json.dumps(rep, indent=1, default=str))
    print(json.dumps({k: v for k, v in rep.items() if k not in ("_entries",)}, default=str)[:2000])


if __name__ == "__main__":
    main()
