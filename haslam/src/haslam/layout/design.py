# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The board as the kit sees it, the design file, and placement.

A design file is Python run by its author on their own machine (it is code: never run one from a source you do not trust).
Its upper-case names are read: PLACE before the `# --- COPPER` line; the copper tables after it, where pin() and under()
know the placed parts.
"""
from __future__ import annotations

import hashlib
import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

import numpy as np
import shapely
from scipy.optimize import brentq
from scipy.special import ellipk
from shapely import affinity
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union
from shapely.strtree import STRtree

from haslam import proc

DIRECTION = {"E": (1, 0), "W": (-1, 0), "N": (0, -1), "S": (0, 1)}
GROUND_NAMES = ("GND", "/GND", "GNDD", "VSS")
OTHER_SIDE = {"F": "B", "B": "F"}
COPPER_LINE = re.compile(r"(?m)^# --- COPPER.*$")
BASE_LINE = re.compile(r"#\s*base:\s*(\S+)")
KICAD_SIDE = Path(__file__).with_name("kicad_side.py")
SEARCH_MM = 4.0         # how far by() looks for a free place
SNAP_MM = 0.05          # a typed position that misses by no more is moved
TOUCH_MM = 0.015        # courtyards keep this apart: KiCad reports touching ones as overlapping


class DesignError(Exception):
    """The design file asks for something that does not exist or cannot be read."""


def r3(v):
    return round(float(v), 3)


def polygon(rings):
    """[[outer, hole, ..], ..] as one shape."""
    return unary_union([Polygon(r[0], r[1:]).buffer(0) for r in rings])


def pieces(shape):
    return list(shape.geoms) if hasattr(shape, "geoms") else [shape]


def kicad(*args, timeout=900):
    """Run kicad_side.py under KiCad's Python."""
    from haslam.board.pcbnew_io import kicad_python
    r = proc.run("layout-kicad", [*kicad_python(), str(KICAD_SIDE), *map(str, args)], capture_output=True, text=True, timeout=timeout)
    if r.returncode:
        raise RuntimeError(f"KiCad's Python failed ({args[0]}):\n{(r.stdout + r.stderr)[-1500:]}")


class Part:
    """A footprint in its own frame (rotation 0, front) plus a pose (x, y, rotation, side)."""

    def __init__(self, d):
        self.ref, self.value, self.lib, self.locked = d["ref"], d["value"], d["lib"], d["locked"]
        self.pose = (d["x"], d["y"], d["rot"], d["side"])
        self.court = polygon(d["court"])
        self.pads = [dict(p, shape={k: polygon(v) for k, v in p["shape"].items()}) for p in d["pads"]]

    @property
    def two_pads(self):
        return len(self.pads) == 2

    def place(self, shape, pose=None):
        x, y, rot, side = pose or self.pose
        if side == "B":
            shape = affinity.scale(shape, 1, -1, origin=(0, 0))
        return affinity.translate(affinity.rotate(shape, -rot, origin=(0, 0)), x, y)

    def body(self, pose=None):
        return self.place(self.court, pose)

    def centre(self, pad):
        """The pad's position on the board."""
        return self.place(Point(pad["x"], pad["y"]))

    def pad(self, number, pose=None):
        found = [p for p in self.pads if p["num"] == str(number)]
        if not found:
            raise DesignError(f"{self.ref} has no pad {number}; pads: {' '.join(sorted({p['num'] for p in self.pads}))}")
        return self.place(unary_union([g for p in found for g in p["shape"].values()]), pose)

    def copper(self, pad):
        """{layer: shape} of a pad at the current pose."""
        back = self.pose[3] == "B"
        return {OTHER_SIDE[k] if back else k: self.place(g) for k, g in pad["shape"].items()}


@dataclass
class By:
    """A place relative to another part's pad: see SKILL.md."""
    pad: str
    at: str
    side: str
    gap: float | None = None
    shift: float = 0.0
    turn: float = 0
    layer: str | None = None
    fit: bool = True


