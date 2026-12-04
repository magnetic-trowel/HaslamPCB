# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Resolve a board.json whose mechanical items are anchored to edges into absolute KiCad coordinates.

Absolute coordinates tie every connector, hole and keepout to one outline, so changing the board size meant
recomputing them by hand (obd-solar FRICTION.md #40). With anchors the same board.json serves any outline, which the
size search (size_search.py) relies on. Absolute entries still work unchanged.

  "outline": [W, H]
  "holes": {"inset": 3.5}                                   # one hole per corner, 3.5 mm in from both edges
           or [[x, y], ...] / [{"corner": "nw", "inset": 3.5}, ...]
           / [{"edge": "south", "along_mm": -66, "inset": 3.5}, ...] (as a fixed part's anchor)
  "fixed": {"J1": {"edge": "west", "along": 0.3, "inset": 5.2, "rot": 90}}
           edge north|south|east|west; along: fraction of that edge (0 = its first corner: north/south from x = 0,
           east/west from y = 0) or "along_mm" (negative: from the edge's far end, so a part held to the east end
           of the south edge stays there when the outline grows); inset: mm from the edge to the footprint origin;
           or absolute x/y. An anchored entry's x/y, when also given, are its position at "outline" and are
           recomputed for any other outline.
           "face": "west" instead of "rot": the way the connector's mating face / wire entry points; sch_to_board.py
           computes rot from the footprint (face_from_gaps; "face_at_rot0" states it when the footprint does not
           show it) and refuses when it cannot tell (obd-solar FRICTION.md #23)
  "seed_area": {"margin": 8}                                # or [x0, y0, x1, y1]
  "keepouts": [{"edge": "east", "depth": 6, "from": 0.4, "to": 0.6, ...}] or [{"rect": [...]}]
              ("from_mm"/"to_mm" instead of the fractions: mm along the edge, negative from its far end; an
              anchored keep-out's rect is recomputed from the anchor)
Lengths in mm, y down, origin at the outline's top-left corner.
"""
from __future__ import annotations

import copy

CORNERS = {"nw": (0, 0), "ne": (1, 0), "sw": (0, 1), "se": (1, 1)}


def _along(v, L):
    """mm along an edge of length L: v from its first corner, or from its far end when negative."""
    return L + v if v < 0 else v


def _place(edge, along, inset, W, H, along_mm=None):
    if edge in ("north", "south"):
        x = _along(along_mm, W) if along_mm is not None else along * W
        y = inset if edge == "north" else H - inset
    elif edge in ("west", "east"):
        y = _along(along_mm, H) if along_mm is not None else along * H
        x = inset if edge == "west" else W - inset
    else:
        raise ValueError(f"edge must be north/south/east/west, not {edge!r}")
    return round(x, 4), round(y, 4)


def resolve(spec, outline=None):
    """A copy of spec with every anchor turned into absolute x/y for `outline` (default spec["outline"])."""
    s = copy.deepcopy(spec)
    if outline:
        s["outline"] = list(outline)
    W, H = s["outline"]
    holes = s.get("holes", [])
    if isinstance(holes, dict):
        holes = [{"corner": c, "inset": holes["inset"]} for c in ("nw", "ne", "sw", "se")]
    out = []
    for h in holes:
        if isinstance(h, dict) and "corner" in h:
            fx, fy = CORNERS[h["corner"]]
            i = h["inset"]
            out.append([round(W - i if fx else i, 4), round(H - i if fy else i, 4)])
        elif isinstance(h, dict) and "edge" in h:
            out.append(list(_place(h["edge"], h.get("along", 0.5), h.get("inset", 0.0), W, H, h.get("along_mm"))))
        elif isinstance(h, dict):
            out.append([h["x"], h["y"]])
        else:
            out.append(list(h))
    s["holes"] = out
    for ref, f in s.get("fixed", {}).items():
        if "edge" in f:
            f["x"], f["y"] = _place(f["edge"], f.get("along", 0.5), f.get("inset", 0.0), W, H, f.get("along_mm"))
    sa = s.get("seed_area")
    if isinstance(sa, dict):
        m = sa.get("margin", 2)
        s["seed_area"] = [m, m, W - m, H - m]
    for k in s.get("keepouts", []):
        if "edge" in k:
            e, d = k["edge"], k["depth"]
            L = W if e in ("north", "south") else H
            a = _along(k["from_mm"], L) / L if "from_mm" in k else k.get("from", 0.0)
            b = _along(k["to_mm"], L) / L if "to_mm" in k else k.get("to", 1.0)
            k["rect"] = {"north": [a * W, 0, b * W, d], "south": [a * W, H - d, b * W, H],
                         "west": [0, a * H, d, b * H], "east": [W - d, a * H, W, b * H]}[e]
    return s


# ------------------------------------------------------------------------------------------- connector facing
# directions as KiCad angles: KiCad's rotation is counter-clockwise as seen on screen (y down), so a footprint whose
# face points DIRS[d0] at rot 0 points DIRS[d0] + rot at rot
DIRS = {"east": 0, "north": 90, "west": 180, "south": 270}


def face_from_gaps(gaps, min_ratio=1.15, min_diff=0.5):
    """The side a connector's mating face / wire entry points to at rot 0, from the gap (mm) between its pads' box
    and its courtyard on each side ({"north": .., "south": .., "east": .., "west": ..}): the body overhangs the pins
    toward the face (a USB receptacle's shell, a terminal block's wire entry). None when no side stands out (largest
    gap below min_ratio x the next one, or less than min_diff mm more): a pin header shows no face."""
    order = sorted(gaps.items(), key=lambda kv: -kv[1])
    (d, g), (_, g2) = order[0], order[1]
    return d if g >= min_ratio * g2 and g - g2 >= min_diff else None


def rot_for_face(face_at_rot0, face):
    """The rotation (degrees, 0..360) that turns a footprint facing face_at_rot0 at rot 0 to face `face`."""
    return (DIRS[face] - DIRS[face_at_rot0]) % 360


def facing(face_at_rot0, rot):
    """The direction a footprint facing face_at_rot0 at rot 0 faces at `rot` (multiples of 90), else None."""
    a = (DIRS[face_at_rot0] + rot) % 360
    return next((d for d, v in DIRS.items() if abs(a - v) < 1e-6), None)
