# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Power-stage synthesis in the place-and-route pipeline (milestone M3, docs/topics/architecture/power-stage-human-parity.md).

Opt-in: haslam.joint.stages calls this only when the stage_modules option names a folder of stage modules
(haslam.stage.macro.export, "haslam.module/1"; tools/research/power/m3_modules.py builds them from a stage search).
Nothing here runs in the default flow.

1. Placer (PST4): each cell's stage is a rigid macro of its members (haslam.stage.macro.add_module_layouts, rigid),
   placed in its lowest-watts variant's layout. A cell may come with a menu of variants (menus: the search's
   lowest-watts, knee and lowest-resources Pareto members); on the placed board the variant is chosen per cell
   (choose): judged watts plus the search's exchange rate times the routing the variant displaces at this placement.
   Everything after it (hold, legalize, soft copper, ports) takes the chosen variant.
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


def menus(modules):
    """{cell: [(path, module)]}: the variants of each cell (several modules naming one cell: the menu
    tools/research/power/m3_modules.py exports from the search's Pareto set), lowest judged watts first (modules
    without a judged cost last, in file order)."""
    out = {}
    for f, m in modules:
        out.setdefault(cell_of(m), []).append((f, m))
    for vs in out.values():
        vs.sort(key=lambda fm: (watts_of(fm[1]) is None, watts_of(fm[1]) or 0.0))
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


def placement_resources(board, module, immovable=(), feeds=None):
    """What a variant held at its anchor's placed pose takes from this placement: dict(fits, why, mm2).

    mm2: the routing of the board's other nets it displaces, haslam.stage.resources' measure (the search's
    "resources" objective) on the board as placed: per copper layer the held copper (zones; vias on every layer),
    and the held parts' pads at the variant's poses, each grown by its clearance, against the Demand of the nets the
    stage does not hold (RUDY over their pads as placed). A stage that as placed would leave the board or meet fixed
    copper or a locked part is accounted at the pose the hold will move it to (fit_pose; moved_to). fits False: a
    slot has no part, or no pose fits."""
    from shapely.geometry import Point, Polygon
    from shapely.ops import unary_union
    from haslam.board import transform as T
    from haslam.module import plan
    from haslam.stage.resources import Demand, clearance, copper_layers
    anchor = (module.get("anchor") or {}).get("ref")
    try:
        p = plan(board, module, anchor, inside=board_inside(board))
    except ValueError as e:
        return dict(fits=False, why=[str(e)], mm2=None)
    if p["unmatched"]:
        return dict(fits=False, why=[f"{len(p['unmatched'])} slot(s) unmatched"], mm2=None)
    def hard(p_):
        w = [x for x in conflicts(board, p_) if x == "a held part off the board" or x.startswith("fixed copper")]
        stuck = _locked_conflict(board, p_, immovable)
        return w + ([f"on a part placement will not move ({', '.join(stuck)})"] if stuck else [])
    why, at = hard(p), None
    if why:                                 # as the hold does: the pose fit_pose gives, and the account there
        at = fit_pose(board, module, anchor, immovable=immovable, feeds=feeds)
        if at is None:
            return dict(fits=False, why=why[:4], mm2=None)
        p = plan(board, module, anchor, at=at, inside=board_inside(board))
        why = hard(p)
    cu = copper_layers(board)
    hole_clr = float(getattr(board.rules, "hole_clearance", 0.0) or 0.0) if board.rules else 0.0
    per = {l: [] for l in cu}
    nets = set()
    for z in p["zones"]:
        nets.add(z["net"])
        if z["layer"] in per:
            per[z["layer"]].append(Polygon(z["outline"], z.get("holes") or []).buffer(0).buffer(clearance(board, z["net"])))
    for v in p["vias"]:
        nets.add(v["net"])
        c = max(clearance(board, v["net"]), v["drill"] / 2 + hole_clr - v["size"] / 2)
        g = Point(v["x"], v["y"]).buffer(v["size"] / 2 + c)
        for l in cu:
            per[l].append(g)
    for f in board.footprints:
        if f.uuid not in p["moves"]:
            continue
        x0, y0, r0, s0 = p["moves"][f.uuid]
        for q in f.pads:
            w, h = q.size
            pts = []
            for u, v in ((-w / 2, -h / 2), (w / 2, -h / 2), (w / 2, h / 2), (-w / 2, h / 2)):
                u, v = T.rotate(u, v, q.lrot or 0.0)
                pts.append(T.to_board(q.lx + u, q.ly + v, x0, y0, r0, s0))
            g = Polygon(pts).buffer(clearance(board, q.net))
            for l in _poly_layers(q, cu):
                per[l].append(g)
    demand = Demand(board, exclude=nets, members=set(p["moves"]))
    edge = unary_union(board.outline) if board.outline else None
    mm2 = 0.0
    for l in cu:
        if per[l]:
            taken = unary_union(per[l])
            mm2 += demand.displaced(taken.intersection(edge) if edge is not None else taken)
    return dict(fits=not why, why=why[:4], mm2=round(mm2, 4), moved_to=at)