def open_board(path, cache="work"):
    """The Board of a .kicad_pcb file. KiCad reads it once; its geometry is kept in the cache folder."""
    path, cache = Path(path).resolve(), Path(cache)
    if not path.exists():
        raise DesignError(f"no board {path}")
    cache.mkdir(parents=True, exist_ok=True)
    key = hashlib.sha1(path.read_bytes() + KICAD_SIDE.read_bytes()).hexdigest()[:12]
    geometry = cache / f".geometry-{key}.json"
    if not geometry.exists():
        kicad("export", path, geometry)
    return Board(json.loads(geometry.read_text(encoding="utf-8")), path)


class Board:
    def __init__(self, d, path=None):
        """d: what kicad_side.export writes."""
        self.path = path
        if d["copper"] != 2:
            raise DesignError(f"the board has {d['copper']} copper layers; the layout kit handles two")
        self.parts = {p["ref"]: Part(p) for p in d["parts"]}
        self.area, self.nets, self.rules = polygon(d["outline"]), d["nets"], d["rules"]
        self._keepouts = [dict(k, poly=polygon(k["poly"])) for k in d["keep"]]
        self.texts = d.get("texts", [])
        self.pins = {}                                      # net -> [REF.PAD]
        for p in self.parts.values():
            for q in p.pads:
                self.pins.setdefault(q["net"], []).append(f"{p.ref}.{q['num']}")
        self.ground = next((n for n in GROUND_NAMES if n in self.nets), None)
        self.unplaced = set()

    @property
    def keepouts(self):
        """Rule areas; a footprint's own ones move with it."""
        return [dict(k, poly=self.parts[k["ref"]].place(k["poly"])) if k["ref"] else k for k in self._keepouts]

    @property
    def edge(self):
        return max(self.rules["edge"], 0.2)

    def routable(self):
        """{net: [REF.PAD]} of the nets with something to connect."""
        return {n: p for n, p in self.pins.items() if n and not n.startswith("unconnected-") and len(p) > 1}

    def placed(self):
        return [p for p in self.parts.values() if p.ref not in self.unplaced]

    def pads(self):
        """(part, pad, {layer: shape}) of every placed part."""
        for p in self.placed():
            for q in p.pads:
                yield p, q, p.copper(q)

    def pin(self, name):
        ref, _, number = name.partition(".")
        if ref not in self.parts:
            raise DesignError(f"no part {ref} ({name})")
        c = self.parts[ref].pad(number).centroid
        return r3(c.x), r3(c.y)

    def under(self, ref, grow=0.0):
        """The largest box between a chip's pads."""
        p = self.parts[ref]
        x0, y0, x1, y1 = p.court.buffer(-0.3, join_style=2).bounds
        pads = unary_union([g for q in p.pads if not q["drill"] for g in q["shape"].values()])
        bounds = [g.bounds for g in pieces(pads)]
        xs = sorted(v for v in {x0, x1, *(v for b in bounds for v in (b[0] - 0.2, b[2] + 0.2))} if x0 <= v <= x1)
        ys = sorted(v for v in {y0, y1, *(v for b in bounds for v in (b[1] - 0.2, b[3] + 0.2))} if y0 <= v <= y1)
        best = None
        for a, c in combinations(xs, 2):
            for b, d in combinations(ys, 2):
                if (best is None or (c - a) * (d - b) > best.area) and not box(a, b, c, d).intersects(pads):
                    best = box(a, b, c, d)
        if best is None:
            raise DesignError(f"under({ref!r}): no free area between its pads (an exposed pad fills it?)")
        return p.place(best.buffer(grow, join_style=2))

    def strip(self, *args):
        """The area within half a width of the line through pads or points: strip('U3.4', 'C5.2', 1.2). KiCad cuts it back around others."""
        *points, width = args
        return LineString([self.pin(t) if isinstance(t, str) else t for t in points]).buffer(width / 2)

    def _thing(self, name):
        """A pad (U3.4) or a whole part (U3) as a shape."""
        ref, _, number = name.partition(".")
        if ref not in self.parts:
            raise DesignError(f"no part {ref} ({name})")
        return self.parts[ref].pad(number) if number else unary_union([g for q in self.parts[ref].pads for g in self.parts[ref].copper(q).values()])

    def between(self, a, b):
        """The middle of the gap between two parts or pads: between('C5', 'C6.1')."""
        p, q = shapely.ops.nearest_points(self._thing(a), self._thing(b))
        return r3((p.x + q.x) / 2), r3((p.y + q.y) / 2)

    # -- placement ----------------------------------------------------------------------------------------------

    def place(self, table):
        """Apply a PLACE table; returns remarks (overlaps, parts pushed away, parts missing)."""
        unknown = [r for r in table if r not in self.parts]
        if unknown:
            raise DesignError("PLACE: no part " + ", ".join(unknown))
        notes, done = [], [p for p in self.parts.values() if p.locked]
        for ref, want in self._ordered(table, {p.ref for p in done}):
            p = self.parts[ref]
            if p.locked:
                notes.append(f"{ref} is locked: its entry is ignored")
                continue
            if isinstance(want, By):
                self._place_by(p, want, done, notes)
            else:
                p.pose = (float(want[0]), float(want[1]), float(want[2]) % 360, want[3] if len(want) > 3 else "F")
                self._snap(p, done, notes)
            done.append(p)
        self.unplaced = {p.ref for p in self.parts.values() if not p.locked and p.ref not in table}
        if self.unplaced:
            notes.append("not placed: " + " ".join(sorted(self.unplaced)))
        return notes + self._placement_faults()

    @staticmethod
    def _ordered(table, known):
        """In the author's order, but a part waits for the one it refers to."""
        todo, known = list(table.items()), set(known)
        while todo:
            i = next((i for i, (_, w) in enumerate(todo) if not isinstance(w, By) or w.at.split(".")[0] in known), None)
            if i is None:
                raise DesignError("PLACE: these wait for a part that is never placed: " + ", ".join(f"{r} -> {w.at}" for r, w in todo))
            known.add(todo[i][0])
            yield todo.pop(i)

    def _place_by(self, p, want, done, notes):
        dx, dy = DIRECTION[want.side]
        ref, _, number = want.at.partition(".")
        target, side = self.parts[ref].pad(number), want.layer or "F"
        a = math.radians(want.turn)
        # the pad looks back at the target, the body lies away from it; a turn rotates that direction
        look = (-dx * math.cos(a) + dy * math.sin(a), -dx * math.sin(a) - dy * math.cos(a))

        def facing(rot):
            g, o = p.pad(want.pad, (0, 0, rot, side)).centroid, p.body((0, 0, rot, side)).centroid
            return round((g.x - o.x) * look[0] + (g.y - o.y) * look[1], 6)
        rot = max((0, 90, 180, 270), key=facing)
        pad = p.pad(want.pad, (0, 0, rot, side))
        t, b = target.bounds, pad.bounds
        along = {"E": t[2] - b[0], "W": t[0] - b[2], "N": t[1] - b[3], "S": t[3] - b[1]}[want.side]
        cx, cy = target.centroid.x - pad.centroid.x, target.centroid.y - pad.centroid.y
        gap0 = 0.15 if want.gap is None else want.gap

        def pose(gap, shift):
            return (r3(along + dx * gap if dx else cx + shift), r3(along + dy * gap if dy else cy + shift), rot, side)
        if not want.fit:
            p.pose = pose(gap0, want.shift)
            return
        free = self._free_test(p, side, done)
        steps = sorted(((abs(s) + 1.5 * g, g, s) for g in np.arange(0, SEARCH_MM + 0.01, 0.05) for s in np.arange(-SEARCH_MM, SEARCH_MM + 0.01, 0.1)),
                       key=lambda q: q[0])
        for _, g, s in steps:
            p.pose = pose(gap0 + g, want.shift + s)
            if free(p.pose):
                if g + abs(s) > 1.0:
                    notes.append(f"note {p.ref}: pushed {g:.1f} mm away and {s:+.1f} mm along from {want.at}: the place was taken")
                return
        p.pose = pose(gap0, want.shift)
        notes.append(f"{p.ref}: no free place within {SEARCH_MM:g} mm of {want.at} on its {want.side} side")

    def _snap(self, p, done, notes):
        """A typed position that overlaps, touches or leaves the board by SNAP_MM or less moves to the nearest place that does not."""
        free, inset, (x, y, rot, side) = self._free_test(p, p.pose[3], done), self.area.buffer(-self.edge), p.pose
        pads = unary_union([p.place(g) for q in p.pads for g in q["shape"].values()])

        def fits(dx, dy):
            return free((x + dx, y + dy, rot, side)) and (pads.is_empty or inset.contains(affinity.translate(pads, dx, dy)))
        if fits(0, 0):
            return
        steps = [i * 0.01 for i in range(-7, 8)]
        near = sorted((math.hypot(dx, dy), dx, dy) for dx in steps for dy in steps)
        best = next(((dx, dy) for d, dx, dy in near if d <= SNAP_MM + TOUCH_MM + 0.005 and fits(dx, dy)), None)
        if best:
            p.pose = (r3(x + best[0]), r3(y + best[1]), rot, side)
            notes.append(f"note {p.ref}: snapped by ({best[0]:.2f},{best[1]:.2f}) mm to clear its neighbour or the edge")

    def _free_test(self, p, side, done):
        same = STRtree([q.body() for q in done if q.pose[3] == side])
        holes = [q.place(unary_union(list(h["shape"].values()))).buffer(0.25)
                 for q in done if q.pose[3] != side for h in q.pads if h["drill"] and h["shape"]]
        inside = self.area.buffer(-0.05)

        def free(pose):
            g = p.body(pose)
            return (inside.contains(g.buffer(-0.01)) and not len(same.query(g, "dwithin", TOUCH_MM))
                    and not any(h.intersects(g) for h in holes))
        return free

    def _placement_faults(self):
        out, parts = [], self.placed()
        tree = STRtree([p.body() for p in parts])
        for i, p in enumerate(parts):
            g = p.body()
            for j in tree.query(g, "dwithin", TOUCH_MM - 0.005):
                if j <= i:
                    continue
                if parts[j].pose[3] != p.pose[3]:       # back to back: only a drilled pad reaches through
                    if any(b.body().intersects(a.place(unary_union(list(q["shape"].values())))) for a, b in ((p, parts[j]), (parts[j], p))
                           if not (a.locked and b.locked) for q in a.pads if q["drill"] and q["shape"]):
                        out.append(f"{p.ref} and {parts[j].ref}: a drilled pad of one comes through the body of the other")
                    continue
                a = parts[j].body().intersection(g)
                if a.area > 1e-6:
                    b = a.bounds
                    out.append(f"OVERLAP {p.ref} {parts[j].ref} by {b[2] - b[0]:.2f} x {b[3] - b[1]:.2f} mm at ({a.centroid.x:.1f},{a.centroid.y:.1f})")
                elif not (p.locked and parts[j].locked):
                    out.append(f"{p.ref} and {parts[j].ref}: courtyards touch, which KiCad reports as an overlap: {TOUCH_MM} mm apart is enough")
            if p.locked:
                continue
            pads = unary_union([p.place(x) for q in p.pads for x in q["shape"].values()])
            if pads.is_empty:                           # a logo or a mark
                continue
            if not self.area.buffer(-self.edge).contains(pads):
                out.append(f"{p.ref}: pads outside the board or closer than {self.edge} mm to its edge")
            elif not self.area.buffer(0.01).contains(g):
                out.append(f"{p.ref}: body crosses the board edge")
        return out

    def crystal_nets(self):
        return {q["net"] for p in self.placed() if re.match(r"[XY]\d", p.ref) and len(p.pads) < 7 for q in p.pads if q["net"] and q["net"] != self.ground}

    def airwires(self):
        """{net: length of its shortest tree between pads}, ground left out."""
        out = {}
        for n, names in self.routable().items():
            xy = np.array([self.pin(x) for x in dict.fromkeys(names) if x.split(".")[0] not in self.unplaced])
            if n == self.ground or len(xy) < 2:
                continue
            d = np.hypot(*(xy[:, None] - xy[None]).transpose(2, 0, 1))
            near, left, total = d[0].copy(), set(range(1, len(xy))), 0.0
            while left:
                k = min(left, key=near.__getitem__)
                total += near[k]
                left.discard(k)
                near = np.minimum(near, d[k])
            out[n] = total
        return out


