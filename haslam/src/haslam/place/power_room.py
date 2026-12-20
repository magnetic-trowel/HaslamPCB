# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Room for power copper: areas a power net needs at its class width, and a minimal-move pass that clears them.

A power net (class width >= 1.2 x Default, >= 2 pads) whose IC pins are narrower than the class must neck at the
pin; the router keeps it narrow further out wherever other parts sit in the way (power_width_bench, the obd_u301
diagnosis: U301's single 0.40 mm power pins with caps 1-2 mm beyond the pin ends, L301's other pad on the
approach). This module names those areas on a placed board and moves parts out of them:

- escape boxes (`escape_boxes`, arm P1 escape_room): in front of each power pin of a part with >= 3 pads whose pad
  is narrower than its net's class, a rectangle from the pad's outer end along its outward axis, `w + 2c` wide
  (w, c: the net's class width and clearance) and `length` mm long. No other part's courtyard or other-net pad may
  be in it; a part with a pad on the box's net may (its other-net pads may not). Nets with a same-net zone are
  skipped (their pins drop to the plane through a via at the pin).
- channels (`channels`, arm P4 channel_reserve): each power net's spanning tree (Prim over its parts, nearest pad
  pairs), each edge routed on a 0.2 mm grid on the parts' copper side at class width: other-net pads grown by
  w/2 + c are walls when their part is fixed or on the net, and cost `w_evict` per cell when the part could move
  away; within max(1 mm, w/2 + c) of the net's pads (the pin's own neck; the width measure forgives 1 mm) nothing
  blocks. Each path buffered by w/2 + c (less those ends) is reserved: no other-net pad of a part other than the
  edge's two end parts may be in it. Nets with a same-net zone are skipped
  (they reach their plane).
- partners (`face_partners`, arm P2 face_partner): the part at the other end of each small power pin (the
  largest-pad part on the net that is not an IC or connector: inductor, bulk cap) is turned and moved so its
  pad on the net lies straight ahead of the pin and its other pads are off that approach: the approach is the
  segment from the pin's escape point to the pad, priced as its length plus `W_BLOCKED` x the length of it inside
  other-net copper grown by w/2 + c or other parts' courtyards. The best pose within `radius` mm is taken when
  it lowers the summed approach cost by >= 20 % and 1 mm, pushing parts its courtyard lands on (each by the
  minimal move) when they can go.

`clear()` moves each part that conflicts with a reserved area by the smallest step (0.1 mm spiral up to `radius`,
its own rotation first, then the other right angles) to a pose that is legal: courtyard inside the outline and
off every other courtyard, pads at least the board's copper-to-edge clearance from the edge, no reserved area
of another net entered, and no hot loop longer than `loop_cap` x its length on the input. Held: locked parts,
connectors, outline parts and parts with >= 3 pads on nets (ICs: the pass moves the parts around them). Hot loops: the brief's commutation cells
(haslam.circuit.brief) as the closed path through their loop pins, else their input decap loops.

Nothing here changes the router or the score; it writes poses (haslam.place.writer) and a report.

    python -m haslam.place.power_room MODE IN.kicad_pcb OUT.kicad_pcb [--report R.json] [--extra-reserve J]

MODE: escape_room | face_partner | channel_reserve | all (face_partner, then escape_room, then channel_reserve).
"""
from __future__ import annotations

import argparse
import heapq
import json
import math
import shutil
import sys
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import shapely
from shapely.geometry import LineString, Point, Polygon, box
from shapely.ops import unary_union

from haslam.board import transform as T

WIDE = 1.2              # a power net: class width >= WIDE x Default (as power_width_bench)
REACH = 1.0             # mm around a net's pads the width measure forgives (its neck allowance)
ESCAPE_LEN = 1.5        # mm: escape box length beyond the pin's outer end
GRID = 0.2              # mm: channel router cell
W_EVICT = 4.0           # channel router: cost per cell through a movable part's grown pad (free cell = 1)
MAX_TRIES = 150         # partner poses whose pushes are tried, best approach first
W_BLOCKED = 3.0         # partner approach: extra cost per mm inside other-net copper or another courtyard
STEP = 0.1              # mm: mover spiral step
RADIUS = 6.0            # mm: mover search radius
LOOP_CAP = 1.10         # no move may make a hot loop longer than this x its input length
EPS = 1e-6


def _is_connector(fp):
    t = f"{fp.lib_id or ''} {fp.value or ''}".lower()
    return fp.ref.upper().startswith(("J", "P", "CN", "X")) and ("conn" in t or "header" in t or "pin" in t) \
        or "connector" in t or "pinheader" in t


@dataclass
class Reserve:
    kind: str               # escape | channel | push
    net: str
    owner: str              # ref of the part whose pin it serves ('' for a channel)
    geom: object            # board-frame polygon
    pin: str = ""
    courtyards: bool = True     # other parts' courtyards may not enter (escape boxes); channels: pads only

    def to_dict(self):
        return dict(kind=self.kind, net=self.net, owner=self.owner, pin=self.pin,
                    area=round(self.geom.area, 3), bounds=[round(v, 3) for v in self.geom.bounds])


@dataclass
class Ctx:
    board: object
    fps: dict                       # ref -> Footprint
    pads_lib: dict                  # ref -> [(pad, lib polygon)]
    power: dict                     # net -> (w, c)
    outline: object
    edge_clr: float
    zoned: set
    loops: list                     # [(name, [(ref, [pad numbers])])]
    poses0: dict
    fixed: set = field(default_factory=set)

    # ----------------------------------------------------------------- geometry at a pose
    def courtyard(self, ref, pose):
        fp = self.fps[ref]
        polys = T.courtyard(fp, *pose, which="extent")
        return unary_union(polys) if polys else Point(pose[0], pose[1]).buffer(0.05)

    def pads(self, ref, pose):
        """[(pad, board polygon)] of the pads with copper on the part's own side."""
        fp = self.fps[ref]
        own = "F.Cu" if pose[3] in ("F", "F.Cu") else "B.Cu"
        return [(p, T.place_geom(g, *pose)) for p, g in self.pads_lib[ref]
                if own in p.layers or "*.Cu" in p.layers or p.drill]

    def pad_centre(self, ref, pad, pose):
        return T.pad_xy(self.fps[ref], pad, *pose)

    def loop_lengths(self, poses, loops=None):
        out = {}
        for name, members in (self.loops if loops is None else loops):
            pts = []
            for ref, nums in members:
                fp = self.fps[ref]
                xy = [self.pad_centre(ref, p, poses[ref]) for p in fp.pads if p.number in nums]
                if xy:
                    pts.append((sum(a for a, _ in xy) / len(xy), sum(b for _, b in xy) / len(xy)))
            if len(pts) >= 2:
                out[name] = round(sum(math.dist(pts[i], pts[(i + 1) % len(pts)]) for i in range(len(pts))), 3)
        return out


