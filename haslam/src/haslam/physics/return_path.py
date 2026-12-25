# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Return-path critic: where a signal's return current cannot follow it, and what that costs at its edge rate.

A signal's high-frequency return flows in the reference copper next to it. Three defects push the return away and add
loop inductance L_x that DRC cannot see (docs/topics/physics/physics-critics.md, tools/research/physics/pc_refplane.py,
the prototype this replaces):

  void         a stretch of track with no reference copper under it on its nearest copper layer: the return detours
               around the void (a shorted slot-line pair, `slot_l`); when a farther layer has copper there (kind
               'hop'), that plane shortens the detour but does not remove it (`backed_slot_l`), and the stretch over
               the void has the partial inductance of the larger height. A hole narrower than the trace is high diverts
               little of the spread return (`aperture_l`); a net that ends in the void on a through-hole pin takes no
               return round it (`Copper.crosses`): only its stretch counts
  return_via   a layer change whose two reference layers are the same net and no via or through pad of that net
               joins them nearby: the return spreads between the planes to the nearest one (`plane_pair_l`)
  ref_change   a layer change whose two references are different nets: the return crosses through the nearest
               capacitor between them (plane pair to it, plus ~1 nH of mounting)

What the inputs are (no names are guessed):
  * copper, vias, pads and the stackup from haslam.board; zone fills from KiCad's own filler
    (haslam.route.critical_recheck.fills_of), the copper the return actually sees;
  * reference nets: the brief's ground and rail nets (haslam.circuit.roles);
  * a net's edge: the intent's nets.<net>.t_r_s (haslam.intent.facts), else the faster of the driver family's edge and
    the interface's where a driver on the net can reach it (haslam.circuit.edges.net_edge), else the interface's
    (edges.interface_edge). A net with no known edge is not judged
    and is counted in summary.unjudged; ground, rail, switch and no-connect nets carry no signal return.

How much it matters: the induced step on the signal, as a share of its swing, is

    dV/V = L_x dI/dt / V = L_x / (Z0 t_r)            (I = V / Z0 rising in t_r)

so the same void is a finding on a 0.5 ns USB lane and nothing on a 100 ns MCU reset line (the prototype flagged both
by name; on m1geo/Pi5_PCIe every void it found was under a slow sideband). A finding is kept at dV/V >= DV_INFO and is
a warning at >= DV_WARN. Z0 is the nominal 50 ohm of a routed single-ended trace.

Thresholds are uncalibrated (2026-12-04): DV_INFO and DV_WARN are picked from the noise margins of CMOS logic (a few
per cent of the swing), not fitted to measurements; the slot-line proxy is uncalibrated [I] (docs/topics/physics/
physics-critics-validation.md). Calibrate on human layouts before any of this gates or steers a method.

A return_via finding names what a fix needs: the via, the reference net and layers, and `return_within_mm`, the
distance at which a return via brings dV/V under DV_INFO (plane_pair_l solved for the distance).

    analyze(board, brief=None, fills=None) -> {'summary', 'findings'}
    hazards(result) -> haslam.hazards entries, one per (code, net)
    score(result) -> sum of dV/V over the findings (a ranking value, lower is better)
