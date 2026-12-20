# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Board outline policy: keep the outline, or shrink it when empty board space only lengthens the physics.

    mode, opts = outline.policy(board_path, cli="auto")          # 'fixed' | 'shrink', limits
    path, rep = outline.choose(board_path, opts, seed=0, ground="auto", workdir=W)   # the board to run on

    python -m haslam.elastic IN OUT --outline fixed|shrink|auto     (default fixed: the outline is never changed)

Who decides. The designer (the LLM writing the intent) states it in the intent file beside the board
(`<stem>.haslam_intent.json`, haslam.intent/1), a top-level `board` section that other haslam readers ignore:

    "board": {"outline": "shrink",          # 'fixed' (default) | 'shrink'
              "min_size": [40, 30],         # mm, never smaller than this (W, H)
              "fixed_width": false,         # the x extent stays (e.g. a card guide); "fixed_height" likewise
              "aspect": [1.0, 2.0],         # W / H stays inside [lo, hi]
              "margin": 2.0,                # mm of routing room kept around the placed parts
              "keep_edges": ["west"],       # edges that must not move (an enclosure wall, a panel face)
              "edge_parts": {"J202": ["east"], "U5": []},   # ties beyond the automatic ones; [] = not tied
              "max_fill": 0.45,             # stop when courtyards cover more than this share of the board
              "trial_seeds": 3,             # placements tried per size
              "why": "..."}

--outline on the command line overrides it: 'fixed' keeps the outline whatever the intent says, 'shrink' shrinks
with the intent's limits (defaults where it states none), 'auto' follows the intent ('fixed' without a board section).

Shape. Only a rectangle (corner radii allowed) is shrunk, and it stays one: every point of the outer Edge.Cuts left of
the outline's mid line moves with the west edge, right of it with the east edge (y likewise), so straight sides stay
straight and corner arcs move rigidly with their corner. Any other outline is kept (`rep["kept"]` says why).

What moves with an edge (`Frame`). Fixed (locked) footprints are tied to every edge their outline comes within
TIE_GAP mm of; connectors (refs J, P, CN, X, USB) and mounting holes (H, MH) within CONN_TIE_GAP mm; the intent's
`edge_parts` and its `on_edge` relations add ties (`[]` unties). A tied part moves with its edge (a corner hole with
both). Board zones (pours, keep-outs, rule areas) and interior cut-outs (slots): one that overlaps a tied part moves
with that part (an antenna keep-out under a module); one that touches both edges of an axis is stretched (its
vertices within TIE_GAP of an edge move with that edge: whole-board pours, named rule areas); one that touches one
edge moves rigidly with it; the rest stay. Untied fixed parts stay where they are and limit how far an edge may move
(edge clearance + margin from them); no fixed part may come to overlap another or a slot, and none may overhang the
new outline more than it overhung the old one. Movable parts are not carried: each size is placed afresh.

