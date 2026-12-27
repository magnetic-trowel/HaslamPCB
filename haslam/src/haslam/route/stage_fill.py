# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Avoid punching holes in held power pours with optional host stitches.

KiCad can legally shrink a zone around a new via or its short connecting
track. Existing track clearances cannot catch this. Preserve *filled*
copper in the stage outline, including its foreign-net clearance. Do not
reserve voids, ordinary planes or a through via's own reference net.
This is a site filter for optional additions, never a routing or DRC rule.
"""
from shapely.geometry import LineString, Point


def verify_core(source, candidate):
    """A DRC-clean refill can still have lost specialist copper."""
    from haslam.board import pcbnew_io
    from .host_close import lost_core, core_zones
    try:
        old = pcbnew_io.zone_fills(source)["zones"]
        new = pcbnew_io.zone_fills(candidate)["zones"]
        if not core_zones(old):
            return dict(ok=False, reason="no source core evidence")
        loss = lost_core(old, new)
        return dict(ok=not loss, lost_mm2=loss, checked=len(core_zones(old)))
    except Exception as exc:
        return dict(ok=False, reason=f"{type(exc).__name__}: {exc}")


def clip_additions(spec, core, voids=()):
    """Keep high-priority additions outside the original pour and its web.

    Clip against actual filled copper on the proposed face, including
    same-net cores whose ownership a new higher priority zone could take.
    KiCad refill and the per-zone retention check remain authoritative.
    """
    import shapely as sh
    from .lastmile import _fill_polys
    if not spec["zones"] or not (core or voids):
        return spec
    barriers = {}
    for zone in core:
        for layer, polygons in _fill_polys([zone]).get(zone["net"], {}).items():
            barriers.setdefault(layer, []).append((zone, sh.union_all(polygons)))
    masks = {}
    zones = []
    for z in spec["zones"]:
        key = z["net"], z["layer"]
        if key not in masks:
            obstacles = list(voids)
            for held, shape in barriers.get(z["layer"], ()):
                gap = 0. if held["net"] == z["net"] else max(.2, held.get("clearance") or 0.)
                obstacles.append(shape.buffer(gap + (held.get("min_thickness") or .2) + .002))
            masks[key] = sh.union_all(obstacles)
        poly = sh.Polygon(z["outline"], z["holes"])
        if not poly.intersects(masks[key]):
            zones.append(z)
            continue
        for g in sh.get_parts(poly.difference(masks[key])):
            # additive.apply uses a 0.25 mm minimum thickness.
            if g.geom_type == "Polygon" and not g.buffer(-.125).is_empty:
                zones.append(dict(z, outline=list(g.exterior.coords)[:-1],
                                  holes=[list(h.coords)[:-1] for h in g.interiors]))
    return dict(spec, zones=zones)


class HeldFill:
    def __init__(self, sp, fills, *, core=False, include_ground=False):
        self.sp = sp
        self.pieces = []
        self.rejected = 0
        for zone in getattr(getattr(sp, "board", None), "zones", ()):
            name = zone.name or ""
            if not name.startswith("haslam-pst:"):
                continue
            if core and name.endswith(":spread"):
                continue
            if not (core or include_ground) and name.endswith((":gnd", ":gnd:plane")):
                continue
            layers = (fills or {}).get(zone.net, {})
            for layer in zone.layers:
                for filled in layers.get(layer, ()):
                    if not zone.outline.intersects(filled):
                        continue
                    piece = zone.outline.intersection(filled)
                    if piece.area:
                        self.pieces.append((zone, layer, piece))

    def obstacles(self, net, layer, *, pour=False):
        """A higher priority pour can displace even same-net held fill."""
        for zone, ly, piece in self.pieces:
            if layer != ly:
                continue
            if net == zone.net:
                if pour:
                    yield piece, zone.min_thickness
                continue
            rules = self.sp._pair(net, zone.net, layer)
            gap = max(zone.clearance, rules.track_track if rules else self.sp.max_need)
            yield piece, gap + zone.min_thickness

    def blocks(self, net, x, y, diameter, link=None):
        if not self.pieces:
            return False
        pt = Point(x, y)
        line = LineString([link[2], link[3]]) if link else None
        for zone, layer, piece in self.pieces:
            if zone.net == net:
                continue
            rules = self.sp._pair(net, zone.net, layer)
            # Refill eliminates sub-minimum webs. Leave room for a minimum
            # width feature at the old boundary as well as electrical spacing.
            web = zone.min_thickness
            via_gap = max(zone.clearance, rules.via_track if rules else self.sp.max_need) + web
            collision = piece.distance(pt) < diameter / 2 + via_gap
            if not collision and link and layer == link[0]:
                gap = max(zone.clearance, rules.track_track if rules else self.sp.max_need) + web
                collision = piece.distance(line) < link[1] / 2 + gap
            if collision:
                self.rejected += 1
                return True
        return False