"""
from __future__ import annotations

import math
from pathlib import Path

from scipy.special import ellipe, ellipk
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union
from shapely.strtree import STRtree

MU0 = 4e-7 * math.pi
C0 = 299792458.0
Z0 = 50.0               # ohm: the nominal impedance of a routed single-ended trace [I]
DV_INFO = 0.01          # dV/V kept as a finding (uncalibrated, see the module docstring)
DV_WARN = 0.05          # dV/V that is a warning (uncalibrated)
K_COVER = 1.0           # reference copper counts under a trace only w/2 + K_COVER h inside its edge
ANTIPAD_MAX_MM = 2.0    # a gap no wider than this at the net's own pad or via is its antipad, not a void
VIA_REACH_MM = 0.8      # reference copper is looked for this far past a via's barrel (beyond its own antipad)
RAY_MM = 50.0           # a void's detour is measured out to this distance
MOUNT_L = 1e-9          # H: a capacitor's mounting inductance on a reference change [I]
RETURN_MM = (0.3, 10.0)  # return_within_mm is clamped to this range
NO_SIGNAL_ROLES = ("ground", "rail", "switch_node", "no_connect")


# ----------------------------------------------------------------------------- closed forms
def lprime(w, h):
    """Microstrip partial loop inductance per length (H/m) of a w-wide trace h above its plane (Wheeler)."""
    u = w / h
    if u <= 1:
        return MU0 / (2 * math.pi) * math.log(8 / u + u / 4)
    return MU0 / (u + 1.393 + 0.667 * math.log(u + 1.444))


def slot_l(d_left, d_right, er, z_slot=100.0):
    """Excess inductance (H) of a void a trace crosses: two shorted slot-line stubs (mm to the void's ends on each
    side) in parallel. Uncalibrated proxy [I]."""
    v = C0 / math.sqrt((er + 1) / 2)
    dl, dr = d_left * 1e-3, d_right * 1e-3
    if max(d_left, d_right) >= RAY_MM:      # a notch open on one side: one stub, to its closed end
        return z_slot / v * min(dl, dr)
    return z_slot / v * (dl * dr / (dl + dr)) if dl + dr > 0 else 0.0


def backed_slot_l(l_slot, d_left, d_right, t_mm, mouth_mm=None):
    """Excess inductance (H) of a void whose unbacked value is l_slot when another plane lies t away behind it. The
    current that detours round the void flows on both faces of the cut plane, in parallel: the open face at 2 l_slot
    (l_slot is both faces, equal), the face toward the other plane as a plane pair, mu0 t per square. Squares from one
    side of a slit to the other at the crossing, the current entering over a footprint of the plane spacing (conformal):

        closed, ends d_left and d_right away     (2 / pi) ln(1 + 2 d / t),   d = 2 d_left d_right / (d_left + d_right)
        open on one side, the plane's edge at s  (2 / pi) ln(1 + 2 d (d + 2 s) / (t s)),   d to the closed end

    Within 11 % of sheet solves (docs/topics/physics/physics-critics.md section 7). No via between the planes is assumed:
    a pair of them 1-2 mm from the crossing lowers the solver's value by a quarter to a half."""
    if l_slot <= 0 or t_mm <= 0:
        return 0.0
    if max(d_left, d_right) >= RAY_MM:
        d, s = min(d_left, d_right), max(t_mm, RAY_MM if mouth_mm is None else mouth_mm)
        sq = 2 / math.pi * math.log(1 + 2 * d * (d + 2 * s) / (t_mm * s))
    else:
        d = 2 * d_left * d_right / (d_left + d_right) if d_left + d_right > 0 else 0.0
        sq = 2 / math.pi * math.log(1 + 2 * d / t_mm)
    face = MU0 * t_mm * 1e-3 * sq
    return 1 / (1 / (2 * l_slot) + 1 / min(face, 2 * l_slot)) if face > 0 else 0.0


def aperture_l(across_mm, along_mm, h_mm):
    """Inductance (H) a hole much smaller than h adds to a trace h above it: mu0 alpha (H / I)^2, H = I / (pi h) the
    field at the plane under the trace, alpha the magnetic polarizability (m^3) of an ellipse with the hole's extents
    across and along the trace (Bethe; Collin, Field Theory of Guided Waves). The return of a high trace is spread over several
    h, so a hole narrower than that diverts little of it."""
    a, b = max(across_mm, 1e-6) / 2, max(along_mm, 1e-6) / 2
    l, q = max(a, b), (min(a, b) / max(a, b)) ** 2
    m = 1 - q
    if m < 1e-6:
        alpha = 4 / 3 * l ** 3
    else:
        K, E = float(ellipk(m)), float(ellipe(m))
        alpha = math.pi / 3 * l ** 3 * (m / (K - E) if a >= b else m * q / (E - q * K))
    return MU0 * alpha * 1e-9 / (math.pi * h_mm * 1e-3) ** 2


