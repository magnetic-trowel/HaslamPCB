# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Finish a routed two-layer board: parts and the course of the signals stay, the copper around them improves.

    pads    vias out of the pads of small parts             straight  shorter ways for tracks, 45 degrees, same ends
    quiet   filter capacitors of analog pins get their ground at the chip's pin, not from the pour
    links   direct wide capacitor-to-chip copper            widen     pours along the supply tracks
    solid   pours join SMD pads without thermal spokes      beside    ground vias beside ground pads
    returns ground vias beside signal vias                  dense     closer ground vias around chips with bypass capacitors
    area    ground vias over free area                      labels    print off pads
Widening is off by default: over eight pairs of boards it raised the simulated harm more often than it lowered it.
A layer without a ground pour gets one. Whatever makes KiCad's check worse than before is left out again."""
from __future__ import annotations

import heapq
import json
import math
from collections import Counter, defaultdict
from pathlib import Path
from types import SimpleNamespace

import numpy as np
from shapely.geometry import LineString, Point, Polygon
from shapely.ops import unary_union
from shapely.strtree import STRtree

from . import measure
from .copper import LINK_MM, _Copper
from .design import Design, kicad, open_board, pieces, polygon, r3

STEPS = ("pads", "straight", "quiet", "links", "widen", "solid", "beside", "returns", "dense", "area", "labels")
SMALL_PAD, FEW_PADS = 1.8, 3        # a via in a pad this narrow of a part with so few pads drains its solder
HIGH_IMPEDANCE = ("sense", "divider", "feedback", "opamp_input")
QUIET_MM = 6.0                      # a filter capacitor this near its chip
AREA_MM, DENSE_MM = 2.0, 1.0
WIDEN_MM = 0.8                      # a side: beyond a width of about the board's thickness a supply's inductance hardly falls


def roles(path):
    """(supplies, quiet nets): rails with the converters' inputs and outputs but no switch nodes; high-impedance analog nets."""
    from haslam.board.kicad_file import load
    from haslam.circuit.brief import build
    nets = build(load(Path(path)))["nets"].items()
    return ({n for n, d in nets if d.get("role") == "rail"},
            {n for n, d in nets if d.get("subrole") in HIGH_IMPEDANCE})


