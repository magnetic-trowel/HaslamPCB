# SPDX-License-Identifier: GPL-3.0-or-later
"""Offer a pin-facing placement of named satellites around a fixed sketch.

No assignment of a capacitor to a merely nearby member of its supply net.
The caller supplies the service pins. The component side, other placements,
pad and drill spacing, outline, access and courtyard checks are unchanged.
"""
from __future__ import annotations

from .anchors import mounting
from collections import Counter, defaultdict
import math
import random

import numpy as np
import shapely as sh

from .intent import fixed_geometry, with_fixed_objects
from .layout_cost import Geometry, _contacts, _obstructed
from .layout_roles import Roles
from .layout_search import Search, _clear_positions, _directions, _validate
from .settle import _Scene, _Score, _SNAP, _bounds, _center, _pack, _paths


def _facts(board, groups, movable, messages):
    if not isinstance(groups, (list, tuple)):
        raise ValueError("supply a list of part and connections records")
    pins = defaultdict(list)
    for f in board.footprints:
        for pad in f.pads:
            pins[f"{f.ref}.{pad.number}"].append((f, pad))
    parts = {}
    seen = set()
    for group in groups:
        if not isinstance(group, dict) or set(group) != {"part", "connections"}:
            raise ValueError("each group needs part and connections")
        n, links = group["part"], group["connections"]
        if not isinstance(n, str) or not n or n in seen:
            raise ValueError("each satellite must be named once")
        seen.add(n)
        if not isinstance(links, (list, tuple)) or not links:
            raise ValueError("connections must be a nonempty list")
        valid = []
        for pair in links:
            if not isinstance(pair, (list, tuple)) or len(pair) != 2 or not all(
                    isinstance(pin, str) and pin for pin in pair):
                raise ValueError("connections use [satellite.pin, service.pin]")
            a, b = pair
            if any(len(pins[p]) != 1 for p in pair):
                reason = "unknown or ambiguous pin"
                break
            (f, p), (g, q) = pins[a][0], pins[b][0]
            if f.ref != n or g.ref == n or not p.net or p.net != q.net:
                reason = "use matched-net pins of satellite and service part"
                break
            if "haslam_pose_unknown" in g.attrs:
                reason = "unresolved service pose"
                break
            if n not in movable:
                reason = "fixed, locked or otherwise ineligible satellite"
                break
            layer = f.side + ".Cu"
            if (layer not in p.layers or layer not in q.layers or
                    "np_thru_hole" in (p.kind, q.kind)):
                reason = "no common copper on satellite side"
                break
            leg = (p.net, a, b)
            if leg not in valid:
                valid.append(leg)
        else:
            parts[n] = valid
            continue
        messages.append(dict(part=n, connection=list(pair), reason=reason))
    return parts


def _too_wide(scene, state):
    """A lower bound over *every* in-plane rotation, even for a concave body."""
    x0, y0, x1, y1 = scene.bounds
    available = min(x1-x0, y1-y0)
    for n, (_, _, angle) in state.items():
        left, top, right, bottom = scene.interval(n, angle)
        if left <= right and top <= bottom:
            continue
        for body in scene.parts[n].courtyard:
            if body.is_empty or not body.area:
                continue
            points = np.asarray(body.convex_hull.exterior.coords)
            normals = np.diff(points, axis=0)[:, ::-1] * (1, -1)
            normals /= np.linalg.norm(normals, axis=1)[:, None]
            span = float(np.ptp(points @ normals.T, axis=0).min())
            if span > available + _SNAP:
                return dict(part=n, reason="courtyard too wide at every angle",
                            min_span_mm=span, board_span_mm=available)


def _pack_only(scene, state, moving):
    """Only project the declared satellites. All other geometry is stationary."""
    names = sorted(moving)
    blocks = [(len(names), *row) for row in scene.blocks]
    for n in sorted(state.keys()-moving):
        blocks.extend((len(names), *row) for row in scene.blocks_of(n, state[n]))
    bounds = []
    for i, n in enumerate(names):
        angle = state[n][2]
        blocks.extend((i, *row) for row in scene.shape(n, angle)[0])
        bounds.append(scene.interval(n, angle))
    shifted = _pack([state[n] for n in names], bounds, blocks)
    if shifted is not None:
        return {**state, **dict(zip(names, shifted))}


