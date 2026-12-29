# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""python -m haslam.layout.search DESIGN.py --board B [--sims 300] [--jobs 24]: small variations of one floorplan, judged by routing and simulation.

A candidate is a table of poses plus a few copper choices ("genes"). The design's hand copper follows the parts. Children of the
nondominated set are made by a few moves under a cheap estimate, routed, and simulated if the routing is complete."""
from __future__ import annotations

import argparse
import contextlib
import io
import json
import math
import random
import re
import shutil
import time
from concurrent.futures import FIRST_COMPLETED, ProcessPoolExecutor, wait
from pathlib import Path

import numpy as np
import shapely
from numba import njit
from shapely.geometry import LineString, Point, box

from . import copper, measure
from .copper import _box_or_polygon
from .design import TOUCH_MM, Design, kicad, open_board
from .__main__ import _copy_project

VIA = 1.5               # mm of front track a via is worth: the router's own price
CROSS = 2 * VIA + 2     # a crossing: two vias and some millimetres on the back
BLOCK = 1.5             # a foreign pad in the way: a detour
PRECIOUS = 3.0
QUIET_NAMES = re.compile(r"(^|[/_-])(FB|V?SENSE|USB_?D[PNM+-]|USBC?_D[PNM]|XIN|XOUT|S?CLK|SCK|D[+-])\d*$", re.I)
FIXED_REFS = re.compile(r"(J|SW|H|MH|P|CN|BT)\d")
TORN_MM = 1.0           # its ends moving apart by more: the shape is dropped, the router and the widening replace it
FOLLOW_MM = 3.0         # hand copper this near a pad of its net moves with it


# -- the cheap estimate ------------------------------------------------------------------------------------------------

@njit(cache=True)
def _estimate(xy, half, net, weight, order, start, pins, caps, chip_gnd, chip_start):
    """[weighted airwire mm, weighted crossings, foreign pads in the way, loops of the supply pins mm, mm of the precious nets,
    mm from each capacitor to its nearest pin]."""
    seg = np.empty((len(xy), 6))
    m = 0
    out = np.zeros(6)
    for k in range(len(start) - 1):
        a, b = start[k], start[k + 1]
        n = b - a
        w = weight[k]
        near = np.full(n, 1e9)
        frm = np.zeros(n, np.int64)
        done = np.zeros(n, np.bool_)
        cur = 0
        done[0] = True
        for _ in range(n - 1):
            i = order[a + cur]
            best, at = 1e18, -1
            for j in range(n):
                if done[j]:
                    continue
                q = order[a + j]
                d = math.hypot(xy[i, 0] - xy[q, 0], xy[i, 1] - xy[q, 1])
                if d < near[j]:
                    near[j] = d
                    frm[j] = i
                if near[j] < best:
                    best, at = near[j], j
            done[at] = True
            cur = at
            if best > 0:
                p, q = frm[at], order[a + at]
                seg[m] = (xy[p, 0], xy[p, 1], xy[q, 0], xy[q, 1], float(k), w)
                m += 1
                out[0] += w * best
                if w > 1:
                    out[4] += best
    for i in range(m):
        ax, ay, bx, by, k, w = seg[i]
        for j in range(i):
            if seg[j, 4] == k:
                continue
            cx, cy, dx, dy = seg[j, 0], seg[j, 1], seg[j, 2], seg[j, 3]
            s1 = (bx - ax) * (cy - ay) - (by - ay) * (cx - ax)
            s2 = (bx - ax) * (dy - ay) - (by - ay) * (dx - ax)
            if s1 * s2 >= 0:
                continue
            s3 = (dx - cx) * (ay - cy) - (dy - cy) * (ax - cx)
            s4 = (dx - cx) * (by - cy) - (dy - cy) * (bx - cx)
            if s3 * s4 < 0:
                out[1] += min(w, seg[j, 5])        # the lesser of the two gives way
        ex, ey = bx - ax, by - ay
        for q in range(len(xy)):
            if net[q] == int(k) or half[q, 0] <= 0:
                continue
            lo, hi = 0.0, 1.0
            for o, e, c, h in ((ax, ex, xy[q, 0], half[q, 0]), (ay, ey, xy[q, 1], half[q, 1])):
                if abs(e) < 1e-9:
                    if abs(o - c) > h:
                        hi = -1.0
                    continue
                t0, t1 = (c - h - o) / e, (c + h - o) / e
                if t0 > t1:
                    t0, t1 = t1, t0
                lo, hi = max(lo, t0), min(hi, t1)
            if hi > lo:
                out[2] += 1
    for i in range(len(pins)):
        p, c = pins[i]
        best = 1e9
        for j in range(len(caps)):
            s, g = caps[j]
            if net[s] != net[p]:
                continue
            d = math.hypot(xy[p, 0] - xy[s, 0], xy[p, 1] - xy[s, 1])
            back = 1e9
            for r in range(chip_start[c], chip_start[c + 1]):
                q = chip_gnd[r]
                back = min(back, math.hypot(xy[q, 0] - xy[g, 0], xy[q, 1] - xy[g, 1]))
            best = min(best, d + back)
        if best < 1e9:
            out[3] += best
    for j in range(len(caps)):                      # and each capacitor at some pin of its supply, bulk ones too
        best = 1e9
        for i in range(len(pins)):
            if net[pins[i, 0]] == net[caps[j, 0]]:
                best = min(best, math.hypot(xy[pins[i, 0], 0] - xy[caps[j, 0], 0], xy[pins[i, 0], 1] - xy[caps[j, 0], 1]))
        if best < 1e9:
            out[5] += best
    return out


class Space:
    """Poses of the movable parts, their legality, and the estimate."""

    def __init__(self, board, design):
        self.b, self.d = board, design
        self.refs = [p.ref for p in board.placed()]
        self.home = {r: board.parts[r].pose for r in self.refs}
        self.area = board.area.buffer(0.01)
        self.pad_area = board.area.buffer(-board.edge)
        shapely.prepare(self.area)
        shapely.prepare(self.pad_area)
        live = board.routable()
        self.movable = [r for r in self.refs if not board.parts[r].locked and not FIXED_REFS.match(r) and any(q["net"] in live for q in board.parts[r].pads)
                        and self.area.contains(board.parts[r].body())]
        self.shapes, self.index = {}, {r: i for i, r in enumerate(self.refs)}
        self.precious = {n for n in live if n != board.ground and (n in design.FIRST or n in board.crystal_nets() or QUIET_NAMES.search(n))}
        nets = [n for n in live if n != board.ground]
        number = {n: i for i, n in enumerate(nets)}
        rows = [(p.ref, q) for p in board.placed() for q in p.pads if q["shape"]]
        self.rows = {}
        for i, (r, _) in enumerate(rows):
            self.rows.setdefault(r, []).append(i)
        self.net = np.array([number.get(q["net"], -1 if q["net"] != board.ground else -2) for _, q in rows], np.int64)
        by_net = [np.flatnonzero(self.net == k) for k in range(len(nets))]
        self.order = np.concatenate(by_net)
        self.start = np.cumsum([0, *map(len, by_net)])
        self.weight = np.array([PRECIOUS if n in self.precious else 1.0 for n in nets])
        gnd = {r: [i for i in ii if self.net[i] == -2] for r, ii in self.rows.items()}
        self.capacitors = {r for r in self.refs if r[0] == "C" and board.parts[r].two_pads and len(gnd.get(r, ())) == 1}
        caps = [(next(i for i in self.rows[r] if i != gnd[r][0]), gnd[r][0]) for r in self.capacitors if len(self.rows[r]) == 2]
        held = {self.net[s] for s, _ in caps}
        chips = [r for r in self.refs if len(board.parts[r].pads) > 3 and gnd.get(r) and r[0] == "U"]
        self.pins = np.array([(i, k) for k, r in enumerate(chips) for i in self.rows[r] if self.net[i] in held and self.net[i] >= 0] or np.empty((0, 2)), np.int64).reshape(-1, 2)
        self.caps = np.array(caps or np.empty((0, 2)), np.int64).reshape(-1, 2)
        self.chip_gnd = np.array([i for r in chips for i in gnd[r]] or [0], np.int64)
        self.chip_start = np.cumsum([0, *(len(gnd[r]) for r in chips)])
        # who belongs to whom: small parts ride with the chip whose pads they share most nets with, nearest first
        self.mates = {r: [] for r in self.movable if len(board.parts[r].pads) > 3}
        at = {r: board.parts[r].body().centroid for r in self.refs}
        for r in self.movable:
            if r in self.mates:
                continue
            mine = {self.net[i] for i in self.rows[r]} - {-1, -2}
            near = min((at[r].distance(at[c]), c) for c in self.mates) if self.mates else (99, None)
            if near[0] < 8 and mine & {self.net[i] for i in self.rows[near[1]]}:
                self.mates[near[1]].append(r)

    def shape(self, r, rot, side):
        """(court, bounds, is a box, pad centres, half sizes, pad hull bounds) at the origin."""
        key = r, rot, side
        if key not in self.shapes:
            p = self.b.parts[r]
            g = p.body((0, 0, rot, side))
            at = [p.place(next(iter(q["shape"].values())), (0, 0, rot, side)) for q in p.pads if q["shape"]]
            c = np.array([a.centroid.coords[0] for a in at]).reshape(-1, 2)
            h = np.array([((a.bounds[2] - a.bounds[0]) / 2, (a.bounds[3] - a.bounds[1]) / 2) for a in at]).reshape(-1, 2) * 0.9
            hull = np.array([min(a.bounds[0] for a in at), min(a.bounds[1] for a in at), max(a.bounds[2] for a in at), max(a.bounds[3] for a in at)]) if at else None
            self.shapes[key] = g, np.array(g.bounds), g.area > 0.995 * box(*g.bounds).area, c, h, hull
        return self.shapes[key]

    def arrays(self, poses):
        xy, half = np.empty((len(self.net), 2)), np.empty((len(self.net), 2))
        for r, ii in self.rows.items():
            x, y, rot, side = poses[r]
            _, _, _, c, h, _ = self.shape(r, rot, side)
            xy[ii], half[ii] = c + (x, y), h
        return xy, half

    def estimate(self, poses):
        xy, half = self.arrays(poses)
        return _estimate(xy, half, self.net, self.weight, self.order, self.start, self.pins, self.caps, self.chip_gnd, self.chip_start)

    @staticmethod
    def total(e, w=(1, 1, 1, 1)):
        return w[0] * e[0] + w[1] * CROSS * e[1] + w[2] * BLOCK * e[2] + w[3] * (e[3] + e[5])

    def bounds(self, poses):
        out = np.empty((len(self.refs), 4))
        for i, r in enumerate(self.refs):
            x, y, rot, side = poses[r]
            out[i] = self.shape(r, rot, side)[1] + (x, y, x, y)
        return out

    def body(self, r, pose):
        return shapely.transform(self.shape(r, pose[2], pose[3])[0], lambda c: c + (pose[0], pose[1]))

    def inside(self, r, pose):
        x, y, rot, side = pose
        g, b, _, _, _, hull = self.shape(r, rot, side)
        return self.area.contains(box(*(b + (x, y, x, y)))) and self.pad_area.contains(box(*(hull + (x, y, x, y))))

    def settle(self, poses, moved, pushes=14):
        """Push others out of the way of the moved parts, each by the shortest way; None if that does not end."""
        poses = dict(poses)
        B = self.bounds(poses)
        frozen = {self.index[r] for r in moved}
        todo = list(frozen)
        can = {self.index[r] for r in self.movable}
        for r in moved:
            if r in self.movable and not self.inside(r, poses[r]):
                return None
        while todo:
            i = todo.pop()
            a = self.refs[i]
            hit = np.flatnonzero((B[:, 0] < B[i, 2] + TOUCH_MM) & (B[:, 2] > B[i, 0] - TOUCH_MM) & (B[:, 1] < B[i, 3] + TOUCH_MM) & (B[:, 3] > B[i, 1] - TOUCH_MM))
            for j in hit:
                b = self.refs[j]
                if j == i or poses[a][3] != poses[b][3]:
                    continue
                if not (self.shape(a, *poses[a][2:])[2] and self.shape(b, *poses[b][2:])[2]) and self.body(a, poses[a]).distance(self.body(b, poses[b])) >= TOUCH_MM:
                    continue
                if j in frozen or j not in can:
                    if i in frozen or i not in can:
                        return None
                    return None
                pushes -= 1
                if pushes < 0:
                    return None
                x, y, rot, side = poses[b]
                e = TOUCH_MM + 0.005
                ways = sorted([(B[i, 2] + e - B[j, 0], 0), (B[i, 0] - e - B[j, 2], 0), (B[i, 3] + e - B[j, 1], 1), (B[i, 1] - e - B[j, 3], 1)], key=lambda t: abs(t[0]))
                for d, axis in ways[:3]:
                    new = (round(x + d, 3) if axis == 0 else x, round(y + d, 3) if axis else y, rot, side)
                    if self.inside(b, new):
                        break
                else:
                    return None
                poses[b] = new
                B[j] = self.shape(b, rot, side)[1] + (new[0], new[1], new[0], new[1])
                frozen.add(j)                   # each part is pushed once: no endless shoving
                todo.append(j)
        return poses

    def mend(self, poses):
        """A start with overlapping parts: the smaller one of each pair gives way."""
        for _ in range(20):
            B = self.bounds(poses)
            pairs = [(i, j) for i in range(len(B)) for j in range(i) if self.refs[i] in self.movable or self.refs[j] in self.movable
                     if poses[self.refs[i]][3] == poses[self.refs[j]][3] and (B[i, :2] < B[j, 2:] + TOUCH_MM).all() and (B[j, :2] < B[i, 2:] + TOUCH_MM).all()
                     and self.body(self.refs[i], poses[self.refs[i]]).distance(self.body(self.refs[j], poses[self.refs[j]])) < TOUCH_MM - 0.005]
            if not pairs:
                break
            i, j = pairs[0]
            size = lambda k: (self.refs[k] not in self.movable, np.prod(B[k, 2:] - B[k, :2]))
            big = self.refs[max(i, j, key=size)]
            new = self.settle(poses, [big])
            if new is None:
                break
            poses = new
        return poses

    # -- moves --------------------------------------------------------------------------------------------------------

    def move(self, poses, rng, hot, reach):
        """(new poses, kind) or None. hot: {ref: extra weight}; reach: mm of a typical shift."""
        refs = self.movable
        r = rng.choices(refs, [1 + hot.get(q, 0) for q in refs])[0]
        kind = rng.choices(("shift", "turn", "swap", "seat", "block", "blockturn"), (5, 2, 2, 2, 2, 0.5))[0]
        new, moved = dict(poses), [r]
        x, y, rot, side = poses[r]

        def centre(q):
            b = self.shape(q, *poses[q][2:])[1]
            return poses[q][0] + (b[0] + b[2]) / 2, poses[q][1] + (b[1] + b[3]) / 2

        def turned(q, by, about):
            """q turned by a multiple of 90 degrees about a point."""
            X, Y, R, S = poses[q]
            a = math.radians(by)
            dx, dy = X - about[0], Y - about[1]
            return round(about[0] + dx * math.cos(a) + dy * math.sin(a), 3), round(about[1] - dx * math.sin(a) + dy * math.cos(a), 3), (R + by) % 360, S
        if kind in ("block", "blockturn"):
            chips = [c for c in self.mates if self.mates[c]]
            if not chips:
                return None
            r = rng.choices(chips, [1 + hot.get(q, 0) for q in chips])[0]
            moved = [r, *self.mates[r]]
        if kind in ("shift", "block"):
            d = reach * math.exp(rng.gauss(0, 0.8))
            a = rng.choice((0, 90, 180, 270)) if rng.random() < 0.6 else rng.random() * 360
            dx, dy = round(d * math.cos(math.radians(a)), 1), round(d * math.sin(math.radians(a)), 1)
            if not (dx or dy):
                return None
            for q in moved:
                X, Y, R, S = poses[q]
                new[q] = round(X + dx, 3), round(Y + dy, 3), R, S
        elif kind in ("turn", "blockturn"):
            by, about = rng.choice((90, 180, 270)), centre(r)
            for q in moved:
                new[q] = turned(q, by, about)
        elif kind == "swap":
            size = lambda q: np.prod(self.shape(q, 0, "F")[1][2:] - self.shape(q, 0, "F")[1][:2])
            others = [q for q in refs if q != r and poses[q][3] == side and 0.5 < size(q) / size(r) < 2]
            if not others:
                return None
            a = centre(r)
            q = min(rng.sample(others, min(3, len(others))), key=lambda q: math.dist(a, centre(q)))
            b, moved = centre(q), [r, q]
            new[r] = round(x + b[0] - a[0], 3), round(y + b[1] - a[1], 3), rot, side
            new[q] = round(poses[q][0] + a[0] - b[0], 3), round(poses[q][1] + a[1] - b[1], 3), *poses[q][2:]
        elif kind == "seat":                                # beside a chip pin of its net, that pad looking at the pin
            if len(self.b.parts[r].pads) > 3:
                return None
            i = rng.choice(self.rows[r])
            goals = [(q, j) for q, jj in self.rows.items() if q != r and len(self.b.parts[q].pads) > 2 for j in jj if self.net[j] == self.net[i] and self.net[i] >= 0]
            if not goals:
                return None
            xy, _ = self.arrays(poses)
            q, j = min(rng.sample(goals, min(3, len(goals))), key=lambda t: math.dist(xy[t[1]], xy[i]))
            rot = rng.choice((0, 90, 180, 270))
            c = centre(q)
            v = xy[j] - c
            b = self.shape(q, *poses[q][2:])[1]
            v = v / ((b[2:] - b[:2]) / 2)
            axis = int(abs(v[1]) > abs(v[0]))               # out of the side of the chip where the pin is
            sign = 1 if v[axis] > 0 else -1
            _, own, _, pads, _, _ = self.shape(r, rot, side)
            k = self.rows[r].index(i)
            t = xy[j] - pads[k]
            edge = c[axis] + sign * (b[2 + axis] - b[axis]) / 2
            t[axis] = edge - own[axis] + 0.02 if sign > 0 else edge - own[2 + axis] - 0.02
            new[r] = round(float(t[0]), 3), round(float(t[1]), 3), rot, side
        new = self.settle(new, moved)
        return (new, kind) if new else None

    def walk(self, poses, rng, tries, hot=None, heat=1.0, reach=1.0):
        """Annealing under the estimate with random weights; keeps to the neighbourhood by being short. Returns (poses, kinds)."""
        w = [math.exp(rng.gauss(0, 0.5)) for _ in range(4)]
        cur, now, kinds = poses, self.total(self.estimate(poses), w), []
        best = cur, now, kinds
        for i in range(tries):
            m = self.move(cur, rng, hot or {}, reach)
            if not m:
                continue
            v = self.total(self.estimate(m[0]), w)
            if v <= now or rng.random() < math.exp((now - v) / (heat * (1 - i / tries) + 1e-3)):
                cur, now, kinds = m[0], v, kinds + [m[1]]
                if now < best[1]:
                    best = cur, now, kinds
        return best[0], best[2]


# -- a candidate as a design ----------------------------------------------------------------------------------------------

def _follow(base, new, nearest):
    """A number table of the copper section run anew: what did not change by itself is literal and follows its nearest pad."""
    def point(a, b, net):
        if isinstance(a, str):
            return b
        x, y = nearest(net, a)
        return (x if abs(a[0] - b[0]) < 1e-9 else b[0], y if abs(a[1] - b[1]) < 1e-9 else b[1])

    def shape(a, b, net):
        if hasattr(a, "area"):
            return b
        if len(a) == 4 and not hasattr(a[0], "__len__"):
            corners = [(0, 1), (2, 1), (2, 3), (0, 3)]
            return [point((a[i], a[j]), (b[i], b[j]), net) for i, j in corners]
        return [point(p, q, net) for p, q in zip(a, b)]
    return point, shape


def realise(path, board, home, poses, genes, base):
    """The Design of a candidate. home: the design's own poses, base: its Design."""
    d = Design.__new__(Design)
    d.path = Path(path)
    d.names = {k: type(v)(v) for k, v in Design.TABLES.items()}
    d.names.update(by=base.names["by"], pin=board.pin, under=board.under, strip=board.strip, board=board, math=math)
    files = d._files(d.path)
    early = [d._run(f, 0) for f in files]
    board.place({r: p for r, p in poses.items() if not board.parts[r].locked})
    for file, tables in zip(files, early):
        d._run(file, 1)
        for k, t in tables.items():
            d.names[k] = {**d.names[k], **t}
    moved = {r for r in poses if poses[r] != home[r]}
    if moved:
        pads = {}
        for p in board.placed():
            for q in p.pads:
                if q["shape"]:
                    pads.setdefault(q["net"], []).append((p.ref, p.place(next(iter(q["shape"].values())), home[p.ref])))

        def carried(r, t):
            (x0, y0, a0, s0), (x1, y1, a1, _) = home[r], poses[r]
            a = math.radians(a1 - a0)
            dx, dy = t[0] - x0, t[1] - y0
            return x1 + dx * math.cos(a) + dy * math.sin(a), y1 - dx * math.sin(a) + dy * math.cos(a)

        def nearest(net, t):
            g = Point(t)
            near = min(((s.distance(g), r) for r, s in (pads.get(net, ()) if net else [(r, board.parts[r].body(home[r])) for r in home])), default=(99, None))
            return carried(near[1], t) if near[0] <= FOLLOW_MM and near[1] in moved else (t[0], t[1])
        def torn(net, points):
            """The parts this copper hangs on moved apart: a designer's shape means nothing any more."""
            shifts = []
            for t in points:
                g = Point(t)
                near = min(((s.distance(g), r) for r, s in pads.get(net, ())), default=(99, None))
                if near[0] <= FOLLOW_MM:
                    q = carried(near[1], t)
                    shifts.append((q[0] - t[0], q[1] - t[1]))
            return bool(shifts) and max(np.ptp([v[k] for v in shifts]) for k in (0, 1)) > TORN_MM

        def points(net, t):
            if hasattr(t, "exterior"):
                return list(t.exterior.coords)
            if len(t) == 4 and not hasattr(t[0], "__len__"):
                return [(t[0], t[1]), (t[2], t[1]), (t[2], t[3]), (t[0], t[3])]
            return [at_home(q) if isinstance(q, str) else q for q in t]

        def at_home(name):
            r, _, number = name.partition(".")
            c = board.parts[r].pad(number, home[r]).centroid
            return c.x, c.y
        point, shape = _follow(base, d, nearest)
        n, lost = d.names, set()

        def carry(table, old, make, outline):
            keep = []
            for a, b in zip(old, n[table]):
                if torn(a[0], points(a[0], outline(a))):
                    lost.add(a[0])
                else:
                    keep.append(make(a, b))
            n[table] = keep

        def path_of(t):
            return t[3] if len(t) == 4 and not isinstance(t[3], str) else t[3:]
        carry("POURS", base.POURS, lambda a, b: (b[0], b[1], shape(a[2], b[2], a[0]), *b[3:]), lambda a: a[2])
        carry("TRACKS", base.TRACKS, lambda a, b: (*b[:3], [point(p, q, a[0]) for p, q in zip(path_of(a), path_of(b))]), path_of)
        n["VIAS"] = [b if len(b) == 2 else (b[0], *point(a[1:3], b[1:3], a[0])) for a, b in zip(base.VIAS, n["VIAS"]) if a[0] not in lost]
        n["KEEP"] = [(b[0], shape(a[1], b[1], None)) for a, b in zip(base.KEEP, n["KEEP"])]
        for net in lost - {board.ground}:               # the router draws the way, widening makes it a wide one
            n["FAT"] = {net: 0.8, **n["FAT"]}
            n["WIDTH"] = {net: 0.5, **n["WIDTH"]}
    n = d.names
    n["PLACE"] = poses
    for r in genes.get("under", ()):
        with contextlib.suppress(Exception):
            g = board.under(r)
            if not any(p[1] == "F" and _box_or_polygon(p[2], lambda t: board.pin(t) if isinstance(t, str) else t).intersects(g.buffer(-0.1)) for p in n["POURS"]):
                n["POURS"] = [*n["POURS"], (board.ground, "F", g)]
    for table in ("DENSE", "FAT", "WIDTH"):
        n[table] = {**n[table], **genes.get(table, {})}
    if copper.check_hand(board, d):                     # hand copper that clashes is the router's to draw
        for table in ("TRACKS", "VIAS"):
            whole = {k: n[k] for k in ("TRACKS", "VIAS", "POURS")}
            good = []
            for t in whole[table]:
                n.update({"TRACKS": [], "VIAS": [], "POURS": []})
                n[table] = [t]
                if not copper.check_hand(board, d):
                    good.append(t)
            n.update(whole)
            n[table] = good
    n["OPT"] = {"rounds": 40, **n["OPT"], **genes.get("OPT", {})}
    return d


