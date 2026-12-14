# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Restore the manufacturing role of legacy thermal barrels on working copies.

KiCad treats an unclassified plated pad as a lead. An SMD exposed pad may
instead have an array of plated thermal holes sharing its terminal. Require the
physical structure, then edit only the Gerber pad-function property. Never
add a hole, change a mask opening or modify a rule. Recheck DRC afterwards.
"""

from collections import defaultdict
from pathlib import Path

from shapely.geometry import Point
from shapely.ops import unary_union

from haslam.board import sexpr
from haslam.board.kicad_file import load
from haslam.place.writer import _top_blocks
from haslam.route.critical_recheck import pad_poly
from haslam.route.critical_write import require_kicad10
from .compound import _contact


def _array(fp, layers):
    """Deny ordinary leads, edge contacts, ambiguous terminals and mixed construction."""
    if "smd" not in fp.attrs or "through_hole" in fp.attrs:
        return set()
    groups = defaultdict(list)
    drilled = [p for p in fp.pads if p.kind == "thru_hole"]
    if not drilled or not any(p.kind == "smd" and p.number for p in fp.pads):
        return set()
    keys = {(p.number, p.net) for p in drilled}
    top, back = (layers[-1], layers[0]) if fp.side == "B" else (layers[0], layers[-1])
    for p in fp.pads:
        if (p.number, p.net) not in keys:
            continue
        if not p.number or not p.net or not p.uuid or p.fab not in ("", "heatsink"):
            return set()
        if p.kind == "thru_hole" and any(l.endswith((".Mask", ".Paste")) for l in p.layers):
            return set()
        groups[p.number, p.net].append((fp, p, pad_poly(fp, p, top if top in p.layers else back)))
    for group in groups.values():
        # A numbered, solderable chip-side surface, its opposite spreader,
        # and at least two distinct plated drills in both copper lands.
        if not any(p.kind == "smd" and top in p.layers and f"{fp.side}.Mask" in p.layers for _, p, _ in group):
            return set()
        model = _contact(group, layers)
        if not model:
            return set()
        _, barrels, copper = model
        if len({(v.x, v.y) for v in barrels}) != len(barrels) or len(barrels) < 2:
            return set()
        spreader = unary_union(copper[back])
        if spreader.geom_type != "Polygon" or not all(
            spreader.covers(Point(v.x, v.y).buffer(v.drill / 2)) for v in barrels
        ):
            return set()
    return {p.uuid for p in drilled}


def tagged_ids(board):
    """Module metadata to replay after a pose, including rotation or flip."""
    return sorted(
        p.uuid for fp in board.footprints for p in fp.pads if p.kind == "thru_hole" and p.fab == "heatsink"
    )


def _insert(text, wanted):
    edits = {}
    for head, a, b in _top_blocks(text):
        if head != "footprint":
            continue
        for tag, start, stop in _top_blocks(text[a:b]):
            if tag != "pad":
                continue
            pad = sexpr.parse(text[a + start : a + stop])
            uid = sexpr.value(pad, "uuid")
            if uid in wanted:
                if uid in edits or pad[2] != "thru_hole" or sexpr.first(pad, "property") is not None:
                    raise ValueError("ambiguous thermal pad or existing fabrication property")
                edits[uid] = a + stop - 1
    if wanted != edits.keys():
        raise ValueError("missing thermal pad UUID")
    for pos in sorted(edits.values(), reverse=True):
        text = text[:pos] + " (property pad_prop_heatsink)" + text[pos:]
    return text


def apply_ids(path, ids, *, board=None):
    """Revalidate on the actual working board. Existing tagged pads need no changes."""
    if not ids:
        return []
    board = board or load(str(path))
    wanted = set(ids) - set(tagged_ids(board))
    if not wanted:
        return []
    eligible = set()
    for fp in board.footprints:
        if any(p.uuid in wanted for p in fp.pads):
            eligible.update(_array(fp, board.stackup.copper))
    if not wanted <= eligible:
        raise ValueError("thermal pad identity or geometry changed on transfer")
    path = Path(path)
    text = path.read_bytes().decode("utf-8")
    require_kicad10(text, path)
    path.write_bytes(_insert(text, wanted).encode("utf-8"))
    return sorted(wanted)


def tag_mismatches(path, report):
    """Only repair components identified by an actual KiCad mismatch error."""
    owners = {
        item["uuid"]
        for v in report["violations"]
        if v["type"] == "footprint_type_mismatch" and v["severity"] == "error"
        for item in v["items"]
    }
    if not owners:
        return []
    board = load(str(path))
    ids = {uid for f in board.footprints if f.uuid in owners for uid in _array(f, board.stackup.copper)}
    return apply_ids(path, ids, board=board)
