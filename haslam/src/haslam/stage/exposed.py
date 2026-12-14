# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Preserve evidence for plane access. A source drill is not process approval."""

from shapely.geometry import Point
from haslam.route.critical_recheck import pad_poly


def contacts(board, refs=None, fills=None):
    """Report what is drawn under solder lands, including ambiguous cases.
    Do not infer the net, solderability, filling or the role of a pad from its area.
    """
    from shapely import STRtree

    holes = [(f, p) for f in board.footprints for p in f.pads if p.drill and p.kind == "thru_hole"]
    holes.extend((None, v) for v in board.vias)
    tree = STRtree([Point(v.x, v.y).buffer(v.drill / 2) for _, v in holes])
    for fp in board.footprints:
        if refs is not None and fp.ref not in refs:
            continue
        for pad in fp.pads:
            layer = fp.side + ".Cu"
            if not pad.net or pad.drill or layer not in pad.layers:
                continue
            g = pad_poly(fp, pad, layer)
            entries = []
            for idx in sorted(tree.query(g, predicate="intersects")):
                parent, v = holes[idx]
                if v.net != pad.net:
                    continue
                if parent is None and v.type != "through" and v.layers and layer not in v.layers:
                    continue
                r = (v.size[0] if parent else v.size) / 2
                span = board.stackup.copper if parent or v.type == "through" else v.layers
                lands = {}
                for name, polys in (fills or {}).get(pad.net, {}).items():
                    if name == layer or name not in span:
                        continue
                    # Geometric evidence only. The electrical graph verifies connectivity.
                    area = sum(p.area for p in polys if p.distance(Point(v.x, v.y)) <= r)
                    if area:
                        lands[name] = area
                entries.append(
                    dict(
                        kind="routed" if parent is None else "footprint",
                        same_terminal=parent is fp and v.number == pad.number,
                        x=v.x,
                        y=v.y,
                        drill_mm=v.drill,
                        diameter_mm=2 * r,
                        fill_mm2=lands,
                    )
                )
            function = (pad.pinfunction or "").upper()
            marked = (
                pad.fab == "heatsink"
                or function in {"EP", "EPAD", "EXPOSED PAD", "THERMAL PAD"}
                or function.startswith(("E_", "EP_", "EPAD_"))
            )
            if entries or marked:
                yield dict(
                    ref=fp.ref,
                    pad=pad.number,
                    net=pad.net,
                    layer=layer,
                    marked=marked,
                    function=pad.pinfunction,
                    area_mm2=g.area,
                    holes=entries,
                    process="unspecified",
                    authorizes_new_holes=False,
                )


def stage_evidence(board, cells, fills=None, refs=None):
    """Give the downstream planner only net-compatible, explicitly identified plane candidates."""
    returns = {c.get("ret") or c.get("gnd") for c in cells}
    switches = {c.get("sw") for c in cells}
    for entry in contacts(board, refs, fills):
        n = entry["net"]
        entry["role"] = "switch" if n in switches else "return" if n in returns else "other"
        entry["plane_candidate"] = entry["role"] == "return" and (
            entry["marked"] or any(h["same_terminal"] for h in entry["holes"])
        )
        yield entry


def enclosed_returns(board, fp, evidence, returns):
    """Screen a package alone, using only the board's hard process minima.

    Even a zero-width copper path must stay in one connected component of
    the complement of other-net clearance envelopes. Check through-via
    centres there after removing every solder land expanded by drill radius.
    Ignore other parts, board edges and back-side obstacles, so a nonempty
    region is only an opportunity. This never grants drilling permission.
    """
    from shapely.geometry import box
    from shapely.ops import unary_union

    rules = board.rules
    if not rules or not evidence or not returns:
        return []
    drill = rules.via_drill_min
    if not all((rules.clearance, rules.via_min, drill, rules.annular_min)):
        return []
    layer = fp.side + ".Cu"
    diameter = max(rules.via_min, drill + 2 * rules.annular_min)
    lands = [(p, pad_poly(fp, p, layer)) for p in fp.pads if not p.drill and layer in p.layers]
    if not lands:
        return []
    extent = box(*unary_union([s for _, s in lands]).bounds).buffer(diameter + rules.clearance)
    out = []
    for row in evidence:
        net = row["net"]
        if net not in returns or row["footprint_drills"]:
            continue
        group = [s for p, s in lands if p.net == net and p.number == row["pad"]]
        other = [s for p, s in lands if p.net != net]
        if not group or not other:
            continue
        # Round inward by 1 µm to avoid calling exact tangency a closed gap.
        gap = max(0., rules.clearance - .001)
        room = extent.difference(unary_union([s.buffer(gap, quad_segs=32) for s in other]))
        pad = unary_union(group)
        pieces = [s for s in getattr(room, "geoms", [room]) if s.intersects(pad)]
        if not pieces or any(s.touches(extent.boundary) or s.intersects(extent.boundary) for s in pieces):
            continue
        pocket = unary_union(pieces)
        if any(p.net == net and p.number != row["pad"] and s.intersects(pocket) for p, s in lands):
            continue
        if any(p.drill and p.net == net for p in fp.pads):
            continue
        free = pocket.difference(unary_union([s.buffer(gap + diameter/2, quad_segs=32) for s in other]))
        off = free.difference(unary_union([s.buffer(max(0., drill/2 - .001), quad_segs=32) for _,s in lands]))
        if not off.is_empty:
            continue
        inside = free.intersection(pad.buffer(-drill/2))
        out.append(dict(pad=row["pad"], net=net, layer=layer, minimum_drill_mm=drill,
                        minimum_diameter_mm=diameter, clearance_mm=rules.clearance,
                        pocket_mm2=pocket.area, off_land_area_mm2=0., on_land_area_mm2=inside.area,
                        status="enclosed_return", action="check package and process approval or revise footprint",
                        authorizes_new_holes=False))
    return out