def choose(board, menu, log=print, immovable=(), feeds=None):
    """The variant of each cell for this placement: ([(path, module)] one per cell, report).

    Per variant v: cost_v = W_v + lambda x R_v, W_v its judged stage cost (W), R_v what it displaces of this
    placement's routing (placement_resources, mm^2), lambda the stage search's own exchange rate between the two
    around its lowest-watts member (exchange_rate, W per mm^2, carried by the modules). The placer has no term in
    watts to price room with (its congestion term is RUDY overflow against a weight), so the rate is the search's:
    the least watts the stage itself gives up per mm^2 of routing it frees. Where the placement leaves the stage's
    area free of other nets' demand, R_v is 0 for every variant and the lowest-watts one is held; where it is
    crowded, a leaner variant wins once the room it frees is worth more than its extra watts. Without a rate (one
    variant, no resources objective, or no leaner member) the lowest-watts variant is held. Variants that fit this
    placement at no pose are left out."""
    chosen, rep = [], []
    for cell, vs in menu.items():
        lam = next((x for x in ((m.get("exchange") or {}).get("lambda_W_per_mm2") for _f, m in vs) if x), None)
        rows = []
        for f, m in vs:
            r = (placement_resources(board, m, immovable, feeds) if len(vs) > 1 else dict(fits=True, why=[], mm2=None))
            w = watts_of(m)
            cost = None if w is None or lam is None or r["mm2"] is None else w + lam * r["mm2"]
            rows.append(dict(module=Path(f).name, role=(m.get("menu") or {}).get("role"), watts=w,
                             search_mm2=(m.get("menu") or {}).get("resources_mm2"), placed_mm2=r["mm2"],
                             fits=r["fits"], why=r["why"], moved_to=r.get("moved_to"), cost_W=cost))
        ok = [k for k, r in enumerate(rows) if r["fits"]]
        if len(vs) == 1:
            k, why = 0, "one variant"
        elif not ok:
            k, why = 0, "no variant fits this placement at any pose: the lowest-watts one (the hold reports it)"
        elif lam is None or any(rows[q]["cost_W"] is None for q in ok):
            k, why = ok[0], "no exchange rate between watts and routing room: the lowest-watts variant that fits"
        else:
            k = min(ok, key=lambda q: (rows[q]["cost_W"], q))
            why = (f"lowest watts + {lam:.3g} W/mm^2 x displaced routing at this placement"
                   + ("" if k else " (the lowest-watts variant: the room a leaner one frees is worth less than its "
                                   "extra watts here)"))
        chosen.append(vs[k])
        # the order the hold tries them in: the choice, then the others that fit (by cost, else by watts), then the rest
        rest = sorted((q for q in range(len(vs)) if q != k),
                      key=lambda q: (not rows[q]["fits"], rows[q]["cost_W"] is None, rows[q]["cost_W"] or 0.0, q))
        rep.append(dict(cell=cell, chosen=rows[k]["module"], role=rows[k]["role"], why=why,
                        lambda_W_per_mm2=lam, variants=rows, order=[rows[q]["module"] for q in [k] + rest]))
        log(f"stage {cell}: variant {rows[k]['module']} ({why})")
    return chosen, rep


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


