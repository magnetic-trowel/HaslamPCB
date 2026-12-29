# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Named faults of a placed or finished two-layer board, worst first, in a design reviewer's words.

    findings = check("board.kicad_pcb")                 each has kind, level (3 send back, 2 worth fixing, 1 cosmetic),
    print(report(findings))                             at (x, y), size, refs, nets, text; str() is one line

`intent` (a path, or what intent.read gives) adds which capacitor serves which pin and which nets are precious;
`loads` (a path or the dict {net: {REF.PIN: A}}; default loads.json beside the board) adds the current paths.
On a board without tracks only the checks of placement and print run. Every finding is a claim from geometry, not a verdict:
the remedy may cost more than the fault, so rebuild, measure, and keep the better board.
"""
from __future__ import annotations

import json
import math
import re
import sys
import tempfile
from collections import defaultdict, namedtuple
from dataclasses import dataclass, field
from functools import cached_property
from itertools import combinations, product
from pathlib import Path

import numpy as np
import shapely
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import dijkstra
from shapely import affinity
from shapely.geometry import LineString, MultiPoint, Point
from shapely.ops import nearest_points, unary_union

from .design import Board, kicad, pieces, polygon

CELL = 0.1              # mm, raster on which ways through copper are measured
FAR_MM = 4.0            # beyond this a capacitor is no longer beside its pin: two 0603 lengths, about 3 nH of way there and back
SUPPLY = re.compile(r"([ADP]|IO|USB_|ADC_A|VREG_)?V(DD|CC|IN|I|IO|BAT|BUS|SYS|M|P|PP)(IO|A|D)?\d?|\d\.?\d?V|V\+", re.I)
BARRIER_MM = 3.0        # dives this close together could be one
CHIP, CAP, CONNECTOR = re.compile(r"U\d|IC\d"), re.compile(r"C\d"), re.compile(r"(J|P|CN|X?CON)\d")


@dataclass
class Finding:
    kind: str
    level: int
    at: tuple
    size: float
    text: str
    refs: list = field(default_factory=list)
    nets: list = field(default_factory=list)

    def __str__(self):
        return f"{'?-+!'[self.level]} {self.kind:14} ({self.at[0]:.1f},{self.at[1]:.1f}) {self.text}"


def short(net):
    return net if net.startswith("Net-(") else net.rsplit("/", 1)[-1]


def names(items, most=4):
    items = list(dict.fromkeys(items))
    return ", ".join(items[:most]) + (f" and {len(items) - most} more" if len(items) > most else "")


def tree(points):
    """Shortest tree over points or shapes: [(i, j, length)]."""
    if points and hasattr(points[0], "distance"):
        g = np.array(points, object)
        d = shapely.distance(g[:, None], g[None])
    else:
        xy = np.asarray(points, float)
        d = np.hypot(*(xy[:, None] - xy[None]).transpose(2, 0, 1))
    near, parent, left, out = d[0].copy(), np.zeros(len(d), int), set(range(1, len(d))), []
    while left:
        k = min(left, key=near.__getitem__)
        out.append((parent[k], k, near[k]))
        left.discard(k)
        closer = d[k] < near
        parent[closer], near = k, np.minimum(near, d[k])
    return out


class Pad:
    """A pad on the board."""

    def __init__(self, part, pad, copper):
        self.ref, self.num, self.net, self.fn, self.part, self.drill = part.ref, pad["num"], pad["net"], pad["fn"], part, pad["drill"]
        self.copper, self.shape = copper, unary_union(list(copper.values()))
        self.side = part.pose[3]
        self.supply = bool(SUPPLY.fullmatch(re.sub(r"_\d+$", "", self.fn or "")))
        c = self.shape.centroid if not self.shape.is_empty else part.centre(pad)
        self.x, self.y = c.x, c.y

    @property
    def name(self):
        return f"{self.ref}.{self.num}"


class Way:
    """Distances through one net's copper, both layers, on a raster."""

    def __init__(self, sheet, net):
        layers = {k: unary_union([p.copper[k] for p in sheet.by_net[net] if k in p.copper] + [LineString(q).buffer(w / 2) for n, l, w, q in sheet.tracks if n == net and l == k]
                                 + [g for n, l, g in sheet.fills if n == net and l == k]).buffer(CELL / 2) for k in "FB"}
        x0, y0, x1, y1 = unary_union(list(layers.values())).bounds
        self.x0, self.y0 = x0, y0
        nx, ny = int((x1 - x0) / CELL) + 2, int((y1 - y0) / CELL) + 2
        gx, gy = np.meshgrid(x0 + CELL * np.arange(nx), y0 + CELL * np.arange(ny), indexing="ij")
        on = np.zeros((2, nx, ny), bool)
        for i, k in enumerate("FB"):
            if not layers[k].is_empty:
                shapely.prepare(layers[k])
                on[i] = shapely.contains_xy(layers[k], gx, gy)
        number = np.full(on.shape, -1)
        number[on] = np.arange(on.sum())
        rows, cols, cost = [], [], []
        for dx, dy in ((1, 0), (0, 1), (1, 1), (1, -1)):
            a, b = number[:, :nx - dx, max(0, -dy):ny - max(0, dy)], number[:, dx:, max(0, dy):ny - max(0, -dy)]
            ok = (a >= 0) & (b >= 0)
            rows.append(a[ok]), cols.append(b[ok]), cost.append(np.full(ok.sum(), CELL * math.hypot(dx, dy)))
        holes = [Point(x, y).buffer(d / 2) for n, x, y, d, _ in sheet.vias if n == net] + [p.shape for p in sheet.by_net[net] if p.drill]
        for g in holes:
            c = self._cell(g.centroid)
            a, b = (self._near(number[i], c) for i in (0, 1))
            if a >= 0 and b >= 0:
                rows.append([a]), cols.append([b]), cost.append([CELL])
        n = int(on.sum())
        self.number = number
        self.graph = coo_matrix((np.concatenate(cost), (np.concatenate(rows), np.concatenate(cols))), shape=(n, n)).tocsr() if n else None
        self.ends = {}
        for p in sheet.by_net[net]:
            k = next(iter(p.copper), None)
            if k:
                self.ends[p.name] = self._near(number["FB".index(k)], self._cell(p.shape.centroid))

    def _cell(self, c):
        return round((c.x - self.x0) / CELL), round((c.y - self.y0) / CELL)

    @staticmethod
    def _near(layer, c, reach=3):
        i, j = max(0, c[0] - reach), max(0, c[1] - reach)
        part = layer[i:c[0] + reach + 1, j:c[1] + reach + 1]
        found = np.argwhere(part >= 0)
        if not len(found):
            return -1
        a, b = min(found, key=lambda t: (t[0] + i - c[0]) ** 2 + (t[1] + j - c[1]) ** 2)
        return int(part[a, b])

    def between(self, a, others):
        """{name: mm} from pad a to the others; inf where the copper does not join them."""
        start = self.ends.get(a, -1)
        if start < 0:
            return {b: math.inf for b in others}
        d = dijkstra(self.graph, directed=False, indices=start)
        return {b: float(d[self.ends[b]]) if self.ends.get(b, -1) >= 0 else math.inf for b in others}


