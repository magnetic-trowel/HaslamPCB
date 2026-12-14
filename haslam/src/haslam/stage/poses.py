# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage pose candidates (PST3 steps 1-2, phase P2-full of docs/topics/architecture/power-stage-synthesis.md).

The anchor (controller IC, else the high-side switch) stays where it is; on a human board its signal pins carry
routing this phase keeps. The stage's movable members are its parts whose every pad is on a stage net (input rail,
switch node, ground, output) or none: input caps, rectifier, inductor, output caps. Their copper is re-drawn by
haslam.stage.copper afterwards, so moving them breaks nothing the pours do not reconnect (the caller's DRC gate
checks it).

Candidates come from the pinout, not from a general placer: members are placed in loop order (input caps by
ownership, then the rectifier / low-side switch, the inductor, the output caps), each at the legal poses (grid
`step` mm within `radius` mm of the anchor, rotations 0/90/180/270 and its own) that bring each of its pads closest
to the pads of the same net already fixed (the anchor, the parts not in the stage, members placed before it):
cost = sum over its pads of weight(net role) x distance to the nearest such pad, hot-loop terminals weighted 3, the
switch node 2, the rest 1. A beam of `beam` partial assignments survives each member. This cost only proposes
candidates; each candidate's copper is synthesized and judged before anything is kept (PST3: no pose is scored with
assumed copper). The human pose of every member is always one candidate, so the search contains the copper-only
case.

Legal: the member's courtyard (or body) does not overlap any other courtyard and stays on the board; each of its pads
keeps KiCad's requirement for the pair from every other net's copper on the layer (pads, tracks, vias, copper shapes),
from holes, from the pads of members placed before it, and from the board edge (Edge.Cuts less copper_edge_clearance,
Margin lines): the clearance KiCad's rule engine resolves (board setup, the larger net class, custom .kicad_dru rules,
local overrides; haslam.route.rules), the hole clearance, the edge clearance, and between two pads of different nets
with mask openings their mask margins plus the minimum web width (solder_mask_bridge). A pad must not land on another
net's pour (fill) or rule areas that keep out footprints. Stage-net copper the synthesis surely cuts (inside the stage's
fixed parts' hull grown by the trial's `margin`) is not an obstacle. Scene.blockers names what makes a pose illegal.

Scene.place finds a member's legal pose for pad targets over the whole board (haslam.stage.cells.poses uses it). Per
rotation the configuration space is rasterized twice: obstacles over-covered (every pixel they touch) correlated with
the member's over-covered courtyard and pads (each pad against the copper its net must keep clear of) gives origins
that are surely legal; both under-covered gives origins that are surely illegal. The origins in between (a band about
two pixels wide along every obstacle, where the best pose lies, since the nearest legal pose to an illegal fit touches
something) are decided by legal() in objective order. The best pose is refined toward the fit by bisection. The part of
the raster searched grows around the fits, then the window around the stage doubles, until the best pose is provably
inside or the window is the board; pitches and sizes are compute bounds (W0, H0, NMAX, CROP0, MAX_CHECKS), not rules.
"""
from __future__ import annotations

from haslam.stage import stage_anchor
import math

from haslam.board import transform
from haslam.place.legalize import ARC_ERR, arc_segs

W_LOOP, W_SW, W_OTHER = 3.0, 2.0, 1.0
# free-space search compute bounds (Scene.place), not physics: the first window's margin around the stage (mm, doubled
# until the best pose is provably inside or the window is the board), the raster pitch (mm) and the largest raster side
# (pixels; a bigger window gets a coarser pitch). The raster only proposes: every pose kept passes the exact legal().
W0, H0, NMAX = 8.0, 0.1, 600
SYNTH_MARGIN = 1.0        # mm: haslam.stage.copper.synthesize_stage's default stage-region margin
MAX_CHECKS = 2000         # exact legal() tests per window for origins the raster cannot decide (compute bound)
CROP0 = 2.0               # mm: first margin of the part of a window searched around a member's fits (compute bound)
EPS = 0.01                # mm: a point this deep in two shapes means their overlap exceeds legal()'s 1e-4 mm^2


def _pad_geom(fp, pad, x, y, rot, layer):
    from haslam.place.legalize import pad_shape
    return transform.place_geom(pad_shape(pad, layer), x, y, rot, fp.side)


def _court(fp, x, y, rot):
    from shapely.ops import unary_union
    c = transform.courtyard(fp, x, y, rot, which="extent")
    return unary_union(list(c)) if c else None


def movable(board, cell, info, bootstrap=False, driven=False):
    """Stage members that may move: every pad on a stage net or none, not the anchor, not locked, not carrying Edge.Cuts
    (a part that is part of the board's outline is anchored). bootstrap=True:
    also the cell's bootstrap capacitor when it sits directly between the switch node and a pin of the anchor (no
    series resistor): its loop carries the high-side gate charge, and its place is at those two pins
    (haslam.stage.cells role "bootstrap"). driven=True: also a switch the anchor drives (is_driven: a controller with
    external switches), whose place is at the anchor's drive pins (role "driven")."""
    nets = set(info["nets"]) | {""}
    anchor = stage_anchor(cell)
    out = []
    for fp in info["fps"]:
        if fp.uuid == anchor or fp.locked or fp.edge_cuts:       # anchored: locked, or part of the board's outline
            continue
        if driven and is_driven(board, cell, info, fp):
            out.append(fp)
            continue
        if len(fp.pads) > 6:
            continue
        if all((p.net or "") in nets for p in fp.pads):
            out.append(fp)
        elif bootstrap and is_bootstrap(board, cell, info, fp):
            out.append(fp)
    return out


def is_driven(board, cell, info, fp):
    """`fp` is a switch of the cell (cell "switches") other than the anchor, and every pad of it off the stage's nets
    is on a net of the anchor's (its gate, a Kelvin source: the anchor drives it). The anchor is then a controller
    outside the hot loop and this part is where the loop's switch-node and input pins are."""
    sw = cell.get("switches") or {}
    anchor = stage_anchor(cell)
    if fp.uuid == anchor or fp.uuid not in set(v for v in sw.values() if v):
        return False
    a = next((f for f in board.footprints if f.uuid == anchor), None)
    if a is None:
        return False
    own = {p.net for p in a.pads if p.net}
    other = {p.net for p in fp.pads if p.net and p.net not in set(info["nets"])}
    return bool(other) and other <= own


def is_bootstrap(board, cell, info, fp):
    """`fp` is the cell's bootstrap capacitor, two pads, one on the switch node and the other on a net of the anchor's
    (the circuit says so: haslam.circuit.structures bootstrap_cap; no part numbers)."""
    if fp.uuid != cell.get("bootstrap_cap") or cell.get("bootstrap_r") or len(fp.pads) != 2:
        return False
    anchor = stage_anchor(cell)
    a = next((f for f in board.footprints if f.uuid == anchor), None)
    if a is None:
        return False
    on_sw = [p for p in fp.pads if p.net == info["sw"]]
    other = [p for p in fp.pads if p.net and p.net not in set(info["nets"])]
    return len(on_sw) == 1 and len(other) == 1 and any(q.net == other[0].net for q in a.pads)


def _order(cell, members):
    caps_p = cell.get("caps_p") or {}
    inc = set(cell.get("caps") or []) | set(cell.get("input_caps") or [])
    rect = {v for k, v in (cell.get("switches") or {}).items() if k in ("low", "rectifier") and v}
    outc = set(cell.get("output_caps") or [])
    ind = cell.get("inductor")

    def key(fp):
        if fp.uuid in inc:
            return (0, -caps_p.get(fp.uuid, 0.0))
        if fp.uuid in rect:
            return (1, 0)
        if fp.uuid == ind:
            return (2, 0)
        if fp.uuid in outc:
            return (3, 0)
        return (4, 0)
    return sorted(members, key=key)


_MARGIN = {}


