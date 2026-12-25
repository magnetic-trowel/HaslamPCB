# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Jostle: move other nets' routed copper out of the room power and ground tracks could widen into.

The unit of motion is a set of a foreign net's joints (points where its tracks end, with any via there): every item at
a moved joint moves by the same displacement m. A track with both ends moved is translated, one with one end moved is
stretched (its other end stays), a via at a joint moves with it and drags the tracks of every layer that end there.
A joint that touches a pad of its net, a locked item or an arc is pinned and cannot move.

Seed: for each power/ground straight track below its cap (most watts first, PowerCopper.watts_key), the foreign
straight tracks and vias within the reach of its full-width copper; each is moved away from the track (along the
track's normal) by fractions of the gap its full-width copper needs. Push: a moved item that now breaks a requirement
against another foreign track or via of a net with no fill takes that item's joints into the move too (the same m),
up to PUSH_DEPTH rounds and PUSH_JOINTS joints; a requirement broken against anything else (a pad, a rail, the edge,
a pinned joint) rejects the move. Of the legal moves, the one that lowers most the summed room (PowerCopper._room,
I^2 x squares at the widest allowed steps) of the power/ground tracks near the moved copper is taken, if it lowers it
by at least a quiet net's loss (constraints widen_min_loss_uW). Written as moved items (PowerCopper.moved), one group per
move: the DRC gate reverts a move as a whole.
"""
import math
import os
DEBUG = os.environ.get("JOSTLE_DEBUG")

import numpy as np
from dataclasses import replace
from shapely.geometry import LineString, Point

FRACTIONS = (0.5, 0.75, 1.0, 1.25)   # of the gap the rail's full-width copper needs from the seed
PUSH_DEPTH = 3                        # rounds of pushing a neighbour along
PUSH_JOINTS = 16                      # joints one move may carry


def _key(p):
    return (round(p[0], 4), round(p[1], 4))


class _Net:
    """A foreign net's joints: {joint: ([(track, at_start)], [via])}, and which are pinned."""

    def __init__(self, pc, net, tracks, vias, items):
        self.joints = {}
        self.pinned = set()
        for t in tracks:
            pinned = t.mid is not None or t.locked or t.uuid not in items
            for at_start, p in ((True, t.start), (False, t.end)):
                k = _key(p)
                self.joints.setdefault(k, ([], []))[0].append((t, at_start))
                if pinned:
                    self.pinned.add(k)
        for v in vias:
            k = _key((v.x, v.y))
            self.joints.setdefault(k, ([], []))[1].append(v)
            if v.locked or v.type != "through" or v.uuid not in items:
                self.pinned.add(k)
        for fp in pc.sp.pads_by_fp.values():
            for p in fp:
                if p.kind == "pad" and p.net == net:
                    for k in self.joints:
                        if k not in self.pinned and p.geom.distance(Point(k)) < 1e-3 + p.r:
                            self.pinned.add(k)
        # a track whose body passes a joint (a tee or a via mid-track) pins it: moving it would leave the body behind
        for k in list(self.joints):
            if k in self.pinned:
                continue
            q = Point(k)
            ends = {id(t) for t, _ in self.joints[k][0]}
            if any(id(t) not in ends and LineString([t.start, t.end]).distance(q) < t.width / 2 for t in tracks
                   if t.mid is None):
                self.pinned.add(k)

    def joint_of(self, it):
        """The joints of a foreign item (a track: both ends; a via: its centre)."""
        if it.kind == "via":
            return [_key((it.geom.x, it.geom.y))]
        xs = list(it.geom.coords)
        return [_key(xs[0]), _key(xs[-1])]


def _dogleg(t, rail, m, cap):
    """Pieces [(a, b)] of track t with the stretch beside the rail segment `rail` moved by m, joined to the rest by
    45-degree jogs: start - q1 - q2 - q3 - q4 - end with q2, q3 = the moved stretch. None when t is too short there."""
    a, b = np.array(t.start, float), np.array(t.end, float)
    L = float(np.hypot(*(b - a)))
    if L < 1e-6:
        return None
    u = (b - a) / L
    d = float(np.hypot(*m))
    proj = sorted(float(np.dot(np.array(p, float) - a, u)) for p in rail.coords)
    margin = d + cap / 2 + t.width
    x1, x2 = max(0.0, proj[0] - margin), min(L, proj[-1] + margin)
    if x2 - x1 < 2 * d + t.width:
        return None
    q1, q4 = a + u * x1, a + u * x2
    q2, q3 = q1 + u * d + m, q4 - u * d + m
    pts = [a] if x1 > 1e-3 else []
    pts += [q1, q2, q3, q4]
    pts += [b] if x2 < L - 1e-3 else []
    if x1 <= 1e-3 or x2 >= L - 1e-3:
        return None            # the stretch reaches an end: a joint move, not a dogleg
    rnd = [tuple(round(float(v), 6) for v in p) for p in pts]
    return [(rnd[i], rnd[i + 1]) for i in range(len(rnd) - 1)]


def jostle(pc):
    """Move foreign copper out of the rails' way (module docstring). Returns the number of moves taken."""
    from . import constraints as CN
    from .power_copper import MAT

    sp = pc.sp
    rails = pc.power | pc.ground
    nets = rails - set(pc.quiet_nets())
    if not nets:
        return 0
    if pc.plan_inj and not pc.track_amps:
        pc.track_amps = pc.plan_track_amps(nets)
    items = {it.uuid: it for it in sp.existing if it.kind in ("track", "via")}
    power = [t for t in pc.board.tracks if t.net in nets and t.mid is None and not t.locked
             and t.uuid in items and t.layer in sp.items and math.dist(t.start, t.end) > 1e-6]
    if not power:
        return 0
    stats = pc.stats.setdefault("jostle", dict(tried=0, moved=0, pushed=0))
    thr = float(CN.setting("widen_min_loss_uW", pc.path, pc.o)) * 1e-6
    fixed_nets = set(rails) | {n for n in pc.fills if pc.fills.get(n)} | set(pc.zone_nets)
    tracks_of, vias_of = {}, {}
    for t in pc.board.tracks:
        tracks_of.setdefault(t.net, []).append(t)
    for v in pc.board.vias:
        vias_of.setdefault(v.net, []).append(v)
    graphs = {}

    def graph(net):
        if net not in graphs:
            graphs[net] = _Net(pc, net, tracks_of.get(net, []), vias_of.get(net, []), items)
        return graphs[net]

    reach_max = max(pc._cap(t) for t in power) / 2 + pc.o["victim_gap_max"] + sp.max_need

    def near_power(geoms):
        return {t.uuid: t for t in power for g in geoms if LineString([t.start, t.end]).distance(g) < reach_max}

    frozen = set()          # nets with a split track: its pieces are new, they are not moved again

    def movable(it):
        return (it is not None and getattr(it, "kind", None) in ("track", "via") and it.net and it.net not in fixed_nets
                and it.net not in frozen
                and not getattr(it, "locked", False) and it.uuid in items)

    def plan(moving, m):
        """New geometry of the joints `moving` ({net: set of joints}) moved by m: (changed, new_items) where changed is
        [(old board item, kind, new coords)], or None when a moved joint is pinned."""
        changed = []
        for net, ks in moving.items():
            g = graph(net)
            if ks & g.pinned:
                return None
            seen = set()
            for k in ks:
                ts, vs = g.joints.get(k, ([], []))
                for v in vs:
                    if v.uuid not in seen:
                        seen.add(v.uuid)
                        changed.append((v, "via", (round(v.x + m[0], 6), round(v.y + m[1], 6))))
                for t, _ in ts:
                    if t.uuid in seen:
                        continue
                    seen.add(t.uuid)
                    a = (round(t.start[0] + m[0], 6), round(t.start[1] + m[1], 6)) if _key(t.start) in ks else t.start
                    b = (round(t.end[0] + m[0], 6), round(t.end[1] + m[1], 6)) if _key(t.end) in ks else t.end
                    if math.dist(a, b) < 1e-3:
                        return None
                    changed.append((t, "track", (a, b)))
        return changed

    def violators(changed, ign):
        """[(item or 'edge')] the changed copper breaks requirements against (ignoring `ign`)."""
        out = []
        for old, kind, c in changed:
            if kind == "via":
                vs = sp.via_violations(old.net, c[0], c[1], old.size, old.drill, ignore=ign)
            elif kind == "split":
                vs = [x for a, b in c for x in sp.track_violations(old.net, old.layer, old.width, a, b, ignore=ign)]
            else:
                vs = sp.track_violations(old.net, old.layer, old.width, c[0], c[1], ignore=ign)
            out += [x[0] for x in vs]
        return out

    def swap(changed, ign):
        """Put the changed copper in the space in place of `ign`; returns the undo."""
        sp.remove(list(ign))
        new = []
        for old, kind, c in changed:
            if kind == "via":
                new.append(sp.add_via(old.net, c[0], c[1], owner="existing", size=old.size, drill=old.drill,
                                      uuid=old.uuid))
            elif kind == "split":
                new.append([sp.add_track(old.net, old.layer, old.width, a, b, owner="existing", uuid=old.uuid)
                            for a, b in c])
            else:
                new.append(sp.add_track(old.net, old.layer, old.width, c[0], c[1], owner="existing", uuid=old.uuid))

        def undo():
            sp.remove([y for x in new for y in (x if isinstance(x, list) else [x])])
            for x in ign:
                for layer in x.layers:
                    sp.items[layer].append(x)
                sp.existing.append(x)
            sp.invalidate()
        return new, undo

    _why = []

    def try_move(seed_net, seed_joints, m, split=None):
        """(changed, ign, pushed) of a legal move, or None. split: (track, pieces) moved besides the joints."""
        moving = {seed_net: set(seed_joints)}
        for depth in range(PUSH_DEPTH + 1):
            changed = plan(moving, m)
            if changed is None:
                return None
            if split is not None:
                if any(o.uuid == split[0].uuid for o, _, _ in changed):
                    return None
                changed = [(split[0], "split", split[1])] + changed
            ign = {items[o.uuid] for o, _, _ in changed}
            bad = [x for x in violators(changed, ign) if x not in ign]
            if not bad:
                return changed, ign, depth
            if depth == PUSH_DEPTH or not all(movable(x) for x in bad):
                _why[:] = [[(getattr(x, "kind", x), getattr(x, "net", ""), movable(x) if x != "edge" else False) for x in bad][:4]]
                return None
            for x in bad:
                moving.setdefault(x.net, set()).update(graph(x.net).joint_of(x))
            if sum(len(v) for v in moving.values()) > PUSH_JOINTS:
                return None
        return None

    order = sorted(power, key=lambda t: -pc.watts_key(t, pc._cap(t)))
    for t in order:
        cap = pc._cap(t)
        if t.width >= cap - 1e-9 or t.uuid not in items:
            continue
        amps = pc.track_amps.get(t.uuid, pc.current.get(t.net, 0.0))
        floor = float(amps) ** 2 * MAT.RHO_CU_OHM_MM / sp.tcu[t.layer] * math.dist(t.start, t.end) / cap
        if pc._room(t, items[t.uuid]) - floor < thr:
            continue
        seg = LineString([t.start, t.end])
        ax = np.subtract(t.end, t.start) / seg.length
        nrm = np.array([-ax[1], ax[0]])
        reach = cap / 2 + pc.o["victim_gap_max"] + sp.max_need
        tried = set()
        for it in sp.query(t.layer, seg.bounds, reach):
            if not movable(it) or it.uuid in tried:
                continue
            need = sp.need(it, t.net, "track", t.layer) or 0.0
            dist = it.geom.distance(seg) - it.r
            gap = cap / 2 + need - dist
            if gap <= 1e-3:
                continue
            tried.add(it.uuid)
            g = graph(it.net)
            joints = [k for k in g.joint_of(it) if k not in g.pinned]
            bt = None
            if it.kind == "track":
                bt = next((u for u in tracks_of.get(it.net, []) if u.uuid == it.uuid), None)
                if bt is not None and bt.mid is not None:
                    bt = None
            if not joints and bt is None:
                continue
            # away from the rail: the side the item's nearest point lies on
            near = seg.interpolate(seg.project(it.geom.centroid))
            side = 1.0 if float(np.dot(np.subtract(it.geom.centroid.coords[0], near.coords[0]), nrm)) >= 0 else -1.0
            stats["tried"] += 1
            best = None
            for f, how in [(f, "joints") for f in FRACTIONS if joints] + [(f, "split") for f in FRACTIONS if bt]:
                m = nrm * side * gap * f
                if how == "split":
                    pieces = _dogleg(bt, seg, m, cap)
                    if pieces is None:
                        continue
                    got = try_move(it.net, [], m, split=(bt, pieces))
                else:
                    got = try_move(it.net, joints, m)
                if got is None:
                    if DEBUG and DEBUG in it.net:
                        print("JD", t.net, round(t.width, 2), it.net, it.kind, how, f, "rejected", _why[0] if _why else "")
                    continue
                changed, ign, pushed = got
                geoms = [Point(o.x, o.y) if k == "via" else LineString([o.start, o.end]) for o, k, _ in changed]
                geoms += [Point(c) if k == "via" else LineString([q for ab in c for q in ab]) if k == "split"
                          else LineString(c) for _, k, c in changed]
                aff = near_power(geoms)
                before = sum(pc._room(u, items[u.uuid]) for u in aff.values())
                new, undo = swap(changed, ign)
                try:
                    after = sum(pc._room(u, items[u.uuid]) for u in aff.values())
                finally:
                    undo()
                gain = before - after
                if DEBUG and DEBUG in it.net:
                    print("JD", t.net, round(t.width, 2), it.net, it.kind, how, f, "gain uW", round(gain * 1e6, 2), "pushed", pushed)
                if gain >= thr and (best is None or gain > best[0]):
                    best = (gain, changed, ign, pushed)
            if best is None:
                continue
            _, changed, ign, pushed = best
            new, _ = swap(changed, ign)
            group = changed[0][0].uuid
            for x, (old, kind, c) in zip(new, changed):
                if kind != "split":
                    x.locked = False
                    sp.existing.append(x)
                    items[old.uuid] = x
                if kind == "split":
                    for y in x:
                        y.locked = False
                        sp.existing.append(y)
                    pc.moved[old.uuid] = (group, "split", c, old.width)
                    frozen.add(old.net)
                    graphs.pop(old.net, None)
                    continue
                if kind == "via":
                    pc.moved[old.uuid] = (group, "via", c, old.size)
                    nv = replace(old, x=c[0], y=c[1])
                    vs = vias_of[old.net]
                    vs[vs.index(old)] = nv
                else:
                    pc.moved[old.uuid] = (group, "track", c, old.width)
                    nt = replace(old, start=c[0], end=c[1])
                    ts = tracks_of[old.net]
                    ts[ts.index(old)] = nt
                graphs.pop(old.net, None)
            stats["moved"] += 1
            stats["pushed"] += pushed > 0
    return stats["moved"]