def _gates(scene, state, moving):
    """Outward lanes for stationary pins, including unrelated signal pins.

    Reserve only a straight track of the net class width, out past the land
    and into free space for a turn. Ignore lanes already blocked by stationary
    objects. No inference that losing a direction makes a net unrouteable.
    """
    board = scene.board
    extents = {}
    for f in board.footprints:
        if f.ref in moving:
            continue
        if f.ref in state:
            rows = scene.blocks_of(f.ref, state[f.ref])
            for side, ko, box in rows:
                if not ko:
                    extents[f.ref, side] = box
    rows = [(l, k, p, g, d) for n, l, k, p, g, d in scene.contacts(state) if n not in moving]
    tree = sh.STRtree([r[3] for r in rows])
    outline = sh.union_all(board.outline)
    count = Counter(p.net for f in board.footprints for p in f.pads)
    largest = max((r[4] for r in rows), default=0.)
    for layer, net, pin, land, gap in rows:
        if not pin or not net or count[net] < 2 or layer not in ("F.Cu", "B.Cu"):
            continue
        nc = board.rules.netclasses.get(board.nets[net].netclass)
        w = max(scene.width, (nc and nc.track_width) or 0.)
        if w <= 0:
            continue
        side = layer[0]
        x, y = _center(land.bounds)
        body = extents.get((pin.rsplit(".", 1)[0], side))
        if body is None:
            # Fixed components are world-space obstacles in the shared search.
            boxes = [g for s, ko, g in scene.blocks if side == s and not ko and
                     g[0] <= x <= g[2] and g[1] <= y <= g[3]]
            body = _bounds(boxes) if boxes else land.bounds
        a, b, c, d = body
        diameter = max(board.rules.via_min, (nc and nc.via_diameter) or 0.)
        drill = max(board.rules.via_drill_min, (nc and nc.via_drill) or 0.)
        if not 0 < drill < diameter or diameter < drill+2*board.rules.annular_min:
            diameter = 0.
        clearance = gap + max(w, diameter)/2 + _SNAP
        stops = [(a-clearance, y), (c+clearance, y), (x, b-clearance), (x, d+clearance)]
        end = min(stops, key=lambda p: math.dist((x, y), p))
        route = sh.LineString([(x, y), end])
        if not outline.covers(route.buffer(scene.edge+w/2)):
            continue
        for j in tree.query(route, predicate="dwithin", distance=largest+w/2):
            l, k, p, obstacle, other = rows[j]
            if l in (layer, "*") and k != net and route.distance(obstacle) < max(gap, other)+w/2:
                break
        else:
            point = sh.Point(end)
            margin = max(diameter/2+largest, drill/2+board.rules.hole_to_hole)
            if (not outline.covers(point.buffer(board.rules.edge_clearance+diameter/2)) or
                    any(k.vias and (k.footprint or point.distance(k.outline) < diameter/2)
                        for k in board.keepouts)):
                diameter = 0.
            if diameter:
                for j in tree.query(point, predicate="dwithin", distance=margin):
                    l, _, _, obstacle, other = rows[j]
                    radius = max(diameter/2+max(gap, other), drill/2+board.rules.hole_clearance)
                    if l == "*":
                        radius = max(radius, drill/2+board.rules.hole_to_hole)
                    if point.distance(obstacle) < radius:
                        diameter = 0.
                        break
            axis = ("left", "right", "up", "down")[stops.index(end)]
            yield pin, net, 1 if side == "F" else 2, route.bounds, w/2, gap, axis, (x, y), end, diameter, drill