def _class(board, net):
    from haslam.board.kicad_file import netclass_of
    ncs = board.rules.netclasses
    w = c = None
    for name in netclass_of(board.rules, net).split(","):
        if name in ncs:
            w = w or ncs[name].track_width
            c = c or ncs[name].clearance
    d = ncs.get("Default")
    w = w or (d.track_width if d else None)
    c = max(c or 0.0, board.rules.clearance or 0.0)
    if isinstance(getattr(board, "nets", None), dict) and hasattr(board, "stackup"):
        # as the routers lay them (haslam.route.legal_via): the class width inside the board's resolved limits
        from haslam.route.legal_via import BoardVias
        lv = BoardVias.of(board)
        w, c = lv.track(net, opt=w)[0], max(c, lv.clearance(net))
    return w, c


def hot_loops(board, decaps=False):
    """[(name, [(ref, [pad numbers])])]: the brief's commutation-cell loops; a board with none (or `decaps`: every
    board, in addition): its decap loops whose cap is bulk (a converter's input / output caps; else the first cap),
    as IC power pins -> cap -> IC ground pins."""
    try:
        from haslam.circuit.brief import build
        br = build(board)
    except Exception:       # noqa: BLE001 - a report field; the pass runs without loop guards
        return []
    ref = {fp.uuid: fp.ref for fp in board.footprints}
    out = []
    for s in br.get("structures") or []:
        if s.get("kind") == "commutation_cell" and s.get("loop"):
            mem = []
            for u, pins in s["loop"]:
                if u in ref:
                    mem.append((ref[u], [str(p) for p in (pins if isinstance(pins, list) else [pins])]))
            out.append((s["id"], mem))
    if out and not decaps:
        return out
    for s in br.get("structures") or []:
        if s.get("kind") == "decap" and s.get("ic") in ref:
            for cu in (s.get("bulk_caps") or [])[:2] or (s.get("caps") or [])[:1]:
                if cu not in ref:
                    continue
                cfp = next(f for f in board.footprints if f.uuid == cu)
                rail = [p.number for p in cfp.pads if p.net == s.get("rail")]
                gnd = [p.number for p in cfp.pads if p.net == s.get("ground")]
                gp = [g for g in s.get("ground_pins") or [] if g != max(s.get("ground_pins"), key=len)][:3] \
                    or s.get("ground_pins") or []
                out.append((f"{s['id']}:{ref[cu]}", [(ref[s["ic"]], [str(p) for p in s.get("power_pins") or []]),
                                                      (ref[cu], rail), (ref[cu], gnd),
                                                      (ref[s["ic"]], [str(p) for p in gp])]))
    return out


def context(board, loops=True):
    from haslam.place.legalize import pad_shape
    from collections import Counter
    fps = {fp.ref: fp for fp in board.footprints}
    pads_lib = {fp.ref: [(p, pad_shape(p)) for p in fp.pads] for fp in board.footprints}
    w0 = board.rules.netclasses["Default"].track_width
    n = Counter(p.net for fp in board.footprints for p in fp.pads if p.net)
    power = {}
    for net, k in n.items():
        w, c = _class(board, net)
        if k >= 2 and w and w >= WIDE * w0 - 1e-9:
            power[net] = (w, c)
    outline = unary_union(board.outline) if board.outline else None
    zoned = {z.net for z in board.zones if z.net}
    poses0 = {fp.ref: (fp.x, fp.y, fp.rot, fp.side) for fp in board.footprints}
    # held: locked parts, connectors, outline parts, and ICs (>= 3 pads on nets): the pass moves their satellites
    fixed = {fp.ref for fp in board.footprints if fp.locked or _is_connector(fp) or fp.edge_cuts
             or len([p for p in fp.pads if p.net]) >= 3}
    ctx = Ctx(board=board, fps=fps, pads_lib=pads_lib, power=power, outline=outline,
              edge_clr=float(board.rules.edge_clearance or 0.0), zoned=zoned,
              loops=hot_loops(board) if loops else [], poses0=poses0, fixed=fixed)
    return ctx


# --------------------------------------------------------------------------------------------- reserved areas
def small_power_pins(ctx, poses, refs=None):
    """[(ref, pad, net, board polygon, outward unit (ux, uy), outer end (x, y))] for pads on power nets of parts
    with >= 3 pads, narrower than the net's class (of the parts `refs` only, when given)."""
    out = []
    for ref, fp in ctx.fps.items():
        if refs is not None and ref not in refs:
            continue
        if len([p for p in fp.pads if p.net]) < 3:
            continue
        cx, cy = poses[ref][0], poses[ref][1]
        for p, g in ctx.pads(ref, poses[ref]):
            if p.net not in ctx.power:
                continue
            w, c = ctx.power[p.net]
            r = g.minimum_rotated_rectangle
            xy = list(r.exterior.coords)[:4]
            e1 = (xy[1][0] - xy[0][0], xy[1][1] - xy[0][1])
            e2 = (xy[2][0] - xy[1][0], xy[2][1] - xy[1][1])
            l1, l2 = math.hypot(*e1), math.hypot(*e2)
            long_, short = (e1, l1), (e2, l2)
            if l2 > l1:
                long_, short = (e2, l2), (e1, l1)
            if short[1] >= w - 1e-9:
                continue
            ux, uy = long_[0][0] / long_[1], long_[0][1] / long_[1]
            pc = g.centroid
            dx, dy = pc.x - cx, pc.y - cy
            dot = dx * ux + dy * uy
            if abs(dot) < 0.3 * math.hypot(dx, dy) or math.hypot(dx, dy) < 0.3:
                continue        # an exposed pad or a pin not on an edge of the package
            if dot < 0:
                ux, uy = -ux, -uy
            end = (pc.x + ux * long_[1] / 2, pc.y + uy * long_[1] / 2)
            out.append((ref, p, p.net, g, (ux, uy), end))
    return out


def _rect_ahead(end, u, length, half):
    ux, uy = u
    nx, ny = -uy, ux
    x0, y0 = end
    x1, y1 = x0 + ux * length, y0 + uy * length
    return Polygon([(x0 + nx * half, y0 + ny * half), (x1 + nx * half, y1 + ny * half),
                    (x1 - nx * half, y1 - ny * half), (x0 - nx * half, y0 - ny * half)])


def escape_boxes(ctx, poses, length=ESCAPE_LEN):
    out = []
    for ref, p, net, _g, u, end in small_power_pins(ctx, poses):
        if net in ctx.zoned:
            continue        # it drops to its plane through a via at the pin (the bridge's plane escapes)
        w, c = ctx.power[net]
        out.append(Reserve("escape", net, ref, _rect_ahead(end, u, length, w / 2 + c), pin=f"{ref}.{p.number}"))
    return out


