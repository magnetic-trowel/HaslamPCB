# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Width and gap of a controlled-impedance pair (or the width of one line) from the board's own stackup.

    pair_geometry(stackup, layer, planes, zdiff, gap, min_width)  -> Geometry, or NoGeometry with the reason
    pad_conflict(lands, pair, width, clearance)                   -> why such a pair cannot leave a part's pads, or None
    for_board(board, brief)                                       -> one row per high-speed pair (stated or derived)
    hazards(rows)                                                 -> haslam.hazards entries

Where each number comes from:
- target and window: a net class named for an impedance ("USB_90R", "DIFF100"), else the interface the circuit shows
  (haslam.circuit.roles.ZDIFF, each with its source). A pair with neither has no target and gets nothing.
- cross-section: the board's stackup (haslam.board.stackup when it states none: JLCPCB's build, marked assumed), JLCPCB's
  solder mask and etch profile (its impedance calculator's guide, read 2026-12-25), solved by haslam.physics.line2d.
- gap: the clearance the pair's class already holds, which gives the narrowest pair and asks no second spacing. Only when
  the narrowest track is still below the target there does the gap widen, no further than the target needs.
- a reference: a pair has an impedance only over one net's copper that is there along its whole length. Tested on zone
  outlines (not on the fill, which tracks and vias on that layer cut) under the pair's own tracks; unrouted, between its
  pins; not placed, over the whole board. Where that is open there is a reason and no width. The far side of a two-layer
  board, which the other tracks cut, is no reference: a hazard with what it would need, never a width.
- the pads: a width that cannot leave the pair's own pads side by side is a reason too, not a proposal.

A width or a gap the design states is reported, never replaced. Lengths mm, impedances ohm.
"""
from __future__ import annotations

import math
import re
from dataclasses import asdict, dataclass, field

import shapely
from shapely.geometry import LineString, Point
from shapely.ops import unary_union

from haslam import materials as MAT
from haslam.board import stackup as ST

from . import line2d as L2

MIL = 0.0254
# JLCPCB's impedance calculator guide (jlcpcb.com/help/article/user-guide-to-the-jlcpcb-impedance-calculator):
MASK = (1.2 * MIL, 0.6 * MIL, 3.8)      # solder mask on the laminate, on the copper, its permittivity
ETCH = 0.7 * MIL                        # a track's top is this much narrower than its base
WIDTH_TOL = 0.2                         # JLCPCB's finished width tolerance, of the width, without impedance control
GRID = 0.001                            # mm: KiCad's display resolution
CLASS_OHMS = re.compile(r"(?:^|[^0-9])(\d{2,3})\s*_?(?:R|OHMS?)(?![A-Z0-9])|(?:DIFF|ZDIFF|DP)_?(\d{2,3})(?![0-9])", re.I)


@dataclass
class Geometry:
    layer: str
    width: float
    gap: float | None
    z: float                            # ohm, at the rounded width
    z_etch: tuple                       # ohm, at WIDTH_TOL wider and narrower (the gap giving way)
    height: float                       # dielectric to the plane
    plane: str
    delay_ps_mm: float
    ok = True


@dataclass
class NoGeometry:
    layer: str
    reason: str
    ok = False


def stated_stackup(st):
    """(stackup, whether it is assumed): the board's own, or the fab's build where nobody entered one."""
    if st.source != "file":
        return (st if st.source == "assumed" else ST.fab_default(st.copper, st.thickness)), True
    u = ST.untouched_default(st.gaps, st.er, st.thickness)
    if u is None:
        return st, False
    return ST.fab_default(st.copper, u[1], st.cu_thickness if ST.edited_copper(st.cu_thickness) else None), True


def broken_plane(st, layer, planes, broken):
    """The layer of `broken` (reference copper under part of the way only) that `layer` meets before any plane, or None."""
    cu, i = list(st.copper), list(st.copper).index(layer)
    for way in (cu[i + 1:], cu[:i][::-1]):
        near = next((l for l in way if l in planes or l in broken), None)
        if near in broken:
            return near
    return None


def cross_section(st, layer, planes):
    """{below, above, top_plane, t, mask, etch, plane} (haslam.physics.line2d.Section) of a track on `layer` over the
    nearest of `planes` (layer names), or None when there is no plane on either side."""
    cu = list(st.copper)
    i = cu.index(layer)

    def walk(gaps, step):
        out = []
        for k in gaps:
            out.append((st.gaps[k], st.er[k]))
            other = cu[k] if step < 0 else cu[k + 1]
            if other in planes:
                return out, other
        return out, None
    up, down = walk(range(i - 1, -1, -1), -1), walk(range(i, len(cu) - 1), 1)
    sides = [s for s in (up, down) if s[1]]
    if not sides:
        return None
    near = min(sides, key=lambda s: sum(d for d, _ in s[0]))
    far, far_plane = down if near is up else up
    t = st.cu_thickness[i]
    above = tuple([(far[0][0] + t, far[0][1])] + far[1:]) if far else ()
    return dict(below=tuple(near[0][::-1]), above=above, top_plane=bool(far and far_plane), t=t,
                mask=None if far else MASK, etch=ETCH, plane=near[1])


def section(env, width, gap, pour_gap=None):
    e = {k: v for k, v in env.items() if k != "plane"}
    return L2.Section(w=width, gap=gap, pour_gap=pour_gap, **e)


def pair_geometry(st, layer, planes, target, gap, min_width, pour_gap=None, broken=()):
    """The narrowest pair on `layer` with impedance `target`, no closer than `gap` (None: one line).

    st: haslam.board.model.Stackup. planes: the layers kept as reference planes. min_width: the narrowest track the board
    allows. pour_gap: clearance of ground poured on the pair's own layer, None without one. broken: layers whose reference
    copper is under part of the pair only, or not known to be under all of it."""
    planes = set(planes)
    if not st.cu_thickness[list(st.copper).index(layer)] > 0:
        return NoGeometry(layer, f"the stackup states no copper thickness for {layer}")
    b = broken_plane(st, layer, planes, set(broken))
    if b:
        return NoGeometry(layer, f"the copper of {b} is not known to lie under the whole pair as one net")
    env = cross_section(st, layer, planes)
    if env is None:
        return NoGeometry(layer, "no reference plane: no inner layer next to it is kept as one")
    h = sum(d for d, _ in env["below"])
    of = lambda w, g: L2.solve(section(env, w, g, pour_gap))      # noqa: E731
    z_max = of(min_width, gap)[0]
    if z_max < target:
        wider = _gap_for(lambda g: of(min_width, g)[0], target, gap, h) if gap else None
        if wider is None:
            return NoGeometry(layer, f"the narrowest track ({min_width:g} mm) over {h:.3g} mm of dielectric is already "
                                     f"below {target:g} ohm at any gap" if gap else
                              f"the narrowest track ({min_width:g} mm) over {h:.3g} mm of dielectric already gives {z_max:.0f} ohm, "
                              f"below {target:g}")
        gap = wider
    w = L2.width_for(section(env, min_width, gap, pour_gap), target, min_width, max(8 * h, 4 * min_width))
    if w is None:
        return NoGeometry(layer, f"no width up to {8 * h:.2g} mm reaches {target:g} ohm at a gap of {gap} mm")
    w = max(min_width, round(w / GRID) * GRID)
    z, eeff = of(w, gap)
    d = WIDTH_TOL * w
    etch = tuple(round(of(w + s * d, None if gap is None else max(gap - s * d, gap / 10))[0], 1) for s in (1, -1))
    return Geometry(layer, round(w, 4), gap, round(z, 1), etch, round(h, 4), env["plane"],
                    round(eeff ** 0.5 / MAT.C0_MM_NS * 1e3, 3))


def _gap_for(z_of, target, lo, h):
    """The smallest gap (on GRID, rounded up) at which z_of(gap) >= target, or None when two lines apart from each other
    (L2.REACH line heights: the solver's own reach) are still below it."""
    hi = L2.REACH * h
    if hi <= lo or z_of(hi) < target:
        return None
    while hi - lo > GRID / 2:
        mid = (lo + hi) / 2
        lo, hi = (lo, mid) if z_of(mid) >= target else (mid, hi)
    return round(math.ceil(hi / GRID - 1e-9) * GRID, 4)


def impedance_of(st, layer, planes, width, gap, pour_gap=None, broken=()):
    """The impedance of a given width and gap (gap None: one line) on `layer`, or None without a plane under all of it."""
    if not st.cu_thickness[list(st.copper).index(layer)] > 0 or broken_plane(st, layer, set(planes), set(broken)):
        return None
    env = cross_section(st, layer, set(planes))
    return round(L2.impedance(section(env, width, gap, pour_gap)), 1) if env else None


@dataclass(frozen=True)
class Land:
    """A surface-mount pad in its footprint's frame: centre and half sizes along x and y."""
    number: str
    net: str
    x: float
    y: float
    hx: float
    hy: float


def pad_conflict(lands, pair, width, clearance):
    """Why tracks of `width` cannot leave the pads of the nets `pair` in this part, or None. Each leaves along its pad's
    longer side, past the pads beside it and beside its partner's track. Necessary, not sufficient."""
    mine = [a for a in lands if a.net in pair]
    for a in mine:
        along_x = a.hx >= a.hy
        for b in lands:
            if b.net == a.net:
                continue
            (da, reach), (dc, half) = ((abs(a.x - b.x), a.hx + b.hx), (abs(a.y - b.y), b.hy))
            if not along_x:
                (da, reach), (dc, half) = ((abs(a.y - b.y), a.hy + b.hy), (abs(a.x - b.x), b.hx))
            if da >= reach:                                  # not beside the way out
                continue
            room = dc - width / 2 - half
            if b.net in pair:
                room = min(room, dc - width)
            if room + 1e-6 < clearance:
                return (f"a track {width:g} mm wide, which it needs, cannot leave pad {a.number}: {max(room, 0):.2g} mm to pad {b.number} "
                        f"or its track, {clearance:g} mm needed")
    return None


def surface_delay(st):
    """ps/mm of an outer track without a plane: half its field in the laminate, half in air."""
    return ((st.er[0] + 1) / 2) ** 0.5 / MAT.C0_MM_NS * 1e3


# --------------------------------------------------------------------------------------------- targets
def class_ohms(netclass):
    """The impedance a net class is named for, or None ('USB_90R' -> 90)."""
    m = CLASS_OHMS.search(netclass or "")
    z = float(m.group(1) or m.group(2)) if m else None
    return z if z and 40 <= z <= 150 else None


def target_of(interface, netclass=""):
    """(ohm, low, high, source) of a pair, or None."""
    from haslam.circuit.roles import ZDIFF, ZDIFF_SRC
    row = ZDIFF.get(interface) if interface in _fast() else None
    z = class_ohms(netclass)
    if z and z >= 70:                                    # below that the name states a single-ended impedance
        tol = (row[2] - row[1]) / 2 / row[0] if row else 0.10            # the fab's own +-10 % without an interface
        return z, round(z * (1 - tol), 1), round(z * (1 + tol), 1), f"net class '{netclass}'"
    return (*row, ZDIFF_SRC[interface]) if row else None


def _fast():
    from haslam.route.pairs import HS_INTERFACES
    return HS_INTERFACES


def name_pairs(names):
    """[(positive, negative, interface)] of the high-speed pairs net names alone show: they differ in the polarity
    mark (+/-, P/N, P/M) and name an interface (haslam.circuit.roles.name_iface)."""
    from haslam.circuit.roles import name_iface
    by = {n.upper(): n for n in names}
    out, seen = [], set()
    for up, n in sorted(by.items()):
        for i in range(len(up) - 1, -1, -1):
            for o in {"P": "NM", "+": "-"}.get(up[i], ""):
                m = by.get(up[:i] + o + up[i + 1:])
                if m is None or m in seen or n in seen:
                    continue
                kinds = [name_iface(x.rsplit("/", 1)[-1].upper()) for x in (n, m)]
                if kinds[0] == kinds[1] and kinds[0][0] in _fast() and kinds[0][1] != "ls":
                    out.append((n, m, kinds[0][0]))
                    seen |= {n, m}
    return out


def matters_from_mm(interface, delay_ps_mm):
    """The length from which the mismatch acts at all: the edge is still rising when the reflection is back,
    t_r / (2 x delay) (docs/topics/rules/si-fundamentals.md); None for an interface without a known edge."""
    from haslam.circuit.edges import interface_edge
    e = interface_edge(interface)
    return round(e["t_r_ns"] * 1e3 / (2 * delay_ps_mm), 1) if e and delay_ps_mm else None


# --------------------------------------------------------------------------------------------- a whole board
class References:
    """Which inner layers are a reference plane for a pair: whole(layer) over the board, or under(layer, path)."""

    def __init__(self, board):
        self.b = board
        cu = list(board.stackup.copper)
        self.inner = cu[1:-1]
        self.poured = {l for l in self.inner if any(z.net and l in z.layers and z.outline is not None for z in board.zones)}
        routed = any(t.layer in self.inner for t in board.tracks)
        # no plane drawn anywhere: the default flow makes them next to the outer layers (haslam.route.ref_planes)
        self.assumed = set() if self.poured or routed else set(self.inner[:1] + self.inner[-1:])
        self.outline = unary_union(board.outline) if board.outline else None
        shapely.prepare(self.outline)
        self._cu, self._holes, self._inside, self._covers = {}, {}, {}, {}

    def inside(self, edge):
        """The board less a rim of `edge`, or None without an outline."""
        if edge not in self._inside:
            self._inside[edge] = self.outline.buffer(-edge) if self.outline is not None else None
        return self._inside[edge]

    def covering(self, edge):
        """The poured layers whose plane lies under all of inside(edge)."""
        if edge not in self._covers:
            area = self.inside(edge)
            self._covers[edge] = {l for l in self.poured if area is not None and self.under(l, area)}
        return self._covers[edge]

    def copper(self, layer):
        """{net: its zones' outlines on the layer}, less what a zone of higher priority takes (keep-outs: `holed`)."""
        if layer not in self._cu:
            zs = [z for z in self.b.zones if z.net and layer in z.layers and z.outline is not None]
            out = {}
            for z in zs:
                g = z.outline.buffer(0)
                take = [o.outline for o in zs if o.net != z.net and o.priority > z.priority]
                out.setdefault(z.net, []).append(g.difference(unary_union(take)) if take else g)
            self._cu[layer] = {n: unary_union(gs).buffer(1e-3) for n, gs in out.items()}
        return self._cu[layer]

    def holed(self, layer, path):
        """Whether a keep-out of pours lies under some of `path`. A tree: a board can have thousands of them."""
        if layer not in self._holes:
            self._holes[layer] = shapely.STRtree([k.outline for k in self.b.keepouts
                                                  if k.copperpour and layer in k.layers and k.outline is not None])
        return self._holes[layer].query(path, predicate="intersects").size > 0

    def under(self, layer, path):
        """Whether one net's copper lies under all of `path`."""
        return any(g.covers(path) for g in self.copper(layer).values()) and not self.holed(layer, path)

    def split(self, path):
        """(layers that are one net's copper under all of `path`, layers that have copper under some of it)."""
        whole, part = set(self.assumed), set()
        for l in self.poured:
            if path is not None and self.under(l, path):
                whole.add(l)
            elif path is None or any(g.intersects(path) for g in self.copper(l).values()):
                part.add(l)
        return whole, part


def _pads_of(board, pair):
    return [(f, q) for f in board.footprints for q in f.pads if q.net in pair]


def _way(board, ref, pair, edge):
    """(layer, where the pair runs, how that is known: 'tracks' | 'pins' | 'board') less its own pads. Its tracks on the
    layer that carries most of them once they span its pins; else the area between its pins; for parts not placed, all of
    the board a track `edge` from its outline can use (None without an outline)."""
    cu, own = list(board.stackup.copper), _pads_of(board, pair)
    pts = [Point(q.x, q.y) for _, q in own]
    discs = [p.buffer(max(q.size) / 2) for p, (_, q) in zip(pts, own)]
    lands = unary_union(discs)
    by = {}
    for t in board.tracks:
        if t.net in pair:
            by.setdefault(t.layer, []).append(LineString([t.start, t.mid, t.end] if t.mid else [t.start, t.end]))
    span = sum(max((p.distance(q) for p in ps for q in ps), default=0.0)
               for ps in ([p for p, (_, q) in zip(discs, own) if q.net == n] for n in pair))
    if by and sum(l.length for ls in by.values() for l in ls) >= span:
        layer = max(by, key=lambda l: sum(x.length for x in by[l]))
        return layer, unary_union(by[layer]).difference(lands), "tracks"
    sides = {l for _, q in own for l in q.layers if q.kind == "smd" and l in cu}
    layer = cu[-1] if sides == {cu[-1]} else cu[0]
    shut = [k.outline for k in board.keepouts if k.tracks and layer in k.layers and k.outline is not None]
    if own and all(f.on_board for f, _ in own) and (ref.outline is None or all(ref.outline.covers(p) for p in pts)):
        return layer, unary_union(pts).convex_hull.difference(unary_union([lands, *shut])), "pins"
    area = ref.inside(edge)
    return layer, area.difference(unary_union(shut)) if area is not None else None, "board"


def _lands(f, layer):
    """The part's surface-mount copper on `layer`; a pair that runs on another layer reaches its pins by a via."""
    out = []
    for q in f.pads:
        if q.kind != "smd" or layer not in q.layers:
            continue
        turned = round((q.lrot % 180) / 90.0) % 2
        w, h = q.size
        out.append(Land(q.number, q.net, q.lx, q.ly, *((h / 2, w / 2) if turned else (w / 2, h / 2))))
    return out


KICAD_PAIR = (0.2, 0.25)                # mm: the pair width and gap of KiCad's own Default class, which nobody chose


def stated_pair(rules, netclass, why=()):
    """What the design says of a pair's geometry: (width, gap), either None where it says nothing; (0, 0) when a custom
    rule on the pair says it (KiCad's rule engine then knows, this function does not)."""
    if any(".kicad_dru" in x for x in why):
        return 0, 0
    c, d = rules.netclasses.get(netclass), rules.netclasses.get("Default")
    if c is None:
        return None, None
    w, g = c.diff_pair_width, c.diff_pair_gap
    if w and g and (abs(w - KICAD_PAIR[0]) > 1e-6 or abs(g - KICAD_PAIR[1]) > 1e-6):
        return w, g
    if d is not None and c is not d and c.track_width and c.track_width != d.track_width:
        return c.track_width, None
    return None, None


def for_board(board, brief=None):
    """A row per high-speed pair with a target: {p, n, interface, target, window, source, netclass, layer, gap, stated
    ({width, gap, z} the rules give, z None when they leave it open), derived (a Geometry as a dict) or reason,
    unreferenced (stated ones: no plane is known to be under all of it), matters_from_mm, assumed [what of the stackup, the
    planes and the route no file states]}. layer: the one that carries most of its tracks, else the outer layer of its pins."""
    from haslam.route import pairs as PR
    if brief is None:
        from haslam.circuit import brief as B
        brief = B.build(board)
    st, assumed = stated_stackup(board.stackup)
    ref, rules = References(board), board.rules
    floor = max(rules.track_min or 0.0, TRACK)
    memo, rows = {}, []
    for pr in PR.detect(board, brief):
        nc = board.nets[pr.p].netclass or "Default"
        t = target_of(pr.interface, nc)
        if t is None:
            continue
        z, lo, hi, why = t
        c = rules.netclasses.get(nc) or rules.netclasses.get("Default")
        gap = max((c.clearance if c else 0) or 0.0, rules.clearance or 0.0) or CLEARANCE
        edge = (rules.edge_clearance or 0.0) + floor + gap / 2                 # a pair's middle comes no closer to the outline
        layer, way, how = _way(board, ref, (pr.p, pr.n), edge)
        planes, broken = ref.split(way)
        everywhere = how == "tracks" or ref.poured & planes <= ref.covering(edge)
        row = dict(p=pr.p, n=pr.n, interface=pr.interface, target=z, window=[lo, hi], source=why, netclass=nc, layer=layer,
                   gap=gap, assumed=(["stackup"] if assumed else []) + (["planes"] if ref.assumed else [])
                   + ([] if everywhere else ["route between the pins"]))
        w, s = stated_pair(rules, nc, pr.why)
        if w is not None:
            both = w and s
            row["stated"] = dict(width=w or None, gap=s or None, z=impedance_of(st, layer, planes, w, s, broken=broken) if both else None)
            row["unreferenced"] = bool(broken_plane(st, layer, planes, broken)) or cross_section(st, layer, planes) is None
        key = (z, gap, layer, frozenset(planes), frozenset(broken))
        if key not in memo:
            memo[key] = pair_geometry(st, layer, planes, z, gap, floor, broken=broken)
        g = memo[key]
        if g.ok:
            for f in {id(f): f for f, _ in _pads_of(board, (pr.p, pr.n))}.values():
                bad = pad_conflict(_lands(f, layer), (pr.p, pr.n), g.width, gap)
                if bad:
                    g = NoGeometry(layer, f"{f.ref}: {bad}")
                    break
        elif how == "board" and broken:
            g = NoGeometry(layer, f"{g.reason} (its parts are not placed)")
        if g.ok:
            row.update(derived=asdict(g), matters_from_mm=matters_from_mm(pr.interface, g.delay_ps_mm))
        else:
            row.update(reason=g.reason, matters_from_mm=matters_from_mm(pr.interface, surface_delay(st)))
        rows.append(row)
    return rows


CLEARANCE = 0.2                      # mm: KiCad's own class clearance, for a board that has no class at all
TRACK = 0.09                         # mm: the narrowest track JLCPCB builds on multilayer 1 oz (dfm-fab-limits.md)


def hazards(rows):
    """One haslam.hazards entry per kind: rules that miss the target, rules that say nothing, no reference."""
    from haslam import hazards as H
    out = []
    name = lambda r: f"{r['p']}/{r['n']}"                                    # noqa: E731

    def note(rs):
        a = sorted({x for r in rs for x in r["assumed"]})
        return f" ({' and '.join(a)} assumed)" if a else ""

    def want(rs):
        seen = {}
        for r in rs:
            g = r.get("derived")
            if g is None:
                continue
            seen.setdefault((r["target"], g["width"], g["gap"]), g)
        return "; ".join(f"{t:g} ohm on {g['layer']}: width {w:g} mm, gap {s:g} mm" for (t, w, s), g in sorted(seen.items()))
    ev = lambda rs: dict(pairs=len(rs), target_ohm=[r["target"] for r in rs[:8]], window_ohm=[r["window"] for r in rs[:8]],      # noqa: E731
                         target_source=sorted({r["source"] for r in rs}), matters_from_mm=[r.get("matters_from_mm") for r in rs[:8]],
                         source="haslam.physics.pair_geometry")
    known = [r for r in rows if r.get("derived")]
    off = [r for r in rows if (r.get("stated") or {}).get("z") and not r["window"][0] <= r["stated"]["z"] <= r["window"][1]]
    open_ = [r for r in known if not r.get("stated")]
    none = [r for r in rows if r.get("reason") and (not r.get("stated") or r.get("unreferenced"))]
    kept = sum(bool(r.get("stated")) for r in none)
    if off:
        out.append(H.make("pair_impedance_off", "info", "electrical",
                          f"The width and gap the rules give {len(off)} differential pair(s) miss their impedance on "
                          f"{', '.join(sorted({r['layer'] for r in off}))}{note(off)}.", objects=[name(r) for r in off],
                          evidence=dict(ev(off), rule=[r["stated"] for r in off[:8]]),
                          fix=f"If the rule was not chosen on purpose: {want(off) or 'move the pair to a layer or a stackup that can carry it'}."))
    if open_:
        out.append(H.make("pair_impedance_unstated", "info", "electrical",
                          f"{len(open_)} differential pair(s) have an impedance target and no width or gap rule: they get the "
                          f"class's track width{note(open_)}.", objects=[name(r) for r in open_],
                          evidence=dict(ev(open_), derived=[r["derived"] for r in open_[:8]]),
                          fix=f"Give the pairs a net class with {want(open_)}, and order the board with impedance control."))
    if none:
        why = sorted({r["reason"] for r in none})
        out.append(H.make("pair_no_impedance", "info", "electrical",
                          f"No width and gap for {len(none)} differential pair(s) with an impedance target: {'; '.join(why)}."
                          + (f" {kept} of them have a stated width, whose impedance is therefore not known." if kept else ""), objects=[name(r) for r in none], evidence=ev(none),
                          fix="Keep the pairs short (their edge decides the length from which the mismatch acts), keep one "
                              "net's copper under all of them, or take a stackup with a plane next to their layer."))
    return out
