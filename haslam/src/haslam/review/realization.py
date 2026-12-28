# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify that saving/refilling a PCB preserved its intended routes.

Editors can reassign even DRC-clean pieces to a touching net at save time.
Take this snapshot *before* invoking an editor. Ignore serialization order,
UUID rewrites, regenerated teardrops and the fill polygons themselves. Keep
the actual net, multiplicity, lock state and physical dimensions of every
represented track/arc, barrel and non-generated zone definition.
"""
from collections import Counter
import math

from .summary import digest


SCHEMA = "haslam.review.routes/1"


def _nm(mm):
    """KiCad stores positions on the nanometre grid."""
    if not math.isfinite(mm):
        raise ValueError("nonfinite routed copper coordinate")
    return round(mm * 1_000_000)


def _xy(p):
    return _nm(p[0]), _nm(p[1])


def _track(t):
    ends = tuple(sorted((_xy(t.start), _xy(t.end))))
    return t.layer, _nm(t.width), ends, _xy(t.mid) if t.mid is not None else (), t.locked


def _via(v):
    return _nm(v.x), _nm(v.y), _nm(v.size), _nm(v.drill), tuple(v.layers), v.type, v.locked


def _zone(z):
    outline = z.outline.normalize()
    if outline.is_empty:
        raise ValueError("empty zone outline, cannot verify routed copper")
    shape = tuple(tuple(_xy(pt) for pt in ring.coords) for ring in (outline.exterior, *outline.interiors))
    return (tuple(sorted(z.layers)), shape, z.priority, _nm(z.clearance), _nm(z.min_thickness),
            z.connect, z.locked, z.footprint)


def inventory(board):
    """Immutable physical keys and net labels, independent of live editor objects."""
    return {
        "tracks": Counter((_track(t), t.net) for t in board.tracks),
        "vias": Counter((_via(v), v.net) for v in board.vias),
        "zones": Counter((_zone(z), z.net) for z in board.zones if not z.teardrop),
    }


def receipt(items):
    """Small enough to accompany --stage or multiple boards in a portfolio."""
    return dict(schema=SCHEMA, **{
        k:dict(count=sum(v.values()), sha256=digest(sorted(v.items())))
        for k,v in items.items()
    })


def differences(before, after):
    """Show a changed net only when the physical primitive matches exactly."""
    out = {}
    for kind, expected in before.items():
        if expected == after[kind]:
            continue
        removed = expected - after[kind]
        added = after[kind] - expected
        item = dict(missing=sum(removed.values()), unexpected=sum(added.values()))
        for direction, rows in (("requested",removed), ("saved",added)):
            if rows:
                shape, net = min(rows)
                xy = shape[2][0] if kind == "tracks" else shape[:2] if kind == "vias" else shape[1][0][0]
                item[direction] = dict(net=net, at_mm=[v/1.e6 for v in xy])
        shapes = {s:n for s,n in added}
        for s,n in sorted(removed):
            if s in shapes:
                item["changed_net_example"] = dict(requested=n, saved=shapes[s])
                break
        out[kind] = item
    return out


def require(board, expected):
    if not isinstance(expected,dict) or expected.get("schema") != SCHEMA:
        raise ValueError("expected a staged route receipt")
    actual = receipt(inventory(board))
    if expected != actual:
        changed = [k for k in actual if k!="schema" and expected.get(k)!=actual[k]]
        raise ValueError("saved route differs from staged copper. Check net assignments and geometry"
                         + (" in " + ", ".join(changed) if changed else ""))
    return actual
