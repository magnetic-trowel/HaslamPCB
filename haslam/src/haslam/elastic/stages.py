# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Converter power stages as rigid modules: haslam.stage's synthesis on one side, a module file on the other.

    specs, rep = stages.synthesize("board.kicad_pcb")       # subprocess into the stage checkout, cached
    specs = stages.load_specs("stages.json")                 # pre-made (hand-designed, library) stages
    design = io.load("board.kicad_pcb", modules=specs)       # each spec one rigid Body (io._module_body -> attach)
    python -m haslam.elastic IN OUT --stages auto|none|FILE

Boundary. The synthesis (haslam.stage: member poses from knobs, stage copper, KiCad DRC, the copper-aware cell quote)
lives in this checkout (haslam.stage), or in another one named by env HASLAM_STAGE_SRC. It runs there as a
subprocess (tools/research/elastic/stage_synth.py of this checkout, with that checkout's haslam/src first on
PYTHONPATH) and writes the module file; nothing of it is imported here, so the two `haslam` packages never meet.
Results are cached under HASLAM_STAGE_CACHE (default /var/tmp/$USER/elastic/stages) by a hash of the board, its
project and intent files, the stage checkout's commit and Python sources, and the arguments.

Module spec (JSON; "haslam.module/1" fields where they fit, plus ext "haslam.elastic.stage/1"). Frame: the anchor
footprint's library frame, front side up (the anchor at (0, 0), rotation 0), mm, y down:

    name        "stage:U201"
    anchor      {ref, lib_id}
    cells       [commutation cell ids of the circuit brief] (one module per controller / high-side switch: a
                buck-boost's two cells share the IC and the inductor)
    parts       {ref: [x, y, rot, side]} every member's pose ('F' = the anchor's side)
    copper      [{net, layers: [layer], outline: [[x, y]...], holes: [[[x, y]...]...], priority, kind}] the stage's
                copper as KiCad filled it ("fill") and its tracks ("track"); written as zones of that outline
                (io.write: priority MODULE_ZONE_PRIORITY + priority, holes kept). `priority` present marks stage copper
    vias        [{net, x, y, size, drill}]
    keep        [{cell, layers, outline, nets, why}] areas only `nets` may use on `layers` (the return path under each
                hot loop on the layers the loop is not on); they move with the body (grounds/stage.py)
    ports       [{net, role, cell, layer, x, y, dir: [dx, dy], current_A, width?}] where an external stage net leaves
                its copper: vin at the input capacitors, vout at the output capacitors (or the inductor's output pad),
                gnd at the input capacitors' ground. A band of that net ends on the port, nowhere else in the module
                With lanes (stage_synth.py, haslam.stage.macro.module_ports): kind "edge" (an external stage net's
                stretch of the module's outer boundary; exposed False: none, the net falls back to escape.py) and kind
                "lane" (a signal pin's reserved lane end: a round pad of the lane width on the lane's layer)
    lanes       {tracks: [{net, layer, width, a, b}], vias: [{net, x, y, size, drill}]} the reserved lanes, drawn as
                module tracks and vias (_add_lanes); escape.py then runs only for pins no lane or edge port reaches
                (body.stage["fallback"])
    internal_nets   stage nets with no pad outside the module
    angles      null (any rotation), or the allowed rotations
    quotes      {cell: {L_nH, R_mohm, state, quote_W, knobs, area_mm2, trial}}: haslam.stage's cell quote
    alternatives    [{parts, copper, vias, keep, ports, quotes}] other DRC-clean layouts of the same members

Loading (attach, from io._module_body). Each port becomes a pad of the body (PadShape.port = role, ref = module name,
never written): on the port's layer a square of the port width just inside the net's copper; for a ground port, a
through pad on the module's ground via nearest the port (the stage's join to the ground pour: a through pad over a pour
is served by it, on a board without one a band ends there). The module's real pads of a net with a port that its own
copper joins to the port are not pins of the net (`body.port_closed`): the planner then plans that net's band to the
port only, and plans nothing inside the module (plan._bonded_groups joins pads the module's copper joins anyway).
`body.stage` keeps the spec's cells, ports and quotes; `body.keep_areas` [(layers, local polygon, nets)].
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from contextlib import contextmanager

from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

from .model import ALL, PadShape

EXT = "haslam.elastic.stage/1"      # the spec extension stage_synth.py writes
PORT_W_MIN, PORT_W_MAX = 0.3, 1.0
ESCAPE_TRIES = 4      # orders of the escapes tried at most (each puts the nets left without a way first)
PORT_OVERLAP = 0.05   # mm: a port pad overlaps its copper by this (touching edges are no connection after a turn)     # mm: a port pad's side (the net's band necks to it anyway)
SYNTH = Path(__file__).resolve().parents[4] / "tools" / "research" / "elastic" / "stage_synth.py"


@contextmanager
def portfolio_environment():
    """Scope the experimental import and planner options to one CLI invocation."""
    flags = dict(HASLAM_STAGE_WIDTHS="1", HASLAM_PHYSICAL_PAD_BONDS="1",
                 HASLAM_STAGE_LAUNCH="1", HASLAM_STAGE_ASSEMBLY="1",
                 HASLAM_STAGE_MARGIN="project")
    previous = {k: os.environ.get(k) for k in flags}
    try:
        os.environ.update(flags)
        yield
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def cache_dir():
    return Path(os.environ.get("HASLAM_STAGE_CACHE") or f"/var/tmp/{os.environ.get('USER', 'haslam')}/elastic/stages")


def stage_src():
    """The checkout whose haslam/src holds haslam.stage: HASLAM_STAGE_SRC when set (another version of the stage
    code), else this checkout (haslam.stage is in the repo)."""
    s = os.environ.get("HASLAM_STAGE_SRC")
    p = Path(s).expanduser() if s else Path(__file__).resolve().parents[4]
    s = s or str(p)
    if not (p / "haslam" / "src" / "haslam" / "stage").is_dir():
        raise RuntimeError(f"HASLAM_STAGE_SRC={s}: no haslam/src/haslam/stage there")
    return p


def _key(board, args, src):
    h = hashlib.sha256()
    b = Path(board)
    for f in (b, b.with_suffix(".kicad_pro"), b.with_suffix(".kicad_dru"), b.with_suffix(".haslam_intent.json")):
        if f.exists():
            h.update(f.name.encode())
            h.update(f.read_bytes())
    try:
        head = subprocess.run(["git", "-C", str(src), "rev-parse", "HEAD"], capture_output=True, text=True,
                              timeout=30).stdout.strip()
    except Exception:  # noqa: BLE001 - no git: the files' content only
        head = ""
    h.update(head.encode())
    # Git HEAD misses edits during development and is absent in source
    # archives. Include imported helpers as well as the stage package.
    package = Path(src) / "haslam" / "src" / "haslam"
    for path in sorted(package.rglob("*.py")):
        h.update(path.relative_to(package).as_posix().encode() + b"\0")
        h.update(hashlib.sha256(path.read_bytes()).digest())
    # the synthesis' scripts: stage_synth.py's stage_*.py helpers, and the stage checkout's tools/research/power
    # (p2_stage, search and what they import: stage_synth._power_dir)
    helpers = [("elastic", f) for f in sorted(SYNTH.parent.glob("stage_*.py"))]
    helpers += [("power", f) for f in sorted((Path(src) / "tools" / "research" / "power").glob("*.py"))]
    for folder, helper in helpers:
        h.update(f"{folder}/{helper.name}".encode() + b"\0")
        h.update(hashlib.sha256(helper.read_bytes()).digest())
    # the environment the synthesis reads: planned heat sources and the caller's feed scenarios
    h.update(json.dumps({k: os.environ.get(k) for k in SYNTH_ENV}, sort_keys=True).encode())
    h.update(json.dumps(args, sort_keys=True).encode())
    return h.hexdigest()[:20]


SYNTH_ENV = ("HASLAM_PLANNED_HEAT", "HASLAM_STAGE_FEEDS")


def synth_need(board, x=1.0):
    """The stage synthesis' budget for `board` (seconds of haslam.budget's clock), x times its need: haslam.stage.menu's
    need row (fitted on stage searches that ran to their end, by the board's commutation cells; menu.need_s). That row
    was fitted on the menu's search (16 trials per cell); this synthesis runs --stage-trials (8) per cell plus its
    feedback, so the row is taken as an upper bound until runs of this synthesis are fitted. The synthesis stops
    starting converters past it (stage_synth.py --deadline-s, counted work); HASLAM_STAGE_SYNTH_S overrides it. A
    board whose brief has no commutation cell needs none (0: the synthesis then holds nothing)."""
    if os.environ.get("HASLAM_STAGE_SYNTH_S"):
        return float(os.environ["HASLAM_STAGE_SYNTH_S"])
    from haslam.stage import menu
    size = menu.board_size(str(board))
    return x * float(menu.need_s(str(board), size)) if size.get("cells") else 0.0


def synthesize(board_path, cells=None, trials=8, variants=3, jobs=2, timeout=None, log=print, python=None,
               seed=0, use_physics=True, deadline_s=None, feedback_steps=6, portfolio=True):
    """Module specs of every converter stage haslam.stage synthesizes on the unplaced board, and the run's report
    ({modules: [names], failed: [{cells, error}], seconds, cached, file}). Cached (module docstring)."""
    src = stage_src()
    if deadline_s is None:
        deadline_s = synth_need(board_path)
    if deadline_s <= 0:
        # no commutation cell in the board's brief (synth_need): nothing to synthesize
        log("stages: no converter cell on the board, nothing to synthesize")
        rep = dict(cached=False, seconds=0.0, synth_seconds=0.0, synth_charged_s=0.0, budget_s=0.0, modules=[],
                   failed=[], partial=[], skipped="no commutation cell")
        if portfolio:
            rep["portfolio_trials"] = []
        return [], rep
    if timeout is None:
        # the synthesis stops itself at its counted deadline; the converter in flight then finishes. Its wall limit is
        # the budget contract of a subprocess stage (haslam.budget.stage_wall in work mode: CEILING_FACTOR x the
        # budget, at least STAGE_WALL_FLOOR for its start-up, never past the hard deadline)
        from haslam import budget as clock
        timeout = min(clock.wall_left(), max(clock.STAGE_WALL_FLOOR, clock.CEILING_FACTOR * deadline_s))
    args = dict(cells=sorted(cells) if cells else None, trials=int(trials), variants=int(variants),
                seed=seed, physics=use_physics, deadline_s=deadline_s, feedback_steps=int(feedback_steps))
    if portfolio:
        args["portfolio"] = hashlib.sha256(SYNTH.with_name("stage_portfolio.py").read_bytes()).hexdigest()
    d = cache_dir()
    d.mkdir(parents=True, exist_ok=True)
    out = d / f"{Path(board_path).stem}.{_key(board_path, args, src)}.json"
    t0 = time.time()
    cached = out.exists()
    if not cached:
        cmd = [python or sys.executable, str(SYNTH), str(board_path), str(out), "--trials", str(trials),
               "--variants", str(variants), "--jobs", str(jobs), "--feedback-steps", str(feedback_steps)]
        if not portfolio:
            cmd.append("--legacy-stages")
        if deadline_s is not None:
            cmd += ["--deadline-s", str(deadline_s)]
        if cells:
            cmd += ["--cells", ",".join(cells)]
        env = dict(os.environ, PYTHONPATH=str(src / "haslam" / "src"))
        log(f"stages: synthesizing with {src} ({' '.join(cmd[2:])})")
        with tempfile.TemporaryDirectory(dir=d) as tmp:
            context = Path(tmp) / "poses.json"
            context.write_text(json.dumps(rough_poses(board_path, seed, use_physics)))
            r = subprocess.run([*cmd, "--seed", str(seed), "--placement-context", str(context)],
                               env=env, capture_output=True, text=True, timeout=timeout)
        if r.returncode != 0 or not out.exists():
            raise RuntimeError(f"stage synthesis failed ({r.returncode}): {(r.stderr or r.stdout)[-2000:]}")
    res = json.loads(out.read_text())
    specs = [compact(m) for m in res.get("modules") or []]
    rep = dict(file=str(out), cached=cached, seconds=round(time.time() - t0, 1), synth_seconds=res.get("seconds"),
               synth_charged_s=res.get("charged_s"), budget_s=round(deadline_s, 1),
               modules=[dict(name=m["name"], cells=m["cells"], parts=sorted(m["parts"]), dropped=m.get("dropped_parts"),
                             quotes={c: {k: q.get(k) for k in ("L_nH", "R_mohm", "quote_W", "area_mm2", "scope")}
                                     for c, q in (m.get("quotes") or {}).items()}) for m in specs],
               failed=[dict(cells=f.get("cells"), error=f.get("error")) for f in res.get("failed") or []],
               partial=res.get("partial") or [], load_definition=res.get("load_definition", {}))
    if portfolio:
        rep["portfolio_trials"] = res.get("portfolio_trials") or []
    took = "cached" if cached else f"{rep['seconds']}s"
    log(f"stages: {len(specs)} modules ({', '.join(m['name'] for m in specs) or '-'}), {len(rep['failed'])} failed, "
        f"{took}")
    return specs, rep


def rough_poses(board, seed=0, use_physics=True):
    """One coarse placement with the stage members still independent."""
    from . import io, physics, relax

    design = io.load(board)
    if use_physics:
        physics.attach(design, log=lambda _: None)
    relax.seed(design, seed=seed)
    return {ref: body.part_pose(ref)
            for body in design.bodies for ref in body.part_poses}


def whole_cells(specs, rep):
    """(specs, not held): the stage modules that hold every cell they have members of. A synthesis that drops one of
    the cells sharing a controller (rep['partial']: a buck-boost's boost) still poses the shared parts (the IC, the
    inductor) in the kept cell's module; the dropped cell would then be placed around parts frozen in another cell's
    layout, which with stages off are free. Such a module is not used: every cell of it is placed and routed as with
    stages off (a cell that is not held is never worse than off because of a module)."""
    drop, out = set(), []
    for p in (rep or {}).get("partial") or []:
        drop |= set(p.get("cells") or [])
    # Two poses for one part cannot be handed to board placement. Release both
    # rather than accepting whichever legacy module the input listed first.
    from collections import Counter
    counts = Counter(ref for s in specs for ref in s.get("parts", {}))
    kept = []
    for s in specs:
        overlap = sorted(ref for ref in s.get("parts", {}) if counts[ref] > 1)
        if overlap:
            out.append(dict(name=s.get("name"), cells=sorted(s.get("cells") or []),
                            why="duplicate footprint ownership: " + ", ".join(overlap)))
        elif (s.get("path_screen") or {}).get("state") == "overload":
            out.append(dict(name=s.get("name"), cells=sorted(s.get("cells") or []),
                            why="declared current path overloaded"))
        elif set(s.get("cells") or []) & drop:
            out.append(dict(name=s.get("name"), cells=sorted(s.get("cells") or []),
                            why="shares members with a cell the synthesis dropped: " + ", ".join(sorted(drop))))
        else:
            kept.append(s)
    return kept, out


SW_REACH = 3.0       # mm: a member this close to the switch node's copper is a switch-node part (inductor, rectifier)
COMPACT_MM = 3.0      # mm: a member whose pose lies farther than this from every hot loop's keep area leaves the module
COMPACT_GROW = 2.5    # mm: the module's copper is clipped to the kept members' poses and the keep areas grown by this


def compact(spec, reach=COMPACT_MM, grow=COMPACT_GROW):
    """`spec` with the members far from its hot loops left out (a copy). The synthesis poses every member of the
    cells; a bulk capacitor the knobs could not fit beside the controller lands far away, and the stage's pours
    then flood the hull of everything (solar-small U101: a 15 x 26 mm block, its controller's signal pins buried).
    Here the module keeps the members within `reach` of a keep area (the hull of a hot loop's terminals), its copper
    clipped to those members' poses and the keep areas grown by `grow`, its vias inside that region; the rest are
    ordinary parts for the engine. Ports are kept (attach moves each to the nearest clear spot of its net's copper).
    A spec without keep areas is returned as it is."""
    if spec.get("interface_complete"):
        return spec                         # keep the copper and membership that were verified together
    from shapely.geometry import MultiPoint
    loops = [Polygon(k["outline"]) for k in spec.get("keep") or [] if len(k.get("outline") or []) >= 3]
    if not loops:
        return spec
    hot = unary_union([g if g.is_valid else g.buffer(0) for g in loops])
    # the switch node's copper holds the inductor and the rectifier: a part on it stays whatever its distance
    sw = {n for n, r in (spec.get("roles") or {}).items() if str(r).startswith("sw")}
    swcu = unary_union([Polygon(c["outline"]) for c in spec.get("copper") or [] if c.get("net") in sw
                        and len(c.get("outline") or []) >= 3]) if sw else Polygon()
    keep = {r: p for r, p in (spec.get("parts") or {}).items()
            if Point(p[0], p[1]).distance(hot) <= reach or (not swcu.is_empty and Point(p[0], p[1]).distance(swcu) <= SW_REACH)}
    anchor = (spec.get("anchor") or {}).get("ref")
    if anchor in (spec.get("parts") or {}):
        keep[anchor] = spec["parts"][anchor]
    dropped = sorted(set(spec.get("parts") or {}) - set(keep))
    if not dropped:
        return spec
    region = unary_union([hot, MultiPoint([(p[0], p[1]) for p in keep.values()]).convex_hull]).convex_hull.buffer(grow)
    out = dict(spec, parts=keep, dropped_parts=dropped)
    cu = []
    for c in spec.get("copper") or []:
        g = Polygon(c["outline"], [h for h in c.get("holes") or [] if len(h) >= 3])
        g = (g if g.is_valid else g.buffer(0)).intersection(region)
        for piece in getattr(g, "geoms", [g]):
            if isinstance(piece, Polygon) and piece.area > 1e-3:
                cu.append(dict(c, outline=[list(xy) for xy in piece.exterior.coords[:-1]],
                               holes=[[list(xy) for xy in h.coords[:-1]] for h in piece.interiors]))
    out["copper"] = cu
    out["vias"] = [v for v in spec.get("vias") or [] if region.contains(Point(v["x"], v["y"]))]
    # the lanes of a signal net whose every laned pin is on a part that left: they would float on the module
    if spec.get("lanes") is not None:
        gone = set(dropped)
        lone = set()
        for e in spec.get("escapes") or []:
            pads = e.get("pads") or []
            if pads and all(str(x).rsplit(".", 1)[0] in gone for x in pads):
                lone.add(e.get("net"))
        if lone:
            ln = spec["lanes"]
            out["lanes"] = dict(tracks=[t for t in ln.get("tracks") or [] if t.get("net") not in lone],
                                vias=[v for v in ln.get("vias") or [] if v.get("net") not in lone])
            out["ports"] = [q for q in spec.get("ports") or [] if not (q.get("kind") == "lane" and q.get("net") in lone)]
            out["lanes_dropped"] = sorted(lone)
    return out


def load_specs(path):
    """Module specs from a file: a list, {"modules": [...]} (stage_synth.py's output) or one spec."""
    d = json.loads(Path(path).read_text())
    if isinstance(d, dict):
        return list(d["modules"]) if "modules" in d else [d]
    return list(d)


def variant(spec, k):
    """Spec `spec` with its k-th alternative layout in place of its own (k = 0: the spec itself)."""
    if k <= 0:
        return spec
    alt = (spec.get("alternatives") or [])[k - 1]
    if alt.get("portfolio_record"):
        if (alt["name"] != spec["name"] or alt["cells"] != spec["cells"]
                or set(alt["parts"]) != set(spec["parts"]) or not alt.get("interface_complete")
                or alt.get("verification") != "isolated_refill"):
            raise ValueError("portfolio module contract mismatch")
        return dict(alt, variant=k)
    out = dict(spec)
    out.update(alt)
    out["variant"] = k
    return out


# ---------------------------------------------------------------------------------------------- loading
def _connected(items):
    """Union-find over [(shape, layer set)]: items touch on a shared layer ('*' = every layer)."""
    n = len(items)
    parent = list(range(n))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i in range(n):
        for j in range(i + 1, n):
            li, lj = items[i][1], items[j][1]
            if (ALL in li or ALL in lj or li & lj) and items[i][0].intersects(items[j][0]):
                parent[find(i)] = find(j)
    return find


COPPER_TOL = 0.02     # mm: a stage's filled copper is simplified this much (KiCad's fill has thousands of vertices
                      # per zone; every one becomes collision pieces in relax and walls in the mesh)
OUTLINE_GROW = 0.05   # mm: the body outline is grown, then simplified by the same, so it never shrinks


def attach(body, spec, copper_names, notes, net_refs=None):
    """Ports, keep areas and stage facts of a stage spec on its module body (module docstring)."""
    from shapely.geometry import MultiPolygon
    name = body.name
    _merge_copper(body)
    if body.outline is not None:
        g = body.outline.buffer(OUTLINE_GROW, join_style=2).simplify(OUTLINE_GROW, preserve_topology=True)
        if isinstance(g, MultiPolygon):
            g = g.convex_hull
        if isinstance(g, Polygon) and not g.is_empty:
            body.outline = Polygon(g.exterior)         # no holes: nothing else is placed inside a stage
    body.stage = dict(name=name, cells=list(spec.get("cells") or []), internal_nets=list(spec.get("internal_nets") or []),
                      dropped=list(spec.get("dropped_parts") or []), thermal=spec.get("thermal"),
                      thermal_pad_ids=list(spec.get("thermal_pad_ids") or []), path_screen=spec.get("path_screen"),
                      quotes=spec.get("quotes") or {}, ports=[], variant=spec.get("variant", 0),
                      alternatives=len(spec.get("alternatives") or []))
    body.keep_areas = []
    for k in spec.get("keep") or []:
        g = Polygon(k["outline"])
        g = g if g.is_valid else g.buffer(0)
        lays = tuple(L for L in k.get("layers") or () if L in copper_names)
        if not g.is_empty and lays:
            body.keep_areas.append((lays, g, tuple(k.get("nets") or ())))
    closed = set(getattr(body, "port_closed", None) or ())
    n_lanes = _add_lanes(body, spec, copper_names, notes)
    vias = getattr(body, "module_vias", None) or []
    no_edge = []          # external stage nets the synthesis left no exposed edge: the escape below is their way out
    for p in spec.get("ports") or []:
        net, role = p.get("net"), p.get("role") or "port"
        if not net:
            continue
        kind = p.get("kind")
        w = float(p.get("width") or 0.0) or 0.5
        w = min(PORT_W_MAX, max(PORT_W_MIN, w))
        x, y = float(p["x"]), float(p["y"])
        mine = [v for v in vias if v.net == net]
        if kind == "lane":
            # the outer end of a lane the synthesis reserved and the module draws (_add_lanes): the lane's round end
            layer = p.get("layer") or copper_names[0]
            if layer not in copper_names:
                notes.append(f"stage {name}: lane port of {net} on {layer}: not a layer of this board; skipped")
                continue
            shape, lays, role = Point(x, y).buffer(max(float(p.get("w_mm") or 0.0), LANE_PORT_MIN) / 2, quad_segs=8), \
                (layer,), "lane"
        elif kind == "edge" and not p.get("exposed", True) and not (role == "gnd" and mine):
            no_edge.append(net)
            continue
        elif role == "gnd" and mine:
            v = min(mine, key=lambda v: (v.x - x) ** 2 + (v.y - y) ** 2)
            shape, lays = Point(v.x, v.y).buffer(v.size / 2, quad_segs=8), (ALL,)
        else:
            layer = p.get("layer") or copper_names[0]
            shape = _port_square(body, net, layer, x, y, (p.get("dir") or (0.0, 0.0))[:2], w)
            if shape is None:
                notes.append(f"stage {name}: port {role} of {net}: no clear side of its copper; skipped")
                no_edge.append(net)
                continue
            lays = (layer,)
        pad = PadShape(name, f"port:{role}:{net}" if role == "lane" else f"port:{role}", net, shape, lays, port=role)
        body.pads.append(pad)
        if body.outline is not None and not body.outline.contains(shape):
            g = unary_union([body.outline, shape.buffer(0.05, join_style=2)])
            body.outline = Polygon(g.exterior) if isinstance(g, Polygon) else Polygon(g.convex_hull.exterior)
        pi = len(body.pads) - 1
        # the real pads of the net that the module's copper joins to this port: reached through it only
        items = [(pad.shape, set(pad.layers))]
        idx = [pi]
        for k, q in enumerate(body.pads[:-1]):
            if q.net == net and not q.port:
                items.append((q.shape, set(q.layers)))
                idx.append(k)
        n_pads = len(items)
        items += [(c.shape, set(c.layers)) for c in body.copper if c.net == net]
        find = _connected(items)
        joined = [idx[i] for i in range(1, n_pads) if find(i) == find(0)]
        closed |= set(joined)
        body.stage["ports"].append(dict(net=net, role=role, pad=pi, joined=len(joined), left=n_pads - 1 - len(joined),
                                        current_A=p.get("current_A"), design_current_A=p.get("design_current_A"), w_mm=p.get("w_mm")))
    body.port_closed = closed
    body.stage["lanes"] = n_lanes
    body.stage["no_edge"] = no_edge
    if no_edge:
        notes.append(f"stage {name}: no exposed edge for {', '.join(no_edge)}: escape fallback")
    # the rest of the interface: every pin the board must reach leaves the module by copper of its own
    # (haslam.elastic.escape)
    if net_refs is not None:
        from . import escape
        refs = set(body.refs)
        external = {n for n, rs in net_refs.items() if set(rs) - refs}
        # escapes drawn earlier are walls for later ones: when some pin finds no way, start again with its net first
        # (ESCAPE_TRIES orders; the one with the fewest pins left is kept)
        snap = (list(body.copper), list(body.pads), body.outline, list(getattr(body, "module_tracks", [])),
                set(body.port_closed), list(body.stage["ports"]))
        net_of = {f"{p.ref}.{p.number}": p.net for p in body.pads}
        first, best, attempts = [], None, []
        for _try in range(0 if spec.get("interface_complete") else ESCAPE_TRIES):
            (body.copper[:], body.pads[:], body.outline, body.module_tracks, body.port_closed,
             body.stage["ports"]) = (list(snap[0]), list(snap[1]), snap[2], list(snap[3]), set(snap[4]), list(snap[5]))
            er = escape.escapes(body, spec, copper_names[0], notes, external, hint=spec.get("escape_hint"),
                                first=first)
            if er["failed"]:      # again, for the pins left, with the pins' walls a raster cell thinner
                e2 = escape.escapes(body, spec, copper_names[0], notes, external, hint=spec.get("escape_hint"),
                                    tight=True, first=first)
                er = dict(escaped=er["escaped"] + e2["escaped"], failed=e2["failed"], tight=e2["escaped"],
                          joined=(er.get("joined") or []) + (e2.get("joined") or []),
                          cut_mm2=round(er["cut_mm2"] + e2["cut_mm2"], 3))
            state = (list(body.copper), list(body.pads), body.outline, list(body.module_tracks), set(body.port_closed),
                     list(body.stage["ports"]))
            attempts.append(dict(priority=first, failed=er["failed"], cut_mm2=er["cut_mm2"]))
            if best is None or len(er["failed"]) < len(best[0]["failed"]):
                best = (er, state, _try)
            if not er["failed"]:
                break
            first = list(dict.fromkeys([net_of.get(x) for x in er["failed"] if net_of.get(x)] + first))
        if best is None:
            er, state, selected = dict(escaped=[], failed=[]), snap, None
            _try = -1
        else:
            er, state, selected = best
        (body.copper[:], body.pads[:], body.outline, body.module_tracks, body.port_closed, body.stage["ports"]) = (
            state[0], state[1], state[2], state[3], state[4], state[5])
        er["tries"] = _try + 1
        body.stage["escape"] = er
        # what the engine's own escape had to do (nothing, when the synthesis' lanes and edge ports cover every pin)
        net_of = {f"{p.ref}.{p.number}": p.net for p in body.pads}
        body.stage["fallback"] = dict(no_edge=no_edge, escaped=list(er["escaped"]), joined=list(er.get("joined") or ()),
                                      failed=list(er["failed"]),
                                      selected_attempt=selected, attempts=attempts,
                                      nets=sorted({net_of.get(x) for x in er["escaped"] + er["failed"]} - {None}))
        if er["escaped"] and spec.get("lanes") is not None:
            notes.append(f"stage {name}: escape fallback for {len(er['escaped'])} pins ({', '.join(er['escaped'][:6])})")
        if er["failed"]:
            notes.append(f"stage {name}: no escape for {len(er['failed'])} pins ({', '.join(er['failed'][:6])})")
        # Recompute connectivity on the final copper. A later escape can split an earlier pad-to-port route.
        missing, connected = [], set()
        for net in sorted(external & {p.net for p in body.pads if not p.port}):
            for pads, _, has_port in escape._groups(body, net, None):
                if has_port:
                    connected.update(pads)
                else:
                    missing.extend(f"{body.pads[k].ref}.{body.pads[k].number}" for k in pads)
        required = {i for i, p in enumerate(body.pads) if not p.port and p.net in external}
        body.port_closed.difference_update(required)
        body.port_closed.update(connected)
        body.stage["interface"] = dict(required=len(required), missing=sorted(missing))
    return body


LANE_PORT_MIN = 0.1  # mm: a lane port's least diameter


def _add_lanes(body, spec, copper_names, notes):
    """The synthesis' escape lanes (spec["lanes"]: tracks and vias in the module frame, drawn as they are) as module
    copper: tracks as Copper(track=True) and body.module_tracks (written as tracks), vias as through copper and
    body.module_vias. The outline grows over them. Returns the number of tracks added."""
    from shapely.geometry import LineString
    from .model import Copper, ViaSite
    lanes = spec.get("lanes") or {}
    tracks = body.__dict__.setdefault("module_tracks", [])
    if getattr(body, "module_vias", None) is None:
        body.module_vias = []
    shapes, n = [], 0
    for t in lanes.get("tracks") or []:
        lay = t.get("layer")
        if lay not in copper_names:
            notes.append(f"stage {body.name}: lane of {t.get('net')} on {lay}: not a layer of this board; skipped")
            continue
        a, b, w = tuple(t["a"]), tuple(t["b"]), float(t["width"])
        g = LineString([a, b]).buffer(w / 2, quad_segs=4) if a != b else Point(a).buffer(w / 2, quad_segs=4)
        body.copper.append(Copper(t["net"], g, (lay,), track=True))
        tracks.append((t["net"], lay, w, a, b))
        shapes.append(g)
        n += 1
    for v in lanes.get("vias") or []:
        g = Point(v["x"], v["y"]).buffer(float(v["size"]) / 2, quad_segs=16)
        body.copper.append(Copper(v["net"], g, (ALL,)))
        body.module_vias.append(ViaSite(v["net"], float(v["x"]), float(v["y"]), float(v["size"]), float(v["drill"])))
        shapes.append(g)
    if shapes and body.outline is not None:
        g = unary_union([body.outline] + shapes)
        body.outline = Polygon(g.exterior) if isinstance(g, Polygon) else Polygon(g.convex_hull.exterior)
    return n


CLEAR = 0.2          # mm: clearance a band or a port needs from the module's other copper (no rules at attach time)
DIRS = 16


def _merge_copper(body):
    """Stage copper as one polygon per connected piece of each (net, layers, priority), simplified (COPPER_TOL):
    KiCad's fill comes as many overlapping pieces and thousands of vertices, and overlapping zones of one net at
    one priority are a zones_intersect error. The stage nets' tracks of the spec (kind "track", no priority: the
    synthesis' jumpers, written as zones at the module's base priority) join their net's group: written apart, each
    overlaps its neighbour segment and the net's fill at one priority (zones_intersect on solar-small, a PV_IN jumper
    on B.Cu)."""
    from .model import Copper
    keep, groups = [], {}
    for c in body.copper:
        if ALL in c.layers or c.track:
            keep.append(c)
        else:
            groups.setdefault((c.net, tuple(c.layers)), []).append(c)
    for (net, lays), cs in groups.items():
        # simplified first, then united: the pieces of a union are disjoint, pieces simplified after it can overlap
        # (zones_intersect on obd-solar)
        u = unary_union([c.shape.simplify(COPPER_TOL, preserve_topology=True).buffer(0) for c in cs])
        prio = max(c.priority or 0 for c in cs)
        for g in getattr(u, "geoms", [u]):
            if isinstance(g, Polygon) and not g.is_empty and g.area > 1e-4:
                keep.append(Copper(net, g if g.is_valid else g.buffer(0), lays, priority=prio))
    body.copper[:] = keep


def _port_square(body, net, layer, x, y, hint, w, step=0.1):
    """A w x w port pad touching the net's copper from outside, clear of the module's other-net copper and pads by
    CLEAR (a pad buried in its own copper has no free side for a band to leave from): the clear spot along the
    copper's outline nearest (x, y), facing `hint` where it can. None when the outline has no clear spot."""
    import shapely
    own = unary_union([c.shape for c in body.copper if c.net == net and layer in c.layers])
    if own.is_empty:
        return None
    foe = unary_union([c.shape for c in body.copper if c.net != net and (layer in c.layers or ALL in c.layers)]
                      + [q.shape for q in body.pads if q.net != net and (layer in q.layers or ALL in q.layers)])
    if not foe.is_empty:
        shapely.prepare(foe)
    shapely.prepare(own)
    hx, hy = hint if hint and math.hypot(*hint) > 1e-9 else (0.0, 0.0)
    best = None
    for g in getattr(own, "geoms", [own]):
        ring = g.exterior
        n = max(8, int(ring.length / step))
        for k in range(n):
            q = ring.interpolate(k / n, normalized=True)
            if not foe.is_empty and q.distance(foe) < CLEAR:
                continue
            far = math.hypot(q.x - x, q.y - y)
            if best is not None and far >= best[0] + 1.0:
                continue
            for j in range(DIRS):
                a = 2 * math.pi * j / DIRS
                dx, dy = math.cos(a), math.sin(a)
                cx, cy = q.x + dx * (w / 2 - PORT_OVERLAP), q.y + dy * (w / 2 - PORT_OVERLAP)
                sq = box(cx - w / 2, cy - w / 2, cx + w / 2, cy + w / 2)
                if not sq.intersects(own) or (not foe.is_empty and sq.distance(foe) < CLEAR):
                    continue
                inside = sq.intersection(own).area / (w * w)
                if inside > 0.75:
                    continue                     # buried: no free side
                score = far + inside - 0.5 * (dx * hx + dy * hy)
                if best is None or score < best[0]:
                    best = (score, sq)
    return best[1] if best else None


def stage_bodies(design):
    """Indices of the stage module bodies."""
    return [i for i, b in enumerate(design.bodies) if getattr(b, "stage", None) is not None]


def keep_board(design):
    """[(layer, board polygon, nets)] of every stage's keep areas at the current poses (a flipped body's layers too)."""
    out = []
    for b in design.bodies:
        for lays, g, nets in getattr(b, "keep_areas", None) or ():
            pg = b.place(g)
            for L in lays:
                out.append((design.flip_layer(L) if b.side == "B" else L, pg, nets))
    return out


def thermal_requests(design):
    """Alternatives in current board coordinates. Never append them as fixed stage copper."""
    from haslam.stage.thermal import placed
    for i in stage_bodies(design):
        body = design.bodies[i]
        t = body.stage.get("thermal") or {}
        if t.get("frame")!="anchor" or t.get("state")!="estimated":
            continue
        for rank,req in enumerate(t.get("requests",())):
            yield dict(placed(req,body.place,design.flip_layer if body.side=="B" else None),
                       stage=body.name,rank=rank)


VIA_SAME_MM = 1e-3     # mm: a delivered via this close to a source via of the same net and drill is that via


def _added_vias(vias, baseline):
    """The vias of `vias` not present in `baseline` (same net, same drill, centre within VIA_SAME_MM)."""
    old = [(v.net, v.drill, v.x, v.y) for v in baseline]
    return [v for v in vias if not any(n == v.net and abs(d - v.drill) < 1e-6 and math.dist((x, y), (v.x, v.y)) <= VIA_SAME_MM
                                       for n, d, x, y in old)]


def stage_via_violations(board, source, refs, policy):
    """assembly.check_board on the stage bodies' pads only (`refs`), judging only the vias the stage flow added: a via
    the input board already had (main's own in-pad thermal vias, a designer's) is never judged. Uses check_board's
    `baseline` when haslam.stage.assembly has it, else filters the vias here by the same rule."""
    import inspect
    from types import SimpleNamespace
    from haslam.stage import assembly
    view = SimpleNamespace(footprints=[f for f in board.footprints if f.ref in refs], vias=list(board.vias),
                           path=getattr(board, "path", None))
    if "baseline" in inspect.signature(assembly.check_board).parameters:
        return assembly.check_board(view, policy, baseline=source)
    view.vias = _added_vias(view.vias, source.vias)
    return assembly.check_board(view, policy)


def final_audit(design, path):
    """Check the delivered copper after all writers. Never infer connectivity from the placement model. Its DRC and
    refill are charged to the run's clock (io.judge, fills_of) under the span elastic.stage_audit."""
    from haslam import budget as clock
    with clock.span("elastic.stage_audit"):
        return _final_audit(design, path)


def _final_audit(design, path):
    from collections import Counter
    from haslam.board.kicad_file import load
    from haslam.route.critical_recheck import RoutedBoard, fills_of
    from haslam.stage import assembly, escape, options
    from . import io

    judged = io.judge(path, design=design)
    board = load(str(path))
    source = load(str(design.source))
    fills = fills_of(str(path))
    routed = RoutedBoard(board, fills, brief={})
    held = {r for i in stage_bodies(design) for r in design.bodies[i].refs}
    violations = stage_via_violations(board, source, held, assembly.permissions(source, design.source))
    rows = []
    for i in stage_bodies(design):
        body = design.bodies[i]
        refs = set(body.refs)
        def pads(b):
            return Counter((f.uuid, p.uuid, p.number, p.net) for f in b.footprints if f.ref in refs for p in f.pads)
        required = {p.net for f in source.footprints if f.ref not in refs for p in f.pads if p.net}
        required &= {k[-1] for k in pads(source)}
        missing, unknown, narrow = set(required), set(), set()
        for port in body.stage["ports"]:
            net = port["net"]
            if net not in required:
                continue
            pad = body.pads[port["pad"]]
            layers = set(design.pad_layers(body, pad))
            xy = design.pad_point(i, port["pad"])
            g = routed.graph(net)
            terminals = {k for nodes in g.pad_node.values() for k in nodes}
            endpoints = {j for j, (_, ls, x, y, _) in enumerate(g.nodes)
                         if layers.intersection(ls) and math.dist(xy, (x, y)) <= 0.0002}
            if terminals and any(endpoints & c and terminals <= c for c in g.components()):
                missing.discard(net)
            current = port.get("current_A")
            if current is None:
                unknown.add(net)
            current = max(current or 0., port.get("design_current_A") or 0.)
            if port["role"] == "lane":
                # A route ending at the right location on the wrong layer is not the declared port.
                if not any(t.net == net and t.layer in layers
                           and t.width + 0.0002 >= max(port.get("w_mm") or 0,
                                                       escape._current_width(board, current, t.layer))
                           and min(math.dist(xy, t.start), math.dist(xy, t.end)) <= 0.0002
                           for t in board.tracks):
                    narrow.add(net)
        rows.append(dict(stage=body.name, required=len(required), missing=sorted(missing),
                         changed_pads=pads(source) != pads(board), unknown_current=sorted(unknown),
                         missing_or_narrow_tracks=sorted(narrow)))
    opens = judged["unconnected_count"]
    failed = (opens or judged["errors"] or judged.get("invalid") or violations
              or any(r["missing"] or r["changed_pads"] or r["missing_or_narrow_tracks"] for r in rows))
    from haslam.stage import demand, thermal
    screen = dict(state="skipped_incomplete",verified=False)
    if not failed:
        try:
            facts,_ = demand.define(source,options.operating_facts(design.source))
            plan = thermal.package_plan(source,facts)
            screen = thermal.evaluate(board,fills,plan,requests=False)
        except (ValueError,ArithmeticError,RuntimeError,KeyError,OSError) as exc:
            screen = dict(state="unresolved",verified=False,reason=f"{type(exc).__name__}: {exc}")
    return dict(status="incomplete" if failed else "connected_after_refill", stages=rows, thermal=screen,
                unconnected=opens, errors=judged["counts"], invalid=judged.get("invalid", []),
                warnings_by_type=judged.get("warnings_by_type"),
                unauthorized_vias=len(violations), capacity_verified=False)


def report(design):
    """What the stages are on this design (for the run report)."""
    out = []
    for i in stage_bodies(design):
        b = design.bodies[i]
        s = b.stage
        out.append(dict(name=b.name, cells=s["cells"], parts=list(b.refs), pose=[round(b.x, 3), round(b.y, 3),
                                                                                  round(b.theta, 2), b.side],
                        ports=s["ports"], variant=s["variant"], lanes=s.get("lanes"), fallback=s.get("fallback"),
                        dropped=s.get("dropped"), interface=s.get("interface"), thermal=s.get("thermal"),
                        path_screen=s.get("path_screen"),
                        quotes={c: {k: q.get(k) for k in ("L_nH", "R_mohm", "quote_W")} for c, q in s["quotes"].items()}))
    return out


# ---------------------------------------------------------------------------------------------- choice at seed time
def _hints(design):
    """{stage name: {net: (dx, dy)}}: for each net of a stage's ports, the direction (module frame) from the module's
    centre to the mean of the net's pins outside it, at the current poses."""
    out = {}
    for bi in stage_bodies(design):
        b = design.bodies[bi]
        c = b.outline.centroid if b.outline is not None else Point(0, 0)
        (cx, cy), = b.to_board([(c.x, c.y)])
        t = math.radians(b.theta)
        h = {}
        for net in {p.net for p in b.pads if p.net}:
            spec = design.nets.get(net)
            if spec is None:
                continue
            pts = [design.pad_point(bj, pj) for bj, pj in spec.pins if bj != bi]
            if not pts:
                continue
            mx, my = sum(p[0] for p in pts) / len(pts) - cx, sum(p[1] for p in pts) / len(pts) - cy
            # board direction -> body frame: the inverse of Body.to_board's rotation (and mirror)
            lx = math.cos(t) * mx - math.sin(t) * my
            ly = math.sin(t) * mx + math.cos(t) * my
            if b.side == "B":
                ly = -ly
            n = math.hypot(lx, ly)
            if n > 1e-9:
                h[net] = (lx / n, ly / n)
        out[b.name] = h
    return out


def _placement_scores(design, plan):
    from . import loop

    summary = loop._summarise(design, plan)
    violations = loop.illegal(design)
    physics = getattr(design, "physics", None)
    terms = physics.T.breakdown(physics.poses(design)) if physics is not None else []
    thermal = [r for r in terms if r["kind"] == "thermal"]
    active = set(stage_bodies(design))
    by_stage = {design.bodies[i].name: 0 for i in sorted(active)}
    for _, a, b, _ in violations:
        for i in {a, b} & active:
            by_stage[design.bodies[i].name] += 1
    refs = {ref for i in active for ref in design.bodies[i].refs}
    stage_thermal = [r for r in thermal if refs.intersection(r["members"])]
    return dict(violations=len(violations), penetration_mm=sum(v[3] for v in violations),
                stage_violations=sum(a in active or b in active for _, a, b, _ in violations),
                violations_by_stage=by_stage,
                unrouted=summary["unrouted"], overflow_mm=summary["overflow"],
                crossings=summary["crossings"], length=summary["length"],
                routing_mm=summary["overflow"] + loop._pitch(design) * summary["crossings"] + summary["length"] * 0.01,
                physics=sum(r["cost"] for r in terms if r["kind"] != "thermal"),
                thermal=max((r["util"] for r in thermal), default=0.0),
                stage_thermal=max((r["util"] for r in stage_thermal), default=0.0),
                thermal_targets=len(thermal))


def _board_trial(board, specs, seed, ground, use_physics):
    from . import grounds, io, loop, physics, relax
    from . import plan as planner

    design = io.load(board, modules=specs)
    if use_physics:
        physics.attach(design, log=lambda _: None)
    if ground is not None:
        grounds.apply(design, ground, log=lambda _: None)
    relax.seed(design, seed=seed)
    # the run's own seed relax (loop.run), so the score is that of the poses the run will start from
    relax.relax(design, seed=seed, final=True)
    plan = planner.plan(design, rounds=4, seed=seed)
    score = _placement_scores(design, plan)
    poses = loop.poses(design)
    # Feed this candidate's congested portals back into a bounded placement step.
    if score["overflow_mm"] > 0 or score["unrouted"]:
        relax.relax(design, plan, pushes=loop._crossing_pushes(design, plan),
                    iters=16, seed=seed, trust=0.5, _tries=False)
        retry = _placement_scores(design, planner.plan(design, rounds=4, seed=seed))
        if _pick_key(retry, score) < _pick_key(score, score):
            score = retry
        else:
            loop.restore(design, poses)
    return design, score


def _pick_key(scores, reference):
    """Feasibility first, followed by balanced, dimensionless estimates."""
    soft = sum(scores[k] / (scores[k] + max(floor, reference.get(k, 0)))
               for k, floor in (("routing_mm", 1.0), ("physics", 1.0), ("loss_W", 0.001))
               if k in scores)
    # Thermal utilisation already uses a physical budget. Keep exceedance
    # visible even when every other candidate also runs hot.
    soft += max(scores["thermal"] - 1, 0) + scores.get("stage_thermal", scores["thermal"])
    return scores.get("stage_violations", scores["violations"]), scores["violations"], scores["unrouted"], soft


def pick(board, specs, seed=0, log=print, *, ground=None, use_physics=True, initial_poses=None):
    """Try interface-complete variants in the board before committing their rigid geometry."""
    specs = [dict(s) for s in specs]
    report, released = [], set()
    selected = None
    incumbent = None
    stage_ix = [i for i, s in enumerate(specs) if s.get("ext") == EXT or s.get("ports")]
    for i in stage_ix:
        spec = specs[i]
        n_alt = len(spec.get("alternatives") or ())
        if not n_alt and not spec.get("interface_complete"):
            continue
        candidates, rejected = [], {}
        for k in range(n_alt + 1):
            cur = list(specs)
            cur[i] = variant(spec, k)
            try:
                # The preceding winner already probed the entire set with this stage at
                # variant zero. Release invalidates the snapshot, as does changing any layout.
                if k == 0 and incumbent is not None:
                    design, score = incumbent
                    score = dict(score)
                    score.pop("loss_W", None)
                else:
                    design, score = _board_trial(board, [s for j, s in enumerate(cur) if j not in released],
                                                 seed, ground, use_physics)
                body = next((b for b in design.bodies if b.name == spec["name"]), None)
                if body is None or ((body.stage or {}).get("interface") or {}).get("missing"):
                    raise ValueError("module interface rejected by board import")
            except Exception as e:  # a failed probe can't veto the other candidates
                rejected[k] = f"{type(e).__name__}: {e}"
                continue
            quotes = cur[i].get("quotes") or {}
            if use_physics and quotes and all(q.get("quote_W") is not None for q in quotes.values()):
                score["loss_W"] = sum(q["quote_W"] for q in quotes.values())
            candidates.append((k, design, score))
        feasible = [r for r in candidates if not r[2]["violations_by_stage"][spec["name"]]]
        if spec.get("interface_complete") and not feasible:
            released.add(i)
            incumbent = None
            selected = None  # the previous trial still contains the released rigid geometry
            report.append(dict(stage=spec["name"], chosen=None, rejected=rejected,
                               reason="no placement cleared the stage footprint and copper constraints",
                               scores=[(k, s) for k, _, s in candidates]))
            log(f"stages: {spec['name']} released after board placement probes")
            continue
        if not candidates:
            report.append(dict(stage=spec["name"], chosen=None, rejected=rejected))
            continue
        reference = candidates[0][2]
        index, trial, score = min(feasible or candidates, key=lambda r: _pick_key(r[2], reference))
        incumbent = trial, score
        selected = trial if not score["stage_violations"] else None
        specs[i] = variant(spec, index)
        report.append(dict(stage=spec["name"], chosen=index, rejected=rejected,
                           scores=[(k, s) for k, _, s in candidates]))
        log(f"stages: {spec['name']} chose layout {index} of {n_alt + 1} after board placement and routing probes")

    stage_ix = [i for i in stage_ix if i not in released]
    # A sequence of locally feasible winners can still lose to an elastic placement.
    # Probe the coupled release only when an open or a thermal overrun justifies a full solve.
    if stage_ix and incumbent is not None and all(specs[i].get("interface_complete") for i in stage_ix):
        _, held = incumbent
        if held["unrouted"] or (held.get("thermal_targets") and held["thermal"] > 1):
            plain = [s for j, s in enumerate(specs) if j not in released and j not in stage_ix]
            decision = dict(stages=[specs[i]["name"] for i in stage_ix], released=False)
            try:
                _, free = _board_trial(board, plain, seed, ground, use_physics)
                decision["scores"] = free
                # Keep the module on ties. A thermal surrogate alone cannot outweigh lost connectivity.
                cleared = not free["violations"] and free["unrouted"] < held["unrouted"]
                cooler = (not free["violations"] and free["unrouted"] == held["unrouted"] == 0
                          and free["thermal_targets"] == held["thermal_targets"] and free["thermal_targets"]
                          and held["thermal"] > 1 and free["thermal"] < held["thermal"]
                          and free["overflow_mm"] <= held["overflow_mm"] and free["physics"] <= held["physics"])
                if cleared or cooler:
                    decision["released"] = True
                    decision["reason"] = "fewer unrouted connections" if cleared else "lower thermal overload"
                    released.update(stage_ix)
                    stage_ix = []
                    selected = None
            except Exception as exc:
                decision["error"] = f"{type(exc).__name__}: {exc}"
            report[-1]["joint_release"] = decision
    if any(not specs[i].get("interface_complete") for i in stage_ix):
        from . import io, relax

        # Legacy modules can still aim fallback traces. Their copper is rebuilt
        # at load time, so do not reuse a placement measured before that change.
        try:
            trial = io.load(board, modules=[s for j, s in enumerate(specs) if j not in released])
            relax.seed(trial, seed=seed)
            hints = _hints(trial)
            for i in stage_ix:
                if not specs[i].get("interface_complete") and (hint := hints.get(specs[i].get("name"))):
                    specs[i] = dict(specs[i], escape_hint=hint)
        except Exception as e:  # noqa: BLE001 - no hints: escapes aim away from the loops only
            report.append(dict(hints_error=f"{type(e).__name__}: {e}"[:300]))
            log(f"stages: escape hints failed, escapes aim away from the loops only: {type(e).__name__}: {e}")
    elif initial_poses is not None and selected is not None:
        initial_poses.update({tuple(b.refs): (b.x, b.y, b.theta, b.side) for b in selected.bodies})
    return [s for j, s in enumerate(specs) if j not in released], report
