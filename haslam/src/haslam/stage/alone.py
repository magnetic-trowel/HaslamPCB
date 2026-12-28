# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A stage alone (context-free synthesis): the board a new design has before anything else is placed.

    alone(src, dst, cell) -> record

`dst` is `src` reduced to the stage of `cell`: only the cell's members (haslam.stage.copper.stage_info), the board's
own stackup, layers, setup, nets and (copied by the caller) project rules; every other footprint, every track, via
and zone, every drawing (the outline with them) is removed, and a new rectangular outline is drawn around the
anchor. Nothing of the source layout but the anchor's pose and the members' identity survives: member poses come from
the knobs (haslam.stage.cells.poses), copper from the synthesis (haslam.stage.copper.synthesize).

Outline size (reach): the outline must not constrain the stage, so its half side is a bound on how far any stage item
can be from the anchor's centre, from the members and the synthesis' own ranges, no chosen number:

    reach = sum over members of the diameter of each member's extent (the members laid end to end is the longest
            chain a connected stage can make)
          + n_members x the largest gap a pose knob can ask (haslam.stage.cells.KNOBS *_gap)
          + the largest copper margin and heat-spread the caller will ask (`margin_max`, `spread_max`, mm)
          + the board's copper-to-edge clearance.

What a stage alone has no measure of (said by the callers, not hidden): other nets' routing demand (the resources
price), victims that are not stage members, the feed's and the load's copper, and any plane the board would put under
the stage: all of these belong to the board the stage is later placed on.
"""
from __future__ import annotations

import math
import re
from pathlib import Path

from haslam.circuit import cellid

# top-level blocks of a .kicad_pcb that are layout, not the board's definition
LAYOUT_HEADS = ("segment", "arc", "via", "zone", "gr_line", "gr_rect", "gr_arc", "gr_circle", "gr_poly", "gr_curve",
                "gr_text", "gr_text_box", "dimension", "image", "group", "generated", "target", "table", "barcode")


def reach(board, cell, info=None, margin_max=0.0, spread_max=0.0):
    """Half side (mm) of an outline no stage of `cell` can reach (module docstring)."""
    from haslam.board import transform
    from haslam.stage.cells import KNOBS
    from haslam.stage.copper import stage_info
    info = info or stage_info(board, cell)
    total = 0.0
    for fp in info["fps"]:
        c = transform.courtyard(fp, which="extent")
        if c:
            from shapely.ops import unary_union
            x0, y0, x1, y1 = unary_union(list(c)).bounds
        else:
            xs = [p.x for p in fp.pads] or [fp.x]
            ys = [p.y for p in fp.pads] or [fp.y]
            x0, y0, x1, y1 = min(xs), min(ys), max(xs), max(ys)
        total += math.hypot(x1 - x0, y1 - y0)
    gap = max(hi for k, (lo, hi) in KNOBS.items() if k.endswith("_gap"))
    edge = float(getattr(board.rules, "edge_clearance", 0.0) or 0.0) if board.rules else 0.0
    return total + len(info["fps"]) * gap + float(margin_max) + float(spread_max) + edge


def alone(src, dst, cell, margin_max=0.0, spread_max=0.0, board=None, also=()):
    """Write `dst` = the stage of `cell` alone on a blank outline (module docstring). `src` must be a KiCad 8+
    file (resave it first: haslam.board.pcbnew_io.resave). `also`: the other cells of the same converter (sharing
    a member with `cell`: a buck-boost's second cell): their members stay too and the outline's half side is the sum
    of every cell's reach (their members laid end to end). Returns dict(members, removed, outline, reach_mm)."""
    from haslam.board.kicad_file import load
    from haslam.route.critical_write import _blocks, _eat_newline, _uuid_of
    from haslam.stage.copper import stage_info
    b = board or load(str(src))
    info = stage_info(b, cell)
    keep = {fp.uuid for fp in info["fps"]}
    by = {fp.uuid: fp for fp in b.footprints}
    anchor = by.get(cell.get("controller") or (cell.get("switches") or {}).get("high")) or info["fps"][0]
    r = reach(b, cell, info, margin_max, spread_max)
    members = list(info["fps"])
    for c2 in also or ():
        i2 = stage_info(b, c2)
        new = [fp for fp in i2["fps"] if fp.uuid not in keep]
        keep |= {fp.uuid for fp in new}
        members += new
        r += reach(b, c2, i2, margin_max, spread_max)
    text = Path(src).read_text(encoding="utf-8")
    out, pos, removed, kept = [], 0, {}, []
    for head, a, e in _blocks(text, ("footprint",) + LAYOUT_HEADS):
        if head == "footprint" and _uuid_of(text[a:e]) in keep:
            kept.append(_uuid_of(text[a:e]))
            continue
        removed[head] = removed.get(head, 0) + 1
        out.append(text[pos:a])
        pos = _eat_newline(text, e)
    out.append(text[pos:])
    text = "".join(out)
    if set(kept) != keep or len(kept) != len(keep):
        raise ValueError(f"{cell.get('id')}: members not found exactly once in {src} "
                         f"(wanted {len(keep)}, found {len(kept)}): is it a KiCad 8+ file?")
    x0, y0, x1, y1 = anchor.x - r, anchor.y - r, anchor.x + r, anchor.y + r
    rect = (f'\t(gr_rect\n\t\t(start {x0:.4f} {y0:.4f})\n\t\t(end {x1:.4f} {y1:.4f})\n'
            f'\t\t(stroke\n\t\t\t(width 0.05)\n\t\t\t(type default)\n\t\t)\n\t\t(fill no)\n'
            f'\t\t(layer "Edge.Cuts")\n\t)\n')
    m = re.search(r"\n\)\s*$", text)
    if not m:
        raise ValueError(f"{src}: no closing parenthesis")
    text = text[:m.start() + 1] + rect + text[m.start() + 1:]
    Path(dst).write_text(text, encoding="utf-8")
    return dict(cell=cell.get("id"), members=sorted(fp.ref for fp in members), removed=removed,
                outline=[round(v, 4) for v in (x0, y0, x1, y1)], reach_mm=round(r, 3))


def set_outline(path, bounds):
    """Replace the blank board's rectangular outline (the one `alone` drew) by `bounds` (x0, y0, x1, y1)."""
    text = Path(path).read_text(encoding="utf-8")
    ms = list(re.finditer(r'\(gr_rect\s*\(start [-\d. ]+\)\s*\(end [-\d. ]+\)(?=[^()]*\(stroke(?:[^()]|\([^()]*\))*\)'
                          r'\s*\(fill \w+\)\s*\(layer "Edge\.Cuts"\))', text))
    if len(ms) != 1:
        raise ValueError(f"{path}: {len(ms)} rectangular outlines, expected the one haslam.stage.alone drew")
    m = ms[0]
    x0, y0, x1, y1 = bounds
    text = text[:m.start()] + f"(gr_rect\n\t\t(start {x0:.4f} {y0:.4f})\n\t\t(end {x1:.4f} {y1:.4f})" + text[m.end():]
    Path(path).write_text(text, encoding="utf-8")


def fit_bounds(board, cell, margin, spread=0.0, snap=1.0):
    """Outline bounds for the members as posed on `board`: the members' hull (copper.region_of at 0) grown by all the
    synthesis can add around it: the copper margin, the heat spread, one copper clearance and the edge clearance; then
    moved outward to multiples of `snap` mm from the anchor's centre (the evaluator's mesh then sits the same way
    under the anchor in every trial of one cell). Smaller than `alone`'s outline, never a constraint on the copper:
    the evaluator's cost grows with the outline's area."""
    from haslam.stage.copper import _via_spec, region_of, stage_info
    info = stage_info(board, cell)
    by = {fp.uuid: fp for fp in board.footprints}
    anchor = by.get(cell.get("controller") or (cell.get("switches") or {}).get("high")) or info["fps"][0]
    edge = float(getattr(board.rules, "edge_clearance", 0.0) or 0.0) if board.rules else 0.0
    pad = float(margin) + float(spread) + _via_spec(board, info["gnd"])[2] + edge
    outline, board.outline = board.outline, None          # the hull itself, not clipped by the present outline
    try:
        x0, y0, x1, y1 = region_of(board, info, 0.0).bounds
    finally:
        board.outline = outline
    # everything else already on the blank board stays inside too: the other members of a converter of several cells
    # (alone(..., also=...): a buck-boost's other cell), and copper an earlier cell's synthesis drew
    for b_ in _held_bounds(board, {fp.uuid for fp in info["fps"]}):
        x0, y0, x1, y1 = min(x0, b_[0]), min(y0, b_[1]), max(x1, b_[2]), max(y1, b_[3])
    lo = lambda v, c: c - math.ceil((c - (v - pad)) / snap) * snap      # noqa: E731
    hi = lambda v, c: c + math.ceil(((v + pad) - c) / snap) * snap      # noqa: E731
    return lo(x0, anchor.x), lo(y0, anchor.y), hi(x1, anchor.x), hi(y1, anchor.y)


def _held_bounds(board, skip=()):
    """Bounds of every footprint (not in `skip`), zone, track and via on the board."""
    from haslam.board import transform
    from shapely.ops import unary_union
    out = []
    for fp in board.footprints:
        if fp.uuid in skip:
            continue
        c = transform.courtyard(fp, which="extent")
        if c:
            out.append(unary_union(list(c)).bounds)
        elif fp.pads:
            out.append((min(p.x for p in fp.pads), min(p.y for p in fp.pads), max(p.x for p in fp.pads),
                        max(p.y for p in fp.pads)))
    out += [z.outline.bounds for z in board.zones if z.outline is not None and not z.outline.is_empty]
    out += [(min(t.start[0], t.end[0]) - t.width / 2, min(t.start[1], t.end[1]) - t.width / 2,
             max(t.start[0], t.end[0]) + t.width / 2, max(t.start[1], t.end[1]) + t.width / 2) for t in board.tracks]
    out += [(v.x - v.size / 2, v.y - v.size / 2, v.x + v.size / 2, v.y + v.size / 2) for v in board.vias]
    return out


def port_facts(board, cell, facts):
    """`facts` plus the stage's output port: the cell's stated output current (cells.<id>.I_out_A) leaves the copper at
    its output capacitors, split evenly (parts.<ref>.I_A; haslam.excite.dc reads a stated current on a capacitor as a
    port). The input enters at the controller's input pin (the DC plan's rule for an input with no feed). Without a
    port a stage alone has no DC flow and its own copper's conduction loss is not computed. (facts, ports) with
    ports = [refs]; facts unchanged and ports [] when the facts state no output current or the cell has no output
    capacitor."""
    import copy
    f = copy.deepcopy(facts or {})
    io = cellid.entry(f, cell.get("id")).get("I_out_A")
    by = {fp.uuid: fp for fp in board.footprints}
    refs = [by[u].ref for u in cell.get("output_caps") or [] if u in by]
    if io is None or not refs:
        return f, []
    from haslam.intent.facts import interval
    typ, lo, hi = interval(io, "I_out_A")
    for r in refs:
        d = f.setdefault("parts", {}).setdefault(r, {})
        d["I_A"] = [lo / len(refs), typ / len(refs), hi / len(refs)]
        d.setdefault("why", f"stage alone: the output port of {cell.get('id')} (its I_out_A over {len(refs)} output capacitors)")
    return f, refs


SIDES = ("+x", "+y", "-x", "-y")           # of the anchor's own (library) frame; KiCad's y points down the board


def port_geometry(board, cell, margin=1.0):
    """Where a synthesized stage takes its input and gives its output, read from the stage as drawn (not from the
    knobs that made it), in the anchor's library frame (haslam.stage.macro's frame: a rigid move of the stage leaves
    it unchanged):

    - vin, vout: dict(xy, side, at_boundary): the centroid of the input capacitors' pads on the input net (the
      output capacitors' on the output net; the inductor's output pad without one), the side of the anchor it lies
      on (SIDES, by the larger component of its direction from the anchor's centre), and where the ray from the
      anchor's centre through it leaves the stage region (copper.region_of at `margin`): the port on the boundary;
    - port_class "vin<side>/vout<side>" and shape: "U" (both on one side), "straight" (opposite sides), "L";
    - region: the stage region's outline; copper: per copper layer the outline(s) of the stage's own zones and the
      stage nets' vias' positions (anchor frame, mm).
    None fields where the cell has no such part."""
    from shapely.geometry import LineString
    from shapely.ops import unary_union
    from haslam.board import transform
    from haslam.stage.copper import STAGE_ZONE_PREFIX, region_of, stage_info
    info = stage_info(board, cell)
    by = {fp.uuid: fp for fp in board.footprints}
    anchor = by.get(cell.get("controller") or (cell.get("switches") or {}).get("high")) or info["fps"][0]
    loc = lambda x, y: transform.to_local(x, y, anchor.x, anchor.y, anchor.rot, anchor.side)      # noqa: E731
    R = region_of(board, info, margin)

    def port(uuids, net, fallback=None):
        pts = [(p.x, p.y) for u in uuids if u in by for p in by[u].pads if p.net == net]
        if not pts and fallback in by:
            pts = [(p.x, p.y) for p in by[fallback].pads if p.net == net]
        if not pts or not net:
            return None
        cx, cy = sum(x for x, _ in pts) / len(pts), sum(y for _, y in pts) / len(pts)
        lx, ly = loc(cx, cy)
        side = ("+x" if lx >= 0 else "-x") if abs(lx) >= abs(ly) else ("+y" if ly >= 0 else "-y")
        d = math.hypot(cx - anchor.x, cy - anchor.y) or 1.0
        far = 2.0 * math.hypot(R.bounds[2] - R.bounds[0], R.bounds[3] - R.bounds[1]) + d
        ray = LineString([(anchor.x, anchor.y), (anchor.x + (cx - anchor.x) / d * far, anchor.y + (cy - anchor.y) / d * far)])
        hit = ray.intersection(R.exterior)
        q = max(getattr(hit, "geoms", [hit]), key=lambda g: g.distance(ray.boundary.geoms[0]) if not g.is_empty else -1) \
            if not hit.is_empty else None
        return dict(xy=[round(v, 3) for v in (lx, ly)], side=side,
                    at_boundary=None if q is None or q.is_empty else [round(v, 3) for v in loc(q.centroid.x, q.centroid.y)])
    vin = port(list(cell.get("caps") or []) + list(cell.get("input_caps") or []), info["vin"], cell.get("controller"))
    vout = port(list(cell.get("output_caps") or []), info["vout"], cell.get("inductor"))
    cls = shape = None
    if vin and vout:
        cls = f"vin{vin['side']}/vout{vout['side']}"
        k = (SIDES.index(vout["side"]) - SIDES.index(vin["side"])) % 4
        shape = {0: "U", 2: "straight"}.get(k, "L")
    ring = lambda g: [[round(v, 3) for v in loc(x, y)] for x, y in g.exterior.coords]                # noqa: E731
    copper = {}
    tag = f"{STAGE_ZONE_PREFIX}{cell.get('id')}:"
    for z in board.zones:
        if (z.name or "").startswith(tag) and z.outline is not None:
            for layer in z.layers or ():
                copper.setdefault(layer, dict(zones=[], vias=[]))["zones"].append(
                    dict(net=z.net, outline=[ring(g) for g in getattr(z.outline, "geoms", [z.outline])]))
    nets = set(info["nets"])
    from shapely.geometry import Point
    vias = [[round(v, 3) for v in loc(v_.x, v_.y)] + [v_.net] for v_ in board.vias if v_.net in nets and R.contains(Point(v_.x, v_.y))]
    hull = unary_union([R])
    return dict(frame=f"anchor {anchor.ref} library frame, mm", vin=vin, vout=vout, port_class=cls, shape=shape,
                region=ring(hull), copper=copper, vias=vias)