def _parallel(a, b):
    if math.isinf(b):
        return a
    return a * b / (a + b) if a + b > 0 else 0.0


def plane_pair_l(t_mm, d_mm, r_mm):
    """Inductance (H) of a return spreading between two planes t apart, from a via of radius r to a return via
    d away: mu0 t / pi ln(d / r) (Ott; the radial plane-pair inductance)."""
    return MU0 * t_mm * 1e-3 / math.pi * math.log(max(d_mm, 1.01 * r_mm) / r_mm)


def return_within_mm(t_mm, r_mm, t_r_ns):
    """The distance at which a return via makes a layer change's plane_pair_l give dV/V = DV_INFO."""
    l_max = DV_INFO * Z0 * t_r_ns * 1e-9
    # a slow edge or a thin dielectric (100 ns, the edge taken for an STM32 pin, over 0.1 mm) gives an exponent past a float's range:
    # compared with the clamp as a logarithm first
    x = math.pi * l_max / (MU0 * t_mm * 1e-3) if t_mm > 0 else math.inf
    d = r_mm * math.exp(x) if r_mm > 0 and x < math.log(RETURN_MM[1] / r_mm) else RETURN_MM[1]
    return round(min(RETURN_MM[1], max(RETURN_MM[0], d)), 2)


def dv(l_x, t_r_ns):
    return l_x / (Z0 * t_r_ns * 1e-9)


def severity(x):
    return "warn" if x >= DV_WARN else "info" if x >= DV_INFO else None


# ----------------------------------------------------------------------------- inputs
def net_edges(brief):
    """{net: {'t_r_ns', 'source', 'assumed'}} for every signal net with a known edge, and the sorted signal nets
    without one. Order: the edge the brief holds (the intent's t_r_s, else edges.net_edge: driver family or interface,
    the faster that applies), else the interface's."""
    from haslam.circuit.edges import interface_edge
    out, unknown = {}, []
    for name, d in (brief.get("nets") or {}).items():
        d = d or {}
        if d.get("role") in NO_SIGNAL_ROLES:
            continue
        e = d.get("edge") or {}
        if e.get("t_r_ns"):
            out[name] = dict(t_r_ns=float(e["t_r_ns"]), source=e.get("source") or e.get("family") or "brief",
                             assumed=bool(e.get("assumed", True)))
            continue
        ie = interface_edge(d.get("interface"), d.get("speed"), d.get("speed_source"))
        if ie:
            out[name] = dict(t_r_ns=ie["t_r_ns"], source=ie["source"], assumed=ie["assumed"])
        else:
            unknown.append(name)
    return out, sorted(unknown)


def reference_nets(brief):
    """(ground nets, rail nets) of the brief: the copper a signal's return can use."""
    nets = brief.get("nets") or {}
    gnd = {n for n, d in nets.items() if (d or {}).get("role") == "ground"}
    rail = {n for n, d in nets.items() if (d or {}).get("role") == "rail"}
    return gnd, rail


def _arc(s, m, e, n=8):
    (x1, y1), (x2, y2), (x3, y3) = s, m, e
    d = 2 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
    if abs(d) < 1e-12:
        return [s, e]
    ux = ((x1 ** 2 + y1 ** 2) * (y2 - y3) + (x2 ** 2 + y2 ** 2) * (y3 - y1) + (x3 ** 2 + y3 ** 2) * (y1 - y2)) / d
    uy = ((x1 ** 2 + y1 ** 2) * (x3 - x2) + (x2 ** 2 + y2 ** 2) * (x1 - x3) + (x3 ** 2 + y3 ** 2) * (x2 - x1)) / d
    r = math.hypot(x1 - ux, y1 - uy)
    a1, a2, a3 = (math.atan2(p[1] - uy, p[0] - ux) for p in (s, m, e))
    span = (a3 - a1) % (2 * math.pi)
    if (a2 - a1) % (2 * math.pi) > span:
        span -= 2 * math.pi
    return [(ux + r * math.cos(a1 + span * i / n), uy + r * math.sin(a1 + span * i / n)) for i in range(n + 1)]