def conflicts(board, plan, exclude=()):
    """Why a module plan (haslam.module.plan) cannot be held on `board` as placed: other parts' courtyards over the held
    parts' courtyards at their module poses (same side), other parts' pads on the module's copper (same layer), or
    fixed copper (fixed_copper; `exclude`: uuids of the module's own locked vias) of another net under a held pad or
    via."""
    from shapely.geometry import Point, Polygon
    from haslam.board import transform as T
    from haslam.route.critical_recheck import pad_poly
    cu = list(board.stackup.copper) if board.stackup and board.stackup.copper else ["F.Cu", "B.Cu"]
    held = {u for u in plan["moves"]}
    held_cy = []
    for f in board.footprints:
        if f.uuid not in held:
            continue
        x0, y0, r0, s0 = plan["moves"][f.uuid]
        for c in getattr(f, "courtyard", None) or []:
            for piece in getattr(c, "geoms", [c]):
                held_cy.append((s0, Polygon([T.to_board(u, v, x0, y0, r0, s0) for u, v in piece.exterior.coords])))
    zones = [(z["layer"], Polygon(z["outline"], z.get("holes") or []).buffer(0)) for z in plan["zones"]]
    why = []
    from haslam.stage.resources import clearance
    # fixed copper (zone fills keep their clearance from it; held vias and pads do not move off it)
    pads = []
    for f in board.footprints:
        if f.uuid in held:
            x0, y0, r0, s0 = plan["moves"][f.uuid]
            for q in f.pads:
                if q.net:
                    pads.append((q.net, _poly_layers(q, cu), Point(*T.to_board(q.lx, q.ly, x0, y0, r0, s0)).buffer(
                        max(q.size) / 2)))
    for n, l, g in fixed_copper(board, exclude):
        for pn, pl, pg in pads:
            if pn != n and l in pl and pg.distance(g) < clearance(board, n):
                why.append(f"fixed copper of {n} on a held {pn} pad")
                break
        for v in plan["vias"]:
            if v["net"] != n and Point(v["x"], v["y"]).distance(g) < v.get("size", 0.6) / 2 + clearance(board, n):
                why.append(f"fixed copper of {n} on a held {v['net']} via")
                break
    inside = board_inside(board)
    if inside is not None:
        for s0, g in held_cy:
            if not inside.buffer(1e-3).contains(g):
                why.append("a held part off the board")
                break
    for f in board.footprints:
        if f.uuid in held:
            continue
        cy = T.courtyard(f, which="extent")
        for s0, g in held_cy:
            if s0 == f.side and any(c.intersection(g).area > 1e-3 for c in cy or []):
                why.append(f"{f.ref} courtyard over a held part")
                break
        for p in f.pads:
            ls = _poly_layers(p, cu)
            if any(l in ls and pad_poly(f, p).intersects(g) for l, g in zones):
                why.append(f"{f.ref}.{p.number} on held copper")
                break
    return why


def board_inside(board):
    """The board less its copper-to-edge clearance (held copper is clipped to it), or None without an outline."""
    from shapely.ops import unary_union
    if not board.outline:
        return None
    edge = float(getattr(board.rules, "edge_clearance", 0.0) or 0.0) if board.rules else 0.0
    return unary_union(board.outline).buffer(-edge)


FIT_STEP_MM = 0.5     # pose search resolution of fit_pose (a compute bound, not a physics number)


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


def _feed_cost(board, plan_, held, feeds):
    """(terminals, outside) for the feed cost of a held stage as a function of its pose: terminals {net: [(x, y, A)]}
    of the held parts at the plan's poses, outside {net: ([(x, y)], [A], class width)} of every other
    current-carrying part where it stands; power nets with current on both sides, ground left out (in a pour the
    loss hardly depends on the distance: haslam.physics.feeds.sheet_loss). None without currents."""
    from haslam.board import transform as T
    from haslam.circuit.names import GND_RE
    from haslam.physics import feeds as FE
    from haslam.stage.copper import _track_spec
    if not feeds:
        return None
    out_ = FE.by_net(board, feeds, skip=held)
    term = {}
    for f in board.footprints:
        if f.uuid not in held:
            continue
        x0, y0, r0, s0 = plan_["moves"][f.uuid]
        per = {}
        for q in f.pads:
            a = feeds.get(f"{f.ref}.{q.number}")
            if a and q.net:
                per.setdefault(q.net, []).append((T.to_board(q.lx, q.ly, x0, y0, r0, s0), a))
        for net, ps in per.items():
            a = sum(x for _p, x in ps)
            if a:
                term.setdefault(net, []).append((sum(p[0] for p, _a in ps) / len(ps), sum(p[1] for p, _a in ps) / len(ps), a))
    nets = [n for n in term if n in out_ and not GND_RE.search(n.split("/")[-1] or n)]
    if not nets:
        return None
    return ({n: term[n] for n in nets},
            {n: ([(d[2], d[3]) for d in out_[n]], [d[4] for d in out_[n]], _track_spec(board, n)[0]) for n in nets})


