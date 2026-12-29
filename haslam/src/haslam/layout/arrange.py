# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Finds a placement for an intent: annealing over positions and quarter turns, priced in millimetres of track.

Prices are the router's: a crossing costs two vias and a jump on the back, a wire through a foreign pad a detour round it."""
import math
from collections import Counter

import numpy as np
import shapely
from numba import njit
from scipy.ndimage import distance_transform_edt
from shapely.geometry import Point, box
from shapely.ops import unary_union

VIA_MM = 1.5                    # the router's price of a via
CROSSING = 2 * VIA_MM + 2.0     # .. and of a crossing: two vias, 2 mm on the back at twice the price less the front way
THROUGH_PAD = VIA_MM            # a wire that meets a foreign pad has to go round it
ROOM = 0.9                      # room for one via with clearance between two bodies, where the board has it
ROOM_PRICE = 2.5
ASKED = 10.0                    # a place or distance asked for outweighs the wires of a whole bus
VIA_SPOT = 0.75                 # a via and its clearance in front of a row of pins
RETRY_HOT, RETRY_MM = 2.0, 1.5  # a small change: its first temperature (a via or so) and length of step
CELL = 0.1                      # raster of what is taken by locked parts and the outline
PRECIOUS, SERVES, NEAR, COHESION, FLOW = 3.0, 3.0, 1.5, 0.3, 0.5


@njit(cache=True)
def _tree(px, py, pins, a, b, seg, at):
    """Shortest tree of one net's pins; writes its segments from `at` on, returns the length."""
    n = b - a
    if n < 2:
        return 0.0
    near = np.full(n, 1e18)
    par = np.zeros(n, np.int64)
    done = np.zeros(n, np.bool_)
    k = 0
    done[0] = True
    total = 0.0
    for m in range(n - 1):
        best = 1e18
        nxt = -1
        for j in range(n):
            if done[j]:
                continue
            d = (px[pins[a + j]] - px[pins[a + k]]) ** 2 + (py[pins[a + j]] - py[pins[a + k]]) ** 2
            if d < near[j]:
                near[j] = d
                par[j] = k
            if near[j] < best:
                best = near[j]
                nxt = j
        done[nxt] = True
        s = seg[at + m]
        s[0] = px[pins[a + par[nxt]]]
        s[1] = py[pins[a + par[nxt]]]
        s[2] = px[pins[a + nxt]]
        s[3] = py[pins[a + nxt]]
        total += math.sqrt(best)
        k = nxt
    return total


@njit(cache=True)
def _cross(s, t):
    if max(s[0], s[2]) < min(t[0], t[2]) or max(t[0], t[2]) < min(s[0], s[2]) or max(s[1], s[3]) < min(t[1], t[3]) or max(t[1], t[3]) < min(s[1], s[3]):
        return False
    a = (s[2] - s[0]) * (t[1] - s[1]) - (s[3] - s[1]) * (t[0] - s[0])
    b = (s[2] - s[0]) * (t[3] - s[1]) - (s[3] - s[1]) * (t[2] - s[0])
    if a * b >= 0:
        return False
    c = (t[2] - t[0]) * (s[1] - t[1]) - (t[3] - t[1]) * (s[0] - t[0])
    d = (t[2] - t[0]) * (s[3] - t[1]) - (t[3] - t[1]) * (s[2] - t[0])
    return c * d < 0


@njit(cache=True)
def _through(s, x, y, hw, hh):
    """Does the segment cross this box?"""
    t0, t1 = 0.0, 1.0
    for p, q, c, h in ((s[0], s[2], x, hw), (s[1], s[3], y, hh)):
        d = q - p
        if abs(d) < 1e-9:
            if abs(p - c) >= h:
                return False
            continue
        a, b = (c - h - p) / d, (c + h - p) / d
        if a > b:
            a, b = b, a
        t0, t1 = max(t0, a), min(t1, b)
        if t0 >= t1:
            return False
    return True


@njit(cache=True)
def _taken(sat, ox, oy, x0, y0, x1, y1):
    """Area of a box that lies on taken ground; outside the raster all is taken."""
    H, W = sat.shape
    a, b, c, d = int(round((x0 - ox) / CELL)), int(round((y0 - oy) / CELL)), int(round((x1 - ox) / CELL)), int(round((y1 - oy) / CELL))
    A, B, C, D = max(0, min(W - 1, a)), max(0, min(H - 1, b)), max(0, min(W - 1, c)), max(0, min(H - 1, d))
    inside = (C - A) * (D - B)
    return (sat[D, C] - sat[B, C] - sat[D, A] + sat[B, A] + (c - a) * (d - b) - inside) * CELL * CELL


@njit(cache=True)
def _gap(a, b):
    """Distance between two boxes, negative when they overlap."""
    dx = max(a[0] - b[2], b[0] - a[2])
    dy = max(a[1] - b[3], b[1] - a[3])
    if dx > 0 and dy > 0:
        return math.hypot(dx, dy)
    return max(dx, dy)