Hop = namedtuple("Hop", "net line vias over near")          # one dive to the back: what lies over it on the front, and what near


def s_width(s, net):
    """What a track of this net needs on each side of its middle line."""
    rule = s.board.nets.get(net, {})
    return rule.get("width", 0.2) / 2 + rule.get("clr", 0.15)


class Sheet:
    """The board with everything drawn on it."""

    def __init__(self, path, intent=None, loads=None):
        """path: a board file, or what kicad_side.finished tells of one."""
        if isinstance(path, dict):
            data, self.path = path, None
        else:
            self.path = Path(path).resolve()
            with tempfile.TemporaryDirectory(prefix="lint-") as t:
                kicad("finished", self.path, Path(t) / "b.json")
                data = json.loads((Path(t) / "b.json").read_text(encoding="utf-8"))
        self._read(data)
        if intent is not None and not hasattr(intent, "caps"):
            from .intent import read
            intent = read(intent, self.board)
        self.intent = intent
        if loads is None and self.path and self.path.with_name("loads.json").exists():
            loads = self.path.with_name("loads.json")
        self.loads = json.loads(Path(loads).read_text(encoding="utf-8")) if isinstance(loads, (str, Path)) else loads or {}

    def _read(self, data):
        self.board = b = Board(data, self.path)
        on = b.area.buffer(1.0)
        self.outside = {p.ref for p in b.parts.values() if not on.intersects(p.body())}      # parked beside the board: not placed
        b.unplaced = set(self.outside)
        self.parts = {p.ref: p for p in b.placed()}
        self.pads = [Pad(p, q, c) for p, q, c in b.pads() if c]
        self.by_net, self.by_ref = defaultdict(list), defaultdict(list)
        for p in self.pads:
            self.by_net[p.net].append(p)
            self.by_ref[p.ref].append(p)
        c = data["copper_"]
        self.tracks = [(n, l, w, [tuple(q) for q in pts]) for n, l, w, pts in c["tracks"] if math.dist(pts[0], pts[-1]) > 1e-6]
        self.vias = [tuple(v) for v in c["vias"]]
        self.fills = [(n, l, polygon(r)) for n, l, r in c["fills"] if r]
        nets = [p.net for p in self.pads if p.net]
        self.ground = b.ground or max(set(nets), key=nets.count, default=None)
        b.ground = self.ground
        self.texts = [dict(t, shape=polygon(t["shape"])) for t in data["print"]["texts"]]
        self.texts = [t for t in self.texts if not t["shape"].is_empty and t["ref"] not in self.outside]
        self.bodies = {r: polygon(g).convex_hull for r, g in data["print"]["bodies"].items() if g and r in self.parts}
        for r in self.parts:                                    # a footprint without a drawn body: what its pads span
            if r not in self.bodies and self.by_ref[r]:
                self.bodies[r] = unary_union([p.shape for p in self.by_ref[r]]).convex_hull
        self.hidden = [r for r in data["print"]["hidden"] if r in self.parts]
        self.routed = len({n for n, *_ in self.tracks}) > 0
        self._ways = {}

    def way(self, net):
        if net not in self._ways:
            self._ways[net] = Way(self, net)
        return self._ways[net]

    def others(self, pad):
        return [q for q in self.by_net[pad.net] if q.ref != pad.ref]

    @cached_property
    def signals(self):
        return [n for n, p in self.by_net.items() if n and n != self.ground and not n.startswith("unconnected-") and len(p) > 1]

    @cached_property
    def bypass(self):
        """{capacitor: (its pad on the rail, its ground pad)}."""
        out = {}
        for r, p in self.by_ref.items():
            if CAP.match(r) and len(p) == 2 and (p[0].net == self.ground) != (p[1].net == self.ground):
                out[r] = tuple(sorted(p, key=lambda q: q.net == self.ground))
        return out

    @cached_property
    def current(self):
        """{net: the current it carries, A}."""
        return {n: max((abs(v) for v in pins.values()), default=0) for n, pins in self.loads.items()}

    @cached_property
    def rails(self):
        count = defaultdict(int)
        for a, _ in self.bypass.values():
            count[a.net] += 1
        return {n for n, k in count.items() if k > 1 or self.current.get(n, 0) >= 0.05} | {n for n, i in self.current.items() if i >= 0.05 and n != self.ground}

    @cached_property
    def switching(self):
        """Nets between an inductor and a chip without a capacitor to ground, and those a capacitor ties to them."""
        steady = {a.net for a, _ in self.bypass.values()}
        out = {p.net for p in self.pads if re.match(r"L\d", p.ref) and p.net != self.ground and p.net not in steady and any(CHIP.match(q.ref) for q in self.by_net[p.net])}
        for r, p in self.by_ref.items():
            if CAP.match(r) and len(p) == 2 and len({q.net for q in p} & out) == 1:
                out |= {q.net for q in p if q.net not in steady and q.net != self.ground}
        return out

    @cached_property
    def crystals(self):
        return self.board.crystal_nets()

    @cached_property
    def fast(self):
        """{net: rise time in ns} of the nets whose edge is known."""
        if not self.path:
            return {}
        try:
            from haslam.board.kicad_file import load
            from haslam.circuit.brief import build
            from haslam.physics.return_path import net_edges
            return {n: e["t_r_ns"] for n, e in net_edges(build(load(self.path)))[0].items()}
        except Exception as e:                              # a part the circuit reader cannot digest: the geometry still counts
            print(f"lint: edges unknown ({type(e).__name__}: {e})", file=sys.stderr)
            return {}

    @cached_property
    def quiet(self):
        """Nets that pick up noise: named precious, or a chip's input held only by resistors and small capacitors."""
        out = set(self.intent.precious if self.intent else ()) - self.switching - self.rails
        for n in self.signals:
            refs = [p.ref for p in self.by_net[n]]
            if n not in self.rails | self.switching and sum(bool(CHIP.match(r)) for r in refs) == 1 and sum(r[0] == "R" for r in refs) >= 2 and all(r[0] in "RCU" or r[:2] in ("TP", "JP") for r in refs):
                out.add(n)
        return out

    @cached_property
    def lengths(self):
        """{net: (track mm, on the back)}."""
        out = defaultdict(lambda: [0.0, 0.0])
        for n, l, _, q in self.tracks:
            mm = LineString(q).length
            out[n][0] += mm
            out[n][1] += mm * (l == "B")
        return out

    @cached_property
    def air(self):
        return {n: sum(t[2] for t in tree([(p.x, p.y) for p in self.by_net[n]])) for n in self.signals}

    @cached_property
    def hops(self):
        """[(net, line on the back, ends that are vias, what lies over it on the front)]."""
        out = []
        over = [(n, LineString(q).buffer(w / 2)) for n, l, w, q in self.tracks if l == "F"] + [(p.net or p.name, p.copper["F"]) for p in self.pads if "F" in p.copper]
        over += [(n, g) for n, l, g in self.fills if l == "F" and n != self.ground]
        index = shapely.STRtree([g for _, g in over])
        for n in self.signals:
            lines = [LineString(q) for m, l, _, q in self.tracks if m == n and l == "B"]
            if not lines:
                continue
            groups = pieces(unary_union([g.buffer(0.02) for g in lines]))
            room = s_width(self, n)
            for g in groups:
                line = unary_union([q for q in lines if q.intersects(g)])
                vias = [v for v in self.vias if v[0] == n and Point(v[1], v[2]).distance(g) < v[3] / 2]
                above = {}
                for i in index.query(line, "dwithin", room):
                    m = over[i][0]
                    if m not in (n, self.ground):
                        above[m] = above.get(m, False) or over[i][1].intersects(line)
                out.append(Hop(n, line, vias, [m for m, hit in above.items() if hit and not m.startswith("unconnected-")], list(above)))
        return out


