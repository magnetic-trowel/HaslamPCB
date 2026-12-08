# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Local ground groups (SPEC `local[:oneport][:keep]`) and return vias (SPEC `retvias`).

Ground is split by what flows in it, from the netlist and the circuit brief (`design.brief`), before anything is
placed:

  cell     a commutation cell's power ground: the ground pads of its loop (input capacitor, low-side switch or
           the converter IC's power-ground pins), of its other owned input capacitors (ownership >= OWNED, across the
           loop's own rail) and of its low-side switch / rectifier. Port: the input capacitor's ground pad.
  decap    each owned decoupling capacitor's ground pad with the IC ground pin nearest the power pin it serves (in
           the IC's own frame). Port: the IC's ground pin.
  crystal  load-capacitor grounds with the oscillator IC's ground pin.
Groups that share a pad merge (a converter IC's power ground serves its cell and its bypass capacitor).
A cell whose loop a stage module holds (haslam.elastic.stages) is no group: the stage's copper is its ground.

Hooks (haslam.elastic.grounds):
  ground_conns       a group's pads are joined by ground bands of their own (a spanning tree over the group at the
                     current poses);
  ground_band        those bands: width from the loop current (power_copper.current_need, MIN_W..MAX_W), the
                     group's tension (cell CELL_TENSION, decap/crystal DECAP_TENSION), rank 0 (planned and drawn
                     first);
  ground_links, ground_seed_links   the groups pull before any plan exists and in the seed;
  ground_served      with :oneport a group's pads other than its port get no stub or pour service of their own
                     ('skip'): the group joins the rest of ground only at its port (a part-attached via, earlier in
                     the SPEC, still serves its pad);
  ground_keep        with :keep the other layer under each cell's loop polygon is closed to other nets.
retvias (ground_drawn): every drawn via of a net that needs a return (tension >= RETURN_TENSION, or a known edge
  from haslam.physics.return_path) gets a ground via within RETURN_REACH where one is legal and lands in the
  drawer's own fill model of the ground pour (pieces >= FILL_PIECE_MIN mm2) on every layer.

Measured (2 seeds x 3 boards, older planner): hot-loop inductance 2-5x lower on every cell; return-via coverage
from about 0-10 % to 50-100 %. Not merged (measured worse or not run): explicit hot-side loop bands, wider via sites
for hot nets, ground pairs for two-pin hot nets, cells built on the fly as rigid modules (plan._module_bonds, the
general part of that work, is in the planner).
"""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np
import shapely
import shapely.ops
from shapely.geometry import MultiPoint, Point

CELL_TENSION = 10.0      # a hot loop's ground side: pulls its pads together harder than anything else
DECAP_TENSION = 6.0
CRYSTAL_TENSION = 6.0
MIN_W = 0.4              # mm: a group band is never thinner (short and wide: inductance and the neck rule)
MAX_W = 1.5              # mm: nor wider (the pour carries the DC; the band is the AC loop's own copper)
RETURN_TENSION = 3.0     # nets at or above this get a return via beside each of their vias
FILL_PIECE_MIN = 20.0    # mm2: a ground fill piece this large is taken as part of the plane (return vias land there)
RETURN_REACH = 2.0       # mm: centre to centre, signal via to its ground via
KEEP_GROW = 0.3          # mm around a cell's loop polygon closed to other nets on the other layer
OWNED = 0.5              # a decap capacitor is the IC's own at this ownership (as critical_recheck.decap_pairs)


@dataclass
class Group:
    id: str
    kind: str                       # cell | decap | crystal
    net: str
    pads: list                      # [(body, pad)]
    port: tuple                     # (body, pad): where the group joins system ground
    current: float = 0.0            # A, the loop's switched current (cells), 0 unknown
    width: float = MIN_W
    tension: float = CELL_TENSION
    loop: list = field(default_factory=list)   # cells: [(body, pad)] loop terminals in order (hot nets + ground)
    hot_nets: list = field(default_factory=list)
    members: list = field(default_factory=list)   # structure ids merged into this group


# ---- groups from the brief --------------------------------------------------------------------------------------

def _pad_index(design):
    """(ref, pad number) -> [(body, pad)], and ref -> body."""
    out, body_of = {}, {}
    for bi, b in enumerate(design.bodies):
        for r in b.refs:
            body_of[r] = bi
        for pi, p in enumerate(b.pads):
            out.setdefault((p.ref, str(p.number)), []).append((bi, pi))
    return out, body_of


def _ref(design, u):
    if not isinstance(u, str):
        return None
    rev = getattr(design, "_uuid_ref", None)
    if rev is None:
        rev = design._uuid_ref = {v: k for k, v in design.uuids.items()}
    return rev.get(u, u if u in {r for b in design.bodies for r in b.refs} else None)


def _pads_on(design, ref, net, numbers=None):
    idx, body_of = _pad_index(design)
    bi = body_of.get(ref)
    if bi is None:
        return []
    out = []
    for pi, p in enumerate(design.bodies[bi].pads):
        if p.ref == ref and p.net == net and (numbers is None or str(p.number) in numbers):
            out.append((bi, pi))
    return out


def _local_xy(design, bp):
    """A pad's centre in its body's local frame (pose independent)."""
    c = design.bodies[bp[0]].pads[bp[1]].shape.centroid
    return np.array([c.x, c.y])


def _nearest_pad(design, cands, target):
    """The candidate (body, pad) nearest `target` (a pad of the same body), in the body's frame."""
    if not cands:
        return None
    t = _local_xy(design, target) if target is not None else None
    if t is None:
        return cands[0]
    return min(cands, key=lambda bp: float(np.linalg.norm(_local_xy(design, bp) - t)) if bp[0] == target[0]
               else 1e9)


