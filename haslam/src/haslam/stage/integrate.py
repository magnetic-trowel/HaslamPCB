# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Power-stage synthesis in the place-and-route pipeline (milestone M3, docs/topics/architecture/power-stage-human-parity.md).

Opt-in: haslam.joint.stages calls this only when the stage_modules option names a folder of stage modules
(haslam.stage.macro.export, "haslam.module/1"; tools/research/power/m3_modules.py builds them from a stage search).
Nothing here runs in the default flow.

1. Placer (PST4): each cell's stage is a rigid macro of its members (haslam.stage.macro.add_module_layouts, rigid),
   placed in the layout of its menu's variant of least judged stage watts. On the placed board the stage's variant,
   pose and feed copper are decided on objective vectors (front: stage watts, feed watts, each limit, copper area per
   layer, displaced routing; only dominance prunes, only geometric legality is hard), a spread of the front is held
   and placed around and judged by the evaluator on its own placement (shortlist, judge, haslam.joint.stages._hold),
   and the pick on the judged front is a step of its own (pick: reference point; knee and neighbours reported).
   Everything after it (legalize, soft copper, feed pours, ports) takes the picked candidate.
2. Hold: after placement the module's hot-loop copper (zones and vias, not the soft spreading zone) is written at the
   placed anchor's pose (haslam.module.apply): parts snapped to the module's poses and locked, vias locked, zones named
   haslam-pst:<cell>:<role>, which the bridge treats as hard obstacles for other nets and pins of their own
   (haslam.route.hotloop.hard_zone, constraints crit_zones). A module whose snapped parts or copper would land on
   another part (courtyard overlap, or a foreign pad on its copper) is not held: the cell is left to the default flow
   and the reason reported.
3. Router price (soft copper): the soft heat-spreading zone is the board's lowest-priority pour, written after routing
   (add_soft). Before routing, its value is measured once on the placed board with the soft zone in
   (haslam.excite.heat.copper_value: W/mm^2 the stage loses per mm^2 of that copper cut), and the grid router
   (critical_grid.stage_soft_cost; repair rounds and last mile) pays for crossing it at the stage search's own exchange
   rate between watts and displaced routing (exchange_rate). Freerouting takes no per-area cost (its Specctra input
   has per-layer costs only), so its main pass does not see this price.