class Polish(_Copper):
    def __init__(self, board, old, off, log=print):
        design = SimpleNamespace(**{k: type(v)(v) for k, v in Design.TABLES.items()})
        super().__init__(board, design, log)
        self.off, self.old = off, old
        ground = Counter((v["size"], v["drill"]) for v in old["vias"] if v["net"] == self.ground)
        if ground:                                          # as the designer chose
            self.via, self.drill = ground.most_common(1)[0][0]
            self.reach = max(self.via / 2, self.drill / 2 + self.rules["hole"] - self.clear)
        self.tracks = [(t["net"], t["layer"], t["width"], [tuple(p) for p in t["pts"]]) for t in old["tracks"]]
        self.half_neck = max([0.2, *(z["minw"] for z in old["zones"] if z["net"] == self.ground)]) / 2 + 0.005
        self.fixed = {id(t) for t, o in zip(self.tracks, old["tracks"]) if o["fixed"]}
        self.vias = [(v["net"], v["x"], v["y"]) for v in old["vias"]]
        self.size = {(v["net"], v["x"], v["y"]): (v["size"], v["drill"]) for v in old["vias"]}
        self.was_tracks, self.was_vias = list(self.tracks), list(self.vias)
        self.areas = [(z["net"], k, g, {}) for z in old["zones"] if z["net"] != self.ground for k, f in z["fill"].items() for g in pieces(polygon(f)) if not g.is_empty]
        self.rehand()

    def rehand(self):
        self.hand = [(n, k, LineString(p).buffer(w / 2), None) for n, k, w, p in self.tracks]
        self.hand += [(n, "FB", Point(x, y).buffer(max(self.size.get((n, x, y), (self.via,))[0] / 2, self.reach)), None) for n, x, y in self.vias]
        self.hand += [(n, k, g, None) for n, k, g, _ in self.areas]
        self.tree = STRtree([h[2] for h in self.hand])
        self.inside = self.b.area.buffer(-self.edge)

    def _free(self, shape, net, layers):
        """Against pads, copper, areas without tracks and the edge."""
        if not self.inside.covers(shape) or any(k["tracks"] and set(k["layers"]) & set(layers) and k["poly"].intersects(shape) for k in self.b.keepouts):
            return False
        for i in self.pad_tree.query(shape, "dwithin", self.clear):
            if self.pads[i][2] in layers and self.pads[i][1]["net"] != net:
                return False
        if any(h.distance(shape) < r + self.hole_gap for h, r, bare in self.drills if bare):
            return False
        if any(self.hand[i][0] != net and set(self.hand[i][1]) & set(layers) for i in self.tree.query(shape, "dwithin", self.clear)):
            return False
        return not any(n != net and set(on) & set(layers) and g.distance(shape) < self.clear for n, on, g, _ in self.hand[len(self.tree.geometries):])

    dense = DENSE_MM

    # -- vias out of pads -------------------------------------------------------------------------------------------

    def free_pads(self):
        moved = 0
        for v in list(self.vias):
            net, x, y = v
            at = Point(x, y)
            hit = next((t for t in self.pads if not t[1]["drill"] and len(t[0].pads) <= FEW_PADS and t[3].intersects(at) and self._narrow(t[3]) < SMALL_PAD), None)
            if not hit:
                continue
            layer, pad = hit[2], hit[3]
            across = "B" if layer == "F" else "F"
            r = self.size[v][0] / 2
            joined = [t for t in self.tracks if t[0] == net and t[1] == across and LineString(t[3]).distance(at) < t[2] / 2]
            if not joined and net != self.ground:           # it feeds a pour: leave it
                continue
            width = min(self._narrow(pad), max([self.widths.get(net, self.neck), *(t[2] for t in joined)]))
            spot = self._beside(v, pad, r, layer, across if joined else None, width, max([t[2] for t in joined], default=0))
            if spot is None:
                continue
            self.vias.remove(v)
            new = (net, *spot)
            self.vias.append(new)
            self.size[new] = self.size[v]
            c = pad.centroid
            self.tracks.append((net, layer, r3(width), [(r3(c.x), r3(c.y)), spot]))
            if joined:
                self.tracks.append((net, across, max(t[2] for t in joined), [(x, y), spot]))
            self.rehand()
            moved += 1
        self.log(f"{moved} vias moved out of small pads")

    @staticmethod
    def _narrow(g):
        c = g.minimum_rotated_rectangle.exterior.coords
        return min(math.dist(c[0], c[1]), math.dist(c[1], c[2]))

    def _beside(self, v, pad, r, layer, across, width, width_across):
        net, x, y = v
        c, best = pad.centroid, None
        x0, y0, x1, y1 = pad.buffer(r + 0.8).bounds
        for a in np.arange(x0, x1, 0.05):
            for b in np.arange(y0, y1, 0.05):
                q = Point(a, b)
                d = pad.distance(q)
                if not r + 0.02 <= d <= r + 0.8 or best and math.hypot(a - x, b - y) + d >= best[0]:
                    continue
                if (len(self.pad_tree.query(q, "dwithin", r + 0.02)) or not self._holes_apart(q, 0.005)
                        or any(math.hypot(a - w[1], b - w[2]) < self.drill + self.rules["h2h"] + 0.01 for w in self.vias if w != v)
                        or not self._free(q.buffer(max(r, self.reach) + 0.005), net, "FB")
                        or not self._free(LineString([(c.x, c.y), (a, b)]).buffer(width / 2), net, layer)
                        or across and not self._free(LineString([(x, y), (a, b)]).buffer(width_across / 2), net, across)):
                    continue
                best = math.hypot(a - x, b - y) + d, (r3(a), r3(b))
        return best and best[1]

    # -- straighter tracks ------------------------------------------------------------------------------------------

    def straighten(self):
        before = sum(LineString(t[3]).length for t in self.tracks)
        for net in dict.fromkeys(t[0] for t in self.tracks):
            for layer in "FB":
                self._straighten(net, layer)
        self.log(f"tracks straightened: {before:.0f} -> {sum(LineString(t[3]).length for t in self.tracks):.0f} mm")

    def _straighten(self, net, layer):
        own = [t for t in self.tracks if t[0] == net and t[1] == layer]
        bend = [t for t in own if id(t) not in self.fixed]
        if len(bend) < 2:
            return
        key = lambda p: (round(p[0], 3), round(p[1], 3))
        ends = {key(p) for t in own for p in (t[3][0], t[3][-1])}
        stops = [Point(v[1], v[2]) for v in self.vias if v[0] == net]
        pins = {key(p) for t in own if id(t) in self.fixed for p in t[3]} | {key((s.x, s.y)) for s in stops}
        pads = [g for _, q, k, g in self.pads if k == layer and q["net"] == net]
        edges = []                                          # (a, b, width): split where another track or a via joins on the way
        for _, _, w, p in bend:
            a, b = key(p[0]), key(p[-1])
            line = LineString([a, b])
            on = [q for q in {*ends, *((round(s.x, 3), round(s.y, 3)) for s in stops)} if q not in (a, b) and line.distance(Point(q)) < w / 2]
            pins |= {q for q in on}
            chain = [a, *sorted({key(line.interpolate(line.project(Point(q))).coords[0]) for q in on} - {a, b}, key=lambda q: math.dist(a, q)), b]
            pins |= set(chain[1:-1])
            edges += [(c, d, w) for c, d in zip(chain, chain[1:]) if c != d]
        near = defaultdict(list)
        for e in edges:
            near[e[0]].append(e)
            near[e[1]].append(e)
        for p, es in near.items():
            if len(es) != 2 or any(g.distance(Point(p)) < 0.01 for g in pads) or any(k == layer and n == net and g.distance(Point(p)) < 0.01 for n, k, g, _ in self.areas):
                pins.add(p)
        seen, out, changed = set(), [], False
        for start in [p for p in near if p in pins]:
            for e in near[start]:
                if id(e) in seen:
                    continue
                pts, ws, at = [start], [], start
                while True:
                    seen.add(id(e))
                    at = e[1] if e[0] == at else e[0]
                    pts.append(at)
                    ws.append(e[2])
                    if at in pins:
                        break
                    e = next(f for f in near[at] if f is not e)
                new = self._shortcuts(net, layer, pts, ws)
                changed |= new is not None
                out += new or [(net, layer, w, [a, b]) for a, b, w in zip(pts, pts[1:], ws)]
        out += [(net, layer, w, [a, b]) for e in edges if id(e) not in seen for a, b, w in [e]]
        if changed:
            gone = {id(t) for t in bend}
            self.tracks = [t for t in self.tracks if id(t) not in gone] + out
            self.rehand()

    def _shortcuts(self, net, layer, pts, ws):
        out, i, changed = [], 0, False
        while i < len(pts) - 1:
            way = None
            for j in range(len(pts) - 1, i + 1, -1):
                old = sum(math.dist(a, b) for a, b in zip(pts[i:j], pts[i + 1:j + 1]))
                way = self._way(net, layer, pts[i], pts[j], ws[i:j], old, j - i)
                if way:
                    break
            if way:
                out += way
                i, changed = j, True
            else:
                out.append((net, layer, ws[i], [pts[i], pts[i + 1]]))
                i += 1
        return out if changed else None

    def _way(self, net, layer, a, b, ws, old, legs):
        dx, dy = b[0] - a[0], b[1] - a[1]
        m = min(abs(dx), abs(dy))
        sx, sy = math.copysign(m, dx), math.copysign(m, dy)
        for w in sorted({max(ws), min(ws)}, reverse=True):
            for mid in ((b[0] - sx, b[1] - sy), (a[0] + sx, a[1] + sy)):
                pts = [a, (r3(mid[0]), r3(mid[1])), b]
                pts = [p for k, p in enumerate(pts) if not k or math.dist(p, pts[k - 1]) > 0.002]
                length = LineString(pts).length if len(pts) > 1 else 0
                if length and (length < old - 0.02 or length < old + 0.001 and len(pts) - 1 < legs) and self._free(LineString(pts).buffer(w / 2), net, layer):
                    return [(net, layer, w, [p, q]) for p, q in zip(pts, pts[1:])]
        return None

    # -- quiet grounds ----------------------------------------------------------------------------------------------

    def quiet(self, nets):
        """A pin reads its filter capacitor against the chip's own ground pin: what the plane's voltage differs between the two adds
        to the signal. One track from pin to capacitor and no pour or via at the capacitor leave no current between them."""
        done = []
        for p in self.b.placed():
            if p.ref[:1] != "C" or not p.two_pads:
                continue
            mine = {t[1]["net"]: t for t in self.pads if t[0] is p}
            hot = next((t for n, t in mine.items() if n in nets), None)
            cold = mine.get(self.ground)
            if not hot or not cold or cold[1]["drill"]:
                continue
            layer = cold[2]
            pins = [t for t in self.pads if len(t[0].pads) > 3 and t[1]["net"] == hot[1]["net"] and t[2] == layer and t[0].ref[:1] not in "JPXY"]
            pin = min(pins, key=lambda t: t[3].distance(hot[3]), default=None)
            if pin is None or pin[3].distance(hot[3]) > QUIET_MM:
                continue
            grounds = [t for t in self.pads if t[0] is pin[0] and t[1]["net"] == self.ground and t[2] == layer]
            way = next((w for g in sorted(grounds, key=lambda t: t[3].distance(cold[3])) for width in (0.4, self.neck)
                        for w in [self._around(layer, g[3], cold[3], width)] if w), None)
            if not way:
                continue
            pts, width, start = way
            keep = [g.buffer(self.clear + 0.3) for t in self.pads for g in [t[3]] if t[1]["net"] == self.ground and t[2] == layer and t is not cold]
            moat = unary_union([LineString(pts).buffer(width / 2), cold[3]]).buffer(self.clear + 0.1).difference(unary_union(keep))
            moat = max(pieces(moat), key=lambda g: g.intersection(cold[3]).area)
            if moat.is_empty:
                continue
            self.vias = [v for v in self.vias if v[0] != self.ground or moat.distance(Point(v[1], v[2])) > self.via / 2]
            self.tracks = [t for t in self.tracks if t[0] != self.ground or t[1] != layer or cold[3].distance(LineString(t[3])) > t[2] / 2]
            self.tracks += [(self.ground, layer, r3(width), [a, b]) for a, b in zip(pts, pts[1:])]
            self.moats.append((layer, Polygon(moat.exterior)))
            self.b._keepouts.append(dict(ref="", poly=moat, layers=[layer], tracks=False, vias=True, pour=True))
            self.rehand()
            done.append(f"{p.ref} to {pin[0].ref}")
        self.log("quiet grounds: " + (", ".join(done) or "none"))

    def _around(self, layer, a, b, width, step=0.1):
        """Shortest free way (points, width, start) between two pads of the ground net, None beyond three times the distance."""
        s, t = a.centroid, b.centroid
        limit = 3 * s.distance(t) + 2
        x0, y0, x1, y1 = unary_union([a, b]).buffer(3).bounds
        nx, ny = int((x1 - x0) / step) + 1, int((y1 - y0) / step) + 1
        at = lambda c: (r3(x0 + c[0] * step), r3(y0 + c[1] * step))
        cell = lambda q: (round((q.x - x0) / step), round((q.y - y0) / step))
        start, goal, free = cell(s), cell(t), {}

        def ok(c):
            if c not in free:
                q = Point(at(c))
                free[c] = 0 <= c[0] < nx and 0 <= c[1] < ny and self._free(q.buffer(width / 2 + 0.03), self.ground, layer)
            return free[c]
        heap, best, back = [(0.0, start)], {start: 0.0}, {}
        while heap:
            d, c = heapq.heappop(heap)
            if c == goal:
                break
            if d > best[c] or d > limit:
                continue
            for i, j in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (1, -1), (-1, 1), (-1, -1)):
                n = c[0] + i, c[1] + j
                e = d + step * math.hypot(i, j)
                if e < best.get(n, math.inf) and ok(n):
                    best[n], back[n] = e, c
                    heapq.heappush(heap, (e, n))
        else:
            return None
        if goal not in back:
            return None
        cells = [goal]
        while cells[-1] != start:
            cells.append(back[cells[-1]])
        pts = [(r3(s.x), r3(s.y)), *map(at, cells[-2:0:-1]), (r3(t.x), r3(t.y))]
        pieces_ = self._shortcuts(self.ground, layer, pts, [width] * (len(pts) - 1))
        if pieces_:
            pts = [pieces_[0][3][0], *(q[3][1] for q in pieces_)]
        return pts, width, s

    # -- the plan ---------------------------------------------------------------------------------------------------

    def bypassed(self):
        """Chips with a bypass capacitor beside one of their pins."""
        out = set()
        for p in self.b.placed():
            if p.ref[:1] == "C" and p.two_pads and any(q["net"] == self.ground for q in p.pads):
                for _, q, layer, g in [t for t in self.pads if t[0] is p and t[1]["net"] != self.ground]:
                    out |= {t[0].ref for t in self.pads if len(t[0].pads) > 3 and not t[1]["drill"] and t[1]["net"] == q["net"] and t[2] == layer and t[3].distance(g) <= LINK_MM}
        return out

    def plan(self, rails, quiet=(), banned=()):
        on = lambda s: s not in self.off
        if on("pads"):
            self.free_pads()
        if on("straight"):
            self.straighten()
        self.moats = []
        if on("quiet"):
            self.quiet(quiet)
        if on("links"):
            n = len(self.tracks)
            self.capacitor_links()
            new = [t for t in self.tracks[n:]]
            cover = {(t[0], t[1]): unary_union([LineString(u[3]).buffer(u[2] / 2 + 0.005) for u in new if u[:2] == t[:2]]) for t in new}
            self.tracks = [t for t in self.tracks[:n] if t[:2] not in cover or id(t) in self.fixed or not cover[t[:2]].covers(LineString(t[3]).buffer(t[2] / 2))] + new
            self.rehand()
        n = len(self.areas)
        if on("widen"):
            self.d.FAT = dict.fromkeys(sorted(rails), WIDEN_MM)
            self.widen()
            self.log(f"{len(self.areas) - n} pours along supply tracks")
        fresh = self.areas[n:]
        if self.ground:
            self.signal_vias = [v for v in self.vias if v[0] != self.ground] if on("returns") else []
            self.opt.update(gnd_vias=3 if on("beside") else 0, stitch=AREA_MM if on("area") else 1e3)
            self.d.DENSE = dict.fromkeys(sorted(self.bypassed()), self.dense) if on("dense") else {}
            self.stitch()
            clear, self.clear = self.clear, max([self.clear, *(z["clr"] for z in self.old["zones"] if z["net"] == self.ground)])
            self.faults.clear()
            self.join_ground()
            self.clear = clear
            old = {(v["net"], v["x"], v["y"]) for v in self.old["vias"]}
            self.vias = [v for v in self.vias if v in old or v[0] != self.ground or not any(math.dist(v[1:], b) < 0.02 for b in banned)]
        zones, prio = self.old["zones"], {}
        whole = self.b.area.area
        base = {z["id"] for z in zones if z["net"] == self.ground and polygon(z["poly"]).area > whole / 2 and z["prio"] == min(y["prio"] for y in zones)}
        for z in zones:                                     # room for the new pours between the ground plane and the designer's own
            prio[z["id"]] = z["prio"] if z["id"] in base else z["prio"] + len(fresh) + 2
        covered = {k for z in zones if z["id"] in base for k in z["layers"]}
        ground = [dict(net=self.ground, layer=k, poly=[list(c) for c in g.exterior.coords[:-1]], prio=0, clr=self.clear, minw=0.2, pads="mixed")
                  for k in "FB" if self.ground and k not in covered for g in pieces(self.inside)]
        pours = [dict(net=n, layer=k, poly=[list(c) for c in g.exterior.coords[:-1]], prio=1 + i, clr=self.clear, minw=o.get("minw", 0.2), pads="mixed")
                 for i, (n, k, g, o) in enumerate(fresh)]
        kept, now = {id(t) for t in self.tracks}, set(self.vias)
        remove = [o["id"] for t, o in zip(self.was_tracks, self.old["tracks"]) if id(t) not in kept]
        remove += [o["id"] for v, o in zip(self.was_vias, self.old["vias"]) if v not in now]
        was, before = {id(t) for t in self.was_tracks}, set(self.was_vias)
        return dict(moats=[dict(layer=k, poly=[list(c) for c in g.exterior.coords[:-1]]) for k, g in self.moats], remove=remove, prio=prio, solid=on("solid"), place={}, labels={}, texts=[], pours=ground + pours,
                    tracks=[t for t in self.tracks if id(t) not in was],
                    vias=[(*v, *self.size.get(v, (self.via, self.drill))) for v in self.vias if v not in before])