def _margin_shapes(board):
    """The board's Margin-layer shapes as KiCad's DRC sees them for the copper-to-edge clearance: each shape with its
    stroke (a 0.1 mm line reaches 0.05 mm past its centre line; haslam.board.kicad_file._stroked), filled shapes
    filled; None without any. Read from the board file, cached per file."""
    from pathlib import Path
    from shapely.ops import unary_union
    path = getattr(board, "path", None)
    if not path:
        return None
    if path not in _MARGIN:
        from haslam.board.kicad_file import GR_SHAPES, _shape_layers, _stroked, parse_board, shape_pieces
        geoms = []
        try:
            for g in parse_board(Path(path).read_text(encoding="utf-8")):
                if type(g) is list and g and g[0] in GR_SHAPES and "Margin" in _shape_layers(g):
                    geoms += _stroked(g, *shape_pieces(g))
        except Exception:  # noqa: BLE001 (an unreadable board has no margin edges we can honour)
            geoms = []
        _MARGIN[path] = unary_union(geoms) if geoms else None
    return _MARGIN[path]


class _RuleBook:
    """KiCad's clearances between a member's pad and the board's other items on the stage layer, KiCad-free:
    haslam.route.rules resolves board setup, net classes (the larger of the two items' classes), custom .kicad_dru
    rules and pad/footprint overrides as KiCad's DRC engine does; the board's solder-mask settings add the mask
    requirement between pads of different nets (each pad's aperture is its copper grown by its mask margin, and two
    apertures closer than the minimum web width merge and bridge the nets). Cached per item kind."""

    def __init__(self, board, layer):
        self.board, self.layer = board, layer
        r = board.rules
        self.r = r
        self.rb = None
        self.custom = False
        if r is not None:
            from haslam.route import rules as R
            copper = list(board.stackup.copper) if board.stackup else ["F.Cu", "B.Cu"]
            settings = dict(min_clearance=r.clearance, min_track=r.track_min, min_via=r.via_min,
                            min_drill=r.via_drill_min, min_annular=r.annular_min, hole_to_hole=r.hole_to_hole,
                            hole_clearance=r.hole_clearance, edge_clearance=r.edge_clearance,
                            min_uvia=r.microvia_min, min_uvia_drill=r.microvia_drill_min)
            ncs = {n: dict(clearance=c.clearance, track_width=c.track_width, via_diameter=c.via_diameter,
                           via_drill=c.via_drill, dp_width=c.diff_pair_width, dp_gap=c.diff_pair_gap)
                   for n, c in (r.netclasses or {}).items()}
            path = getattr(board, "path", None)
            try:
                if path:
                    from haslam.route.constraints import rule_board
                    self.rb = rule_board(dict(copper=copper, settings=settings, netclasses=ncs,
                                              nets={n: {} for n in board.nets}), path)
                else:
                    self.rb = R.build(copper, settings, ncs, set(board.nets))
            except Exception:  # noqa: BLE001 (no rule engine: net-class clearances, haslam.stage.copper)
                self.rb = None
            if self.rb is not None:
                from dataclasses import replace
                self.rb = replace(self.rb, rules=[replace(rule, condition=R.fold_memberships(rule.condition))
                                                   for rule in self.rb.rules])
            self.custom = bool(self.rb is not None and any(x.source == "custom" for x in self.rb.rules))
        self.mask_layer = "F.Mask" if layer.startswith("F.") else "B.Mask"
        self.web = float(getattr(r, "mask_min_width", 0.0) or 0.0) if r else 0.0
        self.to_copper = float(getattr(r, "mask_to_copper", 0.0) or 0.0) if r else 0.0
        self._c = {}

    def netclass(self, net):
        n = self.board.nets.get(net) if net else None
        return n.netclass if n is not None else "Default"

    def pad_item(self, fp, p):
        nc = self.netclass(p.net)
        ov = float(getattr(p, "clearance", 0.0) or 0.0)
        return dict(type="Pad", net=p.net or "", netclass=nc, constituents=nc.split(","), copper=True,
                    connected=True, pad_type="Through-hole" if p.drill else "SMD",
                    fab_property=getattr(p, "fab", "") or "None", drilled=bool(p.drill),
                    # the part's reference and footprint only matter to custom rules (fewer distinct items to resolve)
                    ref=fp.ref if self.custom else None, lib=fp.lib_id if self.custom else None,
                    override=ov if ov > 0 else None, local=None, layers=list(p.layers or []))

    def item(self, kind, net, width=None):
        nc = self.netclass(net)
        it = dict(type=kind, net=net or "", netclass=nc, constituents=nc.split(","), copper=True, connected=True,
                  layers=[self.layer])
        if kind == "Track":
            it.update(width=width)
        if kind == "Via":
            it.update(via_type="Through", drilled=True, plated=True)
        return it

    @staticmethod
    def key(it):
        return tuple((k, tuple(v) if isinstance(v, list) else v) for k, v in sorted(it.items()) if k != "layers")

    def _min(self, ctype, a, b, ka=None, kb=None):
        key = (ctype, ka or self.key(a), (kb or self.key(b)) if b is not None else None)
        v = self._c.get(key)
        if v is None:
            if self.rb is not None:
                from haslam.route import rules as R
                v = float(R.strictest(self.rb, ctype, a, b, self.layer).min or 0.0)
            else:
                from haslam.stage.copper import net_clearance
                r = self.r
                if ctype == "edge_clearance":
                    v = float(getattr(r, "edge_clearance", 0.0) or 0.0) if r else 0.0
                else:
                    v = max(net_clearance(self.board, a.get("net"), a.get("override") or 0.0),
                            net_clearance(self.board, (b or {}).get("net"), (b or {}).get("override") or 0.0))
                    if ctype == "hole_clearance":
                        v = max(v, float(getattr(r, "hole_clearance", 0.0) or 0.0) if r else 0.0)
            self._c[key] = v
        return v

    def clearance(self, a, b, ka=None, kb=None):
        return self._min("clearance", a, b, ka, kb)

    def hole(self, a, b, ka=None, kb=None):
        return self._min("hole_clearance", a, b, ka, kb)

    def edge(self, a):
        return self._min("edge_clearance", a, None)

    def mask_margin(self, p):
        """The pad's solder-mask expansion on the stage side, or None when it has no mask opening there."""
        lay = p.layers or []
        if self.mask_layer not in lay and "*.Mask" not in lay and not any(x.endswith(".Mask") and "*" in x
                                                                          for x in lay):
            return None
        m = p.mask_margin if getattr(p, "mask_margin", None) is not None else \
            (float(getattr(self.r, "mask_margin", 0.0) or 0.0) if self.r else 0.0)
        return float(m)


