# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Modules and their critical copper.

A module is a physics structure of the brief (Contract 2) with its parts and the copper
that decides its physics:

| kind | copper | objective |
|---|---|---|
| cell (commutation_cell) | each board hop of the loop, on the layer nearest the reference plane; return vias at both ground terminals | loop L: hops as wide as the terminals (wider does not help, power-copper section 2), never narrower than the current needs; the switch-node hop only as wide as the current needs; return vias at the sites that minimize L |
| decap | capacitor rail pad -> IC power pin; capacitor ground pad and IC ground pin -> vias into the ground plane (or a ground track to the IC pin without a plane) | decoupling-loop L |
| crystal | XIN/XOUT: IC pin -> crystal pad, load capacitors on the shortest stubs, their ground pads into the plane | trace capacitance (pulling, ppm) |
| chain (protected connector pin) | connector pin -> protector pad -> next part, in that order; the protector's ground into the plane | surge-path L ahead of the protector |

Every hop is a GridRouter.connect call (exact KiCad clearances); via sites are quoted
with the routed-loop model (critical_physics.Loop) and the best kept. A module's physics is
quoted as spend / allocation (u) with the place terms' allocations (haslam.physics.priors, or
the Terms structure of the same id when one is given).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
from shapely.geometry import Point

from haslam.circuit.resolve import MissingValue, need
from haslam.circuit.names import GND_RE
from haslam.excite import quantity as QT
from haslam.physics import exact as EX
from haslam.physics import priors as PR
from haslam.physics.boardview import body_z

from .critical_grid import Anchor
from .critical_physics import INF, Loop, dielectric_er, heat_hazard, trace_capacitance_pf, track_width
from haslam.physics.kernels import lprime_hj


# ----------------------------------------------------------------------------- module
@dataclass
class Module:
    id: str
    kind: str                     # cell | decap | crystal | chain
    spec: dict
    parts: list                   # footprint uuids
    priority: float = 0.0
    confidence: float = 0.5
    copper: list = field(default_factory=list)      # committed Items
    hops: dict = field(default_factory=dict)        # hop key -> Route (or None when it failed)
    vias: dict = field(default_factory=dict)        # terminal key -> [(x, y, stub width)]
    physics: dict = field(default_factory=dict)     # value, unit, alloc, u, ...
    status: str = "pending"
    notes: list = field(default_factory=list)
    flags: list = field(default_factory=list)       # dicts for the report: copper the current asks more of
    hazards: list = field(default_factory=list)     # haslam.hazards schema (heat_hazard, crystal_ground_no_plane, ...)


DT_MAX_K = 10.0           # IPC-2221 temperature rise (K) of critical copper (high-current.md), opts dT_max_K


def t_amb(ctx):
    """The warmest ambient (C) the copper's heat hazards start from: the facts' requirements.thermal.T_amb_C top
    (opts T_amb_C, critical.intent_opts), else critical_physics.T_AMB_MAX_C (50 C, excite.heat's prior's top)."""
    from .critical_physics import T_AMB_MAX_C
    return float(ctx.opts.get("T_amb_C", T_AMB_MAX_C))


def dT_max(ctx, net=None):
    """The temperature rise (K) critical copper is sized for: the tightest heat.track bound of the
    intent that covers `net` (opts intent_heat, haslam.intent.uses; a stated requirements.dT_max_K when
    tighter), else opts dT_max_K (an intent's requirements.dT_max_K, critical.intent_opts), else 10 K."""
    if net is not None and ctx.opts.get("intent_heat"):
        from haslam.intent.uses import route_limit
        lim, _ = route_limit(ctx.opts, "intent_heat", net)
        if lim is not None:
            return min(float(lim), (ctx.opts.get("intent_req") or {}).get("dT_max_K", float(lim)))
    return float(ctx.opts.get("dT_max_K") or DT_MAX_K)


def _opt(ctx, key):
    """An option, falling back to haslam.route.critical.DEFAULTS (Session merges them; a bare
    Ctx does not)."""
    if key in ctx.opts:
        return ctx.opts[key]
    from .critical import DEFAULTS
    return DEFAULTS[key]


def cell_kind(mid):
    """A cell module's topology from its id ("cell:half_bridge:Q21+Q22" -> "half_bridge")."""
    return (mid.split(":") + ["", ""])[1]


def modules_from_brief(brief, kinds=("cell", "path", "decap", "rgroup", "crystal", "chain")):
    """Modules in the brief's placement order (physically decisive first). A decap of a rail
    group is the group's (its capacitors pair with the nearest group load)."""
    kmap = {"commutation_cell": "cell", "power_path": "path", "decap": "decap", "rail_group": "rgroup",
            "crystal": "crystal", "connector_chain": "chain"}
    out = []
    for s in brief.get("structures") or []:
        k = kmap.get(s.get("kind"))
        if k is None or k not in kinds:
            continue
        if k == "chain" and not s.get("protection"):
            continue
        if k == "decap" and s.get("rail_group") and "rgroup" in kinds:
            continue
        parts = list((s.get("members_ref") or {}).keys())
        out.append(Module(id=s.get("id") or f"{k}:{len(out)}", kind=k, spec=s, parts=parts,
                          priority=float(s.get("priority") or 0.0), confidence=float(s.get("confidence") or 0.5)))
    out.sort(key=lambda m: (-m.priority, m.id))
    return out


# ----------------------------------------------------------------------------- context

def pin_count(f):
    """A footprint's pins: its distinct pad numbers (an exposed pad drawn as several pads, a SOT-223's tab beside its
    pin, a THT pin on two layers are one pin; an unnumbered mounting or NPTH pad is none). Counted per pad, an EP's
    subdivisions moved a QFN into a higher pin class of the IC current prior (critical_rails.ic_current_prior)."""
    nums = {p.number for p in f.pads if p.number}
    return len(nums) or len(f.pads)

class Ctx:
    """What module routing needs: the Space, a GridRouter, the brief and board, options."""

    def __init__(self, space, router, brief, board, opts=None, terms=None):
        self.sp, self.gr, self.brief, self.board = space, router, brief, board
        self.opts = dict(opts or {})
        self.terms = terms
        self.nets = brief.get("nets") or {}
        self.parts = brief.get("parts") or {}
        gnd = {n for n, r in self.nets.items() if (r or {}).get("role") == "ground"}
        if not gnd:
            gnd = {n for n in board.nets if GND_RE.search(n.split("/")[-1] or n)}
        self.gnd = gnd
        self.fp = {f.uuid: f for f in board.footprints}
        self.log = self.opts.get("log") or (lambda *a: None)

    # ---- parts and terminals
    def side_layer(self, fp_uuid):
        f = self.fp.get(fp_uuid)
        return self.sp.cu[-1] if f is not None and f.side == "B" else self.sp.cu[0]

    def term(self, member, layers=None):
        if not member:
            return None
        pads = member[1] if len(member) > 1 else None
        if pads is None:
            return None
        return self.sp.terminal(member[0], pads, layers)

    def pad_term(self, fp_uuid, net=None, number=None):
        """Terminal of a footprint's pad on `net` (the first one) or with `number`."""
        f = self.fp.get(fp_uuid)
        if f is None:
            return None
        if number is not None:
            return self.sp.terminal(fp_uuid, [number])
        for p in f.pads:
            if p.net == net:
                return self.sp.terminal(fp_uuid, [p.number])
        return None

    def zb(self, fp_uuid):
        f = self.fp.get(fp_uuid)
        return body_z(f.lib_id, f.value) if f is not None else 0.5

    def npins(self, fp_uuid):
        f = self.fp.get(fp_uuid)
        return pin_count(f) if f is not None else 2

    def volts(self, net):
        """A net's magnitude from the brief (None for a net without volts: not a rail)."""
        r = self.nets.get(net) or {}
        v = r.get("volts")
        return QT.Magnitude.bound(float(v)) if v is not None else None

    def rail_volts(self, net, what=""):
        """A rail's magnitude, which the brief guarantees for every rail a structure names (haslam.circuit.resolve)."""
        v = self.volts(net)
        if v is None:
            raise MissingValue(f"{what or 'router'}: no volts for rail {net} in the brief (a brief bug)")
        return v

    # ---- planes
    def plane(self, layer, x, y, gnd=True, nets=None):
        """(h, plane layer, plane net) under copper on `layer` at (x, y): the nearest ground
        plane (gnd=True; the return path; `nets` the return nets when not the board's grounds:
        cell_return), else the nearest plane of any net."""
        if gnd:
            h, pl, pn = self.sp.plane_below(layer, x, y, nets=self.gnd if nets is None else nets)
            if pl is not None:
                return h, pl, pn
        return self.sp.plane_below(layer, x, y)

    def h(self, layer, plane_layer):
        if plane_layer is None:
            return INF
        return abs(self.sp.z[layer] - self.sp.z[plane_layer])

    # ---- copper
    def commit(self, m, rt, tag):
        items = []
        for i, (l, a, b) in enumerate(rt.segs):
            items.append(self.sp.add_track(rt.net, l, rt.seg_w(i), a, b, owner=(m.id, tag)))
        for (x, y) in rt.vias:
            items.append(self.sp.add_via(rt.net, x, y, owner=(m.id, tag)))
        m.copper += items
        return items

    def commit_via(self, m, net, layer, c, v, ws, tag):
        items = []
        if math.dist(c, v) > 1e-6:
            items.append(self.sp.add_track(net, layer, ws, c, v, owner=(m.id, tag)))
        items.append(self.sp.add_via(net, v[0], v[1], owner=(m.id, tag)))
        m.copper += items
        return items

    def net_copper_anchors(self, net, exclude_owner=None, connected_to=None):
        """Anchors for the committed copper of `net` (tracks, vias); with `connected_to` (a
        Terminal), only the copper connected to it (pads included)."""
        out = []
        if connected_to is not None:
            comp = self.sp.component(net, [(connected_to.geom, connected_to.layers)])
            pool = [it for it in comp if it.kind in ("track", "via", "pad")]
        else:
            pool = [it for it in self.sp.routed + self.sp.existing if it.net == net]
        for it in pool:
            if exclude_owner is not None and it.owner and it.owner[0] == exclude_owner:
                continue
            if it.kind == "track":
                out.append(Anchor(it.geom, tuple(it.layers), None, grow=it.r * 0.8, kind="track"))
            elif it.kind == "via":
                out.append(Anchor(it.geom, tuple(self.sp.cu), (it.geom.x, it.geom.y), grow=it.r * 0.8, kind="via"))
            elif it.kind == "pad" and connected_to is not None:
                out.append(Anchor(it.geom, tuple(it.layers), it.pos, kind="pad"))
        return out

    def connected(self, net, ta, tb):
        """Whether terminals ta and tb are already joined by committed copper."""
        comp = self.sp.component(net, [(ta.geom, ta.layers)])
        ids = {id(it) for it in comp}
        return any(id(it) in ids for it in tb.items)


# ----------------------------------------------------------------------------- geometry helpers
def extent_across(geom, ux, uy):
    """Width of `geom` across the unit direction (ux, uy)."""
    nx, ny = -uy, ux
    pts = _coords(geom)
    p = pts[:, 0] * nx + pts[:, 1] * ny
    return float(p.max() - p.min())


def support(geom, cx, cy, ux, uy):
    """How far `geom` reaches from (cx, cy) along the unit direction (ux, uy)."""
    pts = _coords(geom)
    return float(((pts[:, 0] - cx) * ux + (pts[:, 1] - cy) * uy).max())


def _coords(g):
    if hasattr(g, "geoms"):
        return np.vstack([_coords(x) for x in g.geoms])
    if g.geom_type == "Polygon":
        return np.asarray(g.exterior.coords)
    return np.asarray(g.coords)


def _on(t, layer):
    """A terminal's copper on `layer` (all of it for objects without per-layer copper)."""
    return t.geom_on(layer) if hasattr(t, "geom_on") else t.geom


def _centre_on(t, layer):
    """Where a stub of `layer` starts on terminal t: its centre when its copper on that
    layer holds it."""
    return t.centre_on(layer) if hasattr(t, "centre_on") else (t.x, t.y)


def anchor(t):
    """A terminal as a routing anchor: its copper per layer, and a point of it on each layer
    where a track may end (a castellated pad's SMD twin is not on the back)."""
    by = getattr(t, "by_layer", None) or None
    centres = {l: t.centre_on(l) for l in t.layers} if by else None
    return Anchor(t.geom, t.layers, (t.x, t.y), by_layer=by, centres=centres)


def width_ladder(w_hi, w_lo, n=5):
    """Widths from w_hi down to w_lo (geometric), deduplicated to whole micrometres."""
    w_hi = max(w_hi, w_lo)
    out = []
    for k in range(n):
        f = k / max(1, n - 1)
        w = w_hi * (w_lo / w_hi) ** f
        w = math.ceil(w * 1000 - 1e-6) / 1000
        if not out or abs(out[-1] - w) > 1e-6:
            out.append(w)
    return out


def route_pts(rt, start=None):
    """The polyline of a single-layer route, oriented from `start` when given."""
    if rt is None or not rt.segs:
        return []
    pts = [rt.segs[0][1]]
    for _, a, b in rt.segs:
        if math.dist(pts[-1], a) > 1e-6:
            pts.append(a)
        pts.append(b)
    if start is not None and math.dist(pts[-1], start) < math.dist(pts[0], start):
        pts = pts[::-1]
    return pts


def hop_layers(ctx, ta, tb, prefer=None):
    """Copper layers a hop between two terminals can run on, best first: common pad layers,
    the one with the nearest reference plane first (ties: the parts' side)."""
    common = [l for l in ctx.sp.cu if l in ta.layers and l in tb.layers]
    if not common:
        return []
    mx, my = (ta.x + tb.x) / 2, (ta.y + tb.y) / 2

    def key(l):
        h, _, _ = ctx.plane(l, mx, my, gnd=False)
        return (0 if l == prefer else 1, h if h != INF else 1e9, ctx.sp.cu.index(l))
    outer = [l for l in common if l in (ctx.sp.cu[0], ctx.sp.cu[-1])] or common
    return sorted(outer, key=key)


