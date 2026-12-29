# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""From a placed design to the plan of its copper: hand copper, capacitor links, thermal vias, routed tracks, widened supplies,
ground vias, and a check that the ground is one piece. The plan is plain data; kicad_side.py writes it into the board."""
from __future__ import annotations

import math

import numpy as np
from shapely.geometry import LineString, MultiPoint, Point, Polygon, box
from shapely.ops import unary_union
from shapely.strtree import STRtree

from .design import DesignError, OTHER_SIDE, pieces, r3
from .maze import BLOCKED, Router
from .power import Power

OPTIONS = dict(grid=None,       # router grid in mm; None: 0.05 where a chip's pitch is under 0.64 mm, else 0.1
               back_cost=2.0,   # price of a mm on the back (it slots the ground plane) against one on the front
               stitch=4.0,      # spacing of the ground vias over free area, 0: none (they do little for the simulated harm)
               dense=1.0,       # .. and around the chips with bypass capacitors, where they do most
               power=(0,))      # how much the power copper made from the stated currents insists (power.py): the levels to try; none: ()
INSIST = (2, 1)         # the current paths are laid before the signals: less loss and shorter supply loops, but signals pushed to the back
VIA_MM, GROUND_VIAS, ROUNDS = 1.5, 3, 100       # price of a signal via in mm of front track; ground vias beside a ground pad; of the router
SNAP_MM = 0.05          # hand copper that misses its clearance by no more is moved or narrowed
LAYER = {"F": 0, "B": 1}
RELIEF_MM, SPOKE_MM = 0.25, 0.4     # thermal relief as kicad_side.py sets it, and copper beyond it for a spoke to end on
DENSE_MM = 3.0          # closer ground vias reach this far round a chip's pads
LINK_MM = 3.0           # a capacitor this near a chip's supply pin serves it
FINE_PITCH = 0.64
# When a net fails or ground is cut off, another price schedule often succeeds: (router options, factor on the price of the back)
SCHEDULES = (({}, 1.0), ({"history": 0.5}, 1.0),
             ({"history": 0.3, "full_rounds": 5}, 0.6), ({"history": 0.3, "full_rounds": 8}, 1.5), ({"history": 0.2, "full_rounds": 5}, 0.8))


def plan(board, design, log=print, before=None, schedules=2):
    """(plan, faults) of a placed design. before: an earlier plan, whose routes and ground vias stay wherever they still can.
    schedules: how many price schedules to try before the power copper insists less."""
    best, levels = None, {**OPTIONS, **design.OPT}["power"]
    for level in levels if INSIST[0] in levels else [*levels, None]:        # insisting is one variant of two: the other is there if it fails
        found = _plan(board, design, log, level, before, SCHEDULES[:schedules] if level else SCHEDULES[:max(1, 2 * schedules - 1)])
        if best is None or len(found[1]) < len(best[1]):
            best = found
        if not best[1]:
            break
        for fault in found[1][:6] if level is not None else ():
            log(f"  power copper at level {level}: {fault}")
    return best


def _plan(board, design, log, level, before, schedules):
    c = _Copper(board, design, log)
    c.go_on(before)
    c.hand_copper()
    power = Power(c, level) if level is not None else None
    if power:
        power.draw()
    else:
        c.capacitor_links()
    c.thermal_vias()
    c.pours()
    r = c.router()
    drawn = list(c.tracks), list(c.vias), list(c.areas), list(c.faults)
    best = None
    for options, back in schedules:
        c.tracks, c.vias, c.areas, c.faults = map(list, drawn)
        failed = c.route(r, options, back)
        if power:
            power.grow()
        c.widen()
        if c.ground:
            if c.opt["stitch"]:
                c.stitch()
            c.join_ground()
        if best is None or len(c.faults) < len(best[1]):
            best = c.result(), c.faults
        if len(c.faults) == len(drawn[3]) or failed and all(f.walled for f in failed):      # no schedule opens a wall
            break
    return best


def chips_with_bypass(board):
    """Chips with a bypass capacitor beside one of their pins."""
    out, pads = set(), [(p, q["net"], layer, g) for p, q, c in board.pads() if not q["drill"] for layer, g in c.items()]
    for p, net, layer, g in pads:
        if p.ref[:1] == "C" and p.two_pads and net != board.ground and any(q["net"] == board.ground for q in p.pads):
            out |= {o.ref for o, n, k, h in pads if len(o.pads) > 3 and n == net and k == layer and h.distance(g) <= LINK_MM}
    return out


def pitch(part):
    """Median distance from a pad to its nearest neighbour, None for small parts."""
    xy = np.array([(q["x"], q["y"]) for q in part.pads if q["shape"] and not q["drill"]])
    if len(xy) < 6:
        return None
    d = np.hypot(*(xy[:, None] - xy[None]).transpose(2, 0, 1))
    d[d < 0.1] = np.inf
    return float(np.median(d.min(1)))


def _box_or_polygon(shape, at=lambda t: t):
    if hasattr(shape, "area"):
        return shape
    if len(shape) == 4 and not hasattr(shape[0], "__len__"):
        return box(*shape)
    return Polygon([at(t) for t in shape])


def check_hand(board, design, log=lambda *_: None):
    """Faults of the copper drawn by hand, before anything is routed."""
    c = _Copper(board, design, log)
    c.hand_copper()
    c.pours()
    return c.faults


class _Copper:
    def __init__(self, board, design, log):
        unknown = set(design.OPT) - set(OPTIONS)
        if unknown:
            raise DesignError(f"OPT: unknown {', '.join(sorted(unknown))}; known: {', '.join(OPTIONS)}")
        self.b, self.d, self.log, self.opt = board, design, log, {**OPTIONS, **design.OPT}
        rules, self.ground = board.rules, board.ground
        self.rules, self.edge = rules, board.edge
        self.clear = max([n["clr"] for n in board.nets.values()] + [rules["clr"]])
        base = board.nets[self.ground] if self.ground else next(iter(board.nets.values()))
        self.via, self.drill = max(base["via"], rules["via"]), max(base["drill"], rules["drill"])
        self.hole_gap = max(rules["hole"], self.clear)      # copper to an unplated hole's edge
        # A via's hole keeps the hole rule to foreign copper: a small ring is not enough for that, so the via counts as larger
        self.reach = max(self.via / 2, self.drill / 2 + rules["hole"] - self.clear)
        self.live = board.routable()
        for table in ("WIDTH", "FAT", "ONLY", "FIRST", "REDO"):
            for n in getattr(design, table):
                self._known(n, table)
        self.widths = {n: design.WIDTH.get(n, board.nets[n]["width"]) for n in self.live}
        self.neck = max(rules["width"], min([0.2, *self.widths.values()]))
        fine = min([v for v in map(pitch, board.placed()) if v] or [1.0])
        self.grid = self.opt["grid"] or (0.05 if fine < FINE_PITCH else 0.1)
        self.no_vias = [k["poly"] for k in board.keepouts if k["vias"]]
        self.tracks, self.vias, self.faults, self.stitches = [], [], [], set()
        self.hand = []                                      # (net, layers, shape, centre-line shape for the router)
        self.before, self.changed = None, set()
        self.dear, self.moats = [], []                      # (shape, layer): tracks here cost as much as on the back; (layer, shape): the ground pours end here
        self.apart = set()                                  # ground pads joined by their own track, not by the plane
        self.inside = board.area.buffer(-self.edge)
        self.areas = []                                     # (net, layer, shape, options) of the pours
        self.pads = [(p, q, layer, g) for p, q, copper in board.pads() for layer, g in copper.items()]
        self.pad_tree = STRtree([g for *_, g in self.pads])
        self.drills = [(p.centre(q), q["drill"] / 2, q["np"]) for p in board.placed() for q in p.pads if q["drill"]]

    def _known(self, net, table):
        if net not in self.b.nets:
            raise DesignError(f"{table}: no net {net!r}")

    # -- going on ------------------------------------------------------------------------------------

    def tables(self):
        """What of the design asks for a net's rerouting when it changes."""
        return dict(width=self.widths, only=self.d.ONLY, first=sorted(self.d.FIRST))

    def go_on(self, before):
        """Take over an earlier plan; the nets whose settings changed since are rerouted in full."""
        if before is None:
            return
        if "paths" not in before or before["grid"] != self.grid:
            raise DesignError("the earlier plan cannot be gone on from (made by an older kit, or on another router grid): build in full")
        old, new = before["tables"], self.tables()
        self.before = before
        self.changed = {n for n in self.live if old["width"].get(n) != new["width"].get(n) or old["only"].get(n) != new["only"].get(n)}
        self.changed |= {*self.d.REDO, *(set(new["first"]) - set(old["first"]))}

    def _at(self, t):
        return self.b.pin(t) if isinstance(t, str) else (r3(t[0]), r3(t[1]))

    # -- copper drawn by the designer or by rule ------------------------------------------------------------------

    def hand_copper(self):
        for net, layer, width, *pts in self.d.TRACKS:
            self._known(net, "TRACKS")
            if len(pts) == 1 and not isinstance(pts[0], str):
                pts = pts[0]
            width, pts = self._snapped(net, layer, width, [self._at(t) for t in pts], [not isinstance(t, str) for t in pts])
            what = f"track {pts[0]}..{pts[-1]}"
            self._clash(LineString(pts).buffer(width / 2), net, layer, what)
            if any(k["tracks"] and layer in k["layers"] and k["poly"].distance(LineString(pts)) < width / 2 for k in self.b.keepouts):
                self.faults.append(f"{what} ({net}, {layer}) is in an area without tracks")
            self._add_track(net, layer, width, pts)
        for v in self.d.VIAS:
            self._known(v[0], "VIAS")
            _, ((x, y),) = self._snapped(v[0], "FB", 2 * self.reach, [self._at(v[1]) if len(v) == 2 else (r3(v[1]), r3(v[2]))], [True])
            for layer in "FB":
                self._clash(Point(x, y).buffer(self.reach), v[0], layer, f"via ({x},{y})")
            if any(g.distance(Point(x, y)) < self.via / 2 for g in self.no_vias):
                self.faults.append(f"via ({x},{y}) ({v[0]}) is in an area without vias")
            elif not self._holes_apart(Point(x, y)):
                self.faults.append(f"via ({x},{y}) ({v[0]}) is too near a hole or the board's edge")
            self._add_via(v[0], x, y)
        for i, (n, layers, g, _) in enumerate(self.hand):
            for m, others, h, _ in self.hand[:i]:
                if m != n and set(layers) & set(others) and g.distance(h) < self.clear - 0.003:
                    c = g.centroid
                    self.faults.append(f"hand copper of {n} and {m} only {g.distance(h):.2f} mm apart near ({c.x:.1f},{c.y:.1f})")

    def _snapped(self, net, layers, width, pts, loose):
        """(width, points) of hand copper; what misses a clearance by SNAP_MM or less is shifted (its `loose` points) or made narrower."""
        def miss(pts, width):
            g = (LineString(pts) if len(pts) > 1 else Point(pts[0])).buffer(width / 2)
            near = [self.pads[i][3].distance(g) for i in self.pad_tree.query(g, "dwithin", self.clear) if self.pads[i][2] in layers and self.pads[i][1]["net"] != net]
            near += [h.distance(g) for n, on, h, _ in self.hand if n != net and set(on) & set(layers)]
            near += [c.distance(g) - r - self.hole_gap + self.clear for c, r, bare in self.drills if bare]
            return max(self.clear - min(near, default=9.0), 0.0 if self.inside.covers(g) else self.edge - g.distance(self.b.area.boundary))
        first = miss(pts, width)
        if not 0.002 < first <= SNAP_MM + 0.002:
            return width, pts
        ring = sorted(((x, y) for x in np.arange(-8, 9) * 0.01 for y in np.arange(-8, 9) * 0.01), key=lambda t: math.hypot(*t))
        for dx, dy in ring if any(loose) else ():
            new = [(r3(x + dx), r3(y + dy)) if free else (x, y) for (x, y), free in zip(pts, loose)]
            if miss(new, width) < 0.001:
                self.log(f"note: copper of {net} at {pts[0]} snapped by ({dx:.2f},{dy:.2f}) mm to keep its clearance")
                return width, new
        thin = r3(width - 2 * first - 0.002)
        if len(pts) > 1 and thin >= self.rules["width"] and miss(pts, thin) < 0.003:
            self.log(f"note: track of {net} from {pts[0]} narrowed from {width} to {thin} mm to keep its clearance")
            return thin, pts
        return width, pts

    def _add_track(self, net, layer, width, pts):
        self.tracks.append((net, layer, r3(width), pts))
        self.hand.append((net, layer, LineString(pts).buffer(width / 2), LineString(pts).buffer(self.grid * 0.75)))

    def _add_via(self, net, x, y):
        self.vias.append((net, r3(x), r3(y)))
        self.hand.append((net, "FB", Point(x, y).buffer(self.reach), Point(x, y).buffer(self.grid)))

    def _clash(self, shape, net, layer, what):
        for i in self.pad_tree.query(shape, "dwithin", self.clear - 0.003):
            p, q, on, g = self.pads[i]
            if on == layer and q["net"] != net:
                self.faults.append(f"{what} ({net}, {layer}) is {g.distance(shape):.2f} mm from {p.ref}.{q['num']} ({q['net'] or 'no net'}); needs {self.clear}")
        if not self.inside.buffer(0.003).covers(shape):
            self.faults.append(f"{what} ({net}, {layer}) is closer than {self.edge} mm to the board's edge or a cut-out")
        if any(bare and c.distance(shape) < r + self.hole_gap - 0.003 for c, r, bare in self.drills):
            self.faults.append(f"{what} ({net}, {layer}) is too near an unplated hole")

    def _free(self, shape, net, layers):
        """True where new copper of `net` keeps its clearance from pads and from the copper so far."""
        for i in self.pad_tree.query(shape, "dwithin", self.clear):
            if self.pads[i][2] in layers and self.pads[i][1]["net"] != net:
                return False
        if not self.inside.covers(shape) or any(bare and c.distance(shape) < r + self.hole_gap for c, r, bare in self.drills):
            return False
        if any(k["tracks"] and set(k["layers"]) & set(layers) and k["poly"].intersects(shape) for k in self.b.keepouts):
            return False
        return not any(n != net and set(on) & set(layers) and g.distance(shape) < self.clear for n, on, g, _ in self.hand)

    def capacitor_links(self):
        """The direct link from each bypass capacitor to the chip pins it serves goes in before anything can run between them."""
        chips = [t for t in self.pads if len(t[0].pads) > 3 and t[1]["net"] and not t[1]["drill"]]
        count = 0
        for p in self.b.placed():
            if p.ref[:1] != "C" or not p.two_pads:
                continue
            mine = [t for t in self.pads if t[0] is p]
            supply = [t for t in mine if t[1]["net"] != self.ground]
            if len(supply) != 1 or len(mine) != 2:
                continue
            _, q, layer, g = supply[0]
            served = min((t for t in chips if t[1]["net"] == q["net"] and t[2] == layer), key=lambda t: t[3].distance(g), default=None)
            if served is None or served[3].distance(g) > LINK_MM:
                continue
            for _, q, layer, g in mine:
                if f"{p.ref}.{q['num']}" in self.apart:
                    continue
                pins = [t for t in chips if t[0] is served[0] and t[1]["net"] == q["net"] and t[2] == layer and t[3].distance(g) <= LINK_MM]
                for t in sorted(pins, key=lambda t: t[3].distance(g))[:2]:
                    count += self._link(q["net"], layer, g, t[3])
        self.log(f"{count} direct capacitor-to-chip links")

    def _link(self, net, layer, a, b):
        (ax, ay), (bx, by) = (a.centroid.coords[0], b.centroid.coords[0])
        x0, y0, x1, y1 = a.bounds
        c = b.minimum_rotated_rectangle.exterior.coords
        widest = max(self.neck, min(0.6, math.dist(c[0], c[1]), math.dist(c[1], c[2]), x1 - x0, y1 - y0))
        dx, dy = bx - ax, by - ay
        m = min(abs(dx), abs(dy))
        sx, sy = math.copysign(m, dx), math.copysign(m, dy)
        for width in dict.fromkeys((widest, (widest + self.neck) / 2, self.neck)):
            for bend in ((bx - sx, by - sy), (ax + sx, ay + sy)):
                pts = [(r3(x), r3(y)) for x, y in ((ax, ay), bend, (bx, by))]
                pts = [t for i, t in enumerate(pts) if not i or t != pts[i - 1]]
                if len(pts) > 1 and self._free(LineString(pts).buffer(width / 2), net, layer):
                    self._add_track(net, layer, width, pts)
                    return 1
        return 0

    def thermal_vias(self):
        """A 1 mm grid of ground vias, at least two where they fit, inside exposed ground pads: those between the other pads of their part. Vias in the pads of a
        capacitor or a tab would drain the solder of its joint."""
        r = self.via / 2
        for p, q, _, g in self.pads:
            x0, y0, x1, y1 = g.bounds
            others = MultiPoint([p.centre(o) for o in p.pads if o["num"] != q["num"]]).convex_hull
            if not others.contains(g.centroid):
                continue
            if q["net"] != self.ground or not self.ground or q["drill"] or min(x1 - x0, y1 - y0) < max(0.8, self.via + 0.05) or g.area < 1.0:
                continue
            room = [x1 - x0 - self.via, y1 - y0 - self.via]
            nx, ny = (max(int(m) + 1, 2 if m - 0.1 > self.drill + self.rules["h2h"] else 1) for m in room)
            dx, dy = (min(1.0, (m - 0.1) / max(n - 1, 1)) for m, n in zip(room, (nx, ny)))
            for i in range(nx):
                for j in range(ny):
                    x, y = (x0 + x1) / 2 + dx * (i - (nx - 1) / 2), (y0 + y1) / 2 + dy * (j - (ny - 1) / 2)
                    c = Point(x, y)
                    if (g.contains(c.buffer(r)) and self._holes_apart(c) and self._free(c.buffer(self.reach), self.ground, "FB")
                            and all(math.hypot(v[1] - x, v[2] - y) > self.drill + self.rules["h2h"] for v in self.vias)):
                        self._add_via(self.ground, x, y)

    def _holes_apart(self, c, extra=0.0):
        """Hole-to-hole distance to every drilled pad, copper clearance to the unplated ones, to the edge and every cut-out, and outside
        every area without vias."""
        if not self.b.area.contains(c) or self.b.area.boundary.distance(c) < self.edge + self.via / 2 + 0.01:     # 0.01: arcs come as chords
            return False
        return not any(g.distance(c) < self.via / 2 + extra for g in self.no_vias) and all(h.distance(c) >= r + extra + (max(self.hole_gap + self.via / 2, self.rules["h2h"] + self.drill / 2) if bare else self.rules["h2h"] + self.drill / 2)
                   for h, r, bare in self.drills)

    def pours(self):
        for i, (net, layer, shape, *options) in enumerate(self.d.POURS):
            self._known(net, "POURS")
            k = {"prio": 10 + i, **(options[0] if options else {})}
            shape = _box_or_polygon(shape, self._at)
            if not shape.is_valid:
                self.faults.append(f"pour {net}: its outline crosses itself")
                shape = shape.buffer(0)
            shape = unary_union([shape, *(self._spokes(g) for _, q, on, g in self.pads if q["drill"] and q["net"] == net and on == layer and g.intersects(shape))])
            for g in pieces(shape.intersection(self.b.area.buffer(-self.edge))):
                if g.geom_type == "Polygon" and not g.is_empty:
                    self.areas.append((net, layer, g, k))

    @staticmethod
    def _spokes(pad):
        """A pour that only grazes a through-hole pad leaves its thermal spokes nothing to end on: it goes all the way round."""
        return pad.buffer(RELIEF_MM + SPOKE_MM)

    def _filled(self, index):
        """What is left of a pour beside foreign pads, hand copper and the earlier pours."""
        net, layer, g, _ = self.areas[index]
        gap = self.clear + 0.05
        foreign = [self.pads[i][3] for i in self.pad_tree.query(g, "dwithin", gap) if self.pads[i][2] == layer and self.pads[i][1]["net"] != net]
        foreign += [h for n, on, h, _ in self.hand if n != net and layer in on]
        foreign += [h for n, on, h, _ in self.areas[:index] if n != net and on == layer]
        return [x for x in pieces(g.difference(unary_union([h.buffer(gap) for h in foreign])).buffer(-0.13).buffer(0.13)) if not x.is_empty]

    # -- routing --------------------------------------------------------------------------------------------------

    def router(self):
        """The router with all fixed copper in it."""
        r = Router(self.b.area, self.grid, self.clear + 0.005, self.edge, 2 * self.reach, self.neck, set(self.widths.values()), VIA_MM)
        for k in self.b.keepouts:
            for layer in k["layers"] if k["tracks"] else ():
                r.keep_out(k["poly"], LAYER[layer])
            if k["vias"]:
                r.no_via(k["poly"], self.via / 2)
        for layer, shape in self.d.KEEP:
            r.keep_out(_box_or_polygon(shape), LAYER[layer])
            r.no_via(_box_or_polygon(shape), self.via / 2)
        for p, q, copper in self.b.pads():
            self._pad_to_router(r, p, q, copper)
        self._pinch(r)
        for shape, layer in self.dear:
            window, mask = r._within(shape, 0.0)
            r.price[layer][window][mask] = max(0.0, self.opt["back_cost"] - 1)
        for net, layers, g, core in self.hand:
            on = [LAYER[x] for x in layers]
            r.block(g, net, on)
            if net in self.live:
                r.terminal(g, net, on, "hand copper", core)
        for i, (net, layer, _, _) in enumerate(self.areas):
            left = self._filled(i)
            if not left:
                self.faults.append(f"pour {net} on {layer} has no free area")
            elif len(left) > 1:
                self.log(f"note: pour {net} on {layer} is cut into {len(left)} pieces by foreign copper, mm2: " + ", ".join(f"{g.area:.1f}" for g in left))
            for g in left:
                r.block(g, net, [LAYER[layer]])
                if net in self.live and net != self.ground:
                    r.terminal(g, net, [LAYER[layer]], f"pour {net}", g.buffer(-0.15), near=False)
        return r

    def route(self, r, options, back):
        """Route everything under one price schedule; returns the failures."""
        only = {n: LAYER[v] for n, v in self.d.ONLY.items()}
        first = {*self.d.FIRST, *self.b.crystal_nets()}
        found = r.run(self._tasks(r), self.widths, only, max(1.0, self.opt["back_cost"] * back), ROUNDS, self.log, first=first,
                      before=self.before and [(n, plane, [[tuple(c) for c in p] for p in ps]) for n, plane, ps in self.before["paths"]], changed=self.changed, **options)
        self.paths = found.paths
        for f in found.failed:
            if f.net != self.ground:                        # a ground pad may still be joined by the fill: join_ground looks
                names = " ".join(n for n in dict.fromkeys(f.names) if n != "hand copper")
                why = "walled in by fixed copper, pads or the edge at" if f.walled else "no room left; crowded near"
                self.faults.append(f"UNROUTED {f.net} [{names}]: {why} ({f.at[0]:.1f}, {f.at[1]:.1f})")
        length = {layer: sum(LineString(t[3]).length for t in found.tracks if t[1] == layer) for layer in "FB"}
        self.log(f"front {length['F']:.0f} mm, back {length['B']:.0f} mm of routed track, {len(found.vias)} vias")
        self.signal_vias = [v for v in found.vias if v[0] != self.ground]
        self.tracks += found.tracks
        self.vias += found.vias
        return found.failed

    def _pad_to_router(self, r, p, q, copper):
        net, centre = q["net"] if q["net"] in self.live else "", p.centre(q)
        if q["np"] or (not copper and q["drill"]):
            r.block(centre.buffer(q["drill"] / 2 + self.hole_gap - self.clear), "", (0, 1))
            return
        for layer, g in copper.items():
            r.block(g, net, [LAYER[layer]], q["clr"])
        if q["drill"]:
            r.no_via(centre.buffer(q["drill"] / 2), self.via / 2 + self.rules["h2h"])
        else:
            for g in copper.values():
                r.no_via(g, self.via / 2 + 0.02)
        if net and copper:
            # every pad is a terminal of its own, also those that share a number: KiCad wants each one reached
            r.terminal(next(iter(copper.values())), net, [LAYER[k] for k in copper], f"{p.ref}.{q['num']}")

    def _pinch(self, r):
        """Tracks leave neighbouring fine pads at the narrow width where the wide ones would not keep their clearance."""
        for p in self.b.placed():
            step = pitch(p)
            for w in r.widths[1:] if step else ():
                if w + self.clear + 0.01 > step:
                    for q in p.pads:
                        for layer, g in p.copper(q).items() if not q["drill"] else ():
                            r.pinch(g, LAYER[layer], w)

    def _tasks(self, r):
        """[(net, terminals, to the plane)]: each front ground piece to the plane, every other net as a tree."""
        groups = {}
        for k, t in enumerate(r.terminals):
            groups.setdefault(t.net, []).append(k)
        tasks = []
        for net, ks in groups.items():
            if net == self.ground:
                on_plane = {r.find(k) for k in ks if 1 in r.terminals[k].layers}
                tasks = [(net, [k], True) for k in ks if r.find(k) not in on_plane and r.terminals[k].name != "hand copper" and r.terminals[k].name not in self.apart] + tasks
            elif len({r.find(k) for k in ks}) > 1:
                tasks.append((net, ks, False))
        return tasks

    # -- after routing --------------------------------------------------------------------------------------------

    def widen(self):
        """FAT: a front pour hugging each named net's own copper. KiCad cuts it back around everything else. Not on the back,
        where it would only widen the slot in the ground."""
        for net, extra in self.d.FAT.items():
            own = [LineString(t[3]).buffer(t[2] / 2 + extra) for t in self.tracks if t[0] == net and t[1] == "F"]
            if not own:
                continue
            own += [g.buffer(min(extra, 0.4)) for _, q, layer, g in self.pads if q["net"] == net and layer == "F"]
            ground = [g.buffer(self.clear + 0.3) for _, q, layer, g in self.pads if q["net"] == self.ground and layer == "F"]
            ground += [Point(v[1], v[2]).buffer(self.via / 2 + self.clear) for v in self.vias if v[0] == self.ground]
            shape = unary_union(own).intersection(self.b.area.buffer(-self.edge)).difference(unary_union(ground))
            for g in pieces(shape.buffer(-0.15).buffer(0.15).simplify(0.02)):
                if g.area > 0.3:
                    self.areas.append((net, "F", Polygon(g.exterior), dict(prio=5, minw=0.2)))

    def _foreign(self, layer=None):
        """Copper of other nets than ground, on one layer or both."""
        on = (lambda x: True) if layer is None else (lambda x: x == layer)
        out = [g for _, q, x, g in self.pads if q["net"] != self.ground and on(x)]
        out += [LineString(t[3]).buffer(t[2] / 2) for t in self.tracks if t[0] != self.ground and on(t[1])]
        out += [Point(v[1], v[2]).buffer(self.reach) for v in self.vias if v[0] != self.ground]
        return out + [g for n, x, g, _ in self.areas if n != self.ground and on(x)]

    def stitch(self):
        """Ground vias beside every ground pad, beside every signal via (its return current changes layer there), closer under
        the DENSE parts, then over the free area."""
        r = self.via / 2
        copper = STRtree(self._foreign() + [k["poly"] for k in self.b.keepouts if k["vias"] or k["pour"]] + [g for _, g in self.moats])
        area = self.b.area.buffer(-(self.edge + r))
        placed, count, first = [(v[1], v[2]) for v in self.vias], [], len(self.vias)

        def add(x, y, spacing=0.0):
            c, d = Point(x, y), max(spacing, self.drill + self.rules["h2h"] + 0.01)
            if (area.contains(c) and not len(copper.query(c, "dwithin", self.reach + self.clear + 0.005)) and not len(self.pad_tree.query(c, "dwithin", r + 0.02))
                    and self._holes_apart(c, 0.005) and all((x - a) ** 2 + (y - b) ** 2 >= d * d for a, b in placed)):
                placed.append((x, y))
                self.vias.append((self.ground, r3(x), r3(y)))
                return 1
            return 0

        def beside(shape, wanted, reach, have=0):
            x0, y0, x1, y1 = shape.buffer(reach + r).bounds
            spots = sorted((shape.distance(Point(x, y)), x, y) for x in np.arange(x0, x1, 0.05) for y in np.arange(y0, y1, 0.05))
            for d, x, y in spots:
                if have >= wanted or d > r + reach:
                    break
                if d >= r + 0.02:
                    have += add(x, y)

        def over(x0, y0, x1, y1, step, spacing, near=None):
            for x in np.arange(x0, x1, step):
                for y in np.arange(y0, y1, step):
                    if near is None or near.contains(Point(x, y)):
                        add(x, y, spacing)
        for _, x, y in self.before["stitches"] if self.before else ():      # the earlier ones stay where they still may
            add(x, y)
        count.append(len(placed))
        before = [Point(v[1], v[2]) for v in self.vias if v[0] == self.ground]
        for p, q, _, g in self.pads:
            if q["net"] == self.ground and not q["drill"] and f"{p.ref}.{q['num']}" not in self.apart:
                beside(g, GROUND_VIAS, 0.35, sum(v.distance(g) < r + 0.4 for v in before))
        count.append(len(placed))
        for _, x, y in self.signal_vias:
            if not any(math.hypot(v[1] - x, v[2] - y) < 1.2 for v in self.vias if v[0] == self.ground):
                beside(Point(x, y).buffer(r), 1, 1.2)
        count.append(len(placed))
        for ref, spacing in {**dict.fromkeys(sorted(chips_with_bypass(self.b)), self.opt["dense"]), **self.d.DENSE}.items():
            if ref not in self.b.parts:
                raise DesignError(f"DENSE: no part {ref}")
            near = unary_union([p.place(g) for p in [self.b.parts[ref]] for q in p.pads for g in q["shape"].values()]).buffer(DENSE_MM)
            over(*near.bounds, 0.1, spacing, near)
        x0, y0, x1, y1 = area.bounds
        over(x0 + 0.05, y0 + 0.05, x1, y1, 0.25, self.opt["stitch"])
        count.append(len(placed))
        a, b, c = (n - m for m, n in zip(count, count[1:]))
        self.stitches = set(self.vias[first:])
        self.log(f"ground vias added: {a} beside pads, {b} beside signal vias, {c} over the area")

    def join_ground(self):
        """Find ground copper of either layer that is cut off from the main ground; tie it with a via where one fits, else name it."""
        r, fill = self.via / 2, {}
        inside = self.b.area.buffer(-self.edge)
        for layer in "FB":
            cut = [g.buffer(self.clear) for g in self._foreign(layer)]
            cut += [g.buffer(q["clr"]) for _, q, x, g in self.pads if x == layer and q["net"] != self.ground and q["clr"] > self.clear]
            cut += [k["poly"] for k in self.b.keepouts if k["pour"] and layer in k["layers"]]
            cut += [c.buffer(h + self.hole_gap) for c, h, bare in self.drills if bare] + [g for k, g in self.moats if k == layer]
            fill[layer] = pieces(inside.difference(unary_union(cut)).buffer(-0.1).buffer(0.1))
        areas = [(layer, g) for layer in "FB" for g in fill[layer]]
        first, trees = {"F": 0, "B": len(fill["F"])}, {k: STRtree(v) for k, v in fill.items()}
        parent = list(range(len(areas)))

        def find(a):
            while parent[a] != a:
                a = parent[a]
            return a

        def touching(layer, shape):
            return [first[layer] + int(i) for i in trees[layer].query(shape, "intersects")]
        links = [Point(v[1], v[2]).buffer(r) for v in self.vias if v[0] == self.ground]
        links += [p.centre(q).buffer(q["drill"] / 2 + 0.1) for p, q, _, _ in self.pads if q["net"] == self.ground and q["drill"]]
        for g in links:
            hit = touching("F", g) + touching("B", g)
            for a in hit[1:]:
                parent[find(a)] = find(hit[0])
        main = max(range(len(areas)), key=lambda i: areas[i][1].area)
        holds = {}                                          # islands that matter: with a ground pad or via in them
        for p, q, layer, g in self.pads:
            for i in touching(layer, g) if q["net"] == self.ground and f"{p.ref}.{q['num']}" not in self.apart else ():
                holds.setdefault(i, []).append(f"{p.ref}.{q['num']}")
        for g in links:
            for i in touching("F", g) + touching("B", g):
                holds.setdefault(i, [])
        added = 0
        for i in sorted(holds):
            if find(i) == find(main):
                continue
            layer, g = areas[i]
            across = OTHER_SIDE[layer]
            spot = next((s for k, h in enumerate(fill[across]) if find(first[across] + k) == find(main)
                         for s in [self._via_spot(g.intersection(h).buffer(-r))] if s), None)
            if spot:
                self.vias.append((self.ground, r3(spot[0]), r3(spot[1])))
                parent[find(i)] = find(main)
                added += 1
            elif holds[i] or any(g.intersects(Point(v[1], v[2])) for v in self.vias if v[0] == self.ground and v not in self.stitches):
                c = g.representative_point()
                self.faults.append(f"GROUND ISLAND on {layer}, {g.area:.1f} mm2 at ({c.x:.1f}, {c.y:.1f}), holds {' '.join(holds[i][:5]) or 'only vias'}: "
                                   "cut off by foreign copper around it; open a gap or move a crossing")
        def idle(v):
            """A stitching via that ended up joining only cut-off copper would count as unconnected."""
            hit = touching("F", Point(v[1], v[2]).buffer(r)) + touching("B", Point(v[1], v[2]).buffer(r)) if v in self.stitches else ()
            return v in self.stitches and all(find(i) != find(main) for i in hit)
        self.vias = [v for v in self.vias if not idle(v)]
        if added:
            self.log(f"{added} ground vias added to tie cut-off ground areas")

    def _via_spot(self, shape):
        if shape.is_empty:
            return None
        x0, y0, x1, y1 = shape.bounds
        for x in np.arange(x0, x1 + 0.01, 0.1):
            for y in np.arange(y0, y1 + 0.01, 0.1):
                c = Point(x, y)
                if (shape.contains(c) and not len(self.pad_tree.query(c, "dwithin", self.via / 2 + 0.02)) and self._holes_apart(c)
                        and all(math.hypot(v[1] - x, v[2] - y) > self.drill + self.rules["h2h"] for v in self.vias)):
                    return x, y
        return None

    def result(self):
        def zone(net, layer, shape, prio, clr=self.clear, minw=0.25, pads="mixed"):
            return dict(net=net, layer=layer, poly=[list(c) for c in shape.exterior.coords[:-1]], prio=prio, clr=clr, minw=minw, pads=pads)
        pours = [zone(net, layer, g, **k) for net, layer, g, k in self.areas]
        if self.ground:
            pours += [zone(self.ground, layer, g, 0, minw=0.2) for layer in "BF" for g in pieces(self.b.area.buffer(-self.edge))]
        return dict(moats=[dict(layer=k, poly=[list(c) for c in g.exterior.coords[:-1]]) for k, g in self.moats], place={p.ref: p.pose for p in self.b.placed() if not p.locked}, tracks=self.tracks,
                    vias=[(n, x, y, self.via, self.drill) for n, x, y in self.vias], pours=pours, labels=self.d.LABELS, texts=self.d.TEXTS,
                    paths=self.paths, stitches=sorted(self.stitches & set(self.vias)), grid=self.grid, tables=self.tables())