# ---------------------------------------------------------------------------------------------------------- placement

def _reach(s, x, y, net, ref):
    return min((q.shape.distance(Point(x, y)) for q in s.by_net[net] if q.ref != ref), default=0.0)


def _net_way(s, net, moved):
    """Length of a net's shortest tree; for a poured rail the way of the moved pads to the pour."""
    pour = [g for n, _, g in s.fills if n == net]
    if pour and net in s.rails:
        return sum(min(g.distance(Point(xy)) for g in pour) for k, xy in moved.items() if any(p.name == k for p in s.by_net[net]))
    return sum(t[2] for t in tree([affinity.translate(p.shape, moved[p.name][0] - p.x, moved[p.name][1] - p.y) if p.name in moved else p.shape for p in s.by_net[net]]))


def turned(s):
    """Two-pad parts whose pads' nets lie on the far sides."""
    for ref, p in s.by_ref.items():
        if len(p) != 2 or s.parts[ref].locked or p[0].net == p[1].net or not all(q.net for q in p):
            continue
        a, b = p
        pitch = math.dist((a.x, a.y), (b.x, b.y))
        if s.ground in (a.net, b.net):
            continue
        now = [_reach(s, a.x, a.y, a.net, ref), _reach(s, b.x, b.y, b.net, ref)]
        flip = [_reach(s, b.x, b.y, a.net, ref), _reach(s, a.x, a.y, b.net, ref)]
        saved = sum(now) - sum(flip)
        at = {a.name: (b.x, b.y), b.name: (a.x, a.y)}
        whole = sum(_net_way(s, q.net, {}) - _net_way(s, q.net, at) for q in p)     # a pad that only passes its net on gains nothing
        if min(saved, whole) < (0.5 if s.routed else 0.8) * pitch:
            continue
        real = None
        if s.routed:
            real = sum(min(s.way(q.net).between(q.name, [o.name for o in s.others(q)]).values(), default=0) for q in p)
            if not real < 1e6 or real - sum(flip) < 2.5 * pitch or real < 1.5 * sum(flip):
                continue
        yield Finding("turned", 2, (s.parts[ref].pose[:2]), real - sum(flip) if real else saved,
                      f"{ref} is turned the wrong way: {short(a.net)} and {short(b.net)} each lie on the far side; turned by 180 degrees "
                      + (f"{real:.1f} mm of track become about {sum(flip):.1f}" if real else f"the ways shrink from {sum(now):.1f} to {sum(flip):.1f} mm"), [ref], [a.net, b.net])


def _net_cost(s, nets, moved):
    """Airwires and their crossings for these nets, with pads at moved places {pad name: (x, y)}."""
    total, lines = 0.0, []
    for n in nets:
        at = [moved.get(p.name, (p.x, p.y)) for p in s.by_net[n]]
        for i, j, d in tree(at):
            total += d
            lines.append((n, LineString([at[i], at[j]])))
    return total, lines


def _crossings(lines, rest):
    return sum(a.crosses(b) for (n, a), (m, b) in combinations(lines, 2) if n != m) + sum(a.crosses(b) for (_, a), (_, b) in product(lines, rest))


def _all_lines(s):
    return _net_cost(s, s.signals, {})[1]


