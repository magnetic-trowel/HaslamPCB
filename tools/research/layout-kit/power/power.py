# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Power copper from intent: who carries how much from where to where, what serves what, what is quiet. No geometry is asked for.

copper.plan() calls Power(copper, gave_way) before anything is routed: the current paths go first, as wide as the pads they join, then ground
lanes, quiet grounds and quiet feeds. Where a pin then finds no way, the piece of this copper nearest to it gives way (first to the width its
current needs, then altogether) and everything is planned again. When the signals are in, grow() widens the current paths into the room left.

Tables of the design file it reads (place.py writes them from the intent file):
  CARRIES = {net: {'J1.1': 0.7, 'U1.3': -0.7}}   amperes into the net at each pad; default: loads.json beside the board
  SERVES  = {'C3': 'U1.10'}                      this capacitor serves this pin
  QUIET   = ['U2']                               chips without a clock on a noisy supply: own thin branch from the net's source
"""
from __future__ import annotations

import json
import math
from collections import Counter, defaultdict

from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from haslam.physics.width import trace_width

from .design import DesignError, pieces, r3

COPPER_MM, RISE_K = 0.035, 10.0
FIRST_K = 1.0           # a current that warms a track of its net class by less than this has no claim to go before the signals
QUIET_MM = 6.0          # a filter capacitor this near its pin gets its ground from the chip
LANE_MM = 6.0           # a bypass capacitor this near its chip gets a ground lane to the chip's ground pin
EXIT_MM = 0.6            # a signal pin's way out that current paths and ground lanes leave open: room for a turn or a via
NEAR_MM = 2.0            # copper this near a pin without a way is what walls it in
PARTS = ("want", "paths", "grow", "strips", "switch", "quiet", "feed", "under", "lanes", "wide")      # power_off of copper.OPTIONS leaves some out


def currents(board, design):
    """{net: {pad: A}} without ground."""
    table = dict(design.CARRIES)
    beside = board.path.parent / "loads.json" if board.path else None
    if not table and beside and beside.exists():
        table = json.loads(beside.read_text(encoding="utf-8"))
    for net, pads in table.items():
        if net not in board.nets:
            raise DesignError(f"CARRIES: no net {net!r}")
        for p in pads:
            board.pin(p)
    return {n: {p: float(a) for p, a in v.items() if a} for n, v in table.items() if n != board.ground and any(v.values())}


def carried(board, amps, chain, net=None):
    """`carries: 2A J1 > F1 > U1` as a CARRIES table: between two parts of the chain the current uses the net they share."""
    out = {}

    def add(n, ref, a):
        pads = list(dict.fromkeys(q["num"] for q in board.parts[ref].pads if q["net"] == n))
        for k in pads:
            t = out.setdefault(n, {})
            t[f"{ref}.{k}"] = t.get(f"{ref}.{k}", 0) + a / len(pads)
    for a, b in zip(chain, chain[1:]):
        shared = [q["net"] for q in board.parts[a].pads if q["net"] and q["net"] != board.ground and any(o["net"] == q["net"] for o in board.parts[b].pads)]
        shared = [n for n in shared if n == net] or shared
        if not shared:
            raise DesignError(f"carries: {a} and {b} share no net")
        n = min(dict.fromkeys(shared), key=lambda n: len(board.pins[n]))
        add(n, a, amps), add(n, b, -amps)
    return out


def _without_holes(g):
    """The polygon cut into pieces that overlap by a hair and have no holes: a pour's outline is a single ring."""
    holes = [h for h in g.interiors if min(h.bounds[2] - h.bounds[0], h.bounds[3] - h.bounds[1]) > 0.3]     # KiCad keeps clear of what is in a small one
    g = Polygon(g.exterior, holes)
    if not holes:
        return [g]
    x0, y0, x1, y1 = g.bounds
    x = Polygon(g.interiors[0]).centroid.x
    return [h for part in (box(x0 - 1, y0 - 1, x + 0.05, y1 + 1), box(x - 0.05, y0 - 1, x1 + 1, y1 + 1))
            for k in pieces(g.intersection(part)) if k.geom_type == "Polygon" and k.area > 0.05 for h in _without_holes(k)]


