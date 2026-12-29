# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Negotiated two-layer maze router (after PathFinder: conflicts are allowed at first and grow dearer until none is left).

Layer 0 is the front, 1 the back, which carries the ground plane: length there is dearer. Each cell of a clearance map
says whose copper may have its centre line there: FREE, BLOCKED or one net's number. Wide nets neck down to the narrowest
width near their pads.
"""
import heapq
import time
from dataclasses import dataclass

import numpy as np
import shapely
from numba import njit

FREE, BLOCKED = -1, -2
NECK_MM = 1.0           # a wide net may neck down this near a pad
PINCH_MM = 0.25         # and must do so this near pads too close together for its width
FIRST_WAY = (0.25, 3.0)  # a net that goes first: factors on its price of a conflict (others give way) and on that of the back and of a via
PLANE_VIA = 0.4         # share of a signal via's price that a ground via costs: it does not cut the plane
PRESSURE = (0.3, 1.35, 12.0)    # price of a conflict: at first, growth per round, at most
PATIENCE = 25           # rounds without fewer conflicts before the negotiation is given up
SETTLED = 1000.0        # price of a conflict when the others are fixed
ASIDE = 1.0             # price of a conflict for a net the designer changed while the rest is kept: the rest may be moved by it


@dataclass
class Terminal:
    """A piece of existing copper."""
    net: str
    layers: tuple
    name: str
    shape: object


@dataclass
class Failure:
    net: str
    names: list
    at: tuple
    walled: bool        # by fixed copper, not by other tracks


@dataclass
class Result:
    tracks: list        # (net, "F" or "B", width, [(x, y), (x, y)])
    vias: list          # (net, x, y)
    failed: list
    paths: list         # [(net, to the plane, [path..])] in cells, to go on from
    moved: list         # nets that were rerouted although nobody asked, when going on from a finished plan


def _disc(radius, grid):
    n = int(radius / grid) + 1
    a, b = np.mgrid[-n:n + 1, -n:n + 1]
    m = np.hypot(a, b) * grid < radius - 1e-6
    return np.stack([a[m], b[m]], 1).astype(np.int32)


@njit(cache=True)
def _stamp(count, disc, ys, xs, sign, mark, tag):
    """Add `sign` once to every cell within the disc of any path cell."""
    H, W = count.shape
    for i in range(len(ys)):
        for a, b in disc:
            v = ys[i] + a
            u = xs[i] + b
            if 0 <= v < H and 0 <= u < W and mark[v, u] != tag:
                mark[v, u] = tag
                count[v, u] += sign


@njit(cache=True)
def _search(net, own_wide, own_neck, near, own_via, n_wide, n_neck, n_via, h_track, h_via, source, target, window, target_box,
            pressure, back_cost, via_cost, to_plane, only):
    """A* from the source cells to the target mask, or to the plane. Returns [(layer, y, x)], layer 2 being a via; (-1, ..) if none.

    Distances are float64: with float32 a large pressure swallows the small steps and the search never ends."""
    y0, x0, y1, x1 = window
    H = y1 - y0
    W = x1 - x0
    dist = np.full((2, H, W), 1e12, np.float64)
    came = np.full((2, H, W), -1, np.int8)
    heap = [(0.0, 0.0, 0, 0, 0)]
    heap.pop()
    estimate = 0.0 if to_plane else 1.0
    for i in range(len(source)):
        l, y, x = source[i]
        y -= y0
        x -= x0
        if 0 <= y < H and 0 <= x < W:
            dist[l, y, x] = 0
            heap.append((0.0, 0.0, int(l), int(y), int(x)))
    heapq.heapify(heap)
    dy = (0, 0, 1, -1, 1, 1, -1, -1)
    dx = (1, -1, 0, 0, 1, -1, 1, -1)
    end = (-1, -1, -1)
    while heap:
        _, d, l, y, x = heapq.heappop(heap)
        if d > dist[l, y, x] + 1e-4:
            continue
        Y = y + y0
        X = x + x0
        if target[l, Y, X] or (to_plane and l == 1):
            end = (l, y, x)
            break
        for k in range(9):
            if k < 8:
                v = y + dy[k]
                u = x + dx[k]
                m = l
                if v < 0 or u < 0 or v >= H or u >= W or (only >= 0 and l != only):
                    continue
                V = v + y0
                U = u + x0
                owner = own_wide[l, V, U]
                others = n_wide[l, V, U]
                step = 1.0 if k < 4 else 1.4142
                if owner != FREE and owner != net:
                    if not near[l, V, U]:
                        continue
                    owner = own_neck[l, V, U]
                    others = n_neck[l, V, U]
                    step *= 1.5
                    if owner != FREE and owner != net:
                        continue
                if l == 1:
                    step *= back_cost
                nd = d + step * (1 + h_track[l, V, U] + pressure * others)
            else:
                if only >= 0:
                    continue
                owner = own_via[Y, X]
                if owner != FREE and owner != net:
                    continue
                m = 1 - l
                v = y
                u = x
                nd = d + via_cost * (1 + h_via[Y, X] + pressure * n_via[Y, X])
            if nd < dist[m, v, u] - 1e-4:
                dist[m, v, u] = nd
                came[m, v, u] = k
                a = max(target_box[0] - v - y0, 0, v + y0 - target_box[2])
                b = max(target_box[1] - u - x0, 0, u + x0 - target_box[3])
                heapq.heappush(heap, (nd + estimate * (max(a, b) + 0.4142 * min(a, b)), nd, m, v, u))
    path = [(int(end[0]), int(end[1] + y0), int(end[2] + x0))]
    if end[0] < 0:
        return path
    l, y, x = end
    while came[l, y, x] >= 0:
        k = came[l, y, x]
        if k == 8:
            path.append((2, y + y0, x + x0))
            l = 1 - l
        else:
            y -= dy[k]
            x -= dx[k]
        path.append((int(l), int(y + y0), int(x + x0)))
    return path


@njit(cache=True)
def _straighten(ys, xs, wide, neck, pinned):
    """The same run with as few bends as its length allows: from each cell on, the farthest one that a diagonal and a straight piece
    (either first) reach over permitted cells, without more narrow cells than before. `pinned` cells stay: other branches end there."""
    n = len(ys)
    narrow = np.zeros(n + 1, np.int64)
    for i in range(n):
        narrow[i + 1] = narrow[i] + (not wide[ys[i], xs[i]])
    out = [(ys[0], xs[0])]
    i = 0
    while i < n - 1:
        last = i + 1
        while last < n - 1 and not pinned[last]:
            last += 1
        done = False
        for j in range(last, i + 1, -1):
            dy, dx = ys[j] - ys[i], xs[j] - xs[i]
            sy, sx = (dy > 0) - (dy < 0), (dx > 0) - (dx < 0)
            both = min(abs(dy), abs(dx))
            rest = max(abs(dy), abs(dx)) - both
            if both + rest > j - i:
                continue
            ry, rx = (sy, 0) if abs(dy) > abs(dx) else (0, sx)
            for diagonal_first in (True, False):
                y, x, bad, mark = ys[i], xs[i], 0, len(out)
                for k in range(both + rest):
                    if (k < both) if diagonal_first else (k >= rest):
                        y, x = y + sy, x + sx
                    else:
                        y, x = y + ry, x + rx
                    if not wide[y, x]:
                        bad += 1 if neck[y, x] else n
                    out.append((y, x))
                if bad <= narrow[j + 1] - narrow[i + 1]:
                    done = True
                    break
                del out[mark:]
            if done:
                i = j
                break
        if not done:
            i += 1
            out.append((ys[i], xs[i]))
    return out


class Router:
    """The maps of what is fixed. One Router can be run several times."""

    def __init__(self, area, grid, clear, edge, via, neck, widths, via_mm):
        self.x0, self.y0, x1, y1 = area.bounds
        self.grid, self.clear, self.via, self.neck, self.via_cost = grid, clear, via, neck, via_mm / grid
        self.shape = int(round((y1 - self.y0) / grid)) + 1, int(round((x1 - self.x0) / grid)) + 1
        self.X, self.Y = np.meshgrid(self.x0 + np.arange(self.shape[1]) * grid, self.y0 + np.arange(self.shape[0]) * grid)
        self.widths = sorted({neck, *widths})
        self.own = {w: np.full((2, *self.shape), FREE, np.int32) for w in self.widths}
        self.own_via = np.full(self.shape, FREE, np.int32)
        for w in self.widths:
            self.own[w][:, ~shapely.contains_xy(area.buffer(-(edge + w / 2)), self.X, self.Y)] = BLOCKED
        self.own_via[~shapely.contains_xy(area.buffer(-(edge + via / 2)), self.X, self.Y)] = BLOCKED
        self.price = np.zeros((2, *self.shape), np.float32)     # surcharge per step
        self.piece = np.full((2, *self.shape), -1, np.int32)    # terminal at each cell
        self.near = np.zeros((2, *self.shape), bool)
        self.terminals, self._parent, self._number = [], [], {}

    def _within(self, shape, reach):
        """(window, mask in it) of the cells within `reach` of the shape."""
        a, b, c, d = shape.bounds
        lo = lambda v, o: max(0, int((v - reach - o) / self.grid))
        hi = lambda v, o: max(0, int((v + reach - o) / self.grid) + 2)
        window = np.s_[lo(b, self.y0):hi(d, self.y0), lo(a, self.x0):hi(c, self.x0)]
        return window, shapely.contains_xy(shape.buffer(reach) if reach else shape, self.X[window], self.Y[window])

    def number(self, net):
        return self._number.setdefault(net, len(self._number)) if net else BLOCKED

    @staticmethod
    def _claim(own, mask, number):
        own[mask & (own != FREE) & (own != number)] = BLOCKED
        own[mask & (own == FREE)] = number

    def block(self, shape, net, layers, clear=0.0):
        """Copper of `net` ("" for none): others keep their clearance."""
        clear, number = max(self.clear, clear), self.number(net)
        for w in self.widths:
            window, mask = self._within(shape, w / 2 + clear)
            for layer in layers:
                self._claim(self.own[w][layer][window], mask, number)
        window, mask = self._within(shape, self.via / 2 + clear)
        self._claim(self.own_via[window], mask, number)

    def keep_out(self, shape, layer):
        """No track, of any net, touches the shape."""
        for w in self.widths:
            window, mask = self._within(shape, w / 2)
            self.own[w][layer][window][mask] = BLOCKED

    def pinch(self, shape, layer, width):
        """Tracks of this width neck down here."""
        window, mask = self._within(shape, PINCH_MM)
        self.own[width][layer][window][mask] = BLOCKED

    def no_via(self, shape, reach):
        """No via's centre lies within `reach` of the shape."""
        window, mask = self._within(shape, reach)
        self.own_via[window][mask] = BLOCKED

    def terminal(self, shape, net, layers, name, core=None, near=True):
        """Copper that tracks of `net` start from or end on; `core`: where their centre line may do so."""
        k = len(self.terminals)
        self.terminals.append(Terminal(net, tuple(layers), name, shape))
        self._parent.append(k)
        if core is None:
            core = shape.buffer(-0.06)
        if core.is_empty:
            core = shape.centroid.buffer(self.grid)
        for layer in layers:
            window, mask = self._within(core, 0.0)
            cells = self.piece[layer][window]
            cells[mask & (cells == -1)] = k
            if near:
                window, mask = self._within(shape, NECK_MM)
                self.near[layer][window] |= mask
        for j, o in enumerate(self.terminals[:k]):
            if o.net == net and set(o.layers) & set(layers) and o.shape.intersects(shape):
                self._parent[self.find(j)] = self.find(k)

    def find(self, a):
        """The representative of the terminals already joined to terminal a."""
        while self._parent[a] != a:
            a = self._parent[a]
        return a

    def point(self, y, x):
        return round(float(self.x0 + x * self.grid), 4), round(float(self.y0 + y * self.grid), 4)

    def run(self, tasks, widths, only, back_cost, rounds, log=print, history=0.15, full_rounds=2, first=(), before=None, changed=()):
        """tasks: [(net, [terminal..], to the plane)]; only: {net: layer}; first: nets that get the direct way, others go round;
        before: Result.paths of an earlier run, kept where still possible except for
        the `changed` nets."""
        run = _Run(self, tasks, widths, only, back_cost, history, full_rounds, first)
        return run.solve(rounds, log) if before is None else run.go_on(before, set(changed), rounds, log)