def swap(s):
    """Neighbours of one footprint that stand in each other's place."""
    small = [r for r, p in s.by_ref.items() if len(p) == 2 and not s.parts[r].locked]
    every = _all_lines(s)
    for a, b in combinations(small, 2):
        p, q = s.parts[a], s.parts[b]
        if p.lib != q.lib or p.pose[3] != q.pose[3]:
            continue
        size = max(math.dist((x[0].x, x[0].y), (x[1].x, x[1].y)) for x in (s.by_ref[a], s.by_ref[b]))
        if math.dist(p.pose[:2], q.pose[:2]) > 2.5 * size:
            continue
        A, B = s.by_ref[a], s.by_ref[b]
        nets = {x.net for x in A + B} - {s.ground, ""}
        if {x.net for x in A} == {x.net for x in B} or not nets <= set(s.signals):
            continue
        rest = [t for t in every if t[0] not in nets]
        now, lines = _net_cost(s, nets, {})
        cross = _crossings(lines, rest)
        best = None
        for fa, fb in product((0, 1), repeat=2):
            at = {A[i].name: (B[i ^ fa].x, B[i ^ fa].y) for i in (0, 1)} | {B[i].name: (A[i ^ fb].x, A[i ^ fb].y) for i in (0, 1)}
            t, l = _net_cost(s, nets, at)
            t = t, _crossings(l, rest)
            if best is None or (t[1], t[0]) < best[::-1]:
                best = t
        if cross - best[1] < 3 or now - best[0] < size or s.routed and not any(s.lengths[n][1] or s.lengths[n][0] > 1.4 * s.air[n] + 2 for n in nets):
            continue
        yield Finding("swap", 2, p.pose[:2], now - best[0], f"{a} and {b} should change places: {now - best[0]:.1f} mm less way and {cross - best[1]} crossing(s) fewer "
                      f"({names(map(short, nets))})", [a, b], sorted(nets))


def capacitors(s):
    """Supply pins whose capacitor is far, and capacitors whose ground is turned away from the chip's."""
    wanted, pins = {pin for _, pin in s.intent.caps} if s.intent else (), {}
    for p in s.pads:
        if CHIP.match(p.ref) and p.net in {a.net for a, _ in s.bypass.values()}:
            load = s.loads.get(p.net, {}).get(p.name, 0)
            if p.name in wanted and p.net not in s.crystals or p.supply and load <= 0 and p.net in s.rails:     # equal capacitors of one rail may stand in for each other
                pins[p.name] = [c for c, (a, _) in s.bypass.items() if a.net == p.net]
    worst = {}
    pad = {p.name: p for p in s.pads}
    for name, caps in pins.items():
        p = pad[name]
        near = min(((s.bypass[c][0].shape.distance(p.shape), c) for c in caps), default=None)
        if near and near[0] > FAR_MM and near > worst.get((p.ref, p.net), ((0,),))[0]:
            worst[p.ref, p.net] = near, p
    for (d, c), p in worst.values():
        yield Finding("cap far", 3 if d > 2 * FAR_MM else 2, (p.x, p.y), d, f"supply pin {p.name} ({short(p.net)}) has no capacitor beside it: the nearest, {c}, is {d:.1f} mm away", [p.ref, c], [p.net])
    for c, (a, g) in s.bypass.items():
        if s.parts[c].locked:
            continue
        served = [pad[n] for n, caps in pins.items() if c in caps]
        near = min(((a.shape.distance(p.shape), p) for p in served), default=None, key=lambda t: t[0])
        if not near or near[0] > FAR_MM:
            continue
        grounds = [q for q in s.by_ref[near[1].ref] if q.net == s.ground]
        if not grounds:
            continue
        pitch = math.dist((a.x, a.y), (g.x, g.y))
        now = near[0] + min(q.shape.distance(g.shape) for q in grounds)
        flip = near[1].shape.distance(g.shape) + min(q.shape.distance(a.shape) for q in grounds)
        if now - flip > 0.8 and min(q.shape.distance(a.shape) for q in grounds) < pitch:
            yield Finding("cap ground", 2, (g.x, g.y), now - flip, f"{c} has its ground on the side away from {near[1].ref}'s ground pin: turned round, the loop {near[1].name} - {c} - ground is "
                          f"{now - flip:.1f} mm shorter", [c, near[1].ref], [a.net])


def crystal(s):
    for ref, p in s.by_ref.items():
        if not re.match(r"[XY]\d", ref) or len(p) > 6:
            continue
        for q in p:
            if q.net in s.crystals:
                chips = [o for o in s.others(q) if CHIP.match(o.ref)]
                if not chips:
                    continue
                o = min(chips, key=lambda o: o.shape.distance(q.shape))
                d = o.shape.distance(q.shape)
                mm, back = s.lengths[q.net] if s.routed else (0, 0)
                if back > 0:
                    yield Finding("crystal", 3, (q.x, q.y), mm, f"crystal net {short(q.net)} runs {back:.1f} mm on the back", [ref, o.ref], [q.net])
                elif d > 6:
                    yield Finding("crystal", 3 if d > 10 else 2, (q.x, q.y), d, f"crystal {ref} stands {d:.1f} mm from its pin {o.name} ({short(q.net)}" + (f", {mm:.0f} mm of track)" if mm else ")"), [ref, o.ref], [q.net])


# ------------------------------------------------------------------------------------------------------------- tracks