How far (`choose`). The size search's steps (size_search.py: area x STEP per step, at most MAX_STEPS, courtyard
density at most max_fill) on the slack a placement at the full size leaves: each edge moves toward the placed parts
(+ margin) in proportion to its own slack, then the parts' box is compressed a little beyond. Each size is written as
a board (shrunk Edge.Cuts, zones, tied parts) and given TRIAL_SEEDS trials (seeds seed + 101 k, in parallel worker
processes): io.load, physics, ground SPEC, seed, relax, one plan; a size's figures are the medians, its score the
median of the per-seed scores against the full size at the same seed. A size is routable when it is legal and its
plan has no more unrouted bands and at most
ROUTE_TOL x (driven overflow + via pitch x crossings) + ROUTE_ABS of the full size's. Among routable sizes the score
is the mean of physics total (place_terms report score), planned length of power nets (a DC current) and of
sensitive nets (tension > 1: hot loops, decoupling, crystals), each over the full size's; the smallest size within
PICK_TOL of the best score wins. The search stops at the first unroutable size. The engine then runs on the chosen
board from its own seed (so the parts relax into it), and the report carries every trial (`outline.trials`).
"""
from __future__ import annotations

from haslam import settings as _settings

import json
import math
import re
import shutil
import time
from pathlib import Path

from shapely import affinity
from shapely.geometry import Polygon, box

EDGES = ("west", "east", "north", "south")
TIE_GAP = 2.0          # mm: a fixed part's outline this close to an edge moves with it
CONN_TIE_GAP = 6.0     # mm: the same for connectors and mounting holes (a cable or a screw sits there)
ITEM_NEAR = 3.0        # mm: a zone or slot vertex this close to an edge moves with it (edge strips, slot bridges)
CONN_PREFIX = re.compile(r"^(J|P|CN|X|USB|CON|H|MH)\d")
STEP = 0.85            # area factor per size step (size_search.py --shrink)
MAX_STEPS = 5
ROUTE_TOL, ROUTE_ABS = 1.3, 2.0
TRIAL_SEEDS = 3        # placements per size (the seed's chaos: one seed's power length varied 367-655 mm on obd-solar)
TRIAL_SEED_STEP = 101
PICK_TOL = 0.03        # sizes scoring within this share of the best: the smallest wins
RECT_SHARE = 0.97      # outline area / bbox area at or above which (and convex) the outline is a rectangle
DEFAULTS = dict(outline="fixed", min_size=None, fixed_width=False, fixed_height=False, aspect=None, margin=2.0,
                keep_edges=(), edge_parts={}, max_fill=0.45, step=STEP, max_steps=MAX_STEPS,
                trial_seeds=TRIAL_SEEDS)


# ----------------------------------------------------------------------------------------------- policy
def intent_board(board_path):
    """The intent's `board` section ({} when there is no intent file or no section)."""
    from haslam.intent.facts import sidecar
    p = sidecar(board_path)
    try:
        doc = json.loads(Path(p).read_text())
    except (OSError, ValueError):
        return {}, []
    return dict(doc.get("board") or {}), list(doc.get("relations") or [])


def policy(board_path, cli="fixed"):
    """(mode 'fixed' | 'shrink', opts) from the CLI choice and the intent (module docstring)."""
    sec, rels = intent_board(board_path)
    overrides = _settings.overrides("elastic_outline")
    opts = _settings.merge("elastic_outline", DEFAULTS, {k: v for k, v in sec.items() if k in DEFAULTS})
    ties = {}
    for r in rels:                       # on_edge relations: the part is tied to that edge
        if r.get("kind") == "on_edge" and isinstance(r.get("edge"), str):
            e = r["edge"].split(":")[-1]
            for ref in ([r["part"]] if isinstance(r.get("part"), str) else r.get("part") or []):
                if e in EDGES:
                    ties.setdefault(ref, set()).add(e)
    for ref, es in (opts.get("edge_parts") or {}).items():
        ties[ref] = set(es) if es else set()
    opts["ties"] = ties
    if "outline" in overrides:
        mode = overrides["outline"]
        if mode not in ("fixed", "shrink"):
            raise ValueError("elastic_outline.outline must be fixed or shrink")
    elif cli == "fixed":
        mode = "fixed"
    elif cli == "shrink":
        mode = "shrink"
    else:
        mode = "shrink" if str(sec.get("outline", "fixed")) == "shrink" else "fixed"
    opts["outline"] = mode
    opts["source"] = ("settings" if "outline" in overrides else "cli" if cli in ("fixed", "shrink")
                      else "intent" if sec else "default")
    return mode, opts