class Design:
    """The tables of a design file, after placement."""
    TABLES = dict(PLACE={}, POURS=[], TRACKS=[], VIAS=[], WIDTH={}, FAT={}, ONLY={}, FACTS={}, DENSE={}, KEEP=[],
                  OPT={}, LABELS={}, TEXTS=[], FIRST=[], REDO=[], CARRIES={}, SERVES={}, QUIET=[])

    def __init__(self, path, board):
        self.path, self.board = Path(path), board
        self.names = {k: type(v)(v) for k, v in self.TABLES.items()}
        self.names.update(by=lambda pad, at, side, **k: By(str(pad), at, side, **k), pin=board.pin, under=board.under, strip=board.strip, between=board.between, board=board, math=math)
        files = self._files(self.path)
        early = [self._run(file, 0) for file in files]
        self.notes = board.place(self.names["PLACE"])
        for file, tables in zip(files, early):
            self._run(file, 1)
            for k, table in tables.items():             # what a variant says above its copper line still beats the base's copper section
                self.names[k] = {**self.names[k], **table}

    def __getattr__(self, name):
        try:
            return self.__dict__["names"][name]
        except KeyError:
            raise AttributeError(name) from None

    @classmethod
    def _files(cls, path):
        """[(path, code above the copper line, code below)], the base design's first."""
        text = path.read_text(encoding="utf-8")
        above, *below = COPPER_LINE.split(text, maxsplit=1)
        own = path, above, "\n" * above.count("\n") + below[0] if below else ""       # line numbers as in the file
        m = BASE_LINE.match(text)
        if not m:
            return [own]
        found = [b for b in (path.parent / m[1], Path(m[1])) if b.is_file()]       # beside the design file, else from the working folder
        if not found:
            raise DesignError(f"{path.name}: its base {m[1]} is neither beside it nor in the working folder")
        return [*cls._files(found[0]), own]

    def _run(self, file, part):
        """Run one part of a file; returns the entries its dict tables give. A table assigned anew adds to the one before."""
        path, *code = file
        before, given = dict(self.names), {}
        exec(compile(code[part], str(path), "exec"), self.names)
        for k, empty in self.TABLES.items():
            new = self.names[k]
            if not isinstance(new, (list, tuple) if isinstance(empty, list) else dict):
                raise DesignError(f"{path.name}: {k} must be a {type(empty).__name__}")
            if new is before[k]:
                continue
            if isinstance(new, dict):
                given[k] = new
                self.names[k] = {**before[k], **new}
            elif part == 0 and code[1]:
                raise DesignError(f"{path.name}: {k} belongs below the line '# --- COPPER'")
        return given