def conflicts(ctx, poses, reserves, refs=None):
    """[(ref, reserve, overlap mm2)] for parts in an area reserved for another net."""
    out = []
    for ref in (refs if refs is not None else ctx.fps):
        cy = None
        pads = ctx.pads(ref, poses[ref])
        nets = {p.net for p, _ in pads if p.net}
        for r in reserves:
            if ref in r.owner.split("|"):
                continue
            if not r.geom.intersects(box(*ctx.courtyard(ref, poses[ref]).bounds)):
                continue
            a = sum(g.intersection(r.geom).area for p, g in pads if p.net != r.net)
            if r.courtyards and r.net not in nets:
                cy = cy if cy is not None else ctx.courtyard(ref, poses[ref])
                a = max(a, cy.intersection(r.geom).area)
            if a > 1e-4:
                out.append((ref, r, a))
    return out


# --------------------------------------------------------------------------------------------- channels
def _raster(geom, X, Y):
    if geom is None or geom.is_empty:
        return np.zeros(X.shape, bool)
    return shapely.contains_xy(geom, X, Y)


def _astar(cost, start, goals, conn8=True):
    """Cheapest path on a cost grid (inf = wall) from the cells `start` to any cell in `goals` (sets of (i, j))."""
    H, Wd = cost.shape
    dist = {}
    prev = {}
    gl = list(goals)
    gi = np.array([g[0] for g in gl])
    gj = np.array([g[1] for g in gl])
    goals = set(goals)

    def h(i, j):
        return float(np.min(np.hypot(gi - i, gj - j)))
    pq = []
    for s in start:
        if np.isfinite(cost[s]):
            dist[s] = 0.0
            heapq.heappush(pq, (h(*s), 0.0, s))
    moves = [(1, 0, 1.0), (-1, 0, 1.0), (0, 1, 1.0), (0, -1, 1.0)]
    if conn8:
        moves += [(1, 1, math.sqrt(2)), (1, -1, math.sqrt(2)), (-1, 1, math.sqrt(2)), (-1, -1, math.sqrt(2))]
    while pq:
        _f, d, (i, j) = heapq.heappop(pq)
        if d > dist.get((i, j), math.inf) + 1e-9:
            continue
        if (i, j) in goals:
            path = [(i, j)]
            while path[-1] in prev:
                path.append(prev[path[-1]])
            return d, path[::-1]
        for di, dj, m in moves:
            a, b = i + di, j + dj
            if 0 <= a < H and 0 <= b < Wd:
                cc = cost[a, b]
                if not np.isfinite(cc):
                    continue
                nd = d + m * 0.5 * (cost[i, j] + cc)
                if nd < dist.get((a, b), math.inf) - 1e-9:
                    dist[(a, b)] = nd
                    prev[(a, b)] = (i, j)
                    heapq.heappush(pq, (nd + h(a, b), nd, (a, b)))
    return math.inf, None


def _simplify(pts):
    out = [pts[0]]
    for k in range(1, len(pts) - 1):
        a, b, c = out[-1], pts[k], pts[k + 1]
        if abs((b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])) > 1e-9:
            out.append(b)
    out.append(pts[-1])
    return out


def channels(ctx, poses, w_evict=W_EVICT, grid=GRID, nets=None, report=None):
    """Reserve(kind='channel') per routed spanning-tree edge of each power net without a same-net zone."""
    x0, y0, x1, y1 = ctx.outline.bounds
    xs = np.arange(x0 + grid / 2, x1, grid)
    ys = np.arange(y0 + grid / 2, y1, grid)
    X, Y = np.meshgrid(xs, ys)
    out = []
    pads_of = {ref: ctx.pads(ref, poses[ref]) for ref in ctx.fps}
    for net, (w, c) in sorted(ctx.power.items()):
        if (nets and net not in nets) or net in ctx.zoned:
            continue
        g = w / 2 + c
        on = {ref for ref, pp in pads_of.items() if any(p.net == net for p, _ in pp)}
        if len(on) < 2:
            continue
        cost = np.ones(X.shape)
        inside = _raster(ctx.outline.buffer(-(ctx.edge_clr + w / 2)), X, Y)
        cost[~inside] = np.inf
        wall, soft = [], []
        for ref, pp in pads_of.items():
            other = [geom.buffer(g) for p, geom in pp if p.net != net]
            if not other:
                continue
            (wall if (ref in on or ref in ctx.fixed or len(pp) >= 3) else soft).append(unary_union(other))
        cost[_raster(unary_union(soft) if soft else None, X, Y)] += w_evict
        cost[_raster(unary_union(wall) if wall else None, X, Y)] = np.inf
        same = unary_union([geom for pp in pads_of.values() for p, geom in pp if p.net == net])
        ends = max(REACH, g)        # the pin's own neck: at least the metric's reach, at most the width's half + c
        cost[_raster(same.buffer(ends), X, Y)] = 1.0
        # Prim over the parts on the net, nearest pad pairs
        terms = {ref: [geom for p, geom in pads_of[ref] if p.net == net] for ref in sorted(on)}
        done = [sorted(on)[0]]
        left = set(on) - set(done)
        while left:
            best = None
            for a in done:
                for b in left:
                    for ga in terms[a]:
                        for gb in terms[b]:
                            d = ga.centroid.distance(gb.centroid)
                            if best is None or d < best[0]:
                                best = (d, a, b, ga, gb)
            _d, a, b, ga, gb = best
            done.append(b)
            left.discard(b)
            cells = lambda geom: {(int(i), int(j)) for i, j in zip(*np.nonzero(_raster(geom.buffer(grid / 2), X, Y)))}
            ca, cb = cells(ga), cells(gb)
            if not ca or not cb:
                continue
            d, path = _astar(cost, ca, cb)
            if path is None:
                if report is not None:
                    report.setdefault("channel_unroutable", []).append(f"{net}: {a}-{b}")
                continue
            pts = _simplify([(xs[j], ys[i]) for i, j in path])
            line = LineString(pts) if len(pts) >= 2 else Point(pts[0])
            area = line.buffer(g, cap_style="flat" if len(pts) >= 2 else "round")
            area = area.difference(ga.buffer(ends)).difference(gb.buffer(ends))
            if area.is_empty or area.area < 1e-3:
                continue
            out.append(Reserve("channel", net, f"{a}|{b}", area, pin=f"{a}-{b}", courtyards=False))
            if report is not None:
                report.setdefault("channels", []).append(dict(net=net, edge=f"{a}-{b}", cost=round(d * grid, 2),
                                                              length=round(line.length, 2)))
    return out


