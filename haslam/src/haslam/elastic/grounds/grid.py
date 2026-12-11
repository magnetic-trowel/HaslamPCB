# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""EXPERIMENTAL, opt-in (SPEC `grid[=PITCH][:key=value...]`). Gridded ground for two-layer boards (Ott): ground
strips one way on the top layer, the other way on the bottom, a stitching via at every crossing. Ground becomes a planned net from the start: every ground pad joins the lattice
(or another ground pad) by a band the planner routes like any other.

The lattice is a function of the poses. `lay(design)` cuts the strips around every body (courtyard on the body's
side, both sides for through-hole parts) and other nets' copper, keeps a via where an F strip crosses a B strip
and the via is legal, drops the pieces no via joins, and stores the result as the pads of one fixed "ghost" body
(the last body; pads of the ground net, pad number G<component> so the planner treats each connected lattice
component as one bonded group). The planner then sees the strips as walls for other nets and as copper the
ground bands may end on; relax sees ground bands pulling ground pads towards the strips. `finish` writes the
strips as tracks (split at the crossings) and the stitches as vias.

Measured (older planner, 3 boards): ground opens go to about 0, cells shrink 5-10x and load-to-source resistance
2-3x, but signals pay 1-8 opens per board and about 2x the vias: more than the ground opens it removes. Use it on
boards with room and fast edges, not by default. The best measured setting is
`grid=8:width=0.6:planecost=1:room=1.0:link=0.25:dir=1.5`.