def _width(design, net, amps):
    from haslam.route.power_copper import current_need
    w = current_need(amps) if amps and amps > 0 else 0.0
    return float(min(MAX_W, max(MIN_W, w, design.min_width)))


def find_groups(design, decap=True):
    """[Group] of `design` from its brief (see the module docstring)."""
    brief = getattr(design, "brief", None) or {}
    structs = brief.get("structures") or []
    raw = []
    for s in structs:
        kind = s.get("kind")
        if kind == "commutation_cell":
            g = _cell_group(design, s)
        elif kind == "decap" and decap:
            raw += _decap_groups(design, s)
            continue
        elif kind in ("crystal", "oscillator") and decap:
            g = _crystal_group(design, s)
        else:
            continue
        if g is not None:
            raw.append(g)
    return _merge(design, raw)


def _loop_pins(design, s):
    """The cell's loop terminals as [(ref, [numbers])]."""
    out = []
    for e in s.get("loop") or []:
        if not (isinstance(e, (list, tuple)) and len(e) >= 2):
            continue
        ref = _ref(design, e[0])
        pins = e[1] if isinstance(e[1], list) else [e[1]]
        if ref:
            out.append((ref, [str(p) for p in pins]))
    return out


def _cell_group(design, s):
    gnd = s.get("gnd") or s.get("ret")
    if gnd not in design.nets:
        return None
    loop = _loop_pins(design, s)
    pads, port, loop_pads = [], None, []
    for k, (ref, pins) in enumerate(loop):
        for net in {design.bodies[bp[0]].pads[bp[1]].net for bp in
                    [x for n in pins for x in _pad_index(design)[0].get((ref, n), [])]}:
            ps = _pads_on(design, ref, net, set(pins))
            loop_pads += ps
            if net == gnd:
                pads += ps
    stage_b = {bp[0] for bp in loop_pads}
    if len(stage_b) == 1 and getattr(design.bodies[next(iter(stage_b))], "stage", None) is not None:
        return None             # a stage module holds this loop with its own copper and vias (grounds/stage.py)
    # the port: the loop's last ground terminal (the input capacitor's return), else the first ground pad
    for ref, pins in reversed(loop):
        ps = _pads_on(design, ref, gnd, set(pins))
        if ps:
            port = ps[0]
            break
    # the loop's other capacitors: owned ones across the loop's own rail (the input side, where the current is
    # switched; output capacitors carry the inductor's ripple, not the edges, and may sit anywhere on the rail)
    cp = s.get("caps_p") or {}
    rail = s.get("rail")
    caps = [c for c in (s.get("caps") or []) if cp.get(c, 1.0) >= OWNED] + list(s.get("input_caps") or [])
    for u in caps:
        ref = _ref(design, u)
        if ref and _pads_on(design, ref, rail):
            pads += _pads_on(design, ref, gnd)
    sw = s.get("switches") or {}
    for u in ([sw.get("low"), sw.get("rectifier")] if isinstance(sw, dict) else []):
        ref = _ref(design, u)
        if ref:
            pads += _pads_on(design, ref, gnd)
    pads = sorted(set(pads))
    if len(pads) < 2 or port is None:
        return None
    I = float(((s.get("excite") or {}).get("I")) or 0.0)
    hot = list(dict.fromkeys(n for n in (s.get("rail"), s.get("sw"), s.get("vin"))
                             if isinstance(n, str) and n in design.nets))
    return Group(s.get("id", "cell"), "cell", gnd, pads, port, current=I, width=_width(design, gnd, I),
                 tension=CELL_TENSION, loop=loop_pads, hot_nets=hot, members=[s.get("id", "cell")])