# ----------------------------------------------------------------------------------------------- frame
class Frame:
    """The outline's rectangle, what is tied to which edge, and the rigid items that limit the edges."""

    def __init__(self, design, opts):
        self.design = design
        self.opts = opts
        o = design.outline
        self.X0, self.Y0, self.X1, self.Y1 = o.bounds
        bb = box(*o.bounds)
        ext = Polygon(o.exterior)
        self.rect = ext.area / max(bb.area, 1e-9) >= RECT_SHARE and ext.convex_hull.area - ext.area < 1e-3 * bb.area
        self.margin = float(opts.get("margin") or 0.0)
        self.edge = float(design.edge_clearance)
        ties = opts.get("ties") or {}
        self.fixed = []                  # [(body index, outline polygon, set of edges)]
        for bi, b in enumerate(design.bodies):
            if not b.fixed or b.outline is None:
                continue
            g = b.place(b.outline)
            if b.name in ties:
                es = set(ties[b.name])
            else:
                gap = CONN_TIE_GAP if CONN_PREFIX.match(b.name) else TIE_GAP
                es = {e for e, dist in self.gaps(g).items() if dist <= gap}
            self.fixed.append((bi, g, es))
        self.slots = [Polygon(r) for r in o.interiors]

    def gaps(self, g):
        x0, y0, x1, y1 = g.bounds
        return dict(west=x0 - self.X0, east=self.X1 - x1, north=y0 - self.Y0, south=self.Y1 - y1)

    @staticmethod
    def shift_of(es, d):
        return ((d["west"] if "west" in es else 0.0) - (d["east"] if "east" in es else 0.0),
                (d["north"] if "north" in es else 0.0) - (d["south"] if "south" in es else 0.0))

    def item_rule(self, g):
        """How a zone or slot moves: ('rigid', edges) when it overlaps a tied part and does not span the board (an
        antenna keep-out under a module), else ('near', None): each vertex within ITEM_NEAR of an edge moves with
        that edge, the others stay (module docstring)."""
        best, share = None, 0.0
        for _bi, fg, es in self.fixed:
            if es and g.intersects(fg):
                s = g.intersection(fg).area / max(g.area, 1e-9)
                if s > share:
                    best, share = es, s
        if best is not None and share > 0.05 and not self._spans(g):
            return ("rigid", set(best))
        return ("near", None)

    def _spans(self, g):
        gp = self.gaps(g)
        return (gp["west"] <= ITEM_NEAR and gp["east"] <= ITEM_NEAR) or \
            (gp["north"] <= ITEM_NEAR and gp["south"] <= ITEM_NEAR)

    def map_item_point(self, rule, d, x, y):
        kind, es = rule
        if kind == "rigid":
            dx, dy = self.shift_of(es, d)
            return x + dx, y + dy
        nx = x + d["west"] if x - self.X0 <= ITEM_NEAR else (x - d["east"] if self.X1 - x <= ITEM_NEAR else x)
        ny = y + d["north"] if y - self.Y0 <= ITEM_NEAR else (y - d["south"] if self.Y1 - y <= ITEM_NEAR else y)
        # clamp into the new rectangle (an interior vertex on the far side of a moved edge)
        nx = min(max(nx, self.X0 + d["west"]), self.X1 - d["east"])
        ny = min(max(ny, self.Y0 + d["north"]), self.Y1 - d["south"])
        return nx, ny

    def map_outer(self, d, x, y):
        """A point of the outer outline: the half it lies in moves with that edge (module docstring)."""
        mx, my = (self.X0 + self.X1) / 2, (self.Y0 + self.Y1) / 2
        return (x + d["west"] if x < mx else x - d["east"], y + d["north"] if y < my else y - d["south"])

    def map_poly(self, g, rule, d):
        return Polygon([self.map_item_point(rule, d, x, y) for x, y in g.exterior.coords])

    def new_box(self, d):
        return (self.X0 + d["west"], self.Y0 + d["north"], self.X1 - d["east"], self.Y1 - d["south"])

    def feasible(self, d):
        """True when the fixed parts and slots stay legal at shift d (module docstring)."""
        nb = self.new_box(d)
        if nb[2] - nb[0] <= 1.0 or nb[3] - nb[1] <= 1.0:
            return False
        moved = []
        for bi, g, es in self.fixed:
            dx, dy = self.shift_of(es, d)
            ng = affinity.translate(g, dx, dy) if (dx or dy) else g
            old, new = self.gaps(g), self._gaps_in(ng, nb)
            for e in EDGES:
                if e in es:
                    continue
                # an untied part: keep edge clearance + margin, or what it had when it was closer
                need = min(old[e], self.edge + self.margin)
                if new[e] < need - 1e-6:
                    return False
            moved.append(ng.buffer(0.1))
        inner = box(*nb).buffer(-0.5, join_style=2)
        for sl in self.slots:
            ms = self.map_poly(sl, self.item_rule(sl), d)
            if not inner.contains(ms) or ms.area < 0.5 * sl.area:     # a slot stays a cut-out, inside the board
                return False
            moved.append(ms)
        for i in range(len(moved)):
            for j in range(i + 1, len(moved)):
                a, b = moved[i], moved[j]
                if a.intersects(b) and a.intersection(b).area > 1e-3:
                    # overlapping before (a socket over a keep-out, a connector over a hole's ring): allowed if it
                    # does not grow
                    if not self._overlap0(i, j, a.intersection(b).area):
                        return False
        return True

    def _overlap0(self, i, j, area):
        if not hasattr(self, "_ov0"):
            zero = {k: 0.0 for k in EDGES}
            base = [g.buffer(0.1) for _bi, g, _es in self.fixed] + [self.map_poly(s, self.item_rule(s), zero)
                                                                     for s in self.slots]
            self._ov0 = {}
            for a in range(len(base)):
                for b in range(a + 1, len(base)):
                    if base[a].intersects(base[b]):
                        self._ov0[(a, b)] = base[a].intersection(base[b]).area
        return area <= self._ov0.get((i, j), 0.0) + 1e-3

    def _gaps_in(self, g, nb):
        x0, y0, x1, y1 = g.bounds
        return dict(west=x0 - nb[0], east=nb[2] - x1, north=y0 - nb[1], south=nb[3] - y1)

    # -- how far each edge could go --------------------------------------------------------------------------
    def allowed(self):
        """Edges that may move: not kept by the intent, not on a fixed axis."""
        o = self.opts
        keep = set(o.get("keep_edges") or ())
        if o.get("fixed_width"):
            keep |= {"west", "east"}
        if o.get("fixed_height"):
            keep |= {"north", "south"}
        return [e for e in EDGES if e not in keep]

    def slack(self, design):
        """Per edge: mm between the edge's tied front (or the edge) and the movable parts' box + margin."""
        mov = [b.place(b.outline) for b in design.bodies if not b.fixed and b.outline is not None]
        if not mov:
            return {e: 0.0 for e in EDGES}, None
        from shapely.ops import unary_union
        cb = unary_union(mov).bounds
        out = {}
        for e in EDGES:
            front = {"west": self.X0, "east": self.X1, "north": self.Y0, "south": self.Y1}[e] + \
                (self.edge if e in ("west", "north") else -self.edge)
            for _bi, g, es in self.fixed:
                if e not in es:
                    continue
                x0, y0, x1, y1 = g.bounds
                if e in ("west", "east") and (y1 < cb[1] or y0 > cb[3]):
                    continue
                if e in ("north", "south") and (x1 < cb[0] or x0 > cb[2]):
                    continue
                front = {"west": max(front, x1), "east": min(front, x0), "north": max(front, y1),
                         "south": min(front, y0)}[e]
            gap = {"west": cb[0] - front, "east": front - cb[2], "north": cb[1] - front, "south": front - cb[3]}[e]
            out[e] = max(0.0, gap - self.margin)
        return out, cb

    def shift_at(self, s, slack, cb):
        """Edge travel at shrink level s: s <= 1 takes that share of each edge's slack; beyond 1 the parts' box is
        compressed too, a quarter of its extent per unit of s per side."""
        d = {}
        for e in EDGES:
            if e not in self.allowed():
                d[e] = 0.0
                continue
            v = min(s, 1.0) * slack[e]
            if s > 1.0 and cb is not None:
                ext = (cb[2] - cb[0]) if e in ("west", "east") else (cb[3] - cb[1])
                v += (s - 1.0) * 0.25 * ext
            d[e] = v
        return d

    def whole(self, d):
        """d with the new width and height rounded up to whole mm (the size search's outlines are whole mm)."""
        d = dict(d)
        for lo, hi, L in (("west", "east", self.X1 - self.X0), ("north", "south", self.Y1 - self.Y0)):
            tot = d[lo] + d[hi]
            if tot <= 1e-9:
                continue
            new = math.ceil(L - tot - 1e-6)
            k = max(0.0, L - new) / tot
            d[lo], d[hi] = d[lo] * k, d[hi] * k
        return d

    def ok_limits(self, d):
        o = self.opts
        nb = self.new_box(d)
        W, H = nb[2] - nb[0], nb[3] - nb[1]
        if o.get("min_size"):
            mw, mh = o["min_size"]
            if W < mw - 1e-6 or H < mh - 1e-6:
                return False
        if o.get("aspect"):
            lo, hi = o["aspect"]
            if not lo - 1e-6 <= W / H <= hi + 1e-6:
                return False
        return self.feasible(d)