@njit(cache=True)
def _pose(i, X, R, off, first, box0, px, py, hw, hh, B):
    x, y, r = X[i, 0], X[i, 1], R[i]
    for k in range(4):
        B[i, k] = box0[i, r, k] + (x if k % 2 == 0 else y)
    for p in range(first[i], first[i + 1]):
        px[p] = x + off[p, r, 0]
        py[p] = y + off[p, r, 1]
        hw[p] = off[p, r, 2]
        hh[p] = off[p, r, 3]


@njit(cache=True)
def _point(i, p, X, B, px, py):
    if i < 0:
        return X[-i - 1, 0], X[-i - 1, 1]           # unused
    if p >= 0:
        return px[p], py[p]
    return (B[i, 0] + B[i, 2]) / 2, (B[i, 1] + B[i, 3]) / 2


@njit(cache=True)
def _cost(chg, X, R, B, px, py, hw, hh, padpart, padnet, padside, side, nets, start, wnet, segat, segn, seg, netlen, touched,
          sats, ox, oy, edge, springs, apart, flow, halo, locked, both, mouth, pnet, hard, want_edge, only):
    """Everything that involves a changed part (chg); with `only` False the trees of the touched nets are taken as they are."""
    n = len(X)
    c = 0.0
    for i in range(n):
        if not chg[i]:
            continue
        b = B[i]
        c += hard * _taken(sats[side[i]], ox, oy, b[0], b[1], b[2], b[3])
        for j in range(n):
            if j == i or side[j] != side[i] or (chg[j] and j < i):
                continue
            q = B[j]
            u, v = min(b[2], q[2]) - max(b[0], q[0]), min(b[3], q[3]) - max(b[1], q[1])
            if locked[i] and locked[j]:
                continue
            if u > 0 and v > 0 and not locked[i] and not locked[j]:     # of locked parts the raster knows the exact shape
                c += hard * (u * v + 0.2 * min(u, v))
            hb, hq = halo[i, R[i]], halo[j, R[j]]
            u = min(b[2] + hb[2], q[2] + hq[2]) - max(b[0] - hb[0], q[0] - hq[0])
            v = min(b[3] + hb[3], q[3] + hq[3]) - max(b[1] - hb[1], q[1] - hq[1])
            if u > 0 and v > 0:                         # missing depth of room, over the width where it is missing
                c += ROOM_PRICE * min(u, v) * min(1.0, max(u, v))
        if want_edge[i, 0]:
            cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
            a, d = int((cx - ox) / CELL), int((cy - oy) / CELL)
            H, W = edge.shape
            if 0 <= a < W and 0 <= d < H:
                c += 1.5 * max(0.0, edge[d, a] - min(b[2] - b[0], b[3] - b[1]) / 2 - 0.3)
            c -= 1.0 * (want_edge[i, 1] * cx + want_edge[i, 2] * cy)
    for k in range(len(springs)):
        i, p, j, q = int(springs[k, 0]), int(springs[k, 1]), int(springs[k, 2]), int(springs[k, 3])
        if not (chg[i] or (j >= 0 and chg[j])):
            continue
        x, y = _point(i, p, X, B, px, py)
        if j >= 0:
            u, v = _point(j, q, X, B, px, py)
        else:
            u, v = springs[k, 6], springs[k, 7]
        c += springs[k, 4] * max(0.0, math.hypot(x - u, y - v) - springs[k, 5])
    for k in range(len(apart)):
        i, j = int(apart[k, 0]), int(apart[k, 1])
        if chg[i] or chg[j]:
            c += ASKED * max(0.0, apart[k, 2] - _gap(B[i], B[j]))
    for k in range(len(flow)):
        f = flow[k]
        if chg[f[0]] or chg[f[2]] or chg[f[4]]:
            x0, y0 = _point(f[0], f[1], X, B, px, py)
            x1, y1 = _point(f[2], f[3], X, B, px, py)
            x2, y2 = _point(f[4], f[5], X, B, px, py)
            c += FLOW * (math.hypot(x1 - x0, y1 - y0) + math.hypot(x2 - x1, y2 - y1) - math.hypot(x2 - x0, y2 - y0))
    for k in range(len(mouth)):                         # a foreign body in front of a pin leaves it no way out
        i, r = int(mouth[k, 0, 0]), R[int(mouth[k, 0, 0])]
        f = mouth[k, r]
        for j in range(n):
            if j == i or not (chg[i] or chg[j]) or side[j] != side[i] or pnet[j, int(f[1])]:
                continue
            u = min(B[j, 2], X[i, 0] + f[4]) - max(B[j, 0], X[i, 0] + f[2])
            v = min(B[j, 3], X[i, 1] + f[5]) - max(B[j, 1], X[i, 1] + f[3])
            if u > 0 and v > 0:
                c += 2 * VIA_MM * f[6] * min(1.0, 2 * u * v / ((f[4] - f[2]) * (f[5] - f[3])))
    m = len(start) - 1
    for a in range(m):
        if not touched[a]:
            continue
        c += wnet[a] * netlen[a]
        for s in range(segat[a], segat[a] + segn[a]):
            t = seg[s]
            for d in range(m):
                if d == a or (touched[d] and d < a):
                    continue
                for e in range(segat[d], segat[d] + segn[d]):
                    if _cross(t, seg[e]):
                        c += CROSSING * max(wnet[a], wnet[d])
            for p in range(len(px)):
                if padnet[p] != a and (padside[p] != 1 or both[a]) and _through(t, px[p], py[p], hw[p], hh[p]):
                    c += THROUGH_PAD * wnet[a]
    for a in range(m):
        if touched[a]:
            continue
        for s in range(segat[a], segat[a] + segn[a]):
            t = seg[s]
            for i in range(n):
                if chg[i] and (t[0] < B[i, 2] or t[2] < B[i, 2]) and (t[0] > B[i, 0] or t[2] > B[i, 0]):
                    for p in range(padpart[1][i], padpart[1][i + 1]):
                        if padnet[p] != a and (padside[p] != 1 or both[a]) and _through(t, px[p], py[p], hw[p], hh[p]):
                            c += THROUGH_PAD * wnet[a]
    return c