def write_design(d, path, note=""):
    """The candidate as a design file of its own, every number written out."""
    def plain(v):
        if hasattr(v, "exterior"):
            return [(round(x, 3), round(y, 3)) for x, y in v.exterior.coords[:-1]]
        if isinstance(v, (list, tuple)):
            return type(v)(plain(x) for x in v)
        if isinstance(v, dict):
            return {k: plain(x) for k, x in v.items()}
        return round(float(v), 3) if isinstance(v, (float, np.floating)) else v
    rows = "".join(f" {r!r}: {plain(tuple(p))},\n" for r, p in d.PLACE.items() if not d.names["board"].parts[r].locked)
    text = f"# {note}\nPLACE = {{\n{rows}}}\n# --- COPPER\n"
    for k in ("POURS", "TRACKS", "VIAS", "KEEP", "WIDTH", "FAT", "ONLY", "FIRST", "DENSE", "FACTS", "SKIP", "OPT", "TEXTS", "LABELS"):
        if d.names[k]:
            text += f"{k} = {plain(d.names[k])!r}\n"
    Path(path).write_text(text)


# -- work of one process ------------------------------------------------------------------------------------------------

W = {}
COPPER_ON = [True]


def _start(path, board_file, work, copper_moves=True):
    measure.CELL_MM, measure.CELL_ARGS = "0.25", ["--no-cell-skin"]
    copper.SCHEDULES = copper.SCHEDULES[:2]     # a floorplan that needs more is not worth the time
    COPPER_ON[0] = copper_moves
    board = open_board(board_file, work)
    design = Design(path, board)
    W.update(path=path, board=board, base=design, work=Path(work), space=Space(board, design))
    W["home"] = dict(W["space"].home)