def hops(s):
    """Dives to the back: needless ones, nets that dive again and again, nets that make several others dive."""
    by, under = defaultdict(list), defaultdict(list)
    for h in s.hops:
        if len(h.vias) >= 2:
            by[h.net].append(h)
            if len(h.over) == 1:
                under[h.over[0]].append(h)
    for n, hs in by.items():
        for h in hs:
            c = h.line.centroid
            if not h.near and h.line.length > 1:
                yield Finding("needless hop", 2, (c.x, c.y), h.line.length, f"{short(n)} dives to the back for {h.line.length:.1f} mm although nothing but ground lies over it on the front", [], [n])
        mm = sum(h.line.length for h in hs)
        if n not in s.rails and (len(hs) >= 3 and mm > 8 or len(hs) == 2 and mm > 10):
            c = max(hs, key=lambda h: h.line.length).line.centroid
            yield Finding("hops", 2, (c.x, c.y), mm, f"{short(n)} dives {len(hs)} times to the back ({mm:.0f} mm, {sum(len(h.vias) for h in hs)} vias), under {names(short(m) for h in hs for m in h.over) or 'nothing'}", [], [n])
    for m, hs in under.items():
        if m in s.rails or m not in s.signals:
            continue
        for h in hs:                                        # around each dive: who else goes under the same track here
            here = [g for g in hs if g.line.distance(h.line) < BARRIER_MM]
            nets = sorted({g.net for g in here})
            if len(nets) >= 3:
                c = MultiPoint([g.line.centroid for g in here]).centroid
                yield Finding("barrier", 2, (c.x, c.y), len(nets), f"{names(map(short, nets))} each dive under {short(m)} alone ({sum(len(g.vias) for g in here)} vias): let {short(m)} dive once instead", [], [m, *nets])
                break
        mm, air = s.lengths[m][0], s.air[m]
        if len({h.net for h in hs}) < 3 and mm > 1.4 * air and mm - air > 2.5 and not any(m == n for n, *_ in s.fills):
            h = max(hs, key=lambda h: h.line.length)
            c = h.line.centroid
            yield Finding("avoidable hop", 2, (c.x, c.y), mm - air, f"{short(h.net)} dives only to get under {short(m)}, which itself takes {mm:.0f} mm for {air:.0f}: lead {short(m)} another way", [], [m, h.net])


def detours(s):
    """Tracks much longer than their airwires, and supplies that reach their load the long way."""
    for n in s.signals:
        mm, air = s.lengths[n][0], s.air[n]
        if n in s.rails or any(m == n for m, *_ in s.fills):
            continue
        if mm > 1.6 * air and mm - air > 6:
            p = max(s.by_net[n], key=lambda p: (p.x, p.y))
            yield Finding("detour", 2, (p.x, p.y), mm - air, f"{short(n)} takes {mm:.0f} mm of track for {air:.0f} mm between its pads", sorted({p.ref for p in s.by_net[n]}), [n])
    pad = {p.name: p for p in s.pads}
    for n, pins in s.loads.items():
        if n == s.ground or n not in s.signals:
            continue
        source = max((k for k in pins if k in pad), key=lambda k: pins[k], default=None)
        sinks = [k for k in pins if k in pad and pins[k] < 0 and -pins[k] >= 0.1 * s.current[n]]
        if source is None or not sinks:
            continue
        way = s.way(n).between(source, sinks)
        far = {k: math.dist((pad[k].x, pad[k].y), (pad[source].x, pad[source].y)) for k in sinks if way[k] < 1e6}
        for k in sorted(far, key=lambda k: far[k] - way[k])[:1]:
            d = far[k]
            if way[k] > 1.8 * d and way[k] - d > 6:
                yield Finding("supply detour", 2, (pad[k].x, pad[k].y), way[k] - d, f"{short(n)} goes {way[k]:.0f} mm from {source} to {k}, which are {d:.0f} mm apart", [source, k], [n])


def _need(amp):
    """Track width in mm for 10 K at this current: IPC-2221, outer layer, 35 um."""
    return (amp / (0.048 * 10 ** 0.44)) ** (1 / 0.725) / 1.378 * 0.0254


def necks(s):
    """The narrowest place on a loaded net's way from source to load, when it is thinner than twice the current needs."""
    pad = {p.name: p for p in s.pads}
    for n, pins in s.loads.items():
        if n not in s.signals or s.current[n] < 0.3:
            continue
        big = {k for k, v in pins.items() if abs(v) >= 0.3 * s.current[n] and k in pad}
        source = max(big, key=lambda k: pins[k], default=None)
        if source is None or pins[source] <= 0:
            continue
        lay = {k: unary_union([p.copper[k] for p in s.by_net[n] if k in p.copper] + [LineString(q).buffer(w / 2) for m, l, w, q in s.tracks if m == n and l == k] + [g for m, l, g in s.fills if m == n and l == k]) for k in "FB"}
        holes = [Point(x, y).buffer(d / 2) for m, x, y, d, _ in s.vias if m == n] + [p.shape for p in s.by_net[n] if p.drill]

        def parts(w):
            """The pieces left after everything narrower than w is gone, joined through holes: {piece index: group}, pieces."""
            left = [(k, g.buffer(w / 2)) for k in "FB" for g in pieces(lay[k].buffer(-w / 2)) if not g.is_empty]
            group = list(range(len(left)))
            for h in holes:
                hit = {group[i] for i, (_, g) in enumerate(left) if g.distance(h) < 0.05}
                if hit:
                    group = [min(hit) if g in hit else g for g in group]
            return left, group
        need = _need(2 * s.current[n])
        for sink in sorted(k for k in big if pins[k] < 0):
            limit = min(need, *(min(a - c for a, c in ((pad[k].shape.bounds[2], pad[k].shape.bounds[0]), (pad[k].shape.bounds[3], pad[k].shape.bounds[1]))) for k in (source, sink)))
            left, group = parts(limit * 0.7)

            def side(k):
                return {group[i] for i, (l, g) in enumerate(left) if l in pad[k].copper and g.intersects(pad[k].copper[l])}
            a, b = side(source), side(sink)
            if a & b or not a or not b:
                continue
            ga, gb = (unary_union([left[i][1] for i in range(len(left)) if group[i] in t]) for t in (a, b))
            p, q = nearest_points(ga, gb)
            c = LineString([p, q]).centroid if p != q else p
            low, high = 0.05, 0.7 * limit
            for _ in range(5):
                mid = (low + high) / 2
                left, group = parts(mid)
                low, high = (mid, high) if side(source) & side(sink) else (low, mid)
            yield Finding("neck", 2, (c.x, c.y), limit / low, f"{short(n)} narrows to {low:.2f} mm between {source} and {sink}, carrying {s.current[n]:.2g} A (wants {limit:.2f} mm or more)", [source, sink], [n])
            break