class Copper:
    """The board's copper as the critic sees it: layers top to bottom with heights and gaps, reference fills per
    layer and net, signal tracks and vias, and the copper around each net's own pads and vias."""

    def __init__(self, board, brief, fills):
        st = board.stackup
        self.cu = list(st.copper)
        self.gap = {(self.cu[i], self.cu[i + 1]): st.gaps[i] for i in range(len(self.cu) - 1)}
        self.er = {(self.cu[i], self.cu[i + 1]): (st.er[i] if i < len(st.er or []) else 4.5)
                   for i in range(len(self.cu) - 1)}
        self.gnd, self.rail = reference_nets(brief)
        self.ref = {}                        # (layer, net) -> union of that net's fill on the layer
        for net, byl in (fills or {}).items():
            if net not in self.gnd and net not in self.rail:
                continue
            for ly, polys in byl.items():
                if ly in self.cu and polys:
                    self.ref[(ly, net)] = unary_union(polys)
        for net, byl in (getattr(board, "copper", None) or {}).items():   # board-level copper shapes with a net
            if net in self.gnd or net in self.rail:
                for ly, polys in byl.items():
                    if ly in self.cu and polys:
                        self.ref[(ly, net)] = unary_union([self.ref.get((ly, net), Polygon())] + list(polys))
        self.layer_ref = {ly: unary_union([g for (l2, _), g in self.ref.items() if l2 == ly] or [Polygon()])
                          for ly in self.cu}
        self.board = board
        self._voids, self._own, self._pins = {}, {}, {}

    def neighbors(self, layer):
        """[(h mm, layer, er)] of the copper layers next to `layer`, nearest first."""
        i = self.cu.index(layer)
        out = []
        for j in (i - 1, i + 1):
            if 0 <= j < len(self.cu):
                key = (self.cu[min(i, j)], self.cu[max(i, j)])
                out.append((max(self.gap[key], 0.02), self.cu[j], self.er[key]))
        return sorted(out)

    def nearest_ref(self, layer, point, skip=None):
        """(h mm, layer) of the nearest other copper layer, in either direction, whose reference fill holds `point`:
        where a return goes when the layer next to the trace has a void there. None when no layer has copper."""
        hits = [(self.planes_between(layer, ly), ly) for ly in self.cu
                if ly not in (layer, skip) and self.layer_ref[ly].contains(point)]
        return min(hits) if hits else None

    def ref_net_at(self, layer, geom):
        """The reference net whose fill on `layer` meets `geom`, ground first; None when none does."""
        hits = [net for (ly, net), g in self.ref.items() if ly == layer and g.intersects(geom)]
        return sorted(hits, key=lambda n: (n not in self.gnd, n))[0] if hits else None

    def void_at(self, layer, point):
        """The connected piece of `layer` without reference copper that holds `point` (open voids run to the bounds of
        the layer's copper and 1 mm on)."""
        if layer not in self._voids:
            ref = self.layer_ref[layer]
            x0, y0, x1, y1 = ref.bounds
            g = box(x0 - 1, y0 - 1, x1 + 1, y1 + 1).difference(ref)
            self._voids[layer] = STRtree([p for p in getattr(g, "geoms", [g]) if p.geom_type == "Polygon"])
        tree = self._voids[layer]
        hit = tree.query(point, predicate="intersects")
        return tree.geometries[hit[0]] if len(hit) else None

    def crosses(self, net, layer, ref_layer, point):
        """Whether `net`'s current passes the void of `ref_layer` at `point` close to the plane, so that its return has
        to go round. It does not where the net ends in the void on a through-hole pin: the current leaves into the part,
        millimetres off the plane. (Solver, a row of merged antipads 8 mm long: 0.45 nH ending against 0.96 crossing at
        1.5 mm.) A via, a surface pad or a pin with a track on another layer keeps the current near the plane: 1.87
        against 2.25 nH at 0.2 mm, so those count as crossing."""
        void = self.void_at(ref_layer, point)
        if void is None:
            return True
        if (net, layer) not in self._own:
            own = [LineString([t.start, t.end] if t.mid is None else _arc(t.start, t.mid, t.end)).buffer(t.width / 2)
                   for t in self.board.tracks if t.net == net and t.layer == layer]
            self._own[net, layer] = _pieces(unary_union(own))
        part = next((q for piece in self._own[net, layer] if piece.distance(point) < 1e-3
                     for q in _pieces(piece.intersection(void)) if q.distance(point) < 1e-3), None)
        if part is None or len(_pieces(part.intersection(void.boundary.buffer(1e-3)))) >= 2:
            return True
        return not any(pin.intersects(part) for pin in self.end_pins(net, layer))

    def end_pins(self, net, layer):
        """The through-hole pads of `net` that no track of it leaves on a layer other than `layer`."""
        if (net, layer) not in self._pins:
            from haslam.route.critical_recheck import pad_poly
            pins = [pad_poly(f, p) for f in self.board.footprints for p in f.pads
                    if p.net == net and p.kind == "thru_hole"]
            away = [Point(e) for t in self.board.tracks if t.net == net and t.layer != layer for e in (t.start, t.end)]
            self._pins[net, layer] = [g for g in pins if not any(g.intersects(e) for e in away)]
        return self._pins[net, layer]

    def planes_between(self, a, b):
        """Dielectric distance (mm) between copper layers a and b."""
        i, j = sorted((self.cu.index(a), self.cu.index(b)))
        return sum(self.gap[(self.cu[k], self.cu[k + 1])] for k in range(i, j))