def sizes(fr, design, opts, log=print):
    """Candidate edge shifts, largest board first: [(d, W, H)] (module docstring)."""
    slack, cb = fr.slack(design)
    W0, H0 = fr.X1 - fr.X0, fr.Y1 - fr.Y0
    A0 = W0 * H0
    court = sum(b.outline.area for b in design.bodies if b.outline is not None)
    hi = 0.0
    lo_s, hi_s = 0.0, 3.0
    for _ in range(30):                         # largest feasible shrink level
        m = (lo_s + hi_s) / 2
        if fr.ok_limits(fr.whole(fr.shift_at(m, slack, cb))):
            lo_s = m
        else:
            hi_s = m
    hi = lo_s
    out, prev = [], A0
    step = float(opts.get("step") or STEP)
    for k in range(1, int(opts.get("max_steps") or MAX_STEPS) + 1):
        target = A0 * step ** k
        dmax = fr.whole(fr.shift_at(hi, slack, cb))
        nb = fr.new_box(dmax)
        if (nb[2] - nb[0]) * (nb[3] - nb[1]) > target:
            if (nb[2] - nb[0]) * (nb[3] - nb[1]) < prev * (1 - (1 - step) / 3):
                out.append(dmax)                  # the most the limits allow, a last step
            break
        a, b = 0.0, hi
        for _ in range(30):
            m = (a + b) / 2
            nb = fr.new_box(fr.whole(fr.shift_at(m, slack, cb)))
            if (nb[2] - nb[0]) * (nb[3] - nb[1]) <= target:
                b = m
            else:
                a = m
        d = fr.whole(fr.shift_at(b, slack, cb))
        if not fr.ok_limits(d):
            break
        nb = fr.new_box(d)
        A = (nb[2] - nb[0]) * (nb[3] - nb[1])
        if court / A > float(opts.get("max_fill") or 1.0):
            break
        out.append(d)
        prev = A
    res = []
    for d in out:
        nb = fr.new_box(d)
        if court / ((nb[2] - nb[0]) * (nb[3] - nb[1])) <= float(opts.get("max_fill") or 1.0):
            res.append((d, round(nb[2] - nb[0], 3), round(nb[3] - nb[1], 3)))
    log(f"outline: slack " + " ".join(f"{e} {slack[e]:.1f}" for e in EDGES) + f" mm; {len(res)} sizes: "
        + ", ".join(f"{w:g} x {h:g}" for _d, w, h in res))
    return res