class Scene:
    """Obstacles and net targets for placing the movable members of one stage."""

    def __init__(self, board, cell, info, members, clearance=None, fills=None, via_in_pad="forbid", margin=None):
        from shapely.geometry import LineString, Point
        from shapely.ops import unary_union
        from shapely.prepared import prep
        from haslam.route.critical_recheck import pad_poly
        self.board, self.cell, self.info, self.layer = board, cell, info, info["layer"]
        self.via_in_pad = via_in_pad
        self.members = {fp.uuid for fp in members}
        self.member_fps = {fp.uuid: fp for fp in members}
        self.clearance = clearance                # (unused: KiCad's rules decide every clearance; kept for callers)
        self.rules = _RuleBook(board, self.layer)
        courts, self.court_src = [], []
        side = "F" if self.layer == "F.Cu" else "B"
        from shapely.ops import unary_union as _uu
        for fp in board.footprints:
            if fp.uuid in self.members or not fp.on_board:
                continue
            if fp.side == side:                   # a part on the stage's side: its own courtyard
                c = _court(fp, fp.x, fp.y, fp.rot)
            else:                                 # the other side: only its opposite-side courtyard (a through-hole
                cc = transform.courtyard(fp, which="opposite")    # part's), never its body
                c = _uu(list(cc)) if cc else None
            if c is not None:
                courts.append(c)
                self.court_src.append(("courtyard", fp.ref))
        for k in board.keepouts:
            if (k.footprints or k.pads) and k.outline is not None and (not k.layers or self.layer in k.layers
                                                           or any("*" in x for x in k.layers)):
                courts.append(k.outline)
                self.court_src.append(("rule-area", getattr(k, "name", "") or ""))
        # the courtyard (the part's body) stays on the board; only copper keeps the board's edge clearance (KiCad
        # tests copper and holes against Edge.Cuts, never courtyards: human stages sit closer than that)
        self.outline = unary_union(board.outline) if board.outline else None
        self.inside = self.outline
        self.inside_p = prep(self.inside) if self.inside is not None else None
        # copper a moved pad must keep clear of (at KiCad's clearance for the pair, _RuleBook): every non-moving
        # part's pads on the layer, their holes, tracks on the layer, all vias and their holes, copper shapes, other
        # nets' fills, Margin-layer edges. Stage-net tracks and ground vias the cut surely deletes are left out:
        # those inside the region haslam.stage.copper cuts whatever the members' poses (the hull of the stage's
        # parts that do not move, grown by the trial's `margin`), as its cut_plan keeps them (a track ending on a
        # stage-net pad outside the region, a via carrying another layer's track, stay)
        from shapely.strtree import STRtree
        from haslam.stage.copper import region_of
        nets = set(info["nets"])
        if margin is None:
            margin = SYNTH_MARGIN
        fixed = [fp for fp in info["fps"] if fp.uuid not in self.members]
        cut_region = region_of(board, dict(info, fps=fixed), margin) if fixed else None
        self.cut_region = cut_region
        if cut_region is not None:
            cut_in = cut_region.buffer(-0.01)
            outer = [pad_poly(fp, p, self.layer) for fp in board.footprints if fp.uuid not in self.members
                     for p in fp.pads if p.net in nets
                     and (self.layer in (p.layers or []) or any("*" in x for x in p.layers or []))
                     and not cut_in.contains(Point(transform.pad_xy(fp, p))) ]
            other_ends = {}
            for t in board.tracks:
                if t.layer != self.layer:
                    for e in (t.start, t.end):
                        other_ends.setdefault(t.net, []).append(e)
        RB = self.rules
        items, desc = [], []

        rkeys = {}

        def add(g, kind, net, rule, src, **kw):
            items.append(g)
            rk = None
            if rule is not None:
                rk = RB.key(rule)
                rule = rkeys.setdefault(rk, rule)
            desc.append(dict(kind=kind, net=net, rule=rule, rk=rk, src=src, **kw))
        for fp in board.footprints:
            if fp.uuid in self.members:
                continue
            for p in fp.pads:
                on = self.layer in (p.layers or []) or any("*" in x for x in p.layers or [])
                it = RB.pad_item(fp, p)
                if on:
                    add(pad_poly(fp, p, self.layer), "pad", p.net or "", it, ("pad", fp.ref, p.number),
                        mask=RB.mask_margin(p))
                if p.drill:
                    hole = Point(p.x, p.y).buffer(p.drill / 2, quad_segs=arc_segs(p.drill / 2))
                    add(hole, "hole", p.net or "", it, ("hole", fp.ref, p.number))
                    # KiCad's pth/npth_inside_courtyard: no other part's hole inside a member's courtyard
                    courts.append(hole)
                    self.court_src.append(("hole-in-courtyard", fp.ref, p.number))
        for t in board.tracks:
            if t.layer != self.layer:
                continue
            g = LineString([t.start, t.end]).buffer(t.width / 2)
            if t.net in nets and cut_region is not None and cut_region.contains(g) and \
                    not any(pp.distance(Point(e)) < 1e-6 for e in (t.start, t.end) for pp in outer):
                continue
            add(g, "track", t.net or "", RB.item("Track", t.net, t.width), ("track", t.uuid))
        for v in board.vias:
            if v.net == info["gnd"] and cut_region is not None and cut_region.contains(Point(v.x, v.y)) and \
                    not any(math.dist(e, (v.x, v.y)) <= v.size / 2 + 1e-6 for e in other_ends.get(v.net, ())):
                continue
            it = RB.item("Via", v.net)
            add(Point(v.x, v.y).buffer(v.size / 2, quad_segs=arc_segs(v.size / 2)), "via", v.net or "", it,
                ("via", v.uuid))
            add(Point(v.x, v.y).buffer(v.drill / 2, quad_segs=arc_segs(v.drill / 2)), "via-hole", v.net or "", it,
                ("via-hole", v.uuid))
        for n, by_layer in (board.copper or {}).items():
            for g in (by_layer or {}).get(self.layer) or []:
                add(g, "copper", n or "", RB.item("Graphic", n), ("copper", n))
        # other nets' zones: a moved pad must not land on another net's pour; their KiCad fill when given (an outline
        # overstates a zone that higher-priority zones cut), else their outline
        if fills is not None:
            for n, by_layer in fills.items():
                if n not in nets:
                    for g in (by_layer or {}).get(self.layer) or []:
                        add(g, "fill", n or "", None, ("fill", n))
        else:
            for z in board.zones:
                if z.outline is not None and self.layer in (z.layers or []) and z.net and z.net not in nets:
                    add(z.outline, "fill", z.net, None, ("zone", z.net))
        me = _margin_shapes(board)                # Margin-layer shapes count as board edges (KiCad edge clearance)
        if me is not None:
            add(me, "edge", None, None, ("margin-edge",))
        self.items, self.desc = items, desc
        self.court_list = courts
        self.courts = unary_union(courts) if courts else None
        self.courts_p = prep(self.courts) if self.courts is not None else None
        self.item_net = [d["net"] for d in desc]
        self.item_src = [d["src"] for d in desc]
        self.tree = STRtree(items) if items else None
        self._req = {}
        self._sigs = {}
        self._regions = {}
        # fixed targets per net: pads of stage nets on parts that do not move (the anchor, others in the stage)
        self.loop_pads = {(fp.uuid, p.number) for fp, p in info["terms"]}
        self.targets = {}
        for fp in board.footprints:
            if fp.uuid in self.members:
                continue
            for p in fp.pads:
                if p.net in nets:
                    self.targets.setdefault(p.net, []).append(((p.x, p.y), (fp.uuid, p.number) in self.loop_pads))
        self.placed = []          # [(uuid, court polygon[, (x, y, rot)])]
        # free-space search (place()): rasterized obstacles per window, built lazily
        self._levels = {}
        self._kernels = {}
        hull = [c for c in (_court(fp, fp.x, fp.y, fp.rot) for fp in info["fps"]) if c is not None]
        self.stage_box = unary_union(hull).bounds if hull else None
        ob = self.outline.bounds if self.outline is not None else None
        if ob is None and items:
            ob = unary_union([g.envelope for g in items]).bounds
        self.board_box = ob
        self.reach_max = max([self._reach(fp) for fp in members] or [1.0])
        self.req_max = 0.0

    # ------------------------------------------------------------------ rules per member pad
    def sig(self, fp, p):
        """The member pad's rule signature: what KiCad's rules can tell apart (net, class, overrides, mask; with
        custom rules also the part's reference and footprint)."""
        it = self.rules.pad_item(fp, p)
        key = (self.rules.key(it), self.rules.mask_margin(p))
        if key not in self._sigs:
            self._sigs[key] = (it, key[1])
        return key

    def need(self, sig, j):
        """Distance (mm) a pad of signature `sig` must keep from item j, 0.0 for no overlap, None for none needed."""
        d = self.desc[j]
        k = (sig, d["kind"], d["net"], d["rk"], d.get("mask"))
        if k in self._req:
            return self._req[k]
        it, mk = self._sigs[sig]
        ka, kb = sig[0], d["rk"]
        net, kind = it["net"], d["kind"]
        RB = self.rules
        v = None
        if kind == "edge":
            v = RB.edge(it)
        elif kind == "via-hole" and net and d["net"] == net:
            v = None if self.via_in_pad != "forbid" else 0.0   # a via of the pad's own net may sit in it (via-in-pad)
        elif kind in ("hole", "via-hole"):
            v = 0.0 if net and d["net"] == net else RB.hole(it, d["rule"], ka, kb)
        elif kind == "fill":
            if not (net and d["net"] == net):
                v = 0.0                              # a pour of another net: the pad must not land on it
        elif not (net and d["net"] == net):
            v = RB.clearance(it, d["rule"], ka, kb)
            if kind == "pad" and mk is not None and d.get("mask") is not None:
                v = max(v, mk + d["mask"] + RB.web)     # mask apertures of two nets: at least the web apart
            elif kind != "pad" and mk is not None and mk + RB.to_copper > 0:
                v = max(v, mk + RB.to_copper)          # the aperture must not expose another net's copper
        if v is not None and v > 0:
            v += 2 * ARC_ERR                         # both shapes' arcs may sit ARC_ERR outside their polygons
        self._req[k] = v
        if v is not None:
            self.req_max = max(self.req_max, v)
        return v

    def need_pad(self, sig, other_fp, q):
        """Distance a pad of `sig` must keep from pad q of a member already placed (None: same net)."""
        it, mk = self._sigs[sig]
        if it["net"] and it["net"] == (q.net or ""):
            return None
        RB = self.rules
        k = (sig, "member", other_fp.uuid, q.number)
        if k not in self._req:
            other = RB.pad_item(other_fp, q)
            v = RB.clearance(it, other)
            mq = RB.mask_margin(q)
            if mk is not None and mq is not None:
                v = max(v, mk + mq + RB.web)
            self._req[k] = v + 2 * ARC_ERR
        return self._req[k]

    def stage_area(self):
        """The part of the board the stage's copper can reach: the outline cut by the Margin-layer shapes (KiCad's
        DRC treats them as board edges, so no copper crosses them), the piece holding the stage's fixed pads (the
        anchor's first). A member beyond a Margin line would be cut off from its nets' other stage pads."""
        if not hasattr(self, "_stage_area"):
            from shapely.geometry import Point
            area = self.outline
            me = _margin_shapes(self.board)
            if area is not None and me is not None:
                cut = area.difference(me)
                parts = list(getattr(cut, "geoms", [cut]))
                fixed = [fp for fp in self.info["fps"] if fp.uuid not in self.members]
                pts = [Point(transform.pad_xy(fp, p)) for fp in fixed for p in fp.pads if p.net in self.info["nets"]]
                if parts and pts:
                    area = max(parts, key=lambda g: (sum(g.contains(q) for q in pts), g.area))
            self._stage_area = area
        return self._stage_area

    def pad_region(self, sig):
        """Where a pad of `sig` may lie: the stage's piece of the board (stage_area) less KiCad's copper-to-edge
        clearance for it."""
        if sig not in self._regions:
            e = self.rules.edge(self._sigs[sig][0]) + ARC_ERR
            a = self.stage_area()
            self._regions[sig] = a.buffer(-e) if a is not None else None
        return self._regions[sig]

    def _max_need(self, sig):
        it = self._sigs[sig][0]
        RB = self.rules
        m = max([RB.clearance(it, self.desc[j]["rule"], sig[0], self.desc[j]["rk"]) for j in self._probe_items()]
                + [RB.edge(it), RB.hole(it, it)])
        mk = self._sigs[sig][1]
        return m + (max(mk, 0.0) * 2 + RB.web + RB.to_copper + 1.0 if mk is not None else 0.0)

    def _probe_items(self):
        if not hasattr(self, "_probe"):
            seen, out = set(), []
            for j, d in enumerate(self.desc):
                if d["rule"] is None:
                    continue
                k = d["rk"]
                if k not in seen:
                    seen.add(k)
                    out.append(j)
            self._probe = out
        return self._probe

    def _reach_need(self, sig):
        if not hasattr(self, "_reachn"):
            self._reachn = {}
        if sig not in self._reachn:
            self._reachn[sig] = self._max_need(sig)
        return self._reachn[sig]

    def weight(self, fp, pad, is_loop_target):
        if is_loop_target and (fp.uuid, pad.number) in self.loop_pads:
            return W_LOOP
        if pad.net == self.info["sw"]:
            return W_SW
        return W_OTHER

    def _pad_faults(self, fp, p, g, placed, first=True):
        """Why pad p (copper g at the trial pose) is illegal: [(kind, detail...)], stopping at the first if `first`."""
        out = []
        s = self.sig(fp, p)
        reg = self.pad_region(s)
        if reg is not None and not reg.contains(g):
            out.append(("pad-edge", p.number))
            if first:
                return out
        if self.tree is not None:
            for k in self.tree.query(g, predicate="dwithin", distance=self._reach_need(s)):
                j = int(k)
                v = self.need(s, j)
                if v is None:
                    continue
                gi = self.items[j]
                if (g.intersects(gi) if v <= 0 else g.distance(gi) < v - 1e-6):
                    out.append(self.item_src[j] + (self.item_net[j], p.number))
                    if first:
                        return out
        for e in placed:
            if len(e) < 3 or e[0] not in self.member_fps:
                continue
            of = self.member_fps[e[0]]
            ox, oy, orot = e[2]
            for q in of.pads:
                v = self.need_pad(s, of, q)
                if v is None:
                    continue
                gq = _pad_geom(of, q, ox, oy, orot, self.layer)
                if g.distance(gq) < v - 1e-6:
                    out.append(("member-pad", of.ref, q.number, p.number))
                    if first:
                        return out
        return out

    # ------------------------------------------------------------------ escape lanes
    def leaving_nets(self):
        """The stage parts' signal nets (not a stage net, not a KiCad single-pad net) with a pad on a part outside the
        stage: their tracks must leave the stage (haslam.stage.escape.signal_pads; a net whose every pad is on a stage
        part is joined inside it and needs no way out)."""
        if not hasattr(self, "_leaving"):
            from haslam.stage.escape import signal_pads
            stage = {fp.uuid for fp in self.info["fps"]}
            sig = signal_pads(self.board, self.info)
            out = set()
            for fp in self.board.footprints:
                if fp.uuid in stage:
                    continue
                for p in fp.pads:
                    if p.net in sig:
                        out.add(p.net)
            self._leaving = out
        return self._leaving

    def _lane_local(self, fp, p):
        """The escape lane of pad p in the footprint's library frame, or None: a strip from the pad's centre out
        through the nearest side of the part's courtyard box, as wide as one track of the net's class plus its KiCad
        clearance on each side (its share of the side's routing demand: k pads need k such strips), reaching past the
        courtyard by one via of the net's class plus the clearance (room to drop the via that takes the track to
        another layer, where the stage's parts do not block it). Sizes from the board's rules (haslam.stage.escape
        _spec, haslam.stage.copper.net_clearance), none set here."""
        from shapely.geometry import box
        from shapely.ops import unary_union
        polys = fp.courtyard or fp.body
        if not polys:
            return None
        x0, y0, x1, y1 = unary_union(list(polys)).bounds
        from haslam.stage.copper import net_clearance
        from haslam.stage.escape import _spec
        w, via, _drill = _spec(self.board, p.net)
        clr = net_clearance(self.board, p.net, getattr(p, "clearance", 0.0))
        half, reach = 0.5 * w + clr, via + clr
        lx, ly = p.lx, p.ly
        side = min(((lx - x0, "l"), (x1 - lx, "r"), (ly - y0, "t"), (y1 - ly, "b")))[1]
        if side == "l":
            return box(x0 - reach, ly - half, lx, ly + half)
        if side == "r":
            return box(lx, ly - half, x1 + reach, ly + half)
        if side == "t":
            return box(lx - half, y0 - reach, lx + half, ly)
        return box(lx - half, ly, lx + half, y1 + reach)

    def lanes_of(self, fp, x=None, y=None, rot=None):
        """Union of the escape lanes of `fp`'s pads on nets that leave the stage, at the pose (default: its own), or
        None."""
        from shapely.ops import unary_union
        key = fp.uuid
        if not hasattr(self, "_lanes_local"):
            self._lanes_local = {}
        if key not in self._lanes_local:
            leave = self.leaving_nets()
            gs = [self._lane_local(fp, p) for p in fp.pads if p.net in leave]
            gs = [g for g in gs if g is not None]
            self._lanes_local[key] = unary_union(gs) if gs else None
        g = self._lanes_local[key]
        if g is None:
            return None
        x, y, rot, side = transform._pose(fp, x, y, rot, None)
        return transform.place_geom(g, x, y, rot, side)

    def fixed_lanes(self):
        """[(label, polygon)]: the escape lanes of the stage's parts that do not move (the anchor, fixed members),
        which a member's courtyard keeps out of when it can (haslam.stage.cells._place_plan)."""
        if not hasattr(self, "_fixed_lanes"):
            out = []
            for fp in self.info["fps"]:
                if fp.uuid in self.members:
                    continue
                g = self.lanes_of(fp)
                if g is not None and not g.is_empty:
                    out.append((f"lane:{fp.ref}", g))
            self._fixed_lanes = out
        return self._fixed_lanes

    def member_conflict(self, fp, x, y, rot, placed):
        """The pose collides with a member entry of `placed` ((uuid, occupancy[, pose])): their occupancies overlap,
        or one of its pads is nearer a placed member's pad than KiCad's clearance for the pair. (legal() less the
        board's fixed obstacles.)"""
        c = _court(fp, x, y, rot)
        if c is None:
            return True
        for e in placed:
            pc = e[1]
            if pc is not None and pc.intersects(c) and pc.intersection(c).area > 1e-4:
                return True
        for p in fp.pads:
            s = self.sig(fp, p)
            g = _pad_geom(fp, p, x, y, rot, self.layer)
            for e in placed:
                if len(e) < 3 or e[0] not in self.member_fps:
                    continue
                of = self.member_fps[e[0]]
                for q in of.pads:
                    v = self.need_pad(s, of, q)
                    if v is not None and g.distance(_pad_geom(of, q, *e[2], self.layer)) < v - 1e-6:
                        return True
        return False

    def legal(self, fp, x, y, rot, placed):
        c = _court(fp, x, y, rot)
        if c is None:
            return False
        if self.inside_p is not None and not self.inside_p.contains(c):
            return False
        if self.courts_p is not None and self.courts_p.intersects(c) and self.courts.intersection(c).area > 1e-4:
            return False
        for e in placed:
            pc = e[1]
            if pc is not None and pc.intersects(c) and pc.intersection(c).area > 1e-4:
                return False
        for p in fp.pads:
            if self._pad_faults(fp, p, _pad_geom(fp, p, x, y, rot, self.layer), placed):
                return False
        return True

    def blockers(self, fp, x, y, rot, placed):
        """What makes the pose illegal (legal()'s tests, every one that fails): [(kind, detail...)], [] if legal."""
        out = []
        c = _court(fp, x, y, rot)
        if c is None:
            return [("no-courtyard",)]
        if self.inside is not None and not self.inside.contains(c):
            out.append(("outline",))
        for g, s in zip(self.court_list, self.court_src):
            if g.intersects(c) and g.intersection(c).area > 1e-4:
                out.append(s)
        for e in placed:
            pc = e[1]
            if pc is not None and pc.intersects(c) and pc.intersection(c).area > 1e-4:
                out.append(("member", e[0]))
        for p in fp.pads:
            out += self._pad_faults(fp, p, _pad_geom(fp, p, x, y, rot, self.layer), placed, first=False)
        return out

    # ------------------------------------------------------------------ free-space search
    def _level(self, k):
        """Window k: the stage's box grown by W0 * 2^k mm (clipped to the board), rasterized at a pitch h
        (`H0` mm, coarser when the window would exceed `NMAX` pixels a side: both compute bounds), padded by the
        largest member extent from its origin so the shapes of the window's poses stay on the grid."""
        import numpy as np
        box = self.stage_box or self.board_box
        bb = self.board_box or box
        w = W0 * 2 ** k
        x0, y0 = max(box[0] - w, bb[0]), max(box[1] - w, bb[1])
        x1, y1 = min(box[2] + w, bb[2]), min(box[3] + w, bb[3])
        full = x0 <= bb[0] and y0 <= bb[1] and x1 >= bb[2] and y1 >= bb[3]
        h = max(H0, max(x1 - x0, y1 - y0) / NMAX)
        key = k
        reach = self.reach_max
        lv = self._levels.get(key)
        if lv is not None:
            return lv
        pad = int(math.ceil(reach / h)) + 2
        gx0, gy0 = x0 - pad * h, y0 - pad * h
        nx, ny = int(math.ceil((x1 - x0) / h)) + 2 * pad, int(math.ceil((y1 - y0) / h)) + 2 * pad
        lv = dict(k=k, h=h, x0=gx0, y0=gy0, nx=nx, ny=ny, inner=(x0, y0, x1, y1), full=full, by_net={}, placed={})
        from shapely.geometry import box as _box
        win = _box(gx0, gy0, gx0 + nx * h, gy0 + ny * h)
        r = h * math.sqrt(0.5)
        # every mask twice: "over" (pixels the geometry touches: a free origin is surely legal) and "in" (pixels whose
        # centre lies inside the geometry less EPS: a forbidden origin is surely illegal); origins between the two
        # are decided by legal(). Pads' masks are built per rule signature (_pad_obstacles).
        none = np.zeros((ny, nx), bool)
        lv["win"] = win
        lv["raster"] = {}
        for mode, rr in (("", r), ("_in", -EPS)):
            court = np.zeros((ny, nx), bool)
            for g in self.court_list:                 # courtyards (other parts, rule areas)
                if g.intersects(win):
                    court |= self._raster(lv, g, rr)
            # courtyards: off the board
            lv["court" + mode] = court | (self._raster_outside(lv, self.inside, rr) if self.inside is not None
                                          else none)
        self._levels[key] = lv
        return lv

    def _pixels(self, lv, bounds):
        h = lv["h"]
        j0 = max(0, int(math.floor((bounds[0] - lv["x0"]) / h)) - 1)
        i0 = max(0, int(math.floor((bounds[1] - lv["y0"]) / h)) - 1)
        j1 = min(lv["nx"], int(math.ceil((bounds[2] - lv["x0"]) / h)) + 1)
        i1 = min(lv["ny"], int(math.ceil((bounds[3] - lv["y0"]) / h)) + 1)
        return i0, i1, j0, j1

    def _raster(self, lv, g, r):
        """r >= 0: pixels whose centre lies within r of g (r half the pixel diagonal: every pixel g touches); r < 0:
        pixels whose centre lies inside g shrunk by -r."""
        import numpy as np
        import shapely
        m = np.zeros((lv["ny"], lv["nx"]), bool)
        if g is None or g.is_empty:
            return m
        i0, i1, j0, j1 = self._pixels(lv, g.bounds)
        if i0 >= i1 or j0 >= j1:
            return m
        h = lv["h"]
        X, Y = np.meshgrid(lv["x0"] + (np.arange(j0, j1) + 0.5) * h, lv["y0"] + (np.arange(i0, i1) + 0.5) * h)
        if r < 0:
            g = g.buffer(r)
            if g.is_empty:
                return m
            shapely.prepare(g)
            m[i0:i1, j0:j1] = shapely.contains_xy(g, X.ravel(), Y.ravel()).reshape(X.shape)
            return m
        shapely.prepare(g)
        m[i0:i1, j0:j1] = shapely.dwithin(g, shapely.points(X.ravel(), Y.ravel()), r).reshape(X.shape)
        return m

    def _raster_outside(self, lv, region, r):
        """r > 0: pixels touching the complement of `region`; r < 0: pixels whose centre is -r or more outside it."""
        import numpy as np
        import shapely
        h = lv["h"]
        inner = region.buffer(-r)
        X, Y = np.meshgrid(lv["x0"] + (np.arange(lv["nx"]) + 0.5) * h, lv["y0"] + (np.arange(lv["ny"]) + 0.5) * h)
        if inner.is_empty:
            return np.ones(X.shape, bool)
        shapely.prepare(inner)
        return ~shapely.contains_xy(inner, X.ravel(), Y.ravel()).reshape(X.shape)

    def _item_raster(self, lv, j, v, mode):
        """Item j's pixels a pad must keep `v` mm from (mode "" over-, "_in" under-covered), as (rows, cols, mask)
        on the item's own box, cached per level."""
        key = (j, round(v, 6), mode)
        if key not in lv["raster"]:
            g = self.items[j]
            r = (v - EPS if v - EPS > 0 else 0.0) if mode else v + lv["h"] * math.sqrt(0.5)
            lv["raster"][key] = self._raster_box(lv, g, r)
        return lv["raster"][key]

    def _raster_box(self, lv, g, r):
        """_raster(lv, g, r >= 0) on the box of g grown by r only: (row slice, column slice, mask) or None."""
        import numpy as np
        import shapely
        if g is None or g.is_empty:
            return None
        b = g.bounds
        i0, i1, j0, j1 = self._pixels(lv, (b[0] - r, b[1] - r, b[2] + r, b[3] + r))
        if i0 >= i1 or j0 >= j1:
            return None
        h = lv["h"]
        X, Y = np.meshgrid(lv["x0"] + (np.arange(j0, j1) + 0.5) * h, lv["y0"] + (np.arange(i0, i1) + 0.5) * h)
        shapely.prepare(g)
        m = shapely.dwithin(g, shapely.points(X.ravel(), Y.ravel()), r).reshape(X.shape)
        return (slice(i0, i1), slice(j0, j1), m) if m.any() else None

    def _pad_obstacles(self, lv, sig, mode=""):
        """Pixels the copper of a pad of signature `sig` must not cover: each item grown by KiCad's requirement for
        the pair (need()), and everything outside the outline less the edge clearance."""
        import numpy as np
        key = (sig, mode)
        m = lv["by_net"].get(key)
        if m is not None:
            return m
        ok = ("outside", round(self.rules.edge(self._sigs[sig][0]), 6), mode)
        out = lv["by_net"].get(ok)
        if out is None:
            reg = self.pad_region(sig)
            out = lv["by_net"][ok] = self._raster_outside(lv, reg, lv["h"] * math.sqrt(0.5) if not mode else -EPS) \
                if reg is not None else np.zeros((lv["ny"], lv["nx"]), bool)
        m = out.copy()
        near = self.tree.query(lv["win"], predicate="dwithin", distance=self._reach_need(sig)) \
            if self.tree is not None else []
        for j in (int(k) for k in near):
            v = self.need(sig, j)
            if v is not None:
                bx = self._item_raster(lv, j, v, mode)
                if bx is not None:
                    m[bx[0], bx[1]] |= bx[2]
        lv["by_net"][key] = m
        return m

    def _placed_pads_mask(self, lv, placed, sig, mode=""):
        """Pixels a pad of `sig` must not cover for the pads of the members already placed."""
        import numpy as np
        m = np.zeros((lv["ny"], lv["nx"]), bool)
        for e in placed:
            if len(e) < 3 or e[0] not in self.member_fps:
                continue
            of = self.member_fps[e[0]]
            for q in of.pads:
                v = self.need_pad(sig, of, q)
                if v is None:
                    continue
                key = ("pad", e[0], tuple(round(t, 6) for t in e[2]), q.number, round(v, 6), mode)
                mm = lv["placed"].get(key)
                if mm is None:
                    gq = _pad_geom(of, q, *e[2], self.layer)
                    mm = lv["placed"][key] = self._raster(lv, gq, (v + lv["h"] * math.sqrt(0.5)) if not mode
                                                          else max(v - EPS, 0.0))
                m |= mm
        return m

    def _placed_mask(self, lv, placed, mode=""):
        import numpy as np
        m = np.zeros((lv["ny"], lv["nx"]), bool)
        r = lv["h"] * math.sqrt(0.5) if not mode else -EPS
        for e in placed:
            u, pc = e[0], e[1]
            key = (u, pc.wkb if pc is not None else None, mode)
            mm = lv["placed"].get(key)
            if mm is None:
                mm = lv["placed"][key] = self._raster(lv, pc, r)
            m |= mm
        return m

    def _kernel_of(self, fp, pad, rot, h, mode, g=None):
        """_kernel of the member's courtyard (pad None) or of one pad at rotation `rot`, cached per Scene."""
        key = (fp.uuid, pad.number if pad is not None else None, rot, h, mode)
        hit = self._kernels.get(key)
        if hit is None:
            if g is None:
                g = _court(fp, 0.0, 0.0, rot) if pad is None else _pad_geom(fp, pad, 0.0, 0.0, rot, self.layer)
            hit = self._kernels[key] = self._kernel(g, h, mode)
        return hit

    @staticmethod
    def _kernel(g, h, mode=""):
        """(kernel, a0, b0): grid offsets (rows a, columns b, from a0/b0) within half a pixel diagonal of g, a shape
        placed at the origin (mode "_in": offsets inside g shrunk by EPS)."""
        import numpy as np
        import shapely
        x0, y0, x1, y1 = g.bounds
        b0, b1 = int(math.floor(x0 / h)) - 1, int(math.ceil(x1 / h)) + 1
        a0, a1 = int(math.floor(y0 / h)) - 1, int(math.ceil(y1 / h)) + 1
        B, A = np.meshgrid(np.arange(b0, b1 + 1) * h, np.arange(a0, a1 + 1) * h)
        if mode:
            gi = g.buffer(-EPS)
            K = np.zeros(B.shape, bool) if gi.is_empty else \
                shapely.contains_xy(gi, B.ravel(), A.ravel()).reshape(B.shape)
            return K, a0, b0
        shapely.prepare(g)
        K = shapely.dwithin(g, shapely.points(B.ravel(), A.ravel()), h * math.sqrt(0.5)).reshape(B.shape)
        return K, a0, b0

    @staticmethod
    def _correlate(O, K, a0, b0):
        """F[i, j] = OR over kernel offsets (a, b) (K[a - a0, b - b0] True) of O[i + a, j + b] (O is False beyond its
        edge). The kernel is taken row by row as runs of columns; rows sharing a run are one horizontal window-OR and
        one vertical window-OR (prefix sums), so a rectangle costs two passes over the grid."""
        import numpy as np
        ny, nx = O.shape
        runs = {}
        for a in range(K.shape[0]):
            row = K[a]
            if not row.any():
                continue
            d = np.diff(np.concatenate(([0], row.view(np.int8), [0])))
            for s_, e_ in zip(np.flatnonzero(d == 1), np.flatnonzero(d == -1)):
                runs.setdefault((int(s_) + b0, int(e_) - 1 + b0), []).append(a + a0)
        F = np.zeros((ny, nx), bool)
        P = max([abs(v) for r in runs for v in r] + [abs(a) for rs in runs.values() for a in rs] + [0]) + 1
        # prefix sums padded on both sides (0 before, the total after), so every window is two slices
        cs = np.zeros((ny, nx + 1 + 2 * P), np.int32)
        np.cumsum(O, axis=1, out=cs[:, P + 1:P + 1 + nx])
        cs[:, P + 1 + nx:] = cs[:, P + nx:P + 1 + nx]
        ch = np.zeros((ny + 1 + 2 * P, nx), np.int32)
        for (blo, bhi), rows in runs.items():
            lo, hi = P + max(blo, -nx), P + min(bhi + 1, nx)
            Hm = cs[:, hi:hi + nx] > cs[:, lo:lo + nx]        # any O in columns j+blo .. j+bhi
            ch[:P + 1] = 0
            np.cumsum(Hm, axis=0, out=ch[P + 1:P + 1 + ny])
            ch[P + 1 + ny:] = ch[P + ny]
            rows.sort()
            start = prev = rows[0]
            for a in rows[1:] + [None]:
                if a is not None and a == prev + 1:
                    prev = a
                    continue
                lo_, hi_ = P + max(start, -ny), P + min(prev + 1, ny)
                F |= ch[hi_:hi_ + ny] > ch[lo_:lo_ + ny]       # any in rows i+start .. i+prev
                if a is not None:
                    start = prev = a
        return F

    def forbidden(self, lv, fp, rot, placed, mode="", sl=None):
        """Grid of origins of `fp` (rotation `rot`) that are not surely legal (mode "": obstacles and the member's
        shapes over-covered by half a pixel diagonal, so every free origin passes legal()) or that are surely illegal
        (mode "_in": both under-covered by EPS, so every forbidden origin fails legal(), the courtyard overlap more
        than legal()'s 1e-4 mm^2). Origins whose shape could leave the grid are forbidden in both. `sl`: (rows, cols)
        slices, the part of the window computed."""
        import numpy as np
        h = lv["h"]
        sl = sl or (slice(None), slice(None))
        c = _court(fp, 0.0, 0.0, rot)
        Oc = lv["court" + mode][sl] | self._placed_mask(lv, placed, mode)[sl]
        F = np.zeros(Oc.shape, bool)
        if c is None:
            F[:] = True
            return F
        F |= self._correlate(Oc, *self._kernel_of(fp, None, rot, h, mode, c))
        for p in fp.pads:
            sg = self.sig(fp, p)
            O = self._pad_obstacles(lv, sg, mode)[sl] | self._placed_pads_mask(lv, placed, sg, mode)[sl]
            F |= self._correlate(O, *self._kernel_of(fp, p, rot, h, mode))
        pad = int(math.ceil(self._reach(fp) / h)) + 1
        F[:pad, :] = F[-pad:, :] = True
        F[:, :pad] = F[:, -pad:] = True
        return F

    def _reach(self, fp):
        """Largest distance (mm) from the footprint origin to its courtyard or pads (the same at any rotation)."""
        gs = [_court(fp, 0.0, 0.0, 0.0)] + [_pad_geom(fp, p, 0.0, 0.0, 0.0, self.layer) for p in fp.pads]
        d = [math.hypot(x, y) for g in gs if g is not None and not g.is_empty
             for x, y in (lambda b: [(b[0], b[1]), (b[2], b[3]), (b[0], b[3]), (b[2], b[1])])(g.bounds)]
        return max(d or [1.0])

    def fits(self, fp, targets, rots=(0.0, 90.0, 180.0, 270.0)):
        """Per rotation: (cx, cy, err, n), the least-squares origin putting the pads on `targets` ({pad number:
        (x, y)}) and its residual. For a rigid translation t from (cx, cy) the objective is err + n |t|^2 (the
        residuals sum to zero at the least-squares point), so nearer is better within a rotation."""
        out = {}
        for r in rots:
            offs = {p.number: transform.pad_xy(fp, p, 0.0, 0.0, r, fp.side) for p in fp.pads if p.number in targets}
            if not offs:
                continue
            n = len(offs)
            cx = sum(targets[k][0] - offs[k][0] for k in offs) / n
            cy = sum(targets[k][1] - offs[k][1] for k in offs) / n
            err = sum((cx + offs[k][0] - targets[k][0]) ** 2 + (cy + offs[k][1] - targets[k][1]) ** 2 for k in offs)
            out[r] = (cx, cy, err, n)
        return out

    def _refine(self, fp, q, placed, far, near, iters=10):
        """Bisection on the segment from a legal pose `far` toward `near`: the legal point closest to `near` that the
        bisection meets (exact legal(); `iters` halvings, a compute bound)."""
        if self.legal(fp, near[0], near[1], q, placed):
            return near
        lo, hi = near, far
        for _ in range(iters):
            mid = (0.5 * (lo[0] + hi[0]), 0.5 * (lo[1] + hi[1]))
            if self.legal(fp, mid[0], mid[1], q, placed):
                hi = mid
            else:
                lo = mid
        return hi

    def place(self, fp, targets, placed, ray=None, max_checks=MAX_CHECKS):
        """The legal pose (x, y, rot) of `fp` for pad `targets` ({pad number: (x, y)}), or None when the board has
        none (at the raster pitch).

        ray=None: the legal pose closest to the targets (least squares of pad-to-target distance over the four
        rotations) over the whole board. Per rotation, the configuration space is rasterized twice (forbidden()):
        origins surely legal and origins surely illegal; candidates that are neither are decided by legal(), in
        objective order, so the pose kept is the best legal one to the raster pitch (`max_checks` exact tests per
        window, a compute bound, after which the best surely legal origin is kept). It is refined toward the fit by
        bisection. The window grows from the stage's surroundings until the best pose is provably inside it or the
        window is the board.
        ray=(dx, dy): the first legal pose along the ray from each rotation's fit in that direction (the knob's
        direction: a blocked direction lands in the first free space beyond the obstacle, not on the nearest free
        spot of another direction); the rotation with the lowest objective among the hits wins. Without a hit on the
        board, the nearest legal pose."""
        import numpy as np
        fits = self.fits(fp, targets)
        if not fits:
            return None
        reach = self._reach(fp)
        self.reach_max = max(self.reach_max, reach)
        Fc = {}

        def forb(lv, q, mode=""):
            key = (lv["k"], q, mode)
            if key not in Fc:
                Fc[key] = self.forbidden(lv, fp, q, placed, mode)
            return Fc[key]
        if ray is not None:
            nr = math.hypot(*ray)
            if nr > 0:
                got = self._place_ray(fp, fits, placed, (ray[0] / nr, ray[1] / nr), forb, max_checks)
                if got is not None:
                    return got
        k, m = 0, 0
        cx0 = min(f[0] for f in fits.values())
        cy0 = min(f[1] for f in fits.values())
        cx1 = max(f[0] for f in fits.values())
        cy1 = max(f[1] for f in fits.values())
        while True:
            lv = self._level(k)
            h = lv["h"]
            # the part of the window computed: the fits' box grown by CROP0 * 4^m mm (compute bound), plus the
            # member's reach so obstacles of every candidate's shape are in it
            w = CROP0 * 4 ** m
            L0, M0, L1, M1 = lv["inner"]
            bx0, by0 = max(cx0 - w, L0), max(cy0 - w, M0)
            bx1, by1 = min(cx1 + w, L1), min(cy1 + w, M1)
            whole = bx0 <= L0 and by0 <= M0 and bx1 >= L1 and by1 >= M1
            if bx0 >= bx1 or by0 >= by1:
                bx0, by0, bx1, by1, whole = L0, M0, L1, M1, True
            padpx = int(math.ceil(reach / h)) + 2
            j0 = max(0, int((bx0 - lv["x0"]) / h) - padpx)
            j1 = min(lv["nx"], int(math.ceil((bx1 - lv["x0"]) / h)) + padpx)
            i0 = max(0, int((by0 - lv["y0"]) / h) - padpx)
            i1 = min(lv["ny"], int(math.ceil((by1 - lv["y0"]) / h)) + padpx)
            sl = (slice(i0, i1), slice(j0, j1))
            xs = lv["x0"] + (np.arange(j0, j1) + 0.5) * h
            ys = lv["y0"] + (np.arange(i0, i1) + 0.5) * h
            nxc = j1 - j0
            cands = []
            for q, (cx, cy, err, n) in fits.items():
                Fo = self.forbidden(lv, fp, q, placed, "", sl)
                Fi = self.forbidden(lv, fp, q, placed, "_in", sl)
                S = err + n * ((xs[None, :] - cx) ** 2 + (ys[:, None] - cy) ** 2)
                S[Fi] = np.inf
                mm = min(max_checks, S.size - 1)
                flat = np.argpartition(S, mm, axis=None)[:mm]
                Sf = np.where(Fo, np.inf, S)                    # the best surely legal origin: an upper bound
                flat = np.concatenate([flat, [int(np.argmin(Sf))]])
                for f in flat:
                    v = S.flat[f]
                    if np.isfinite(v):
                        ii, jj = divmod(int(f), nxc)
                        cands.append((float(v), not Fo.flat[f], q, float(xs[jj]), float(ys[ii])))
            cands.sort()
            best = None
            checks = 0
            for v, sure, q, x, y in cands:
                if not sure:
                    if checks >= max_checks:
                        continue
                    checks += 1
                if sure or self.legal(fp, x, y, q, placed):
                    cx, cy, err, n = fits[q]
                    rx, ry = self._refine(fp, q, placed, (x, y), (cx, cy))
                    best = (err + n * ((rx - cx) ** 2 + (ry - cy) ** 2), rx, ry, q)
                    break
            # provably best: every pose scoring below it lies inside the part computed (its shape too), or beyond a
            # side it shares with the board
            ok = best is not None
            if ok:
                o0, p0, o1, p1 = self._open(lv)
                inf = float("inf")
                sx0 = -inf if bx0 <= L0 and o0 == -inf else bx0
                sy0 = -inf if by0 <= M0 and p0 == -inf else by0
                sx1 = inf if bx1 >= L1 and o1 == inf else bx1
                sy1 = inf if by1 >= M1 and p1 == inf else by1
                for q, (cx, cy, err, n) in fits.items():
                    if err >= best[0]:
                        continue
                    rad = math.sqrt((best[0] - err) / n) + reach
                    if cx - rad < sx0 or cy - rad < sy0 or cx + rad > sx1 or cy + rad > sy1:
                        ok = False
            if ok or (whole and lv["full"]):
                break
            if whole:
                k += 1                         # a wider window; the crop keeps its size and grows from there
            else:
                m += 1
        return None if best is None else best[1:]

    def _open(self, lv):
        """The window's sides, a side the window shares with the board at +-infinity (nothing lies beyond it)."""
        x0, y0, x1, y1 = lv["inner"]
        bb = self.board_box or lv["inner"]
        inf = float("inf")
        return (-inf if x0 <= bb[0] else x0, -inf if y0 <= bb[1] else y0,
                inf if x1 >= bb[2] else x1, inf if y1 >= bb[3] else y1)

    def _place_ray(self, fp, fits, placed, d, forb, max_checks):
        k = 0
        while True:
            lv = self._level(k)
            h = lv["h"]
            x0, y0, x1, y1 = lv["inner"]
            ox0, oy0, ox1, oy1 = self._open(lv)
            hits = []
            bound = []                                # rays that left the window: their lowest possible objective
            for q, (cx, cy, err, n) in fits.items():
                Fo, Fi = forb(lv, q), forb(lv, q, "_in")
                checks, prev, t = 0, None, 0.0
                while True:
                    x, y = cx + d[0] * t, cy + d[1] * t
                    if not (x0 <= x <= x1 and y0 <= y <= y1):
                        if ox0 <= x <= ox1 and oy0 <= y <= oy1:      # left through a side the board extends past
                            bound.append(err + n * t * t)
                        break
                    j, i = int((x - lv["x0"]) / h), int((y - lv["y0"]) / h)
                    inside = 0 <= i < lv["ny"] and 0 <= j < lv["nx"]
                    if t == 0.0 or inside and not Fi[i, j] and checks < max_checks:
                        checks += 1
                        if self.legal(fp, x, y, q, placed):
                            rx, ry = (x, y) if prev is None else self._refine(fp, q, placed, (x, y), prev)
                            hits.append((err + n * ((rx - cx) ** 2 + (ry - cy) ** 2), rx, ry, q))
                            break
                    prev = (x, y)
                    t += 0.5 * h
            if hits and (lv["full"] or not bound or min(bound) >= min(hits)[0]):
                return min(hits)[1:]
            if lv["full"] or not bound:
                return None
            k += 1

    def cost(self, fp, x, y, rot, targets):
        import numpy as np
        return float(self.costs(fp, np.array([x]), np.array([y]), rot, targets)[0])

    def costs(self, fp, X, Y, rot, targets):
        """Proposal cost at many positions (arrays X, Y) for one rotation."""
        import numpy as np
        tot = np.zeros(len(X))
        for p in fp.pads:
            if not p.net or p.net not in targets or not targets[p.net]:
                continue
            ox, oy = transform.pad_xy(fp, p, 0.0, 0.0, rot, fp.side)
            T = np.array([t[0] for t in targets[p.net]])
            w = np.array([self.weight(fp, p, t[1]) for t in targets[p.net]])
            d = np.hypot((X + ox)[:, None] - T[None, :, 0], (Y + oy)[:, None] - T[None, :, 1]) * w[None, :]
            tot += d.min(axis=1)
        return tot

    def centre(self, fp, targets):
        """Mean of the member's targets (where its pads want to be)."""
        pts = [t[0] for p in fp.pads if p.net in targets for t in targets[p.net]
               if t[1] and (fp.uuid, p.number) in self.loop_pads]
        pts = pts or [t[0] for p in fp.pads if p.net in targets and p.net != self.info["gnd"] for t in targets[p.net]]
        if not pts:
            return fp.x, fp.y
        return sum(x for x, _ in pts) / len(pts), sum(y for _, y in pts) / len(pts)