# --------------------------------------------------------------------------------------------- the mover
class Mover:
    def __init__(self, ctx, poses, reserves, loop_cap=LOOP_CAP, step=STEP, radius=RADIUS):
        self.ctx, self.poses, self.reserves = ctx, dict(poses), list(reserves)
        self.loop0 = ctx.loop_lengths(ctx.poses0)
        self.loop_cap, self.step, self.radius = loop_cap, step, radius
        self.cy = {r: ctx.courtyard(r, self.poses[r]) for r in ctx.fps}
        self.moves = []

    def _outline(self):
        if getattr(self, "_ol", None) is None:
            self._ol = self.ctx.outline.buffer(1e-6)
            shapely.prepare(self._ol)
            self._olb = self.ctx.outline.boundary
        return self._ol

    def legal(self, ref, pose, ignore=()):
        ctx = self.ctx
        cy = ctx.courtyard(ref, pose)
        if not self._outline().contains(cy):
            return False
        x0, y0, x1, y1 = cy.bounds
        for r, other in self.cy.items():
            if r == ref or r in ignore:
                continue
            a0, b0, a1, b1 = other.bounds
            if a0 >= x1 or a1 <= x0 or b0 >= y1 or b1 <= y0:
                continue
            if other.intersects(cy) and other.intersection(cy).area > 1e-5:
                return False
        for p, g in ctx.pads(ref, pose):
            if g.distance(self._olb) < ctx.edge_clr - 1e-6:
                return False
        trial = dict(self.poses)
        trial[ref] = pose
        if self.reserves and conflicts(ctx, trial, self.reserves, refs=[ref]):
            return False
        if self.loop0 and any(ref == m for _n, mem in ctx.loops for m, _ in mem):
            ll = ctx.loop_lengths(trial)
            cur = ctx.loop_lengths(self.poses)
            for k, v in ll.items():
                if v > self.loop_cap * self.loop0.get(k, v) + 1e-6 and v > cur.get(k, v) + 1e-6:
                    return False
        return True

    def offsets(self):
        if getattr(self, "_offs", None) is None:
            n = int(round(self.radius / self.step))
            offs = [(i * self.step, j * self.step, math.hypot(i, j) * self.step) for i in range(-n, n + 1)
                    for j in range(-n, n + 1) if math.hypot(i, j) * self.step <= self.radius + 1e-9]
            offs.sort(key=lambda o: (round(o[2], 6), o[0], o[1]))
            self._offs = offs
        return self._offs

    def relocate(self, ref, ignore=(), rots=True):
        """Smallest legal move of `ref` (a turn costs 1 mm more); (pose, cost) or None."""
        best = None
        x, y, rot, side = self.poses[ref]
        rl = [rot] + ([(rot + k) % 360 for k in (90, 180, 270)] if rots else [])
        for k, r in enumerate(rl):
            pen = 0.0 if k == 0 else 1.0
            for dx, dy, d in self.offsets():
                if best is not None and d + pen >= best[1]:
                    break
                pose = (x + dx, y + dy, r, side)
                if self.legal(ref, pose, ignore=ignore):
                    best = (pose, d + pen)
                    break
        return best

    def set(self, ref, pose, why=""):
        old = self.poses[ref]
        self.poses[ref] = pose
        self.cy[ref] = self.ctx.courtyard(ref, pose)
        self.moves.append(dict(ref=ref, why=why, frm=[round(v, 3) if isinstance(v, float) else v for v in old],
                               to=[round(v, 3) if isinstance(v, float) else v for v in pose]))

    def clear(self, max_sweeps=3):
        unresolved = []
        for _ in range(max_sweeps):
            cf = conflicts(self.ctx, self.poses, self.reserves)
            if not cf:
                return []
            by = {}
            for ref, r, a in cf:
                by.setdefault(ref, []).append((r, a))
            progress = False
            unresolved = []
            for ref in sorted(by, key=lambda k: (-sum(a for _, a in by[k]), k)):
                why = ", ".join(sorted({f"{r.kind} {r.pin or r.net}" for r, _ in by[ref]}))
                if ref in self.ctx.fixed:
                    unresolved.append(dict(ref=ref, reason="fixed", areas=why))
                    continue
                if not conflicts(self.ctx, self.poses, self.reserves, refs=[ref]):
                    continue
                got = self.relocate(ref)
                if got is None:
                    unresolved.append(dict(ref=ref, reason=f"no legal pose within {self.radius} mm", areas=why))
                    continue
                self.set(ref, got[0], why)
                progress = True
            if not progress:
                break
        return unresolved


# --------------------------------------------------------------------------------------------- partners
def _approach(ctx, poses, end, u, pad_geom, net, obst, length, own=()):
    """Approach cost from a pin's escape point to a pad: segment length + W_BLOCKED x its length in `obst`."""
    e = (end[0] + u[0] * length, end[1] + u[1] * length)
    q = pad_geom.centroid
    seg = LineString([e, (q.x, q.y)])
    seg = seg.difference(pad_geom)
    if seg.is_empty:
        return 0.0
    # Intersect only obstacles along this escape. Union clipped intervals to
    # count overlaps between the moving and stationary geometry once.
    if isinstance(obst, shapely.STRtree):
        hits = obst.geometries.take(obst.query(seg, predicate="intersects"))
        cuts = [seg.intersection(g) for g in hits]
        cuts.extend(seg.intersection(g) for g in own if seg.intersects(g))
        # GEOS clips independently and can leave nearly collinear pieces
        # separated by roundoff. Merge their 1-D projections on the segment.
        dx, dy = q.x - e[0], q.y - e[1]
        norm = math.hypot(dx, dy)
        if not norm:
            return 0.0
        ux, uy = dx / norm, dy / norm
        intervals = []
        for piece in shapely.get_parts(cuts):
            if piece.is_empty or piece.length == 0:
                continue
            xy = shapely.get_coordinates(piece)
            pos = (xy[:, 0] - e[0]) * ux + (xy[:, 1] - e[1]) * uy
            intervals.append((pos.min(), pos.max()))
        blocked = right = 0.0
        for lo, hi in sorted(intervals):
            blocked += max(0.0, hi - max(lo, right))
            right = max(right, hi)
    else:
        blocked = seg.intersection(obst).length if obst is not None else 0.0
    return seg.length + W_BLOCKED * blocked