def run(source, out, work, off, tidy_labels, copy_project, dense=DENSE_MM):
    unknown = off - set(STEPS)
    if unknown:
        raise SystemExit(f"--off: unknown {', '.join(unknown)}; known: {' '.join(STEPS)}")
    source, out, work = Path(source).resolve(), Path(out).resolve(), Path(work)
    out.parent.mkdir(parents=True, exist_ok=True)
    board = open_board(source, work)
    geometry, change = out.with_suffix(".copper.json"), out.with_suffix(".plan.json")
    kicad("copper", source, geometry)
    old, rails = json.loads(geometry.read_text(encoding="utf-8")), roles(source)
    rails, quiet = rails
    print("supplies: " + " ".join(sorted(rails)) + "; quiet: " + " ".join(sorted(quiet)))
    probe = out.with_name("before.kicad_pcb")
    probe.write_bytes(source.read_bytes())
    copy_project(source, probe)
    limit = measure.check(probe, lambda *_: None)
    # what may have broken a rule or a connection goes first; the last try only adds ground vias
    rules = board._keepouts
    tries, banned = [(), ("quiet",), ("straight",), ("widen",), ("links",), ("pads",), ("quiet", "straight", "widen", "links", "pads")], []
    while tries:
        drop = tries[0]
        if drop and set(drop) <= off:
            tries.pop(0)
            continue
        board._keepouts = list(rules)                       # a try's own moats go with it
        p = Polish(board, old, off | set(drop))
        p.dense = dense
        change.write_text(json.dumps(p.plan(rails, quiet, banned)))
        copy_project(source, out)
        kicad("amend", source, change, out)
        copy_project(source, out)
        if "labels" not in off:
            tidy_labels(out, source)
            copy_project(source, out)
        found = measure.check(out)
        if found[0] <= limit[0] and found[1] <= limit[1]:
            print(f"polished{', without ' + ' '.join(drop) if drop else ''}: {out}")
            return True
        loose = [b for b in _loose_vias(out) if b not in banned]
        if loose and found[0] <= limit[0]:
            banned += loose
            print(f"  {len(loose)} ground vias that reach nothing left out")
            continue
        tries.pop(0)
        print(f"  worse than the input {limit}: again without one step")
    print("NOT LEGAL: the board is left as the last try made it")
    return False


def _loose_vias(board):
    d = json.loads(board.with_suffix(".drc.json").read_text())
    return [(i["pos"]["x"], i["pos"]["y"]) for v in d["unconnected_items"] for i in v["items"] if i["description"].startswith("Via")]