@njit(cache=True)
def _trees(touched, px, py, nets, start, segat, seg, netlen):
    for a in range(len(start) - 1):
        if touched[a]:
            netlen[a] = _tree(px, py, nets, start[a], start[a + 1], seg, segat[a])


@njit(cache=True)
def anneal(seed, steps, movable, X, R, box0, off, first, padpart, padnet, padside, side, nets, start, wnet, segat, segn, sats, ox, oy, edge,
           springs, apart, flow, halo, locked, both, mouth, pnet, want_edge, sib, block, partner, t_hot, t_cold, spin, bounds, wide):
    np.random.seed(seed)
    n, P, m = len(X), len(off), len(start) - 1
    B = np.zeros((n, 4))
    px, py, hw, hh = np.zeros(P), np.zeros(P), np.zeros(P), np.zeros(P)
    for i in range(n):
        _pose(i, X, R, off, first, box0, px, py, hw, hh, B)
    seg = np.zeros((max(1, segat[-1]), 4))
    netlen = np.zeros(m)
    touched = np.ones(m, np.bool_)
    _trees(touched, px, py, nets, start, segat, seg, netlen)
    chg = np.zeros(n, np.bool_)
    best, bestX, bestR, bestc, hard, now = 0, X.copy(), R.copy(), 1e18, 0.0, 0.0
    everything = np.ones(n, np.bool_)
    for it in range(steps):
        f = it / steps
        if it % 2000 == 0:
            T = t_hot * (t_cold / t_hot) ** f
            hard = 3.0 * (100.0 / 3.0) ** min(1.0, f / 0.8)
            reach = max(0.1, wide * (0.2 / wide) ** f)
            # the price of overlaps has changed: start the account anew
            touched[:] = True
            now = _cost(everything, X, R, B, px, py, hw, hh, padpart, padnet, padside, side, nets, start, wnet, segat, segn, seg, netlen, touched,
                        sats, ox, oy, edge, springs, apart, flow, halo, locked, both, mouth, pnet, hard, want_edge, True)
            if f > 0.8 and now < bestc:
                bestc, bestX, bestR = now, X.copy(), R.copy()
        chg[:] = False
        i = movable[np.random.randint(len(movable))]
        u = np.random.random()
        dx = dy = 0.0
        turn = 0
        j = -1
        whole = False
        if u < 0.5:
            dx, dy = np.random.normal() * reach, np.random.normal() * reach
        elif u < 0.65:
            turn = np.random.randint(1, 4)
            if not spin[i]:
                continue
        elif u < 0.75:
            j = movable[np.random.randint(len(movable))]
            if j == i or side[i] != side[j]:
                continue
        elif u < 0.9:                       # to a part it is wired to
            a = partner[i, np.random.randint(partner.shape[1])]
            if a < 0 or np.random.random() < 0.1:       # anywhere
                a = i
                dx = bounds[0] + np.random.random() * (bounds[2] - bounds[0]) - X[i, 0]
                dy = bounds[1] + np.random.random() * (bounds[3] - bounds[1]) - X[i, 1]
            w = B[a, 2] - B[a, 0] + B[i, 2] - B[i, 0]
            h = B[a, 3] - B[a, 1] + B[i, 3] - B[i, 1]
            if np.random.random() < 0.5:
                tx, ty = (w / 2 + 0.1) * (1 if np.random.random() < 0.5 else -1), (np.random.random() - 0.5) * h
            else:
                tx, ty = (np.random.random() - 0.5) * w, (h / 2 + 0.1) * (1 if np.random.random() < 0.5 else -1)
            if a != i:
                dx = (B[a, 0] + B[a, 2]) / 2 + tx - (B[i, 0] + B[i, 2]) / 2
                dy = (B[a, 1] + B[a, 3]) / 2 + ty - (B[i, 1] + B[i, 3]) / 2
            if np.random.random() < 0.5 and spin[i]:
                turn = np.random.randint(1, 4)
        else:                               # a whole block shifts or turns
            whole = True
            if block[i] < 0:
                continue
            if np.random.random() < 0.3:
                turn = np.random.randint(1, 4)
            else:
                dx, dy = np.random.normal() * reach, np.random.normal() * reach
        oldX, oldR = X.copy(), R.copy()
        if whole:
            free = True
            cx, cy = X[i, 0], X[i, 1]
            for k in movable:
                if block[k] == block[i]:
                    if sib[k, 0] >= 0:
                        free = False
                    chg[k] = True
                    if turn:
                        if not spin[k]:
                            free = False
                        a, b = X[k, 0] - cx, X[k, 1] - cy
                        for _ in range(turn):
                            a, b = b, -a
                        X[k, 0], X[k, 1] = cx + a, cy + b
                        R[k] = (R[k] + turn) % 4
                    else:
                        X[k, 0] += dx
                        X[k, 1] += dy
            if not free:
                X[:], R[:] = oldX, oldR
                chg[:] = False
                continue
        elif j >= 0:
            a, b = (B[i, 0] + B[i, 2]) / 2, (B[i, 1] + B[i, 3]) / 2
            c, d = (B[j, 0] + B[j, 2]) / 2, (B[j, 1] + B[j, 3]) / 2
            for k, dx, dy in ((i, c - a, d - b), (j, a - c, b - d)):
                for q in range(sib.shape[1] + 1):
                    s = k if q == 0 else sib[k, q - 1]
                    if s < 0:
                        break
                    X[s, 0] = oldX[s, 0] + dx
                    X[s, 1] = oldX[s, 1] + dy
                    chg[s] = True
        else:
            for q in range(sib.shape[1] + 1):
                s = i if q == 0 else sib[i, q - 1]
                if s < 0:
                    break
                if turn:                    # about the middle of its body
                    r = (R[s] + turn) % 4
                    X[s, 0] += (box0[s, R[s], 0] + box0[s, R[s], 2] - box0[s, r, 0] - box0[s, r, 2]) / 2
                    X[s, 1] += (box0[s, R[s], 1] + box0[s, R[s], 3] - box0[s, r, 1] - box0[s, r, 3]) / 2
                    R[s] = r
                X[s, 0] += dx
                X[s, 1] += dy
                chg[s] = True
        touched[:] = False
        for k in range(n):
            if chg[k]:
                for p in range(first[k], first[k + 1]):
                    if padnet[p] >= 0:
                        touched[padnet[p]] = True
        newX, newR = X.copy(), R.copy()
        X[:], R[:] = oldX, oldR
        before = _cost(chg, X, R, B, px, py, hw, hh, padpart, padnet, padside, side, nets, start, wnet, segat, segn, seg, netlen, touched,
                       sats, ox, oy, edge, springs, apart, flow, halo, locked, both, mouth, pnet, hard, want_edge, True)
        oldseg, oldlen = seg.copy(), netlen.copy()
        X[:], R[:] = newX, newR
        for k in range(n):
            if chg[k]:
                _pose(k, X, R, off, first, box0, px, py, hw, hh, B)
        _trees(touched, px, py, nets, start, segat, seg, netlen)
        after = _cost(chg, X, R, B, px, py, hw, hh, padpart, padnet, padside, side, nets, start, wnet, segat, segn, seg, netlen, touched,
                      sats, ox, oy, edge, springs, apart, flow, halo, locked, both, mouth, pnet, hard, want_edge, True)
        if after <= before or np.random.random() < math.exp((before - after) / T):
            now += after - before
            if f > 0.8 and now < bestc - 1e-6:
                bestc, bestX, bestR = now, X.copy(), R.copy()
        else:
            X[:], R[:] = oldX, oldR
            seg[:] = oldseg
            netlen[:] = oldlen
            for k in range(n):
                if chg[k]:
                    _pose(k, X, R, off, first, box0, px, py, hw, hh, B)
    for i in range(n):
        _pose(i, bestX, bestR, off, first, box0, px, py, hw, hh, B)
    touched[:] = True
    _trees(touched, px, py, nets, start, segat, seg, netlen)
    crossings = through = 0
    for a in range(m):
        for s in range(segat[a], segat[a] + segn[a]):
            for d in range(a):
                for e in range(segat[d], segat[d] + segn[d]):
                    crossings += _cross(seg[s], seg[e])
            for p in range(P):
                through += padnet[p] != a and padside[p] != 1 and _through(seg[s], px[p], py[p], hw[p], hh[p])
    return bestc, bestX, bestR, crossings, through, netlen.sum()