def face_partners(ctx, mover, radius=15.0, step=0.25, length=ESCAPE_LEN, w_disp=0.3, report=None, nets=None):
    pins = [pp for pp in small_power_pins(ctx, mover.poses) if nets is None or pp[2] in nets]
    by_partner = {}
    for ref, p, net, _g, u, end in pins:
        if net in ctx.zoned:
            continue
        cands = []
        for r2, fp2 in ctx.fps.items():
            if r2 == ref or r2 in ctx.fixed or len([q for q in fp2.pads if q.net]) >= 3:
                continue
            a = sum(g.area for q, g in ctx.pads(r2, mover.poses[r2]) if q.net == net)
            if a > 0:
                d = min(g.distance(Point(end)) for q, g in ctx.pads(r2, mover.poses[r2]) if q.net == net)
                cands.append((-round(a, 3), d, r2))
        if cands:
            r2 = sorted(cands)[0][2]
            by_partner.setdefault(r2, []).append((ref, p, net, u, end))
    rows = []
    for r2 in sorted(by_partner, key=lambda k: -sum(g.area for _, g in ctx.pads(k, mover.poses[k]))):
        pins2 = by_partner[r2]

        static = []
        for ref, p, net, u, end in pins2:
            w, c = ctx.power[net]
            g = w / 2 + c
            obs = []
            for r in ctx.fps:
                if r == r2:
                    continue
                pp = ctx.pads(r, mover.poses[r])
                obs += [geom.buffer(g) for q, geom in pp if q.net != net]
                if r != ref and not any(q.net == net for q, _ in pp):
                    obs.append(mover.cy[r])
            ob = shapely.STRtree(obs)
            static.append((ref, p, net, u, end, g, ob))

        def cost_at(pose):
            tot = 0.0
            pads2 = ctx.pads(r2, pose)
            for ref, p, net, u, end, g, ob in static:
                mine = [geom for q, geom in pads2 if q.net == net]
                if not mine:
                    return math.inf
                own = [geom.buffer(g) for q, geom in pads2 if q.net != net]
                tot += min(_approach(ctx, mover.poses, end, u, m, net, ob, length, own) for m in mine)
            return tot
        cur = mover.poses[r2]
        c0 = cost_at(cur)
        n = int(round(radius / step))
        cands = []
        outline = ctx.outline.buffer(1e-6)
        shapely.prepare(outline)
        for rot in (0.0, 90.0, 180.0, 270.0):
            for i in range(-n, n + 1):
                for j in range(-n, n + 1):
                    d = math.hypot(i, j) * step
                    if d > radius:
                        continue
                    pose = (cur[0] + i * step, cur[1] + j * step, rot, cur[3])
                    cy = ctx.courtyard(r2, pose)
                    if not outline.contains(cy):
                        continue
                    cands.append((pose, d))
        scored = []
        for pose, d in cands:
            cc = cost_at(pose)
            if math.isfinite(cc):
                scored.append((cc + w_disp * d, cc, d, pose))
        scored.sort(key=lambda t: (round(t[0], 6), t[3]))
        took = None
        tried = 0
        stats = Counter()
        top = [dict(cost=round(cc, 2), d=round(d, 2), pose=[round(v, 2) if isinstance(v, float) else v for v in pose])
               for _t, cc, d, pose in scored[:5]]
        for tot, cc, d, pose in scored:
            # Sorted by cost plus displacement. A later pose may still qualify.
            if cc > 0.8 * c0 or c0 - cc < 1.0:
                continue
            # parts the new courtyard lands on: each moved by the minimal legal step, the partner at its new pose
            cy = ctx.courtyard(r2, pose)
            hit = [r for r, g in mover.cy.items() if r != r2 and g.intersects(cy) and g.intersection(cy).area > 1e-5]
            if any(r in ctx.fixed or len([q for q in ctx.fps[r].pads if q.net]) >= 3 for r in hit):
                stats["lands on a fixed part or IC"] += 1
                continue
            tried += 1
            if tried > MAX_TRIES:
                break
            save_poses, save_cy, save_moves = dict(mover.poses), dict(mover.cy), list(mover.moves)
            mover.poses[r2] = pose
            mover.cy[r2] = cy
            ok = mover.legal(r2, pose, ignore=set(hit))
            for r in hit:
                if not ok:
                    break
                got = mover.relocate(r)
                if got is None:
                    ok = False
                    stats[f"cannot push {r}"] += 1
                    break
                mover.set(r, got[0], f"pushed by {r2}")
            if not ok and not stats:
                stats["illegal"] += 1
            if ok and mover.legal(r2, pose):
                mover.poses[r2] = save_poses[r2]
                mover.set(r2, pose, f"face_partner {', '.join(f'{a}.{p.number}' for a, p, *_ in pins2)}")
                took = dict(partner=r2, pins=[f"{a}.{p.number}" for a, p, *_ in pins2], cost_before=round(c0, 2),
                            cost_after=round(cc, 2), moved_mm=round(d, 2), rot=pose[2], pushed=hit)
                break
            mover.poses, mover.cy, mover.moves = save_poses, save_cy, save_moves
        rows.append(took or dict(partner=r2, pins=[f"{a}.{p.number}" for a, p, *_ in pins2],
                                 cost_before=round(c0, 2), kept="no pose >= 20 % better that is legal",
                                 tried=tried, rejected=dict(stats), best=top))
    if report is not None:
        report["partners"] = rows
    return rows


# --------------------------------------------------------------------------------------------- approach term
APPROACH_REF = 5.0      # mm: the approach length one unit of the power_approach term stands for


def _partner(ctx, poses, ref, net, end, held=None):
    """face_partners' partner of a small power pin: the part (not the pin's own, not held, not an IC) with the
    largest pad area on `net`, nearest to the pin's outer end on a tie; None if there is none."""
    held = ctx.fixed if held is None else held
    cands = []
    for r2, fp2 in ctx.fps.items():
        if r2 == ref or r2 in held or len([q for q in fp2.pads if q.net]) >= 3:
            continue
        pp = [(q, g) for q, g in ctx.pads(r2, poses[r2]) if q.net == net]
        if pp:
            a = sum(g.area for _, g in pp)
            d = min(g.distance(Point(end)) for _, g in pp)
            cands.append((-round(a, 3), round(d, 3), r2))
    return sorted(cands)[0][2] if cands else None