def fit_pose(board, module, anchor, immovable=(), feeds=None):
    """(x, y, rot) of the anchor at which the held stage's parts (courtyards at the module poses) lie inside the board
    less its edge clearance and the stage (parts and copper; its copper is clipped to the board) is off every part
    the placement around it will not move (locked, or in `immovable`: uuids the placer pinned or anchored) and off
    the input's fixed copper. The other parts are placed again around it afterwards (haslam.joint.stages).

    Among the poses that fit (grid FIT_STEP_MM, four quarter turns: a compute bound): with `feeds` ({"REF.NUM": A},
    feed_currents) the one whose power nets dissipate least between the stage's terminals and the source and loads
    where they stand (haslam.physics.feeds.tree_loss, every part at its own current), the nearest of equals;
    without currents the nearest to the placed pose (translation first, then the other quarter turns). None when
    no pose fits."""
    from shapely import affinity
    from shapely.ops import unary_union
    from shapely.prepared import prep
    from haslam.board import transform as T
    from haslam.module import plan
    from haslam.physics import feeds as FE
    fps = {f.ref: f for f in board.footprints}
    a = fps[anchor]
    p0 = plan(board, module, anchor)
    held = set(p0["moves"])
    G = _held_geometry(board, p0)
    C = _held_geometry(board, p0, parts_only=True)
    # into the anchor's frame: board = M(placed) . local, so local = M(placed)^-1 . board
    def mat(x, y, r):
        o = T.to_board(0.0, 0.0, x, y, r, a.side)
        ex, ey = T.to_board(1.0, 0.0, x, y, r, a.side), T.to_board(0.0, 1.0, x, y, r, a.side)
        return [ex[0] - o[0], ey[0] - o[0], ex[1] - o[1], ey[1] - o[1], o[0], o[1]]
    import numpy as np
    m0 = mat(a.x, a.y, a.rot)
    A = np.array([[m0[0], m0[1], m0[4]], [m0[2], m0[3], m0[5]], [0, 0, 1.0]])
    Ai = np.linalg.inv(A)
    inv = [Ai[0, 0], Ai[0, 1], Ai[1, 0], Ai[1, 1], Ai[0, 2], Ai[1, 2]]
    L, LC = affinity.affine_transform(G, inv), affinity.affine_transform(C, inv)   # copper is clipped to the board
    inside = board_inside(board)
    ins = prep(inside) if inside is not None else None
    from haslam.stage.resources import clearance
    fixed = [c for f in board.footprints if (f.locked or f.uuid in immovable) and f.uuid not in held
             for c in (T.courtyard(f, which="extent") or [])]
    # fixed copper of any net and layer, grown by its net's clearance: conservative (the stage's own nets and the
    # other layer are not told apart here; conflicts() is exact per layer and net)
    fixed += [g.buffer(clearance(board, n)) for n, _l, g in fixed_copper(board)]
    obs = prep(unary_union(fixed)) if fixed else None
    x0, y0, x1, y1 = (inside or G).bounds
    n = int(max(x1 - x0, y1 - y0) / FIT_STEP_MM) + 1
    offs = sorted(((i * FIT_STEP_MM, j * FIT_STEP_MM) for i in range(-n, n + 1) for j in range(-n, n + 1)),
                  key=lambda d: d[0] ** 2 + d[1] ** 2)
    fc = _feed_cost(board, p0, held, feeds)
    if fc is not None:                      # the stage's terminals in the anchor's frame
        term = {net: [(Ai[0, 0] * x + Ai[0, 1] * y + Ai[0, 2], Ai[1, 0] * x + Ai[1, 1] * y + Ai[1, 2], amp)
                      for x, y, amp in ts] for net, ts in fc[0].items()}

    def cost(M):
        w = 0.0
        for net, ts in term.items():
            pts, amps, wc = fc[1][net]
            w += FE.tree_loss([(M[0] * x + M[1] * y + M[4], M[2] * x + M[3] * y + M[5]) for x, y, _a in ts] + pts,
                              [t[2] for t in ts] + amps, wc)
        return w
    best = None
    for dr in (0.0, 90.0, 180.0, 270.0):
        r = (a.rot + dr) % 360.0
        for dx, dy in offs:
            x, y = a.x + dx, a.y + dy
            if not (x0 <= x <= x1 and y0 <= y <= y1):
                continue
            M = mat(x, y, r)
            if ins is not None and not ins.contains(affinity.affine_transform(LC, M)):
                continue
            if obs is None or not obs.intersects(affinity.affine_transform(L, M)):
                if fc is None:
                    return (x, y, r)
                key = (round(cost(M), 9), dr != 0.0, dx * dx + dy * dy)
                if best is None or key < best[0]:
                    best = (key, (x, y, r))
    return best[1] if best else None