def line_impedance(width, gap, height, er):
    """Ohms of a track between ground pours at `gap`, over a ground plane `height` below (conformal mapping, copper without
    thickness; it holds for a gap below the height and reads high for a pour farther off)."""
    def ratio(k):
        return ellipk(k * k) / ellipk(1 - k * k)
    a, b = width, width + 2 * gap
    air, below = ratio(a / b), ratio(math.tanh(math.pi * a / (4 * height)) / math.tanh(math.pi * b / (4 * height)))
    effective = (1 + er * below / air) / (1 + below / air)
    return 60 * math.pi / math.sqrt(effective) / (air + below)


def line_width(ohms, gap, height, er):
    """The width that gives this impedance."""
    return brentq(lambda w: line_impedance(w, gap, height, er) - ohms, 0.01 * height, 4 * height)


def _line_widths(board):
    """The widths a 50 ohm line needs on this board: exact arithmetic is not a designer's job."""
    from haslam.board.kicad_file import load
    s = load(board.path).stackup
    height, er = s.gaps[0], s.er[0]
    return (f"50 ohm front track over unbroken back ground ({height:g} mm, er {er:g}, {s.source}): " +
            ", ".join(f"{line_width(50, gap, height, er):.2f} mm wide with ground pour {gap:g} mm beside it" for gap in (0.2, 0.3, 0.5)))