def routed(d, plan, faults, precious):
    """The drawing's side of a routed candidate."""
    b = W["board"]
    air = b.airwires()
    length = back = plength = pback = 0.0
    for net, layer, _, pts in plan["tracks"]:
        mm = LineString(pts).length
        if net == b.ground:
            continue
        length += mm
        back += mm * (layer == "B")
        if net in precious:
            plength += mm
            pback += mm * (layer == "B")
    vias = sum(v[0] != b.ground for v in plan["vias"])
    pvias = sum(v[0] in precious for v in plan["vias"])
    return dict(faults=len(faults), track=round(length, 1), air=round(float(sum(air.values())), 1), back=round(back, 1), sigvias=vias, gvias=len(plan["vias"]) - vias,
                wire=round(back + VIA * vias, 1), precious=round(plength + pback + VIA * pvias, 1))


def evaluate(cand, sim=True, gate=None):
    """Route, and simulate what is complete. cand: {poses, genes}."""
    t0, sink = time.process_time(), io.StringIO()
    out = dict(cand)
    space = W["space"]
    with contextlib.redirect_stdout(sink):
        try:
            d = realise(W["path"], W["board"], W["home"], cand["poses"], cand["genes"], W["base"])
            out["est"] = [round(float(v), 2) for v in space.estimate(cand["poses"])]
            plan, faults = copper.plan(W["board"], d)
        except Exception as e:
            return dict(out, faults=99, fail=repr(e)[:200], cpu=time.process_time() - t0)
        out |= routed(d, plan, faults, space.precious)
        # one figure for the drawing, in mm of front track: the way (a pour hides length: at least the airwires), the back twice, vias, stray capacitors
        out["draw"] = round(max(out["track"], out["air"]) + out["wire"] + out["est"][5], 1)
        out["cpu"] = round(time.process_time() - t0, 1)
        if not sim or faults or (gate and out["draw"] > 1.1 * gate[0] + 5):
            return out
        folder = W["work"] / "cand" / cand["name"]
        folder.mkdir(parents=True, exist_ok=True)
        try:
            board, plan_file = folder / "board.kicad_pcb", folder / "plan.json"
            plan_file.write_text(json.dumps(plan))
            _copy_project(W["board"].path, board)
            kicad("write", W["board"].path, plan_file, board)
            _copy_project(W["board"].path, board)
            out["errors"], out["open"] = measure.check(board)
            write_design(d, folder / "design.py", cand["name"])
            t1 = time.time()
            if not out["errors"] and not out["open"]:
                facts = folder / "facts.json"
                facts.write_text(json.dumps(dict(parts=d.FACTS)))
                sink.truncate(0), sink.seek(0)
                out |= measure.field(board, facts)
                out["hot"] = blame(sink.getvalue(), space.refs)
                (folder / "log.txt").write_text(sink.getvalue())
            out["cpu"] += round(time.time() - t1 + 5, 1)            # the simulation runs on one thread in another process
        except Exception as e:
            out["fail"] = repr(e)[:200]
        finally:
            for f in folder.glob("*"):
                if f.name not in ("design.py", "log.txt", "board.kicad_pcb", "board.kicad_pro", "board.kicad_dru", "facts.json"):
                    f.unlink()
    return out