# ----------------------------------------------------------------------------- critics
def _own_copper(board, net):
    from haslam.route.critical_recheck import pad_poly
    gs = [Point(v.x, v.y).buffer(v.size / 2 + 0.6) for v in board.vias if v.net == net]
    for f in board.footprints:
        for p in f.pads:
            if p.net == net:
                try:
                    gs.append(pad_poly(f, p).buffer(0.6))
                except Exception:       # noqa: BLE001 - a pad shape the transform cannot make: no antipad mask
                    pass
    return unary_union(gs) if gs else None


def _mouth(ref, p, nx, ny, ext):
    """mm from `p` to the plane's edge on the side where a void is open (None when it is open on neither side)."""
    if max(ext) < RAY_MM:
        return None
    sg = 1 if ext[0] >= ext[1] else -1
    ray = LineString([(p.x, p.y), (p.x + sg * nx * RAY_MM, p.y + sg * ny * RAY_MM)])
    return ray.intersection(ref.convex_hull).length


def _pieces(g):
    return [p for p in getattr(g, "geoms", [g]) if not p.is_empty]


def _finding(kind, net, edge, l_x, **kw):
    x = dv(l_x, edge["t_r_ns"])
    sev = severity(x)
    if sev is None:
        return None
    return dict(kind=kind, net=net, severity=sev, dv=round(x, 4), l_x_nH=round(l_x * 1e9, 3),
                t_r_ns=edge["t_r_ns"], t_r_source=edge["source"], t_r_assumed=edge["assumed"], **kw)