def candidates(board, cell, info, step=0.25, radius=10.0, beam=6, per_member=5, clearance=None, spread=1.0,
               fills=None):
    """[{uuid: (x, y, rot, side)}] pose sets for the movable members, best proposal cost first, plus the human
    poses. Each member is searched within `radius` of where its targets are (plus its own size); picks of one member
    differ by >= `spread` mm or rotation, and the beam keeps states that differ by >= `spread` in some member."""
    import numpy as np
    members = _order(cell, movable(board, cell, info))
    if not members:
        return [dict()]
    if clearance is None:
        clearance = max(0.15, float(getattr(board.rules, "clearance", 0.0) or 0.0)) if board.rules else 0.2
    sc = Scene(board, cell, info, members, clearance, fills=fills)
    states = [(0.0, {}, [], {n: list(v) for n, v in sc.targets.items()})]
    for fp in members:
        nxt = []
        for cost0, poses, placed, targets in states:
            cx, cy = sc.centre(fp, targets)
            c0 = _court(fp, fp.x, fp.y, fp.rot)
            size = 0.5 * math.hypot(c0.bounds[2] - c0.bounds[0], c0.bounds[3] - c0.bounds[1]) if c0 is not None else 1
            rad = radius + size
            n = int(rad / step)
            g = np.arange(-n, n + 1) * step
            GX, GY = np.meshgrid(cx + g, cy + g)
            ok = np.hypot(GX - cx, GY - cy) <= rad
            X, Y = GX[ok], GY[ok]
            opts = []
            for r in sorted({0.0, 90.0, 180.0, 270.0, transform.norm_deg(fp.rot)}):
                C = sc.costs(fp, X, Y, r, targets)
                k = np.argsort(C)
                opts += [(float(C[q]), float(X[q]), float(Y[q]), r) for q in k]
            opts.sort()
            picked = []
            for c, x, y, r in opts:
                if any(r == r2 and math.hypot(x - x2, y - y2) < spread for _c, x2, y2, r2 in picked):
                    continue
                if sc.legal(fp, x, y, r, placed):
                    picked.append((c, x, y, r))
                    if len(picked) >= per_member:
                        break
            if sc.legal(fp, fp.x, fp.y, fp.rot, placed) and not any(
                    r == fp.rot and math.hypot(x - fp.x, y - fp.y) < 1e-6 for _c, x, y, r in picked):
                picked.append((sc.cost(fp, fp.x, fp.y, fp.rot, targets), fp.x, fp.y, fp.rot))
            for c, x, y, r in picked:
                t2 = {k2: list(v) for k2, v in targets.items()}
                for p in fp.pads:
                    if p.net:
                        t2.setdefault(p.net, []).append((transform.pad_xy(fp, p, x, y, r, fp.side), False))
                nxt.append((cost0 + c, dict(poses, **{fp.uuid: (x, y, r, fp.side)}),
                            placed + [(fp.uuid, _court(fp, x, y, r))], t2))
        nxt.sort(key=lambda s: s[0])
        keep = []
        for s in nxt:
            if all(any(math.hypot(s[1][u][0] - k[1][u][0], s[1][u][1] - k[1][u][1]) >= spread
                       or s[1][u][2] != k[1][u][2] for u in s[1]) for k in keep):
                keep.append(s)
            if len(keep) >= beam:
                break
        states = keep
    out = [s[1] for s in states]
    human = {fp.uuid: (fp.x, fp.y, fp.rot, fp.side) for fp in members}
    if human not in out:
        out.append(human)
    return out
