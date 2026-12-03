# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Power-stage synthesis in the place-and-route pipeline (milestone M3, docs/topics/architecture/power-stage-human-parity.md).

Opt-in: haslam.joint.stages calls this only when the stage_modules option names a folder of stage modules
(haslam.stage.macro.export, "haslam.module/1"; tools/research/power/m3_modules.py builds them from a stage search).
Nothing here runs in the default flow.

1. Placer (PST4): each module is a rigid macro of its members (haslam.stage.macro.add_module_layouts, rigid).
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
   external price, the feed's I^2 R to the nearest outside pad of its net at the net's class width, scaled by the
   detour the router made for that feed in the previous round (routed feed length / straight length: the router's
   congestion as it shows in watts). The choice is realised as the zone's attach window (constraints stage_ports).
   Rounds stop when the choice repeats (converged) or at the round bound (a compute bound, labelled as such); the
   delivered board is the best by stage_key.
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
    board id)."""
    root = Path(root)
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


def placer_dir(files, workdir):
    """A folder holding exactly these modules, for the placer (haslam.place.pipeline stage_module_dir)."""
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


def conflicts(board, plan):
    """Why a module plan (haslam.module.plan) cannot be held on `board` as placed: other parts' courtyards over the held
    parts' courtyards at their module poses (same side), or other parts' pads on the module's copper (same layer)."""
    from shapely.geometry import Polygon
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


def fit_pose(board, module, anchor):
    """(x, y, rot) of the anchor nearest its placed pose (translation first, then the other three quarter turns) at
    which the held stage's parts (courtyards at the module poses) lie inside the board less its edge clearance and the
    stage (parts and copper; its copper is clipped to the board) is off every locked part's courtyard. The other parts are placed again around it afterwards
    (haslam.joint.stages), so only the outline and locked parts constrain it. Grid FIT_STEP_MM (a compute bound);
    None when no pose fits."""
    from shapely import affinity
    from shapely.ops import unary_union
    from shapely.prepared import prep
    from haslam.board import transform as T
    from haslam.module import plan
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
    locked = [c for f in board.footprints if f.locked and f.uuid not in held for c in (T.courtyard(f, which="extent") or [])]
    obs = prep(unary_union(locked)) if locked else None
    x0, y0, x1, y1 = (inside or G).bounds
    n = int(max(x1 - x0, y1 - y0) / FIT_STEP_MM) + 1
    offs = sorted(((i * FIT_STEP_MM, j * FIT_STEP_MM) for i in range(-n, n + 1) for j in range(-n, n + 1)),
                  key=lambda d: d[0] ** 2 + d[1] ** 2)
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
                return (x, y, r)
    return None


def hold(src, dst, modules, log=print, overlap_ok=False):
    """Write each module's hot-loop copper at its placed anchor's pose (haslam.module.apply), in turn, src -> dst.
    overlap_ok: hold a module even where other parts lie on it (conflicts): the caller places those parts again
    around it (haslam.joint.stages: the held parts are locked and the module's keep-outs keep footprints off its
    copper). Returns {held: [{cell, anchor, zones, vias, locked, conflicts}], skipped: [{cell, why}]}."""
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
                    "a held part off the board" in why or _locked_conflict(b, p)):
                at = fit_pose(b, m, anchor)            # parts around it are placed again: only outline and locked parts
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
        if any(w == "a held part off the board" for w in why):
            rep["skipped"].append(dict(cell=cell, why=why[:8], snap_mm=round(snap, 2)))
            log(f"stage {cell}: not held (a held part would be off the board; snap {snap:.1f} mm)")
            continue
        nxt = Path(dst).with_suffix(f".hold{k + 1}.kicad_pcb")
        r = apply(str(cur), str(nxt), str(f), anchor, at=at, inside=inside)
        rep["held"].append(dict(cell=cell, anchor=anchor, zones=r["zones"], vias=r["vias"], locked=r["locked"],
                                conflicts=why[:8], snap_mm=round(snap, 2), moved_to=at))
        log(f"stage {cell}: held at {anchor} ({r['zones']} zones, {r['vias']} vias)")
        cur = nxt
    shutil.copy2(cur, dst)
    return rep


def _locked_conflict(board, plan_):
    """Whether a locked part (not held) overlaps the held stage: such a part is not placed again."""
    from haslam.board import transform as T
    held = set(plan_["moves"])
    G = _held_geometry(board, plan_)
    return any(c.intersection(G).area > 1e-3 for f in board.footprints if f.locked and f.uuid not in held
               for c in (T.courtyard(f, which="extent") or []))