def blame(text, refs):
    """{part: weight} of the parts named in the lines that make up the harm."""
    hot, share, known = {}, 0.0, set(refs)
    for line in text.split("\n"):
        m = re.search(r"(\d+)% of total", line)
        if m:
            share = float(m[1]) / 100
        if m or "gets in through" in line:
            for r in set(re.findall(r"[A-Za-z*]+\d*(?=[.:(\s)])", line)) & known:
                hot[r] = hot.get(r, 0) + 10 * share
    return {r: round(v, 2) for r, v in hot.items() if v > 0.3}


COPPER_KINDS = ("dense", "under", "fat", "width", "stitch")


def mutate(genes, rng, hot):
    g = json.loads(json.dumps(genes))
    b, d = W["board"], W["base"]
    chips = [r for r in W["space"].refs if len(b.parts[r].pads) > 3 and any(q["net"] == b.ground for q in b.parts[r].pads)]
    chip = rng.choices(chips, [0.3 + hot.get(r, 0) for r in chips])[0] if chips else None
    supplies = [n for n in b.routable() if n != b.ground and any(b.parts[r].pads and n in {q["net"] for q in b.parts[r].pads} for r in W["space"].capacitors)]
    kind = rng.choice(COPPER_KINDS)
    if kind == "dense" and chip:
        g.setdefault("DENSE", {})[chip] = rng.choice((0.8, 1.0, 1.3))
    elif kind == "under" and chip:
        u = g.setdefault("under", [])
        u.remove(chip) if chip in u else u.append(chip)
    elif kind == "fat" and supplies:
        g.setdefault("FAT", {})[rng.choice(supplies)] = rng.choice((0.0, 0.4, 0.8, 1.2))
    elif kind == "width" and supplies:
        g.setdefault("WIDTH", {})[rng.choice(supplies)] = rng.choice((0.3, 0.5, 0.8))
    else:
        g.setdefault("OPT", {}).update(rng.choice(({"stitch": 1.2}, {"stitch": 1.6}, {"stitch": 2.0}, {"back_cost": 3.0}, {"back_cost": 1.5}, {"gnd_vias": 5}, {"gnd_vias": 2})))
        kind = "stitch"
    return g, kind