def _decap_groups(design, s):
    gnd = s.get("ground")
    ic = _ref(design, s.get("ic"))
    if gnd not in design.nets or ic is None:
        return []
    gpins = [str(p) for p in s.get("ground_pins") or []]
    ppins = [str(p) for p in s.get("power_pins") or []]
    if not gpins or not ppins:
        return []
    ic_g = _pads_on(design, ic, gnd, set(gpins))
    rail = s.get("rail")
    ic_p = _pads_on(design, ic, rail, set(ppins)) if rail in design.nets else []
    if not ic_g:
        return []
    pc = s.get("pin_caps") or {}
    out = []
    cp = s.get("caps_p") or {}
    caps = [c for c in (s.get("caps") or []) if cp.get(c, 1.0) >= OWNED]   # shared caps are not this IC's
    for k, u in enumerate(caps):
        ref = _ref(design, u)
        if ref is None:
            continue
        cg = _pads_on(design, ref, gnd)
        if not cg:
            continue
        pin = next((p for p, cs in pc.items() if u in cs), None)
        target = None
        if pin is not None:
            target = next((bp for bp in ic_p if str(design.bodies[bp[0]].pads[bp[1]].number) == str(pin)), None)
        if target is None and ic_p:
            target = ic_p[k % len(ic_p)]
        g = _nearest_pad(design, ic_g, target)
        out.append(Group(f"{s.get('id', 'decap')}:{ref}", "decap", gnd, sorted({cg[0], g}), g, current=0.0,
                         width=_width(design, gnd, 0.0), tension=DECAP_TENSION, hot_nets=[rail] if rail else [],
                         members=[s.get("id", "decap")]))
    return out


def _crystal_group(design, s):
    gnd = s.get("ground") or s.get("gnd") or next((n for n, r in ((design.brief or {}).get("nets") or {}).items()
                                                  if (r or {}).get("role") == "ground"), None)
    if gnd not in design.nets:
        return None
    caps = []
    for k in ("load_caps", "load_caps_xin", "load_caps_xout", "caps"):
        v = s.get(k)
        caps += v if isinstance(v, list) else [v] if v else []
    pads = []
    for u in caps:
        ref = _ref(design, u)
        if ref:
            pads += _pads_on(design, ref, gnd)
    ic = _ref(design, s.get("ic") or s.get("driver") or s.get("mcu"))
    port = None
    if ic:
        icg = _pads_on(design, ic, gnd)
        port = icg[0] if icg else None
        if port:
            pads.append(port)
    pads = sorted(set(pads))
    if len(pads) < 2:
        return None
    return Group(s.get("id", "crystal"), "crystal", gnd, pads, port or pads[0], width=_width(design, gnd, 0.0),
                 tension=CRYSTAL_TENSION, members=[s.get("id", "crystal")])