class ApproachTerm:
    """P2's approach cost as a placement term (setting power_approach): for each small power pin (an IC's pad
    narrower than its net's class, the net without a same-net zone), the class-width approach from the pin's
    escape point (`length` beyond its outer end) to the nearest same-net pad of its partner (`_partner`, chosen once
    on the poses given): segment length + W_BLOCKED x its length inside the other-net pads of the term's parts grown
    by w/2 + c and the courtyards of its parts that have no pad on the net (the pin's owner and the partner
    excepted) -- pad geometry only, no routing. Pin k weighs `I_k / I_max`, the class width standing for the current
    (a class is sized from its current), and the value is weight x sum(weight_k x approach_k) / APPROACH_REF.

    Hot loops (`hot_loops`, measured on the poses given): a loop longer than `loop_cap` x its length there adds
    LOOP_BARRIER x the excess ratio, so the term does not buy approach with loop length (the gate checks it again).

    Parts: the pins' owners and partners (the pair the cost is about), the loops' members, and `obstacles` (refs):
    other parts priced as blockers. A part outside them is not seen (it would have to be re-priced on every move of
    its own)."""

    LOOP_BARRIER = 50.0

    def __init__(self, board, poses, weight=1.0, length=ESCAPE_LEN, obstacles=(), ctx=None, loop_cap=LOOP_CAP):
        self.ctx = ctx or context(board)
        ctx = self.ctx
        self.u2r = {fp.uuid: fp.ref for fp in board.footprints}
        self.r2u = {r: u for u, r in self.u2r.items()}
        self.weight, self.length, self.loop_cap = float(weight), float(length), float(loop_cap)
        p0 = self._poses(poses)
        held = {r for r in ctx.fixed if len([q for q in ctx.fps[r].pads if q.net]) >= 3 or _is_connector(ctx.fps[r])
                or ctx.fps[r].locked or ctx.fps[r].edge_cuts}
        self.pins = []
        wmax = max((w for w, _c in ctx.power.values()), default=1.0)
        for ref, p, net, _g, _u, end in small_power_pins(ctx, p0):
            if net in ctx.zoned:
                continue
            r2 = _partner(ctx, p0, ref, net, end, held=held)
            if r2 is not None:
                self.pins.append((ref, p.number, net, r2, ctx.power[net][0] / wmax))
        self.members = sorted({r for pin in self.pins for r in (pin[0], pin[3])})
        self.loops = hot_loops(board, decaps=True) if self.pins else []
        self.loops0 = ctx.loop_lengths(p0, self.loops)
        loop_refs = {r for _n, mem in self.loops for r, _ in mem}
        self.seen = sorted(set(self.members) | ({r for r in obstacles if r in ctx.fps} | loop_refs
                                                 if self.pins else set()))
        self._memo = {}
        self._vals = {}

    def _poses(self, poses):
        out = dict(self.ctx.poses0)
        for k, v in poses.items():
            r = self.u2r.get(k, k)
            if r in out:
                out[r] = tuple(v)
        return out

    def parts(self):
        """uuids of the parts whose moves change the term."""
        return {self.r2u[r] for r in self.seen if r in self.r2u}

    def _geo(self, ref, pose):
        """(bounds of courtyard and pads, [(net, pad polygon, its bounds)], courtyard, {grow: [grown pads]})."""
        k = (ref, pose)
        g = self._memo.get(k)
        if g is None:
            if len(self._memo) > 20000:
                self._memo.clear()
            pads = [(q.net, pg, pg.bounds) for q, pg in self.ctx.pads(ref, pose)]
            cy = self.ctx.courtyard(ref, pose)
            b = unary_union([cy] + [pg for _n, pg, _b in pads]).bounds
            g = (b, pads, cy, {})
            self._memo[k] = g
        return g

    def costs(self, poses):
        """[(pin, partner, approach mm)] at these poses (uuid- or ref-keyed; parts not given at their input pose).
        Each approach is P2's `_approach` with the obstacles the segment can meet (bounding boxes first)."""
        ctx = self.ctx
        P = self._poses(poses)
        out = []
        owners = {}
        for ref in {pin[0] for pin in self.pins}:
            for _r, p, _net, _g, u, end in small_power_pins(ctx, P, refs={ref}):
                owners[(ref, p.number)] = (u, end)
        for ref, num, net, r2, _wk in self.pins:
            ue = owners.get((ref, num))
            _b2, pads2, _cy2, _gr2 = self._geo(r2, P[r2])
            mine = [pg for n_, pg, _b in pads2 if n_ == net]
            if ue is None or not mine:
                out.append((f"{ref}.{num}", r2, 0.0))
                continue
            w, c = ctx.power[net]
            gr = w / 2 + c
            u, end = ue
            e = (end[0] + u[0] * self.length, end[1] + u[1] * self.length)
            best = math.inf
            for m in mine:
                q = m.centroid
                seg = LineString([e, (q.x, q.y)]).difference(m)
                if seg.is_empty:
                    best = 0.0
                    break
                sx0, sy0, sx1, sy1 = seg.bounds
                hits = []
                for r in self.seen:
                    b, pads, cy, grown = self._geo(r, P[r])
                    if b[0] - gr > sx1 or b[2] + gr < sx0 or b[1] - gr > sy1 or b[3] + gr < sy0:
                        continue
                    for n_, pg, pb in pads:
                        if n_ == net or pb[0] - gr > sx1 or pb[2] + gr < sx0 or pb[1] - gr > sy1 or pb[3] + gr < sy0:
                            continue
                        if pg.distance(seg) < gr:
                            key = (id(pg), gr)
                            gg = grown.get(key)
                            if gg is None:
                                gg = grown[key] = pg.buffer(gr)
                            hits.append(gg)
                    if r not in (ref, r2) and not any(n_ == net for n_, _pg, _pb in pads) and cy.intersects(seg):
                        hits.append(cy)
                blocked = seg.intersection(unary_union(hits)).length if hits else 0.0
                best = min(best, seg.length + W_BLOCKED * blocked)
            out.append((f"{ref}.{num}", r2, best))
        return out

    def loop_excess(self, poses):
        """sum over hot loops of max(0, length / input length - loop_cap)."""
        if not self.loops0:
            return 0.0
        l1 = self.ctx.loop_lengths(self._poses(poses), self.loops)
        return sum(max(0.0, l1[k] / v - self.loop_cap) for k, v in self.loops0.items() if v and k in l1)

    def value(self, poses):
        if not self.pins:
            return 0.0
        P = self._poses(poses)
        key = tuple(P[r] for r in self.seen)
        v = self._vals.get(key)
        if v is None:
            if len(self._vals) > 256:
                self._vals.clear()
            v = self.weight * sum(pin[4] * c for pin, (_a, _b, c) in zip(self.pins, self.costs(P))) / APPROACH_REF
            v += self.LOOP_BARRIER * self.loop_excess(P)
            self._vals[key] = v
        return v

    def total_mm(self, poses):
        return sum(c for _a, _b, c in self.costs(poses))