# ----------------------------------------------------------------------------------------------- writing
_PT = re.compile(r"\((start|end|mid|center|xy) (-?[\d.]+(?:e-?\d+)?) (-?[\d.]+(?:e-?\d+)?)")
_GR = ("gr_line", "gr_rect", "gr_arc", "gr_poly", "gr_circle", "gr_curve")


def _f(v):
    s = f"{float(v):.6f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def write_board(src, dst, fr, d):
    """`src` with the outline shrunk by edge shift d: Edge.Cuts, board zones, tied (locked) footprints; project
    files copied beside `dst`. Returns {moved: [ref], zones: n, outline: [x0, y0, x1, y1]}."""
    from haslam.place import writer as PW
    from shapely.geometry import Point
    text = Path(src).read_text(encoding="utf-8")
    outer = Polygon(fr.design.outline.exterior)
    slots = fr.slots
    edits, nz = [], 0
    for head, a, b in PW._top_blocks(text):
        blk = text[a:b]
        if head in _GR and '(layer "Edge.Cuts")' in blk:
            pts = [(float(m.group(2)), float(m.group(3))) for m in _PT.finditer(blk)]
            if pts and all(outer.exterior.distance(Point(p)) < 0.01 for p in pts):
                fn = lambda x, y: fr.map_outer(d, x, y)
            else:
                ring = min(slots, key=lambda s: sum(s.exterior.distance(Point(p)) for p in pts)) if slots else None
                if ring is None:
                    continue
                rule = fr.item_rule(ring)
                fn = (lambda r: lambda x, y: fr.map_item_point(r, d, x, y))(rule)
                if head == "gr_circle":       # a round hole moves rigidly
                    cx, cy = pts[0]
                    nx, ny = fn(cx, cy)
                    fn = (lambda dx, dy: lambda x, y: (x + dx, y + dy))(nx - cx, ny - cy)
        elif head == "zone" and "(polygon" in blk:
            pts = [(float(m.group(2)), float(m.group(3))) for m in _PT.finditer(blk) if m.group(1) == "xy"]
            if len(pts) < 3:
                continue
            g = Polygon(pts)
            if not g.is_valid:
                g = g.buffer(0)
            rule = fr.item_rule(g)
            fn = (lambda r: lambda x, y: fr.map_item_point(r, d, x, y))(rule)
            nz += 1
        else:
            continue
        new = _PT.sub(lambda m: "(%s %s %s" % ((m.group(1),) + tuple(map(_f, fn(float(m.group(2)),
                                                                                   float(m.group(3)))))), blk)
        if new != blk:
            edits.append((a, b, new))
    out, pos = [], 0
    for a, b, new in edits:
        out += [text[pos:a], new]
        pos = b
    out.append(text[pos:])
    dst = Path(dst)
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(dst.stem + ".edge.kicad_pcb")
    tmp.write_text("".join(out), encoding="utf-8")
    poses, moved = {}, []
    for bi, _g, es in fr.fixed:
        dx, dy = Frame.shift_of(es, d)
        if abs(dx) < 1e-9 and abs(dy) < 1e-9:
            continue
        b = fr.design.bodies[bi]
        for ref in b.refs:
            u = fr.design.uuids.get(ref)
            if u is None:
                continue
            x, y, rot, side = b.part_pose(ref)
            poses[u] = (x + dx, y + dy, rot, side)
            moved.append(ref)
    if poses:
        PW.write_sexpr(str(tmp), str(dst), poses)
        tmp.unlink(missing_ok=True)
    else:
        tmp.replace(dst)
    from .io import _copy_project
    _copy_project(src, dst)
    return dict(moved=moved, zones=nz, outline=[round(v, 3) for v in fr.new_box(d)])