def voids(cu, edges):
    """'void' and 'hop' findings of every judged net's tracks."""
    out, below = [], 0
    own = {}
    for t in cu.board.tracks:
        e = edges.get(t.net)
        if e is None or t.layer not in cu.cu:
            continue
        pts = [t.start, t.end] if t.mid is None else _arc(t.start, t.mid, t.end)
        line = LineString(pts)
        if line.length < 1e-6:
            continue
        nb = cu.neighbors(t.layer)
        if not nb:
            continue
        h1, l1, er1 = nb[0]
        ref1 = cu.layer_ref[l1]
        if ref1.is_empty:
            continue                     # nothing to reference on that layer at all: summary.unreferenced counts it
        lp1 = lprime(t.width, h1)
        covered = line.intersection(ref1.buffer(-(t.width / 2 + K_COVER * h1)))
        gaps = line.difference(covered).difference(ref1)
        if t.net not in own:
            own[t.net] = _own_copper(cu.board, t.net)
        ov = own[t.net]
        for gp in getattr(gaps, "geoms", [gaps]):
            if gp.is_empty or gp.geom_type != "LineString" or gp.length < 0.05:
                continue
            p = gp.interpolate(0.5, normalized=True)
            (xa, ya), (xb, yb) = gp.coords[0], gp.coords[-1]
            n = math.hypot(xb - xa, yb - ya) or 1.0
            nx, ny = -(yb - ya) / n, (xb - xa) / n
            ext = []
            for sg in (1, -1):
                ray = LineString([(p.x, p.y), (p.x + sg * nx * RAY_MM, p.y + sg * ny * RAY_MM)])
                hit = ray.intersection(ref1)
                ext.append(min((p.distance(g) for g in getattr(hit, "geoms", [hit]) if not g.is_empty), default=RAY_MM))
            if ov is not None and gp.within(ov.buffer(1e-6)) and max(ext) <= ANTIPAD_MAX_MM:
                continue                 # the antipad of the net's own pad or via
            crosses = cu.crosses(t.net, t.layer, l1, p)
            # the stubs take the return as a line under the trace; it spreads over about h, so nearer a void's end than 2 h
            # part of it passes the end already: up to 2.5x high there (field solver, physics-critics.md section 7)
            near_end = crosses and min(ext) < 2 * h1
            small = aperture_l(sum(ext), gp.length, h1) if max(ext) < RAY_MM else math.inf
            far = cu.nearest_ref(t.layer, p, skip=l1)
            if far is not None:
                l_x = (lprime(t.width, far[0]) - lp1) * gp.length * 1e-3
                if min(ext) < RAY_MM and crosses:    # else the near plane ends here: only the farther plane
                    l_x += backed_slot_l(slot_l(ext[0], ext[1], er1), ext[0], ext[1], cu.planes_between(l1, far[1]),
                                         mouth_mm=_mouth(ref1, p, nx, ny, ext))
                l_x = _parallel(l_x, small)
                f = _finding("hop", t.net, e, l_x, layer=t.layer, ref_layer=l1, to_layer=far[1],
                             at=[round(p.x, 3), round(p.y, 3)], length_mm=round(gp.length, 3),
                             detour_mm=[round(min(ext), 2), round(max(ext), 2)], crosses=crosses,
                             upper_estimate=near_end, track=t.uuid)
            elif min(ext) >= RAY_MM:
                # no reference copper across the trace on either side (past a board edge or plane pull-back): the
                # return runs along the nearest copper edge, d away, as a trace at height sqrt(h^2 + d^2) would see it
                d = ref1.distance(p)
                l_x = (lprime(t.width, math.hypot(h1, d)) - lp1) * gp.length * 1e-3
                f = _finding("void", t.net, e, l_x, layer=t.layer, ref_layer=l1, at=[round(p.x, 3), round(p.y, 3)],
                             length_mm=round(gp.length, 3), edge_mm=round(d, 2), track=t.uuid)
            else:
                l_x = _parallel(lp1 * gp.length * 1e-3 + (slot_l(ext[0], ext[1], er1) if crosses else 0.0), small)
                f = _finding("void", t.net, e, l_x, layer=t.layer, ref_layer=l1, at=[round(p.x, 3), round(p.y, 3)],
                             length_mm=round(gp.length, 3), detour_mm=[round(min(ext), 2), round(max(ext), 2)],
                             crosses=crosses, upper_estimate=near_end, track=t.uuid)
            if f:
                out.append(f)
            else:
                below += 1
    return out, below