class Power:
    def __init__(self, copper, gave_way=None):
        self.c, self.b, self.d = copper, copper.b, copper.d
        self.gave_way = Counter(gave_way or {})
        self.items = []                                     # (kind, name), shape: what can give way
        self.on = set(PARTS) - set(copper.opt["power_off"])
        self.ground = self.b.ground
        self.amps = {n: v for n, v in currents(self.b, self.d).items() if n in copper.live and n not in self.d.SKIP}
        self.total = {n: max(sum(a for a in v.values() if a > 0), -sum(a for a in v.values() if a < 0)) for n, v in self.amps.items()}
        self.quiet = [r for r in self.d.QUIET if r in self.b.parts]
        self.serves = {c: p for c, p in self.d.SERVES.items() if c in self.b.parts and p.split(".")[0] in self.b.parts}
        self.chips = [r for r in dict.fromkeys(p.split(".")[0] for c, p in self.serves.items() if self._net(p) not in (None, self.ground) and self._supply(self._net(p)))
                      if r not in self.quiet and self.b.parts[r].ref[:1] not in "JPXY"]
        self.converters = {p.split(".")[0] for n in self.b.pins if self._switching(n) for p in self.b.pins[n]}
        self.wires = self._airwires()
        self.left_out = set()
        self.moats, self.branches, self.paths, self.under, self.sheets, self.links = [], [], defaultdict(list), [], set(), []
        self._widths()

    def _net(self, pin):
        ref, _, n = pin.partition(".")
        return next((q["net"] for q in self.b.parts[ref].pads if q["num"] == n), None)

    def _supply(self, net):
        """A net that feeds chips, unlike a filtered signal: it carries a stated current, or bypass capacitors serve two chips on it."""
        return net in self.amps

    def _switching(self, net):
        """An inductor's net without a capacitor to ground swings with every cycle: its copper is an antenna, so it stays compact."""
        refs = {p.split(".")[0] for p in self.b.pins[net]}
        if not any(r[:1] == "L" and r[1:].isdigit() for r in refs):
            return False
        return not any(r[:1] == "C" and self.b.parts[r].two_pads and any(q["net"] == self.ground for q in self.b.parts[r].pads) for r in refs)

    def _airwires(self):
        """The shortest tree of straight lines between the pads of each signal: where it will want to run."""
        out, pads = [], defaultdict(list)
        for p, q, layer, g in self.c.pads:
            if q["net"] in self.c.live and q["net"] not in self.amps and q["net"] != self.ground:
                pads[q["net"]].append(g.centroid.coords[0])
        for spots in pads.values():
            tree, rest = [spots[0]], list(dict.fromkeys(spots[1:]))
            while rest:
                a, b = min(((a, b) for a in tree for b in rest), key=lambda t: math.dist(*t))
                if a != b:
                    out.append(LineString([a, b]))
                tree.append(b)
                rest.remove(b)
        return out

    # -- widths ---------------------------------------------------------------------------------------------------

    def _widths(self):
        """need: what heating asks for. want: the width of the pads the current comes from, which is where copper is best spent
        (docs/topics/physics/power-copper.md, 3), shared between nets in proportion to their currents (least loss for the area)."""
        self.need, self.want = {}, {}
        feed = self.feed = {n: self._feed(n) for n in self.amps}
        most = max(self.total.values(), default=0)
        for n, a in self.total.items():
            wide = self.b.nets[n]["width"]
            self.need[n] = max(wide, trace_width(a, COPPER_MM, RISE_K))
            self.want[n] = max(self.need[n], min(feed[n], max(feed.values()) * a / most))
            if self._switching(n):
                self.want[n] = max(self.need[n], min(feed[n], 2 * self.need[n]))
        for n in self.need:
            self.need[n], self.want[n] = (math.floor(v * 20 + 0.5) / 20 for v in (self.need[n], self.want[n]))
            if n not in self.d.WIDTH:
                self.c.widths[n] = self.need[n]

    def _feed(self, net):
        """Width of the widest pad that current passes on this net."""
        return max(self._pad_width(p.split(".")[0], net) for p in self.amps[net])

    def _pad_width(self, ref, net):
        boxes = [unary_union(list(q["shape"].values())).bounds for q in self.b.parts[ref].pads if q["net"] == net and q["shape"]]
        return max((min(x1 - x0, y1 - y0) for x0, y0, x1, y1 in boxes), default=0)

    # -- before the signals ---------------------------------------------------------------------------------------

    def draw(self):
        c = self.c
        filters = [f for f in self._filters() if not self.gave_way["quiet", f[0]]] if "quiet" in self.on else []
        c.apart |= {f"{cap}.{cold[1]['num']}" for cap, _, cold in filters}
        c.capacitor_links()
        self.links = list(c.tracks)
        if "strips" in self.on:
            self.ground_strips()
        if "switch" in self.on:
            self.switch_sheets()
        if "under" in self.on:
            self.reserve_under()
        if "paths" in self.on:
            self.lay_paths()
        if "lanes" in self.on:
            self.ground_lanes()
        self.quiet_grounds(filters)
        if "feed" in self.on:
            self.feed_quiet()
        c.log("current paths: " + ", ".join(f"{n} {a:g} A {self.need[n]:g}/{self.want[n]:g} mm{'' if n in self.paths else ' (not first)'}" for n, a in self.total.items()))

    def _lay(self, tag, tracks):
        for net, layer, w, pts in tracks:
            self.c._add_track(net, layer, w, pts)
            self.items.append((tag, LineString(pts).buffer(w / 2)))

    def _dive(self, tag, via):
        self.c._add_via(*via)
        self.c.signal_vias.append(via)
        self.items.append((tag, Point(via[1], via[2]).buffer(self.c.via / 2)))

    def make_way(self, spots):
        """What stands nearest to each pin without a way gives way; False if nothing is left to give."""
        found = set()
        for x, y in spots:
            near = sorted((round(g.distance(Point(x, y)), 2), tag) for tag, g in self.items)
            found |= {tag for d, tag in near if d <= NEAR_MM and d <= near[0][0] + 0.05}
        if not found:
            found = {tag for tag, _ in self.items if tag[0] in ("path", "grow")}
        self.gave_way.update(found)
        return found

    def _router(self, widths, lane=True):
        """The router with everything fixed so far; wide tracks leave each foreign pad a lane for one signal."""
        c = self.c
        keep, c.widths = c.widths, dict.fromkeys(c.widths, c.neck) | {f"#{w}": w for w in widths}
        faults = list(c.faults)
        try:
            r = c.router()
        finally:
            c.widths, c.faults = keep, faults
        if lane:
            channel = c.neck + c.clear
            # a signal cut off on the front dives under: two vias and a slot in the ground plane. Who crosses its way pays for that.
            band = 3 * r.grid
            for wire in self.wires:
                window, mask = r._within(wire, band / 2)
                r.price[0][window][mask] += 2 * c.opt["via_mm"] / band
            for net, layer, strip in self._exits():
                for w in r.widths:
                    window, mask = r._within(strip, w / 2 + c.clear)
                    r._claim(r.own[w][layer][window], mask, r.number(net))
            for p, q, _, g in c.pads:
                layer = 0 if _ == "F" else 1
                if q["net"] in c.live and q["net"] != self.ground:
                    for w in r.widths[1:]:
                        window, mask = r._within(g, w / 2 + c.clear + channel)
                        r._claim(r.own[w][layer][window], mask, r.number(q["net"]))
        return r

    def _exits(self):
        """[(net, layer, shape)]: each signal pin of a chip keeps its way straight out for one track."""
        c, out = self.c, []
        for p, q, layer, g in c.pads:
            if len(p.pads) < 4 or q["drill"] or not q["net"] or q["net"] not in c.live or q["net"] == self.ground:
                continue
            x, y = g.centroid.coords[0]
            x0, y0, x1, y1 = p.body().bounds
            _, dx, dy = min((x - x0, -1, 0), (x1 - x, 1, 0), (y - y0, 0, -1), (y1 - y, 0, 1))
            far = max(g.bounds[2] - g.bounds[0], g.bounds[3] - g.bounds[1]) / 2 + EXIT_MM
            out.append((q["net"], "FB".index(layer), LineString([(x, y), (x + dx * far, y + dy * far)]).buffer(c.neck / 2)))
            if q["net"] in self.amps and self._is_quiet(f"{p.ref}.{q['num']}"):       # its own feed may have to come through the back
                far += c.via / 2 + 0.05 - EXIT_MM
                out.append((q["net"], "FB".index(layer), Point(x + dx * far, y + dy * far).buffer(c.via / 2)))
        return out

    def _run(self, r, tasks, widths, first=()):
        return r.run(tasks, widths, {n: 0 for n, *_ in tasks}, self.c.opt["back_cost"], 40, lambda *_: None, first=first)

    def _terminals(self, r):
        out = defaultdict(list)
        for k, t in enumerate(r.terminals):
            out[t.name].append(k)
        return out

    def _is_quiet(self, pad):
        net = self._net(pad) if "." in pad else None
        if abs(self.amps.get(net, {}).get(pad, 0)) > 0.05 * self.total.get(net, 1):     # a load switch has no clock either, yet passes the current
            return False
        return pad.split(".")[0] in self.quiet or self.serves.get(pad.split(".")[0], "").split(".")[0] in self.quiet

    def _tasks(self, r, nets):
        at, tasks = self._terminals(r), []
        for n in nets:
            pads = [p for p in self.amps[n] if not self._is_quiet(p)]
            pads += [f"{ref}.{q['num']}" for ref, pin in self.serves.items() if pin in self.amps[n] and not self._is_quiet(ref) for q in self.b.parts[ref].pads if q["net"] == n]
            ks = [k for p in dict.fromkeys(pads) if (n, p) not in self.left_out for k in at[p] if 0 in r.terminals[k].layers]
            hand = [k for k, t in enumerate(r.terminals) if t.net == n and t.name == "hand copper" and r.find(k) in {r.find(j) for j in ks}]
            if len({r.find(k) for k in ks}) > 1:
                tasks.append((n, ks + hand, False))
        return tasks

    def _claims(self, net):
        """A track of its net class would get warm: wide copper is worth the room it takes from signals and from the front ground."""
        return trace_width(self.total[net], COPPER_MM, FIRST_K) > self.b.nets[net]["width"]

    def lay_paths(self):
        """All current paths negotiate with each other, first on the front; one that fails tries narrower, at last it is left to the common round."""
        c = self.c
        width = {n: self.need[n] if self.gave_way["path", n] or "want" not in self.on else self.want[n] for n in sorted(self.amps, key=lambda n: -self.total[n]) 
                 if self.gave_way["path", n] < 2 and self._claims(n)}
        todo = list(width)
        if not todo:
            return
        for _ in range(8):
            r = self._router({*width.values()})
            tasks = self._tasks(r, todo)
            found = r.run(tasks, width, {}, c.opt["back_cost"], 40, lambda *_: None)
            failed = {f.net for f in found.failed}
            good = {n for n, *_ in tasks} - failed
            # narrower ones first find their way together with the good ones, unless this is the last try
            again = [n for n in failed if width[n] > self.need[n] + 0.01]
            for n in again:
                width[n] = max(self.need[n], r3(width[n] / 1.5))
            # at its narrowest, a net leaves out the pins that find no way; the common round joins them
            stuck = {(f.net, name) for f in found.failed if f.net not in again for name in f.names if "." in name} - self.left_out
            self.left_out |= stuck
            if not again and not stuck:
                break
        for n in good:
            # where it dives under signals it is as narrow as heating allows: it slots the ground
            self._lay(("path", n), [(net, layer, w if layer == "F" else min(w, max(c.neck, trace_width(self.total[n], COPPER_MM, RISE_K))), pts) for net, layer, w, pts in found.tracks if net == n])
            for v in found.vias:
                if v[0] == n:
                    self._dive(("path", n), v)
        for n in set(width) - failed:
            self.paths[n] = [t for t in c.tracks if t[0] == n]

    # -- converters -----------------------------------------------------------------------------------------------

    def _sheet(self, a, b, net, shape):
        """The part of a shape on the front that is free for a net, if it still joins the pads a and b; else None."""
        c = self.c
        cut = [g.buffer(c.clear + 0.05) for _, q, layer, g in c.pads if layer == "F" and q["net"] != net]
        cut += [g.buffer(c.clear + 0.05) for n, on, g, _ in c.hand if n != net and "F" in on]
        cut += [g.buffer(c.clear + 0.05) for n, on, g, _ in c.areas if n != net and on == "F"]
        cut += [g.buffer(c.clear) for n, layer, g in self._exits() if n != net and layer == 0]
        cut += [k["poly"] for k in self.b.keepouts if (k["tracks"] or k["pour"]) and "F" in k["layers"]]
        cut += [center.buffer(r + c.hole_gap) for center, r, bare in c.drills if bare]
        free = shape.intersection(self.b.area.buffer(-c.edge)).difference(unary_union(cut)).buffer(-c.neck / 2).buffer(c.neck / 2)
        return next((g for g in pieces(free) if g.geom_type == "Polygon" and g.intersects(a) and g.intersects(b)), None)

    def _claim(self, tag, net, shape):
        self.c.areas += [(net, "F", g, dict(prio=None if net == self.ground else 60 + len(self.c.areas) + i, minw=0.2)) for i, g in enumerate(_without_holes(shape.simplify(0.01)))]
        self.items.append((tag, shape))

    def ground_strips(self):
        """The pulsed current of a converter returns from its capacitors' ground pads to its ground pin: the whole width between the two is
        ground, so no other net and no wide supply runs through it."""
        c, done = self.c, []
        for cap, pin in self.serves.items():
            chip = pin.split(".")[0]
            if chip not in self.converters or chip[0] in "JPXYL" or not self._supply(self._net(pin)) or self.gave_way["strip", cap] or not self.ground:
                continue
            a = next((t[3] for t in c.pads if t[0].ref == cap and t[1]["net"] == self.ground and t[2] == "F"), None)
            pins = [t[3] for t in c.pads if t[0].ref == chip and t[1]["net"] == self.ground and t[2] == "F"]
            if a is None or not pins:
                continue
            tries = (self._sheet(a, b, self.ground, unary_union([a, b]).convex_hull) for b in sorted(pins, key=a.distance) if a.distance(b) <= LANE_MM)
            shape = next((g for g in tries if g), None)
            if shape:
                self._claim(("strip", cap), self.ground, shape)
                self.under.append(shape)
                done.append(cap)
        c.log("ground strips of converters: " + (" ".join(done) or "none"))

    def switch_sheets(self):
        """The switch node from the chip's pin to the inductor's pad: as wide as wanted, opening to the pad's own width over that same length
        (current spreads no faster), and nothing beyond, for its area radiates."""
        c = self.c
        pads = {f"{p.ref}.{q['num']}": g for p, q, layer, g in c.pads if layer == "F"}
        for n in self.amps:
            coil = [p for p in self.amps[n] if p[0] == "L" and p in pads]
            if not coil or not self._switching(n) or self.gave_way["switch", n]:
                continue
            a, whole = pads[coil[0]], True
            reach = self._pad_width(coil[0].split(".")[0], n)
            for p in self.amps[n]:
                if p in pads and p != coil[0]:
                    b = pads[p]
                    line = LineString([b.centroid, a.centroid])
                    shape = self._sheet(a, b, n, unary_union([a, b]).convex_hull.intersection(unary_union([a.buffer(reach), b, line.buffer(self.want[n] / 2)])))
                    if shape:
                        self._claim(("switch", n), n, shape)
                    whole = whole and shape is not None
            if whole:
                self.sheets.add(n)
        if self.sheets:
            c.log("switch nodes as one sheet: " + " ".join(sorted(self.sheets)))

    # -- ground ---------------------------------------------------------------------------------------------------

    def reserve_under(self):
        """The return of a chip's supply current runs under it from the capacitor's ground pad to the chip's ground pin."""
        c = self.c
        for ref in self.chips:
            p = self.b.parts[ref]
            if not any(q["net"] == self.ground for q in p.pads):
                continue
            try:
                area = self.b.under(ref)
            except DesignError:                         # an exposed pad fills it
                continue
            side = p.pose[3]
            if min(area.bounds[2] - area.bounds[0], area.bounds[3] - area.bounds[1]) < 0.6 or side != "F":
                continue
            if any(n != self.ground and "F" in on and g.intersects(area) for n, on, g, _ in c.hand):
                continue
            if self.gave_way["under", ref] < 2:
                self.under.append(area)
            crossed = any(w.intersection(area).length > 0.5 * min(area.bounds[2] - area.bounds[0], area.bounds[3] - area.bounds[1]) for w in self.wires)
            if not self.gave_way["under", ref] and not crossed:
                c.areas.append((self.ground, "F", area, dict(prio=8)))
                self.items.append((("under", ref), area))
            elif self.gave_way["under", ref] < 2:
                c.dear.append((area, 0))

    def ground_lanes(self):
        """From a bypass capacitor's ground pad to the nearest ground pin of its chip, on the front, before anything can run between."""
        c = self.c
        w = r3(max(c.neck, 2 * self.b.nets[self.ground]["width"])) if self.ground else 0
        pairs = [(cap, pin.split(".")[0]) for cap, pin in self.serves.items() if self._supply(self._net(pin)) and not self._is_quiet(cap) and pin[0] not in "JPXYL"]
        if not pairs:
            return
        r = self._router({w})
        at = self._terminals(r)
        tasks = []
        for cap, chip in pairs:
            a = [(k, r.terminals[k]) for q in self.b.parts[cap].pads if q["net"] == self.ground for k in at[f"{cap}.{q['num']}"]]
            b = [(k, r.terminals[k]) for q in self.b.parts[chip].pads if q["net"] == self.ground for k in at[f"{chip}.{q['num']}"] if 0 in r.terminals[k].layers]
            if not a or not b or self.gave_way["lane", cap]:
                continue
            j, (k, t) = a[0][0], min(b, key=lambda t: t[1].shape.distance(a[0][1].shape))
            if r.find(j) != r.find(k) and t.shape.distance(a[0][1].shape) <= LANE_MM:
                tasks.append((cap, self.ground, [j, k], False))
        n = 0
        for cap, *task in tasks:                        # one after the other: they are one net and may share copper
            if r.find(task[1][0]) == r.find(task[1][1]):
                continue
            found = self._run(r, [tuple(task)], {self.ground: w})
            length = sum(LineString(t[3]).length for t in found.tracks)
            apart = r.terminals[task[1][0]].shape.distance(r.terminals[task[1][1]].shape)
            if not found.failed and length <= 2 * apart + 2:
                self._lay(("lane", cap), found.tracks)
                n += 1
        c.log(f"{n} ground lanes from capacitors to their chips")

    def _filters(self):
        """[(capacitor, chip, its ground pad)] of the capacitors on filtered signals."""
        c, out = self.c, []
        for cap, pin in self.serves.items():
            chip = pin.split(".")[0]
            if chip[0] in "JPXYL" or self._supply(self._net(pin)) or not self.b.parts[cap].two_pads:
                continue
            cold = next((t for t in c.pads if t[0].ref == cap and t[1]["net"] == self.ground and not t[1]["drill"]), None)
            pins = [t for t in c.pads if t[0].ref == chip and t[1]["net"] == self.ground and not t[1]["drill"]]
            if cold and pins and min(t[3].distance(cold[3]) for t in pins) <= QUIET_MM:
                out.append((cap, chip, cold))
        return out

    def quiet_grounds(self, filters):
        """A pin reads its filter capacitor against its own chip's ground pin: what the plane's voltage differs between the two adds to
        the signal. One track from pin to pad, no pour and no via at the pad: no current of others flows between them."""
        c, done = self.c, []
        for cap, chip, cold in filters:
            pins = [t for t in c.pads if t[0].ref == chip and t[1]["net"] == self.ground and not t[1]["drill"]]
            r = self._router({c.neck})
            at = self._terminals(r)
            for pin in sorted(pins, key=lambda t: t[3].distance(cold[3])):
                ks = [at[f"{cap}.{cold[1]['num']}"][0], at[f"{chip}.{pin[1]['num']}"][0]]
                if r.find(ks[0]) == r.find(ks[1]):              # a lane joins them already
                    continue
                found = self._run(r, [(self.ground, ks, False)], {self.ground: c.neck})
                length = sum(LineString(t[3]).length for t in found.tracks)
                if not found.failed and found.tracks and length <= 3 * pin[3].distance(cold[3]) + 2:
                    break
            else:
                c.apart.discard(f"{cap}.{cold[1]['num']}")
                continue
            strip = self._sheet(cold[3], pin[3], self.ground, unary_union([cold[3], pin[3]]).convex_hull) if "wide" in self.on else None
            if strip:                                       # as wide as the pads, joined to the plane like any ground
                c.apart.discard(f"{cap}.{cold[1]['num']}")
                self._claim(("quiet", cap), self.ground, strip)
                self.under.append(strip)
                done.append(f"{cap} to {chip} (wide)")
                continue
            self._lay(("quiet", cap), found.tracks)
            line = unary_union([LineString(t[3]).buffer(t[2] / 2) for t in found.tracks])
            keep = [t[3].buffer(c.clear + 0.3) for t in c.pads if t[1]["net"] == self.ground and t is not cold and t[0].ref not in [x for x, *_ in filters]]
            keep += [g.buffer(c.clear) for n, layer, g in self._exits() if n in self.amps]
            moat = unary_union([line, cold[3]]).buffer(c.clear + 0.1).difference(unary_union(keep))
            moat = max(pieces(moat), key=lambda g: g.intersection(cold[3]).area)
            self.moats += _without_holes(moat)
            c.no_vias.append(moat)
            done.append(f"{cap} to {chip}")
        c.moats = [("F", g) for g in self.moats]
        if filters:
            c.log("quiet grounds: " + (", ".join(done) or "none"))

    # -- quiet chips ----------------------------------------------------------------------------------------------

    def feed_quiet(self):
        """A quiet chip takes its supply where the current enters the net, before the converter's capacitors ripple it."""
        c, done = self.c, []
        for n, pads in self.amps.items():
            mine = [f"{ref}.{q['num']}" for ref in self.quiet for q in self.b.parts[ref].pads if q["net"] == n and self._is_quiet(f"{ref}.{q['num']}")]
            if not mine or n not in self.paths or self.gave_way["feed", n]:
                continue
            source = max(pads, key=pads.get)
            trunk = [i for i, h in enumerate(c.hand) if h[0] == n]
            spot = unary_union([t[3] for t in c.pads if f"{t[0].ref}.{t[1]['num']}" == source])
            own = [ref for ref, pin in self.serves.items() if self._net(pin) == n and self._is_quiet(ref)] + self.quiet
            near = unary_union([t[3] for t in c.pads if t[0].ref in own]).buffer(0.5)
            keep = list(c.hand)
            for i in trunk:
                net, on, g, core = c.hand[i]
                if g.intersects(near):
                    continue
                c.hand[i] = ("", on, g.difference(spot.buffer(1.0)), core)
            c.hand = [h for h in c.hand if not h[2].is_empty]
            r = self._router({c.neck})
            c.hand = keep
            for p, q, layer, g in c.pads:               # the other pads of the net are no way through either
                name = f"{p.ref}.{q['num']}"
                if q["net"] == n and name != source and p.ref not in own:
                    for w in r.widths:
                        window, mask = r._within(g, w / 2 + c.clear)
                        cells = r.own[w][0][window]
                        cells[mask] = -2
            at = self._terminals(r)
            tasks = [(n, [at[source][0], *(k for m in mine for k in at[m])], False)]
            if len({r.find(k) for k in tasks[0][1]}) < 2:
                continue
            found = r.run(tasks, {n: c.neck}, {}, c.opt["back_cost"], 40, lambda *_: None)
            if found.failed:
                c.log(f"no own feed for {' '.join(mine)} from {source}: {found.failed}")
            if not found.failed and found.tracks:
                self._lay(("feed", n), found.tracks)
                for v in found.vias:
                    self._dive(("feed", n), v)
                for net, layer, w, pts in found.tracks:
                    self.branches.append((n, LineString(pts).buffer(w / 2 + 0.3).difference(spot.buffer(0.6))))
                done.append(f"{' '.join(mine)} from {source}")
        if done:
            c.log("quiet chips fed at the source: " + ", ".join(done))

    # -- after the signals ----------------------------------------------------------------------------------------

    def grow(self):
        """Front pours along the current paths and over each capacitor's way to its pin, up to the wanted width; KiCad cuts them back around
        everything else. Ground pads, ground vias and the ground under chips keep their room."""
        c, first = self.c, len(self.c.areas)
        if "grow" not in self.on:
            return
        self._pours([])
        starved = c.starved()
        if starved:
            shapes, c.areas = c.areas[first:], c.areas[:first]
            before = c.starved()
            starved = [t for t in starved if t not in before]          # only those that the growth starves
            c.areas += shapes
        if starved:
            del c.areas[first:]
            self._pours([g.buffer(c.clear + 1.0) for _, _, g in starved])

    def _pours(self, keep):
        c = self.c
        self.items = [t for t in self.items if t[0][0] != "grow"]
        joined = unary_union([g for n, on, g, _ in c.hand if n == self.ground and "F" in on])       # has its way already: clearance is enough
        ground = [g.buffer(c.clear + (0.05 if g.intersects(joined) else 0.3)) for _, q, layer, g in c.pads if q["net"] == self.ground and layer == "F"]
        ground += [c._spokes(g).buffer(c.clear) for _, q, layer, g in c.pads if q["net"] == self.ground and layer == "F" and q["drill"]]
        ground += [Point(v[1], v[2]).buffer(c.via / 2 + c.clear) for v in c.vias if v[0] == self.ground]
        ground += [*self.under, *self.moats, *keep]
        pads = {f"{p.ref}.{q['num']}": g for p, q, layer, g in c.pads if layer == "F"}
        inside = self.b.area.buffer(-c.edge)
        done = []
        for n in sorted(self.amps, key=lambda n: -self.total[n]):
            w = self.want[n] if self._switching(n) else max(self.want[n], self.feed[n], *(self._pad_width(ref, n) for ref, pin in self.serves.items() if pin in self.amps[n]))
            lines = [t for t in (self.paths.get(n) or c.tracks) if t[0] == n and t[1] == "F"]
            own = [LineString(t[3]).buffer((t[2] if t in self.links else max(w, t[2])) / 2) for t in lines]      # a link to a pin carries its ripple only
            for ref, pin in self.serves.items():
                if self._net(pin) == n and not self._is_quiet(ref) and pin in pads:
                    cap = next((pads[f"{ref}.{q['num']}"] for q in self.b.parts[ref].pads if q["net"] == n and f"{ref}.{q['num']}" in pads), None)
                    if cap is not None and cap.distance(pads[pin]) < 3:
                        own.append(unary_union([cap, pads[pin]]).convex_hull)
            pulsed = any(p.split(".")[0] in self.converters for p in self.amps[n])
            if not own or n in self.sheets or self.gave_way["grow", n] or not (pulsed or self._claims(n)):
                continue
            own += [pads[p].buffer(min(w / 2, 0.4)) for p in self.amps[n] if p in pads and not self._is_quiet(p)]
            so_far = unary_union(own)
            own += [c._spokes(g) for _, q, layer, g in c.pads if q["drill"] and q["net"] == n and layer == "F" and g.intersects(so_far)]
            cut = ground + [g for m, g in self.branches if m == n]
            shape = unary_union(own).intersection(inside).difference(unary_union(cut))
            shape = shape.buffer(-0.15).buffer(0.15).simplify(0.02)
            area = 0
            for g in pieces(shape):
                if g.geom_type == "Polygon" and g.area > 0.3:
                    c.areas += [(n, "F", h, dict(prio=12 + len(c.areas) + i, minw=0.2)) for i, h in enumerate(_without_holes(g))]
                    area += g.area
                    self.items.append((("grow", n), g))
            done.append(f"{n} {area:.0f} mm2")
        c.log("current paths grown: " + ", ".join(done))