def sprout(name, parent, seed, mode):
    """One child of a parent: made, routed, simulated."""
    rng, space, t0 = random.Random(seed), W["space"], time.process_time()
    np.random.seed(seed % 2 ** 31)
    poses, genes, kinds, hot = parent["poses"], parent["genes"], [], parent.get("hot") or {}
    poses = {r: tuple(p) for r, p in poses.items()}
    if mode == "wide":                          # a longer walk under the estimate alone
        poses, kinds = space.walk(poses, rng, int(10 ** rng.uniform(1.5, 3.7)), reach=rng.choice((0.5, 1, 3)), heat=rng.choice((0.3, 1, 3)))
    elif mode == "near":                        # one to three moves at the parts named in the harm, the estimate only forbids the absurd
        limit = space.total(space.estimate(poses)) * 1.05 + 4
        for _ in range(rng.choice((1, 1, 2, 3))):
            for _ in range(60):
                m = space.move(poses, rng, hot, rng.choice((0.2, 0.5, 1)))
                if m and space.total(space.estimate(m[0])) < limit:
                    poses, kinds = m[0], kinds + [m[1]]
                    break
    if mode == "copper" or mode == "near" and COPPER_ON[0] and rng.random() < 0.3:
        for _ in range(rng.choice((1, 1, 2))):
            genes, k = mutate(genes, rng, hot)
            kinds = kinds + [k]
    cand = dict(name=name, parent=parent["name"], mode=mode, kinds=kinds, poses=poses, genes=genes)
    if not kinds:
        return dict(cand, faults=98, cpu=time.process_time() - t0)
    made = time.process_time() - t0
    r = evaluate(cand, sim=mode != "wide", gate=(parent["draw"],) if "draw" in parent and not parent.get("faults") else None)
    r["cpu"] = round(r["cpu"] + made, 1)
    return r