class WithApproach:
    """The placer's physics terms (haslam.physics.place_terms.Terms, or None) plus an ApproachTerm: the annealer's
    `terms` interface (parts, total, delta); the structure count stays the physics' (the approach is priced on it).
    The physics' hot structures (commutation cells, decaps) carry a barrier: a structure whose cost passes
    `loop_cap` x its cost on the poses given adds ApproachTerm.LOOP_BARRIER x the excess ratio, so the approach is
    not bought with hot-loop inductance (the placer's gate checks their values again)."""

    HOT = ("commutation", "decap")

    def __init__(self, phys, approach, poses=None, loop_cap=LOOP_CAP):
        self.phys, self.approach = phys, approach
        self._pp = set(phys.parts()) if phys is not None else set()
        self.structs = list(getattr(phys, "structs", []) or [])
        self.loop_cap = loop_cap
        self.hot0 = {}
        if phys is not None and poses is not None and hasattr(phys, "delta_by_struct"):
            phys.total(poses)
            self.hot0 = {k: phys._scost[k] for k, st in enumerate(self.structs)
                         if st.kind in self.HOT and phys._scost[k] > 1e-9}

    def _barrier(self, k, cost):
        return ApproachTerm.LOOP_BARRIER * max(0.0, cost / self.hot0[k] - self.loop_cap)

    def parts(self):
        return self._pp | self.approach.parts()

    def total(self, poses):
        t = 0.0
        if self.phys is not None:
            t = self.phys.total(poses)
            t += sum(self._barrier(k, self.phys._scost[k]) for k in self.hot0)
        return t + self.approach.value(poses)

    def delta(self, poses, moved_uuids, new_poses):
        d = 0.0
        mp = [u for u in moved_uuids if u in self._pp]
        if mp and self.phys is not None:
            sub = {u: new_poses[u] for u in mp}
            if self.hot0:
                dp, per = self.phys.delta_by_struct(poses, mp, sub)
                d += dp
                for k, dk in per.items():
                    if k in self.hot0:
                        c = self.phys._scost[k]
                        d += self._barrier(k, c + dk) - self._barrier(k, c)
            else:
                d += self.phys.delta(poses, mp, sub)
        ap = self.approach.parts()
        if any(u in ap for u in moved_uuids):
            new = dict(poses)
            new.update(new_poses)
            d += self.approach.value(new) - self.approach.value(poses)
        return d

    def __getattr__(self, name):
        if name == "phys":
            raise AttributeError(name)
        return getattr(self.phys, name)


# --------------------------------------------------------------------------------------------- annealer term
ROOM_CLASS = 1000       # soft-overlap classes of the power-room term: ROOM_CLASS + k per box (escape_band: 2 + k)


def escape_grid(P, weight=1.0, length=ESCAPE_LEN, loads=None, declared_only=False):
    """The placer's form of the escape boxes (setting power_room 1): a soft term in the shape of
    haslam.place.escape_band.escape_grid. Box k, in its owner's library frame, is a class ROOM_CLASS + k source
    that turns with the owner; every part on its side with no pad on box k's net carries its body (rt.g_own_exact)
    as a class ROOM_CLASS + k target, so it pays weight x overlap / mean part area, as silk does. Boxes of nets with a
    same-net zone are left out (as escape_boxes). Returns (grid, report row)."""
    from .exact import _grid_rects
    from .problem import geom_to_lib
    ctx = context(P.board, loops=False)
    if declared_only:
        ctx.power.clear()
    if loads:
        from haslam.physics import operating_copper
        t = P.board.stackup.cu_thickness if P.board.stackup else []
        for net, amps in loads.items():
            w, c = _class(P.board, net)
            target = operating_copper.target({}, amps, min(t[0], t[-1]) if t else 0.035, 0.)
            if target > (w or 0.) or net in ctx.power:
                ctx.power[net] = (max(target, w or 0.), c)
    by_ref = {p.ref: p for p in P.parts if not getattr(p, "decor", False)}
    out, rows = {}, []

    def entry(p):
        if p.i not in out:
            out[p.i] = (0 if p.s > 0 else 1, [[] for _ in p.rots], [[] for _ in p.rots])
        return out[p.i]
    boxes = [bx for bx in escape_boxes(ctx, ctx.poses0, length=length) if bx.owner in by_ref]
    for k, bx in enumerate(boxes):
        pk = by_ref[bx.owner]
        cls = ROOM_CLASS + k
        lib = [geom_to_lib(bx.geom, *ctx.poses0[bx.owner]).bounds]
        e = entry(pk)
        for kk, rt in enumerate(pk.rots):
            e[1][kk] += [r + (cls, weight) for r in _grid_rects(P, pk, lib, rt.rot)]
        for q in by_ref.values():
            if q.i == pk.i or q.s != pk.s or bx.net in {pd.net for pd in q.fp.pads}:
                continue
            eq = entry(q)
            for kk, rt in enumerate(q.rots):
                a, b, c, d = rt.g_own_exact
                eq[2][kk].append((a, b, c, d, cls))
        rows.append(dict(pin=bx.pin, net=bx.net))
    return out, dict(boxes=rows, weight=weight, length=length)


# --------------------------------------------------------------------------------------------- driver
def courtyard_overlaps(ctx, poses):
    refs = sorted(ctx.fps)
    cys = {r: ctx.courtyard(r, poses[r]) for r in refs}
    out = []
    for i, a in enumerate(refs):
        for b in refs[i + 1:]:
            if cys[a].intersects(cys[b]) and cys[a].intersection(cys[b]).area > 1e-5:
                out.append(f"{a}-{b}")
    return out


def run(board, mode, extra=(), report=None, radius=RADIUS, loop_cap=LOOP_CAP, length=ESCAPE_LEN):
    """New poses {ref: (x, y, rot, side)} for `board` under `mode`, and fills `report`."""
    rep = report if report is not None else {}
    ctx = context(board)
    poses = dict(ctx.poses0)
    mover = Mover(ctx, poses, [], loop_cap=loop_cap, radius=radius)
    rep["mode"] = mode
    rep["power_nets"] = {n: dict(w=w, c=c) for n, (w, c) in sorted(ctx.power.items())}
    rep["fixed"] = sorted(ctx.fixed)
    rep["loops_before"] = ctx.loop_lengths(ctx.poses0)
    rep["overlaps_before"] = courtyard_overlaps(ctx, ctx.poses0)
    modes = ["face_partner", "escape_room", "channel_reserve"] if mode == "all" else [mode]
    for m in modes:
        if m == "face_partner":
            face_partners(ctx, mover, length=length, report=rep)
        elif m == "escape_room":
            boxes = escape_boxes(ctx, mover.poses, length=length)
            mover.reserves += boxes
            rep["escape_boxes"] = [b.to_dict() for b in boxes]
            rep["escape_conflicts_before"] = sorted({f"{r} in {rv.pin}" for r, rv, _ in
                                                     conflicts(ctx, mover.poses, boxes)})
            rep["escape_unresolved"] = mover.clear()
        elif m == "channel_reserve":
            # paths on the current poses, cleared, then once more on the poses that left (parts moved)
            for k in range(2):
                ch = channels(ctx, mover.poses, report=rep.setdefault(f"channel_round{k}", {}))
                keep = [r for r in mover.reserves if r.kind != "channel"]
                mover.reserves = keep + ch
                rep[f"channel_round{k}"]["conflicts"] = sorted({f"{r} in {rv.net} {rv.pin}" for r, rv, _ in
                                                                conflicts(ctx, mover.poses, ch)})
                rep[f"channel_round{k}"]["unresolved"] = mover.clear()
                if not rep[f"channel_round{k}"]["conflicts"]:
                    break
        elif m == "extra":
            pass
        else:
            raise ValueError(f"mode {m!r}")
    if extra:
        mover.reserves += list(extra)
        rep["extra_conflicts_before"] = sorted({f"{r} in {rv.kind} {rv.net} {rv.pin}" for r, rv, _ in
                                                conflicts(ctx, mover.poses, list(extra))})
        rep["extra_unresolved"] = mover.clear()
    rep["moves"] = mover.moves
    rep.update(cost(ctx, mover.poses))
    return mover.poses, rep