class _Contours:
    """Compare explicit excitations and victims without guessing a return path."""
    def __init__(self, model, idx, checks):
        self.paths = {}
        cuts = {frozenset((i,j)): (i,j,other,gap) for i,j,other,gap,_ in model.corridors}
        for key, spec in sorted(checks.get("loops", {}).items()):
            for role in ("drive", "receiver"):
                legs = spec.get(role, [])
                if not legs:
                    continue
                # A span can be projected even when the external closure is
                # unknown. Only a closed sequence of packages has a loop area.
                closed = len(legs) > 1 and all(
                    b.rsplit(".", 1)[0] == a.rsplit(".", 1)[0]
                    for (_, _, b), (_, a, _) in zip(legs, legs[1:]+legs[:1]))
                path = [idx[p] for _, a, b in legs for p in (a, b)]
                known = [cuts[frozenset((i, j))] for i, j in zip(path[::2], path[1::2])
                         if frozenset((i, j)) in cuts]
                self.paths[key + "/" + role] = (np.array(path), closed, known)

    def values(self, boxes):
        pos = (boxes[:, :, :2]+boxes[:, :, 2:])/2
        for name, (path, closed, known) in self.paths.items():
            p = pos[:, path]
            a, b = boxes[:, path[::2]], boxes[:, path[1::2]]
            gap = np.maximum(0., np.maximum(a[:, :, :2]-b[:, :, 2:], b[:, :, :2]-a[:, :, 2:]))
            row = dict(span_mm=np.linalg.norm(p[:, ::2]-p[:, 1::2],axis=2).sum(axis=1),
                       max_box_gap_mm=np.linalg.norm(gap,axis=2).max(axis=1))
            if closed:
                # Absolute triangular areas avoid rewarding a crossed loop.
                p -= p.mean(axis=1, keepdims=True)
                x, y = p[:, :, 0], p[:, :, 1]
                cross = x*np.roll(y, 1, axis=1)-y*np.roll(x, 1, axis=1)
                row["fan_area_mm2"] = abs(cross).sum(axis=1)/2
            if known:
                row["projected_obstruction_mm"] = sum(
                    _obstructed(pos[:, i],pos[:, j],boxes[:, others],gap[:,None]).sum(axis=1)
                    for i,j,others,gap in known)
            yield name,row

    def report(self, boxes):
        return {key:dict({k:float(v[0]) for k,v in row.items()},
                         probed_legs=len(self.paths[key][2]), legs=len(self.paths[key][0])//2)
                for key,row in self.values(boxes[None])}

    def priority(self, boxes, own, locations):
        # The first alternative is always the feasible incumbent. Compare each
        # declared contour separately before optimizing speculative spare lanes.
        protected = np.zeros(len(locations),bool)
        cost = np.zeros(len(locations))
        if not self.paths:
            return protected,cost
        batch = np.broadcast_to(boxes, (len(locations), *boxes.shape)).copy()
        batch[:, own] = locations
        for _, row in self.values(batch):
            for axis, values in row.items():
                protected |= values > values[0]
                cost += np.sqrt(values) if axis == "fan_area_mm2" else values
        return protected,cost


class _Seating:
    def __init__(self, model, state, parts, quiet, checks, pins, nets):
        self.m = model
        self.parts = parts
        self.idx = {p: i for i, p in enumerate(model.pin) if p}
        self.gates = list(_gates(model.scene, state, set(parts)))
        self.contours = _Contours(model, self.idx, checks)
        self.by_pin = np.array([g[0] in pins for g in self.gates], bool)
        self.by_net = np.array([g[1] in nets and g[0] not in pins for g in self.gates], bool)
        # Gate by pad masks for each moved component. Other seats can
        # share a lane blocker, so count the union once, never per object.
        gates = len(self.gates)
        self.lane_pitch = np.array([g[9]+2*g[5] for g in self.gates])
        self.via = np.array([g[8] for g in self.gates], float).reshape(-1, 2)
        self.watch = {}
        for n in parts:
            pads = list(_contacts(model.score.at(n, state[n])))
            rect = np.empty((gates, len(pads), 4))
            rect[:] = [np.inf, np.inf, -np.inf, -np.inf]
            via = np.zeros((gates, len(pads)))
            for j, (_, net, face, box, radius, gap, _, _, _, diameter, drill) in enumerate(self.gates):
                for i, (k, pin, _, g, mask) in enumerate(pads):
                    if k != net and mask & face:
                        rect[j, i] = np.array(box)+(radius+max(gap, g))*np.array([-1, -1, 1, 1])
                    if diameter:
                        via[j, i] = max(diameter/2+max(gap, g), drill/2+model.scene.board.rules.hole_clearance)
                        if pin is None:
                            via[j, i] = max(via[j, i], drill/2+model.scene.board.rules.hole_to_hole)
            self.watch[n] = rect, via*via
        self.quiet = quiet
        self.pairs = []
        for links in parts.values():
            for num, (net, a, b) in enumerate(links):
                for other, c, d in links[:num]:
                    if net != other:
                        self.pairs.append(tuple(self.idx[p] for p in (a, b, c, d)))

    def closed(self, n, pads, *, detail=False):
        """Trial axis first, then track/landing, gate, local pad."""
        rect, square = self.watch[n]
        x, y, u, v = np.moveaxis(pads[:, None], -1, 0)
        track = ((x < rect[:, :, 2]) & (y < rect[:, :, 3]) &
                 (u > rect[:, :, 0]) & (v > rect[:, :, 1]))
        a, b = self.via[:, :, None].transpose(1, 0, 2)
        dx = np.maximum(0., np.maximum(x-a, a-u))
        dy = np.maximum(0., np.maximum(y-b, b-v))
        hit = np.stack([track, dx*dx+dy*dy < square], axis=1)
        return hit if detail else hit.any(axis=3)

    def occupied(self, boxes, omit=None):
        result = np.zeros((2, len(self.gates)), bool)
        for n in self.parts:
            if n != omit:
                result |= self.closed(n, boxes[None, self.m.parts[n]])[0]
        return result

    def witnesses(self, boxes):
        rows = {}
        for n in self.parts:
            ids = self.m.parts[n]
            detail = self.closed(n, boxes[None, ids], detail=True)[0]
            for kind, gate, i in zip(*np.where(detail)):
                pin, _, face, _, radius, _, direction, _, end, diameter, _ = self.gates[gate]
                row = rows.setdefault(int(gate), dict(pin=pin, layer="F.Cu" if face == 1 else "B.Cu",
                    direction=direction, end_mm=list(end), track_width_mm=2*radius))
                if kind:
                    row["via_diameter_mm"] = diameter
                blocker = self.m.pin[ids.start+i] or n
                row.setdefault("via_blockers" if kind else "track_blockers", []).append(blocker)
        return list(rows.values())

    def crossings(self, pos):
        total = np.zeros(len(pos), int)
        for a, b, c, d in self.pairs:
            # Distinct nets serving the same device should face their pins.
            total += sh.crosses(sh.linestrings(pos[:, [a, b]]), sh.linestrings(pos[:, [c, d]]))
        return total

    def metrics(self, state):
        boxes = self.m.boxes(state)
        pos = (boxes[:, :2]+boxes[:, 2:])/2
        blocked = self.occupied(boxes)
        lengths = {n:sum(math.dist(pos[self.idx[a]], pos[self.idx[b]]) for _, a, b in links)
                   for n, links in self.parts.items()}
        quiet = []
        for i, j, other, gap, _ in self.m.corridors:
            key = frozenset((self.m.pin[i], self.m.pin[j]))
            if key not in self.quiet:
                continue
            clipped = _obstructed(pos[i], pos[j], boxes[None, other], gap[:, None])[0]
            if clipped.any():
                k = other[clipped.argmax()]
                quiet.append(dict(pins=sorted(key), blocker=self.m.pin[k] or "keepout or drill",
                                  projected_overlap_mm=float(clipped.sum())))
        return dict(contours=self.contours.report(boxes),
                    observed_pin_blocks=int(blocked[0, self.by_pin].sum()),
                    observed_net_blocks=int(blocked[0, self.by_net].sum()),
                    service_mm=sum(lengths.values()), by_part_mm=lengths, quiet_obstructions=quiet,
                    crossed_pairs=int(self.crossings(pos[None])[0]),
                    probed_exits=len(self.gates), probed_via_sites=sum(int(bool(g[9])) for g in self.gates),
                    crowded_pins=[row[0] for row, hit in zip(self.gates, blocked[0]) if hit],
                    occupied_via_sites=[row[0] for row, hit in zip(self.gates, blocked[1]) if hit],
                    exit_witnesses=self.witnesses(boxes),
                    **self.m.measures(state))

    def choose(self, state, n, poses):
        m = self.m
        boxes = m.boxes(state)
        other = self.occupied(boxes, omit=n)
        own = m.parts[n]
        coords = np.asarray(poses, float)
        locations = np.stack([m.local(n, a) for _, _, a in poses]) + coords[:, None, [0, 1, 0, 1]]
        free = self.closed(n, locations) | other
        # The score is lexicographic. Keep every tie, in input order,
        # but don't compute a lower-priority key for a seat already beaten.
        # Index 0 remains the reference even if an open can be recovered.
        pool = np.arange(len(poses))
        for mask in (self.by_pin, self.by_net):
            if mask.any():
                key = free[pool, 0][:, mask].sum(axis=1)
                pool = pool[key == key.min()]
        if len(pool) > 1 and self.contours.paths:
            protected, cost = self.contours.priority(boxes, own, locations[np.r_[0,pool]])
            select = protected[1:] == protected[1:].min()
            pool, cost = pool[select], cost[1:][select]
            pool = pool[cost == cost.min()]
        if len(pool) > 1:
            counts = free[pool, 0].sum(axis=1)
            pool = pool[counts == counts.min()]
        if len(pool) > 1 and self.pairs:
            pos = np.broadcast_to((boxes[:, :2]+boxes[:, 2:])/2, (len(pool), len(boxes), 2)).copy()
            pos[:, own] = (locations[pool, :, :2]+locations[pool, :, 2:])/2
            counts = self.crossings(pos)
            pool = pool[counts == counts.min()]
        if len(pool) == 1:
            return poses[pool[0]]
        # A blocked spare via site costs a landing pitch, not a failed net.
        costs = m.rank(n, state, [poses[i] for i in pool])
        costs += (free[:, 1] @ self.lane_pitch)[pool]
        return poses[pool[np.argmin(costs)]]


def _seats(search, plan, n, state):
    """Face alignment events for each partner and their common centre.

    Try seats flush to a courtyard and a track lane away. If a repeated
    satellite occupies a seat, slide to the adjacent free slot on that face.
    """
    m, scene = plan.m, plan.m.scene
    yield from search._poses(n, state, set(state)-{n})
    side = scene.parts[n].side
    fixed = list(scene.blocks)
    for ref in sorted(state.keys()-{n}):
        fixed.extend(scene.blocks_of(ref, state[ref]))
    xyz = state[n]
    angles = dict.fromkeys((xyz[2]+a) % 360 for a in (0, 90, 180, 270))
    links = plan.parts[n]
    owners = m.score.owners
    by_ref = defaultdict(list)
    for net, a, b in links:
        ref = owners[net, b]
        by_ref[ref].append((net, plan.idx[a]-m.parts[n].start, plan.idx[b]))
        if ref in state:
            for turn in (0, 90, 180, 270):
                angles[(state[ref][2]+turn) % 360] = None
    if search.roles and n in search.roles.angles:
        angles = [search.roles.angles[n]]
    boxes = m.boxes(state)
    for angle in angles:
        walls, limit, _ = scene.shape(n, angle)
        if not limit:
            continue
        body = _bounds([g for s, ko, g in walls if not ko and s == side] or [limit])
        l, t, r, b = scene.interval(n, angle)
        obstacles = [(h[0]-g[2], h[1]-g[3], h[2]-g[0], h[3]-g[1])
                     for s, k, g in walls for u, v, h in fixed if s == u and not (k and v)]
        candidates = {}
        for ref, rows in by_ref.items():
            # The supplier can be immovable. Work in the common face.
            ts = [_center(boxes[j]) for _, _, j in rows]
            if ref in state:
                other = [g for s, ko, g in scene.blocks_of(ref, state[ref]) if s == side and not ko]
            else:
                other = [g for s, ko, g in scene.blocks if s == side and not ko and any(
                    g[0] <= x <= g[2] and g[1] <= y <= g[3] for x, y in ts)]
            x0, y0, x1, y1 = _bounds(other or [boxes[j] for _, _, j in rows])
            offsets = [np.subtract(p, _center(m.local(n, angle)[i])) for p, (_, i, _) in zip(ts, rows)]
            if len(offsets) > 1:
                offsets.append(np.mean(offsets, axis=0))
            lane = max(sum(m.score.rules[net]) for net, _, _ in rows)
            via = max((g[9]+2*g[5] for g in plan.gates if g[9]), default=lane)
            for gap in dict.fromkeys((_SNAP, lane+_SNAP, via+_SNAP)):
                for dx, dy in offsets:
                    for axis, x, y in ((1, x0-body[2]-gap, dy), (1, x1-body[0]+gap, dy),
                                       (0, dx, y0-body[3]-gap), (0, dx, y1-body[1]+gap)):
                        events = [(x, y)]
                        for g in obstacles:
                            if g[0] < x < g[2] and g[1] < y < g[3]:
                                for pos in (g[axis]-_SNAP, g[axis+2]+_SNAP):
                                    events.append((x, pos) if axis else (pos, y))
                        for u, v in events:
                            u, v = round(float(u), 6), round(float(v), 6)
                            if not (l <= u <= r and t <= v <= b):
                                continue
                            candidates[u,v] = None
        for u,v in _clear_positions(candidates,obstacles,search.outline,limit):
            if not search.roles or not search.roles.check(n,(u,v,angle)):
                yield u,v,angle


def seat(snapshot, requested, fixed, groups, *, loads, checks, seed=0, intent=None,
         failed_exits=(), failed_nets=(), fixed_overlaps=()):
    """Generate one placement alternative on an unrouted board.

    Each group is {"part": "C1", "connections": [["C1.1", "U1.3"], ["C1.2", "U1.2"]]}.
    Service pins can belong to different parts. Connections convey intent, never
    permission to route, or to change an existing pad, net, side or constraint.
    Pass failed_exits (pins) or failed_nets only from a native open report
    for this exact starting placement. No result is inferred from a spare
    via test. Keep the fitted parent as a separate routed alternative.
    """
    board = snapshot.board
    if not isinstance(fixed, (list, tuple, set, dict)):
        raise ValueError("fixed must identify held components")
    req = dict(fixed=list(fixed), requested=requested, seed=seed)
    fixed, poses, sensitive, compact = _validate(board, req, checks)
    count = Counter(f.ref for f in board.footprints)
    held = {f.ref for f in board.footprints if count[f.ref] != 1 or mounting(f) or f.locked or not f.pads
            or f.edge_cuts or "haslam_pose_unknown" in f.attrs} | set(fixed)
    names = sorted(count.keys()-held)
    messages = []
    out = dict(schema="haslam.review.layout_seat/1", ready=False, changed=[],
               requested={n:list(p) for n, p in requested.items()}, diagnostics=messages,
               baseline={}, estimates={},
               scope="Placement estimate only. Keep the input and compare after routing, refill and DRC.")
    parts = _facts(board, groups, set(names), messages)

    def hold(reason, rows=()):
        messages.extend(rows)
        out["reason"] = reason
        return out

    if snapshot.saved.artwork and not (board.tracks or board.vias or board.copper):
        from .fixed_copper import NEXT
        return hold(NEXT)
    if board.tracks or board.vias or board.copper:
        return hold("requires an unrouted board without fixed copper artwork")
    if not board.outline or not sh.union_all(board.outline).area:
        return hold("closed outline required")
    if poses.keys()-set(names):
        return hold("requested unknown or fixed reference")
    anchors = {f.ref:f for f in board.footprints if f.ref in held and f.pads}
    fixed_issues = [r for r in fixed_geometry(with_fixed_objects(board, anchors), fixed_overlaps)
                    if r["status"] == "approval_required"]
    if fixed_issues:
        return hold("unresolved fixed courtyard overlap", fixed_issues)
    roles = Roles(snapshot, intent, names) if intent else None
    if roles and roles.blocked:
        return hold("declared side or held placement unavailable", roles.blocked)
    if roles and not roles.check:
        roles = None
    scene = _Scene(board, names, set(fixed), set(), specified_plugs=roles.plugs if roles else ())
    target = {**scene.origin, **poses}
    if any(scene.shape(n, p[2])[1] is None for n, p in target.items()):
        return hold("missing land or extent")
    impossible = _too_wide(scene, target)
    if impossible:
        return hold("unseatable courtyard", [impossible])
    if not parts:
        return hold("no eligible service relationships")

    def check(state):
        return scene.check(snapshot, state) or (roles.issues(state) if roles else [])

    state = dict(target)
    if roles:
        for n in parts.keys() & roles.angles.keys():
            state[n] = (*state[n][:2], roles.angles[n])
    conflicts = check(state)
    if conflicts:
        state = _pack_only(scene, state, set(parts))
        if not state or check(state):
            return hold("cannot legalize satellites alone; supply a legal fit", conflicts)
        out["legalized"] = sorted(n for n in parts if target[n] != state[n])
    pairs, owners, _, closed = _directions(board, loads, req, checks)
    # A signal crossing an unoccupied quiet-reference corridor has no
    # direct pull from its own net. Include the named terminals explicitly.
    quiet = [leg for spec in checks.get("loops", {}).values() for leg in spec.get("receiver", [])]
    quiet.extend([spec["net"], spec["positive"], spec["negative"]]
                 for spec in checks.get("sense", {}).values())
    _paths(board, {}, quiet)
    known = {(net, frozenset((a, b))) for net, a, b, current in pairs if current is None}
    for links in (*parts.values(), quiet):
        for net, a, b in links:
            key = net, frozenset((a, b))
            if key not in known:
                pairs.append((net, a, b, None))
                known.add(key)
    model = Geometry(_Score(scene, pairs, owners), compact, sensitive, closed)
    def names_in(values, known, kind):
        if not isinstance(values, (list, tuple, set)) or any(
                not isinstance(k, str) or not k or k not in known for k in values):
            raise ValueError(f"{kind} requires known names from this starting board")
        return set(values)

    unique = Counter(p for p in model.pin if p)
    pins = names_in(failed_exits, {k for k, count in unique.items() if count == 1}, "failed_exits")
    nets = names_in(failed_nets, model.nets, "failed_nets")
    if (pins or nets) and state != target:
        messages.append(dict(reason="placement changed during legalization, native opens ignored"))
        pins, nets = set(), set()
    plan = _Seating(model, state, parts, {frozenset((a, b)) for _, a, b in quiet}, checks, pins, nets)
    if pins or nets:
        out["open_evidence"] = dict(pins=sorted(pins), nets=sorted(nets),
            unprobed_pins=sorted(pins - {g[0] for g in plan.gates}),
            unprobed_nets=sorted(nets - {g[1] for g in plan.gates}))
    search = Search(model, seed, roles)
    order = sorted(parts)
    random.Random(seed).shuffle(order)
    out["baseline"] = plan.metrics(state)
    for seq in (order, order[::-1]):
        for n in seq:
            options = list(dict.fromkeys((state[n], *_seats(search, plan, n, state))))
            state[n] = plan.choose(state, n, options)
    issues = check(state)
    if issues:
        return hold("final geometry check failed", issues)
    changed = sorted(n for n in parts if state[n] != target[n])
    out["requested"].update({n:list(state[n]) for n in changed})
    out.update(changed=changed, ready=True, estimates=plan.metrics(state))
    return out