class _Run:
    def __init__(self, router, tasks, widths, only, back_cost, history, full_rounds, first=()):
        self.kept, self.moved = {}, []
        self.r, self.tasks, self.width, self.only, self.back_cost, self.first = router, tasks, widths, only, back_cost, set(first)
        self.history, self.full_rounds = history, full_rounds
        s = router.shape
        self.n_track = {w: np.zeros((2, *s), np.int32) for w in router.widths}     # nets whose copper is too near, per width
        self.n_via = np.zeros(s, np.int32)
        self.h_track, self.h_via = router.price.copy(), np.zeros(s, np.float32)
        self.mark, self.tag = np.zeros(s, np.int32), 0
        self.nowhere = np.zeros((2, *s), bool)
        sizes = [*router.widths, router.via]
        self.discs = {(a, b): _disc(a / 2 + b / 2 + router.clear, router.grid) for a in sizes for b in sizes}
        self.cells = self._cells()
        self.paths, self.failed, self.lost = {}, [], []

    def _cells(self):
        out = {}
        for layer in (0, 1):
            ys, xs = np.nonzero(self.r.piece[layer] >= 0)
            ks = self.r.piece[layer][ys, xs]
            order = np.argsort(ks, kind="stable")
            ys, xs, ks = ys[order], xs[order], ks[order]
            numbers, start = np.unique(ks, return_index=True)
            for k, a, b in zip(numbers, start, [*start[1:], len(ks)]):
                out.setdefault(int(k), []).append(np.stack([np.full(b - a, layer), ys[a:b], xs[a:b]], 1))
        return {k: np.concatenate(v).astype(np.int32) for k, v in out.items()}

    # -- occupancy ------------------------------------------------------------------------------------------------

    def _split(self, net, paths):
        """(track cells, their widths, via cells)"""
        a = np.array([c for p in paths for c in p], np.int32).reshape(-1, 3)
        track = a[a[:, 0] < 2]
        return track, self._widths(net, track), a[a[:, 0] == 2]

    def _widths(self, net, cells):
        w = self.width.get(net, self.r.widths[0])
        owner = self.r.own[w][cells[:, 0], cells[:, 1], cells[:, 2]]
        return np.where((owner == FREE) | (owner == self.r.number(net)), w, self.r.neck)

    def _put(self, net, paths, sign):
        track, widths, via = self._split(net, paths)
        size = self.r.via
        for layer in (0, 1):
            for other in self.r.widths:
                self.tag += 1
                for w in np.unique(widths):
                    m = (widths == w) & (track[:, 0] == layer)
                    _stamp(self.n_track[other][layer], self.discs[float(w), other], track[m, 1], track[m, 2], sign, self.mark, self.tag)
                _stamp(self.n_track[other][layer], self.discs[size, other], via[:, 1], via[:, 2], sign, self.mark, self.tag)
        self.tag += 1
        for w in np.unique(widths):
            m = widths == w
            _stamp(self.n_via, self.discs[float(w), size], track[m, 1], track[m, 2], sign, self.mark, self.tag)
        _stamp(self.n_via, self.discs[size, size], via[:, 1], via[:, 2], sign, self.mark, self.tag)

    def _conflicts(self, net, paths, own=1):
        """(number of cells too near another net, one such cell); own: 1 if the paths themselves are counted."""
        track, widths, via = self._split(net, paths)
        n, at = 0, None
        for w in np.unique(widths):
            m = track[widths == w]
            hit = m[self.n_track[float(w)][m[:, 0], m[:, 1], m[:, 2]] > own]
            n += len(hit)
            at = hit[0] if at is None and len(hit) else at
        hit = via[self.n_via[via[:, 1], via[:, 2]] > own]
        return n + len(hit), hit[0] if at is None and len(hit) else at

    # -- one connection -------------------------------------------------------------------------------------------

    def _path(self, net, source, target, target_box, to_plane, pressure):
        r, w = self.r, self.width.get(net, self.r.widths[0])
        yielding, dear = FIRST_WAY if net in self.first else (1.0, 1.0)
        if pressure < SETTLED:
            pressure *= yielding
        lo, hi = source[:, 1:].min(0), source[:, 1:].max(0)
        if not to_plane:
            lo, hi = np.minimum(lo, target_box[:2]), np.maximum(hi, target_box[2:])
        for margin in (3.0, 12.0, 1e3):                 # mm around source and target
            m = int(margin / r.grid)
            window = max(0, lo[0] - m), max(0, lo[1] - m), min(r.shape[0], hi[0] + m + 1), min(r.shape[1], hi[1] + m + 1)
            p = _search(r.number(net), r.own[w], r.own[r.neck], r.near, r.own_via, self.n_track[w], self.n_track[r.neck], self.n_via,
                        self.h_track, self.h_via, source, target, tuple(map(int, window)), tuple(map(int, target_box)), pressure,
                        self.back_cost * dear, r.via_cost * dear * (PLANE_VIA if to_plane else 1), to_plane, self.only.get(net, -1))
            if p[0][0] >= 0:
                return p
        return None

    def _connect(self, task, pressure, partial=False):
        """Paths joining a task's terminals, or None. With `partial`, branches that would conflict go to self.lost."""
        net, ks, to_plane = task
        if to_plane:
            p = self._path(net, self.cells[ks[0]], self.nowhere, (0, 0, 0, 0), True, pressure) if ks[0] in self.cells else None
            return [p] if p else None
        find = self.r.find
        groups = {}
        for k in ks:
            groups.setdefault(find(k), []).append(k)
        kept = self.kept.get(net, [])
        if kept:
            groups = self._joined(groups, kept)
        first, *rest = sorted(groups.values(), key=lambda g: -sum(len(self.cells.get(k, ())) for k in g))
        tree, out = [self.cells[k] for k in first if k in self.cells], list(kept)
        tree += [t for p, g in self._owners(kept, groups) if g is first for t in [np.array([c for c in p if c[0] < 2], np.int32)]]
        while rest:
            goals = [self.cells[k] for g in rest for k in g if k in self.cells]
            old = [(np.array([c for c in p if c[0] < 2], np.int32), g) for p, g in self._owners(kept, groups) if any(g is o for o in rest)]
            goals += [t for t, _ in old]
            if not goals or not tree:
                return None
            goals = np.concatenate(goals)
            target = self.nowhere.copy()
            target[goals[:, 0], goals[:, 1], goals[:, 2]] = True
            p = self._path(net, np.concatenate(tree), target, (*goals[:, 1:].min(0), *goals[:, 1:].max(0)), False, pressure)
            if p is None and not partial:
                return None
            if p is None:
                self.lost.append(rest.pop(0))
                continue
            reached = int(self.r.piece[p[0]])
            at = next((i for i, g in enumerate(rest) if reached >= 0 and any(find(k) == find(reached) for k in g)), None)
            if at is None:                              # it ended on a kept branch
                group = next(g for t, g in old if (t == np.array(p[0])).all(1).any())
                at = next(i for i, g in enumerate(rest) if g is group)
            group = rest.pop(at)
            if partial and self._conflicts(net, [p], 0)[0]:
                self.lost.append(group)
                continue
            out.append(p)
            tree += [self.cells[k] for k in group if k in self.cells] + [t for t, g in old if g is group]
            tree.append(np.array([c for c in p if c[0] < 2], np.int32))
        return out

    def _on(self, net, path):
        """Groups of the net's terminals that a path touches."""
        ks = {int(self.r.piece[c]) for c in path if c[0] < 2} - {-1}
        return {self.r.find(k) for k in ks if self.r.terminals[k].net == net}

    def _joined(self, groups, kept):
        """The groups of terminals after the kept branches have joined some of them."""
        net = self.r.terminals[next(iter(groups.values()))[0]].net
        part, sets = {g: g for g in groups}, [({c for c in p if c[0] < 2}, self._on(net, p) & set(groups)) for p in kept]

        def top(a):
            while part[a] != a:
                a = part[a]
            return a
        for i, (cells, on) in enumerate(sets):
            for cells2, on2 in sets[:i]:
                if cells & cells2:
                    on |= on2
                    on2 |= on
            on = [top(g) for g in on]
            for g in on[1:]:
                part[top(g)] = top(on[0])
        # once more, now that every branch knows what it hangs on
        for _, on in sets:
            on = [top(g) for g in on]
            for g in on[1:]:
                part[top(g)] = top(on[0])
        out = {}
        for g, ks in groups.items():
            out.setdefault(top(g), []).extend(ks)
        return out

    def _owners(self, kept, groups):
        """[(kept branch, the group of terminals it belongs to)]"""
        of = {self.r.find(k): g for g in groups.values() for k in g}
        out, left = [], []
        for p in kept:
            on = next((of[f] for f in self._on(self.r.terminals[next(iter(groups.values()))[0]].net, p) if f in of), None)
            (out if on is not None else left).append((p, on))
        while left:                                     # a branch between two others
            for i, (p, _) in enumerate(left):
                on = next((g for q, g in out if set(p) & set(q)), None)
                if on is not None:
                    out.append((left.pop(i)[0], on))
                    break
            else:
                break
        return out

    def _sound(self, net, paths, legal):
        """The branches that may stay: legal, and with both ends still on copper of the net."""
        paths = [p for p in paths if legal(p)]
        while True:
            sets = [set(p) for p in paths]
            def held(i, c):
                k = int(self.r.piece[c])
                return k >= 0 and self.r.terminals[k].net == net or any(c in s for j, s in enumerate(sets) if j != i)
            good = [p for i, p in enumerate(paths) if held(i, p[0]) and held(i, p[-1])]
            if len(good) == len(paths):
                return good
            paths = good

    def _fits(self, net, path):
        """True if fixed copper lets the path be."""
        r, number = self.r, self.r.number(net)
        a = np.array(path, np.int32)
        t, v = a[a[:, 0] < 2], a[a[:, 0] == 2]
        o = r.own[self.width.get(net, r.widths[0])][t[:, 0], t[:, 1], t[:, 2]]
        n = r.own[r.neck][t[:, 0], t[:, 1], t[:, 2]]
        ok = (o == FREE) | (o == number) | (((n == FREE) | (n == number)) & r.near[t[:, 0], t[:, 1], t[:, 2]])
        o = r.own_via[v[:, 1], v[:, 2]]
        return bool(ok.all() and ((o == FREE) | (o == number)).all())

    # -- going on from a finished plan ----------------------------------------------------------------------------

    def go_on(self, before, changed, rounds, log):
        """Keep the earlier paths; connect what is open now round them, and only where that fails let the negotiation move others."""
        t0, tasks, paths = time.time(), self.tasks, self.paths
        signal, plane = {n: p for n, to_plane, p in before if not to_plane}, [(n, p) for n, to_plane, p in before if to_plane]
        open_, asked = [], set()
        for i, (net, ks, to_plane) in enumerate(tasks):
            if to_plane:
                old = next((p for n, p in plane if n == net and p and int(self.r.piece[tuple(p[0][-1])]) == ks[0]), [])
                old = [p for p in old if self._fits(net, p)] if net not in changed else []
            else:
                old = [] if net in changed else self._sound(net, signal.get(net, []), lambda p: self._fits(net, p))
                self.kept[net] = old
            whole = bool(old) if to_plane else len(self._joined(self._groups(ks), old)) == 1 if old else False
            if old:
                paths[i] = old
                self._put(net, old, 1)
            if not whole:
                open_.append(i)
                asked.add(i)
        n_old, touched, dead = len(tasks) - len(open_), set(open_), set()
        started = {i: list(p) for i, p in paths.items()}
        for i in sorted(open_, key=lambda i: (tasks[i][0] not in changed, i)):
            net = tasks[i][0]
            if i in paths:
                self._put(net, paths.pop(i), -1)
            found = self._connect(tasks[i], ASIDE if net in changed else SETTLED)
            if found is None:
                dead.add(i)
                continue
            paths[i] = found
            self._put(net, found, 1)
        pressure, growth, most = PRESSURE
        pressure, best, since, bad, n = 2 * ASIDE, None, 0, [], 0
        for n in range(rounds):
            bad = [i for i in paths if self._conflicts(tasks[i][0], paths[i])[0]]
            if best is None or len(bad) < best[0]:
                best, since = (len(bad), dict(paths)), n
            if not bad or n - since >= PATIENCE:
                break
            self.h_track += self.history * np.maximum(self.n_track[self.r.widths[0]] - 1, 0)
            self.h_via += self.history * np.maximum(self.n_via - 1, 0)
            for i in sorted(bad, key=lambda i: i not in touched):
                net = tasks[i][0]
                if not self._conflicts(net, paths[i])[0]:
                    continue
                self._put(net, paths[i], -1)
                if not tasks[i][2]:                     # its branches out of the way stay
                    self.kept[net] = [] if net in changed else self._sound(net, [p for p in self.kept.get(net, []) if p in paths[i]], lambda p: not self._conflicts(net, [p], 0)[0])
                found = self._connect(tasks[i], pressure) or paths[i]
                paths[i] = found
                touched.add(i)
                self._put(net, found, 1)
            pressure = min(pressure * growth, most)
        for i in dead:
            self._name_walled(tasks[i])
        fixed = self._keep_what_fits(best[1], bad) if bad else set()
        self.h_track[:] = self.r.price
        self.h_via[:] = 0
        same = {i for i in paths if i in started and sorted(map(list, started[i])) == sorted(map(list, paths[i]))}
        self._shorten(fixed | (set(paths) - touched) | same)
        self.moved = sorted({tasks[i][0] for i in touched - asked - same})
        tracks, vias = self._copper()
        log(f"router: LOCAL, {n_old} of {len(tasks)} connections kept as they were, {len(asked)} to do, {len(touched - asked - same)} others moved"
            f"{' (' + ' '.join(self.moved) + ')' if self.moved else ''}, {len(self.failed)} failed, {time.time() - t0:.1f} s")
        return self._result(tracks, vias)

    def _groups(self, ks):
        out = {}
        for k in ks:
            out.setdefault(self.r.find(k), []).append(k)
        return out

    def _result(self, tracks, vias):
        return Result(tracks, vias, self.failed, [(self.tasks[i][0], self.tasks[i][2], [[tuple(map(int, c)) for c in p] for p in ps]) for i, ps in self.paths.items()], self.moved)

    # -- all of them ----------------------------------------------------------------------------------------------

    def solve(self, rounds, log):
        t0, tasks, paths = time.time(), self.tasks, self.paths
        pressure, growth, most = PRESSURE
        dead, bad, best, since = set(), [], None, 0
        for n in range(rounds):
            for i, task in enumerate(tasks):
                if i in dead or not (i not in paths or n < self.full_rounds or self._conflicts(task[0], paths[i])[0] or (n > 12 and n % 8 == 1)):
                    continue
                if i in paths:
                    self._put(task[0], paths.pop(i), -1)
                found = self._connect(task, pressure)
                if found is None:
                    dead.add(i)
                    continue
                paths[i] = found
                self._put(task[0], found, 1)
            bad = [i for i in paths if self._conflicts(tasks[i][0], paths[i])[0]]
            if best is None or len(bad) < best[0]:
                best, since = (len(bad), dict(paths)), n
            if not bad or n - since >= PATIENCE:
                break
            self.h_track += self.history * np.maximum(self.n_track[self.r.widths[0]] - 1, 0)
            self.h_via += self.history * np.maximum(self.n_via - 1, 0)
            pressure = min(pressure * growth, most)
        for i in dead:
            self._name_walled(tasks[i])
        fixed = self._keep_what_fits(best[1], bad) if bad else set()
        self.h_track[:] = self.r.price
        self.h_via[:] = 0
        self._shorten(fixed)
        tracks, vias = self._copper()
        log(f"router: {len(tasks)} connections, {len(self.failed)} failed, {n + 1 if tasks else 0} rounds, {time.time() - t0:.0f} s")
        return self._result(tracks, vias)

    def _name_walled(self, task):
        """Which terminals of a dead task cannot be left at all."""
        r, (net, ks, _) = self.r, task
        w, rows, columns = self.width.get(net, r.widths[0]), np.arange(r.shape[0])[:, None], np.arange(r.shape[1])[None]
        whole = (0, 0, *r.shape)
        stuck = []
        for k in ks:
            cells = self.cells.get(k)
            if cells is not None:
                y, x = cells[:, 1:].mean(0).astype(int)
                away = np.maximum(abs(rows - y), abs(columns - x)) > max(np.ptp(cells[:, 1]), np.ptp(cells[:, 2])) + 1.5 / r.grid
                p = _search(r.number(net), r.own[w], r.own[r.neck], r.near, r.own_via, self.n_track[w], self.n_track[r.neck], self.n_via,
                            self.h_track, self.h_via, cells, np.stack([away, away]), whole, whole, 0.0, self.back_cost, r.via_cost, False,
                            self.only.get(net, -1))
                if p[0][0] >= 0:
                    continue
            stuck.append(k)
        for k in stuck[:3] or ks[:1]:
            c = r.terminals[k].shape.centroid
            self.failed.append(Failure(net, [r.terminals[k].name], (round(c.x, 2), round(c.y, 2)), True))

    def _keep_what_fits(self, best, bad):
        """After a failed negotiation: the largest part of its best round without conflicts, branch by branch; the rest is named."""
        for i, paths in self.paths.items():
            self._put(self.tasks[i][0], paths, -1)
        self.paths.clear()
        fixed = set()
        for i in sorted(best, key=lambda i: (i in bad, sum(map(len, best[i])))):
            net, ks, _ = task = self.tasks[i]
            n, at = self._conflicts(net, best[i], 0)
            paths = best[i]
            if n:
                self.lost = []
                self.kept.pop(net, None)
                paths = self._connect(task, SETTLED, partial=True)
                if paths and self._conflicts(net, paths, 0)[0]:
                    paths, self.lost = None, [ks]
                if not paths and not self.lost:
                    self.lost = [ks]
                self.failed += [Failure(net, [self.r.terminals[k].name for k in g], self.r.point(at[1], at[2]), False) for g in self.lost]
                fixed.add(i)
            if paths:
                self.paths[i] = paths
                self._put(net, paths, 1)
        return fixed

    def _shorten(self, fixed):
        """Reroute each connection with all others in place."""
        for longest_first in (True, False):
            for i in sorted(set(self.paths) - fixed, key=lambda i: (self.tasks[i][0] in self.first, sum(map(len, self.paths[i]))), reverse=longest_first):
                net, old = self.tasks[i][0], self.paths[i]
                self._put(net, old, -1)
                new = self._connect(self.tasks[i], SETTLED)
                if new is None or self._conflicts(net, new, 0)[0]:
                    new = old
                new = self._straight(net, new)
                self._put(net, new, 1)
                self.paths[i] = new

    def _straight(self, net, paths):
        """The paths of one connection, itself not in the maps, without needless bends."""
        r, w, number = self.r, self.width.get(net, self.r.widths[0]), self.r.number(net)

        def allowed(width):
            return (r.own[width] == FREE) | (r.own[width] == number)
        wide = allowed(w) & (self.n_track[w] == 0)
        # drawn narrow only where fixed copper leaves no room for the full width: see _widths
        neck = ~allowed(w) & allowed(r.neck) & (self.n_track[r.neck] == 0) & r.near
        ends = {tuple(c[1:]) for p in paths for c in (p[0], p[-1])}
        out, kept = [], self.kept.get(net, [])
        for p in paths:
            if p in kept:
                out.append(p)
                continue
            new, run = [], []
            for c in [*p, None]:
                if c is not None and c[0] < 2:
                    run.append(c)
                    continue
                if run:
                    a = np.array(run, np.int64)
                    pinned = np.array([tuple(t[1:]) in ends for t in run])
                    layer = run[0][0]
                    new += [(layer, int(y), int(x)) for y, x in _straighten(a[:, 1], a[:, 2], wide[layer], neck[layer], pinned)]
                    run = []
                if c is not None:
                    new.append(c)
            out.append(new)
        return out

    def _copper(self):
        tracks, vias = [], []
        for i, paths in self.paths.items():
            net = self.tasks[i][0]
            for p in paths:
                run = []
                for c in [*p, None]:
                    if c is not None and c[0] < 2:
                        run.append(c)
                        continue
                    if len(run) > 1:
                        tracks += self._segments(net, np.array(run, np.int32))
                    run = []
                    if c is not None:
                        vias.append((net, *self.r.point(c[1], c[2])))
        return tracks, vias

    def _segments(self, net, run):
        """Straight pieces of constant width; a step is wide only if both its ends are."""
        w = self._widths(net, run)
        step = np.minimum(w[:-1], w[1:])
        way = np.diff(run[:, 1:], axis=0)
        cuts = [0, *(j for j in range(1, len(step)) if step[j] != step[j - 1] or (way[j] != way[j - 1]).any()), len(step)]
        return [(net, "FB"[run[0][0]], float(step[a]), [self.r.point(*run[a][1:]), self.r.point(*run[b][1:])]) for a, b in zip(cuts, cuts[1:])]
