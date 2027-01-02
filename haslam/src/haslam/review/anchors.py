# SPDX-License-Identifier: GPL-3.0-or-later
"""Mechanical invariants shared by sketching, search, staging and comparison."""
import re


def mounting(f):
    """Infer a physical anchor from a drilled footprint, never from its ref alone.

    A connector can have a locating peg and a component can have an exposed
    slug with a via. Restrict inference to drill-only or single-hole patterns.
    """
    pads = f.pads
    if not pads or not all(p.drill for p in pads):
        return False
    if all(p.kind == "np_thru_hole" for p in pads):
        return True
    if len(pads) != 1:
        return False
    if not pads[0].net and "exclude_from_pos_files" in f.attrs:
        return True
    return any(re.search(r"(?:mount(?:ing)?|screw|tooling|alignment)hole|standoff",
                         re.sub("[^a-z0-9]", "", value.lower()))
               for value in (f.lib_id.rsplit(":",1)[-1], f.value) if value)


def require_mount_positions(footprints):
    """Reject lost poses before projecting a blank with stacked mounts."""
    from haslam.board.transform import place_geom
    from haslam.place.legalize import hole_shape
    holes = []
    for f in footprints:
        if not mounting(f):
            continue
        for p in f.pads:
            g = place_geom(hole_shape(p), f.x, f.y, f.rot, f.side)
            for other, prev in holes:
                if other is not f and prev.intersection(g).area > 0:
                    raise ValueError(f"overlapping mount drills {other.ref} and {f.ref}. "
                                     "Restore mechanical positions before placement.")
            holes.append((f,g))