def _merge(design, raw):
    """Groups sharing a pad become one; the strongest kind (cell > crystal > decap) keeps its port."""
    rank = {"cell": 0, "crystal": 1, "decap": 2, "pair": 3}
    parent = list(range(len(raw)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    owner = {}
    for i, g in enumerate(raw):
        for p in g.pads:
            if p in owner:
                parent[find(i)] = find(owner[p])
            else:
                owner[p] = i
    by = {}
    for i in range(len(raw)):
        by.setdefault(find(i), []).append(raw[i])
    out = []
    for gs in by.values():
        gs.sort(key=lambda g: (rank[g.kind], -g.current))
        head = gs[0]
        pads = sorted({p for g in gs for p in g.pads})
        loop = list(head.loop)
        for g in gs[1:]:
            loop += [p for p in g.loop if p not in loop]
        hot = []
        for g in gs:
            hot += [n for n in g.hot_nets if n not in hot]
        out.append(Group(head.id, head.kind, head.net, pads, head.port, current=max(g.current for g in gs),
                         width=max(g.width for g in gs), tension=max(g.tension for g in gs), loop=loop, hot_nets=hot,
                         members=[m for g in gs for m in g.members]))
    return out




# ---- schemes ----------------------------------------------------------------------------------------------------

class Local:
    name = "local"

    def __init__(self, design, value, opts):
        self.oneport = "oneport" in opts
        self.keep_on = "keep" in opts
        self.groups, self.pad_group = [], {}

    def setup(self, design):
        self.groups = find_groups(design)
        self.pad_group = {tuple(p): gi for gi, g in enumerate(self.groups) for p in g.pads}
        return dict(groups=describe(design, self.groups), oneport=self.oneport, keep=self.keep_on)

    def conns(self, design, name):
        from ..plan import _bonded_groups, _tree
        out, sig = [], []
        for g in self.groups:
            if g.net != name:
                continue
            _tree(design, name, _bonded_groups(design, list(g.pads)), out)
            sig.append((g.id, tuple(g.pads)))
        return out, tuple(sig)

    def served(self, design, bi, pi):
        if not self.oneport:
            return None
        gi = self.pad_group.get((bi, pi))
        if gi is None or tuple(self.groups[gi].port) == (bi, pi):
            return None
        return "skip"

    def band(self, design, band):
        if band.a == band.b:
            return None
        ga, gb = self.pad_group.get(tuple(band.a)), self.pad_group.get(tuple(band.b))
        if ga is None or ga != gb or band.net != self.groups[ga].net:
            return None
        g = self.groups[ga]
        return g.width, g.tension, 0

    def links(self, design):
        from ..plan import _bonded_groups, _tree
        out = []
        for g in self.groups:
            conns = []
            _tree(design, g.net, _bonded_groups(design, list(g.pads)), conns)
            out += [(a, b, g.tension, g.width) for _n, a, b in conns]
        return out

    def seed_links(self, design):
        out = []
        for g in self.groups:
            bs = sorted({p[0] for p in g.pads})
            k = len(bs)
            out += [(bs[i], bs[j], g.tension * 2.0 / k) for i in range(k) for j in range(i + 1, k)]
        return out

    def keep(self, design):
        """The other layer under every cell's loop polygon (:keep)."""
        if not self.keep_on:
            return []
        keep = []
        for g in self.groups:
            if g.kind != "cell":
                continue
            pts = [design.pad_point(*p) for p in (g.loop or g.pads)]
            if len(pts) < 3:
                continue
            poly = MultiPoint(pts).convex_hull
            if poly.area < 1e-6:
                continue
            b = design.bodies[g.loop[0][0]] if g.loop else design.bodies[g.port[0]]
            own = design.layers[0] if b.side == "F" else design.layers[-1]
            keep += [(L, poly.buffer(KEEP_GROW)) for L in design.layers if L != own]
        return keep

    def report(self, design):
        return dict(groups=len(self.groups))


class RetVias:
    name = "retvias"

    def __init__(self, design, value, opts):
        self.last = None

    def setup(self, design):
        from . import ground_net
        self.G = ground_net(design)
        return dict(net=self.G, reach_mm=RETURN_REACH)

    def drawn(self, ctx, design, drawn):
        self.last = return_vias(ctx, design, drawn, self.G)
        return self.last

    def report(self, design):
        return self.last


def make(design, name, value, opts):
    return RetVias(design, value, opts) if name == "retvias" else Local(design, value, opts)


# ---- return vias --------------------------------------------------------------------------------------------------

def _edge_nets(design):
    """Signal nets with a known edge (haslam.physics.return_path.net_edges: intent, driver family, interface)."""
    e = getattr(design, "_edge_nets", None)
    if e is None:
        try:
            from haslam.physics.return_path import net_edges
            e = set(net_edges(getattr(design, "brief", None) or {})[0])
        except Exception:      # noqa: BLE001 - no brief: tension only
            e = set()
        design._edge_nets = e
    return e


def needs_return(design, net):
    """A net whose vias want a ground via beside them: hot (tension >= RETURN_TENSION) or with a known edge."""
    s = design.nets.get(net)
    if s is None or s.plane or net in set(design.plane_layers.values()):
        return False
    gn = getattr(design, "ground_nets", None) or ()
    if net in gn:
        return False
    return s.tension >= RETURN_TENSION or net in _edge_nets(design)


def return_vias(ctx, design, drawn, gnd):
    """Add a ground via within RETURN_REACH of every drawn via of a net that needs a return, where one is legal on
    every layer and lands in ground fill on every layer. Returns {signal_vias, had, added, no_room}."""
    from .. import realise as R
    rep = dict(signal_vias=0, had=0, added=0, no_room=0)
    if gnd is None or gnd not in design.nets:
        return rep
    pours = getattr(design, "pours", None) or []
    ns = design.nets[gnd]
    r = ns.via_size / 2
    # where the ground fill will be (realise's model of KiCad's fill), in its large pieces only, on every layer: a
    # via in a zone outline the fill does not reach is a ground island KiCad reports unconnected
    holes, hr = R._Holes(design), R._hole_rules(design)
    cover = None
    for L in design.layers:
        a = shapely.union_all([g for n, LL, g in pours if n == gnd and LL == L]) if pours else None
        if a is None or a.is_empty:
            rep["note"] = f"no {gnd} pour on {L}"
            return rep
        pieces = R._pour_fill(design, ctx, gnd, L, a, drawn.tracks, drawn.vias, holes, hr)
        big = [p for p in pieces if p.area >= FILL_PIECE_MIN]
        if not big:
            return rep
        f = shapely.union_all(big).buffer(-0.5 * r)
        cover = f if cover is None else cover.intersection(f)
    if cover is None or cover.is_empty:
        return rep
    drill = ns.via_drill
    c = ctx.clr(gnd)
    gv = [(v.x, v.y) for v in drawn.vias if v.net == gnd]
    for b in design.bodies:          # part-attached ground vias count as returns too
        for s in getattr(b, "ground_slots", None) or []:
            (x, y), = b.to_board([s["via"]])
            gv.append((float(x), float(y)))
    for v in list(drawn.vias):
        if not needs_return(design, v.net):
            continue
        rep["signal_vias"] += 1
        if any(math.hypot(x - v.x, y - v.y) <= RETURN_REACH for x, y in gv):
            rep["had"] += 1
            continue
        area = Point(v.x, v.y).buffer(RETURN_REACH, quad_segs=8).intersection(cover)
        reg = R._via_region(ctx, gnd, c, r, area, drill)
        if reg.is_empty:
            rep["no_room"] += 1
            continue
        inner = reg.buffer(-1e-3)
        q = shapely.ops.nearest_points(inner if not inner.is_empty else reg, Point(v.x, v.y))[0]
        R._add_stitch_via(ctx, drawn, gnd, q.x, q.y, 2 * r, drill)
        drawn.via_origin[-1] = "return"
        gv.append((q.x, q.y))
        rep["added"] += 1
    return rep


def describe(design, groups):
    out = []
    for g in groups:
        refs = sorted({design.bodies[p[0]].pads[p[1]].ref for p in g.pads})
        port = design.bodies[g.port[0]].pads[g.port[1]]
        out.append(dict(id=g.id, kind=g.kind, net=g.net, parts=refs, pads=len(g.pads), current=round(g.current, 4),
                        width=round(g.width, 3), tension=g.tension, port=f"{port.ref}.{port.number}"))
    return out