# -- the search ------------------------------------------------------------------------------------------------------------

def goals(c):
    """Harm in steps of the noise (10 %), drawing, precious nets."""
    return round(math.log(max(c["harm"], 1e-3)) / math.log(1.1)), c["draw"], c["precious"]


def front(cands):
    done = [c for c in cands if c.get("harm") is not None]
    limit = next((c["harm"] for c in cands if c["mode"] == "start" and c.get("harm") is not None), None) or min((10 * c["harm"] for c in done), default=0)
    done = [c for c in done if c["harm"] <= limit]           # neat wiring is no excuse for more harm than the start had
    g = [goals(c) for c in done]
    return [c for c, a in zip(done, g) if not any(all(x <= y for x, y in zip(b, a)) and b != a for b in g)]


def pick(cands, most=5):
    """A handful of the front: the least harm, the best wiring, the best precious nets, and the best balanced ones."""
    start = next((c for c in cands if c["mode"] == "start"), {})
    f = front(cands)
    f = [c for c in f if c["draw"] <= 1.05 * start.get("draw", 1e9)] or f
    if len(f) <= most:
        return f
    best = [min(goals(c)[k] for c in f) for k in range(3)]
    span = [max(goals(c)[k] for c in f) - best[k] or 1 for k in range(3)]
    def far(c):
        return math.sqrt(sum(((v - b) / s) ** 2 for v, b, s in zip(goals(c), best, span)))
    out = {min(f, key=lambda c, k=k: (goals(c)[k], far(c)))["name"] for k in range(3)}
    for c in sorted(f, key=far):
        if len(out) < most:
            out.add(c["name"])
    return [c for c in f if c["name"] in out]