def layer_changes(cu, edges):
    """'return_via' and 'ref_change' findings at every judged net's vias that join tracks on two layers."""
    ends = {}
    for t in cu.board.tracks:
        if t.net in edges:
            for pt in (t.start, t.end):
                ends.setdefault(t.net, []).append((pt, t.layer))
    caps = {}                            # two-pad parts between two reference nets: (net a, net b) -> [(x, y)]
    for f in cu.board.footprints:
        ns = sorted({p.net for p in f.pads if p.net})
        if len(f.pads) == 2 and len(ns) == 2 and all(n in cu.gnd or n in cu.rail for n in ns):
            caps.setdefault(tuple(ns), []).append((f.x, f.y))
    out, below, checked = [], 0, 0
    for v in cu.board.vias:
        e = edges.get(v.net)
        if e is None:
            continue
        used = sorted({ly for pt, ly in ends.get(v.net, []) if math.dist(pt, (v.x, v.y)) <= v.size / 2 + 1e-3},
                      key=cu.cu.index)
        if len(used) < 2:
            continue
        checked += 1
        reach = Point(v.x, v.y).buffer(v.size / 2 + VIA_REACH_MM)
        refs = []
        for ly in used:
            nb = cu.neighbors(ly)
            if nb:
                net = cu.ref_net_at(nb[0][1], reach)
                if net:
                    refs.append((nb[0][1], net))
        refs = sorted(set(refs), key=lambda r: cu.cu.index(r[0]))
        if len(refs) < 2:
            continue
        (la, na), (lb, nb_) = refs[0], refs[-1]
        r = v.size / 2
        t_pp = cu.planes_between(la, lb) if la != lb else 0.0
        base = dict(layer="/".join(used), at=[round(v.x, 3), round(v.y, 3)], via=v.uuid, ref_layers=[la, lb])
        if na != nb_:
            pts = caps.get(tuple(sorted((na, nb_))), [])
            d = min((math.dist(p, (v.x, v.y)) for p in pts), default=None)
            l_x = (plane_pair_l(t_pp, d, r) if t_pp > 0 else 0.0) + MOUNT_L if d is not None else None
            if l_x is None:
                l_x = plane_pair_l(max(t_pp, 0.1), RAY_MM, r) + MOUNT_L      # no capacitor joins them: at least this
            f = _finding("ref_change", v.net, e, l_x, ref_nets=[na, nb_], cap_mm=None if d is None else round(d, 2),
                         **base)
        else:
            if la == lb:
                continue                 # both sides see the same layer: the return stays on it
            cands = [math.dist((o.x, o.y), (v.x, v.y)) for o in cu.board.vias
                     if o.net == na and la in o.layers and lb in o.layers]
            cands += [math.dist((p.x, p.y), (v.x, v.y)) for fp in cu.board.footprints for p in fp.pads
                      if p.net == na and p.kind == "thru_hole" and la in p.layers and lb in p.layers]
            d = min(cands, default=RAY_MM)
            l_x = plane_pair_l(t_pp, d, r)
            f = _finding("return_via", v.net, e, l_x, ref_net=na, nearest_return_mm=round(d, 2),
                         return_within_mm=return_within_mm(t_pp, r, e["t_r_ns"]), **base)
        if f:
            out.append(f)
        else:
            below += 1
    return out, below, checked


# ----------------------------------------------------------------------------- entry points
def analyze(board, brief=None, fills=None):
    """{'summary', 'findings'} of a routed board (a path or a haslam.board Board). fills: {net: {layer: [Polygon]}}
    (default: KiCad's refill, haslam.route.critical_recheck.fills_of); brief: default haslam.circuit.brief.build."""
    from haslam.board.kicad_file import load
    b = load(board) if isinstance(board, (str, Path)) else board
    if brief is None:
        from haslam.circuit.brief import build
        brief = build(b)
    if fills is None:
        from haslam.route.critical_recheck import fills_of
        fills = fills_of(b.path)
    edges, unjudged = net_edges(brief)
    cu = Copper(b, brief, fills)
    vf, vbelow = voids(cu, edges)
    lf, lbelow, checked = layer_changes(cu, edges)
    findings = sorted(vf + lf, key=lambda f: -f["dv"])
    if not cu.ref:
        # no reference copper the critic can see (no ground or rail fill, or zones without a net): nothing is judged,
        # and the summary says so rather than reporting a clean board
        return dict(summary=dict(judged_nets=0, unjudged=len(edges) + len(unjudged), no_reference_copper=True,
                                 score=0.0, warn=0, by_kind={}), findings=[])
    unref = sorted({t.net for t in b.tracks if t.net in edges and t.layer in cu.cu and cu.neighbors(t.layer)
                    and cu.layer_ref[cu.neighbors(t.layer)[0][1]].is_empty})
    summary = dict(judged_nets=len(edges), unjudged=len(unjudged), unjudged_nets=unjudged[:20],
                   reference_layers={ly: sorted({n for (l2, n) in cu.ref if l2 == ly}) for ly in cu.cu},
                   unreferenced_nets=unref, layer_changes_checked=checked, below_info=vbelow + lbelow,
                   by_kind={k: sum(1 for f in findings if f["kind"] == k) for k in ("void", "hop", "return_via", "ref_change")},
                   warn=sum(1 for f in findings if f["severity"] == "warn"), score=score(dict(findings=findings)),
                   thresholds=dict(Z0_ohm=Z0, dv_info=DV_INFO, dv_warn=DV_WARN, calibrated=False))
    return dict(summary=summary, findings=findings)