def slots(s):
    """Cuts in the back ground: other nets' copper there, taken together where no ground passes between."""
    ground = unary_union([g for n, l, g in s.fills if n == s.ground and l == "B"])
    if ground.is_empty:
        return
    cut = [(n, LineString(q).buffer(w / 2)) for n, l, w, q in s.tracks if l == "B" and n != s.ground] + [(n, g) for n, l, g in s.fills if l == "B" and n != s.ground]
    cut += [(n, Point(x, y).buffer(d / 2)) for n, x, y, d, _ in s.vias if n != s.ground]
    pins = unary_union([p.shape.buffer(0.6) for p in s.pads if p.drill or "B" in p.copper] + [Point(x, y).buffer(d / 2 + 0.3) for n, x, y, d, _ in s.vias if n == s.ground])
    gaps = s.board.area.buffer(-0.8).difference(ground).difference(pins).buffer(-0.15).buffer(0.2)
    holes = pieces(unary_union([g.buffer(0.3) for _, g in cut]).difference(ground.buffer(-0.15).buffer(0.15)).union(gaps))
    front = [(n, LineString(q)) for n, l, _, q in s.tracks if l == "F" and n != s.ground]
    for g in holes:
        if g.is_empty:
            continue
        box = list(g.minimum_rotated_rectangle.exterior.coords) if g.minimum_rotated_rectangle.geom_type == "Polygon" else [(0, 0)] * 4
        length = max(math.dist(box[0], box[1]), math.dist(box[1], box[2]))
        makers = defaultdict(float)
        for n, c in cut:
            makers[n] += c.intersection(g).area
        makers = sorted((n for n, a in makers.items() if a > 0.1), key=lambda n: -makers[n])
        crossed = {n for n, t in front if n not in makers and t.crosses(g)}
        loud = [n for n in crossed if s.fast.get(n, 99) <= 5]
        if length < (5 if loud else 8) or not makers and len(crossed) < 2:
            continue
        c = g.representative_point()
        yield Finding("slot", 3 if length > 15 and loud else 2, (c.x, c.y), length, f"{names(map(short, makers)) or 'a gap without copper'} cut{'s' if len(makers) < 2 else ''} {length:.0f} mm out of the back ground"
                      + (f"; {names(map(short, loud))} (fast) cross{'es' if len(loud) == 1 else ''} it on the front" if loud else "" if makers else f"; {names(map(short, sorted(crossed)))} cross it on the front"), [], makers)


def starved(s):
    """Exposed ground pads without vias, ground pins far from the plane."""
    vias = [Point(x, y) for n, x, y, *_ in s.vias if n == s.ground] + [Point(p.x, p.y) for p in s.pads if p.net == s.ground and p.drill]
    for ref, pads in s.by_ref.items():
        if not CHIP.match(ref):
            continue
        rest = max((p.shape.area for p in pads if p.net != s.ground), default=0)
        for p in pads:
            if p.net != s.ground or p.drill or p.shape.area < 1.2 or p.shape.area < 2 * rest or len(pads) < 5:
                continue
            k = sum(p.shape.buffer(0.3).contains(v) for v in vias)
            if k < max(2, p.shape.area / 4):
                yield Finding("starved pad", 3 if k < 2 else 2, (p.x, p.y), p.shape.area / (k + 1), f"exposed ground pad {p.name} ({p.shape.area:.1f} mm2) has {k} via(s) to the back plane: heat and current need more", [ref], [p.net])


def beside(s):
    """Other nets' tracks along or under a switch node or a crystal."""
    for noisy, what in [(n, "switch node") for n in s.switching] + [(n, "crystal net") for n in s.crystals]:
        kin = {noisy}
        for _ in range(2):                                  # across one or two small parts: the same circuit
            kin |= {q.net for m in kin - {s.ground} - s.rails for p in s.by_net[m] if len(s.by_ref[p.ref]) <= 4 for q in s.by_ref[p.ref]}
        for layer in "FB":
            metal = unary_union([p.copper[layer] for p in s.by_net[noisy] if layer in p.copper] + [LineString(q).buffer(w / 2) for n, l, w, q in s.tracks if n == noisy and l == layer]
                                + [g for n, l, g in s.fills if n == noisy and l == layer])
            if metal.is_empty:
                continue
            reach, run = metal.buffer(0.5), defaultdict(list)
            for n, l, w, q in s.tracks:
                if l == layer and n != s.ground and n not in s.switching | s.crystals | kin:
                    g = LineString(q).buffer(w / 2).intersection(reach)
                    if not g.is_empty:
                        run[n].append(LineString(q).intersection(metal.buffer(0.5 + w / 2)))
            for n, g in run.items():
                g = unary_union(g)
                if g.length > 4:                            # less is leaving the same chip side by side
                    c = g.centroid
                    yield Finding("beside " + what.split()[0], 2, (c.x, c.y), g.length, f"{short(n)} runs {g.length:.1f} mm within 0.5 mm of the {what} {short(noisy)}", [], [n, noisy])