def _escape_gap(ctx, net, w, pad, layer):
    """How far a track of `net` (width w) keeps its centre from `pad` so that one track of
    the pad's net still passes between them: half its width, the escape track at its
    minimum width, and the clearance on both sides of it."""
    sp = ctx.sp
    w_p = sp.width_limits(pad.net, layer)[1]
    c = sp._pair(net, pad.net, layer)
    cc = c.track_track if c is not None else sp.max_need
    return w / 2.0 + w_p + 2.0 * cc + 0.05


ENTRY_CANDIDATES = 3      # rule-D routes quoted per module hop (the best, then without its approach at one end)


def _entry_by_physics(ctx, m, tag, net, sources, targets, w, layers, **kw):
    """A module hop's pad entries ranked by the module's own physics (quote: the loop's nH, the
    crystal's ppm), not by length: up to ENTRY_CANDIDATES rule-D routes (the router's best, then
    the best without its approach at either end) and the old entry are each committed, quoted and taken
    out; the lowest quote is kept, rule D on a tie. An acute entry (> 45 degrees) is kept only
    when nothing else routes. The old entry kept over a rule-D one counts as physics_exception
    (GridRouter.stats["entries"]); a module without a quote takes rule D. Time spent quoting:
    GridRouter.stats["quote_s"]."""
    import time as _time
    gr = ctx.gr
    if getattr(gr, "pad_entry", "centre") != "centreline":
        return gr.connect(net, sources, targets, w, layers, **kw)
    if getattr(gr, "force_old", False):            # _entry_guard's old-entry routing of the module
        return gr.connect(net, sources, targets, w, layers, entry="old", **kw)
    cands = []
    first = gr.connect(net, sources, targets, w, layers, count=False, **kw)
    if first is not None:
        cands.append(("rule", first))
        # alternatives: without the first route's approach at one end, then at the other
        seen = {tuple(first.goals)}
        for g in list(first.goals):
            if len(cands) >= ENTRY_CANDIDATES:
                break
            rt = gr.connect(net, sources, targets, w, layers, drop_goals={g}, count=False, **kw)
            if rt is not None and rt.goals and tuple(rt.goals) not in seen:
                seen.add(tuple(rt.goals))
                cands.append(("rule", rt))
    old = gr.connect(net, sources, targets, w, layers, entry="old", count=False, **kw)
    if old is not None:
        cands.append(("old", old))
    calls = len(cands) or 1
    ok = [c for c in cands if "centre_acute" not in c[1].entries] or cands
    if not ok:
        gr.count_route(None, calls)
        return None
    best = ok[0]
    if len(ok) > 1:
        t0 = _time.monotonic()
        prev = m.hops.get(tag)
        scored = []
        for i, (kind, rt) in enumerate(ok):
            items = ctx.commit(m, rt, tag) if (rt.segs or rt.vias) else []
            m.hops[tag] = rt
            v = quote(ctx, m, store=False)
            gone = {id(x) for x in items}
            ctx.sp.remove(items)
            m.copper = [x for x in m.copper if id(x) not in gone]
            scored.append((v, i, kind, rt))
        m.hops[tag] = prev
        if any(x[0] is None for x in scored):
            # the module cannot be quoted before all its hops are routed (decaps, crystals,
            # chains, rails): every candidate by the hop's own term of the same physics
            scored = [(_hop_term(ctx, m, rt, sources, targets), i, kind, rt) for _v, i, kind, rt in scored]
            gr.stats["hop_terms"] = gr.stats.get("hop_terms", 0) + 1
        gr.stats["quote_s"] = gr.stats.get("quote_s", 0.0) + _time.monotonic() - t0
        gr.stats["quoted"] = gr.stats.get("quoted", 0) + len(scored)
        valid = [x for x in scored if x[0] is not None]
        if valid:
            lo = min(x[0] for x in valid)
            # rule D wherever it is no worse than the best quote (a relative 1e-6 for float noise)
            tied = [x for x in valid if x[0] <= lo * (1 + 1e-6) + 1e-12]
            pick = min(tied, key=lambda x: (x[2] != "rule", x[1]))
            best = (pick[2], pick[3])
    kind, rt = best
    if kind == "old" and any(k == "rule" and any(not e.startswith("centre") for e in r.entries) for k, r in ok):
        rt.entries = ["physics_exception" if e.startswith("centre") else e for e in rt.entries]
    gr.count_route(rt, calls)
    return rt


MU0_NH_PER_MM = 0.4 * math.pi        # mu0 in nH/mm


def _strip_l(length, w, h):
    """Partial inductance (nH) of a microstrip of `length` and width w at height h over its
    plane (Wheeler's Z0 times the delay, er = 1: L/len = mu0 / (2 pi) ln(8h/w + w/4h) for w <= h,
    mu0 / (w/h + 1.393 + 0.667 ln(w/h + 1.444)) above)."""
    w = max(w, 1e-3)
    h = 1.6 if h in (None, INF) or h <= 0 else h
    u = w / h
    if u <= 1:
        per = MU0_NH_PER_MM / (2 * math.pi) * math.log(8 / u + u / 4)
    else:
        per = MU0_NH_PER_MM / (u + 1.393 + 0.667 * math.log(u + 1.444))
    return per * length