class Problem:
    def __init__(self, board, intent, room=ROOM):
        self.board, self.intent = board, intent
        parts = [p for p in board.parts.values() if p.pads]
        self.parts, self.index = parts, {p.ref: i for i, p in enumerate(parts)}
        ix, n = self.index, len(parts)
        for r in intent.back:
            if not board.parts[r].locked:
                board.parts[r].pose = (*board.parts[r].pose[:3], "B")
        for p in parts:
            if not p.locked and p.ref not in intent.back:
                p.pose = (*p.pose[:3], "F")
        self.side = np.array([p.pose[3] == "B" for p in parts], np.int64)
        free = [i for i, p in enumerate(parts) if not p.locked]
        self.movable = np.array(free, np.int64)
        # geometry of every part at the four quarter turns; a locked part keeps its one pose
        self.box0, off, first, self.netname, padside = np.zeros((n, 4, 4)), [], [0], [], []
        nets = {k: i for i, k in enumerate(x for x in board.routable() if x != board.ground)}
        self.nets = nets
        self.pad = {}
        for i, p in enumerate(parts):
            for r in range(4):
                pose = (0, 0, p.pose[2] if p.locked else 90 * r, p.pose[3])
                b = p.body(pose)
                self.box0[i, r] = b.bounds if not b.is_empty else unary_union([p.place(g, pose) for q in p.pads for g in q["shape"].values()]).bounds
            grow = 0.01
            self.box0[i] += np.array([-grow, -grow, grow, grow])
            for q in p.pads:
                if not q["shape"]:
                    continue
                shape, rows = unary_union(list(q["shape"].values())), []
                for r in range(4):
                    x0, y0, x1, y1 = p.place(shape, (0, 0, p.pose[2] if p.locked else 90 * r, p.pose[3])).bounds
                    rows.append(((x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2))
                self.pad.setdefault(f"{p.ref}.{q['num']}", len(off))
                off.append(rows)
                self.netname.append(q["net"])
                padside.append(2 if q["drill"] else int(p.pose[3] == "B"))
            flat = [q for q in p.pads if q["shape"] and not q["drill"]]
            if len(flat) == 2 == len(p.pads):           # no track passes between the pads of a small part
                rows = [((a[0] + c[0]) / 2, (a[1] + c[1]) / 2, max(0.05, abs(a[0] - c[0]) / 2 - (a[2] + c[2]) / 2) if abs(a[0] - c[0]) > 0.1 else a[2],
                         max(0.05, abs(a[1] - c[1]) / 2 - (a[3] + c[3]) / 2) if abs(a[1] - c[1]) > 0.1 else a[3]) for a, c in zip(off[-2], off[-1])]
                off.append(rows)
                self.netname.append(None)
                padside.append(int(p.pose[3] == "B"))
            first.append(len(off))
        self.off, self.first, self.padside = np.array(off), np.array(first, np.int64), np.array(padside, np.int64)
        self.padnet = np.array([nets.get(x, -1) for x in self.netname], np.int64)
        self.padpart = np.array([np.zeros(n + 1), first], np.int64)
        lists = [np.flatnonzero(self.padnet == k) for k in range(len(nets))]
        self.start = np.cumsum([0] + [len(x) for x in lists]).astype(np.int64)
        self.pins = np.concatenate(lists).astype(np.int64)
        self.segn = np.array([max(0, len(x) - 1) for x in lists], np.int64)
        self.segat = np.cumsum([0, *self.segn]).astype(np.int64)
        crystal = {q["net"] for p in parts if p.ref[0] in "XY" and len(p.pads) < 7 for q in p.pads}
        side = self.padside
        self.both = np.array([(side[x] == 1).any() and (side[x] == 0).any() for x in lists])     # such a net has to pass the back's pads too
        self.precious = [k for k in nets if k in intent.precious or k in crystal]
        self.wnet = np.array([PRECIOUS if k in self.precious else 1.0 for k in nets])
        self._raster(free)
        self._wishes(room)

    def _raster(self, free):
        x0, y0, x1, y1 = self.board.area.bounds
        self.ox, self.oy = x0, y0
        W, H = int((x1 - x0) / CELL) + 1, int((y1 - y0) / CELL) + 1
        gx, gy = np.meshgrid(x0 + (np.arange(W) + 0.5) * CELL, y0 + (np.arange(H) + 0.5) * CELL)
        area = self.board.area.buffer(-max(0.05, self.board.edge - 0.2))
        self.edge = distance_transform_edt(shapely.contains_xy(self.board.area, gx, gy)) * CELL
        sats, room = [], []
        for side in "FB":
            taken = [p.body() for p in self.board.parts.values() if p.locked and p.pose[3] == side]
            taken += [p.place(unary_union(list(q["shape"].values()))).buffer(0.25) for p in self.board.parts.values()
                      if p.locked and p.pose[3] != side for q in p.pads if q["drill"] and q["shape"]]
            taken += [k["poly"] for k in self.board.keepouts if k["tracks"] and side in k["layers"] and not k["ref"]]
            bad = ~shapely.contains_xy(area, gx, gy) | shapely.contains_xy(unary_union(taken), gx, gy)
            sats.append(np.pad(np.cumsum(np.cumsum(bad.astype(np.float64), 0), 1), ((1, 0), (1, 0))))
            room.append((~bad).sum() * CELL * CELL)
        self.sats, self.free_area = np.array(sats), room

    def _where(self, name):
        ref, _, n = name.partition(".")
        return self.index[ref], self.pad[name] if n else -1

    def _wishes(self, room):
        it, b, parts, ix = self.intent, self.board, self.parts, self.index
        x0, y0, x1, y1 = b.area.bounds
        w = np.array([self.box0[i, 0, 2] - self.box0[i, 0, 0] for i in range(len(parts))])
        h = np.array([self.box0[i, 0, 3] - self.box0[i, 0, 1] for i in range(len(parts))])
        F = [i for i in self.movable if not self.side[i]]
        self.fill = (w[F] * h[F]).sum() / self.free_area[0]
        g = room                                                    # the room between bodies the board can afford: 85 % full with it
        while g > 0.1 and ((w[F] + g) * (h[F] + g)).sum() > 0.85 * self.free_area[0]:
            g -= 0.02
        self.room = max(g, 0.0)
        self.locked = np.array([p.locked for p in parts])
        mouths = []
        self.halo = np.full((len(parts), 4, 4), self.room / 2)
        rules = Counter(tuple(c.values())[:2] for c in b.nets.values()).most_common(1)[0][0]
        for i, p in enumerate(parts):                               # tracks that leave a chip's side need a way out beside its neighbours
            if len(p.pads) < 5 or any(q["drill"] and q["net"] != b.ground for q in p.pads):
                continue
            for r in range(4):
                box_, count = self.box0[i, r], [0] * 4
                for k in range(self.first[i], self.first[i + 1]):
                    if self.padnet[k] >= 0:
                        x, y, a, c = self.off[k, r]
                        gaps = [x - a - box_[0], y - c - box_[1], box_[2] - x - a, box_[3] - y - c]
                        if min(gaps) < 1.0:
                            s = int(np.argmin(gaps))
                            count[s] += 1
                            if r == 0:
                                mouths.append((k, np.zeros((4, 7))))
                            row = next(m for q, m in mouths if q == k)
                            out = [(box_[0] - VIA_SPOT, y - c, x - a, y + c), (x - a, box_[1] - VIA_SPOT, x + a, y - c),
                                   (x + a, y - c, box_[2] + VIA_SPOT, y + c), (x - a, y + c, x + a, box_[3] + VIA_SPOT)][s]
                            row[r] = (i, self.padnet[k], *out, self.room / ROOM)
                self.halo[i, r] += [(min(2.5, c / 2 * sum(rules) + VIA_SPOT) if c > 1 else 0.0) * self.room / ROOM for c in count]
        self.mouth = np.array([m for _, m in mouths ]).reshape(-1, 4, 7)
        self.pnet = np.zeros((len(parts), len(self.nets)), np.bool_)
        for i in range(len(parts)):
            self.pnet[i, [k for k in self.padnet[self.first[i]:self.first[i + 1]] if k >= 0]] = True
        S = []

        def spring(a, c, weight, slack):
            (i, p), (j, q) = self._where(a), self._where(c)
            if i != j:
                S.append((i, p, j, q, weight, slack, 0, 0))

        def half(name):
            i, p = self._where(name)
            return min(self.off[p, 0, 2:]) if p >= 0 else min(w[i], h[i]) / 2
        self.served = []
        for c, pin in it.caps:
            net = self.netname[self.pad[pin]]
            nums = [q["num"] for q in b.parts[c].pads]
            hot = next(k for k in nums if self.netname[self.pad[f"{c}.{k}"]] == net)
            spring(f"{c}.{hot}", pin, SERVES, half(f"{c}.{hot}") + half(pin) + 0.2)
            self.served.append((f"{c}.{hot}", pin))
            chip = pin.split(".")[0]
            i, p = self._where(pin)
            grounds = [k for k in range(self.first[i], self.first[i + 1]) if self.netname[k] == b.ground]
            cold = [k for k in nums if self.netname[self.pad[f"{c}.{k}"]] == b.ground]
            if grounds and cold:
                k = min(grounds, key=lambda k: np.hypot(*(self.off[k, 0, :2] - self.off[p, 0, :2])))
                S.append((ix[c], self.pad[f"{c}.{cold[0]}"], i, k, SERVES / 3, half(f"{c}.{cold[0]}") + min(self.off[k, 0, 2:]) + 0.2, 0, 0))
        for a, t in it.near:
            if "." not in a and "." in t:
                net = self.netname[self.pad[t]]
                a = next((f"{a}.{q['num']}" for q in b.parts[a].pads if q["net"] == net and q["shape"]), a)
            spring(a, t, NEAR, half(a) + half(t) + 0.3)
        for name, members in it.blocks.items():
            area = sum(w[ix[r]] * h[ix[r]] for r in members if r in ix)
            for r in members[1:]:
                if r in ix and members[0] in ix:
                    spring(r, members[0], COHESION, 0.6 * math.sqrt(area / 0.6))
        middle = np.array([(x0 + x1) / 2, (y0 + y1) / 2])
        for name, (dx, dy) in it.at.items():
            i = ix[it.blocks.get(name, [name])[0]]
            S.append((i, -1, -1, -1, ASKED, min(x1 - x0, y1 - y0) / 6, *(middle + np.array([dx * (x1 - x0), dy * (y1 - y0)]) / 3)))
        for r, x, y in it.label:
            if r in ix:
                S.append((ix[r], -1, -1, -1, ASKED, 1.0, x, y))
        self.springs = np.array(S, float).reshape(-1, 8)
        far = 0.15 * math.hypot(x1 - x0, y1 - y0)
        self.apart = np.array([(ix[a.split(".")[0]], ix[c.split(".")[0]], far) for a, c in it.apart], float).reshape(-1, 3)
        self.flow = np.array([(*self._where(a), *self._where(m), *self._where(c)) for f in it.flow for a, m, c in zip(f, f[1:], f[2:])], np.int64).reshape(-1, 6)
        self.want_edge = np.zeros((len(parts), 3))
        for r, d in it.edge.items():
            self.want_edge[ix[r]] = (1, *(d or (0, 0)))
        self.sib, self.offset = np.full((len(parts), max([len(r) - 1 for r in it.repeat] + [1])), -1, np.int64), {}
        for names in it.repeat:
            blocks = [it.blocks[k] for k in names]
            anchors = [next((r for r in m if b.parts[r].locked), None) for m in blocks]
            if None in anchors:
                continue                                            # without a locked member the copies are left to the wires
            for row in zip(*blocks):
                if any(b.parts[r].locked for r in row):
                    continue
                for a, r in enumerate(row):
                    self.sib[ix[r], :len(row) - 1] = [ix[s] for s in row if s != r]
                    d = np.subtract(b.parts[anchors[a]].pose[:2], b.parts[anchors[0]].pose[:2])
                    if a:
                        self.offset[ix[r]] = (ix[row[0]], d)
        self.block = np.full(len(parts), -1, np.int64)
        for k, members in enumerate(it.blocks.values()):
            for r in members:
                if r in ix:
                    self.block[ix[r]] = k
        near = [[] for _ in parts]
        for i, _, j, *_ in S:
            if j >= 0:
                near[int(i)] += [int(j)] * 3
                near[int(j)] += [int(i)]
        for k in range(len(self.nets)):
            who = {int(np.searchsorted(self.first, p, "right") - 1) for p in np.flatnonzero(self.padnet == k)}
            if len(who) < 8:
                for i in who:
                    near[i] += [j for j in who if j != i]
        self.partner = np.array([[(v or [-1])[k % max(1, len(v))] for k in range(24)] for v in near], np.int64)
        self.spin = np.ones(len(parts), np.bool_)
        self.bounds = np.array([x0, y0, x1, y1])

    def run(self, seed, steps, start=None, near=(), crowded=()):
        """One placement. start: poses to go on from, moving only the parts in `near` by a few mm, those in `crowded` with more room."""
        rng = np.random.default_rng(seed)
        movable, halo, hot, wide = self.movable, self.halo, 20.0, 0.5 * max(self.bounds[2] - self.bounds[0], self.bounds[3] - self.bounds[1])
        X, R = np.zeros((len(self.parts), 2)), np.zeros(len(self.parts), np.int64)
        x0, y0, x1, y1 = self.bounds
        for i, p in enumerate(self.parts):
            X[i] = p.pose[:2] if p.locked else (rng.uniform(x0, x1), rng.uniform(y0, y1))
            R[i] = 0 if p.locked else rng.integers(4)
        for i, (j, d) in self.offset.items():
            X[i], R[i] = X[j] + d, R[j]
        if start:
            for r, q in start.items():
                X[self.index[r]], R[self.index[r]] = q[:2], round(q[2] / 90) % 4
            movable, halo, hot, wide = np.array([self.index[r] for r in near], np.int64), self.halo.copy(), RETRY_HOT, RETRY_MM
            halo[[self.index[r] for r in crowded if r in self.index]] += VIA_SPOT / 2
        c, X, R, cross, through, wire = anneal(
            int(rng.integers(1 << 30)), steps, movable, X, R, self.box0, self.off, self.first, self.padpart, self.padnet, self.padside, self.side,
            self.pins, self.start, self.wnet, self.segat, self.segn, self.sats, self.ox, self.oy, self.edge, self.springs, self.apart, self.flow,
            halo, self.locked, self.both, self.mouth, self.pnet, self.want_edge, self.sib, self.block, self.partner, hot, 0.15, self.spin, self.bounds, wide)
        return dict(seed=seed, cost=float(c), cross=int(cross), through=int(through), wire=float(wire),
                    poses={p.ref: (round(X[i, 0], 2), round(X[i, 1], 2), int(R[i]) * 90, p.pose[3]) for i, p in enumerate(self.parts) if not p.locked})

    def measure(self, poses):
        """The same yardstick for any placement: crossings, wires through foreign pads, airwire, capacitor distances."""
        b = self.board
        for r, q in poses.items():
            b.parts[r].pose = tuple(q)
        return measure(b, self.served, self.precious)


def measure(board, served=(), precious=()):
    segs, wire, short = [], 0.0, 0.0
    for net, names in board.routable().items():
        if net == board.ground:
            continue
        pts = np.array([(c.x, c.y) for p in board.placed() for q in p.pads if q["net"] == net and q["shape"] for c in [p.centre(q)]])
        seg = np.zeros((len(pts), 4))
        d = _tree(pts[:, 0], pts[:, 1], np.arange(len(pts)), 0, len(pts), seg, 0) if len(pts) > 1 else 0.0
        wire += d
        short += d * (net in precious)
        segs.append((net, seg[:len(pts) - 1]))
    cross = sum(_cross(s, t) for i, (_, a) in enumerate(segs) for _, c in segs[:i] for s in a for t in c)
    through = 0
    for p, q, copper in board.pads():
        for layer, g in copper.items():
            if layer == "F" and not g.is_empty:
                x0, y0, x1, y1 = g.bounds
                through += sum(_through(s, (x0 + x1) / 2, (y0 + y1) / 2, (x1 - x0) / 2, (y1 - y0) / 2) for n, a in segs if n != q["net"] for s in a)
    caps = [board.parts[a.split(".")[0]].pad(a.split(".")[1]).distance(board.parts[u.split(".")[0]].pad(u.split(".")[1])) for a, u in served]
    return dict(cross=int(cross), through=int(through), wire=round(wire), precious=round(short), cap_mean=round(float(np.mean(caps)), 2) if caps else 0,
                cap_max=round(max(caps, default=0), 1))


def legal(problem, poses, reach=6.0):
    """Moves parts by as little as it takes until KiCad's courtyards agree; returns (poses, what is left over, largest move)."""
    b = problem.board
    for r, q in poses.items():
        b.parts[r].pose = tuple(q)
    done, stuck, most = [p for p in b.parts.values() if p.locked], [], 0.0
    order = sorted(poses, key=lambda r: -b.parts[r].body().area)
    ring = sorted(((math.hypot(x, y), x, y) for x in np.arange(-reach, reach + .01, .05) for y in np.arange(-reach, reach + .01, .05)), key=lambda t: t[0])
    inset = b.area.buffer(-b.edge - 0.005)
    for r in order:
        p = b.parts[r]
        free, (x, y, rot, side) = b._free_test(p, side=p.pose[3], done=done), p.pose
        pads = unary_union([p.place(g, (0, 0, rot, side)) for q in p.pads for g in q["shape"].values()])
        for d, dx, dy in ring:
            pose = (round(float(x + dx), 2), round(float(y + dy), 2), rot, side)
            if free(pose) and inset.contains(shapely.affinity.translate(pads, pose[0], pose[1])):
                p.pose, most = pose, max(most, d)
                break
        else:
            stuck.append(r)
        done.append(p)
    return {r: b.parts[r].pose for r in poses}, stuck, most


def distinct(found, board, count):
    """The best results that differ clearly: chips elsewhere or turned."""
    def differ(a, c):
        """Mean over the parts, weighted by pin count, of moved distance (in part sizes, at most 1) or a turn."""
        total = weight = 0.0
        for r, p in a.items():
            q, k = c[r], len(board.parts[r].pads)
            size = math.sqrt(board.parts[r].court.area)
            total += k * max(min(1.0, math.hypot(p[0] - q[0], p[1] - q[1]) / size), float(p[2] != q[2]) if k > 2 else 0.0)
            weight += k
        return total / weight
    out = []
    for f in sorted(found, key=lambda f: f["cost"]):
        if all(differ(f["poses"], o["poses"]) > 0.3 for o in out):
            out.append(f)
        if len(out) == count:
            break
    return out
