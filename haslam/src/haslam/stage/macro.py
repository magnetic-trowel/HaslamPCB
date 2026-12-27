# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Stage macro (PST4, docs/topics/architecture/power-stage-synthesis.md): a synthesized stage as a held layout module.

    export(board_path, cell) -> dict in the "haslam.module/1" schema (branch module/power-stage, haslam.module)

The module is drawn in the anchor footprint's library frame (the anchor: controller IC, else the high-side switch), so
the placer can move and turn the whole stage as one body (its internal physics does not change under a rigid move):

- anchor.pins: {pad number: role}, roles from the stage nets ("vin", "sw", "gnd", "vout") or "n<pad>" for others;
- slots: one per moved member (haslam.stage.poses.movable), its pads as role points;
- copper: the stage's own zones (haslam.stage.copper.STAGE_ZONE_PREFIX), outlines in the anchor frame, each with its
  zone name (prefix, cell id, net role) and fill priority: the hot-loop copper a placed stage holds;
- soft: the stage's soft heat-spreading zones (name suffix haslam.stage.resources.SOFT_ZONE_SUFFIX), kept apart: they
  are not held, but written at the end as the board's lowest-priority pour (haslam.stage.integrate);
- vias: the stage nets' vias inside the stage region;
- tracks: the stage nets' tracks wholly inside the stage region (the synthesis' jumpers and links);
- ports (PST9): where stage-net copper of this board crosses the stage region's edge, with its net role, layer and width
  (kind "track"); with `synth` (the synthesis record), also every way into the module explicitly (module_ports):
  kind "edge": per external stage net (vin, vout, gnd with pads outside the stage) the segments of the module's outer
  boundary its copper forms (a band of the net lands anywhere on them), and kind "lane": per signal net with pads
  outside the stage the outer end of its escape lane (haslam.stage.escape.channels), each with its layer, net and
  current (A; `currents` {role: A} for the stage nets, the lane's own for signals);
- lanes (with `synth`): the escape lanes as tracks and vias of their nets (net names, not roles: a signal net is not a
  stage role), pin to port, at the width the synthesis reserved (haslam.stage.escape.lane_width); the stage's copper
  keeps the net's clearance from them, so drawing them is always legal against the module's own copper;
- applies: copper layer count and the stackup the stage was judged with.

Several exports of one cell (Pareto members of haslam.stage search) are the macro's alternative layouts for the placer
(haslam.place.clusters macros take layouts x 4 rotations as CP-SAT variants).
"""
from __future__ import annotations

from haslam.board import transform

SCHEMA = "haslam.module/1"


def _roles(info):
    return {info["vin"]: "vin", info["sw"]: "sw", info["gnd"]: "gnd", info["vout"]: "vout"}


def _local(anchor, x, y):
    return transform.to_local(x, y, anchor.x, anchor.y, anchor.rot, anchor.side)


def export(board_path, cell, margin=1.0, bootstrap=False, synth=None, currents=None, driven=False, outside=None):
    """The module of `cell`'s stage on `board_path` (module docstring). `outside`: {net: pads off the stage} for the
    ports (module_ports; a stage-alone board has none of its own: pass the whole board's)."""
    from shapely.geometry import LineString, Point
    from haslam.board.kicad_file import load
    from haslam.stage.copper import STAGE_ZONE_PREFIX, region_of, stage_info
    from haslam.stage.poses import movable
    from haslam.stage.resources import SOFT_ZONE_SUFFIX
    b = load(board_path)
    info = stage_info(b, cell)
    by = {fp.uuid: fp for fp in b.footprints}
    anchor = by.get(cell.get("controller") or (cell.get("switches") or {}).get("high"))
    if anchor is None:
        raise ValueError(f"{cell.get('id')}: no anchor part")
    roles = _roles(info)

    pin_role = {}                       # a net no stage role names, by the anchor pin that carries it ("n<pad>")
    for p in anchor.pads:
        if p.net and p.net not in roles:
            pin_role.setdefault(p.net, f"n{p.number}")

    def role(net, pad=None):
        return roles.get(net) or (f"n{pad}" if pad is not None else (pin_role.get(net) or net or ""))
    members = movable(b, cell, info, bootstrap=bootstrap, driven=driven)   # bootstrap: the bootstrap capacitor too

    m = dict(schema=SCHEMA, source=dict(board=str(board_path), cell=cell.get("id"), anchor=anchor.ref),
             anchor=dict(ref=anchor.ref, lib_id=anchor.lib_id,
                         pins={p.number: role(p.net, p.number) for p in anchor.pads if p.net}),
             slots=[], copper=[], vias=[], ports=[],
             applies=dict(copper_layers=len(b.stackup.copper) if b.stackup else 2,
                          stackup=b.stackup.to_dict() if b.stackup else None))
    for fp in members:
        lx, ly = _local(anchor, fp.x, fp.y)
        rel = (fp.rot - anchor.rot) % 360.0 if fp.side == anchor.side else None
        m["slots"].append(dict(ref=fp.ref, lib_id=fp.lib_id, pose=dict(x=lx, y=ly, rot=rel, side_flip=fp.side != anchor.side),
                               pads=[
            dict(number=p.number, net=role(p.net), x=_local(anchor, p.x, p.y)[0], y=_local(anchor, p.x, p.y)[1])
            for p in fp.pads if p.net]))
    m["nets"] = {}
    for fp in [anchor] + list(members):
        for p in fp.pads:
            if p.net:
                m["nets"].setdefault(role(p.net, p.number) if fp is anchor else role(p.net), p.net)
    m["soft"] = []
    for z in b.zones:
        if (z.name or "").startswith(STAGE_ZONE_PREFIX) and z.outline is not None:
            soft = z.name.endswith(SOFT_ZONE_SUFFIX)
            # the fill settings it was judged with (KiCad's fill reads them: a default 0.5 mm clearance or 0.25 mm
            # minimum width drops most of a small stage's pour on the board it is held on)
            item = dict(layer=z.layers[0], net=role(z.net), priority=z.priority, min_thickness=z.min_thickness,
                        clearance=z.clearance, connect=z.connect,
                        name=z.name if soft else f"{STAGE_ZONE_PREFIX}{cell.get('id')}:{role(z.net)}",
                        outline=[list(_local(anchor, x, y)) for x, y in z.outline.exterior.coords],
                        holes=[[list(_local(anchor, x, y)) for x, y in h.coords] for h in z.outline.interiors])
            m["soft" if soft else "copper"].append(item)
    R = region_of(b, info, margin)
    nets = set(info["nets"])
    for v in b.vias:
        if v.net in nets and R.contains(Point(v.x, v.y)):
            x, y = _local(anchor, v.x, v.y)
            m["vias"].append(dict(x=x, y=y, net=role(v.net), size=v.size, drill=v.drill))
    # the stage nets' tracks wholly inside the region: the synthesis' own links (a jumper under a piece its layer cuts
    # off, a route across a pour-only rule area); held with the copper, or the piece they join is open on the board
    m["tracks"] = []
    for t in b.tracks:
        if t.net in nets and R.contains(LineString([t.start, t.end])):
            m["tracks"].append(dict(net=role(t.net), layer=t.layer, width=t.width,
                                    a=list(_local(anchor, *t.start)), b=list(_local(anchor, *t.end))))
    edge = R.exterior
    for t in b.tracks:
        if t.net in nets:
            g = LineString([t.start, t.end])
            hit = g.intersection(edge)
            for q in [hit] if hit.geom_type == "Point" else list(getattr(hit, "geoms", [])):
                if hasattr(q, "x"):
                    x, y = _local(anchor, q.x, q.y)
                    m["ports"].append(dict(net=role(t.net), layer=t.layer, width=t.width, x=x, y=y, kind="track"))
    if synth is not None:
        ports, lanes = module_ports(b, cell, info, anchor, synth, currents, outside=outside)
        m["ports"] += [dict(p, net=role(p["net"]) if p["kind"] == "edge" else p["net"]) for p in ports]
        m["lanes"] = lanes
    return m


def module_ports(b, cell, info, anchor, synth, currents=None, outside=None):
    """([port], lanes) of a synthesized stage (module docstring), in the anchor's frame.

    edge ports: the outer boundary of everything the stage puts on its layer (its zones as KiCad fills them, else their
    outlines; its members' pads) and, per external stage net, the parts of that boundary its own copper forms:
    dict(kind="edge", net, layer, segments=[[[x, y], ...]], x, y (the longest segment's midpoint), length_mm,
    current_A). A net with no copper on the boundary gets the point of its copper nearest it (exposed False).
    lane ports: dict(kind="lane", net, layer, x, y, w_mm, current_A, pads) from the synthesis' escapes.
    `outside`: {net: pads outside the stage} (default: the board's own pads off the stage's members)."""
    from shapely.geometry import LineString, Point, Polygon
    from shapely.ops import unary_union
    from haslam.route.critical_recheck import pad_poly
    from haslam.stage.copper import STAGE_ZONE_PREFIX
    L = info["layer"]
    loc = lambda x, y: [round(v, 4) for v in _local(anchor, x, y)]      # noqa: E731
    roles = _roles(info)
    mem = {fp.uuid for fp in info["fps"]}
    if outside is None:
        outside = {}
        for fp in b.footprints:
            if fp.uuid not in mem:
                for p in fp.pads:
                    if p.net:
                        outside[p.net] = outside.get(p.net, 0) + 1
    tag = f"{STAGE_ZONE_PREFIX}{cell.get('id')}:"
    try:
        from haslam.route.critical_recheck import fills_of
        fills = fills_of(str(b.path)) if getattr(b, "path", None) else {}
    except Exception:  # noqa: BLE001 - no KiCad fill: the zone outlines
        fills = {}
    by_net = {}
    for z in b.zones:
        if (z.name or "").startswith(tag) and z.outline is not None and L in (z.layers or []):
            f = [g for g in ((fills.get(z.net) or {}).get(L) or []) if g.intersects(z.outline)]
            by_net.setdefault(z.net, []).extend(f or [z.outline])
    for fp in info["fps"]:
        for p in fp.pads:
            if p.net and (L in (p.layers or []) or any("*" in x for x in p.layers or [])):
                by_net.setdefault(p.net, []).append(pad_poly(fp, p, L))
    body = unary_union([g for gs in by_net.values() for g in gs])
    outer = unary_union([Polygon(g.exterior) for g in getattr(body, "geoms", [body]) if hasattr(g, "exterior")])
    edge = outer.boundary
    eps = 0.02
    ports = []
    for net in [n for n in (info["vin"], info["vout"], info["gnd"]) if n]:
        if not outside.get(net) or any(p["net"] == net for p in ports):
            continue
        cu = unary_union(by_net.get(net) or [])
        if cu.is_empty:
            continue
        on = cu.boundary.intersection(edge.buffer(eps))
        segs = [g for g in getattr(on, "geoms", [on]) if g.geom_type == "LineString" and g.length > eps]
        cur = (currents or {}).get(roles.get(net))
        rec = dict(kind="edge", net=net, layer=L, current_A=cur)
        if segs:
            segs.sort(key=lambda g: -g.length)
            mid = segs[0].interpolate(0.5, normalized=True)
            rec.update(segments=[[loc(x, y) for x, y in g.coords] for g in segs], length_mm=round(sum(g.length for g in segs), 3),
                       x=loc(mid.x, mid.y)[0], y=loc(mid.x, mid.y)[1], exposed=True)
        else:
            from shapely.ops import nearest_points
            q = nearest_points(cu.boundary, edge)[0]
            rec.update(segments=[], length_mm=0.0, x=loc(q.x, q.y)[0], y=loc(q.x, q.y)[1], exposed=False)
        ports.append(rec)
    for e in (synth or {}).get("escapes") or []:
        pt = e.get("port")
        if not pt:
            continue
        ports.append(dict(kind="lane", net=e["net"], layer=pt["layer"], x=loc(pt["x"], pt["y"])[0],
                          y=loc(pt["x"], pt["y"])[1], w_mm=pt.get("w_mm"), current_A=pt.get("current_A"),
                          pads=e.get("pads"), victim=bool(e.get("victim"))))
    ch = (synth or {}).get("channels") or {}
    lanes = dict(tracks=[dict(net=n, layer=lay, width=w, a=loc(*a), b=loc(*bb)) for n, lay, w, a, bb in ch.get("tracks") or []],
                 vias=[dict(net=n, x=loc(x, y)[0], y=loc(x, y)[1], size=sz, drill=dr)
                       for n, x, y, sz, dr in ch.get("vias") or []])
    return ports, lanes


def placer_layout(P, mac, module):
    """A haslam.place.clusters Layout for macro `mac` from a stage module (anchor at the grid origin, rotation 0), or None
    when the module's slots do not name exactly the macro's other members (by reference) or a slot is on the other side."""
    from haslam.place import clusters
    from haslam.place.problem import ROTS
    g = P.g
    refs = {P.parts[i].ref: i for i in mac.members}
    if P.parts[mac.anchor].ref != (module.get("anchor") or {}).get("ref"):
        return None
    off = {mac.anchor: (0, 0, 0)}
    for sl in module.get("slots") or []:
        i = refs.get(sl.get("ref"))
        pose = sl.get("pose") or {}
        if i is None or pose.get("rot") is None or pose.get("side_flip"):
            return None
        k = min(range(len(ROTS)), key=lambda q: abs(((ROTS[q] - pose["rot"]) + 180) % 360 - 180))
        if k >= len(P.parts[i].rots):
            return None
        off[i] = (int(round(pose["x"] / g)), int(round(pose["y"] / g)), k)
    if set(off) != set(mac.members):
        return None
    return clusters._layout(P, off, 0.0)


def choose_rigid(P, macros, variants):
    """Install the first menu variant with a legalizer origin in any turn.

    The placement grid rounds slot offsets and may use several independent
    board rectangles for one member. Ask the macro legalizer itself before
    annealing. A surviving turn is only a possible fit. Interference with
    other parts and the full copper hold are evaluated downstream.
    """
    from haslam.place import clusters, cpsat
    result = dict(selected=None, rejected=[])
    for name, module in variants:
        trial = list(macros)
        why = stage_macro(P, trial, module)
        if not why:
            item = clusters.macro_item(P, trial[-1])
            # Never mistake the legalizer's usual search cap for proof of
            # infeasibility. Retain every non-contained box at each step.
            turns = [q for q in range(len(item.variants))
                     if cpsat.allowed_boxes(P, cpsat._rects_of(P, item, q)[1], cap=None)]
            if turns:
                macros[:] = trial
                result.update(selected=name, quarter_turns=turns)
                return result
            why = "no permitted rotation fits the placement grid cover"
        result["rejected"].append(dict(module=name, reason=why))
    return result


def add_module_layouts(P, macros, folder, log=None, rigid=False, *, alternatives=None, selections=None):
    """Prepend layouts from every stage module in `folder` (*.module.json) to the macro whose anchor and members it names
    (opt-in: haslam.place.pipeline calls this when HASLAM_STAGE_MODULES or the stage_module_dir option is set).
    rigid: the module's layout replaces the macro's own (the placer chooses only its position and rotation; the M3
    integration, whose held copper fits that layout only). Returns the number added."""
    import json
    from pathlib import Path
    n = 0
    for f in sorted(Path(folder).glob("*.module.json")):
        mod = json.loads(f.read_text())
        if rigid:
            if alternatives is not None and f.name in alternatives:
                decision = choose_rigid(P, macros, [(f.name, mod), *alternatives[f.name]])
                if selections is not None:
                    selections.append(decision)
                if log:
                    for row in decision["rejected"]:
                        log(f"stage module {row['module']}: {row['reason']} (initial placement only)")
                    if decision["selected"]:
                        log(f"stage module {decision['selected']}: a rigid macro of its members")
                n += decision["selected"] is not None
                continue
            why = stage_macro(P, macros, mod)
            if log:
                log(f"stage module {f.name}: " + (why or "a rigid macro of its members"))
            n += why is None
            continue
        for mac in macros:
            lay = placer_layout(P, mac, mod)
            if lay is not None:
                if rigid:
                    mac.layouts[:] = [lay]
                else:
                    mac.layouts.insert(0, lay)
                n += 1
                if log:
                    log(f"stage module {f.name}: layout for the macro around {P.parts[mac.anchor].ref}")
    return n


def stage_macro(P, macros, module):
    """Rigid mode: the module's parts (anchor and slots, by reference) become one macro whose only layout is the module's;
    every macro holding any of them is dissolved (its other members are placed freely), `macros` is edited in place.
    Returns None, or why the module could not be made a macro (a part missing, locked, or a slot on the other side)."""
    from haslam.place import clusters
    from haslam.place.problem import ROTS
    g = P.g
    by = {p.ref: i for i, p in enumerate(P.parts)}
    a = by.get((module.get("anchor") or {}).get("ref"))
    if a is None:
        return "anchor not on the board"
    off = {a: (0, 0, 0)}
    for sl in module.get("slots") or []:
        i = by.get(sl.get("ref"))
        pose = sl.get("pose") or {}
        if i is None:
            return f"slot part {sl.get('ref')} not on the board"
        if pose.get("rot") is None or pose.get("side_flip"):
            return f"slot {sl.get('ref')} on the other side"
        k = min(range(len(ROTS)), key=lambda q: abs(((ROTS[q] - pose["rot"]) + 180) % 360 - 180))
        if k >= len(P.parts[i].rots):
            return f"slot {sl.get('ref')}: rotation {pose['rot']} not allowed"
        off[i] = (int(round(pose["x"] / g)), int(round(pose["y"] / g)), k)
    locked = [P.parts[i].ref for i in off if not P.parts[i].movable]
    if locked:
        return f"locked part(s) {', '.join(locked)}"
    hit = [m for m in macros if set(m.members) & set(off)]
    structs = [s for m in hit for s in m.structs]
    macros[:] = [m for m in macros if m not in hit]
    macros.append(clusters.Macro(members=list(off), anchor=a, layouts=[clusters._layout(P, off, 0.0)],
                                 structs=structs, anchored=False, rigid=True))
    return None