def describe(board):
    """Everything a designer needs to know about the input, as text."""
    x0, y0, x1, y1 = board.area.bounds
    out = [f"board x {x0:.2f}..{x1:.2f}, y {y0:.2f}..{y1:.2f} (y points down), 2 copper layers; rules {board.rules}"]
    outline = max(pieces(board.area), key=lambda g: g.area).simplify(0.05)
    out.append("outline " + " ".join(f"({x:.1f},{y:.1f})" for x, y in list(outline.exterior.coords)[:-1][:40]))
    project = board.path and board.path.with_suffix(".kicad_pro")
    if project and project.exists():
        rules = json.loads(project.read_text(encoding="utf-8")).get("board", {}).get("design_settings", {}).get("rules", {})
        out.append(f"silkscreen text: height at least {rules.get('min_text_height', '?')}, thickness {rules.get('min_text_thickness', '?')}")
    classes = {}
    for n, c in board.nets.items():
        classes.setdefault(tuple(c.values()), []).append(n)
    most = max(map(len, classes.values()))
    for (width, clearance, via, drill), nets in classes.items():
        out.append(f"net class track {width} clearance {clearance} via {via}/{drill}: {'all others' if len(nets) == most else ' '.join(nets)}")
    for k in board.keepouts:
        if not (k["tracks"] or k["vias"] or k["pour"]):
            continue
        out.append(f"keepout {'of ' + k['ref'] + ', moves with it, ' if k['ref'] else ''}{[r3(v) for v in k['poly'].bounds]} {'/'.join(k['layers'])}: no " + ", ".join(w for w in ("tracks", "vias", "pour") if k[w]))
    for layer in dict.fromkeys(t["layer"] for t in board.texts if "Silk" in t["layer"]):
        out.append(f"printed on {layer}: " + " ".join(f"{t['text'].strip()!r}({t['x']:.1f},{t['y']:.1f})" for t in board.texts if t["layer"] == layer))
    if board.path:
        out.append(_line_widths(board))
    out.append("\nPARTS at rotation 0, front: ref value [courtyard w x h] size of its pads | number~function:net(x,y; TH = through hole; its size where it differs)")
    for p in sorted(board.parts.values(), key=lambda p: (not p.locked, -len(p.pads), p.ref)):
        out.append(_describe_part(p))
    out.append("\nNETS")
    out += [f"{n}: {' '.join(dict.fromkeys(w))}" for n, w in sorted(board.routable().items(), key=lambda t: -len(t[1]))]
    return "\n".join(out)