# ----------------------------------------------------------------------------------------------- trials
def trial(path, seed=0, ground="auto", modules=None, optimization=None):
    """Seed + relax + one plan of the board at `path`: (the figures `choose` scores by, the placed design)."""
    from . import io, loop, physics, relax
    from . import plan as planner
    quiet = (lambda s: None)
    t0 = time.time()
    d = io.load(path, modules=modules, optimization=optimization)
    physics.attach(d, log=quiet)
    if ground is not None:
        from . import grounds
        grounds.apply(d, ground)
    relax.seed(d, seed=seed)
    relax.relax(d, seed=seed, final=True)
    if optimization:
        from .power import prepare
        prepare(d)
    p = planner.plan(d, seed=seed)
    s = loop._summarise(d, p)
    legal = not loop.illegal(d)
    pitch = loop._pitch(d)
    power = {n for n, ns in d.nets.items() if ns.current > 0 and not ns.plane}
    sens = {n for n, ns in d.nets.items() if ns.tension > 1.0 and not ns.plane}
    lp = sum(b.length for b in p.bands if b.net in power)
    ls = sum(b.length for b in p.bands if b.net in sens)
    phys = d.physics.total(d) if getattr(d, "physics", None) else None
    x0, y0, x1, y1 = d.outline.bounds
    court = sum(b.outline.area for b in d.bodies if b.outline is not None)
    return dict(W=round(x1 - x0, 3), H=round(y1 - y0, 3), area=round(d.outline.area, 1),
                fill=round(court / max(d.outline.area, 1e-9), 3), legal=legal,
                unrouted=int(s.get("unrouted", 0)), driven=round(float(s.get("driven", 0.0)), 2),
                crossings=int(s.get("crossings", 0)), bad=round(float(s.get("driven", 0.0)) + pitch *
                                                                s.get("crossings", 0), 2),
                plan_mm=round(float(s.get("length", 0.0)), 1), power_mm=round(lp, 1), sensitive_mm=round(ls, 1),
                physics=None if phys is None else round(phys, 1), seconds=round(time.time() - t0, 1)), d