def board_conflicts(board_path, modules, cells):
    """conflicts() of each held module on the board as it now stands: {cell: [why]} for cells with any."""
    from haslam.board.kicad_file import load
    from haslam.module import plan
    b = load(str(board_path))
    out = {}
    for _f, m in modules:
        cell = (m.get("source") or {}).get("cell")
        if cell in cells:
            why = conflicts(b, plan(b, m, m["anchor"]["ref"], inside=board_inside(b)))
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


def _outside_pads(board, info, net):
    members = {fp.uuid for fp in info["fps"]}
    return [(p.x, p.y) for fp in board.footprints if fp.uuid not in members for p in fp.pads if p.net == net]


def _rprime(board, net):
    """Ohm per mm of a track of the net's class width on an outer layer (haslam.stage.ports' copper)."""
    from haslam.stage.copper import _track_spec
    from haslam.stage.ports import CU_T_MM, RHO_CU
    w, _clr = _track_spec(board, net)
    return RHO_CU / (CU_T_MM * 1e-3) / max(w, 1e-3), w


def routed_detour(board, region, net, port_xy, dest):
    """Routed length of `net`'s tracks outside the stage region over the straight port-to-destination length (>= 1)."""
    from shapely.geometry import LineString
    if port_xy is None or dest is None:
        return 1.0
    d0 = math.dist(port_xy, dest)
    if d0 < 1e-6:
        return 1.0
    L = sum(LineString([t.start, t.end]).difference(region).length for t in board.tracks if t.net == net)
    return max(1.0, L / d0) if L > 0 else 1.0


def port_round(board_path, modules, cells, state, margin=1.0):
    """One PST9 round on the placed (or last routed) board: {zone name: window polygon} for constraints' stage_ports,
    and this round's report. `state` (kept by the caller across rounds): per cell and role the PathFinder history, the
    last choice and the detour the router made for it."""
    from shapely.geometry import Point
    from haslam.board.kicad_file import load
    from haslam.stage import ports as PT
    from haslam.stage.copper import region_of, stage_info
    b = load(str(board_path))
    windows, rep = {}, []
    zones = {z.name: z for z in b.zones if z.name}
    for _f, m in modules:
        cell = (m.get("source") or {}).get("cell")
        cur = m.get("currents") or {}
        st = _cell_struct(b, cell) if cell in cells else None
        if st is None or not cur:
            if cell in cells:
                rep.append(dict(cell=cell, why="no stated currents in the module" if st else "cell not found"))
            continue
        info = stage_info(b, st)
        R = region_of(b, info, margin)
        widths = {r: _rprime(b, info[r])[1] for r in ("vin", "vout", "gnd") if info.get(r)}
        curves = PT.menu(b, st, info, R, cur, widths)
        cs = state.setdefault(cell, dict(history={}, choice={}, detour={}))
        ext = {}
        for role in curves:
            net = info[role]
            dests = _outside_pads(b, info, net)
            if not dests:
                continue
            rp, _w = _rprime(b, net)
            last = cs["choice"].get(role)
            if last is not None:                      # the router's detour for last round's choice, on this board
                dest = min(dests, key=lambda q: math.dist(q, last[1:3]))
                cs["detour"][role] = routed_detour(b, R, net, last[1:3], dest)
            k = cs["detour"].get(role, 1.0)
            I = float(cur.get(role, 0.0))
            ext[role] = (lambda x, y, I=I, rp=rp, k=k, dests=dests:
                         I * I * rp * k * min(math.dist((x, y), q) for q in dests))
        choice = PT.negotiate(curves, ext, history=cs["history"])
        conv = PT.converged(cs["choice"], choice)
        cs["choice"] = choice
        for role, ch in choice.items():
            z = zones.get(f"haslam-pst:{cell}:{role}")
            if z is None or z.outline is None:
                continue
            pt = Point(ch[1], ch[2])
            windows[z.name] = pt.buffer(z.outline.distance(pt) + widths.get(role, 0.2))
        rep.append(dict(cell=cell, converged=conv, choice={r: dict(s=round(c[0], 2), W_int=c[3], W_ext=c[4])
                                                              for r, c in choice.items()},
                        detour={r: round(v, 3) for r, v in cs["detour"].items()}))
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