def taps(s):
    """Dividers and sense pins that take a rail before its output capacitor."""
    pad = {p.name: p for p in s.pads}
    for n in s.rails & set(s.signals):
        coils = [p for p in s.by_net[n] if re.match(r"L\d", p.ref)]
        source = coils[0].name if coils else max((k for k in s.loads.get(n, {}) if k in pad), key=lambda k: s.loads[n][k], default=None)
        caps = [a for a, _ in s.bypass.values() if a.net == n]
        if not source or not caps:
            continue
        sensed = [p for p in s.by_net[n] if p.ref[0] == "R" and len(s.by_ref[p.ref]) == 2 and any(q.net in s.quiet and any({s.ground, q.net} == {z.net for z in s.by_ref[o.ref]} for o in s.by_net[q.net] if o.ref[0] == "R") and any(o.ref == pad[source].ref or coils and CHIP.match(o.ref) and
                  any(z.net == m.net for z in s.by_ref[o.ref] for m in s.by_ref[pad[source].ref]) for o in s.by_net[q.net]) for q in s.by_ref[p.ref] if q.net != n)]
        sensed += [p for p in s.by_net[n] if CHIP.match(p.ref) and re.search(r"FB|SENSE|VOS", p.fn or "")]
        for p in sensed:
            d = s.way(n).between(source, [p.name, *(a.name for a in caps)])
            to = s.way(n).between(p.name, [a.name for a in caps])
            near = [a for a in caps if d[a.name] < 2.5 * min(d[c.name] for c in caps)]
            c = min(near, key=lambda a: d[a.name])
            # the part of the way to a capacitor that the tap's way shares with it
            if d[p.name] < 1e6 and all((d[p.name] + d[a.name] - to[a.name]) / 2 < 0.45 * d[a.name] for a in near):
                yield Finding("tap", 3, (p.x, p.y), d[c.name], f"{p.name} senses {short(n)} at {source}, before the output capacitor {c.ref} ({d[c.name]:.1f} mm further on): take it from the capacitor", [p.ref, c.ref], [n])


def in_pads(s):
    """Vias in the pads of small parts draw the solder off."""
    hit = defaultdict(int)
    for p in s.pads:
        if not p.drill and len(s.by_ref[p.ref]) <= 3 and p.copper:
            b = p.shape.bounds
            if min(b[2] - b[0], b[3] - b[1]) < 1.8 and p.shape.area < 3:
                hit[p.ref] += sum(p.shape.contains(Point(v[1], v[2])) for v in s.vias)
    hit = {r: k for r, k in hit.items() if k}
    if hit:
        r = max(hit, key=hit.get)
        yield Finding("via in pad", 2 if sum(hit.values()) > 3 else 1, s.parts[r].pose[:2], sum(hit.values()), f"{sum(hit.values())} vias in solder pads of small parts: {names(sorted(hit), 8)}", sorted(hit), [])


# -------------------------------------------------------------------------------------------------------------- print

def _box(t):
    return t["shape"].minimum_rotated_rectangle


def _whole(texts):
    return [t for t in texts if re.search(r"\w|[+-]", t["text"])]


def prints(s):
    """Labels that merge, lie under a part, on pads or on vias, or stand nearer to another part."""
    texts = [t for t in _whole(s.texts)]
    merged = defaultdict(list)
    say = lambda t: "'" + " ".join(t["text"].split())[:28] + "'"
    for a, b in combinations(texts, 2):
        if a["side"] != b["side"] or a.get("given") and b.get("given"):
            continue
        gap = a["shape"].distance(b["shape"])
        overlap = gap == 0
        same = abs(a["angle"] - b["angle"]) % 180 < 1 and a["ref"] == b["ref"] == ""
        if same:
            t = math.radians(-a["angle"])
            along = abs((a["x"] - b["x"]) * math.cos(t) + (a["y"] - b["y"]) * math.sin(t))
            across = abs(-(a["x"] - b["x"]) * math.sin(t) + (a["y"] - b["y"]) * math.cos(t))
            same = across < 0.3 * a["height"] and along > across
        if overlap:
            yield Finding("print merges", 1 if a["own"] and b["own"] else 2, (a["x"], a["y"]), 9, f"{say(a)} and {say(b)} overlap", [r for r in (a["ref"], b["ref"]) if r], [])
        elif same and gap < 0.5 * min(a["height"], b["height"]):
            merged[round(a["angle"]) % 180, round(a["y"] if round(a["angle"]) % 180 == 0 else a["x"])].append((a, b, gap))
    for row in merged.values():
        words = sorted({id(t): t for a, b, _ in row for t in (a, b)}.values(), key=lambda t: (round(t["x"], 1), t["y"]))
        yield Finding("print merges", 2, (words[0]["x"], words[0]["y"]), len(row), f"labels run into one word, {min(g for *_, g in row):.1f} to {max(g for *_, g in row):.1f} mm apart: " + " ".join(t["text"].strip() for t in words), [], [])
    pads, over, bad = [(p, p.shape) for p in s.pads], [], defaultdict(list)
    for t in texts:
        if t.get("given"):
            continue
        under = next((r for r, g in s.bodies.items() if s.parts[r].pose[3] == t["side"] and not t["own"] and g.intersection(t["shape"]).area > 0.5 * t["shape"].area), None)
        if under and not re.match(r"(H|MH|TP|JP|FID|LOGO|G)\d", under):
            yield Finding("print hidden", 2, (t["x"], t["y"]), 1, f"{say(t)} is printed under {under}: the fitted part hides it", [under], [])
        on = [p for p, g in pads if t["side"] in p.copper and p.copper[t["side"]].intersection(t["shape"]).area > 0.02]
        if on:
            bad["pads"].append((t, on))
        k = sum(Point(x, y).buffer(d / 2).intersects(t["shape"]) for _, x, y, d, _ in s.vias) if not t["own"] else 0
        if k >= 2:
            over.append((k, t))
    if bad["pads"]:
        t, on = bad["pads"][0]
        yield Finding("print on pads", 1 if all(t["own"] for t, _ in bad["pads"]) else 2, (t["x"], t["y"]), len(bad["pads"]), "print lies on solder pads and will be cut off: "
                      + names([f"{say(t)} on {names([p.name for p in on], 2)}" for t, on in bad["pads"]], 5), [], [])
    if over:
        k, t = max(over, key=lambda q: q[0])
        yield Finding("print on vias", 1, (t["x"], t["y"]), sum(k for k, _ in over), "vias break the letters of " + names([f"{say(t)} ({k})" for k, t in sorted(over, key=lambda q: -q[0])], 5), [], [])
    lost = []
    solid = {r: s.bodies[r] for r in s.parts if r in s.bodies and not r.startswith("REF**")}
    for t in texts:
        if not t["own"] or t["ref"] not in solid:
            continue
        mine = solid[t["ref"]].distance(t["shape"])
        d, other = min(((g.distance(t["shape"]), r) for r, g in solid.items() if r != t["ref"] and s.parts[r].pose[3] == t["side"]), default=(99, ""))
        if d < 0.5 * mine and mine > 0.8 or d < mine and mine > 1.1 or other in s.hidden and d < 2 * mine and mine > 0.3 and other[0] == t["ref"][0]:
            lost.append((mine, t, other, d))
    if lost:
        lost.sort(key=lambda q: -q[0])
        yield Finding("print astray", 2 if any(o in s.hidden and o[0] == t["ref"][0] for _, t, o, _ in lost) else 1, (lost[0][1]["x"], lost[0][1]["y"]), len(lost), "references nearer to another part than to their own: "
                      + names([f"{t['ref']} stands at {o}{', which has none,' if o in s.hidden and o[0] == t['ref'][0] else ''} ({m:.1f} mm from its part)" for m, t, o, _ in lost], 6), [t["ref"] for _, t, *_ in lost], [])