def _trial_figures(args):
    path, seed, ground, modules, optimization = args
    return trial(path, seed=seed, ground=ground, modules=modules, optimization=optimization)[0]


def trials(path, seeds, ground="auto", modules=None, optimization=None):
    """`trial` at each seed: the first in this process (its placed design is returned), the others in worker
    processes, as many at once as this process may use CPUs. Returns ([figures per seed], design)."""
    import os
    from concurrent.futures import ProcessPoolExecutor
    rest = [(str(path), s, ground, modules, optimization) for s in seeds[1:]]
    pool = None
    try:
        n = len(os.sched_getaffinity(0)) - 1
    except AttributeError:
        n = (os.cpu_count() or 2) - 1
    if rest and n >= 1:
        import multiprocessing as mp
        pool = ProcessPoolExecutor(max_workers=min(n, len(rest)), mp_context=mp.get_context("fork"))
        futs = [pool.submit(_trial_figures, r) for r in rest]
    first, d = trial(path, seed=seeds[0], ground=ground, modules=modules, optimization=optimization)
    if pool is not None:
        others = [f.result() for f in futs]
        pool.shutdown()
    else:
        others = [_trial_figures(r) for r in rest]
    return [first] + others, d


def _median(v):
    v = sorted(x for x in v if x is not None)
    if not v:
        return None
    m = len(v) // 2
    return v[m] if len(v) % 2 else (v[m - 1] + v[m]) / 2


def _merge(ts, base_ts=None):
    """One record of a size from its per-seed trials: medians, plus each seed's score against the full size at the
    same seed (paired) and their median."""
    out = dict(ts[0])
    for k in ("legal", "unrouted", "driven", "crossings", "bad", "plan_mm", "power_mm", "sensitive_mm", "physics",
              "seconds"):
        vals = [t[k] for t in ts]
        out[k] = (sum(map(bool, vals)) * 2 > len(vals)) if k == "legal" else _median(vals)
    out["seeds"] = [{k: t[k] for k in ("legal", "unrouted", "bad", "power_mm", "sensitive_mm", "physics")} for t in ts]
    if base_ts is not None:
        sc = [_score(t, b) for t, b in zip(ts, base_ts)]
        out["seed_scores"] = sc
        out["score"] = round(_median(sc), 4)
    return out