def _hop_term(ctx, m, rt, sources, targets):
    """The hop's own share of its module's physics, where the module is not quotable yet:
    crystals the trace capacitance its copper adds (as _crystal_value), loops (cells, paths,
    decaps, chains) the hop's inductance as loop_model draws it (terminal centre, the route,
    terminal centre; necks at their width), anything else its resistance (length / width)."""
    if rt is None or not rt.segs:
        return 0.0
    segs = [(l, a, b, rt.seg_w(i)) for i, (l, a, b) in enumerate(rt.segs)]

    def centre(anchors, q):
        for an in anchors:
            for l in an.layers:
                c = an.centre_on(l)
                if c is not None and an.geom_on(l).distance(Point(q)) < 1e-6:
                    return tuple(c)
        return None
    l0, a0 = segs[0][0], segs[0][1]
    l1, b1 = segs[-1][0], segs[-1][2]
    ca = centre(sources, a0) or centre(targets, a0)
    cb = centre(targets, b1) or centre(sources, b1)
    if ca is not None:
        segs.insert(0, (l0, ca, a0, rt.width))
    if cb is not None:
        segs.append((l1, b1, cb, rt.width))
    if m.kind == "crystal":
        C = 0.0
        for l, a, b, w in segs[1 if ca else 0:len(segs) - (1 if cb else 0)]:
            h, pl, _ = ctx.plane(l, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, gnd=False)
            er = dielectric_er(ctx.sp.cu, ctx.sp.z, ctx.sp.er, l, pl)
            C += trace_capacitance_pf(math.dist(a, b), w, h if h != INF else ctx.sp.thickness, er)
        return C
    if m.kind in ("cell", "path", "decap", "chain"):
        out = 0.0
        R = cell_return(ctx, m.spec) if m.kind == "cell" else None
        for l, a, b, w in segs:
            h, _pl, _pn = ctx.plane(l, (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, gnd=True, nets=R)
            out += _strip_l(math.dist(a, b), w, h)
        return out
    return sum(math.dist(a, b) / max(w, 1e-3) for _l, a, b, w in segs)


def route_hop(ctx, m, tag, net, sources, targets, widths, layers, via=False, via_cost=None, layer_factor=None,
              max_len=None, optional=False):
    """Try each width (widest first) on the given layers; commit and return the first route
    (none longer than `max_len`) that walls off no other net's pin (GridRouter.boxes_in). A
    route that does is retried with a keep-out around those pins; when no width avoids it,
    the first such route is kept, unless the hop is `optional` (the plane or the general
    router can carry it): then nothing is."""
    fallback = None
    for w in widths:
        w = ctx.sp.clamp_width(net, layers[0], w)
        avoid = []
        for _ in range(3):
            rt = _entry_by_physics(ctx, m, tag, net, sources, targets, w, layers, via=via, via_cost=via_cost,
                                   layer_factor=layer_factor, max_len=max_len, avoid=avoid)
            if rt is None:
                break
            boxed = ctx.gr.boxes_in(rt) if ctx.opts.get("keep_escapes", True) else []
            if not boxed:
                if rt.segs or rt.vias:
                    ctx.commit(m, rt, tag)
                m.hops[tag] = rt
                return rt
            fallback = fallback or rt
            avoid = avoid + [(it.geom, _escape_gap(ctx, net, w, it, l), l) for it, l in boxed]
    if fallback is not None and optional:
        m.notes.append(f"{tag}: every route walls off a pin of another net; left out")
        m.hops[tag] = None
        return None
    if fallback is not None and m.kind == "cell" and not _opt(ctx, "cell_wall_fallback"):
        # the hot-loop stage: a locked hop that walls a pin in is a lost connection the
        # general router cannot win back; the caller tries its other layers and widths, then leaves the hop open
        m.notes.append(f"{tag}: every route walls off a pin of another net; not laid")
        m.hops[tag] = None
        return None
    if fallback is not None:
        m.notes.append(f"{tag}: walls off a pin of another net (no alternative)")
        if fallback.segs or fallback.vias:
            ctx.commit(m, fallback, tag)
        m.hops[tag] = fallback
        return fallback
    m.hops[tag] = None
    return None


# ----------------------------------------------------------------------------- vias into a plane
def via_candidates(ctx, t, layer, net, plane_layer, toward=None, n_dirs=24, gaps=(0.0, 0.1, 0.25, 0.5),
                   in_pad=False, max_n=10):
    """Legal sites for a via of `net` beside terminal t (stub on `layer`) that land inside
    a zone of `net` on `plane_layer`: [(x, y, stub width, distance to `toward`)]."""
    sp = ctx.sp
    D, d = sp.via_size(net)
    rv = D / 2.0
    tg = _on(t, layer)                       # the pad's copper on the stub's layer
    c = _centre_on(t, layer)
    out = []
    zone_margin = rv + 0.15
    for k in range(n_dirs):
        th = 2 * math.pi * k / n_dirs
        ux, uy = math.cos(th), math.sin(th)
        s = support(tg, c[0], c[1], ux, uy)
        for g in gaps:
            r = s + rv + g
            v = (c[0] + r * ux, c[1] + r * uy)
            if plane_layer is not None and not sp.zone_covers(net, plane_layer, v[0], v[1], margin=zone_margin):
                continue
            if sp.via_violations(net, v[0], v[1], first=True):
                continue
            if ctx.gr.escapes and ctx.gr.escape_hit(net, Point(v), rv):
                continue
            ws = sp.clamp_width(net, layer, min(D, max(extent_across(tg, ux, uy), 0.1)))
            if sp.track_violations(net, layer, ws, c, v, first=True):
                ws2 = sp.clamp_width(net, layer, sp.width_limits(net, layer)[1])
                if ws2 >= ws or sp.track_violations(net, layer, ws2, c, v, first=True):
                    continue
                ws = ws2
            dist = math.dist(v, toward) if toward is not None else 0.0
            out.append((v[0], v[1], ws, dist))
            break
    if in_pad:
        # vias inside a large pad (exposed thermal pads): a grid over the pad shrunk by the via radius
        inner = tg.buffer(-rv - 0.05)
        if not inner.is_empty:
            x0, y0, x1, y1 = inner.bounds
            step = max(D + (sp.settings.get("hole_to_hole") or 0.25), 1.0)
            xs = np.arange(x0, x1 + 1e-9, step) if x1 - x0 > step else [0.5 * (x0 + x1)]
            ys = np.arange(y0, y1 + 1e-9, step) if y1 - y0 > step else [0.5 * (y0 + y1)]
            saved = sp.via_in_pad
            sp.via_in_pad = True
            try:
                for x in xs:
                    for y in ys:
                        if not inner.contains(Point(x, y)):
                            continue
                        if plane_layer is not None and not sp.zone_covers(net, plane_layer, x, y, margin=zone_margin):
                            continue
                        if sp.via_violations(net, x, y, first=True):
                            continue
                        dist = math.dist((x, y), toward) if toward is not None else 0.0
                        out.append((float(x), float(y), 0.0, dist))
            finally:
                sp.via_in_pad = saved
    out.sort(key=lambda v: v[3])
    return out[:max_n]


def _plane_ok(ctx, net, layer):
    """Whether `net` has a zone on `layer`."""
    return any(l == layer for l, _ in ctx.sp.zones_of(net))


# ----------------------------------------------------------------------------- cells
def _hop_net(ta, tb):
    return ta.net if ta.net == tb.net else None


def _excite_current(s):
    """The current a loop's copper is sized for: the upper bound of the brief's excitation
    interval when it states one (a power path's I_belief), else its value (the brief resolves it)."""
    ex = s.get("excite") or {}
    # a cell's stated interval is where haslam.intent.facts.apply writes it (excite.interval.I); I_belief is a power
    # path's. Reading only I_belief, every cell's copper was sized for its typical current (the geometric mean of the
    # facts' [0.3, 1.0]: 0.55 A, not 1 A) wherever the router had no intent of its own (_intent_current)
    iv = (ex.get("interval") or {}).get("I") or (ex.get("I_belief") or {}).get("interval") or []
    if len(iv) == 2 and max(iv):
        return float(max(iv))
    return float(need(ex, "I", s.get("id")))


def _intent_cell(ctx, m):
    """The intent's cells.<id> entry (opts intent: a haslam.intent/1 document or its facts), or {}."""
    intent = ctx.opts.get("intent") or None
    if not isinstance(intent, dict):
        return {}
    facts = intent.get("facts") if intent.get("schema") == "haslam.intent/1" else intent
    cs = (facts or {}).get("cells") or {}
    sid = m.id if m.id in cs else f"cell:{m.id}"
    # the controller's part facts apply to every cell it controls (haslam.intent.facts.apply), the cell's own win
    from haslam.excite.params import cell_facts
    ref = (((ctx.brief or {}).get("parts") or {}).get(m.spec.get("controller")) or {}).get("ref")
    return ((cell_facts(facts, sid, ref) or {}).get("cells") or {}).get(sid) or {}


def _signed_volts(ctx, net):
    """A rail's voltage with its sign, from the brief's nets; else ctx.volts (a magnitude, from the name)."""
    v = ((getattr(ctx, "nets", None) or {}).get(net) or {}).get("volts")
    try:
        return float(v) if v else ctx.volts(net or "")
    except (TypeError, ValueError):
        return ctx.volts(net or "")


def _intent_converter(ctx, m):
    """The cell's commutated current and duty from the intent's cells.<id> (haslam.physics.converter.from_intent, as
    haslam.excite.params.cell reads it: I_switch_A, else I_A, else I_out_A through the cell's topology at the
    intent's or the rails' voltages), or None when the intent states no current."""
    from haslam.physics import converter as CV
    cell = _intent_cell(ctx, m)
    if not cell:
        return None
    s = m.spec
    cls = s.get("class") or ""
    # the rails' signed voltages where the brief has them (ctx.volts is a magnitude): their signs tell an
    # inverting stage (12 V -> -5 V) from a buck (haslam.physics.converter.topology_of)
    v = lambda k: _signed_volts(ctx, s.get(k)) if s.get(k) else None
    if cls == "boost":
        vi, vo = v("vin"), v("rail")
    else:
        vi, vo = v("rail"), v("vout")
    if s.get("topology") == "buck_boost_4switch":
        sib = next((x for x in ctx.brief.get("structures") or [] if x.get("topology") == "buck_boost_4switch"
                    and x.get("id") != s.get("id") and x.get("controller") == s.get("controller")), {})
        so = _signed_volts(ctx, sib.get("rail")) if sib.get("rail") else None
        vi, vo = (v("rail"), so) if cls == "buck" else (so, v("rail"))
    top, leg = CV.topology_of(cls, s, vo, vi)
    # the rail's efficiency, as haslam.excite.params.cell passes it (a boost's input current I_out V_out / (V_in eta)
    # at the class 0.8 instead of a stated 0.6 sized its copper for 25 % less than the evaluator prices)
    from haslam.excite.beliefs import intent_value
    intent = ctx.opts.get("intent") or {}
    facts = intent.get("facts") if isinstance(intent, dict) and intent.get("schema") == "haslam.intent/1" else intent
    eta_n = intent_value(facts if isinstance(facts, dict) else {}, "nets",
                         s.get("vout") or (s.get("rail") if cls == "boost" else None) or "", "eta")
    try:
        return CV.from_intent(cell, top, leg, vi, vo, eta_n)
    except (TypeError, ValueError, ZeroDivisionError):
        return None


def _intent_current(ctx, m):
    """The current a cell's copper is sized for when the intent states it: the upper end of its commutated
    current (_intent_converter: a boost's input current, not its output; the brief's own estimate, 0.6 x an
    inductor rating, can be several times what the board carries: bq25306's 4.7 A against the intent's
    0.3-1 A). None without one."""
    cc = _intent_converter(ctx, m)
    if cc is None:
        return None
    if cc.I[2] <= 0 and cc.I_L:              # a static 4-switch leg: its closed switch still carries I_L, as DC
        return float(cc.I_L[2])
    return float(cc.I[2])


def cell_return(ctx, spec):
    """The nets a cell's loop returns through (its return plane, its ground hop, its return vias): the board's
    grounds, except for an inverting cell whose input capacitor returns to its negative rail (`ret`, TI SLVA721's
    placement): that rail's copper. Every other cell keeps the board's grounds exactly as before."""
    from haslam.circuit.structures import loops_of
    ret = loops_of(spec)[0][2]
    if spec.get("class") == "inverting" and ret and ret not in ctx.gnd:
        return {ret}
    return ctx.gnd


def plane_src(ctx, spec, pl, pn):
    """Where a cell's reference plane came from: its return net's copper ('return'), another net's plane (the
    stand-in a cell without its own plane gets, as a buck without a ground plane does) or none."""
    return None if pl is None else ("return" if pn in cell_return(ctx, spec) else "other")


def route_cell(ctx, m):
    s = m.spec
    R = cell_return(ctx, s)
    loop = s.get("loop") or []
    T = [ctx.term(mem) for mem in loop]
    if len(T) < 3 or any(t is None for t in T):
        m.status = "skipped"
        m.notes.append("loop terminals not found")
        return m
    n = len(T)
    I = _intent_current(ctx, m)
    if I is None:
        I = _excite_current(s)
    sw = s.get("sw")
    m.spec["_T"] = T
    side = ctx.side_layer(T[0].fp)
    hops = []
    for k in range(n):
        ta, tb = T[k], T[(k + 1) % n]
        if ta.fp == tb.fp:
            continue
        net = _hop_net(ta, tb)
        if net is None:
            m.notes.append(f"hop {k}: nets differ ({ta.net} / {tb.net})")
            continue
        hops.append((k, ta, tb, net))
    # forward hops first, the ground hop last (its return may also go through the plane)
    hops.sort(key=lambda h: (h[3] in R, h[0]))
    ok = 0
    gaps, plane_hops = [], []       # the loop's hops this stage leaves open (cell_gaps)
    for k, ta, tb, net in hops:
        layers = hop_layers(ctx, ta, tb, prefer=side)
        if not layers:
            m.notes.append(f"hop {k}: no common copper layer")
            gaps.append(f"hop {k} ({net}): no common copper layer")
            continue
        L0 = layers[0]
        ux, uy = tb.x - ta.x, tb.y - ta.y
        d = math.hypot(ux, uy) or 1.0
        ux, uy = ux / d, uy / d
        a = min(extent_across(ta.geom, ux, uy), extent_across(tb.geom, ux, uy))
        w_ipc = track_width(I, dT=dT_max(ctx, net), t_mm=ctx.sp.tcu.get(L0, 0.035))
        mn, opt, mx = ctx.sp.width_limits(net, L0)
        cap = max(a, float(ctx.opts.get("rail_max_mm", 3.0)))
        w_cur = min(w_ipc, cap)             # 100 A of FETs: pours, not tracks
        if w_ipc > cap + 1e-9:
            m.notes.append(f"hop {k} ({net}): IPC-2221 needs {w_ipc:.2f} mm for {I:.2f} A; capped at {cap:g} mm "
                           f"(rail_max_mm): a pour, not a track")
            m.flags.append(dict(flag="rail_max_cap", hop=k, net=net, I_A=round(I, 3), ipc_mm=round(w_ipc, 3),
                                cap_mm=cap))
        # the floor: never below IPC-2221 for the cell current (critical-net-routing.md), nor the class
        floor = max(mn, w_cur)
        if mx is not None and floor > mx + 1e-9:
            m.notes.append(f"hop {k} ({net}): IPC width {floor:.2f} mm exceeds the class maximum {mx:g} mm")
            m.flags.append(dict(flag="class_max_below_ipc", hop=k, net=net, ipc_mm=round(floor, 3), max_mm=mx))
        if net == sw:
            hi = max(w_cur, opt)            # the switch node: as narrow as the current allows
        else:
            hi = max(a, w_cur, opt)         # terminal width (wider gains nothing)
        if ctx.opts.get("rail_over_cap") and w_ipc > cap:
            hi = max(hi, w_ipc)             # A/B arm (decide C2): the IPC width first, the cap the floor
        widths = sorted(set(round(w, 4) for w in width_ladder(hi, floor, 5)), reverse=True)
        mimic = bool(ctx.opts.get("cell_mimic_router"))
        if mimic:
            # the general router's way (Session.ref_quote): the class width, any layer, vias cheap
            widths = [round(max(opt, mn), 4)]
        # a ground hop over its own plane has the vias as its return: a detour on the surface
        # buys nothing, so it is routed only when it stays short
        max_len = None
        if net in R:
            h_, pl_, pn_ = ctx.plane(L0, (ta.x + tb.x) / 2, (ta.y + tb.y) / 2, gnd=True, nets=R)
            if pl_ is not None and pn_ == net:
                max_len = 1.5 * d + 1.0
                if R is not ctx.gnd:
                    # a return net that is no ground (an inverter's -Vout) closes its loop through its plane only by
                    # vias at both ends: with no legal via site at one of them, a locked surface return would be the
                    # loop's whole return path (hv-probe's U21: 10.3 mm round its parts, 3.56 nH against the 2.05 nH
                    # the general router made with three vias into the -10V plane). The hop is left to the general
                    # router, which may reach the plane where this stage could not.
                    lay = side if side in ta.layers else ta.layers[0]
                    bad = [t for t in (ta, tb) if not via_candidates(ctx, t, lay, net, pl_, max_n=4)]
                    if bad:
                        refs_ = ", ".join(f"{getattr(ctx.fp.get(t.fp), 'ref', t.fp)}.{t.pad}" for t in bad)
                        m.notes.append(f"hop {k} ({net}): no legal return-via site at {refs_}; left to the general router")
                        m.spec.setdefault("_left", []).append(k)
                        gaps.append(f"hop {k} ({net}): return left to the general router (no via site at {refs_})")
                        continue
        m.spec.setdefault("_floor", {})[f"hop{k}"] = max(mn, w_cur)    # what the current needs: trim_widths' floor
        if mimic:
            rt = route_hop(ctx, m, f"hop{k}", net, [anchor(ta)], [anchor(tb)], widths, list(ctx.sp.cu), via=True,
                           via_cost=1.0, max_len=max_len, optional=max_len is not None)
        else:
            rt = route_hop(ctx, m, f"hop{k}", net, [anchor(ta)], [anchor(tb)], widths, [L0], via=False,
                           max_len=max_len, optional=max_len is not None)
        if rt is None and max_len is not None:
            m.notes.append(f"hop {k} ({net}): returns through the plane")
            plane_hops.append((k, net))
            continue
        if rt is None and len(ctx.sp.cu) > 1:
            outer = [ctx.sp.cu[0], ctx.sp.cu[-1]]
            rt = route_hop(ctx, m, f"hop{k}", net, [anchor(ta)], [anchor(tb)], widths[-3:], outer, via=True,
                           via_cost=4.0)
        narrowed = None
        if rt is None and not mimic and _opt(ctx, "cell_widest_fit") and floor > mn + 1e-6:
            # no room at the width the current asks: the widest width that fits, down to the class minimum,
            # rather than the bridge's class width (bq25306: a 1.7 mm VIN hop with no room went to Freerouting
            # at 0.2 mm). The shortfall stays a heat hazard below (copper_below_ipc_width).
            below = [w for w in sorted(set(round(w, 4) for w in width_ladder(floor, max(mn, 1e-3), 6)), reverse=True)
                     if w < floor - 1e-6]
            rt = route_hop(ctx, m, f"hop{k}", net, [anchor(ta)], [anchor(tb)], below, [L0], via=False)
            if rt is None and len(ctx.sp.cu) > 1:
                rt = route_hop(ctx, m, f"hop{k}", net, [anchor(ta)], [anchor(tb)], below[-3:],
                               [ctx.sp.cu[0], ctx.sp.cu[-1]], via=True, via_cost=4.0)
            if rt is not None:
                narrowed = rt.width
                m.notes.append(f"hop {k} ({net}): no room at {floor:.2f} mm; widest fit {rt.width:.2f} mm")
                m.flags.append(dict(flag="widest_fit", hop=k, net=net, floor_mm=round(floor, 3),
                                    width_mm=round(rt.width, 3)))
                m.spec.setdefault("_floor", {})[f"hop{k}"] = rt.width     # trim_widths keeps it
        t_l0 = ctx.sp.tcu.get(L0, 0.035)
        refs = [getattr(ctx.fp.get(t_.fp), "ref", t_.fp) for t_ in (ta, tb)]
        where = f"{m.id} hop {k} ({refs[0]} to {refs[1]})"
        if rt is not None:
            ok += 1
            t_min = min((ctx.sp.tcu.get(l_, 0.035) for l_, _, _ in rt.segs), default=t_l0)
            hz = heat_hazard("copper_below_ipc_width", I, rt.width, t_min, dT_max(ctx, net), [net], t_amb=t_amb(ctx), where=where,
                             w_ipc=track_width(I, dT=dT_max(ctx, net), t_mm=t_min))
        else:
            m.notes.append(f"hop {k} ({net}): no room at its IPC-2221 width {floor:.2f} mm for {I:.2f} A; "
                           f"left to the bridge")
            gaps.append(f"hop {k} ({net}): not laid")
            m.flags.append(dict(flag="ipc_floor_unroutable", hop=k, net=net, I_A=round(I, 3),
                                floor_mm=round(floor, 3)))
            hz = heat_hazard("rail_left_narrow", I, max(opt, mn), t_l0, dT_max(ctx, net), [net], t_amb=t_amb(ctx),
                             where=where + " (left to the bridge at the class width)", w_ipc=w_ipc)
        if hz is not None:
            m.hazards.append(hz)
    # return vias at the ground terminals of the loop
    _return_vias(ctx, m, T, side)
    if _opt(ctx, "cell_via_array"):
        _via_array(ctx, m, T, side)
    if plane_hops and not any(m.vias.values()) and "no legal return-via site" in m.notes:
        # a return left to the plane with no via into it at either end: nothing this stage laid closes the loop
        gaps += [f"hop {k} ({net}): returns through the plane, but no legal return-via site" for k, net in plane_hops]
    m.spec["_gaps"] = gaps
    m.status = "routed" if ok == len(hops) else ("partial" if ok else "failed")
    quote(ctx, m)
    return m


def cell_gaps(m):
    """The hops of a routed cell's loop that the stage left open (route_cell): a hop with no common copper layer, one
    with no room (or walled in) left to the bridge, an inverter's return left to the general router, a return left
    to the plane with no legal via site. [] for a closed loop, and for one whose only open hop is a ground hop
    returning through its plane by the stage's vias (nekoink U3)."""
    return list((m.spec or {}).get("_gaps") or [])


def _ground_hop(ctx, T, nets=None):
    """The loop's return hop: two parts' terminals on one return net (`nets`, default the board's grounds)."""
    nets = ctx.gnd if nets is None else nets
    n = len(T)
    for k in range(n):
        ta, tb = T[k], T[(k + 1) % n]
        if ta.fp != tb.fp and ta.net == tb.net and ta.net in nets:
            return k
    return None


def _return_vias(ctx, m, T, side, max_pairs=None):
    """Vias at both ground terminals of the loop into the ground plane, at the sites that
    minimize the routed loop inductance (greedy, pairs first, then single additions)."""
    R = cell_return(ctx, m.spec)
    k = _ground_hop(ctx, T, R)
    if k is None:
        return
    ta, tb = T[k], T[(k + 1) % len(T)]
    net = ta.net
    cx = sum(t.x for t in T) / len(T)
    cy = sum(t.y for t in T) / len(T)
    layer = side if side in ta.layers else ta.layers[0]
    h, pl, pn = ctx.plane(layer, cx, cy, gnd=True, nets=R)
    if pl is None or pn != net:
        return
    I = _intent_current(ctx, m) or float(need(m.spec.get("excite"), "I", m.spec.get("id")))
    n_max = max_pairs or int(min(4, max(2, math.ceil(I))))
    ca = via_candidates(ctx, ta, layer, net, pl, toward=(tb.x, tb.y), in_pad=_is_thermal_pad(ta))
    cb = via_candidates(ctx, tb, layer, net, pl, toward=(ta.x, ta.y), in_pad=_is_thermal_pad(tb))
    if not ca or not cb:
        m.notes.append("no legal return-via site")
        return
    key_a, key_b = f"via:{ta.fp}:{ta.pad}", f"via:{tb.fp}:{tb.pad}"
    m.vias.setdefault(key_a, [])
    m.vias.setdefault(key_b, [])
    base = quote(ctx, m, store=False)
    cands = []
    for va in ca[:6]:
        for vb in cb[:6]:
            if math.dist(va[:2], vb[:2]) < ctx.sp.same_net_via_pitch(net):
                continue
            m.vias[key_a] = [va]
            m.vias[key_b] = [vb]
            q = quote(ctx, m, store=False)
            if q is not None:
                cands.append((q, va, vb))

    def requote(c):         # --physics-fidelity multi: the fast top K re-scored by PEEC
        m.vias[key_a], m.vias[key_b] = [c[1]], [c[2]]
        return quote(ctx, m, store=False)
    best = EX.pick(cands, requote, what="cell return vias")
    # the acceptance tests compare values in the fidelity the choice was made in (multi: PEEC;
    # EX.decision_value), not the chosen candidate's PEEC rank against a closed-form threshold
    cur = EX.decision_value(best[0], lambda: requote(best)) if best is not None else None
    m.vias[key_a], m.vias[key_b] = [], []
    if base is not None:
        base = EX.decision_value(base, lambda: quote(ctx, m, store=False))
    if best is None or (base is not None and cur >= base * 0.995):
        return
    _commit_vias(ctx, m, net, layer, ta, [best[1]], key_a)
    _commit_vias(ctx, m, net, layer, tb, [best[2]], key_b)
    # more vias while each one buys at least 2 %
    def requote_more(c):
        m.vias[c[2]].append(c[3])
        try:
            return quote(ctx, m, store=False)
        finally:
            m.vias[c[2]].pop()
    for _ in range(2 * (n_max - 1)):
        cands = []
        for t, key, other in ((ta, key_a, tb), (tb, key_b, ta)):
            for v in via_candidates(ctx, t, layer, net, pl, toward=(other.x, other.y), in_pad=_is_thermal_pad(t))[:6]:
                m.vias[key].append(v)
                q = quote(ctx, m, store=False)
                m.vias[key].pop()
                if q is not None:
                    cands.append((q, t, key, v))
        gain = EX.pick(cands, requote_more, what="cell extra vias")
        if gain is None:
            break
        g = EX.decision_value(gain[0], lambda: requote_more(gain))
        if not g < cur * 0.98:
            break
        _commit_vias(ctx, m, net, layer, gain[1], [gain[3]], gain[2])
        cur = g


VIA_ARRAY_GAIN = 0.01      # an array via beyond the count the current needs must cut the cell's cost this much


def _via_array(ctx, m, T, side):
    """Return-via arrays at the cell's two ground terminals (the input capacitor's ground pad and the
    IC's PGND / exposed pad; haslam-hot-loops R4, practice X6): each terminal gets at least
    max(ceil(I), vias_needed(I)) vias (>= 1 via per amp, SLYT614 and AN065; IPC barrel ampacity), and
    more while each further via cuts the cell's quote (watts or nH, as the cell is priced) by
    VIA_ARRAY_GAIN, at most opts via_array_max per terminal. Sites come from via_candidates (exactly
    legal, landing in the plane), never inside the strip between the two ground terminals (the
    hull of their copper: the CIN-IC path, SLYT614), except vias in a thermal pad; at each step the
    site with the lowest quote is taken, so the array spreads (mutual inductance falls with pitch,
    pdn-and-commutation.md section 2). Committed vias are re-checked against all copper so far.
    A terminal left below the count its current needs gets vias_below_current (via_hazard)."""
    from shapely.geometry import Point as _Pt
    from .critical_physics import T_PLATE, vias_needed, via_hazard
    R = cell_return(ctx, m.spec)
    k = _ground_hop(ctx, T, R)
    if k is None:
        return 0
    ta, tb = T[k], T[(k + 1) % len(T)]
    net = ta.net
    cx = sum(t.x for t in T) / len(T)
    cy = sum(t.y for t in T) / len(T)
    layer = side if side in ta.layers else ta.layers[0]
    h, pl, pn = ctx.plane(layer, cx, cy, gnd=True, nets=R)
    if pl is None or pn != net:
        return 0
    I = _intent_current(ctx, m)
    if I is None:
        I = _excite_current(m.spec)
    D, drill = ctx.sp.via_size(net)
    plating = float(_opt(ctx, "via_plating_mm") or 0.0) or T_PLATE
    per_via = float(_opt(ctx, "via_A") or 0.0) or None
    need = vias_needed(I, drill, plating=plating, dT=dT_max(ctx, net), per_via_a=per_via)
    need = max(need, int(math.ceil(I - 1e-9)))
    cap = int(_opt(ctx, "via_array_max") or 8)
    need = min(need, cap)
    strip = ta.geom.union(tb.geom).convex_hull
    pitch = max(ctx.sp.same_net_via_pitch(net), D + 0.05)
    keys = {id(ta): f"via:{ta.fp}:{ta.pad}", id(tb): f"via:{tb.fp}:{tb.pad}"}
    for key in keys.values():
        m.vias.setdefault(key, [])
    cur = quote(ctx, m, store=False)
    added = 0

    # the fan-out lanes of multi-pin parts' other-net pins stay free: an array via keeps one escape track
    # (and its clearances) from each of them (bq25306: 6 array vias round the QFN left Freerouting 11 opens)
    lanes = [(it, _escape_gap(ctx, net, 0.0, it, layer)) for it in ctx.sp.pads
             if it.kind == "pad" and it.net and it.net != net and layer in it.layers
             and len(ctx.sp.pads_by_fp.get(it.fp, [])) > 3 and it.geom.distance(strip) < 3.0]

    def sites(t):
        th = _is_thermal_pad(t)
        out = []
        for v in via_candidates(ctx, t, layer, net, pl, toward=None, n_dirs=36,
                                gaps=(0.0, 0.1, 0.25, 0.5, 0.8, 1.2), in_pad=th, max_n=80):
            p = _Pt(v[0], v[1])
            in_pad = v[2] <= 0
            if not in_pad and strip.contains(p):
                continue
            if not in_pad and any(pd.geom.distance(p) < D / 2 + gap for pd, gap in lanes):
                continue
            mine = [q for key in keys.values() for q in m.vias.get(key, [])]
            if any(math.dist(v[:2], q[:2]) < pitch for q in mine):
                continue
            out.append(v)
        return out
    for t in (ta, tb):
        key = keys[id(t)]
        while len(m.vias[key]) < cap:
            cands = []
            for v in sites(t)[:24]:
                m.vias[key].append(v)
                q = quote(ctx, m, store=False)
                m.vias[key].pop()
                if q is not None:
                    cands.append((q, v))
            if not cands:
                break
            q, v = min(cands, key=lambda c: c[0])
            forced = len(m.vias[key]) < need
            if not forced and (cur is None or q > cur * (1.0 - VIA_ARRAY_GAIN)):
                break
            if not _commit_vias(ctx, m, net, layer, t, [v], key):
                break
            cur = q
            added += 1
            m.spec.setdefault("_array_vias", []).append(tuple(v[:3]))
        n = len(m.vias[key])
        if n < need:
            ref = getattr(ctx.fp.get(t.fp), "ref", t.fp)
            hz = via_hazard(I, n, need, drill, plating, dT_max(ctx, net), [ref, net], t_amb=t_amb(ctx),
                            where=f"{m.id} return vias at {ref} pad {t.pad}", per_via_a=per_via)
            if hz is not None:
                m.hazards.append(hz)
    if added:
        m.notes.append(f"return-via array: {added} via(s) added")
    return added


def _commit_vias(ctx, m, net, layer, t, vias, key):
    """Commit vias (with their stubs from the pad centre), each re-checked against the
    copper committed so far (candidates are found before any of them is placed)."""
    n = 0
    sp = ctx.sp
    for (x, y, ws, _) in vias:
        w = ws if ws > 0 else sp.width_limits(net, layer)[1]
        saved = sp.via_in_pad
        sp.via_in_pad = saved or ws <= 0          # ws 0: a via inside a thermal pad
        try:
            bad = sp.via_violations(net, x, y, first=True)
        finally:
            sp.via_in_pad = saved
        if bad:
            continue
        c = _centre_on(t, layer)
        if ws > 0 and math.dist(c, (x, y)) > 1e-6 and sp.track_violations(net, layer, w, c, (x, y), first=True):
            continue
        ctx.commit_via(m, net, layer, c, (x, y), w, key) if ws > 0 else \
            ctx.commit_via(m, net, layer, (x, y), (x, y), w, key)
        m.vias.setdefault(key, []).append((x, y, ws, 0.0))
        n += 1
    return n


def _is_thermal_pad(t):
    """A large pad (exposed or thermal pad, > 4 mm^2) where vias in the pad are customary."""
    return t.geom.area > 4.0 and t.width > 1.5


# ----------------------------------------------------------------------------- loop models
def _hop_into(lp, ctx, rt, a, b, w_default, h, el="A"):
    """The routed path of a hop from terminal a to b as strips (straight when unrouted)."""
    if rt is not None and rt.segs:
        layers = {s[0] for s in rt.segs}
        if len(layers) == 1:
            pts = route_pts(rt, start=(a.x, a.y))
            pts = [(a.x, a.y)] + pts + [(b.x, b.y)]
            lp.path(pts, rt.width, h, el)
            return
        # multi-layer hop: its strips at the starting layer's plane height (an approximation;
        # critical_recheck measures each layer at its own height)
        for l, p0, p1 in rt.segs:
            lp.strip(p0, p1, rt.width, h, el)
        return
    lp.strip((a.x, a.y), (b.x, b.y), w_default, h, el)


def loop_model(ctx, m, T, h, gnd_k=None, vias_by_key=None, hops=None):
    """The routed loop of a chain of terminals (cells, decaps): bodies inside parts, routed
    hops between them (`hops`, default m.hops; a missing hop is straight), and for the
    ground hop the surface track and the vias at its two ends as parallel paths through the
    plane."""
    lp = Loop()
    n = len(T)
    for t in T:
        lp.pad((t.x, t.y), getattr(t, "geom", None))
    vias_by_key = vias_by_key if vias_by_key is not None else m.vias
    hops = m.hops if hops is None else hops
    for k in range(n):
        ta, tb = T[k], T[(k + 1) % n]
        if ta.fp == tb.fp:
            npins = ctx.npins(ta.fp)
            wb = 0.3 if npins > 4 else max(min(ta.width, tb.width), 0.2)
            lp.body((ta.x, ta.y), (tb.x, tb.y), h, ctx.zb(ta.fp), wb)
            continue
        rt = hops.get(f"hop{k}")
        wdef = max(min(ta.width, tb.width), 0.25)
        if k == gnd_k and h != INF:
            va = vias_by_key.get(f"via:{ta.fp}:{ta.pad}") or []
            vb = vias_by_key.get(f"via:{tb.fp}:{tb.pad}") or []
            if va and vb:
                D, dr = ctx.sp.via_size(ta.net)
                rv = D / 2
                ka, kb = {}, {}
                for i, (x, y, ws, _) in enumerate(va):
                    e = f"va{i}"
                    lp.strip((ta.x, ta.y), (x, y), max(ws, D), h, e)
                    lp.vert(x, y, h, 0.0, rv, e, drill=dr)
                    ka[e] = 1.0
                for j, (x, y, ws, _) in enumerate(vb):
                    e = f"vb{j}"
                    lp.vert(x, y, 0.0, h, rv, e, drill=dr)
                    lp.strip((x, y), (tb.x, tb.y), max(ws, D), h, e)
                    kb[e] = 1.0
                if rt is not None and rt.segs:
                    _hop_into(lp, ctx, rt, ta, tb, wdef, h, "lat")
                    ka["lat"] = 1.0
                    kb["lat"] = 1.0
                lp.kcl(ka)
                lp.kcl(kb)
                continue
        _hop_into(lp, ctx, rt, ta, tb, wdef, h, "A")
    return lp


def quote(ctx, m, store=True):
    """The module's routed physics value (nH for loops, ppm for crystals); with store, also
    m.physics with the allocation and utilization."""
    try:
        if m.kind in ("cell", "path"):
            val, extra = _cell_value(ctx, m)
        elif m.kind == "decap":
            val, extra = _decap_value(ctx, m)
        elif m.kind == "crystal":
            val, extra = _crystal_value(ctx, m)
        elif m.kind == "chain":
            val, extra = _chain_value(ctx, m)
        else:
            return None
    except Exception as e:  # noqa: BLE001 - a quote must never kill routing
        m.notes.append(f"quote failed: {type(e).__name__}: {e}")
        return None
    if val is not None and not (math.isfinite(val) and val > 0):
        m.notes.append(f"quote rejected: {val}")
        return None
    if store and val is not None:
        alloc = m.spec.pop("_alloc", None) if m.kind == "decap" else None
        alloc = alloc or allocation(ctx, m)
        m.physics = dict(value=round(val, 4), unit=alloc.unit, alloc=round(alloc.value, 4),
                         u=round(val / alloc.value, 4) if alloc.value > 0 else None, basis=alloc.basis, **extra)
    if val is not None and m.kind == "cell" and _opt(ctx, "cell_price") == "W" and extra.get("W"):
        # the cell priced in watts (haslam-hot-loops R2): what its copper costs, L and R together
        return float(extra["W"])
    return val


def cell_operating(ctx, m):
    """(I in A, f_sw in Hz, D) a cell's watts are priced at, with their basis, as the evaluator's
    parameters read them (haslam.excite.params.cell, typical values): the intent's cells.<id> values
    (opts intent, a haslam.intent/1 document or its facts) where it states them, else I from the brief's
    excitation (haslam.circuit.resolve: from its parts' ratings), f_sw from the brief (the part or switcher table, else its
    class prior, as resolved), D = Vout/Vin (buck),
    1 - Vin/V (boost), else 0.5."""
    got = m.spec.get("_op")
    if got is not None:
        return got
    s = m.spec
    ex = s.get("excite") or {}
    cells = _intent_cell(ctx, m)

    def iv(key):
        # typical value as haslam.excite.beliefs.intent_value takes it (haslam.intent.facts.interval: a stated
        # [lo, typ, hi]'s typ, an interval's geometric mean)
        from haslam.intent.facts import typical
        return typical(cells.get(key))
    basis = []
    cc = _intent_converter(ctx, m)
    if cc is None:
        I = float(need(ex, "I", s.get("id")))
        basis.append("I: brief excitation")
    else:
        I = float(cc.I[0])
        basis.append(f"I: intent ({cc.basis})" if cc.source == "physics" else "I: intent")
    f = iv("f_sw_Hz")
    if f is None:
        f = float(need(ex, "f_sw_Hz", s.get("id")))
        basis.append("f_sw: brief" + (" (assumed)" if "f_sw_Hz" in (ex.get("assumed") or {}) else ""))
    else:
        basis.append("f_sw: intent")
    D = iv("D")
    if D is None and cc is not None and cc.D is not None:
        D = cc.D[0]
        basis.append("D: intent operating point (haslam.physics.converter)")
    if D is None:
        cls = s.get("class") or ""
        # the cell's rail is its bus: a buck's input, a boost's output (haslam.circuit.structures)
        bus, vin, vout = (ctx.volts(s.get(k) or "") for k in ("rail", "vin", "vout"))
        if cls == "boost" and vin and bus and bus > vin:
            from haslam.physics import converter as CV
            D = CV.duty("boost", vin, bus)
            basis.append(f"D: boost 1 - Vin eta/V (eta {CV.ETA[1]:g})")
        elif cls == "buck" and vout and bus and bus > vout:
            D = vout / bus
            basis.append("D: buck Vout/Vin")
        elif cls == "inverting" and s.get("topology") == "inverting_buck" and vin and vout:
            D = vout / vin
            basis.append("D: inverting buck |Vout| / Vin")
        elif cls == "inverting" and vin and vout:
            from haslam.physics import converter as CV
            D = CV.duty("inverting_buck_boost", vin, vout)
            basis.append(f"D: inverting |Vout| / (Vin eta + |Vout|) (eta {CV.ETA[1]:g}, TI SLVA721)")
        else:
            D = 0.5
            basis.append("D: 0.5 prior")
    D = min(max(D, 0.02), 0.98)
    got = (I, f, D, basis)
    m.spec["_op"] = got
    return got


def _plane_geom(ctx, layer, net):
    """The union of the board's zones of `net` on `layer` (the cell's plane) for the strips engine
    (HASLAM_CELL_QUOTE=strips), cached on ctx; None otherwise or without such zones."""
    import os
    if layer is None or os.environ.get("HASLAM_CELL_QUOTE") != "strips":
        return None
    cache = ctx.__dict__.setdefault("_plane_geoms", {})
    if (layer, net) not in cache:
        from shapely.ops import unary_union
        gs = [g for n, l, g, _ in getattr(ctx.sp, "zones", []) if l == layer and n == net]
        cache[(layer, net)] = unary_union(gs) if gs else None
    return cache[(layer, net)]


def _cell_value(ctx, m):
    """The hot loop on the routed copper and the loops through the cell's other owned input capacitors
    (cell_variants; their hops not routed here are straight) as one network: each capacitor's closed loop and the
    closed loop each pair of capacitors makes between themselves (straight hops), combined by
    haslam.physics.place_terms.loop_network (the shared switch path and every mutual; never above the best single
    loop), as critical_recheck.cell_value and the place terms do. R_loop with the same current split."""
    T = m.spec.get("_T")
    if not T:
        return None, {}
    cx = sum(t.x for t in T) / len(T)
    cy = sum(t.y for t in T) / len(T)
    side = ctx.side_layer(T[0].fp)
    R = cell_return(ctx, m.spec)
    h, pl, pn = ctx.plane(side, cx, cy, gnd=True, nets=R)
    gk = _ground_hop(ctx, T, R)
    n = len(T)
    vals = []
    pgeom = _plane_geom(ctx, pl, pn)
    # a cell's R_loop at its own switching frequency (the strips engine; the closed form takes DC values)
    f_sw = cell_operating(ctx, m)[1] if m.kind == "cell" else None
    srcs = []
    tvs = []
    for Tv, cap in cell_variants(m.spec, T, lambda c, net: ctx.pad_term(c, net=net)):
        tvs.append(Tv)
        if Tv is T:
            lp = loop_model(ctx, m, T, h, gnd_k=gk)
        else:
            hops = {k: v for k, v in m.hops.items() if k not in ("hop0", f"hop{n - 1}")}
            lp = loop_model(ctx, m, Tv, h, gnd_k=gk, hops=hops)
        lp.plane_geom = pgeom
        lp.f_sw = f_sw
        vals.append(lp.value_r())
        srcs.append(lp.plane_src)
    ok = [k for k, (v, r) in enumerate(vals) if v is not None and math.isfinite(v) and v > 1e-9]
    if not ok:
        return None, {}
    if len(ok) == 1:
        val, R = vals[ok[0]]
    else:
        import itertools
        from haslam.physics.place_terms import loop_network
        pv = []
        for a, b in itertools.combinations(ok, 2):
            Ta, Tb = tvs[a], tvs[b]
            Tp = [Ta[0], T[1], Tb[0], Tb[-1], T[-2], Ta[-1]]
            lp = loop_model(ctx, m, Tp, h, gnd_k=_ground_hop(ctx, Tp, R), hops={})
            lp.plane_geom = pgeom
            lp.f_sw = f_sw
            v_ = lp.value_r()[0]
            pv.append(v_ if v_ is not None and math.isfinite(v_) and v_ > 1e-9 else INF)
        val, x = loop_network([vals[k][0] for k in ok] + pv, shares=True)
        # the current split that minimises the energy carries the AC current (as critical_physics.Loop.value_r)
        R = sum(xi * xi * vals[k][1] for xi, k in zip(x, ok))
    vals = [vals[k] for k in ok]
    extra = dict(h_mm=round(h, 3) if h != INF else None, plane=pl, plane_net=pn, variants=len(vals),
                 R_mohm=round(R * 1e3, 4))
    if any(srcs):
        # the strips engine's plane (HASLAM_CELL_QUOTE=strips): fills | bbox | none; its own key, as an inverting
        # cell's plane_src says where its reference plane came from
        extra["strips_plane"] = srcs[0]
    if m.spec.get("class") == "inverting":
        extra.update(ret=m.spec.get("ret"), plane_src=plane_src(ctx, m.spec, pl, pn))
    if m.kind == "cell":
        from .critical_physics import ac_loss
        I, f, D, _basis = cell_operating(ctx, m)
        t_r = float(need(m.spec.get("excite"), "t_sw_ns", m.spec.get("id"))) * 1e-9
        hh = h if h != INF else 1.5
        w_l = 0.5 * val * 1e-9 * I * I * f          # loss.loop: 1/2 L I^2 f_sw
        # loss.loop_ac at f_sw and its harmonics, skin and proximity included (critical_physics.ac_loss;
        # I^2 D (1 - D) R_loop, the evaluator's DC-resistance term, is its rac = 1 limit)
        key = f"_acK{hh:.4f}"                      # ac_loss is linear in R: its factor once per cell and height
        acK = m.spec.get(key)
        if acK is None:
            acK = m.spec[key] = ac_loss(I, D, f, 1.0, hh, t_r)
        w_r = acK * R
        w_s = _swnode_watts(ctx, m, hh, f)          # loss.swnode: the switch-node copper's 1/2 C V^2 f_sw
        extra.update(W=w_l + w_r + w_s, W_loop=round(w_l, 9), W_loop_ac=round(w_r, 9),
                     W_loop_ac_dc=round(I * I * D * (1.0 - D) * R, 9), W_swnode=round(w_s, 9))
    return val, extra


def _swnode_watts(ctx, m, h, f):
    """loss.swnode of the cell's routed switch-node copper: 1/2 C V^2 f_sw with C the parallel-plate
    capacitance of its hop strips to the plane below (eps0 er A / h). Only what routing changes: the
    pads' share is a constant of the placement."""
    sw = m.spec.get("sw")
    if not sw or h in (None, INF) or h <= 0:
        return 0.0
    area = 0.0
    for rt in m.hops.values():
        if rt is None or rt.net != sw:
            continue
        for i, (_l, a, b) in enumerate(rt.segs):
            area += math.dist(a, b) * rt.seg_w(i)
    if area <= 0:
        return 0.0
    er = (ctx.sp.er[0] if getattr(ctx.sp, "er", None) else 4.5)
    C = 8.854e-15 * er * area / h                       # F (mm units)
    V = ctx.rail_volts(m.spec.get("rail"), m.spec.get("id"))
    return 0.5 * C * V * V * f


# ----------------------------------------------------------------------------- allocations
def place_terms(board, brief, log=None):
    """The placer's terms (haslam.physics.place_terms.Terms) of a board: the module stage, the
    recheck and the placer price every structure against these allocations (calibrated
    decap budgets per pin cluster, careful-layout clamps, VCAP priors), so they optimize
    one objective. None when they cannot be built."""
    try:
        from haslam.physics.place_terms import Terms
        return Terms(board, brief)
    except Exception as e:  # noqa: BLE001 - priors are the fallback
        if log:
            log(f"place terms: {type(e).__name__}: {e}")
        return None


def place_structs(terms, mid):
    """The place terms' structures of module `mid`: the structure of that id, and for a
    decap spec its pin clusters (`mid#k`) or, with pairing nearest_pin, its capacitors
    (`mid#<ref>`)."""
    if terms is None:
        return []
    return [st for st in terms.structs if st.id == mid or st.id.startswith(mid + "#")]


def allocation(ctx, m):
    """The place terms' allocation for this module (its Terms structure; a decap's worst
    cluster is chosen by decap_spend), else the E5 prior of haslam.physics.priors as Terms
    would compute it (per pin, never divided again)."""
    sts = place_structs(getattr(ctx, "terms", None), m.id)
    if sts:
        return sts[0].alloc
    s = m.spec
    if m.kind == "cell":
        ex = s.get("excite") or {}
        # the bus's magnitude (excite V is the rail's signed voltage): a -12 V cell's budget is a +12 V one's; an
        # inverting cell's is V_in + |V_out| (PR.cell_bus)
        vin, _ = PR.cell_bus_v_in(s, ctx.volts)
        return PR.hot_loop_budget(s.get("class") or "unknown", vin, t_sw_ns=need(ex, "t_sw_ns", s.get("id")),
                                  v_abs=PR.budget_v_abs(ex))
    if m.kind == "path":
        ex = s.get("excite") or {}
        # L dI/dt against a share of the rail's magnitude: a -12 V path is budgeted as a +12 V one
        v = abs(float(need(ex, "V", s.get("id"))))
        return PR.power_path_budget(v, need(ex, "I", s.get("id")))
    if m.kind == "decap":
        v = ctx.rail_volts(s.get("rail"), s.get("id"))
        pins = s.get("power_pins") or []
        return PR.decap_budget(v, ctx.npins(s.get("ic")), max(1, len(pins)), function=s.get("function"))
    if m.kind == "crystal":
        return PR.crystal_budget(s.get("f_Hz"), c_load_pf=PR.crystal_cl(s))[0]
    if m.kind == "chain":
        return PR.esd_budget()
    return PR.Belief(1.0, "", "none")


def decap_spend(pairs, structs, ref_of, fallback):
    """A decap module's spend against the place terms' structures. pairs: [(pin, cap uuid,
    loop nH)] on routed copper. Per structure as haslam.physics.build prices it: a pin cluster
    (info pins) has its capacitors in parallel, each at its mean loop to the cluster's pins;
    a nearest_pin structure (one capacitor) its loop to the nearest pin. Returns (value,
    alloc, extra) of the worst-utilised structure; without structures, the worst pin
    (paired capacitors in parallel) against `fallback` (a per-pin Belief)."""
    pairs = [(str(p), c, v) for p, c, v in pairs if v is not None and v > 1e-9 and math.isfinite(v)]
    if not pairs:
        return None, fallback, {}
    by_pin = {}
    for p, c, v in pairs:
        by_pin.setdefault(p, []).append(v)
    per_pin = {p: 1.0 / sum(1.0 / x for x in vs) for p, vs in by_pin.items()}
    rows = []
    for st in structs:
        info = st.info or {}
        if info.get("pairing") == "nearest_pin":
            ref = (st.labels or [None])[0]
            vs = [v for p, c, v in pairs if ref_of(c) == ref]
            val = min(vs) if vs else None
        else:
            pins = {str(x) for x in info.get("pins") or []}
            caps = {}
            for p, c, v in pairs:
                if p in pins:
                    caps.setdefault(c, []).append(v)
            inv = sum(1.0 / (sum(vs) / len(vs)) for vs in caps.values())
            val = 1.0 / inv if inv > 0 else None
        if val is None or st.alloc.value <= 0:
            continue
        rows.append(dict(id=st.id, pins=sorted(info.get("pins") or [], key=str), value=round(val, 4),
                         alloc=round(st.alloc.value, 4), u=round(val / st.alloc.value, 4), _a=st.alloc))
    extra = dict(per_pin={p: round(v, 3) for p, v in per_pin.items()})
    if rows:
        worst = max(rows, key=lambda r: r["u"])
        extra["clusters"] = [{k: v for k, v in r.items() if k != "_a"} for r in rows]
        return worst["value"], worst["_a"], extra
    return max(per_pin.values()), fallback, extra


def cell_variants(spec, T0, term_of):
    """The hot loops of a cell as the place terms price them (haslam.physics.build._commutation):
    the brief loop, and the same loop through each other input capacitor whose calibrated
    ownership is at least half the best one's; they carry the current in parallel.
    term_of(cap uuid, net) -> terminal of the cap's pad on net, or None. Returns
    [(T, cap uuid or None)] with the brief loop first."""
    if len(T0) < 3:
        return [(T0, None)]
    cap0 = T0[0].fp if getattr(T0[0], "fp", None) == getattr(T0[-1], "fp", None) else None
    caps = [c for c in (spec.get("caps") or spec.get("input_caps") or []) if c != cap0]
    if cap0 is None or not caps:
        return [(T0, cap0)]
    cp = spec.get("caps_p") or {}
    w = {c: PR.ownership_calibrated(cp[c]) if cp.get(c) is not None else PR.ownership_calibrated(0.5) for c in caps}
    w[cap0] = PR.ownership_calibrated(cp[cap0]) if cp.get(cap0) is not None else 1.0
    pmax = max(w.values())
    out = [(T0, cap0)] if w[cap0] >= 0.5 * pmax else []
    for c in caps:
        if w[c] < 0.5 * pmax:
            continue
        tr, tg = term_of(c, T0[0].net), term_of(c, T0[-1].net)
        if tr is not None and tg is not None:
            out.append(([tr] + list(T0[1:-1]) + [tg], c))
    return out or [(T0, cap0)]


# ----------------------------------------------------------------------------- decaps
def _decap_pairs(ctx, s):
    """[(power pin number, cap uuid)] of a decap structure: the brief's pin pairs ('pin'),
    else each owned HF cap with the nearest power pin ('nearest_pin', and 'nearest_load' for
    an entry capacitor at its connector). A capacitor the IC owns with p < 0.5 (`caps_p`) is
    not its own: it is left out."""
    ic = s.get("ic")
    cp = s.get("caps_p") or {}
    owned = [c for c in (s.get("caps") or []) if cp.get(c, 1.0) >= 0.5]
    caps = [c for c in (s.get("hf_caps") or s.get("caps") or []) if c in owned]
    pins = [str(p) for p in s.get("power_pins") or []]
    pairs = []
    pc = s.get("pin_caps") or {}
    paired = set()
    for pin, cs in pc.items():
        for c in cs:
            if c in caps or c in owned:
                pairs.append((str(pin), c))
                paired.add(c)
    for c in caps:
        if c in paired or not pins:
            continue
        rail = s.get("rail")
        tr = ctx.pad_term(c, net=rail)
        if tr is None:
            continue
        best = None
        for p in pins:
            tp = ctx.sp.terminal(ic, [p])
            if tp is None:
                continue
            d = math.hypot(tp.x - tr.x, tp.y - tr.y)
            if best is None or d < best[0]:
                best = (d, p)
        if best is not None:
            pairs.append((best[1], c))
    return pairs


def _ic_ground(ctx, s, tp):
    """The IC's ground terminal nearest the power pin `tp` (None for parts without one)."""
    ic = s.get("ic")
    gpins = [str(p) for p in s.get("ground_pins") or []]
    if not gpins:
        f = ctx.fp.get(ic)
        if f is None:
            return None
        gnet = s.get("ground")
        gpins = [p.number for p in f.pads if p.net and (p.net == gnet or p.net in ctx.gnd)]
    best = None
    for g in dict.fromkeys(gpins):
        t = ctx.sp.terminal(ic, [g])
        if t is None:
            continue
        d = t.geom.distance(Point(tp.x, tp.y))
        if best is None or d < best[0]:
            best = (d, t)
    return best[1] if best else None


def route_decap(ctx, m):
    s = m.spec
    rail = s.get("rail")
    gnet = s.get("ground") or next(iter(sorted(ctx.gnd)), None)
    pairs = _decap_pairs(ctx, s)
    if not pairs or not rail:
        m.status = "skipped"
        m.notes.append("no capacitor-pin pairs")
        return m
    max_d = float(_opt(ctx, "decap_max_mm"))
    loops = []
    done = tried = 0
    for pin, cap in pairs:
        tp = ctx.sp.terminal(s.get("ic"), [pin])
        tr = ctx.pad_term(cap, net=rail)
        tg = None
        f = ctx.fp.get(cap)
        if f is not None:
            for p in f.pads:
                if p.net and p.net != rail and (p.net == gnet or p.net in ctx.gnd):
                    tg = ctx.sp.terminal(cap, [p.number])
                    break
        if tp is None or tr is None or tg is None:
            m.notes.append(f"pin {pin}: terminals missing")
            continue
        if math.hypot(tp.x - tr.x, tp.y - tr.y) > max_d:
            m.notes.append(f"pin {pin}: capacitor {ctx.fp[cap].ref} {math.hypot(tp.x - tr.x, tp.y - tr.y):.1f} mm away, "
                           "pairing doubtful: left to the general router")
            continue
        tried += 1
        tG = _ic_ground(ctx, s, tp)
        key = f"{pin}:{cap}"
        side = ctx.side_layer(cap)
        # rail: capacitor rail pad -> IC power pin, as wide as the narrower terminal; when the
        # rail is an inner plane under both and the hop is long, the capacitor's rail pad goes
        # into the plane instead (the IC pin joins that plane through the general router): a
        # surface track around a dense IC takes the escape room of its signal pins, and the
        # plane pair is the lower-inductance path anyway
        layers = hop_layers(ctx, tr, tp, prefer=side)
        rt = None
        rpl = _rail_plane(ctx, rail, tr, tp)
        if rpl is not None and math.hypot(tp.x - tr.x, tp.y - tr.y) > float(ctx.opts.get("decap_plane_mm", 2.0)):
            c = via_candidates(ctx, tr, side, rail, rpl, toward=(tp.x, tp.y))
            if c and _commit_vias(ctx, m, rail, side, tr, c[:1], f"railvia:{key}"):
                m.notes.append(f"pin {pin}: capacitor into the {rpl} {rail} plane")
                layers = []
                rt = "plane"
        if layers:
            ux, uy = tp.x - tr.x, tp.y - tr.y
            dd = math.hypot(ux, uy) or 1.0
            a = min(extent_across(tr.geom, ux / dd, uy / dd), extent_across(tp.geom, ux / dd, uy / dd))
            mn, opt, mx = ctx.sp.width_limits(rail, layers[0])
            widths = sorted({round(w, 4) for w in width_ladder(max(a, opt), max(mn, min(a, opt)), 4) + [opt, mn]},
                            reverse=True)
            rt = route_hop(ctx, m, f"rail:{key}", rail, [anchor(tr)], [anchor(tp)], widths, [layers[0]], via=False)
        if rt == "plane":
            pass
        elif rt is None and len(ctx.sp.cu) > 1:
            # no common layer (capacitor on the far side of the IC) or no room on it: one
            # through via between the pads
            mn, opt, mx = ctx.sp.width_limits(rail, side)
            rt = route_hop(ctx, m, f"rail:{key}", rail, [anchor(tr)], [anchor(tp)], [opt, mn],
                           [ctx.sp.cu[0], ctx.sp.cu[-1]], via=True, via_cost=3.0)
        if rt is None:
            m.notes.append(f"pin {pin}: rail hop not routed")
        else:
            done += 1
        # ground: vias into the ground plane at the cap and at the IC ground pin, or a track
        lay = side if side in tg.layers else tg.layers[0]
        h, pl, pn = ctx.plane(lay, tg.x, tg.y, gnd=True)
        loops.append(dict(pin=pin, cap=cap, tp=tp, tr=tr, tg=tg, tG=tG, key=key, layer=lay))
        if pl is not None and pn in ctx.gnd:
            gnet2 = tg.net
            _decap_vias(ctx, m, loops[-1], gnet2, lay, pl)
        elif (tG is not None and tG.net == tg.net and lay not in tG.layers
              and ctx.sp.zone_covers(tg.net, lay, tg.x, tg.y)):
            # the capacitor sits in the ground pour of its own layer, across the board from
            # the IC: the IC's ground pin gets a via down into that pour
            _ic_ground_via(ctx, m, loops[-1], tg.net, lay)
        elif tG is not None and tG.net == tg.net:
            lays = hop_layers(ctx, tg, tG, prefer=side)
            if lays:
                mn, opt, mx = ctx.sp.width_limits(tg.net, lays[0])
                route_hop(ctx, m, f"gnd:{key}", tg.net, [anchor(tg)], [anchor(tG)],
                          sorted({max(opt, min(tg.width, tG.width)), opt, mn}, reverse=True), [lays[0]], via=False)
    m.spec["_loops"] = loops
    if not tried:
        m.status = "skipped"
        return m
    m.status = "routed" if done == tried else ("partial" if done else "failed")
    quote(ctx, m)
    return m


def _rail_plane(ctx, rail, ta, tb):
    """An inner layer whose zone of `rail` covers both terminals (the rail is a plane there),
    or None."""
    inner = ctx.sp.cu[1:-1]
    for l in inner:
        if ctx.sp.zone_covers(rail, l, ta.x, ta.y) and ctx.sp.zone_covers(rail, l, tb.x, tb.y):
            return l
    return None


def _has_plane_link(ctx, t, net, radius=1.0):
    """Whether terminal t already reaches the plane: a through-hole pad, or a committed via
    of its net within `radius` of the pad."""
    if len(t.layers) > 1:
        return True
    g = t.geom.buffer(radius)
    for it in ctx.sp.routed + ctx.sp.existing:
        if it.kind == "via" and it.net == net and g.contains(it.geom):
            return True
    return False


def _decap_vias(ctx, m, lpd, net, layer, pl):
    """Vias for one capacitor-pin pair: at the capacitor ground pad (best site by the routed
    loop) and at the IC ground pin unless it already reaches the plane."""
    tg, tG = lpd["tg"], lpd["tG"]
    kc = f"via:{tg.fp}:{tg.pad}"
    m.vias.setdefault(kc, [])
    if not m.vias[kc]:
        toward = (lpd["tp"].x, lpd["tp"].y)
        cands = via_candidates(ctx, tg, layer, net, pl, toward=toward)
        best = _best_site(ctx, m, lpd, kc, cands[:8], "decap cap via")
        if best is not None:
            _commit_vias(ctx, m, net, layer, tg, [best[1]], kc)
    dense = ctx.npins(tG.fp) >= int(ctx.opts.get("dense_ic_pins", 10 ** 6)) if tG is not None else False
    if tG is not None and tG.net == net and (not dense or _is_thermal_pad(tG)):
        # (a dense IC's ground pins are left to the general router, which places their vias
        # among its signal escapes; a thermal pad keeps its in-pad vias)
        kG = f"via:{tG.fp}:{tG.pad}"
        m.vias.setdefault(kG, [])
        if not m.vias[kG] and not _has_plane_link(ctx, tG, net):
            lay = layer if layer in tG.layers else tG.layers[0]
            cands = via_candidates(ctx, tG, lay, net, pl, toward=(lpd["tr"].x, lpd["tr"].y),
                                   in_pad=_is_thermal_pad(tG))
            best = _best_site(ctx, m, lpd, kG, cands[:8], "decap IC via")
            if best is not None:
                _commit_vias(ctx, m, net, lay, tG, [best[1]], kG)


def _best_site(ctx, m, lpd, key, cands, what):
    """(loop nH, via) of the site at `key` that minimizes the routed decoupling loop, or None
    (--physics-fidelity multi: the fast top K re-scored by PEEC, haslam.physics.exact.pick)."""
    def val(v):
        m.vias[key] = [v]
        return _decap_loop_value(ctx, m, lpd)
    out = [(q, v) for v in cands for q in [val(v)] if q is not None]
    best = EX.pick(out, lambda c: val(c[1]), what=what)
    m.vias[key] = []
    return best


def _ic_ground_via(ctx, m, lpd, net, pour_layer):
    """A via from the IC ground pin into the ground pour on `pour_layer` (the layer of a
    capacitor on the far side), the site chosen by the routed loop."""
    tG = lpd["tG"]
    kG = f"via:{tG.fp}:{tG.pad}"
    m.vias.setdefault(kG, [])
    if m.vias[kG] or _has_plane_link(ctx, tG, net):
        return
    lay = tG.layers[0]
    cands = via_candidates(ctx, tG, lay, net, pour_layer, toward=(lpd["tr"].x, lpd["tr"].y),
                           in_pad=_is_thermal_pad(tG))
    best = _best_site(ctx, m, lpd, kG, cands[:8], "decap IC via")
    if best is None and cands:
        best = (None, cands[0])
    if best is not None:
        _commit_vias(ctx, m, net, lay, tG, [best[1]], kG)


def _decap_loop_value(ctx, m, lpd):
    """Routed decoupling loop: IC power pin -> rail hop -> capacitor -> ground (track and/or
    vias through the plane) -> IC ground pin -> IC internal path."""
    tp, tr, tg, tG = lpd["tp"], lpd["tr"], lpd["tg"], lpd["tG"]
    layer = lpd["layer"]
    h, pl, pn = ctx.plane(layer, tg.x, tg.y, gnd=True)
    if pl is None:
        h, pl, pn = ctx.plane(layer, tg.x, tg.y, gnd=False)
    lp = Loop()
    key = lpd["key"]
    rt = m.hops.get(f"rail:{key}")
    # tp -> tr (rail hop, reversed), cap body tr -> tg
    _hop_into(lp, ctx, rt, tp, tr, max(min(tp.width, tr.width), 0.2), h, "A")
    lp.body((tr.x, tr.y), (tg.x, tg.y), h, ctx.zb(tr.fp), max(min(tr.width, tg.width), 0.2))
    D = ctx.sp.via_size(tg.net)[0]
    rv = D / 2
    if tG is None:
        # a part without a return pin closes through the plane under its power pin
        tGx, tGy = tp.x, tp.y
        vG = []
        gl_end = True
    else:
        tGx, tGy = tG.x, tG.y
        vG = m.vias.get(f"via:{tG.fp}:{tG.pad}") or []
        gl_end = tG is not None and _has_plane_link(ctx, tG, tg.net, 0.3)
    vc = m.vias.get(f"via:{tg.fp}:{tg.pad}") or []
    grt = m.hops.get(f"gnd:{key}")
    if h != INF and vc and (vG or gl_end):
        ka, kb = {}, {}
        for i, (x, y, ws, _) in enumerate(vc):
            e = f"vc{i}"
            lp.strip((tg.x, tg.y), (x, y), max(ws, D), h, e)
            lp.vert(x, y, h, 0.0, rv, e)
            ka[e] = 1.0
        if vG:
            for j, (x, y, ws, _) in enumerate(vG):
                e = f"vG{j}"
                lp.vert(x, y, 0.0, h, rv, e)
                lp.strip((x, y), (tGx, tGy), max(ws, D), h, e)
                kb[e] = 1.0
        else:
            e = "vG"
            lp.vert(tGx, tGy, 0.0, h, rv, e)
            kb[e] = 1.0
        if grt is not None and grt.segs and tG is not None:
            _hop_into(lp, ctx, grt, tg, tG, 0.25, h, "lat")
            ka["lat"] = 1.0
            kb["lat"] = 1.0
        lp.kcl(ka)
        lp.kcl(kb)
    elif tG is not None:
        _hop_into(lp, ctx, grt, tg, tG, max(min(tg.width, tG.width), 0.2), h, "A")
    else:
        lp.strip((tg.x, tg.y), (tp.x, tp.y), 0.25, h, "A")
    # IC internal path ground pin -> power pin
    if tG is not None:
        lp.body((tGx, tGy), (tp.x, tp.y), h, ctx.zb(tp.fp), 0.3 if ctx.npins(tp.fp) > 4 else 0.5)
    return lp.value()


def _decap_value(ctx, m):
    """The routed loops of the module's capacitor-pin pairs, priced per place-terms
    structure (decap_spend); m.spec['_alloc'] is the allocation they were priced against."""
    loops = m.spec.get("_loops") or []
    if not loops:
        return None, {}
    pairs = [(lpd["pin"], lpd["cap"], _decap_loop_value(ctx, m, lpd)) for lpd in loops]
    fp = ctx.fp
    val, alloc, extra = decap_spend(pairs, place_structs(getattr(ctx, "terms", None), m.id),
                                    lambda u: fp[u].ref if u in fp else None, allocation(ctx, m))
    m.spec["_alloc"] = alloc
    return val, extra


# ----------------------------------------------------------------------------- crystals
def route_crystal(ctx, m):
    s = m.spec
    ic, y = s.get("ic"), s.get("crystal")
    if ic is None or y is None or ic not in ctx.fp or y not in ctx.fp:
        m.status = "skipped"
        return m
    members = [y] + list(s.get("load_caps") or []) + list(s.get("series_r") or []) + list(s.get("feedback_r") or [])
    nets = []
    for pin in (s.get("xin"), s.get("xout")):
        t = ctx.sp.terminal(ic, [pin]) if pin is not None else None
        if t is not None and t.net and t.net not in nets:
            nets.append(t.net)
    # the nets of the crystal circuit: IC pins' nets and the crystal's non-ground pads' nets
    for u in members:
        f = ctx.fp.get(u)
        if f is None:
            continue
        for p in f.pads:
            if p.net and p.net not in ctx.gnd and p.net not in nets and _net_in_struct(ctx, p.net, [ic] + members):
                nets.append(p.net)
    # each net: IC pin first, then the crystal's (or series resistor's) pad, then the rest;
    # both IC -> crystal hops are routed before any load-capacitor stub
    per = []
    for net in nets:
        terms = []
        for u in [ic, y] + members[1:]:
            f = ctx.fp.get(u)
            if f is None:
                continue
            for p in f.pads:
                if p.net == net:
                    t = ctx.sp.terminal(u, [p.number])
                    if t is not None and not any(t.fp == x.fp and t.pad == x.pad for x in terms):
                        terms.append(t)
        if len(terms) >= 2:
            per.append((net, terms))
    ok = tot = 0
    for net, terms in per:
        a, b = _tree(ctx, m, net, terms[:2], f"xt:{net}:0")
        ok += a
        tot += b
    for net, terms in per:
        if len(terms) > 2:
            a, b = _tree(ctx, m, net, terms, f"xt:{net}:1")
            ok += a
            tot += b
    # load capacitors' ground pads into the plane: one via each, beside the pad, toward the IC's XIN.
    # Stitched, not a single-tie island: over a solid plane the oscillator's return runs under its own
    # traces and every via lowers its impedance (TI AM335x errata advisory 1.0.30 reversed TI's single-tie
    # advice for this reason; TI AM67, Espressif, Microchip AN3588 stitch). The single tie of ST AN2867 /
    # TI SLAA322D keeps foreign return currents out of the oscillator's ground where the board has no plane
    # under it: haslam then adds no via and flags it (docs/topics/rules/crystals-clocks.md, XTAL-GUARD).
    no_plane = []
    for c in s.get("load_caps") or []:
        f = ctx.fp.get(c)
        if f is None:
            continue
        for p in f.pads:
            if p.net in ctx.gnd:
                t = ctx.sp.terminal(c, [p.number])
                lay = ctx.side_layer(c)
                lay = lay if lay in t.layers else t.layers[0]
                h, pl, pn = ctx.plane(lay, t.x, t.y, gnd=True)
                if pl is None or pn != p.net:
                    no_plane.append(ctx.fp[c].ref if c in ctx.fp else str(c))
                if pl is not None and pn == p.net and not _has_plane_link(ctx, t, p.net):
                    cands = via_candidates(ctx, t, lay, p.net, pl, toward=(ctx.sp.terminal(ic, [s.get('xin')]).x,
                                                                          ctx.sp.terminal(ic, [s.get('xin')]).y)
                                           if s.get("xin") else None)
                    if cands:
                        _commit_vias(ctx, m, p.net, lay, t, [cands[0]], f"via:{c}:{p.number}")
    if no_plane:
        y_ref = ctx.fp[y].ref if y in ctx.fp else str(y)
        m.hazards.append(dict(
            code="crystal_ground_no_plane", severity="warn", category="electrical",
            message=(f"{y_ref}: load capacitor grounds ({', '.join(no_plane)}) have no ground plane under them; "
                     f"haslam left their ground to the general router, so other return currents may share it"),
            objects=[y_ref] + no_plane,
            evidence=dict(caps=no_plane, source="TI SLAA322D sec. 3, ST AN2867 sec. 7.1, AVR186: without a plane, "
                                                 "a clean local ground tied once to the MCU's oscillator ground"),
            fix=("route the load-cap grounds together, short, to the MCU's oscillator ground pin (VSS/AVSS) with "
                 "a guard ring tied there once, and keep other return currents off it; or pour a ground plane "
                 "under the crystal circuit")))
    m.spec["_nets"] = nets
    m.status = "routed" if ok == tot and tot else ("partial" if ok else "failed")
    quote(ctx, m)
    return m


def _net_in_struct(ctx, net, uuids):
    """Whether every pad of `net` belongs to the structure's parts (a local net)."""
    us = set(uuids)
    n = ctx.board.nets.get(net)
    if n is None:
        return False
    refs = {ctx.fp[u].ref for u in uuids if u in ctx.fp}
    return all(ref in refs for ref, _ in n.pads) and len(n.pads) >= 2 and bool(us)


def _tree(ctx, m, net, terms, tag, widths=None):
    """Connect terminals of one net as a tree: each next terminal (nearest first) to the
    copper routed so far. Returns (connections made, connections needed)."""
    done = [terms[0]]
    left = list(terms[1:])
    ok = 0
    need = len(left)
    k = 0
    while left:
        # the remaining terminal nearest to the connected set
        best = None
        for t in left:
            for d0 in done:
                dd = math.hypot(t.x - d0.x, t.y - d0.y)
                if best is None or dd < best[0]:
                    best = (dd, t, d0)
        _, t, d0 = best
        left.remove(t)
        layers = hop_layers(ctx, t, d0, prefer=ctx.side_layer(t.fp))
        if not layers:
            layers = [ctx.sp.cu[0]]
        mn, opt, mx = ctx.sp.width_limits(net, layers[0])
        ws = widths or sorted({opt, mn}, reverse=True)
        if any(ctx.connected(net, d, t) for d in done):
            ok += 1
            k += 1
            done.append(t)
            continue
        srcs = [anchor(x) for x in done]
        for d in done:
            srcs += ctx.net_copper_anchors(net, connected_to=d)
        # no via fallback: "no vias on the clock input/output traces" (Espressif, XTAL-DMIN in
        # docs/topics/rules/crystals-clocks.md); a hop that needs one is left to the bridge
        rt = route_hop(ctx, m, f"{tag}:{k}", net, [anchor(t)], srcs, ws, [layers[0]], via=False)
        k += 1
        if rt is not None:
            ok += 1
        else:
            m.notes.append(f"{tag}: {net} to {ctx.fp[t.fp].ref} has no same-layer route (no vias on crystal "
                           "traces); left to the bridge")
        done.append(t)
    return ok, need


def _crystal_value(ctx, m):
    nets = m.spec.get("_nets") or []
    s = m.spec
    _, S = PR.crystal_budget(s.get("f_Hz"), c_load_pf=PR.crystal_cl(s))
    C = 0.0
    for net in nets:
        for it in ctx.sp.routed:
            if it.kind == "track" and it.net == net and it.owner and it.owner[0] == m.id:
                l = next(iter(it.layers))
                h, pl, _ = ctx.plane(l, it.geom.centroid.x, it.geom.centroid.y, gnd=False)
                er = dielectric_er(ctx.sp.cu, ctx.sp.z, ctx.sp.er, l, pl)
                C += trace_capacitance_pf(it.geom.length, 2 * it.r, h if h != INF else ctx.sp.thickness, er)
    # each net's trace C adds to one load capacitor; C_L = C1 C2 / (C1 + C2) moves by a
    # quarter of it at C1 = C2 (place terms' CrystalComp)
    return S * C / 4.0, dict(c_trace_pf=round(C, 4))


# ----------------------------------------------------------------------------- protection chains
def route_chain(ctx, m):
    s = m.spec
    ch = [x for x in (s.get("chain") or []) if x]
    prot = set(s.get("protection") or [])
    if len(ch) < 2 or not prot:
        m.status = "skipped"
        return m
    T = [ctx.term(x) for x in ch]
    if any(t is None for t in T):
        m.status = "skipped"
        m.notes.append("chain terminals not found")
        return m
    # a protector hanging off the line (not in the chain): insert its pad after the connector
    if not any(t.fp in prot for t in T[1:]):
        u = sorted(prot)[0]
        tp = ctx.pad_term(u, net=T[0].net)
        if tp is not None:
            T.insert(1, tp)
    power = s.get("pin_kind") == "power" or (ctx.nets.get(T[0].net) or {}).get("role") == "rail"
    # hops after the first protector carry no surge-path physics; chain_tail=False leaves
    # them to the general router (less locked copper in its way, the order not enforced)
    first_prot = next((k for k, t in enumerate(T) if k > 0 and t.fp in prot), len(T) - 1)
    has_prot = any(t.fp in prot for t in T[1:])
    ok = need = 0
    for k in range(len(T) - 1):
        ta, tb = T[k], T[k + 1]
        if ta.fp == tb.fp or ta.net != tb.net:
            continue
        if k >= first_prot and not _opt(ctx, "chain_tail"):
            m.notes.append(f"hop {k} after the protector left to the general router")
            continue
        need += 1
        if ctx.connected(ta.net, ta, tb):
            ok += 1
            continue
        layers = hop_layers(ctx, ta, tb, prefer=ctx.side_layer(tb.fp))
        l0 = layers[0] if layers else ctx.side_layer(tb.fp)
        mn, opt, mx = ctx.sp.width_limits(ta.net, l0)
        ws = [opt, mn]
        if power:
            I = float((getattr(ctx, "rail_I", None) or {}).get(ta.net) or ctx.opts.get("chain_power_a", 1.0))
            w = max(track_width(I, dT=dT_max(ctx, ta.net), t_mm=ctx.sp.tcu.get(l0, 0.035)), opt)
            ws = sorted({w, max(opt, min(w, min(ta.width, tb.width))), opt, mn}, reverse=True)
        tgt = [anchor(tb)] + (ctx.net_copper_anchors(ta.net, connected_to=tb) if k == len(T) - 2 else [])
        rt = None
        if layers:
            rt = route_hop(ctx, m, f"hop{k}", ta.net, [anchor(ta)], tgt, ws, [layers[0]], via=False)
        if rt is None and has_prot and k < first_prot:
            # connector -> TVS: no via or stub before the TVS (docs/topics/rules/emc-placement.md,
            # interfaces/usb2.md "ESD path order, 0 vias"): left to the bridge
            m.notes.append(f"hop {k} ({ta.net}, {ctx.fp[ta.fp].ref} -> {ctx.fp[tb.fp].ref}): connector->TVS "
                           "needs same-side placement (no via before the TVS)")
        elif rt is None and len(ctx.sp.cu) > 1:
            # parts on opposite sides, or no room on the shared layer: through one via
            rt = route_hop(ctx, m, f"hop{k}", ta.net, [anchor(ta)], tgt, ws, [ctx.sp.cu[0], ctx.sp.cu[-1]],
                           via=True, via_cost=3.0)
        if rt is not None:
            ok += 1
        elif not (has_prot and k < first_prot):
            m.notes.append(f"hop {k} ({ta.net}, {ctx.fp[ta.fp].ref} -> {ctx.fp[tb.fp].ref}) not routed")
    # the protector's ground into the plane (or to the connector's ground pin)
    for u in prot:
        f = ctx.fp.get(u)
        if f is None:
            continue
        for p in f.pads:
            if p.net in ctx.gnd:
                t = ctx.sp.terminal(u, [p.number])
                if t is None:
                    continue
                lay = ctx.side_layer(u)
                lay = lay if lay in t.layers else t.layers[0]
                h, pl, pn = ctx.plane(lay, t.x, t.y, gnd=True)
                if pl is not None and pn == p.net and not _has_plane_link(ctx, t, p.net):
                    cands = via_candidates(ctx, t, lay, p.net, pl, toward=(T[0].x, T[0].y))
                    if cands:
                        _commit_vias(ctx, m, p.net, lay, t, [cands[0]], f"via:{u}:{p.number}")
                break
    m.spec["_T"] = T
    m.status = "routed" if ok == need and need else ("partial" if ok else "failed")
    quote(ctx, m)
    return m


def _chain_value(ctx, m):
    """Surge path ahead of the protector: L'(w, h) times the routed length from the
    connector pin to the protector pad, plus the protector's ground via (place-terms ESD
    model)."""
    T = m.spec.get("_T") or []
    prot = set(m.spec.get("protection") or [])
    if len(T) < 2:
        return None, {}
    length = 0.0
    w = 0.25
    h = INF
    for k in range(len(T) - 1):
        ta, tb = T[k], T[k + 1]
        rt = m.hops.get(f"hop{k}")
        if rt is not None and rt.segs:
            length += rt.length
            w = rt.width
            l = rt.segs[0][0]
        else:
            length += math.hypot(tb.x - ta.x, tb.y - ta.y)
            l = ctx.side_layer(tb.fp)
        h, _, _ = ctx.plane(l, ta.x, ta.y, gnd=False)
        if tb.fp in prot:
            break
    hh = h if h != INF else ctx.sp.thickness
    import haslam.physics.fastloop as FL
    lv = FL.m_self(hh, 0.15) + FL._collinear(hh, hh, 0.0)
    return lprime_hj(w, hh) * length + lv, dict(surge_path_mm=round(length, 3))


def route_rail_group(ctx, m):
    """A rail feeding many identical loads: each capacitor is joined to the rail pin of its
    nearest group load (a short stub, when within decap_max_mm), and its ground pad into the
    plane. No loop is quoted: which cap serves which load is the layout's choice."""
    s = m.spec
    rail = s.get("rail")
    loads = s.get("loads") or []
    max_d = float(_opt(ctx, "decap_max_mm"))
    lt = []
    for u in loads:
        f = ctx.fp.get(u)
        if f is None:
            continue
        nums = [p.number for p in f.pads if p.net == rail]
        for nm in dict.fromkeys(nums):
            t = ctx.sp.terminal(u, [nm])
            if t is not None:
                lt.append(t)
    done = tried = 0
    for c in s.get("caps") or []:
        tr = ctx.pad_term(c, net=rail)
        if tr is None or not lt:
            continue
        tp = min(lt, key=lambda t: math.hypot(t.x - tr.x, t.y - tr.y))
        if math.hypot(tp.x - tr.x, tp.y - tr.y) > max_d:
            continue
        tried += 1
        if ctx.connected(rail, tr, tp):
            done += 1
            continue
        layers = hop_layers(ctx, tr, tp, prefer=ctx.side_layer(c))
        if not layers:
            continue
        mn, opt, mx = ctx.sp.width_limits(rail, layers[0])
        rt = route_hop(ctx, m, f"stub:{c}", rail, [anchor(tr)], [anchor(tp)],
                       [max(opt, min(tr.width, tp.width, 0.6)), opt], [layers[0]], via=False, optional=True)
        done += rt is not None
        f = ctx.fp.get(c)
        g = next((p for p in (f.pads if f else []) if p.net and p.net != rail and p.net in ctx.gnd), None)
        if g is not None:
            tg = ctx.sp.terminal(c, [g.number])
            lay = ctx.side_layer(c)
            lay = lay if tg is not None and lay in tg.layers else (tg.layers[0] if tg is not None else lay)
            if tg is not None and not _has_plane_link(ctx, tg, g.net):
                h, pl, pn = ctx.plane(lay, tg.x, tg.y, gnd=True)
                if pl is not None and pn == g.net:
                    cands = via_candidates(ctx, tg, lay, g.net, pl, toward=(tp.x, tp.y))
                    if cands:
                        _commit_vias(ctx, m, g.net, lay, tg, [cands[0]], f"via:{c}")
    if not tried:
        m.status = "skipped"
        return m
    m.status = "routed" if done == tried else ("partial" if done else "failed")
    return m


ROUTERS = {"cell": route_cell, "path": route_cell, "decap": route_decap, "rgroup": route_rail_group,
           "crystal": route_crystal, "chain": route_chain}


def _rewidth(ctx, m, tag, rt, w):
    """Re-commit hop `tag` of module m (its tracks, not its vias) at width w."""
    old = [it for it in m.copper if it.kind == "track" and it.owner == (m.id, tag)]
    ctx.sp.remove(old)
    gone = {id(it) for it in old}
    m.copper = [it for it in m.copper if id(it) not in gone]
    rt.width = w
    for i, (l, a, b) in enumerate(rt.segs):
        m.copper.append(ctx.sp.add_track(rt.net, l, rt.seg_w(i), a, b, owner=(m.id, tag)))


def trim_widths(ctx, m, tol=None):
    """Narrow the wide hops of a routed loop module (cell, power path, decap) to the
    narrowest width whose loop stays within `tol` (opts trim_tol, default 5 %) of the loop
    as routed: copper wider than that buys little inductance and walls off the general
    router. Never below what the hop's current needs (route_cell's floor) or the class
    width. The same centre line, narrower, keeps every clearance. Returns the hops narrowed."""
    tol = float(ctx.opts.get("trim_tol", 0.05)) if tol is None else tol
    if tol <= 0 or m.kind not in ("cell", "path", "decap") or m.status not in ("routed", "partial"):
        return 0
    v0 = quote(ctx, m, store=False)
    if v0 is None:
        return 0
    # the tolerance compares values in the decision fidelity (multi: PEEC, EX.decision_value):
    # a narrowing the closed form calls free can cost the exact loop more than tol
    v0 = EX.decision_value(v0, lambda: quote(ctx, m, store=False))
    floors = m.spec.get("_floor") or {}
    n = 0
    for tag, rt in sorted(((t, r) for t, r in m.hops.items() if r is not None and r.segs),
                          key=lambda h: -h[1].length):
        lay = rt.segs[0][0]
        mn, opt, mx = ctx.sp.width_limits(rt.net, lay)
        lo = ctx.sp.clamp_width(rt.net, lay, max(mn, min(floors.get(tag, opt), rt.width), min(opt, rt.width)))
        w0 = rt.width
        if w0 <= 1.05 * lo:
            continue
        best = w0
        for w in sorted({ctx.sp.clamp_width(rt.net, lay, max(lo, w0 * f)) for f in (0.0, 0.35, 0.5, 0.7)}):
            if w >= w0 - 1e-6:
                break
            rt.width = w
            v = quote(ctx, m, store=False)
            if v is not None:
                v = EX.decision_value(v, lambda: quote(ctx, m, store=False))
            if v is not None and v <= v0 * (1.0 + tol):
                best = w
                break
        rt.width = w0
        if best < w0 - 1e-6:
            _rewidth(ctx, m, tag, rt, best)
            n += 1
    if n:
        quote(ctx, m)
        m.notes.append(f"{n} hop(s) narrowed within {tol:.0%} of the wide loop")
    return n


GUARDED = ("cell", "path", "decap", "crystal", "chain")      # modules routed both ways (_entry_guard)
_STATE = ("copper", "hops", "vias", "physics", "status", "notes", "flags", "hazards")
_STATUS_RANK = {"routed": 2, "partial": 1}


def _state(m):
    return {k: getattr(m, k) for k in _STATE} | {"spec": m.spec}


def _reset(m, spec):
    m.copper, m.hops, m.vias, m.physics = [], {}, {}, {}
    m.status, m.notes, m.flags, m.hazards = "pending", [], [], []
    m.spec = dict(spec)


def _restore(m, st):
    for k, v in st.items():
        setattr(m, k, v)


def _readd(sp, items):
    """Put copper taken out with Space.remove back."""
    for it in items:
        for l in it.layers:
            if l in sp.items:
                sp.items[l].append(it)
        sp.routed.append(it)
    sp.invalidate()


def _acute(m):
    return any("centre_acute" in (r.entries if r is not None else ()) for r in m.hops.values())


def _entry_guard(ctx, m, fn):
    """The module routed twice: with rule-D entries ranked by its physics (_entry_by_physics),
    and with the old entries only; the old routing is kept only when its quote is lower, it
    routes as many hops, and none of its entries is acute (> 45 degrees, never allowed). A hop
    choice cannot see a module whose hops join other pads with one entry than the other (aifryz
    Y1). Reported in m.physics["entry_guard"]."""
    gr, sp = ctx.gr, ctx.sp
    spec0 = dict(m.spec)
    before = {id(it) for it in sp.routed}
    fn(ctx, m)
    trim_widths(ctx, m)
    a_items = [it for it in sp.routed if id(it) not in before]
    a_state, va = _state(m), m.physics.get("value")
    sp.remove(a_items)
    _reset(m, spec0)
    gr.force_old = True
    try:
        fn(ctx, m)
        trim_widths(ctx, m)
    finally:
        gr.force_old = False
    b_items = [it for it in sp.routed if id(it) not in before]
    vb = m.physics.get("value")
    hops_a = sum(r is not None for r in a_state["hops"].values())
    hops_b = sum(r is not None for r in m.hops.values())
    keep_b = (vb is not None and va is not None and vb < va * (1 - 1e-6) and not _acute(m)
              and hops_b >= hops_a and _STATUS_RANK.get(m.status, 0) >= _STATUS_RANK.get(a_state["status"], 0))
    if keep_b:
        for r in m.hops.values():
            if r is not None:
                r.entries = ["physics_exception" if e == "centre" else e for e in r.entries]
        m.physics["entry_guard"] = dict(kept="old", rule_d=va, old=vb)
        gr.stats["guard_old"] = gr.stats.get("guard_old", 0) + 1
        return m
    b_acute = _acute(m)
    sp.remove(b_items)
    _readd(sp, a_items)
    _restore(m, a_state)
    m.physics["entry_guard"] = dict(kept="rule_d", rule_d=va, old=vb, old_acute=b_acute)
    gr.stats["guard_rule_d"] = gr.stats.get("guard_rule_d", 0) + 1
    return m


def route_module(ctx, m):
    fn = ROUTERS.get(m.kind)
    if fn is None:
        m.status = "skipped"
        return m
    try:
        if m.kind in GUARDED and getattr(ctx.gr, "pad_entry", "centre") == "centreline" \
                and _opt(ctx, "entry_guard"):
            return _entry_guard(ctx, m, fn)
        fn(ctx, m)
        trim_widths(ctx, m)
        return m
    except Exception as e:  # noqa: BLE001 - one module must not stop the others
        import traceback
        m.status = "error"
        m.notes.append(f"{type(e).__name__}: {e}")
        ctx.log(f"module {m.id}: {type(e).__name__}: {e}\n{traceback.format_exc()}")
        return m