def connectors(s):
    """Connectors, switches and test points without a name."""
    words = [t for t in _whole(s.texts) if not t["own"]]
    yield from _numbers(s, words)
    bare, points = [], []
    plugs = {r: MultiPoint([(p.x, p.y) for p in s.by_ref[r]]).convex_hull.buffer(0.8).union(s.bodies.get(r, Point())) for r in s.parts if CONNECTOR.match(r) and s.by_ref[r]}
    for ref, g in plugs.items():
        near = [t for t in words if t["shape"].distance(g) < 2 or t["shape"].distance(g) < 4 and min(plugs, key=lambda r: plugs[r].distance(t["shape"])) == ref]
        if not near:
            bare.append(ref)
            continue
    for r in s.parts:
        nets = {p.net for p in s.by_ref[r]} & set(s.signals) - s.rails
        if re.match(r"S(W)?\d", r) and len(nets) >= 2:
            k = sum(t["shape"].distance(s.bodies[r]) < 3 and min((q for q in s.bodies if CONNECTOR.match(q) or q[0] == "S"), key=lambda q: s.bodies[q].distance(t["shape"])) == r for t in words)
            if k < len(nets):
                yield Finding("no print", 2, s.parts[r].pose[:2], len(nets) - k, f"{r} switches {names(map(short, sorted(nets)))}, but {['nothing is', 'only one label is'][k] if k < 2 else f'only {k} labels are'} printed at it", [r], [])
        if re.match(r"TP\d", r) and s.by_ref[r]:
            g = unary_union([p.shape for p in s.by_ref[r]])
            if not any(t["shape"].distance(g) < 2.5 for t in words):
                points.append(r)
    if bare:
        yield Finding("no print", 2, s.parts[bare[0]].pose[:2], len(bare), f"nothing printed tells what {names(bare, 8)} {'is' if len(bare) == 1 else 'are'} for", bare, [])
    if points:
        yield Finding("no print", 1, s.parts[points[0]].pose[:2], len(points), "test points without their signal's name: " + names([f"{r} ({short(s.by_ref[r][0].net)})" for r in points], 6), points, [])


def _numbers(s, words):
    """Parts of a row that stand nearer to another member's printed number than to their own."""
    digits = {t["text"].strip(): t for t in words if re.fullmatch(r"\d", t["text"].strip())}
    if len(digits) < 3 or sorted(map(int, digits)) != list(range(min(map(int, digits)), min(map(int, digits)) + len(digits))):
        return
    marks = [digits[k] for k in sorted(digits)]
    rows = defaultdict(list)
    for r, p in s.parts.items():
        if re.match(r"(D|LED|J|SW|TP)\d", r):
            rows[re.sub(r"\d", "", r), p.lib].append(r)
    for refs in rows.values():
        refs.sort(key=lambda r: int(re.search(r"\d+", r)[0]))
        if len(refs) != len(marks):
            continue
        near = [min(range(len(marks)), key=lambda k: s.bodies[r].distance(marks[k]["shape"])) for r in refs]
        wrong = [(r, k, i) for i, (r, k) in enumerate(zip(refs, near)) if i != k]
        if 2 * len(wrong) > len(refs):
            yield Finding("wrong number", 3, s.parts[wrong[0][0]].pose[:2], len(wrong), "read with the wrong number: " + names([f"{r} stands at '{marks[k]['text']}' but belongs to '{marks[i]['text']}'" for r, k, i in wrong], 3), [r for r, *_ in wrong], [])


PLACED = (turned, swap, capacitors, crystal, prints, connectors)
ROUTED = (hops, detours, necks, slots, starved, beside, taps, in_pads)


def check(board_path, intent=None, loads=None, given=None):
    """[Finding], worst first. `given`: the board as it was handed out; its print is not judged."""
    s = Sheet(board_path, intent, loads)
    if given:
        old = {(t["text"], round(t["x"], 2), round(t["y"], 2)) for t in Sheet(given).texts if not t["own"]}
        for t in s.texts:
            t["given"] = (t["text"], round(t["x"], 2), round(t["y"], 2)) in old
    out = [f for rule in PLACED + (ROUTED if s.routed else ()) for f in rule(s)]
    out = [f for f in out if f.level]
    order = {k: i for i, k in enumerate(dict.fromkeys(f.kind for f in out))}
    return sorted(out, key=lambda f: (-f.level, order[f.kind], -f.size))


def report(findings, each=4):
    """The findings as text, at most `each` of a kind in full: '!' send back, '+' worth fixing, '-' cosmetic."""
    if not findings:
        return "LINT: nothing found"
    out, seen = [f"LINT: {len(findings)} findings (! send back, + worth fixing, - cosmetic)"], defaultdict(list)
    for f in findings:
        seen[f.kind].append(f)
    for f in findings:
        same = seen[f.kind]
        i = next(i for i, g in enumerate(same) if g is f)
        if i < each:
            out.append(f"  {f}")
        elif i == each:
            out.append(f"  {'?-+!'[f.level]} {f.kind:14} {len(same) - each} smaller: " + names([short(g.nets[0]) if g.nets else g.refs[0] if g.refs else f"({g.at[0]:.0f},{g.at[1]:.0f})" for g in same[each:]], 8))
    return "\n".join(out)