def _describe_part(p):
    b, groups = p.court.bounds, {}
    for q in p.pads:
        groups.setdefault((q["num"], q["net"]), []).append(q)
    def size(q):
        if not q["shape"]:
            return f"{q['drill']:g} hole"
        x0, y0, x1, y1 = next(iter(q["shape"].values())).bounds
        return f"{x1 - x0:.2f}x{y1 - y0:.2f}"
    pads, usual = [], Counter(map(size, p.pads)).most_common(1)[0][0] if p.pads else ""
    for (number, net), qs in groups.items():
        q = qs[0]
        name = f"~{q['fn']}" if q["fn"] and len(p.pads) > 3 and q["fn"].split("/")[-1] not in net else ""
        extra = "".join([f",x{len(qs)}" if len(qs) > 1 else "", ",TH" if q["drill"] else "", f",{size(q)}" if size(q) != usual else "", ",back" if list(q["shape"]) == ["B"] else ""])
        pads.append(f"{number or 'hole'}{name}:{net.replace('unconnected-', 'nc-') or '-'}({q['x']:.2f},{q['y']:.2f}{extra})")
    where = f" LOCKED at ({p.pose[0]:g},{p.pose[1]:g},{p.pose[2]:g}){p.pose[3]}" if p.locked else ""
    c = p.court.centroid
    offset = f" centre offset ({c.x:.2f},{c.y:.2f})" if math.hypot(c.x, c.y) > 0.1 else ""
    return f"{p.ref} {p.value} [{b[2] - b[0]:.2f}x{b[3] - b[1]:.2f}] pads {usual}{where}{offset} | {' '.join(pads)}"