Configuration (SPEC options; the value of `grid=` is the pitch):
    pitch      mm between strips (both directions)
    width      strip width, mm (at least the class width; `current` widens it)
    current    1: strip width from the ground net's DC current shared over the strips a cut line crosses
    pour       'keep' (the pour fills the cells; the lattice is a guaranteed minimum under it) | 'drop' (pure grid)
    dir        >1: per-layer direction preference for every other net (top along the top strips, bottom along
               the bottom ones): a step across costs `dir` times its length
    planecost  signal price on the poured layers while the grid is on (default: unchanged)
    link       width of the bands joining ground pads to the lattice, mm (default: class width, at most 0.5)
    planned    0 (with the pour kept): the ground net stays a pour net (pads over the pour are served, the rest
               stubbed as before); the lattice is only a backbone the pour fills around
    lattice    0: no lattice, only the direction preference (control arm for `dir`)
    hdir       'F' layer strips: 'h' (horizontal, default) or 'v'
    bridge     1: a lattice line its own layer cannot carry past a part continues on the other layer (a via at
               each end), so lines stay whole under single-sided parts
    room       extra mm a strip keeps from courtyards (a strip squeezing through a narrow gap between two parts
               takes the room the parts' own bands need)
"""
from __future__ import annotations

from haslam import settings as _settings

import math
import re

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, box

from ..model import ALL, Body, PadShape, ViaSite

PIECE = 2.0          # mm: strips are cut into pads this long (pad centres steer the planner's spanning tree)
QUANT = 0.25         # mm: strip ends snap inward to this lattice, so a small body move rarely changes the strips
MIN_SEG = 1.0        # mm: shorter strip pieces are dropped
MARGIN = 0.25        # mm kept from courtyards beyond the copper clearance (bodies still move a little)

DEFAULTS = dict(pitch=8.0, width=0.6, current=0, pour="keep", dir=1.0, planecost=None, link=None,
                hdir="h", room=0.0, bridge=0, lattice=1, planned=1)


def parse(text):
    cfg = {}
    for item in (text or "").split(","):
        if "=" not in item:
            continue
        k, v = (x.strip() for x in item.split("=", 1))
        if k not in DEFAULTS:
            raise ValueError(f"grid: unknown option {k}")
        d = DEFAULTS[k]
        cfg[k] = v if isinstance(d, str) else (float(v) if v not in ("", "none", "None") else None)
    return _settings.merge("ground_grid", DEFAULTS, cfg)


def ground_net(design):
    planes = list(design.plane_layers.values())
    if planes:
        return max(set(planes), key=planes.count)
    for n in design.nets:
        if n.upper().lstrip("/") in ("GND", "GROUND", "0V", "VSS"):
            return n
    return None


class State:
    def __init__(self, design, cfg):
        self.cfg = cfg
        self.net = ground_net(design)
        self.index = None             # ghost body index
        self.active = False           # the lattice is laid
        self.segs = []                # [(layer, (x0, y0), (x1, y1), comp)]
        self.vias = []                # [(x, y)]
        self.key = None
        self.lays = 0
        self.orig = None


def _set_dir(design, cfg):
    if cfg["dir"] and cfg["dir"] > 1.0:
        a = float(cfg["dir"])
        top, bot = design.layers[0], design.layers[-1]
        h = cfg.get("hdir", "h") == "h"
        design.ground_dir = {top: (1.0, a) if h else (a, 1.0), bot: (a, 1.0) if h else (1.0, a)}


def state(design):
    return getattr(design, "grid", None)


# ---- activation ---------------------------------------------------------------------------------------------------

def _activate(design, st):
    """Ground becomes a planned net; pour and prices per the configuration."""
    cfg = st.cfg
    spec = design.nets[st.net]
    st.orig = dict(plane=spec.plane, width=spec.width, plane_cost=design.plane_cost,
                   plane_layers=dict(design.plane_layers), pours=list(getattr(design, "pours", []) or []))
    if cfg.get("planned", 1) or cfg["pour"] == "drop":
        spec.plane = False
        link = cfg.get("link")
        spec.width = float(link) if link else max(design.min_width, min(spec.width, 0.5))
        spec.neck = min(spec.neck, spec.width)
    if cfg.get("planecost") is not None:
        design.plane_cost = float(cfg["planecost"])
    if cfg["pour"] == "drop":
        design.pours = [p for p in st.orig["pours"] if p[0] != st.net]
        design.plane_layers = {L: n for L, n in design.plane_layers.items() if n != st.net}
    # the ground net still pays no plane price (plan._Graph._ground)
    design.ground_nets = set(st.orig["plane_layers"].values()) | {st.net}
    _set_dir(design, cfg)
    ghost = Body("GNDGRID", (), [], box(-1e4, -1e4, -1e4 + 0.01, -1e4 + 0.01), fixed=True,
                 part_poses={})
    ghost.ghost = True
    design.bodies.append(ghost)
    st.index = len(design.bodies) - 1
    st.active = True


# ---- the lattice ----------------------------------------------------------------------------------------------------

def _strip_width(design, st):
    w = max(float(st.cfg["width"]), design.min_width)
    if st.cfg.get("current"):
        amps = design.nets[st.net].current or 0.0
        if amps > 0:
            from haslam.route.power_copper import current_need
            b = design.outline.bounds
            # a cut across the board meets this many strips of one layer; they share the return current
            n = max(1, int(min(b[2] - b[0], b[3] - b[1]) / st.cfg["pitch"]))
            w = max(w, float(current_need(amps / n)))
    return w


def _obstacles(design, st, layer, w, rules):
    """Where strip centre lines of `layer` may not go: other bodies' courtyards on that side, other nets'
    copper, keep-outs; all grown by the clearance and half the strip width."""
    geoms = []
    net = st.net
    for bi, b in enumerate(design.bodies):
        if bi == st.index:
            continue
        side_layer = design.layers[0] if b.side == "F" else design.layers[-1]
        on = b.both_sides or side_layer == layer
        if on and b.outline is not None:
            geoms.append(shapely.buffer(b.place(b.outline), w / 2 + rules.maxclr + MARGIN
                                        + float(st.cfg.get("room") or 0.0)))
        for p in b.pads:
            if layer in design.pad_layers(b, p) and p.net != net:
                geoms.append(shapely.buffer(b.place(p.shape), w / 2 + rules.pair(net, p.net) + MARGIN))
            if p.drill > 0:
                geoms.append(shapely.buffer(b.place(p.shape), w / 2 + rules.pair(net, p.net) + MARGIN))
        for c in b.copper:
            if layer in design.pad_layers(b, c) and c.net != net:
                geoms.append(shapely.buffer(b.place(c.shape), w / 2 + rules.pair(net, c.net) + MARGIN))
    for poly, lays, kinds in design.keepouts:
        if ("tracks" in kinds or "pours" in kinds) and (layer in lays or ALL in lays):
            geoms.append(shapely.buffer(poly, w / 2 + MARGIN))
    return shapely.union_all(geoms) if geoms else Polygon()


def _cut(line_pts, region, obst, horizontal):
    """Pieces [(t0, t1)] of one lattice line inside `region` and out of `obst`, ends snapped inward."""
    ln = LineString(line_pts)
    g = ln.intersection(region)
    if not g.is_empty and not obst.is_empty:
        g = g.difference(obst)
    out = []
    for piece in getattr(g, "geoms", [g]):
        if piece.is_empty or piece.geom_type != "LineString":
            continue
        xy = np.asarray(piece.coords)
        t = xy[:, 0] if horizontal else xy[:, 1]
        t0, t1 = math.ceil(t.min() / QUANT - 1e-9) * QUANT, math.floor(t.max() / QUANT + 1e-9) * QUANT
        if t1 - t0 >= MIN_SEG:
            out.append((t0, t1))
    return out


def lay(design):
    """(Re-)lay the lattice at the current poses. Returns True when the ghost pads changed."""
    st = state(design)
    if st is None:
        return False
    if not st.active:
        _activate(design, st)
    from ..realise import _Rules, _hole_rules
    rules = _Rules(design)
    hr = _hole_rules(design)
    spec = design.nets[st.net]
    pitch = float(st.cfg["pitch"])
    w = _strip_width(design, st)
    vsize = max(spec.via_size, (getattr(design, "hole_rules", None) or {}).get("via_diameter_min") or 0.0)
    vdrill = max(spec.via_drill, (getattr(design, "hole_rules", None) or {}).get("via_drill_min") or 0.0)
    top, bot = design.layers[0], design.layers[-1]
    h_top = st.cfg.get("hdir", "h") == "h"
    edge = max(design.edge_clearance, hr["edge"])
    region = design.outline.buffer(-(edge + w / 2 + 0.01), join_style="mitre")
    minx, miny, maxx, maxy = design.outline.bounds
    cx, cy = (minx + maxx) / 2, (miny + maxy) / 2
    lines = []         # (horizontal, coord, preferred layer)
    n = int((maxy - miny) / 2 / pitch) + 1
    lines += [(True, cy + k * pitch, top if h_top else bot) for k in range(-n, n + 1) if miny < cy + k * pitch < maxy]
    n = int((maxx - minx) / 2 / pitch) + 1
    lines += [(False, cx + k * pitch, bot if h_top else top) for k in range(-n, n + 1) if minx < cx + k * pitch < maxx]
    obst = {L: _obstacles(design, st, L, w, rules) for L in (top, bot)}

    def cut(horizontal, c, layer):
        pts = [(minx - 1, c), (maxx + 1, c)] if horizontal else [(c, miny - 1), (c, maxy + 1)]
        return _cut(pts, region, obst[layer], horizontal)
    # via legality: copper clearance to other nets' copper on every layer, hole rules to every hole
    others = []
    for bi, b in enumerate(design.bodies):
        if bi == st.index:
            continue
        for p in b.pads:
            if p.net != st.net:
                g = b.place(p.shape)
                need = vsize / 2 + rules.pair(st.net, p.net)
                if p.drill > 0:
                    need = max(need, vdrill / 2 + p.drill / 2 + max(hr["h2h_pad"], 0.0),
                               vdrill / 2 + hr["pth"] + 0.0)
                others.append((g, need + 0.02))
            elif p.drill > 0:
                others.append((b.place(p.shape), vdrill / 2 + p.drill / 2 + hr["h2h_pad"] + 0.02))
        for c in b.copper:
            if c.net != st.net:
                others.append((b.place(c.shape), vsize / 2 + rules.pair(st.net, c.net) + 0.02))
    tree = shapely.STRtree([g for g, _ in others]) if others else None
    reach = max([r for _, r in others], default=1.0)
    vregion = design.outline.buffer(-(edge + vsize / 2 + 0.01), join_style="mitre")

    def via_ok(x, y):
        pt = Point(x, y)
        if not vregion.contains(pt):
            return False
        if tree is not None:
            for k in tree.query(pt, predicate="dwithin", distance=reach):
                g, need = others[int(k)]
                if g.distance(pt) < need:
                    return False
        return True
    segs = []          # (layer, horizontal, coord, t0, t1)
    vias, links = [], []
    bridge = bool(st.cfg.get("bridge"))
    r = vsize / 2
    for horizontal, c, layer in lines:
        mine = cut(horizontal, c, layer)
        base = len(segs)
        segs += [(layer, horizontal, c, t0, t1) for t0, t1 in mine]
        if not bridge or len(mine) < 2:
            continue
        # a gap the preferred layer cannot cross (a part on that side) is bridged on the other layer, a via at
        # each end, where the other layer is free along the whole gap
        other = bot if layer == top else top
        free = cut(horizontal, c, other)
        for k in range(len(mine) - 1):
            ta, tb = mine[k][1] - r, mine[k + 1][0] + r
            if ta < mine[k][0] or tb > mine[k + 1][1]:
                continue
            span = next(((u0, u1) for u0, u1 in free if u0 <= ta and tb <= u1), None)
            if span is None:
                continue
            pa_ = (ta, c) if horizontal else (c, ta)
            pb_ = (tb, c) if horizontal else (c, tb)
            if not (via_ok(*pa_) and via_ok(*pb_)):
                continue
            j = len(segs)
            segs.append((other, horizontal, c, ta, tb))
            links.append((base + k, j, len(vias)))
            vias.append(pa_)
            links.append((base + k + 1, j, len(vias)))
            vias.append(pb_)
    # crossings: a via where two strips of different layers cross (if legal); same layer: joined copper
    joins = []
    hs = [i for i, s in enumerate(segs) if s[1]]
    vs = [i for i, s in enumerate(segs) if not s[1]]
    taken = set(vias)
    for i in hs:
        Li, _, y, x0, x1 = segs[i]
        for j in vs:
            Lj, _, x, y0, y1 = segs[j]
            if not (x0 <= x <= x1 and y0 <= y <= y1):
                continue
            if Li == Lj:
                joins.append((i, j))
                continue
            if (x, y) in taken or not via_ok(x, y):
                continue
            taken.add((x, y))
            links.append((i, j, len(vias)))
            vias.append((x, y))
    # components; pieces no via joins are dropped
    parent = list(range(len(segs)))

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a
    has_via = set()
    for i, j, _v in links:
        parent[find(i)] = find(j)
        has_via.add(i)
        has_via.add(j)
    for i, j in joins:
        parent[find(i)] = find(j)
    roots = sorted({find(i) for i in has_via})
    comp = {r: k for k, r in enumerate(roots)}
    keep = [i for i in range(len(segs)) if find(i) in comp]
    key = (tuple((segs[i][0], segs[i][2], segs[i][3], segs[i][4]) for i in keep), tuple(vias), round(w, 4))
    if key == st.key:
        return False
    st.key = key
    st.width = w
    st.via = (vsize, vdrill)
    pads = []
    st.segs = []
    for i in keep:
        layer, horiz, c, t0, t1 = segs[i]
        cno = f"G{comp[find(i)]}"
        st.segs.append((layer, (t0, c) if horiz else (c, t0), (t1, c) if horiz else (c, t1), cno))
        # pads on a fixed lattice of PIECE along the line
        cuts = [t0] + [k * PIECE for k in range(math.floor(t0 / PIECE) + 1, math.ceil(t1 / PIECE))] + [t1]
        for a, b in zip(cuts[:-1], cuts[1:]):
            if b - a < 1e-6:
                continue
            shape = box(a, c - w / 2, b, c + w / 2) if horiz else box(c - w / 2, a, c + w / 2, b)
            pads.append(PadShape("GNDGRID", cno, st.net, shape, (layer,)))
    st.vias = []
    for i, j, v in links:
        x, y = vias[v]
        st.vias.append((x, y, f"G{comp[find(i)]}"))
        pads.append(PadShape("GNDGRID", f"G{comp[find(i)]}", st.net, Point(x, y).buffer(vsize / 2, quad_segs=8),
                             (ALL,), vdrill))
    ghost = design.bodies[st.index]
    ghost.pads = pads
    spec.pins = [pn for pn in spec.pins if pn[0] != st.index] + [(st.index, k) for k in range(len(pads))]
    st.lays += 1
    return True


# ---- writing ------------------------------------------------------------------------------------------------------

def finish(design, drawn):
    """Append the lattice to `drawn` as tracks (split at the crossings) and vias; returns the grid report."""
    st = state(design)
    if st is None or not st.active:
        return None
    n0t, n0v = len(drawn.tracks), len(drawn.vias)
    xs = {}
    for x, y, _c in st.vias:
        xs.setdefault(("h", round(y, 6)), []).append(x)
        xs.setdefault(("v", round(x, 6)), []).append(y)
    for layer, a, b, _c in st.segs:
        horiz = abs(a[1] - b[1]) < 1e-9
        c = a[1] if horiz else a[0]
        t0, t1 = (a[0], b[0]) if horiz else (a[1], b[1])
        # a track's round caps reach w/2 past its ends; the strip pad (a box) ends at t0, t1
        h = st.width / 2
        ts = sorted({t0 + h, t1 - h} | {t for t in xs.get(("h" if horiz else "v", round(c, 6)), [])
                                        if t0 + h < t < t1 - h})
        for u, v in zip(ts[:-1], ts[1:]):
            p, q = ((u, c), (v, c)) if horiz else ((c, u), (c, v))
            drawn.tracks.append(dict(net=st.net, layer=layer, a=[p[0], p[1]], b=[q[0], q[1]], width=st.width,
                                     grid=True))
    for x, y, _c in st.vias:
        drawn.vias.append(ViaSite(st.net, float(x), float(y), st.via[0], st.via[1]))
    comps = {c for *_x, c in st.segs}
    rep = dict(net=st.net, pitch=st.cfg["pitch"], width=st.width, cfg=st.cfg, strips=len(st.segs),
               strip_tracks=len(drawn.tracks) - n0t, stitches=len(drawn.vias) - n0v, components=len(comps),
               strip_len=sum(math.dist(a, b) for _l, a, b, _c in st.segs), lays=st.lays,
               stitch_xy=[(x, y) for x, y, _c in st.vias])
    rep.update(_lines(design, st))
    design.grid_report = rep
    return rep


def _lines(design, st):
    """Lattice lines used, whole (one unbroken run along the line over both layers, bridges included) and broken."""
    by = {}
    for _layer, a, b, _c in st.segs:
        horiz = abs(a[1] - b[1]) < 1e-9
        t = (a[0], b[0]) if horiz else (a[1], b[1])
        by.setdefault(("h" if horiz else "v", round(a[1] if horiz else a[0], 4)), []).append((min(t), max(t)))
    pitch = float(st.cfg["pitch"])
    minx, miny, maxx, maxy = design.outline.bounds
    nh = sum(1 for k in range(-100, 101) if miny < (miny + maxy) / 2 + k * pitch < maxy)
    nv = sum(1 for k in range(-100, 101) if minx < (minx + maxx) / 2 + k * pitch < maxx)
    whole = 0
    runs = 0
    for iv in by.values():
        iv.sort()
        n, end = 1, iv[0][1]
        for t0, t1 in iv[1:]:
            if t0 > end + 1e-6:
                n += 1
            end = max(end, t1)
        runs += n
        whole += n == 1
    return dict(lines_possible=nh + nv, lines_used=len(by), lines_complete=whole, lines_broken=len(by) - whole,
                runs=runs)


_ZONE = re.compile(r'\n\t\(zone\n\t\t\(net "([^"]*)"\)')


def strip_zones(text, net):
    """Board file text without the board-level zones of `net` (pure-grid variant)."""
    out, pos = [], 0
    for m in _ZONE.finditer(text):
        if m.group(1) != net:
            continue
        end = text.find("\n\t)", m.end())
        if end < 0:
            break
        out.append(text[pos:m.start()])
        pos = end + 3
    out.append(text[pos:])
    return "".join(out)


# ---- grounds scheme -------------------------------------------------------------------------------------------------

class Scheme:
    """The lattice as a grounds scheme: laid at set-up, re-laid at the start of every plan (ground_update) and on the
    final poses before it is written (ground_finish); pour 'drop' removes the ground net's board zones from the
    written file (ground_post_write)."""
    name = "grid"

    def __init__(self, design, value, opts):
        cfg = {}
        if value is not None:
            cfg["pitch"] = float(value)
        for k, v in opts.items():
            if k not in DEFAULTS:
                raise ValueError(f"grid: unknown option {k!r} (known: {', '.join(DEFAULTS)})")
            d = DEFAULTS[k]
            cfg[k] = v if isinstance(d, str) else (float(v) if v not in ("", "none", "None") else None)
        self.cfg = _settings.merge("ground_grid", DEFAULTS, cfg)
        self.dir = None

    def setup(self, design):
        cfg = self.cfg
        if cfg.get("dir") and cfg["dir"] > 1.0:
            a = float(cfg["dir"])
            top, bot = design.layers[0], design.layers[-1]
            h = cfg.get("hdir", "h") == "h"
            self.dir = {top: (1.0, a) if h else (a, 1.0), bot: (a, 1.0) if h else (1.0, a)}
        if cfg.get("planecost") is not None:
            design.plane_cost = float(cfg["planecost"])
        if not cfg.get("lattice"):
            self.st = None
            return dict(lattice=False, dir=self.dir)
        st = State(design, cfg)
        if st.net is None or len(design.layers) < 2:
            self.st = None
            return dict(note="no ground net or one layer")
        design.grid = st
        self.st = st
        self.nets = {st.net}
        lay(design)
        return dict(net=st.net, pitch=cfg["pitch"], width=st.width, strips=len(st.segs), stitches=len(st.vias))

    def update(self, design, prev):
        if self.st is not None:
            lay(design)

    def finish(self, design, drawn):
        if self.st is None:
            return None
        lay(design)
        rep = finish(design, drawn)
        return {k: v for k, v in (rep or {}).items() if k != "stitch_xy"}

    def post_write(self, dst):
        if self.st is None or self.cfg["pour"] != "drop":
            return 0
        with open(dst) as f:
            text = f.read()
        new = strip_zones(text, self.st.net)
        with open(dst, "w") as f:
            f.write(new)
        return int(new != text)

    def report(self, design):
        return getattr(design, "grid_report", None)


def make(design, name, value, opts):
    return Scheme(design, value, opts)