def score(result):
    """Sum of dV/V over the findings: a ranking value (lower is better), not a pass mark."""
    return round(sum(f["dv"] for f in result.get("findings") or []), 4)


CODES = {"void": "return_path_void", "hop": "return_path_void", "return_via": "return_via_missing",
         "ref_change": "return_reference_change"}
FIX = {"return_path_void": "route the net over continuous reference copper, or fill the void under it",
       "return_via_missing": "add a via of the reference net next to the signal via (within return_within_mm)",
       "return_reference_change": "keep both sides of the layer change on the same reference net, or put a "
                                  "capacitor between the two references next to the via"}


def hazards(result):
    """haslam.hazards entries: one per (code, net), its worst finding in the message, every finding's place and
    dV/V in the evidence."""
    from haslam import hazards as H
    groups = {}
    for f in result.get("findings") or []:
        groups.setdefault((CODES[f["kind"]], f["net"]), []).append(f)
    out = []
    for (code, net), fs in sorted(groups.items(), key=lambda kv: -max(f["dv"] for f in kv[1])):
        w = max(fs, key=lambda f: f["dv"])
        what = {"return_path_void": f"{len(fs)} stretch(es) of {net} over no reference copper",
                "return_via_missing": f"{len(fs)} layer change(s) of {net} with no {w.get('ref_net')} return via "
                                      f"within {w.get('return_within_mm')} mm",
                "return_reference_change": f"{len(fs)} layer change(s) of {net} between reference nets "
                                           f"{w.get('ref_nets')}"}[code]
        msg = (f"{what}: worst at ({w['at'][0]}, {w['at'][1]}) adds {w['l_x_nH']:.2f} nH, a step of "
               f"{100 * w['dv']:.1f} % of the swing at t_r {w['t_r_ns']:g} ns"
               + (" (assumed edge)" if w["t_r_assumed"] else ""))
        out.append(H.make(code, "warn" if any(f["severity"] == "warn" for f in fs) else "info", "electrical", msg,
                          objects=[net], fix=FIX[code],
                          evidence=dict(t_r_source=w["t_r_source"], findings=[
                              dict(at=f["at"], layer=f.get("layer"), dv=f["dv"], l_x_nH=f["l_x_nH"],
                                   **({"via": f["via"], "return_within_mm": f["return_within_mm"]}
                                      if f["kind"] == "return_via" else {})) for f in fs[:12]])))
    return out


def main(argv=None):
    """python -m haslam.physics.return_path BOARD [-o OUT.json]: the summary and findings as JSON (KiCad refills)."""
    import argparse
    import json
    ap = argparse.ArgumentParser(prog="python -m haslam.physics.return_path", description=__doc__.split("\n\n")[0])
    ap.add_argument("board")
    ap.add_argument("-o", "--out")
    a = ap.parse_args(argv)
    r = analyze(a.board)
    r["hazards"] = hazards(r)
    text = json.dumps(r, indent=1)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text(text)
    print(json.dumps(r["summary"]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