4. Ports (PST9, port_round): where VIN / VOUT / GND feeds reach the stage. Each round picks per role the boundary
   position minimising internal price (haslam.stage.ports.menu: I^2 R through the stage pour) plus the damped
   external price: the I^2 R of the net's copper outside the stage with the port there (feed_price), to the net's
   current-carrying parts under the evaluator's DC plan (feed_currents; the modules state the judged loads): the
   source on the input, the loads on the output, each at its own current along the tree from the port
   (haslam.physics.feeds.tree_loss), scaled by the detour the router made for that feed in the previous round
   (routed length / tree length: the router's congestion as it shows in watts). Ground with a pour is priced as a
   sheet between the port and the source's and loads' return pads (sheet_loss). The choice is realised as the
   zone's attach window (constraints stage_ports). Rounds stop when the choice repeats (converged) or at the round
   bound (a compute bound, labelled as such); the delivered board is the best by stage_key.
5. Rank (PST5): stage_key, the board rank with the stages' physics (haslam.stage.rankstage) either as a tie-break of
   equal KiCad rank ("tiebreak", restart.py --rank-score's order on branch plx/rank-physics) or in
   haslam.rank.physics_board_rank's order ("pst5": hard physics before clean).
"""
from __future__ import annotations

import json
import math
import shutil
from pathlib import Path

SOFT_SUFFIX = ":spread"


# ---------------------------------------------------------------------------- modules
def module_files(input_path, root):
    """The stage modules for a board: `root`/*.module.json, else `root`/<name>/*.module.json for the nearest ancestor
    directory of `input_path` whose name (or its part before a last ".") is a folder in `root` (a haslamres task: the
    board id). A `root` that is no readable folder raises: an arm whose modules cannot be seen (a path the run's
    sandbox does not bind, e.g. under /var/tmp, which haslambench's sandbox mounts empty) must fail, not run the
    default flow as if no cell had a module."""
    root = Path(root)
    if not root.is_dir():
        raise FileNotFoundError(f"stage_modules: {root} is not a folder this process can read (inside a haslambench "
                                "sandbox only the method's code and $HASLAM_HOME are readable)")
    own = sorted(root.glob("*.module.json"))
    if own:
        return own
    for parent in Path(input_path).resolve().parents:
        # a haslamres task folder is named <board id>; its task cache's <board id>.<content hash>
        for name in dict.fromkeys((parent.name, parent.name.rsplit(".", 1)[0])):
            if name and (root / name).is_dir():
                return sorted((root / name).glob("*.module.json"))
    return []


def load_modules(files):
    from haslam.module import load
    return [(Path(f), load(f)) for f in files]


def cell_of(module):
    return (module.get("source") or {}).get("cell")


def watts_of(module):
    """The judged stage cost (W) a module carries (its "watts" objective), or None."""
    objs, vals = module.get("objectives") or [], module.get("values") or []
    return float(vals[objs.index("watts")]) if "watts" in objs and len(vals) > objs.index("watts") else None


def variant_vector(module):
    """The pose-independent objectives a variant carries, each in its own unit (no sum, no gate):
    {"W.stage": its judged stage terms (the cell's loss.loop, loop_ac, copper_ac, swnode and its parts' temperature
    loss; without the copper loss of the board it was judged on: the feeds are an objective of the pose),
    "u.<name>": each limit's u as the search stored it (the worst corner; 1 is the bound, and a value over 1 is
    a value, not a verdict)}. A module without the judged split: its "watts" objective as W.stage. (Names as haslam.stage.front.vector's.)"""
    j = module.get("judged") or {}
    stage = j.get("stage_W")
    if stage is None:
        stage = watts_of(module) or 0.0
    out = {"W.stage": float(stage)}
    for k, u in sorted((j.get("limit_u") or {}).items()):
        if u is not None:
            out[f"u.{k}"] = float(u)
    return out


def menus(modules):
    """{cell: [(path, module)]}: the variants of each cell (several modules naming one cell: the menu
    tools/research/power/m3_modules.py exports from the search's Pareto set), lowest judged stage watts first (the
    layout the placer's macro takes; modules without a judged cost last, in file order)."""
    out = {}
    for f, m in modules:
        out.setdefault(cell_of(m), []).append((f, m))
    for vs in out.values():
        vs.sort(key=lambda fm: (watts_of(fm[1]) is None and not fm[1].get("judged"), variant_vector(fm[1])["W.stage"]))
    return out


def menu_members(pareto, objectives):
    """[(role, member)] of a stage search's Pareto set for the placer's menu, from the set's own numbers (no weights):
    the members not dominated on (watts, resources); of those "watts" (the lowest stage cost), "resources" (the least
    routing displaced; a different member only when it exists) and "knee": the member furthest below the chord
    between those two, i.e. minimising W + k R at the set's own end-to-end rate k = (W_lean - W_best) /
    (R_best - R_lean), when one lies below it. Without a resources objective: the lowest-watts member alone."""
    par = [p for p in pareto or [] if p.get("values")]
    if not par or "watts" not in objectives:
        return []
    iw = objectives.index("watts")
    best = min(par, key=lambda p: p["values"][iw])
    if "resources" not in objectives:
        return [("watts", best)]
    ir = objectives.index("resources")
    W, R = (lambda p: p["values"][iw]), (lambda p: p["values"][ir])
    front = [p for p in par if not any((W(q) <= W(p) and R(q) <= R(p)) and (W(q) < W(p) or R(q) < R(p)) for q in par)]
    best = min(front, key=lambda p: (W(p), R(p)))
    lean = min(front, key=lambda p: (R(p), W(p)))
    out = [("watts", best)]
    if lean is not best:
        k = (W(lean) - W(best)) / (R(best) - R(lean))
        mid = [p for p in front if p is not best and p is not lean]
        knee = min(mid, key=lambda p: W(p) + k * R(p)) if mid else None
        if knee is not None and W(knee) + k * R(knee) < W(best) + k * R(best):
            out.append(("knee", knee))
        out.append(("resources", lean))
    return out


def placer_dir(files, workdir):
    """A folder holding exactly these modules, for the placer (haslam.place.pipeline stage_module_dir): one per cell
    (its rigid macro's layout; of a menu, the lowest-watts variant)."""
    d = Path(workdir) / "stage_modules"
    d.mkdir(parents=True, exist_ok=True)
    for f in files:
        shutil.copy2(f, d / Path(f).name)
    return d


# ---------------------------------------------------------------------------- hold
def _poly_layers(p, cu):
    out = []
    for x in p.layers or ():
        if x in cu:
            out.append(x)
        elif "*" in x and x.endswith(".Cu"):
            out += cu
    return set(out)


def fixed_copper(board, exclude=()):
    """Copper that placement does not move: the board's net-carrying copper graphics (a task input's drawn pours) and
    its locked tracks and vias (uuids in `exclude` left out: a held module's own). [(net, layer, geometry)]."""
    from shapely.geometry import LineString, Point
    cu = list(board.stackup.copper) if board.stackup and board.stackup.copper else ["F.Cu", "B.Cu"]
    out = [(n, l, g) for n, per in (getattr(board, "copper", None) or {}).items() for l, polys in per.items()
           for g in polys]
    for t in board.tracks:
        if t.locked and t.uuid not in exclude:
            out.append((t.net, t.layer, LineString([t.start, t.end]).buffer(t.width / 2)))
    for v in board.vias:
        if v.locked and v.uuid not in exclude:
            out += [(v.net, l, Point(v.x, v.y).buffer(v.size / 2)) for l in cu]
    return out


def _board_cache(board):
    """Per board object: what conflicts() reads of the parts it does not move (pad polygons, courtyard extents, the
    board's inside), built once: front() asks it of every kept candidate."""
    c = getattr(board, "_stage_cache", None)
    if c is None:
        c = {}
        try:
            board._stage_cache = c
        except AttributeError:
            pass
    return c


def _pad_polys(board, f):
    from haslam.route.critical_recheck import pad_poly
    c = _board_cache(board).setdefault("pads", {})
    key = (f.uuid, f.x, f.y, f.rot, f.side)
    if key not in c:
        c[key] = [(p, pad_poly(f, p)) for p in f.pads]
    return c[key]


def _extent(board, f):
    from haslam.board import transform as T
    c = _board_cache(board).setdefault("cy", {})
    key = (f.uuid, f.x, f.y, f.rot, f.side)
    if key not in c:
        c[key] = T.courtyard(f, which="extent") or []
    return c[key]


def conflicts(board, plan, exclude=()):
    """Why a module plan (haslam.module.plan) cannot be held on `board` as placed: other parts' courtyards over the held
    parts' courtyards at their module poses (same side; a footprint that draws none: its body), other parts' pads on
    the module's copper (same layer) or nearer a held part's pad of another net than the placer allows
    (haslam.place.exact.PadClearance; same layer: a part without a courtyard is otherwise held with its pads on a
    neighbour's), or fixed copper (fixed_copper; `exclude`: uuids of the module's own locked vias) of another net under a
    held pad or via."""
    from shapely.geometry import Point, Polygon
    from shapely.ops import unary_union
    from haslam.board import transform as T
    from haslam.place.legalize import pad_shape
    cu = list(board.stackup.copper) if board.stackup and board.stackup.copper else ["F.Cu", "B.Cu"]
    held = {u for u in plan["moves"]}
    held_cy = []
    for f in board.footprints:
        if f.uuid not in held:
            continue
        x0, y0, r0, s0 = plan["moves"][f.uuid]
        for c in T.courtyard(f, x0, y0, r0, s0, which="extent"):
            for piece in getattr(c, "geoms", [c]):
                held_cy.append((s0, Polygon(piece.exterior)))
    zones = [(z["layer"], Polygon(z["outline"], z.get("holes") or []).buffer(0)) for z in plan["zones"]]
    why = []
    from haslam.place.exact import PadClearance, _npth_without_copper
    from haslam.place.legalize import hole_shape
    from haslam.stage.resources import clearance
    # fixed copper (zone fills keep their clearance from it; held vias and pads do not move off it)
    pads, held_pads = [], []
    # the placer's clearances and tolerance (KiCad's arc approximation error: a gap equal to the rule is legal): the hold
    # never asks the placer to move a part it finds legal
    bc = _board_cache(board)
    if "pad_clearance" not in bc:
        bc["pad_clearance"] = PadClearance(board)
    rule = bc["pad_clearance"]
    # a hole that flashes no copper reaches every layer
    bare = lambda q: bool(q.drill) and _npth_without_copper(q)
    layers_of = lambda q: set(cu) if bare(q) else _poly_layers(q, cu)
    extent = {}                             # held part -> its courtyard and pads, for a rule on a rule area
    for f in board.footprints:
        if f.uuid in held:
            x0, y0, r0, s0 = plan["moves"][f.uuid]
            for q in f.pads:
                if q.net:
                    pads.append((q.net, _poly_layers(q, cu), Point(*T.to_board(q.lx, q.ly, x0, y0, r0, s0)).buffer(
                        max(q.size) / 2)))
                g = T.place_geom(hole_shape(q) if bare(q) else pad_shape(q), x0, y0, r0, s0)
                held_pads.append((f, q, layers_of(q), g, g.bounds))
            if rule.areas and rule.part_rules:
                extent[f.uuid] = unary_union([g for h, _q, _l, g, _b in held_pads if h is f] +
                                             list(T.courtyard(f, x0, y0, r0, s0, which="extent") or []))
    for n, l, g in fixed_copper(board, exclude):
        for pn, pl, pg in pads:
            if pn != n and l in pl and pg.distance(g) < clearance(board, n):
                why.append(f"fixed copper of {n} on a held {pn} pad")
                break
        for v in plan["vias"]:
            if v["net"] != n and Point(v["x"], v["y"]).distance(g) < v.get("size", 0.6) / 2 + clearance(board, n):
                why.append(f"fixed copper of {n} on a held {v['net']} via")
                break
    if "inside" not in bc:
        ins = board_inside(board)
        bc["inside"] = None if ins is None else ins.buffer(1e-3)
    inside = bc["inside"]
    if inside is not None:
        for s0, g in held_cy:
            if not inside.contains(g):
                why.append("a held part off the board")
                break
    from shapely.geometry import box
    zb = [(l, g, g.bounds) for l, g in zones if not g.is_empty]
    hb = [(s0, g, g.bounds) for s0, g in held_cy]
    over = lambda a, b: a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]
    for f in board.footprints:
        if f.uuid in held:
            continue
        cy = _extent(board, f)
        for s0, g, gb in hb:
            if s0 == f.side and any(over(c.bounds, gb) and c.intersection(g).area > 1e-3 for c in cy):
                why.append(f"{f.ref} courtyard over a held part")
                break
        hit, mine = None, None
        for p, pp in _pad_polys(board, f):
            ls = _poly_layers(p, cu)
            pb = pp.bounds
            if any(l in ls and over(pb, gb) and pp.intersects(g) for l, g, gb in zb):
                hit = f"{f.ref}.{p.number} on held copper"
                break
            near = max(rule.reach, p.clearance or 0.0)
            pl = layers_of(p)
            pg = T.place_geom(hole_shape(p), f.x, f.y, f.rot, f.side) if bare(p) else pp
            pb = pg.bounds
            for h, q, hl, g, gb in held_pads:
                c = max(near, q.clearance or 0.0)
                if (q.net and q.net == p.net) or not hl & pl or \
                        not over(pb, (gb[0] - c, gb[1] - c, gb[2] + c, gb[3] + c)):
                    continue
                if mine is None and extent:
                    mine = unary_union([x for _p, x in _pad_polys(board, f)] + list(cy))
                c = rule.need(h, extent.get(h.uuid), q, f, mine, p,
                              [k for k, l in enumerate(("F.Cu", "B.Cu")) if l in hl & pl])
                if c is not None and pg.distance(g) < c - rule.tol:
                    hit = f"{f.ref}.{p.number} on a held {q.net or 'unconnected'} pad"
                    break
            if hit:
                break
        if hit:
            why.append(hit)
    return why


def board_inside(board):
    """The board less its copper-to-edge clearance (held copper is clipped to it), or None without an outline."""
    from shapely.ops import unary_union
    if not board.outline:
        return None
    edge = float(getattr(board.rules, "edge_clearance", 0.0) or 0.0) if board.rules else 0.0
    return unary_union(board.outline).buffer(-edge)


FIT_STEP_MM = 0.5     # pose search resolution of front (a compute bound, not a physics number)
ROOM_POSE_H = 0.1     # mm: the raster room_poses finds continuous candidate poses on (a resolution; legal() decides)
ROOM_POSE_K = 8       # candidates per quarter turn room_poses adds to the grid (a compute bound; legal() decides)
ROOM_LB_SUB = 4       # raster cells per pose step of room_floor (resolution of a lower bound: decides only how many
#                       exact room() calls are skipped, never which poses are kept)


def _held_geometry(board, plan_, parts_only=False):
    """Board-frame union of a module plan's held courtyards and zones (parts_only: the courtyards alone)."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    from haslam.board import transform as T
    geo = []
    for f in board.footprints:
        if f.uuid not in plan_["moves"]:
            continue
        x0, y0, r0, s0 = plan_["moves"][f.uuid]
        for c in getattr(f, "courtyard", None) or []:
            for piece in getattr(c, "geoms", [c]):
                geo.append(Polygon([T.to_board(u, v, x0, y0, r0, s0) for u, v in piece.exterior.coords]))
    zones = [Polygon(z["outline"], z.get("holes") or []).buffer(0) for z in plan_["zones"]]
    cy = unary_union([g for g in geo if g.is_valid and not g.is_empty])
    return cy if parts_only else unary_union([cy] + [g for g in zones if not g.is_empty])


def feed_anchors(board, feeds, held, immovable):
    """{net: ([(x, y)], [A], class width mm)}: for each power net the held parts carry current on (ground left out:
    in a pour the loss hardly depends on the distance, haslam.physics.feeds.sheet_loss), the ends of its DC path
    that placement will not move: the locked or `immovable` parts (uuids) with current on the net, or reached from
    it through movable parts that pass current on to another net (a fuse, a diode: they are placed again along the
    way and add no fixed end). A movable load is placed again beside the stage and is no end either. The I^2 R of
    the tree from the stage's terminals to these ends is the least feed loss a pose can be given."""
    from haslam.circuit.names import GND_RE
    from haslam.physics import feeds as FE
    from haslam.stage.copper import _track_spec
    if not feeds:
        return {}
    gnd = lambda n: bool(GND_RE.search(n.split("/")[-1] or n))
    fixed = {f.ref for f in board.footprints if (f.locked or f.uuid in immovable) and f.uuid not in held}
    outside = FE.by_net(board, feeds, skip=held)
    nets_of = {}
    for net, ds in outside.items():
        for d in ds:
            nets_of.setdefault(d[0], set()).add(net)
    stage_nets = {q.net for f in board.footprints if f.uuid in held for q in f.pads
                  if q.net and feeds.get(f"{f.ref}.{q.number}")}
    out = {}
    for n0 in sorted(x for x in stage_nets if not gnd(x)):
        pts, amps, todo, seen = [], [], [n0], set(stage_nets)
        while todo:
            net = todo.pop()
            for d in outside.get(net) or []:
                if d[0] in fixed:
                    pts.append((d[2], d[3]))
                    amps.append(d[4])
                else:
                    for other in nets_of[d[0]] - seen:
                        if not gnd(other):
                            seen.add(other)
                            todo.append(other)
        if pts:
            out[n0] = (pts, amps, _track_spec(board, n0)[0])
    return out


class StagePose:
    """One variant of a stage on a board, as a function of its anchor's pose (x, y, rot): whether it is legal there,
    and what it costs there.

    Legal (as conflicts() judges a held stage, per side, layer and net; only what placement will not move binds,
    every other part is placed again around the stage): the held parts' courtyards inside the board less its edge
    clearance and off the courtyards of the immovable parts on their side; no immovable part's pad on the stage's
    copper on its layer; no fixed copper (the input's drawn copper, locked routing) of another net within clearance
    of a held pad on its layers or of a held via; clear of `blocked` (stages already posed); none of its pours, pads,
    vias or parts in a rule area of the board that keeps them out (a part's own rule areas move with it).
    feed(pose): W, the tree loss from the stage's terminals to the fixed ends of its DC path (feed_anchors).
    room(pose): mm^2 of the other nets' routing the stage displaces there (haslam.stage.resources' measure on the
    board as it stands: held copper, vias and pads grown by their clearance against the RUDY demand)."""

    def __init__(self, board, module, immovable=(), feeds=None, exclude=(), blocked=None, mirror=False):
        import numpy as np
        from shapely import affinity
        from shapely.geometry import Point, Polygon
        from shapely.ops import unary_union
        from shapely.prepared import prep
        from haslam.board import transform as T
        from haslam.module import plan
        from haslam.route.critical_recheck import pad_poly
        from haslam.stage.resources import Demand, clearance, copper_layers
        self.board, self.module, self.exclude = board, module, set(exclude)
        self._legal = {}
        self._floor = {}
        self.fails = {}
        self.anchor = (module.get("anchor") or {}).get("ref")
        self.immovable = set(immovable)
        self.a = a = next((f for f in board.footprints if f.ref == self.anchor), None)
        self.why = None
        if a is None:
            self.why = "anchor not on the board"
            return
        try:
            p0 = plan(board, module, self.anchor)
        except ValueError as e:
            self.why = str(e)
            return
        if p0["unmatched"]:
            self.why = f"{len(p0['unmatched'])} slot(s) unmatched"
            return
        self.placed = (a.x, a.y, a.rot)
        held = self.held = set(p0["moves"])
        cu = copper_layers(board)
        m0 = self.mat(*self.placed)
        A = np.array([[m0[0], m0[1], m0[4]], [m0[2], m0[3], m0[5]], [0, 0, 1.0]])
        Ai = np.linalg.inv(A)
        if mirror:
            # measurement only (m3_effects.py): the stage mirrored in its anchor's frame, as a flip to the other side
            # would lay it out seen from above; sides and layers are left as they are, so this is the feed and room
            # a flip could reach, not its legality on the other side. The hold cannot write a flipped stage.
            Ai = np.array([[-1.0, 0, 0], [0, 1.0, 0], [0, 0, 1.0]]) @ Ai
        inv = [Ai[0, 0], Ai[0, 1], Ai[1, 0], Ai[1, 1], Ai[0, 2], Ai[1, 2]]
        loc = lambda g: affinity.affine_transform(g, inv)
        uni = lambda gs: unary_union([g for g in gs if g is not None and not g.is_empty])
        hole_clr = float(getattr(board.rules, "hole_clearance", 0.0) or 0.0) if board.rules else 0.0
        cy, pads, taken, terms = {}, {}, {l: [] for l in cu}, {}
        for f in board.footprints:
            if f.uuid not in held:
                continue
            x0, y0, r0, s0 = p0["moves"][f.uuid]
            n_cy = 0
            for c in getattr(f, "courtyard", None) or []:
                for piece in getattr(c, "geoms", [c]):
                    cy.setdefault(s0, []).append(Polygon([T.to_board(u, v, x0, y0, r0, s0) for u, v in piece.exterior.coords]))
                    n_cy += 1
            per = {}
            own_pads = []
            for q in f.pads:
                w, h = q.size
                pts = []
                for u, v in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
                    u, v = T.rotate(u, v, q.lrot or 0.0)
                    pts.append(T.to_board(q.lx + u, q.ly + v, x0, y0, r0, s0))
                g = Polygon(pts)
                own_pads.append(g)
                for l in _poly_layers(q, cu):
                    if q.net:
                        pads.setdefault((q.net, l), []).append(g)
                    taken[l].append(g.buffer(clearance(board, q.net)))
                amp = (feeds or {}).get(f"{f.ref}.{q.number}")
                if amp and q.net:
                    per.setdefault(q.net, []).append((T.to_board(q.lx, q.ly, x0, y0, r0, s0), amp))
            if not n_cy and own_pads:   # a footprint drawn without a courtyard: its pads' hull is what it takes
                cy.setdefault(s0, []).append(unary_union(own_pads).convex_hull)
            for net, ps in per.items():
                amp = sum(x for _p, x in ps)
                if amp:
                    terms.setdefault(net, []).append((sum(p[0] for p, _a in ps) / len(ps),
                                                      sum(p[1] for p, _a in ps) / len(ps), amp))
        zones, nets = {}, set()
        for z in p0["zones"]:
            g = Polygon(z["outline"], z.get("holes") or []).buffer(0)
            nets.add(z["net"])
            zones.setdefault(z["layer"], []).append(g)
            if z["layer"] in taken:
                taken[z["layer"]].append(g.buffer(clearance(board, z["net"])))
        vias = {}
        for v in p0["vias"]:
            nets.add(v["net"])
            vias.setdefault(v["net"], []).append(Point(v["x"], v["y"]).buffer(v["size"] / 2))
            c = max(clearance(board, v["net"]), v["drill"] / 2 + hole_clr - v["size"] / 2)
            for l in cu:
                taken[l].append(Point(v["x"], v["y"]).buffer(v["size"] / 2 + c))
        # the stage in the anchor's frame
        self.cy = {s_: loc(uni(gs)) for s_, gs in cy.items()}
        self.cy_all = loc(uni([g for gs in cy.values() for g in gs]))
        self.zones = {l: loc(uni(gs)) for l, gs in zones.items()}
        self.body = uni([self.cy_all] + list(self.zones.values()))
        self.pads = {k: loc(uni(gs)) for k, gs in pads.items()}
        self.vias = {n: loc(uni(gs)) for n, gs in vias.items()}
        self.taken = {l: loc(uni(gs)) for l, gs in taken.items() if gs}
        self.terms = {n: [(Ai[0, 0] * x + Ai[0, 1] * y + Ai[0, 2], Ai[1, 0] * x + Ai[1, 1] * y + Ai[1, 2], amp)
                          for x, y, amp in ts] for n, ts in terms.items()}
        # what binds it on the board
        self.inside = board_inside(board)
        self._ins = prep(self.inside) if self.inside is not None else None
        fixed_fps = [f for f in board.footprints if (f.locked or f.uuid in self.immovable) and f.uuid not in held]
        icy, ipad = {}, {}
        for f in fixed_fps:
            for c in T.courtyard(f, which="extent") or []:
                icy.setdefault(f.side, []).append(c)
            for q in f.pads:
                for l in _poly_layers(q, cu):
                    ipad.setdefault(l, []).append(pad_poly(f, q))
        self._icy_g = {s_: uni(gs) for s_, gs in icy.items()}
        self._ipad_g = {l: uni(gs) for l, gs in ipad.items()}
        self._icy = {s_: prep(g) for s_, g in self._icy_g.items()}
        self._ipad = {l: prep(g) for l, g in self._ipad_g.items()}
        fc = fixed_copper(board, self.exclude)
        self._fixed = {}                      # (held net, layer) -> other nets' fixed copper, grown by its clearance
        for (net, l) in list(self.pads) + [(n, l) for n in self.vias for l in cu]:
            if (net, l) not in self._fixed:
                gs = [g.buffer(clearance(board, n)) for n, fl, g in fc if fl == l and n != net]
                self._fixed[(net, l)] = prep(uni(gs)) if gs else None
        self._cu = cu
        # the board's rule areas (KiCad drops a pour, refuses a via, a pad or a part inside one that keeps them out;
        # the synthesis cuts its copper at them too, haslam.stage.copper): a part's own areas move with it
        rk = lambda: {l: [] for l in cu}
        ko_pour, ko_pad, ko_via, ko_fp = rk(), rk(), [], {}
        for k in board.keepouts:
            if k.outline is None or k.outline.is_empty or (k.footprint and k.footprint in held):
                continue
            ls = [l for l in cu if not k.layers or l in k.layers or any("*" in x for x in k.layers)
                  or (l in (cu[0], cu[-1]) and "F&B.Cu" in k.layers)]
            for l in ls:
                if k.copperpour or k.tracks:
                    ko_pour[l].append(k.outline)
                if k.pads:
                    ko_pad[l].append(k.outline)
            if k.vias:
                ko_via.append(k.outline)
            if k.footprints:
                for s_ in ("F", "B"):
                    if not k.layers or any(x.startswith(s_ + ".") or "*" in x or "&" in x for x in k.layers):
                        ko_fp.setdefault(s_, []).append(k.outline)
        self._ko_pour_g = {l: uni(gs) for l, gs in ko_pour.items() if gs}
        self._ko_pour = {l: prep(g) for l, g in self._ko_pour_g.items()}
        self._ko_pad = {l: prep(uni(gs)) for l, gs in ko_pad.items() if gs}
        self._ko_via = prep(uni(ko_via)) if ko_via else None
        self._ko_fp = {s_: prep(uni(gs)) for s_, gs in ko_fp.items()}
        self._blocked = prep(blocked) if blocked is not None and not blocked.is_empty else None
        self.edge = unary_union(board.outline) if board.outline else None
        self.demand = Demand(board, exclude=nets, members=held)
        from haslam.stage.copper import net_clearance
        self._clr = {n: net_clearance(board, n) for n in terms}
        self.layer = max(zones, key=lambda l: sum(g.area for g in zones[l])) if zones else cu[0]
        self.anchors = {n: v for n, v in feed_anchors(board, feeds, held, self.immovable).items() if n in self.terms}

    def mat(self, x, y, r):
        from haslam.board import transform as T
        o = T.to_board(0.0, 0.0, x, y, r, self.a.side)
        ex, ey = T.to_board(1.0, 0.0, x, y, r, self.a.side), T.to_board(0.0, 1.0, x, y, r, self.a.side)
        return [ex[0] - o[0], ey[0] - o[0], ex[1] - o[1], ey[1] - o[1], o[0], o[1]]

    def at(self, pose, g):
        from shapely import affinity
        return affinity.affine_transform(g, self.mat(*pose))

    def legal(self, pose):
        key = (round(pose[0], 4), round(pose[1], 4), pose[2] % 360.0)
        if key not in self._legal:
            self._legal[key] = self._legal_at(pose)
        return self._legal[key]

    def _legal_at(self, pose):
        M = self.mat(*pose)
        from shapely import affinity
        tr = lambda g: affinity.affine_transform(g, M)
        def no(why):
            self.fails[why] = self.fails.get(why, 0) + 1
            return False
        if self._ins is not None and not self._ins.contains(tr(self.cy_all)):
            return no("off the board")
        if self._blocked is not None and self._blocked.intersects(tr(self.body)):
            return no("on a stage posed earlier")
        for s_, g in self.cy.items():
            o = self._icy.get(s_)
            if o is not None and o.intersects(tr(g)) and o.context.intersection(tr(g)).area > 1e-3:
                return no("on an immovable part's courtyard")
        for l, g in self.zones.items():
            o = self._ipad.get(l)
            if o is not None and o.intersects(tr(g)):
                return no("its copper on an immovable part's pad")
        for l, g in self.zones.items():
            o = self._ko_pour.get(l)
            if o is not None and o.intersects(tr(g)) and o.context.intersection(tr(g)).area > 1e-3:
                return no("its copper in a rule area that keeps pours out")
        for s_, g in self.cy.items():
            o = self._ko_fp.get(s_)
            if o is not None and o.intersects(tr(g)) and o.context.intersection(tr(g)).area > 1e-3:
                return no("a held part in a rule area that keeps parts out")
        for (net, l), g in self.pads.items():
            o = self._ko_pad.get(l)
            if o is not None and o.intersects(tr(g)):
                return no("a pad in a rule area that keeps pads out")
        if self._ko_via is not None and any(self._ko_via.intersects(tr(g)) for g in self.vias.values()):
            return no("a via in a rule area that keeps vias out")
        for (net, l), g in self.pads.items():
            o = self._fixed.get((net, l))
            if o is not None and o.intersects(tr(g)):
                return no("a pad on fixed copper")
        for net, g in self.vias.items():
            gg = tr(g)
            if any(self._fixed.get((net, l)) is not None and self._fixed[(net, l)].intersects(gg) for l in self._cu):
                return no("a via on fixed copper")
        return True

    def fail_counts(self):
        """{why: poses} of the poses legal() refused, by the first check each failed."""
        return dict(sorted(self.fails.items(), key=lambda kv: -kv[1]))

    def exact(self, pose):
        """conflicts() of the stage planned at `pose` that placing the other parts again cannot clear: [why]."""
        from haslam.budget import charge
        from haslam.module import plan
        charge("stage_exact")
        p = plan(self.board, self.module, self.anchor, at=pose, inside=self.inside)
        allw = conflicts(self.board, p, exclude=self.exclude)
        why = [w for w in allw if w == "a held part off the board" or w.startswith("fixed copper")]
        # conflicts() without `exclude` differs only in fixed copper, which _locked_conflict does not read
        stuck = _locked_conflict(self.board, p, self.immovable, why=allw)
        return why + ([f"on a part placement will not move ({', '.join(stuck)})"] if stuck else [])

    def feed_edges(self, pose):
        """[(a, b, length mm, |I| A, class width mm, clearance mm)]: the edges of each power net's tree between the
        stage's terminals at `pose` and the fixed ends of its DC path, each with the current through it."""
        from haslam.physics import feeds as FE
        M = self.mat(*pose)
        out = []
        for net, (pts, amps, wc) in self.anchors.items():
            ts = self.terms[net]
            P = [(M[0] * x + M[1] * y + M[4], M[2] * x + M[3] * y + M[5]) for x, y, _a in ts] + pts
            for i, j, L, amp in FE.tree_edges(P, [t[2] for t in ts] + amps):
                if L > 0 and amp and not (i < len(ts) and j < len(ts)):
                    out.append((P[i], P[j], L, amp, wc, self._clr[net]))
        return out

    def feed(self, pose, mode="track"):
        """W: the I^2 R of the feed edges at the width of the feed mode (feed_width)."""
        from haslam.physics import feeds as FE
        return sum(amp * amp * FE.RHO_OHM_MM / (FE.CU_T_MM * feed_width(mode, amp, L, wc)) * L
                   for _a, _b, L, amp, wc, _c in self.feed_edges(pose))

    def feed_area(self, pose, mode="track"):
        """mm^2 of feed copper (strip width x length) in the feed mode."""
        return sum(feed_width(mode, amp, L, wc) * L for _a, _b, L, amp, wc, _c in self.feed_edges(pose))

    def room(self, pose, mode=None):
        """mm^2 of the other nets' routing displaced by the stage at `pose`, and with `mode` by its feed strips
        (each grown by its clearance, on the stage's layer)."""
        from shapely.geometry import LineString
        mm2 = 0.0
        if self.edge is not None and getattr(self, "_edge_p", None) is None:
            from shapely.prepared import prep
            self._edge_p = prep(self.edge)
        # the part of the board under it: a prepared containment test first (a legal pose is almost always wholly
        # inside), the intersection only for a piece that crosses the edge
        clip = (lambda t: t if self._edge_p.contains(t) else t.intersection(self.edge)) if self.edge is not None \
            else (lambda t: t)
        for g in self.taken.values():
            mm2 += self.demand.displaced(clip(self.at(pose, g)))
        if mode is not None:
            for a_, b_, L, amp, wc, clr in self.feed_edges(pose):
                t = LineString([a_, b_]).buffer(feed_width(mode, amp, L, wc) / 2 + clr, cap_style=2)
                mm2 += self.demand.displaced(clip(t))
        return mm2

    def room_floor(self, pose):
        """A lower bound of room(pose, mode) for any mode (mm^2), for every pose of a quarter turn at once: the raster
        cells (ROOM_LB_SUB per pose step) wholly inside the stage's taken copper and wholly inside the board, each at
        the least demand over it (the nets' boxes that cover the whole cell), one FFT correlation per turn. Never above
        room(): the copper outside those cells, the demand above the cell's least and the feed strips only add."""
        import numpy as np
        rot = pose[2] % 360.0
        if rot not in self._floor:
            self._floor[rot] = self._room_floor(rot)
        C, off, k = self._floor[rot]
        if C is None:
            return 0.0
        ax, ay, _r = self.placed
        fx, fy = (pose[0] - ax) / FIT_STEP_MM, (pose[1] - ay) / FIT_STEP_MM
        if abs(fx - round(fx)) > 1e-6 or abs(fy - round(fy)) > 1e-6:
            return 0.0                  # off the grid (room_poses): the lattice's bound does not apply
        n = (int(round(fx)) * k + off[0], int(round(fy)) * k + off[1])
        if not (0 <= n[1] < C.shape[0] and 0 <= n[0] < C.shape[1]):
            return 0.0
        return float(np.float64(C[n[1], n[0]]))

    def _rho(self):
        """(rho, u0, v0, h): the least routing demand (mm^2 per mm^2, all layers) over each raster cell (the nets'
        boxes that cover the whole cell), zero for a cell not wholly inside the board; cell (u, v) has its centre at
        the placed anchor + (u, v) h. Built once: room_floor and feed_floor read it."""
        if getattr(self, "_rho_c", None) is not None:
            return self._rho_c
        import numpy as np
        from shapely import contains_xy
        k = ROOM_LB_SUB
        h = FIT_STEP_MM / k
        ax, ay, _r = self.placed
        nets = self.demand.nets
        if not nets:
            self._rho_c = (None, 0, 0, h)
            return self._rho_c
        bx = np.array([n_[1].bounds for n_ in nets])
        x0, y0 = bx[:, 0].min(), bx[:, 1].min()
        x1, y1 = bx[:, 2].max(), bx[:, 3].max()
        u0, v0 = math.floor((x0 - ax) / h) - 1, math.floor((y0 - ay) / h) - 1
        W, H = math.ceil((x1 - ax) / h) + 2 - u0, math.ceil((y1 - ay) / h) + 2 - v0
        rho = np.zeros((H + 1, W + 1))
        for (a0, b0, a1, b1), n_ in zip(bx, nets):      # cells wholly inside the box: centres h/2 inside its edges
            ua, ub = math.ceil((a0 + h / 2 - ax) / h) - u0, math.floor((a1 - h / 2 - ax) / h) - u0
            va, vb = math.ceil((b0 + h / 2 - ay) / h) - v0, math.floor((b1 - h / 2 - ay) / h) - v0
            if ua <= ub and va <= vb:
                rho[va, ua] += n_[2]
                rho[va, ub + 1] -= n_[2]
                rho[vb + 1, ua] -= n_[2]
                rho[vb + 1, ub + 1] += n_[2]
        rho = rho.cumsum(0).cumsum(1)[:H, :W]
        if self.edge is not None:                        # a cell wholly inside the board: its centre 0.75 h inside
            X, Y = np.meshgrid(ax + (u0 + np.arange(W)) * h, ay + (v0 + np.arange(H)) * h)
            rho = rho * contains_xy(self.edge.buffer(-0.75 * h), X, Y)
        self._rho_c = (rho, u0, v0, h)
        return self._rho_c

    def feed_floor(self, pose, mode):
        """A lower bound of the feed strips' share of room(pose, mode) (mm^2): each strip (the edge's length by its
        width plus clearance on each side) cut into square slabs of its own width, each slab at the least demand
        within the disk around its centre that holds it (a min-filter of _rho over the cells that disk can touch);
        the remainder shorter than a slab counts nothing. Never above the strips' room(): every slab lies in its
        strip, the slabs do not overlap, and the demand anywhere in a slab is at least that minimum."""
        import numpy as np
        rho, u0, v0, h = self._rho()
        if rho is None:
            return 0.0
        ax, ay, _r = self.placed
        tot = 0.0
        for a_, b_, L, amp, wc, clr in self.feed_edges(pose):
            wd = feed_width(mode, amp, L, wc) + 2 * clr
            n = int(L // wd) if wd > 0 else 0
            if n <= 0:
                continue
            mf = self._minfilter(wd)
            t_ = (np.arange(n) + 0.5) * (wd / L)
            u = np.rint((a_[0] + t_ * (b_[0] - a_[0]) - ax) / h).astype(np.int64) - u0
            v = np.rint((a_[1] + t_ * (b_[1] - a_[1]) - ay) / h).astype(np.int64) - v0
            ok = (u >= 0) & (v >= 0) & (u < mf.shape[1]) & (v < mf.shape[0])
            tot += float(mf[v[ok], u[ok]].sum()) * wd * wd
        return tot * (1.0 - 1e-9) / max(1, self.demand.n_layers)

    def _minfilter(self, wd):
        """_rho's least value over the cells within reach of a square slab of side wd centred in a cell: the slab's
        half-diagonal plus the centre's offset in its cell (half a cell's diagonal) plus a cell's half-diagonal."""
        import numpy as np
        from scipy.ndimage import minimum_filter
        rho, _u0, _v0, h = self._rho()
        r_cells = math.ceil((wd * math.sqrt(0.5) + h * math.sqrt(2.0)) / h)
        c = self.__dict__.setdefault("_mf", {})
        if r_cells not in c:
            yy, xx = np.mgrid[-r_cells:r_cells + 1, -r_cells:r_cells + 1]
            c[r_cells] = minimum_filter(rho, footprint=(xx * xx + yy * yy) <= r_cells * r_cells, mode="constant",
                                        cval=0.0)
        return c[r_cells]

    def _room_floor(self, rot):
        import numpy as np
        from scipy.signal import fftconvolve
        from shapely import contains_xy
        k = ROOM_LB_SUB
        h = FIT_STEP_MM / k
        ax, ay, _r = self.placed
        if not self.demand.nets or not self.taken:
            return None, (0, 0), k
        rho, u0, v0, _h = self._rho()
        M = None
        for g in self.taken.values():
            gr = self.at((ax, ay, rot), g).buffer(-0.75 * h)
            if gr.is_empty:
                continue
            gx0, gy0, gx1, gy1 = gr.bounds
            mu0, mv0 = math.floor((gx0 - ax) / h), math.floor((gy0 - ay) / h)
            mw, mh = math.ceil((gx1 - ax) / h) + 1 - mu0, math.ceil((gy1 - ay) / h) + 1 - mv0
            if M is None:
                M, mo = np.zeros((mh, mw)), (mu0, mv0)
            elif (mu0, mv0) != mo or (mh, mw) != M.shape:          # one frame for all layers
                nu0, nv0 = min(mu0, mo[0]), min(mv0, mo[1])
                nw = max(mu0 + mw, mo[0] + M.shape[1]) - nu0
                nh = max(mv0 + mh, mo[1] + M.shape[0]) - nv0
                M2 = np.zeros((nh, nw))
                M2[mo[1] - nv0:mo[1] - nv0 + M.shape[0], mo[0] - nu0:mo[0] - nu0 + M.shape[1]] = M
                M, mo = M2, (nu0, nv0)
            mh_, mw_ = M.shape
            GX, GY = np.meshgrid(ax + (mo[0] + np.arange(mw_)) * h, ay + (mo[1] + np.arange(mh_)) * h)
            M += contains_xy(gr, GX, GY)
        if M is None or not M.any():
            return None, (0, 0), k
        # C[n] = sum_m M[m] rho[m + du], du = (pose offset in cells); full convolution with M reversed
        C = fftconvolve(rho, M[::-1, ::-1], mode="full") * (h * h / max(1, self.demand.n_layers))
        C = np.maximum(0.0, C * (1.0 - 1e-9) - 1e-12)      # FFT round-off never lifts the bound above room()
        off = (-u0 + mo[0] + M.shape[1] - 1, -v0 + mo[1] + M.shape[0] - 1)
        return C, off, k

    def window(self, pose, margin):
        """(x0, y0, x1, y1): the stage at `pose` and the fixed ends of its feeds, grown by `margin` mm."""
        x0, y0, x1, y1 = self.footprint(pose).bounds
        for pts, _a, _w in self.anchors.values():
            for x, y in pts:
                x0, y0, x1, y1 = min(x0, x), min(y0, y), max(x1, x), max(y1, y)
        return (x0 - margin, y0 - margin, x1 + margin, y1 + margin)

    def area(self):
        """{layer: mm^2} the stage's copper takes with its clearance (the same at every pose)."""
        return {l: float(g.area) for l, g in self.taken.items()}

    def footprint(self, pose):
        return self.at(pose, self.body)

    def poses(self, rotations=True, positions=True):
        """Every pose of the search grid (FIT_STEP_MM from the placed pose over the board, four quarter turns: a
        compute bound) as (x, y, rot, moved mm). rotations / positions False: only the placed rotation / position
        (to measure what each freedom is worth); rotations a list: only those quarter turns from the placed one."""
        x0, y0, x1, y1 = (self.inside or self.at(self.placed, self.body)).bounds
        ax, ay, ar = self.placed
        i0, i1 = math.ceil((x0 - ax) / FIT_STEP_MM), math.floor((x1 - ax) / FIT_STEP_MM)
        j0, j1 = math.ceil((y0 - ay) / FIT_STEP_MM), math.floor((y1 - ay) / FIT_STEP_MM)
        if not positions:
            i0 = i1 = j0 = j1 = 0
        turns = (0.0, 90.0, 180.0, 270.0) if rotations is True else (0.0,) if not rotations else tuple(rotations)
        for dr in turns:
            for i in range(i0, i1 + 1):
                for j in range(j0, j1 + 1):
                    yield (ax + i * FIT_STEP_MM, ay + j * FIT_STEP_MM, (ar + dr) % 360.0,
                           math.hypot(i, j) * FIT_STEP_MM + (0.0 if dr == 0.0 else 1e-6))
        if positions:
            for x, y, r in self.room_poses(turns=[(ar + dr) % 360.0 for dr in turns]):
                yield (x, y, r, math.hypot(x - ax, y - ay) + (0.0 if r == ar % 360.0 else 1e-6))

    def room_poses(self, turns, h=ROOM_POSE_H, k=ROOM_POSE_K):
        """Continuous poses the FIT_STEP_MM grid can miss (a stage with a sliver of slack in a narrow free strip): per
        quarter turn, the translations where a raster of what legal() refuses (courtyards off the board or on an
        immovable part's courtyard on their side; pours on an immovable part's pad or in a rule area keeping pours
        out on their layer) shows no overlap, the k with the most slack (the stage grown by two cells overlapping
        least). legal() still decides each. Cached per StagePose."""
        if getattr(self, "_room_poses", None) is not None:
            return self._room_poses
        import numpy as np
        from scipy.signal import fftconvolve
        from shapely import contains_xy
        out = []
        if self.inside is None or self.inside.is_empty:
            self._room_poses = out
            return out
        bx0, by0, bx1, by1 = self.inside.bounds
        X, Y = np.meshgrid(bx0 + (np.arange(int((bx1 - bx0) / h) + 1) + 0.5) * h,
                           by0 + (np.arange(int((by1 - by0) / h) + 1) + 0.5) * h)
        ins = contains_xy(self.inside, X, Y)
        # what each piece of the stage may not touch, as a "free" mask over the board's raster
        free = {}
        for s_ in self.cy:
            bad = self._icy_g.get(s_)
            free[("cy", s_)] = ins & ~contains_xy(bad, X, Y) if bad is not None and not bad.is_empty else ins
        for l in self.zones:
            bads = [g for g in (self._ko_pour_g.get(l), self._ipad_g.get(l)) if g is not None and not g.is_empty]
            fz = np.ones_like(ins)
            for g in bads:
                fz &= ~contains_xy(g, X, Y)
            free[("z", l)] = fz
        ax, ay, _ar = self.placed
        for rot in turns:
            pieces = [(("cy", s_), self.at((ax, ay, rot), g)) for s_, g in self.cy.items()] + \
                     [(("z", l), self.at((ax, ay, rot), g)) for l, g in self.zones.items()]
            pieces = [(key, g) for key, g in pieces if g is not None and not g.is_empty]
            if not pieces:
                continue
            gx0 = min(g.bounds[0] for _k, g in pieces); gy0 = min(g.bounds[1] for _k, g in pieces)
            gx1 = max(g.bounds[2] for _k, g in pieces); gy1 = max(g.bounds[3] for _k, g in pieces)
            GX, GY = np.meshgrid(gx0 + (np.arange(int((gx1 - gx0) / h) + 1) + 0.5) * h,
                                 gy0 + (np.arange(int((gy1 - gy0) / h) + 1) + 0.5) * h)
            if GX.shape[0] > X.shape[0] or GX.shape[1] > X.shape[1]:
                continue
            miss = slack = None
            for key, g in pieces:
                M = contains_xy(g, GX, GY).astype(float)
                Mg = contains_xy(g.buffer(2 * h), GX, GY).astype(float)
                F = free[key].astype(float)
                c = M.sum() - fftconvolve(F, M[::-1, ::-1], mode="valid")
                cg = Mg.sum() - fftconvolve(F, Mg[::-1, ::-1], mode="valid")
                miss = c if miss is None else miss + c
                slack = cg if slack is None else slack + cg
            zero = np.argwhere(miss < 0.5)
            if not len(zero):
                continue
            order = np.argsort(slack[zero[:, 0], zero[:, 1]], kind="stable")[:k]
            for iy, ix in zero[order]:
                # the raster origin of the stage's cells sits at (gx0, gy0) for the pose (ax, ay): shift to the offset
                dx = (bx0 + ix * h) - gx0
                dy = (by0 + iy * h) - gy0
                out.append((round(ax + dx, 4), round(ay + dy, 4), rot))
        self._room_poses = out
        return out


FEED_MODES = ("track", "need", "full")   # what feed_width knows (m3_effects.py measures all three)
FEED_BUILT = ("need",)                   # what the pipeline lays with stage_feed_copper: the width the current needs
#                                          (the evaluator's own track heating limit); a wider strip is a trade of
#                                          watts against copper area whose price is not measured, and is not built


def feed_width(mode, amp, length, w_class, pads=0.0):
    """Width (mm) of a feed edge carrying `amp` over `length` mm in a feed mode: "track": the net class's track (what
    the router lays); "need": the width the edge's current needs (haslam.physics.feeds.edge_width: IPC-2221 at the
    evaluator's track heating limit, never below the class width); "full": the edge's own length plus its end pads'
    span `pads`, beyond which a wider strip no longer lowers R (the current does not spread further)."""
    from haslam.physics import feeds as FE
    if mode == "track":
        return w_class
    need = FE.edge_width(amp, w_class)
    return need if mode == "need" else max(need, length + pads)


def non_dominated(cands, resolution=None):
    """The candidates no other dominates on their objective vectors (c["obj"]; haslam.stage.front.archive: only
    dominance prunes, on the point estimates: a difference within the judge's noise is still the better
    guess, and is reported with its confidence, not treated as a tie. resolution: a tie threshold per objective,
    only for a caller that wants one)."""
    from haslam.stage import front as F
    pts = [c["obj"] for c in cands]
    return [cands[i] for i in F.archive(pts, resolution)]


def _unit(cands):
    """(live objectives, each candidate's objectives in the set's own ideal-to-nadir units)."""
    from haslam.stage import front as F
    pts = [c["obj"] for c in cands]
    keys = F.keys_of(pts)
    ideal, nadir = F.scales(pts, keys)
    axes = [k for k in keys if nadir[k] > ideal[k]]
    return axes, [[(F._v(p, k) - ideal[k]) / (nadir[k] - ideal[k]) for k in axes] for p in pts]


class OutOfTime(Exception):
    """The stage step reached its deadline (front's `stop`): the run delivers the default flow."""


def pose_front(sp, modes=("track",), stop=None):
    """The legal poses of a StagePose no other of its poses beats on the pose's own objectives (feed loss and
    displaced routing), per feed mode: [dict(pose, moved_mm, feed_mode, feed_W, room_mm2, feed_area_mm2)].
    Poses are walked in order of feed loss; a pose is kept when it displaces less routing than every pose with less
    feed loss before it, and the walk ends once a kept pose displaces nothing (no later pose can beat it on either).
    Only the poses kept are checked by conflicts() (StagePose.exact)."""
    out = []
    for mode in modes:
        # once per variant and feed mode, not per pose: in counted-work mode every check is charged (budget "poll"),
        # and a per-pose check charged the walk ~0.1 s per thousand poses it did not do
        if stop is not None and stop():
            raise OutOfTime("the stage's pose search reached the run's deadline")
        best = math.inf
        from haslam.budget import charge
        for feed, moved, pose in sorted((sp.feed(q[:3], mode), q[3], q[:3]) for q in sp.poses()):
            if best <= 0.0:
                break
            charge("stage_pose")
            # room() >= the floor of the stage's own copper + the floor of its feed strips >= best: not kept
            if sp.room_floor(pose) + (sp.feed_floor(pose, mode) if best < math.inf else 0.0) >= best:
                continue
            if not sp.legal(pose):
                continue
            room = sp.room(pose, mode)
            if room < best and not sp.exact(pose):
                best = room
                out.append(dict(pose=pose, moved_mm=moved, feed_mode=mode, feed_W=feed, room_mm2=room,
                                feed_area_mm2=sp.feed_area(pose, mode)))
    return out


def front(board, menu, immovable=(), feeds=None, banned=None, exclude=(), modes=FEED_MODES, resolution=None,
          blocked=None, log=print, stop=None):
    """The front of (variant, pose, feed copper) of each cell's stage on this board: {cell: dict(front, considered,
    variants)}.

    What is still open when a stage is held, and what is known then (used / not, and why):

    | freedom | used | how, or why not |
    |---|---|---|
    | variant (shape, copper, vias, spreading copper) | yes | every module of the cell's menu |
    | port-direction class of the variant (where input enters, output leaves) | yes | the menu spans the classes the search's Pareto set holds (menu.port_class) |
    | position | yes | every grid pose (FIT_STEP_MM, a compute bound) the outline, fixed copper and immovable parts allow |
    | rotation | yes | four quarter turns |
    | board side (flip) | no | the placer keeps every part on its input side and the hold refuses a slot on the other side; two-sided assembly is the board's decision, not the stage's. StagePose(mirror=True) measures what it would reach (m3_effects.py) |
    | feed copper (width; pour or track) | yes | three modes per pose: the router's track, the width the current needs, the full strip (feed_width); realised by feed_copper |
    | feed copper layer | no | the stage's layer only; a second layer needs vias priced in the same account |
    | where the other movable parts go | yes | they are placed again around the held stage with the feed term (power_pull); a movable load or series part is no fixed end (feed_anchors) |
    | FB tap and sense side | no | the search fixes them in the variant; no pose-level model |
    | several stages together | part | cells in turn, a later stage off the earlier ones' footprints; a shared net's current is in both feeds, but the two poses are not decided jointly |

    | information | used | how, or why not |
    |---|---|---|
    | per-pad load currents, source | yes | feeds: the evaluator's DC plan under the judged loads (feed_currents) |
    | the variant's judged terms (stage watts, each limit's u) | yes | variant_vector, each limit its own objective |
    | copper area | yes | area: the stage's copper with clearance over all layers, plus the feed strip (one objective: per-layer axes pulled the pick) |
    | routing demand of the placement | yes | displaced (haslam.stage.resources.Demand); read again on the placement made around each judged candidate |
    | immovable parts, outline, fixed copper | yes | StagePose.legal: the only hard filter |
    | junction temperature, the parts' temperature loss | not at the decision | a stage judged alone has no thermal judgement (its own copper is its only heat sink), and the placed-board judge runs before routing, without the DC and heat bands: thermal is read on the delivered board only (the scoreboard), and the heat knobs (thermal vias, spreading copper) are whatever the variant carries |
    | planes under the pose, victims, cables, heat neighbours | by the judge only | no fast model here agrees with the evaluator by construction; the shortlist is judged on the placed board (judge) |
    | corners of the uncertain facts | by the judge only | the judged limits are distributions over the corners (typ, CVaR20, worst, share over 1); the menu's limits are the search's worst-corner numbers |

    Objectives of a candidate, each in its own unit and lower is better (names as haslam.stage.front.vector's):
    W.stage; W.feed (I^2 R between the stage's terminals at the pose and the fixed ends of its DC path, in the feed
    mode); u.<limit>; area (mm^2 of copper with clearance, all layers); displaced (mm^2 of the other nets' routing
    displaced by the stage and its feed strips). Nothing is summed and no limit is
    a gate: only dominance prunes (non_dominated; `resolution`: the judge's spread per objective), first among a
    variant's poses on the pose's own objectives (pose_front), then among all candidates on all. Geometric legality
    is the only hard filter. banned: {cell: variants not to take}; exclude: a held stage's own locked vias;
    blocked: a geometry the stage keeps off (stages already posed); stop: a callable, true once the step must end
    (OutOfTime is raised)."""
    out = {}
    for cell, vs in menu.items():
        cands, vrows = [], []
        for f, m in vs:
            name = Path(f).name
            vv = variant_vector(m)
            row = dict(module=name, role=(m.get("menu") or {}).get("role"),
                       port_class=(m.get("menu") or {}).get("port_class"), obj=vv, poses=0)
            vrows.append(row)
            if name in ((banned or {}).get(cell) or ()):
                row["why"] = "not held in an earlier try"
                continue
            sp = StagePose(board, m, immovable, feeds, exclude, blocked)
            if sp.why:
                row["why"] = sp.why
                log(f"stage {cell}: {name} not tried ({sp.why})")
                continue
            area = sp.area()
            pf = pose_front(sp, modes if sp.anchors else ("track",), stop=stop)
            row["poses"] = len(pf)
            if not pf:
                fc = sp.fail_counts()
                row["why"] = "no legal pose on this board" + (
                    " (" + ", ".join(f"{k} {v}" for k, v in fc.items()) + " poses)" if fc else
                    " (every legal pose conflicts with what placement will not move)")
                row["refused"] = fc
                continue
            if sp.legal(sp.placed) and not sp.exact(sp.placed):
                row["as_placed"] = dict(feed_W=sp.feed(sp.placed, "track"), room_mm2=round(sp.room(sp.placed, "track"), 4))
            for q in pf:
                obj = dict(vv, **{"W.feed": q["feed_W"], "displaced": q["room_mm2"],
                                  "area": sum(area.values()) + q["feed_area_mm2"]})
                cands.append(dict(cell=cell, module=name, path=str(f), port_class=row["port_class"],
                                  pose=[round(q["pose"][0], 4), round(q["pose"][1], 4), q["pose"][2]],
                                  moved_mm=round(q["moved_mm"], 2), feed_mode=q["feed_mode"], obj=obj, _sp=sp, _m=m))
        fr = non_dominated(cands, resolution)
        out[cell] = dict(front=fr, considered=len(cands), variants=vrows)
        log(f"stage {cell}: {len(fr)} non-dominated of {len(cands)} (variant, pose, feed) candidates from "
            f"{sum(1 for r in vrows if r['poses'])} of {len(vrows)} variants")
    return out


def shortlist(fr, k):
    """k distinct candidates spread along a front (not clustered at one end): the best on each objective first (in
    the order of the objectives' spread over the front), then, until k, the candidate furthest from those taken, in
    the front's own ideal-to-nadir units. k <= 0 or >= len: all."""
    if k <= 0 or len(fr) <= k:
        return list(fr)
    axes, U = _unit(fr)
    if not axes:
        return fr[:k]
    take = []
    for a_ in range(len(axes)):
        i = min(range(len(fr)), key=lambda q: (U[q][a_], sum(U[q])))
        if i not in take:
            take.append(i)
        if len(take) >= k:
            break
    while len(take) < k:
        i = max((q for q in range(len(fr)) if q not in take),
                key=lambda q: min(math.dist(U[q], U[t]) for t in take))
        take.append(i)
    return [fr[i] for i in take]


PICK_AXES = ("W",)       # what the pick decides on today: watts (stage + feed). See pick.


def pick(fr, aspirations=None, disagreement=None, axes=PICK_AXES):
    """The choice on a front, as a step of its own: (index, report).

    Today the pick decides on watts alone (axes = PICK_AXES: W = W.stage + W.feed, the stage's judged watts and
    the feed loss at the pose): the candidate of least watts. Every limit's u, the copper area and the displaced
    routing are carried on each candidate and reported with the front, but they are not pick axes: the price of
    area and displaced routing is not measured yet (and with them as axes the pick gave up 18-79 mW of feed loss
    for area on one smoke board), and no variant-level limit differed enough to be decided on a board not yet
    routed. So the pick is no more than "least stage + feed watts among the legal candidates"; the report shows
    what that leaves on the table (each limit over its bound, the neighbours' trades). axes=None: every objective,
    the full reference-point choice described next.

    haslam.stage.front.pick in its pick space
    (front.pick_space: the watt terms as one axis W, here W.stage + W.feed; each limit apart; area; displaced): the
    reference-point choice (achievement scalarizing function, augmented Chebyshev). Each limit is scaled by its
    bound and aspired to at its bound, or at the best any candidate reaches where none is inside it
    (front.limit_aspirations; reported as no_candidate_inside); watts, area and displaced routing are aspired to
    at the front's ideal and scaled by the disagreement point's distance from it when one is given
    (`disagreement`: what the board gets without the stage, the default flow's judged vector for the cell, in the
    same names), else by the front's own range. `aspirations` ({objective: value}, from the intent) replace the
    defaults. No weights.

    Reported beside it: the knee; per objective the pick's next-better neighbour and what every other objective
    pays; the pick against the lowest-watts candidate (what it pays in watts, what it gains elsewhere); the runner-up
    and the probability that the pick holds against it under the judge's noise model (front.p_pick_holds: point
    estimates decide, the probability says how sure); the limits over their bound."""
    from haslam.stage import front as F
    if not fr:
        return None, dict(why="empty front")
    pts = [F.pick_space(c["obj"]) for c in fr]
    d = None
    if disagreement:        # its numbers only (a record may carry notes beside them)
        d = F.pick_space({k: float(v) for k, v in disagreement.items()
                          if not k.startswith("_") and isinstance(v, (int, float)) and not isinstance(v, bool)})
    all_keys = F.keys_of(pts + ([d] if d else []))
    keys = [k for k in all_keys if axes is None or k in axes] or all_keys
    asp, outside = F.limit_aspirations(pts, all_keys)
    asp = {k: v for k, v in asp.items() if k in keys}
    asp.update({k: v for k, v in (aspirations or {}).items() if k in keys})
    i, det = F.pick(pts, asp, keys, disagreement=d)
    kn = F.knee(pts, all_keys)
    rep = dict(rule=("least watts (stage + feed) among the legal candidates; limits, area and displaced routing are "
                     "reported per candidate, not decided on (the area price is not measured)") if axes is not None else
               ("reference point (augmented Chebyshev) in front.pick_space; limits on their bounds; watts, area "
                "and displaced routing on " + det["scale"]), pick_axes=keys, reported_axes=[k for k in all_keys if k not in keys],
               **det, knee=kn, knee_same_as_pick=kn == i, neighbours=F.neighbours(pts, i, all_keys),
               no_candidate_inside=outside, interaction_axes=sorted(k for k in all_keys if interaction(k)),
               over_bound={k: v for k, v in pts[i].items() if k.startswith("u.") and v is not None and v > 1.0})
    live = [k for k in keys if k in det["span"]]
    val = lambda p: (lambda s_: (max(s_) + F.RHO * sum(s_)) if s_ else 0.0)(
        [(F._v(p, k) - det["aspiration"][k]) / det["span"][k] for k in live])
    order = sorted(range(len(pts)), key=lambda q: val(pts[q]))
    if len(order) > 1:
        ru = order[1] if order[0] == i else order[0]
        rep["runner_up"] = dict(index=ru, p_pick_holds=F.p_pick_holds(pts, i, [pts[ru]], det["aspiration"], keys,
                                                                    det["span"])[0],
                                delta={k: F._v(pts[ru], k) - F._v(pts[i], k) for k in all_keys})
    if "W" in all_keys:
        lw = min(range(len(pts)), key=lambda q: F._v(pts[q], "W"))
        rep["vs_lowest_watts"] = dict(index=lw, same=lw == i,
                                      pays_W=F._v(pts[i], "W") - F._v(pts[lw], "W"),
                                      pays_share=(F._v(pts[i], "W") / F._v(pts[lw], "W") - 1.0) if F._v(pts[lw], "W") else None,
                                      gains={k: F._v(pts[lw], k) - F._v(pts[i], k) for k in all_keys if k != "W"})
    return i, rep


MONOTONE = ("W", "area", "displaced")       # compose by arithmetic; every u.* is an interaction term (see needs_judge)


def interaction(key):
    """Whether an objective is an interaction term: the pose changes it through its surroundings (pickup at the
    victims near it, the planes under the stage, cables, heat neighbours), so only the placed-board judge settles
    it. Watts, area and displaced routing compose by arithmetic."""
    return not key.startswith(MONOTONE)


def needs_judge(cands):
    """Whether candidates can differ in an interaction term: they do not when they are one variant at one pose
    (differing in feed copper only: its loss, area and displaced routing compose by arithmetic)."""
    return len({(c["module"], tuple(c["pose"])) for c in cands}) > 1


def public(c):
    """A candidate without its working objects, for the report."""
    return {k: v for k, v in c.items() if not k.startswith("_")}


def judge(board_path, cell, facts=None, window=None, part_temp_W=None, log=lambda *a: None):
    """The real evaluator's objectives of one cell on a board, in a window: dict(obj, limits, state, notes, s,
    peak_rss_gb).

    haslam.excite.evaluate with `window` (x0, y0, x1, y1: the stage and its feed nets' ends; None: the board) and the
    cell as the only aggressor solved (sources=): its hot loop, switch node and couplings on the copper as it stands
    there, read by haslam.stage.terms.full_view. Not a whole-board evaluation: no DC and no heat band (on a board
    not routed yet the DC band has no copper to solve anyway), so the feed loss and the junction temperature are
    not judged here and stay as composed. obj: W.stage (the cell's cost terms at the typical point, plus
    part_temp_W, the variant's own parts' temperature loss as the search judged it, when given), u.<name> (per
    limit the CVaR20 over the corner samples of the worst of its observations: each term with its own corners).
    limits: per limit dict(typ, cvar20, worst, over: the share of corners above the bound, value: the typical
    physical value, n).
    s, peak_rss_gb: the call's time and the process's peak resident memory after it."""
    import resource
    import time
    from haslam.excite.evaluate import evaluate
    from haslam.stage import terms as T
    t0 = time.time()
    kw = {}
    if facts:
        kw["intent"] = facts
    if window is not None:
        kw["window"] = tuple(window)
    ev = evaluate(str(board_path), drc=False, log=log, sources=[f"cell:{cell}"], **kw)
    v = T.full_view(ev, cell)
    raw = {}
    for o in ev.get("observations") or []:
        raw.setdefault((o.get("id"), (o.get("label") or "")[:90]), o)
    obj = {}
    state = (v.get("cell_row") or {}).get("state")
    if state not in (None, "ok"):
        # the evaluator's copper model finds the hot loop open here (KiCad may find it connected: a raster split):
        # its harms are then priced at their caps, which is no judgement of this candidate
        return dict(obj={}, limits={}, state=state, notes=(ev.get("notes") or [])[:8],
                    s=round(time.time() - t0, 1),
                    peak_rss_gb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1048576, 2))
    if True:
        st = [n["typ"] for k, ts in v["cost_terms"].items() if k != "loss.part_temp" for n in ts]
        if st and all(x is not None for x in st):
            obj["W.stage"] = float(sum(st)) + float(part_temp_W or 0.0)
    ids = dict(overshoot="overshoot.peak", pickup="pickup.peak", supply="supply.peak", cable_cm="cable_cm.v")
    limits = {}
    for name, ns in v["limits"].items():
        if name == "temp.junction":
            continue
        best = None
        for n in ns:
            o = raw.get((ids.get(name, name), n["label"]))
            us = sorted(u for u in ((o or {}).get("u") or [n["u_typ"], n["u_worst"]]) if u is not None)
            if not us:
                continue
            k = max(1, math.ceil(0.2 * len(us)))
            row = dict(typ=n["u_typ"], cvar20=sum(us[-k:]) / k, worst=us[-1], over=sum(1 for u in us if u > 1.0) / len(us),
                       value=n["typ"], label=n["label"])
            if best is None or row["cvar20"] > best["cvar20"]:
                best = row
        if best is not None:
            limits[name] = dict(best, n=len(ns))
            obj[f"u.{name}"] = best["cvar20"]
    return dict(obj=obj, limits=limits, state=(v.get("cell_row") or {}).get("state"),
                notes=(ev.get("notes") or [])[:8], s=round(time.time() - t0, 1),
                peak_rss_gb=round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1048576, 2))


def agreement(pairs):
    """Per objective, how the composed values of the judged candidates rank against the judged ones:
    {axis: dict(n, spearman, composed range, judged range)} over `pairs` [(composed obj, judged obj)]."""
    out = {}
    axes = sorted({k for c, j in pairs for k in c if k in j})
    for k in axes:
        xs = [(c[k], j[k]) for c, j in pairs if k in c and k in j]
        if len(xs) < 2:
            continue
        def ranks(v):
            o = sorted(range(len(v)), key=lambda i: v[i])
            r = [0.0] * len(v)
            i = 0
            while i < len(o):
                e = i
                while e + 1 < len(o) and v[o[e + 1]] == v[o[i]]:
                    e += 1
                for q in range(i, e + 1):
                    r[o[q]] = (i + e) / 2.0
                i = e + 1
            return r
        ra, rb = ranks([x[0] for x in xs]), ranks([x[1] for x in xs])
        ma, mb = sum(ra) / len(ra), sum(rb) / len(rb)
        da, db = sum((x - ma) ** 2 for x in ra), sum((x - mb) ** 2 for x in rb)
        rho = None if da <= 0 or db <= 0 else sum((x - ma) * (y - mb) for x, y in zip(ra, rb)) / math.sqrt(da * db)
        out[k] = dict(n=len(xs), spearman=rho, composed=[min(x[0] for x in xs), max(x[0] for x in xs)],
                      judged=[min(x[1] for x in xs), max(x[1] for x in xs)])
    return out


PROJECT_FILES = (".kicad_pro", ".kicad_dru", ".kicad_prl", ".haslam_intent.json")


def _project_beside(src, dst):
    """Copy the project files of board `src` beside board `dst` (same stem): a board read without them takes the
    loader's rule defaults (a 0.5 mm copper-to-edge clearance, say) instead of the board's own."""
    for ext in PROJECT_FILES:
        s, t = Path(src).with_suffix(ext), Path(dst).with_suffix(ext)
        if s.exists() and s.resolve() != t.resolve():
            shutil.copy2(s, t)


def hold(src, dst, modules, log=print, overlap_ok=False, immovable=(), poses=None):
    """Write each module's hot-loop copper at its placed anchor's pose (haslam.module.apply), in turn, src -> dst.
    overlap_ok: hold a module even where other parts lie on it (conflicts): the caller places those parts again
    around it (haslam.joint.stages: the held parts are locked and the module's keep-outs keep footprints off its
    copper). poses: {cell: (x, y, rot)} of the anchors (the pick's; default where they stand). immovable: uuids
    of the parts placement will not move (the placer's pinned and anchored parts, beside the locked ones): a stage
    on one of them is not held. Returns {held: [{cell, anchor, zones, vias, locked, sealed, conflicts}], skipped: [{cell,
    why}]}."""
    from haslam.board.kicad_file import load
    from haslam.module import apply, plan
    cur = Path(dst).with_suffix(".hold0.kicad_pcb")
    shutil.copy2(src, cur)
    _project_beside(src, cur)       # its rules are the board's own, as front()'s legal poses read them
    rep = dict(held=[], skipped=[])
    for k, (f, m) in enumerate(modules):
        cell = (m.get("source") or {}).get("cell")
        anchor = (m.get("anchor") or {}).get("ref")
        b = load(str(cur))
        inside = board_inside(b)
        at = (poses or {}).get(cell)
        try:
            p = plan(b, m, anchor, at=at, inside=inside)
            why = conflicts(b, p)
        except ValueError as e:
            rep["skipped"].append(dict(cell=cell, why=str(e)))
            log(f"stage {cell}: not held ({e})")
            continue
        if p["unmatched"]:
            rep["skipped"].append(dict(cell=cell, why=[f"{len(p['unmatched'])} slot(s) unmatched"] + why[:8]))
            log(f"stage {cell}: not held ({len(p['unmatched'])} slot(s) unmatched)")
            continue
        if why and not overlap_ok:
            rep["skipped"].append(dict(cell=cell, why=why[:8]))
            log(f"stage {cell}: not held ({'; '.join(why[:3])})")
            continue
        fp_at = {f.uuid: (f.x, f.y) for f in b.footprints}
        snap = max((math.dist(fp_at[u], mv[:2]) for u, mv in p["moves"].items() if u in fp_at), default=0.0)
        stuck = _locked_conflict(b, p, immovable)
        if stuck or any(w == "a held part off the board" or w.startswith("fixed copper") for w in why):
            why = ([f"on a part placement will not move ({', '.join(stuck)})"] if stuck else []) + why
            rep["skipped"].append(dict(cell=cell, why=why[:8], snap_mm=round(snap, 2)))
            log(f"stage {cell}: not held ({'; '.join(w for w in why if w.startswith(('a held', 'fixed', 'on a part')))[:200]}; snap {snap:.1f} mm)")
            continue
        nxt = Path(dst).with_suffix(f".hold{k + 1}.kicad_pcb")
        from haslam.route.critical_write import routing
        before = {x["uuid"] for x in routing(cur)}
        _project_beside(src, nxt)
        r = apply(str(cur), str(nxt), str(f), anchor, at=at, inside=inside)
        r["via_uuids"] = sorted(x["uuid"] for x in routing(nxt) if x["uuid"] not in before)
        sealed = p.get("sealed") or []
        rep["held"].append(dict(cell=cell, anchor=anchor, zones=r["zones"], vias=r["vias"], locked=r["locked"],
                                sealed=sealed, conflicts=why[:8], snap_mm=round(snap, 2), moved_to=at, via_uuids=r["via_uuids"]))
        log(f"stage {cell}: held at {anchor} ({r['zones']} zones, {r['vias']} vias)" +
            (f"; no way out of the held copper for {', '.join(sealed)}" if sealed else ""))
        cur = nxt
    shutil.copy2(cur, dst)
    _project_beside(src, dst)
    if rep["held"]:
        # the held copper above every zone the board came with: a stage zone that ties in priority with a board zone
        # it overlaps is an integrity fault (the fill would depend on uuid order), and the board's own zones must
        # stay as given. Only zones named haslam-pst: are changed.
        from haslam.stage.copper import _raise_zone_priorities
        b = load(str(dst))
        own = lambda z: (z.name or "").startswith("haslam-pst:")
        base = max([int(z.priority or 0) for z in b.zones if not own(z)] or [-1]) + 1
        mine = [int(z.priority or 0) for z in b.zones if own(z)]
        if mine and min(mine) < base:
            _raise_zone_priorities(dst, name_prefix="haslam-pst:", by=base - min(mine))
    return rep


def _locked_conflict(board, plan_, immovable=(), why=None):
    """The parts placement will not move (locked, or in `immovable`) that are in the held stage's way, as conflicts()
    judges every other part: its courtyard over a held part's on its side, or one of its pads on the stage's copper
    on its layer or too near a held part's pad. [ref]. (A courtyard merely over the stage's copper is no conflict: a pour floods around a part.)"""
    held = set(plan_["moves"])
    fixed = {f.ref for f in board.footprints if (f.locked or f.uuid in immovable) and f.uuid not in held}
    out = []
    for w in (conflicts(board, plan_) if why is None else why):
        ref = w.split(" ", 1)[0].split(".", 1)[0]
        if (w.endswith(("courtyard over a held part", "on held copper")) or " on a held " in w) and ref in fixed and ref not in out:
            out.append(ref)
    return out


def board_conflicts(board_path, modules, cells, held_vias=()):
    """conflicts() of each held module on the board as it now stands: {cell: [why]} for cells with any (held_vias:
    the modules' own locked vias, not fixed copper of the board)."""
    from haslam.board.kicad_file import load
    from haslam.module import plan
    b = load(str(board_path))
    out = {}
    for _f, m in modules:
        cell = (m.get("source") or {}).get("cell")
        if cell in cells:
            why = conflicts(b, plan(b, m, m["anchor"]["ref"], inside=board_inside(b)), exclude=held_vias)
            if why:
                out[cell] = why[:8]
    return out


KEEPOUT_NAME = "module keep-out"      # haslam.module.apply's footprint keep-outs over the module copper


def drop_keepouts(src, dst):
    """dst = src without haslam.module's footprint keep-outs (placement-only: the routed board does not carry them)."""
    from haslam.route.critical_write import _blocks, _eat_newline
    text = Path(src).read_text(encoding="utf-8")
    out, pos, n = [], 0, 0
    for _h, a, b in _blocks(text, ("zone",)):
        if f'(name "{KEEPOUT_NAME}")' in text[a:b]:
            out.append(text[pos:a])
            pos = _eat_newline(text, b)
            n += 1
    out.append(text[pos:])
    Path(dst).write_text("".join(out), encoding="utf-8")
    return n


def carry_zones(src, dst):
    """dst's zones replaced by src's (every zone and rule area, as the routed work board has them: the input's, their
    priorities as add_soft left them, the held stage copper and the soft pours). The joint loop's output is the input
    plus poses and routing (haslam.joint.stages.finish); with held stages their zones belong to it too. Returns the
    number of zones written."""
    from haslam.route.critical_write import _blocks, _eat_newline, _insert
    st = Path(src).read_text(encoding="utf-8")
    zones = [st[a:b] for _h, a, b in _blocks(st, ("zone",))]
    dt = Path(dst).read_text(encoding="utf-8")
    out, pos = [], 0
    for _h, a, b in _blocks(dt, ("zone",)):
        out.append(dt[pos:a])
        pos = _eat_newline(dt, b)
    out.append(dt[pos:])
    Path(dst).write_text(_insert("".join(out), [z if z.endswith("\n") else z + "\n" for z in zones]), encoding="utf-8")
    return len(zones)


EP_CONNECT = (None, "solid", "relief")   # the search's ep_connect_i knob (tools/research/power/search.py EP_CONNECT)


def synth_kwargs(board, cell, knobs, reference_drc):
    """haslam.stage.copper.synthesize keyword arguments from a stage search trial's copper knobs (the mapping of
    tools/research/power/search.py: sw_width from the switch-node pads' smallest side, ground/input bias, PST14 rule
    keep-outs, thermal vias, the soft spreading zone, exposed-pad connection), with its repair loop against
    `reference_drc`. Keep it in step with search.py."""
    from haslam.stage.copper import _net_pads, region_of, stage_info
    info = stage_info(board, cell)
    sw_pads = _net_pads(board, info, info["sw"], region_of(board, info, 2.0))
    sw0 = min([min(pp.bounds[2] - pp.bounds[0], pp.bounds[3] - pp.bounds[1]) for _f, _p, pp in sw_pads] or [1.0])
    w = {info["gnd"]: knobs["bias"], info["vin"]: -knobs["bias"]} if knobs.get("bias") else {}
    rules = {}
    if int(knobs.get("rule_no_gnd_under_ind", 0)):
        rules["no_gnd_under_inductor"] = {}
    if float(knobs.get("rule_sw_band_mm", 0.0)) > 0.25:
        rules["no_gnd_around_sw"] = dict(width=float(knobs["rule_sw_band_mm"]))
    ko = None
    if rules:
        from haslam.stage.emission import rule_keepouts
        ko = rule_keepouts(board, cell, rules)
    return dict(margin=knobs["margin"], sw_width=sw0 * knobs["sw_scale"], n_vias=int(knobs["n_vias"]), weights=w,
                board=board, keepouts=ko, n_thermal_vias=int(knobs.get("n_thermal_vias", 0)),
                spread_mm=float(knobs.get("spread_mm", 0.0)), ep_connect=EP_CONNECT[int(knobs.get("ep_connect_i", 0))],
                repair=True, reference_drc=reference_drc, via_in_pad=knobs.get("_via_in_pad"),
                escapes=knobs.get("_escapes"), allow_human_copper=False)


def foreign_cuts(board_path, rep, wd):
    """{cell: {net: (pieces with the stage, pieces without)}}: the nets other than a held stage's own whose pads its
    copper splits into more pieces. KiCad's connectivity with the zones refilled (pcbnew_io.copper_items clusters)
    on the held board against the same board without that cell's held copper (strip_cell): a stage's vias and pours
    cut other nets' pours on every layer they pass (a buck's ground vias through a VBUS pour on B.Cu left the USB
    connector's VBUS pad on an island), and the router, which joins pads through pours, then leaves them open."""
    from haslam.board import pcbnew_io
    from haslam.board.kicad_file import load
    from haslam.stage.copper import STAGE_ZONE_PREFIX

    def pieces(path):
        out = {}
        for it in pcbnew_io.copper_items(str(path), clusters=True).get("items") or []:
            if it.get("kind") == "pad" and it.get("net"):
                out.setdefault(it["net"], set()).add(it.get("cluster"))
        return {n: len(c) for n, c in out.items()}
    wd = Path(wd)
    wd.mkdir(parents=True, exist_ok=True)
    held = rep.get("held") or []
    if not held:
        return {}
    b = load(str(board_path))
    base = pieces(board_path)
    out = {}
    for i, h in enumerate(held):
        tag = f"{STAGE_ZONE_PREFIX}{h['cell']}:"
        own = {z.net for z in b.zones if (z.name or "").startswith(tag)}
        own |= {v.net for v in b.vias if v.uuid in set(h.get("via_uuids") or ())}
        dst = wd / f"without{i}.kicad_pcb"
        strip_cell(board_path, dst, h["cell"], h.get("via_uuids") or ())
        for ext in (".kicad_pro", ".kicad_dru"):         # the same rules for both refills
            if Path(board_path).with_suffix(ext).exists():
                shutil.copy2(Path(board_path).with_suffix(ext), dst.with_suffix(ext))
        wo = pieces(dst)
        cut = {n: (k, wo[n]) for n, k in base.items() if n not in own and n in wo and k > wo[n]}
        if cut:
            out[h["cell"]] = cut
    return out


SOFT_OUT_ROLES = {"buck": ("vout",), "boost": ("vin",)}   # the side outside the hot loop (a boost's loop is its output)


def soften_out(board_path, cells):
    """Name the held cells' pours outside their hot loop soft (haslam.stage.resources.SOFT_ZONE_SUFFIX): other nets
    may cross them in the router (haslam.route.hotloop.hard_zone) and KiCad's refill cuts them; the hot loop's pours
    (switch node, ground, the loop's rail) stay hard."""
    from haslam.stage.copper import STAGE_ZONE_PREFIX
    from haslam.stage.resources import SOFT_ZONE_SUFFIX
    p = Path(board_path)
    text = p.read_text(encoding="utf-8")
    for cell in cells:
        cls = cell.split(":")[1] if cell.count(":") >= 2 else ""
        for role in SOFT_OUT_ROLES.get(cls, ()):
            text = text.replace(f'(name "{STAGE_ZONE_PREFIX}{cell}:{role}")',
                                f'(name "{STAGE_ZONE_PREFIX}{cell}:{role}{SOFT_ZONE_SUFFIX}")')
    p.write_text(text, encoding="utf-8")


def strip_cell(src, dst, cell, via_uuids):
    """dst = src without a held cell's copper (its haslam-pst:<cell>: zones, soft ones included, and its vias)."""
    from haslam.route.critical_write import _blocks, _eat_newline, edit
    edit(src, dst, remove=list(via_uuids))
    text = Path(dst).read_text(encoding="utf-8")
    out, pos = [], 0
    tag = f'(name "haslam-pst:{cell}:'
    for _h, a, b in _blocks(text, ("zone",)):
        if tag in text[a:b]:
            out.append(text[pos:a])
            pos = _eat_newline(text, b)
    out.append(text[pos:])
    Path(dst).write_text("".join(out), encoding="utf-8")


def legalize(board_path, modules, rep, workdir, log=print):
    """KiCad's verdict on each held stage of the board at `board_path` (in place), as placed: haslam.stage.legal.check
    of the board against the same board without that stage's copper (no new DRC error, no stage net newly open).
    A stage that is not legal as moved is synthesized again at its pose (haslam.stage.copper.synthesize, the module's
    copper knobs, its repair loop); if that is not legal either, its copper is removed (the cell is left to the
    router, its parts stay). Updates rep["held"] / rep["skipped"]; returns {cell: verdict}."""
    from haslam.board.kicad_file import load
    from haslam.route import drc
    from haslam.stage.copper import synthesize
    from haslam.stage.legal import check
    wd = Path(workdir)
    wd.mkdir(parents=True, exist_ok=True)
    out, keep = {}, []
    for h in rep.get("held") or []:
        cell = h["cell"]
        m = next((m for _f, m in modules if (m.get("source") or {}).get("cell") == cell), None)
        tag = cell.replace(":", "_")
        bare = wd / f"{tag}.bare.kicad_pcb"
        strip_cell(board_path, bare, cell, h.get("via_uuids") or [])
        _with_project(board_path, bare)
        ref = drc.run(str(bare), str(wd / f"{tag}.bare.drc.json"))
        st = _cell_struct(load(str(board_path)), cell)
        v = check(board_path, st, ref, out_json=str(wd / f"{tag}.held.drc.json"))
        verdict = dict(as_moved=dict(ok=v["ok"], new_errors=v["new_errors"], stage_nets_open=v["stage_nets_open"],
                                     nets_more_open=v.get("unconnected_nets")))
        if not v["ok"] and m and m.get("knobs"):
            syn = wd / f"{tag}.synth.kicad_pcb"
            _with_project(board_path, syn)
            try:
                bb = load(str(bare))
                r = synthesize(str(bare), str(syn), _cell_struct(bb, cell), **synth_kwargs(bb, _cell_struct(bb, cell), m["knobs"], str(wd / f"{tag}.bare.drc.json")))
                strip_soft(syn, syn)
                v2 = check(syn, st, ref, out_json=str(wd / f"{tag}.synth.drc.json"))
                verdict["resynthesized"] = dict(ok=v2["ok"], new_errors=v2["new_errors"],
                                                stage_nets_open=v2["stage_nets_open"], repairs=len((r or {}).get("repairs") or []))
                if v2["ok"]:
                    shutil.copy2(syn, board_path)
            except Exception as e:  # noqa: BLE001 - reported; the stage is then not held
                verdict["resynthesized"] = dict(ok=False, error=f"{type(e).__name__}: {e}")
        ok = v["ok"] or (verdict.get("resynthesized") or {}).get("ok")
        if not ok:
            shutil.copy2(bare, board_path)
            rep.setdefault("skipped", []).append(dict(cell=cell, why=["not legal as moved, nor synthesized again"],
                                                      legal=verdict))
            log(f"stage {cell}: not legal on the placed board ({v['new_errors']}, open {v['stage_nets_open']}, "
                f"more open than without it: {v.get('unconnected_nets')}); "
                f"copper removed")
        else:
            h["legal"] = verdict
            keep.append(h)
            log(f"stage {cell}: legal {'as moved' if v['ok'] else 'after synthesis at its pose'}")
        out[cell] = verdict
    rep["held"] = keep
    return out


def strip_soft(src, dst):
    """dst = src without soft stage zones (they are written at the end, add_soft)."""
    from haslam.route.critical_write import _blocks, _eat_newline
    text = Path(src).read_text(encoding="utf-8")
    out, pos = [], 0
    for _h, a, b in _blocks(text, ("zone",)):
        blk = text[a:b]
        if '(name "haslam-pst:' in blk and f'{SOFT_SUFFIX}")' in blk:
            out.append(text[pos:a])
            pos = _eat_newline(text, b)
    out.append(text[pos:])
    Path(dst).write_text("".join(out), encoding="utf-8")


def _with_project(src_board, dst_board):
    for ext in (".kicad_pro", ".kicad_dru"):
        s_ = Path(src_board).with_suffix(ext)
        if s_.exists():
            shutil.copy2(s_, Path(dst_board).with_suffix(ext))


def held_cells(rep):
    return {h["cell"] for h in (rep or {}).get("held") or []}


# ---------------------------------------------------------------------------- soft copper
def _soft_zones(board, module):
    """The module's soft zones at its anchor's pose on `board`: [(net, layer, rings, name, priority 0, min thickness)]."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    from haslam.board import transform as T
    from haslam.stage.copper import STAGE_ZONE_MIN_THICKNESS, zone_rings
    fps = {f.ref: f for f in board.footprints}
    a = fps.get((module.get("anchor") or {}).get("ref"))
    if a is None:
        return []
    role_net = {}
    for p in a.pads:
        r = (module["anchor"].get("pins") or {}).get(p.number)
        if r and p.net:
            role_net.setdefault(r, p.net)
    for r, n in (module.get("nets") or {}).items():     # roles no anchor pad carries (haslam.module.plan does the same)
        role_net.setdefault(r, n)
    n_cu = len(board.stackup.copper) if board.stackup and board.stackup.copper else 2
    flip = (lambda l: T.flip_layer(l, n_cu)) if T.side_sign(a.side) < 0 else (lambda l: l)
    edge = float(getattr(board.rules, "edge_clearance", 0.0) or 0.0) if board.rules else 0.0
    inside = unary_union(board.outline).buffer(-edge) if board.outline else None
    out = []
    for z in module.get("soft") or []:
        n = role_net.get(z["net"])
        if n is None:
            continue
        g = Polygon([T.to_board(x, y, a.x, a.y, a.rot, a.side) for x, y in z["outline"]]).buffer(0)
        if inside is not None:
            g = g.intersection(inside)
        for poly in getattr(g, "geoms", [g]):
            if poly.geom_type == "Polygon" and not poly.buffer(-STAGE_ZONE_MIN_THICKNESS / 2).is_empty:
                out.append((n, flip(z["layer"]), zone_rings(poly), z.get("name") or f"haslam-pst:soft{SOFT_SUFFIX}", 0,
                            STAGE_ZONE_MIN_THICKNESS))
    return out


def _apart(board, zones):
    """Soft zones of one priority must not overlap (KiCad: zones_intersect, whatever their nets): zones of one net
    on one layer that touch are made one (the first one's name); each net's zones, in order, less the earlier
    nets' on its layer grown by the larger of the two nets' clearances; pieces too thin to fill are dropped. The
    stage's own spreading copper comes first, the feed pours after it."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    from haslam.stage.copper import net_clearance, zone_rings
    groups = {}
    for net, layer, rings, name, prio, thick in zones:
        g = groups.setdefault((net, layer), dict(geoms=[], name=name, prio=prio, thick=thick))
        g["geoms"].append(Polygon(rings[0], rings[1:]).buffer(0))
    out, done = [], []
    for (net, layer), g in groups.items():
        u = unary_union(g["geoms"])
        others = [q.buffer(max(net_clearance(board, net), net_clearance(board, n))) for n, l, q in done
                  if l == layer and n != net]
        if others:
            u = u.difference(unary_union(others))
        for poly in getattr(u, "geoms", [u]):
            if poly.geom_type == "Polygon" and not poly.buffer(-g["thick"] / 2).is_empty:
                out.append((net, layer, zone_rings(poly), g["name"], g["prio"], g["thick"]))
                done.append((net, layer, poly))
    return out


def add_soft(src, dst, modules, cells=None, extra=()):
    """dst = src with the held modules' soft heat-spreading zones (and `extra`: more soft zones in _soft_zones' form,
    feed_copper's) one priority above the board's own zones, which are not changed, and below the held stage copper.
    cells: only these cells (None: all). Returns the zone count."""
    from haslam.board.kicad_file import load
    from haslam.stage.copper import _append_zones, _raise_zone_priorities
    b = load(str(src))
    zones = [z for _f, m in modules if cells is None or (m.get("source") or {}).get("cell") in cells
             for z in _soft_zones(b, m)] + list(extra)
    zones = _apart(b, zones)
    if Path(src).resolve() != Path(dst).resolve():
        shutil.copy2(src, dst)
    if zones:
        from haslam.route.critical_write import new_uuid
        # The board's own zones stay exactly as given (the benchmark holds an edit of one, its priority included,
        # to be a foreign change): the soft zones go one priority above the highest of them, so where they overlap
        # one of the board's pours they, not it, are filled (every zone still clears other nets' tracks and pads),
        # and the held stage copper is raised above the soft zones where it is not already.
        own = lambda z: (z.name or "").startswith("haslam-pst:")
        base = max([int(z.priority or 0) for z in b.zones if not own(z)] or [-1]) + 1
        held = [int(z.priority or 0) for z in b.zones if own(z)]
        zones = [(n, l, r, name, base, t, new_uuid()) for n, l, r, name, _p, t in zones]
        if held and min(held) <= base:
            _raise_zone_priorities(dst, name_prefix="haslam-pst:", by=base + 1 - min(held))
        _append_zones(dst, zones)
    return len(zones)


def feed_copper(board, modules, cells, feeds, modes=None):
    """Soft feed pours for the held stages' power nets: (zones, report).

    The high-current feeds between a held stage and the source and loads carry most of a converter board's layout
    loss when the router lays them at the net class's width (smoke: 3 A through 65 mm of 0.2 mm track). Per held
    cell whose chosen feed mode (modes {cell: "need" | "full"}; "track": none) asks for copper, and per power net of
    its DC path (ground left out: it has its pour): the width is the mode's (feed_width) for the largest current any
    edge of the net's tree carries between the stage's terminals and the net's other current-carrying parts
    (haslam.physics.feeds.tree_edges), and the pour lies

    - along the net's own routed tracks, on each track's layer, where the board is routed: the router has shown
      that path to be free of other nets' copper on that layer, so the pour is there along its whole length (a
      straight strip between the pads was cut by whatever lay across it: smoke, a 1 A input feed needed 0.29 mm
      and reached 0);
    - along the straight line between the edge's ends on the stage's layer, where the net has no track yet.

    The width is not set by a rule here: the feed mode is one of the candidate's freedoms, with its loss, its copper
    area and the routing it displaces as objectives (front), and the pick chose it. The pours are soft, as the
    stage's heat-spreading copper: written after routing (add_soft extra=), they yield to every part and every
    other net's copper. The router's own track stays: the pour is in parallel with it."""
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    from haslam.circuit.names import GND_RE
    from haslam.physics import feeds as FE
    from haslam.stage.copper import STAGE_ZONE_MIN_THICKNESS, _track_spec, stage_info, zone_rings
    zones, rep = [], []
    edge = float(getattr(board.rules, "edge_clearance", 0.0) or 0.0) if board.rules else 0.0
    inside = unary_union(board.outline).buffer(-edge) if board.outline else None
    allp = FE.by_net(board, feeds or {})

    def put(net, layer, g, name):
        if inside is not None:
            g = g.intersection(inside)
        for poly in getattr(g, "geoms", [g]):
            if poly.geom_type == "Polygon" and not poly.buffer(-STAGE_ZONE_MIN_THICKNESS / 2).is_empty:
                zones.append((net, layer, zone_rings(poly), name, 0, STAGE_ZONE_MIN_THICKNESS))
    for _f, m in modules:
        cell = cell_of(m)
        mode = (modes or {}).get(cell, "track")
        st = _cell_struct(board, cell) if cell in cells and mode != "track" else None
        if st is None:
            continue
        info = stage_info(board, st)
        mem = {fp.ref for fp in info["fps"]}
        for net, ds in sorted(allp.items()):
            if GND_RE.search(net.split("/")[-1] or net) or len(ds) < 2:
                continue
            if not any(d[0] in mem for d in ds) or all(d[0] in mem for d in ds):
                continue                        # not a net between this stage and the board
            wc = _track_spec(board, net)[0]
            edges = []
            for i, j, L, amp in FE.tree_edges([(d[2], d[3]) for d in ds], [d[4] for d in ds]):
                if ds[i][0] in mem and ds[j][0] in mem or L <= 0 or not amp:
                    continue                    # inside the stage: its own copper
                w = feed_width(mode, amp, L, wc, ds[i][5] + ds[j][5])
                if w > wc:                      # else the router's track is already as wide (a divider's microamps)
                    edges.append((i, j, L, amp, w))
            if not edges:
                continue
            w_net = max(e[4] for e in edges)
            routed = {}
            for t in board.tracks:
                if t.net == net:
                    routed.setdefault(t.layer, []).append(LineString([t.start, t.end]).buffer(w_net / 2))
            for layer, gs in sorted(routed.items()):
                put(net, layer, unary_union(gs), f"haslam-pst:{cell}:feed:{net}:{layer}{SOFT_SUFFIX}")
            for i, j, L, amp, w in edges:
                if not routed:
                    put(net, info["layer"], LineString([ds[i][2:4], ds[j][2:4]]).buffer(w / 2, cap_style=2),
                        f"haslam-pst:{cell}:feed:{ds[i][0]}-{ds[j][0]}{SOFT_SUFFIX}")
                rep.append(dict(cell=cell, net=net, edge=[ds[i][0], ds[j][0]], mode=mode, I_A=round(amp, 4),
                                length_mm=round(L, 2), width_mm=round(w_net if routed else w, 3),
                                along="the net's routed tracks" if routed else "the straight line (no track)",
                                layers=sorted(routed) or [info["layer"]],
                                W_track=amp * amp * FE.RHO_OHM_MM / (FE.CU_T_MM * wc) * L,
                                W_pour=amp * amp * FE.RHO_OHM_MM / (FE.CU_T_MM * (w_net if routed else w)) * L))
    return zones, rep


def exchange_rate(pareto, objectives, chosen):
    """W per mm^2 of displaced routing at which the stage search's own Pareto set trades watts for routing room around
    the chosen member: the smallest (W_m - W_c) / (R_c - R_m) over members m using less room (R: the "resources"
    objective, haslam.stage.resources' mm^2 of other nets' routing displaced; W: "watts"). None when no member uses less
    room (the chosen stage is also the leanest: the search shows no price for room) or there is no resources objective."""
    if "resources" not in objectives or "watts" not in objectives:
        return None
    iw, ir = objectives.index("watts"), objectives.index("resources")
    c = next((p for p in pareto if p.get("trial") == chosen), None)
    if c is None:
        return None
    best = None
    for p in pareto:
        dr = c["values"][ir] - p["values"][ir]
        dw = p["values"][iw] - c["values"][iw]
        if dr > 0 and dw > 0:
            rate = dw / dr
            best = rate if best is None else min(best, rate)
    return best


def soft_price(board_path, modules, cells, workdir, log=print):
    """opts['stage_soft'] items for the grid router (critical_grid.stage_soft_cost): per held cell with soft copper and
    an exchange rate, its copper value map (heat.copper_value on the board with its soft zone added) on the soft zone's
    layer, masked to the zone. Cells without a rate are reported and left unpriced."""
    from shapely.geometry import Polygon
    from shapely.ops import unary_union
    from haslam.board.kicad_file import load
    from haslam.excite.heat import copper_value
    from haslam.stage.copper import net_clearance
    work = Path(workdir) / "soft_value.kicad_pcb"
    add_soft(board_path, work, modules, cells)
    b = load(str(work))
    items, rep = [], []
    for _f, m in modules:
        cell = (m.get("source") or {}).get("cell")
        if cell not in cells or not m.get("soft"):
            continue
        lam = (m.get("exchange") or {}).get("lambda_W_per_mm2")
        if not lam:
            rep.append(dict(cell=cell, priced=False, why="no exchange rate from the search's Pareto set"))
            continue
        try:
            val = copper_value(str(work), cell, b=b, log=lambda *a: None)
        except Exception as e:  # noqa: BLE001 - the price is opt-in; an evaluator failure leaves the cell unpriced
            rep.append(dict(cell=cell, priced=False, why=f"copper_value: {type(e).__name__}: {e}"))
            continue
        for n, layer, rings, name, _prio, _t in _soft_zones(b, m):
            if layer not in val["cost_W"]:
                continue
            r, x0, y0, pitch = val["cost_W"][layer]
            # cost_W is d loss / d copper (negative where copper helps): cutting costs its negative
            items.append(dict(layer=layer, net=n, raster=-r, x0=x0 - pitch / 2, y0=y0 - pitch / 2, pitch=pitch,
                              mask=unary_union([Polygon(rings[0], rings[1:])]), clearance=net_clearance(b, n),
                              lambda_W_per_mm2=float(lam), cell=cell))
        rep.append(dict(cell=cell, priced=True, lambda_W_per_mm2=lam))
    log(f"stage soft copper: {sum(1 for r in rep if r['priced'])} of {len(rep)} cells priced")
    return items, rep


# ---------------------------------------------------------------------------- ports (PST9)
def _cell_struct(board, cell):
    from haslam.circuit.brief import build
    return next((s for s in build(board, facts=False).get("structures") or [] if s.get("id") == cell), None)


def stage_feeds(modules):
    """{"REF.NUM": A} stated by the modules (their "feeds": the evaluator's DC plan of the board under the facts the
    stages were judged with, tools/research/power/m3_modules.py); {} when none carries any."""
    out = {}
    for _f, m in modules:
        out.update(m.get("feeds") or {})
    return out


def feed_currents(board, board_path, modules):
    """{"REF.NUM": A into the net's copper}: the evaluator's DC plan of the board under its own facts
    (haslam.physics.feeds.pad_currents; class priors without facts), with the modules' stated currents over it."""
    from haslam.excite.beliefs import board_facts
    from haslam.physics import feeds as FE
    try:
        inj = FE.pad_currents(board, board_facts(None, str(board_path)) or None)
    except Exception:  # noqa: BLE001 - no plan of this board: the stated currents alone
        inj = {}
    inj.update(stage_feeds(modules))
    return inj


def _rprime(board, net):
    """Ohm per mm of a track of the net's class width on an outer layer (haslam.stage.ports' copper)."""
    from haslam.stage.copper import _track_spec
    from haslam.stage.ports import CU_T_MM, RHO_CU
    w, _clr = _track_spec(board, net)
    return RHO_CU / (CU_T_MM * 1e-3) / max(w, 1e-3), w


def routed_detour(board, region, net, straight_mm):
    """Routed length of `net`'s tracks outside the stage region over the straight length of its feed tree (>= 1)."""
    from shapely.geometry import LineString
    if not straight_mm or straight_mm < 1e-6:
        return 1.0
    L = sum(LineString([t.start, t.end]).difference(region).length for t in board.tracks if t.net == net)
    return max(1.0, L / straight_mm) if L > 0 else 1.0


def feed_price(role, dests, w_class, poured=False, detour=1.0):
    """(I_port A, price): what the stage exchanges with a net's copper outside it, and the callable (x, y) -> W the
    copper outside the stage dissipates with the port at (x, y) (haslam.physics.feeds).

    dests: [(ref, pads, x, y, A, r)] the net's current-carrying parts outside the stage (FE.by_net), each at its own
    current: on the input net the source (A > 0), on the output net the loads (A < 0), on ground the loads' and the
    source's return pads. The port carries what balances them. A track net is priced along the tree from the port
    to them (tree_loss: every edge at the current through it, times the router's last detour); a poured net (ground
    with a pour: `poured`) as contacts on a sheet (sheet_loss), where the price depends on the port's distances to
    the source's and the loads' return pads only through their logarithms, weighted by their currents."""
    from haslam.physics import feeds as FE
    pts = [(d[2], d[3]) for d in dests]
    amps = [d[4] for d in dests]
    i_port = -sum(amps)
    if poured:
        radii = [d[5] for d in dests]
        return i_port, (lambda x, y: FE.sheet_loss([(x, y)] + pts, [i_port] + amps, [w_class / 2] + radii))
    return i_port, (lambda x, y: FE.tree_loss([(x, y)] + pts, [i_port] + amps, w_class, detour=detour))


def port_round(board_path, modules, cells, state, margin=1.0, feeds=None):
    """One PST9 round on the placed (or last routed) board: {zone name: window polygon} for constraints' stage_ports,
    and this round's report. `state` (kept by the caller across rounds): per cell and role the PathFinder history, the
    last choice and the detour the router made for it. feeds: {"REF.NUM": A} (default feed_currents: the evaluator's
    DC plan with the modules' stated currents). Each role's port carries what the net's parts outside the stage
    draw or deliver, and is priced to them, each at its own current (feed_price): a decoupling capacitor carries no
    DC and is no destination. A role with no current-carrying part outside the stage is not negotiated."""
    from shapely.geometry import Point
    from haslam.board.kicad_file import load
    from haslam.physics import feeds as FE
    from haslam.stage import ports as PT
    from haslam.stage.copper import region_of, stage_info
    b = load(str(board_path))
    inj = feeds if feeds is not None else feed_currents(b, board_path, modules)
    windows, rep = {}, []
    zones = {z.name: z for z in b.zones if z.name}
    for _f, m in modules:
        cell = (m.get("source") or {}).get("cell")
        st = _cell_struct(b, cell) if cell in cells else None
        if st is None:
            if cell in cells:
                rep.append(dict(cell=cell, why="cell not found"))
            continue
        info = stage_info(b, st)
        R = region_of(b, info, margin)
        outside = FE.by_net(b, inj, skip={fp.uuid for fp in info["fps"]})
        widths = {r: _rprime(b, info[r])[1] for r in ("vin", "vout", "gnd") if info.get(r)}
        cs = state.setdefault(cell, dict(history={}, choice={}, detour={}))
        ext, cur, dest_rep = {}, {}, {}
        for role in widths:
            net = info[role]
            dests = outside.get(net) or []
            if not dests:
                continue
            # ground with a pour of its own on the board (not the stage's): the return spreads in a sheet
            poured = role == "gnd" and any(z.net == net and not (z.name or "").startswith("haslam-pst:")
                                           for z in b.zones)
            last = cs["choice"].get(role)
            if last is not None and not poured:       # the router's detour for last round's choice, on this board
                cs["detour"][role] = routed_detour(b, R, net, FE.tree_length([tuple(last[1:3])] +
                                                                              [(d[2], d[3]) for d in dests]))
            cur[role], ext[role] = feed_price(role, dests, widths[role], poured=poured,
                                              detour=1.0 if poured else cs["detour"].get(role, 1.0))
            cur[role] = abs(cur[role])
            dest_rep[role] = dict(I_port_A=round(cur[role], 4), model="sheet" if poured else "tree",
                                  dests={d[0]: round(d[4], 4) for d in dests})
        if not ext:
            rep.append(dict(cell=cell, why="no current-carrying part outside the stage on its nets"))
            continue
        curves = {r: c for r, c in PT.menu(b, st, info, R, cur, widths).items() if r in ext}
        choice = PT.negotiate(curves, ext, history=cs["history"])
        conv = PT.converged(cs["choice"], choice)
        cs["choice"] = choice
        for role, ch in choice.items():
            # held as moved: named by role; synthesized again at its pose (legalize): named by net
            z = zones.get(f"haslam-pst:{cell}:{role}") or zones.get(f"haslam-pst:{cell}:{info[role]}")
            if z is None or z.outline is None:
                continue
            pt = Point(ch[1], ch[2])
            windows[z.name] = pt.buffer(z.outline.distance(pt) + widths.get(role, 0.2))
        rep.append(dict(cell=cell, converged=conv,
                        choice={r: dict(s=round(c[0], 2), x=round(c[1], 3), y=round(c[2], 3), W_int=c[3], W_ext=c[4])
                                for r, c in choice.items()},
                        feeds=dest_rep, detour={r: round(v, 3) for r, v in cs["detour"].items()}))
    return windows, rep


# ---------------------------------------------------------------------------- rank (PST5)
def stage_key(board_path, unconnected, new_errors, illegal=0, mode="tiebreak", score=None, log=lambda *a: None):
    """(key, physics score) of a routed board: mode "tiebreak" = haslam.rank.board_rank + (hard, open cells, stage
    watts) (restart.py --rank-score's order, branch plx/rank-physics); "pst5" = haslam.rank.physics_board_rank."""
    from haslam import rank
    from haslam.stage.rankstage import score as physics
    s = score if score is not None else physics(board_path, log=log)
    hard, opened, watts = s["score"]
    if mode == "pst5":
        return rank.physics_board_rank(unconnected, new_errors, illegal, hard=hard, open_cells=opened, watts=watts), s
    return tuple(rank.board_rank(unconnected, new_errors, illegal)) + (int(hard), int(opened), float(watts)), s


def write_report(path, rep):
    Path(path).write_text(json.dumps(rep, indent=1, default=str))