def search(path, board, work, sims=300, jobs=24, wide=120, seed=1, copper_moves=True, log=print):
    work = Path(work)
    shutil.rmtree(work / "cand", ignore_errors=True)
    work.mkdir(parents=True, exist_ok=True)
    _start(path, board, work, copper_moves)
    rng, t0 = random.Random(seed), time.time()
    space = W["space"]
    first = dict(name="start", parent="", mode="start", kinds=[], poses=space.mend(dict(W["home"])), genes={})
    log(f"{len(space.movable)} of {len(space.refs)} parts may move; precious nets: {' '.join(sorted(space.precious)) or '-'}")
    records = []
    record = (work / "log.jsonl").open("w")

    def keep(r):
        records.append(r)
        record.write(json.dumps(dict(r, t=round(time.time() - t0))) + "\n")
        record.flush()
        return r
    with ProcessPoolExecutor(jobs, initializer=_start, initargs=(path, board, work, copper_moves)) as pool:
        start = keep(pool.submit(evaluate, first).result())
        log(f"start: {row(start)}")
        found = [f.result() for f in [pool.submit(sprout, f"w{i}", start, rng.getrandbits(40), "wide") for i in range(wide)]]
        for r in found:
            keep(r)
        good = sorted((r for r in found if not r["faults"]), key=lambda r: r["draw"] + r["precious"])
        log(f"{len(found)} floorplans routed, {len(good)} complete, {time.time() - t0:.0f} s; best wiring {[(r['draw'], r['precious']) for r in good[:4]]}, start {start.get('draw')}, {start.get('precious')}")
        # simulate the best third, then let children compete
        chosen = good[:max(4, min(len(good) // 3, sims // 5))]
        running = {pool.submit(evaluate, {k: r[k] for k in ("name", "parent", "mode", "kinds", "poses", "genes")}) for r in chosen}
        count, n = len(running), 0
        shown = time.time()
        while running or count < sims:          # nothing complete yet: children of the least faulty
            done, running = wait(running, return_when=FIRST_COMPLETED) if running else ((), set())
            for f in done:
                try:
                    keep(f.result())
                except Exception as e:                  # one lost child
                    log(f"lost: {e!r}"[:200])
            pool_ = [r for r in records if r.get("harm") is not None]
            parents = front(pool_)
            while len(running) < jobs + 4 and count < sims:
                if parents:
                    by_harm = sorted(parents, key=lambda c: c["harm"])
                    p = by_harm[min(int(rng.expovariate(0.5)), len(by_harm) - 1)] if rng.random() < 0.7 else rng.choice(parents)
                else:
                    p = min((r for r in records if "draw" in r), key=lambda r: (r["faults"], r.get("errors", 0), r.get("open", 0), r["draw"]), default=start)
                mode = "copper" if copper_moves and rng.random() < 0.3 else "near"
                running.add(pool.submit(sprout, f"n{n}", p, rng.getrandbits(40), mode))
                n += 1
                count += 1
            if time.time() - shown > 120:
                shown = time.time()
                log(f"{shown - t0:.0f} s, {len(pool_)} simulated: " + "; ".join(row(c) for c in pick(records, 3)))
    record.close()
    best = sorted(pick(records), key=lambda c: c["harm"])
    log(f"\n{len(records)} candidates, {sum(r.get('harm') is not None for r in records)} simulated, {sum(r['cpu'] for r in records) / 60:.0f} CPU min, {(time.time() - t0) / 60:.0f} min")
    log("start " + row(start))
    keepers = {c["name"] for c in best} | {"start"}
    for i, c in enumerate(best):
        target = work / f"best{i}"
        shutil.rmtree(target, ignore_errors=True)
        shutil.copytree(work / "cand" / c["name"], target)
        log(f"best{i} {row(c)}")
    for f in (work / "cand").glob("*"):
        if f.name not in keepers:
            shutil.rmtree(f)
    log(f"designs and boards: {work}/best*/design.py, board.kicad_pcb. Build one with `kit build` for labels, texts and pictures.")
    return best


def row(c):
    return (f"harm {c.get('harm', '-')} drawing {c.get('draw')} (back {c.get('back')} mm, {c.get('sigvias')} signal vias, track {c.get('track')}, capacitors {c.get('est', [0] * 6)[5]}) precious {c.get('precious')}"
            + (f", {c['faults']} faults" if c.get("faults") else "") + (f", {c.get('errors')} errors, {c.get('open')} open" if c.get("errors") or c.get("open") else "") + (" " + c["fail"] if c.get("fail") else ""))


def main():
    p = argparse.ArgumentParser(prog="python -m haslam.layout.search", description=__doc__)
    p.add_argument("design")
    p.add_argument("--board", default="in/board.kicad_pcb")
    p.add_argument("--work", default="work/search")
    p.add_argument("--sims", type=int, default=300, help="children tried in the simulated stage")
    p.add_argument("--wide", type=int, default=120, help="floorplans routed first")
    p.add_argument("--jobs", type=int, default=24)
    p.add_argument("--seed", type=int, default=1)
    p.add_argument("--placement-only", action="store_true")
    a = p.parse_args()
    search(a.design, a.board, a.work, a.sims, a.jobs, a.wide, a.seed, not a.placement_only, log=lambda s: print(s, flush=True))


if __name__ == "__main__":
    main()