def cost(ctx, poses):
    """Placement cost against the input: displacement, hot loops, courtyard overlaps."""
    disp = {}
    for r, p in poses.items():
        p0 = ctx.poses0[r]
        d = math.dist(p[:2], p0[:2])
        dr = abs((p[2] - p0[2] + 180) % 360 - 180)
        if d > 1e-4 or dr > 1e-3:
            disp[r] = dict(mm=round(d, 3), rot=round(dr, 1))
    l0, l1 = ctx.loop_lengths(ctx.poses0), ctx.loop_lengths(poses)
    return dict(displaced=disp, displacement_mm=round(sum(v["mm"] for v in disp.values()), 3),
                loops_after=l1, loop_ratio={k: round(l1[k] / l0[k], 3) for k in l1 if l0.get(k)},
                overlaps_after=courtyard_overlaps(ctx, poses))


def write(src, dst, board, poses, ctx=None):
    """Write the moved footprints of `board` (poses by ref) to dst, with the project files beside it."""
    from haslam.place.writer import write_sexpr
    by_ref = {fp.ref: fp for fp in board.footprints}
    out = {}
    for r, p in poses.items():
        fp = by_ref[r]
        if math.dist(p[:2], (fp.x, fp.y)) > 1e-6 or abs((p[2] - fp.rot + 180) % 360 - 180) > 1e-6:
            out[fp.uuid] = (round(p[0], 4), round(p[1], 4), p[2] % 360, p[3])
    src, dst = Path(src), Path(dst)
    if out:
        write_sexpr(src, dst, out)
    else:
        shutil.copy(src, dst)
    for ext in ("kicad_pro", "kicad_dru"):
        s = src.with_suffix(f".{ext}")
        if s.exists():
            shutil.copy(s, dst.with_suffix(f".{ext}"))
    return len(out)


def outline_same(a, b):
    ua, ub = unary_union(a.outline), unary_union(b.outline)
    return ua.symmetric_difference(ub).area < 1e-6


def reserves_from_json(rows):
    return [Reserve(r.get("kind", "push"), r["net"], r.get("owner", ""), shapely.from_wkt(r["wkt"]),
                    pin=r.get("pin", ""), courtyards=bool(r.get("courtyards", False))) for r in rows]


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("mode", choices=("escape_room", "face_partner", "channel_reserve", "all", "none"))
    ap.add_argument("input")
    ap.add_argument("output")
    ap.add_argument("--report")
    ap.add_argument("--extra-reserve", help="JSON list of {net, wkt, kind, pin, owner, courtyards}: more areas to clear")
    ap.add_argument("--radius", type=float, default=RADIUS)
    ap.add_argument("--loop-cap", type=float, default=LOOP_CAP)
    ap.add_argument("--length", type=float, default=ESCAPE_LEN)
    ap.add_argument("--cache", help="folder: reuse the output of an identical earlier call (the pass is deterministic)")
    a = ap.parse_args(argv)
    key = None
    if a.cache:
        import hashlib
        h = hashlib.sha1(Path(a.input).read_bytes())
        h.update(Path(__file__).read_bytes())
        h.update(json.dumps([a.mode, a.radius, a.loop_cap, a.length,
                             Path(a.extra_reserve).read_text() if a.extra_reserve else ""]).encode())
        key = Path(a.cache) / h.hexdigest()[:20]
        if (key / "out.kicad_pcb").exists():
            shutil.copy(key / "out.kicad_pcb", a.output)
            for ext in ("kicad_pro", "kicad_dru"):
                s_ = Path(a.input).with_suffix(f".{ext}")
                if s_.exists():
                    shutil.copy(s_, Path(a.output).with_suffix(f".{ext}"))
            if a.report:
                shutil.copy(key / "report.json", a.report)
            print(f"cached {key}")
            return 0
    from haslam.board.kicad_file import load
    board = load(a.input, rules=True)
    extra = reserves_from_json(json.loads(Path(a.extra_reserve).read_text())) if a.extra_reserve else ()
    rep = {}
    if a.mode == "none":
        ctx = context(board)
        poses = dict(ctx.poses0)
        mover = Mover(ctx, poses, list(extra), loop_cap=a.loop_cap, radius=a.radius)
        rep.update(mode="none", loops_before=ctx.loop_lengths(ctx.poses0))
        if extra:
            rep["extra_conflicts_before"] = sorted({f"{r} in {rv.kind} {rv.net} {rv.pin}" for r, rv, _ in
                                                    conflicts(ctx, poses, list(extra))})
            rep["extra_unresolved"] = mover.clear()
        rep["moves"] = mover.moves
        rep.update(cost(ctx, mover.poses))
        poses = mover.poses
    else:
        poses, rep = run(board, a.mode, extra=extra, report=rep, radius=a.radius, loop_cap=a.loop_cap,
                         length=a.length)
    n = write(a.input, a.output, board, poses)
    out_board = load(a.output, rules=True)
    rep["written"] = n
    rep["outline_unchanged"] = outline_same(board, out_board)
    if a.report:
        Path(a.report).write_text(json.dumps(rep, indent=1, default=str) + "\n")
    if key is not None:
        key.mkdir(parents=True, exist_ok=True)
        shutil.copy(a.output, key / "out.kicad_pcb")
        (key / "report.json").write_text(json.dumps(rep, indent=1, default=str) + "\n")
    print(json.dumps({k: rep.get(k) for k in ("mode", "displacement_mm", "loop_ratio", "overlaps_after",
                                              "outline_unchanged", "written")}, default=str))
    return 0


if __name__ == "__main__":
    sys.exit(main())