def hold(src, dst, modules, log=print, overlap_ok=False, immovable=(), feeds=None):
    """Write each module's hot-loop copper at its placed anchor's pose (haslam.module.apply), in turn, src -> dst.
    overlap_ok: hold a module even where other parts lie on it (conflicts): the caller places those parts again
    around it (haslam.joint.stages: the held parts are locked and the module's keep-outs keep footprints off its
    copper). immovable: uuids of the parts that placement will not move (the placer's pinned and anchored parts,
    beside the locked ones): a stage on one of them is moved first (fit_pose, by `feeds` when given), and not held
    when no pose is clear of them. Returns {held: [{cell, anchor, zones, vias, locked, conflicts}], skipped:
    [{cell, why}]}."""
    from haslam.board.kicad_file import load
    from haslam.module import apply, plan
    cur = Path(dst).with_suffix(".hold0.kicad_pcb")
    shutil.copy2(src, cur)
    rep = dict(held=[], skipped=[])
    for k, (f, m) in enumerate(modules):
        cell = (m.get("source") or {}).get("cell")
        anchor = (m.get("anchor") or {}).get("ref")
        b = load(str(cur))
        inside = board_inside(b)
        at = None
        try:
            p = plan(b, m, anchor, inside=inside)
            why = conflicts(b, p)
            if overlap_ok and not p["unmatched"] and (
                    "a held part off the board" in why or _locked_conflict(b, p, immovable)
                    or any(w.startswith("fixed copper") for w in why)):
                # parts around it are placed again: only the outline, fixed copper and immovable parts bind
                at = fit_pose(b, m, anchor, immovable=immovable, feeds=feeds)
                if at is not None:
                    p = plan(b, m, anchor, at=at, inside=inside)
                    why = conflicts(b, p)
        except ValueError as e:
            rep["skipped"].append(dict(cell=cell, why=str(e)))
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
            why = ([f"no pose clear of the parts placement will not move ({', '.join(stuck)})"] if stuck else []) + why
            rep["skipped"].append(dict(cell=cell, why=why[:8], snap_mm=round(snap, 2)))
            log(f"stage {cell}: not held ({'; '.join(w for w in why if w.startswith(('a held', 'fixed', 'no pose')))[:200]}; snap {snap:.1f} mm)")
            continue
        nxt = Path(dst).with_suffix(f".hold{k + 1}.kicad_pcb")
        from haslam.route.critical_write import routing
        before = {x["uuid"] for x in routing(cur)}
        r = apply(str(cur), str(nxt), str(f), anchor, at=at, inside=inside)
        r["via_uuids"] = sorted(x["uuid"] for x in routing(nxt) if x["uuid"] not in before)
        rep["held"].append(dict(cell=cell, anchor=anchor, zones=r["zones"], vias=r["vias"], locked=r["locked"],
                                conflicts=why[:8], snap_mm=round(snap, 2), moved_to=at, via_uuids=r["via_uuids"]))
        log(f"stage {cell}: held at {anchor} ({r['zones']} zones, {r['vias']} vias)")
        cur = nxt
    shutil.copy2(cur, dst)
    return rep


def _locked_conflict(board, plan_, immovable=()):
    """The parts placement will not move (locked, or in `immovable`) that overlap the held stage: [ref]."""
    from haslam.board import transform as T
    held = set(plan_["moves"])
    G = _held_geometry(board, plan_)
    return [f.ref for f in board.footprints if (f.locked or f.uuid in immovable) and f.uuid not in held
            and any(c.intersection(G).area > 1e-3 for c in (T.courtyard(f, which="extent") or []))]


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
                allow_human_copper=False)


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
        verdict = dict(as_moved=dict(ok=v["ok"], new_errors=v["new_errors"], stage_nets_open=v["stage_nets_open"]))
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
            log(f"stage {cell}: not legal on the placed board ({v['new_errors']}, open {v['stage_nets_open']}); "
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
    flip = (lambda l: {"F.Cu": "B.Cu", "B.Cu": "F.Cu"}.get(l, l)) if T.side_sign(a.side) < 0 else (lambda l: l)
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


def add_soft(src, dst, modules, cells=None):
    """dst = src with the held modules' soft heat-spreading zones as the board's lowest-priority pours (every other zone
    one priority up, as haslam.stage.copper writes them). cells: only these cells (None: all). Returns the zone count."""
    from haslam.board.kicad_file import load
    from haslam.stage.copper import _append_zones, _raise_zone_priorities
    b = load(str(src))
    zones = [z for _f, m in modules if cells is None or (m.get("source") or {}).get("cell") in cells
             for z in _soft_zones(b, m)]
    if Path(src).resolve() != Path(dst).resolve():
        shutil.copy2(src, dst)
    if zones:
        import uuid
        zones = [(*z, str(uuid.uuid4())) for z in zones]
        _append_zones(dst, zones)
        _raise_zone_priorities(dst, keep=[z[6] for z in zones])
    return len(zones)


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