def _score(t, base):
    parts = []
    for k in ("physics", "power_mm", "sensitive_mm"):
        if t.get(k) is not None and base.get(k):
            parts.append(t[k] / base[k])
    return round(sum(parts) / len(parts), 4) if parts else 1.0


def routable(t, base):
    return bool(t["legal"]) and t["unrouted"] <= base["unrouted"] and \
        t["bad"] <= ROUTE_TOL * base["bad"] + ROUTE_ABS


def choose(board, opts, workdir, seed=0, ground="auto", modules=None, log=print, optimization=None):
    """The board to run on (path) and the report (module docstring). `board` is returned unchanged when the outline
    is kept."""
    from . import io
    t0 = time.time()
    seeds = [seed + k * TRIAL_SEED_STEP for k in range(int(opts.get("trial_seeds") or TRIAL_SEEDS))]

    rep = dict(mode="shrink", source=opts.get("source"),
               limits={k: opts.get(k) for k in DEFAULTS if k != "outline"}, trials=[])
    rep["limits"]["edge_parts"] = {k: sorted(v) for k, v in (opts.get("ties") or {}).items()}
    fr = Frame(io.load(board, modules=modules, optimization=optimization), opts)
    if not fr.rect:
        rep.update(kept="outline is not a rectangle", chosen=None, seconds=round(time.time() - t0, 1))
        log("outline: kept (not a rectangle)")
        return str(board), rep
    rep["ties"] = {fr.design.bodies[bi].name: sorted(es) for bi, _g, es in fr.fixed if es}
    rep["blockers"] = sorted(fr.design.bodies[bi].name for bi, _g, es in fr.fixed if not es)
    base_ts, d0 = trials(board, seeds, ground=ground, modules=modules, optimization=optimization)
    base = _merge(base_ts)
    base.update(score=1.0, routable=True, path=str(board))
    rep["trials"].append(base)
    log(f"outline: full size {base['W']:g} x {base['H']:g}: physics {base['physics']}, power {base['power_mm']} mm, "
        f"sensitive {base['sensitive_mm']} mm, bad {base['bad']}, {base['seconds']}s")
    fr = Frame(d0, opts)              # the full-size placement gives each edge's slack
    stem = Path(board).stem
    for d, W, H in sizes(fr, d0, opts, log=log):
        path = Path(workdir) / f"{W:g}x{H:g}" / f"{stem}.kicad_pcb"
        wr = write_board(board, path, fr, d)
        ts, _d = trials(path, seeds, ground=ground, modules=modules, optimization=optimization)
        t = _merge(ts, base_ts)
        t.update(routable=routable(t, base), path=str(path),
                 shift={e: round(v, 2) for e, v in d.items()}, moved=wr["moved"])
        rep["trials"].append(t)
        log(f"outline: {t['W']:g} x {t['H']:g}: physics {t['physics']}, power {t['power_mm']} mm, sensitive "
            f"{t['sensitive_mm']} mm, bad {t['bad']}, unrouted {t['unrouted']}, legal {t['legal']}: score "
            f"{t['score']}, {'routable' if t['routable'] else 'NOT routable'}, {t['seconds']}s")
        if not t["routable"]:
            break
    ok = [t for t in rep["trials"] if t["routable"]]
    best = min(t["score"] for t in ok)
    pick = min((t for t in ok if t["score"] <= best * (1 + PICK_TOL)), key=lambda t: t["area"])
    rep["chosen"] = dict(W=pick["W"], H=pick["H"], area=pick["area"], score=pick["score"],
                         area_share=round(pick["area"] / base["area"], 3))
    rep["seconds"] = round(time.time() - t0, 1)
    log(f"outline: chose {pick['W']:g} x {pick['H']:g} mm ({rep['chosen']['area_share']:.0%} of the area, score "
        f"{pick['score']}), {rep['seconds']}s")
    return pick["path"], rep
