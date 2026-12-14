# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Return-preserving DC additions. Proposals require fresh all-net refill checks."""

from dataclasses import dataclass

import numpy as np
import shapely as sh

from haslam.board.model import poly_to_rings
from haslam.route import arcs
from haslam.route.critical_recheck import pad_poly

from . import escape
from .copper import net_clearance, pour_keepouts


def parts(g):
    return [p for p in sh.get_parts(g) if p.geom_type == "Polygon" and p.area > 0]


def audit(before, after, net, layer):
    """All removed and gained zone fill by net and layer, in square mm."""
    changes = {}
    for n in before.keys() | after.keys():
        a, b = before.get(n, {}), after.get(n, {})
        for l in a.keys() | b.keys():
            old, new = sh.union_all(a.get(l, [])), sh.union_all(b.get(l, []))
            changes[n, l] = ((old - new).area, (new - old).area)
    gain = changes.get((net, layer), (0, 0))[1]
    displaced = sum(
        a + (b if key != (net, layer) else 0) for key, (a, b) in changes.items()
    )
    return gain, displaced, changes


@dataclass
class Reserve:
    net: str
    layer: str
    fixed: object
    allowed: object
    minimum: float
    clearance: float
    priority: int

    def clean(self, region):
        r = self.minimum / 2
        # A manufacturable disk must fit throughout a new pour.
        g = (
            (region & self.allowed)
            .buffer(-r - 0.002, quad_segs=12)
            .buffer(r, quad_segs=12)
        )
        polygons = [
            p
            for p in parts(g)
            if p.intersection(self.fixed).area > 0 and (p - self.fixed).area > 1e-6
        ]
        if not polygons:
            raise ValueError("no connected addition")
        shape = sh.union_all(polygons)
        if not self.allowed.covers(shape):
            raise ValueError("protected boundary")
        return shape

    def zones(self, shape):
        if (
            not shape.is_valid
            or not self.allowed.covers(shape)
            or shape.is_empty
            or not parts(shape)
            or any(p.intersection(self.fixed).area <= 0 for p in parts(shape))
        ):
            raise ValueError("outside reserved space")
        return [
            (
                self.net,
                self.layer,
                poly_to_rings(p),
                "reserve",
                self.priority,
                self.minimum,
                {"clearance": self.clearance},
            )
            for p in parts(shape)
        ]


def reserve(board, fills, net, layer, *, room, protected, minimum, guard_mm):
    """Subtract buffered foreign material, zone clearances and reserved exits.

    Supply a positive manufacturing width and an explicit numerical guard.
    The room is the caller-authorized area, not a volume target.
    """
    if (
        not net
        or board.rules is None
        or board.stackup is None
        or protected is None
        or not protected.is_valid
        or layer not in board.stackup.copper
        or fills is None
        or not 0 < guard_mm < np.inf
        or not 0 < minimum < np.inf
        or minimum < (board.rules.track_min or 0)
        or room.is_empty
        or not room.is_valid
    ):
        raise ValueError("invalid reservation")
    region = escape.inside(board, room)
    if region is None or region.is_empty:
        raise ValueError("missing outline")
    own = net_clearance(board, net)
    obstacle = [protected, *pour_keepouts(board, layer, room)]
    gaps = {}
    for z in board.zones:
        if layer in (z.layers or []):
            gaps[z.net] = max(gaps.get(z.net, 0), z.clearance or 0)
    bounds = sh.union_all(board.outline)
    for kind, obj, clearance, g in escape.obstacles(
        board, fills, net, bounds, layers=[layer]
    )[layer]:
        if kind == "via_keepout":
            continue
        if kind == "fill":
            clearance = max(clearance, gaps.get(obj, 0))
        if kind == "track" and getattr(obj, "mid", None):
            g = sh.LineString(arcs.track_coords(obj)).buffer(obj.width / 2)
        radius = clearance + guard_mm
        if g.distance(region) <= radius:
            obstacle.append(g.buffer(radius / np.cos(np.pi / 64), quad_segs=16))
    obstacle.extend(p.buffer(guard_mm) for p in fills.get(net, {}).get(layer, ()))
    fixed = [*fills.get(net, {}).get(layer, [])]
    fixed.extend(
        sh.LineString(arcs.track_coords(t)).buffer(t.width / 2, quad_segs=12)
        for t in board.tracks
        if t.layer == layer and t.net == net
    )
    fixed.extend(
        pad_poly(f, p, layer)
        for f in board.footprints
        for p in f.pads
        if p.net == net and layer in p.layers
    )
    fixed.extend(
        sh.Point(v.x, v.y).buffer(v.size / 2)
        for v in board.vias
        if v.net == net and layer in (v.layers or [])
    )
    return Reserve(
        net,
        layer,
        sh.union_all(fixed),
        region - sh.union_all(obstacle),
        minimum,
        own,
        next(
            i
            for i in range(1, len(board.zones) + 2)
            if i not in {z.priority for z in board.zones}
        ),
    )


def ribbons(board, r, *, step):
    """Roll maximal tangent disks along both sides of eligible traces.

    A radius increase translates the center by exactly that amount. The
    disks are nested, so bisection against protected geometry is valid.
    Reject hulls crossing a concavity between successive samples.
    """
    if not 0 < step < np.inf:
        raise ValueError("invalid sample spacing")
    out = []
    edge = r.allowed.boundary
    sh.prepare(r.allowed)
    for t in board.tracks:
        if (
            t.net != r.net
            or t.layer != r.layer
            or t.locked
            or t.mid
            or t.width < r.minimum
        ):
            continue
        a, b = np.array(t.start), np.array(t.end)
        length = np.linalg.norm(b - a)
        if length < step:
            continue
        p = np.linspace(a, b, int(np.ceil(length / step)) + 1)
        normal = np.array([a[1] - b[1], b[0] - a[0]]) / length
        for side in [-1, 1]:
            n = normal * side
            # Tangent to the outer edge minus a manufacturing-width overlap.
            anchor = p + n * (t.width / 2 - r.minimum)
            lower = np.zeros(len(p))
            upper = np.full(len(p), r.allowed.length)
            while max(upper - lower) > 0.002:
                mid = (lower + upper) * 0.5
                c = sh.points(anchor + mid[:, None] * n)
                legal = sh.contains(r.allowed, c) & (sh.distance(c, edge) > mid + 0.003)
                lower = np.where(legal, mid, lower)
                upper = np.where(legal, upper, mid)
            disks = sh.buffer(
                sh.points(anchor + lower[:, None] * n), lower, quad_segs=12
            )
            polys = []
            for j in range(len(p) - 1):
                if min(lower[j : j + 2]) < r.minimum / 2:
                    continue
                unit = sh.convex_hull(sh.union_all(disks[j : j + 2]))
                if r.allowed.covers(unit):
                    polys.append(unit)
            if polys:
                for v in parts(sh.union_all(polys)):
                    if (v - r.fixed).area > 1e-6 and v.intersection(r.fixed).area > 0:
                        out.append(v)
    return out


def field_order(pool, fixed, xy_mm, watts, resolution_W):
    """Greedy cover of newly conducting foil, accounting for every state.

    State-specific uncertainty is the spread in measured savings across
    meshes. The heat left out is a ranking signal only. Re-solve after
    projection because current redistributes when a path disappears.
    """
    xy = np.asarray(xy_mm, float)
    heat = np.asarray(watts, float).copy()
    resolution = np.atleast_1d(np.asarray(resolution_W, float))
    if (
        not pool
        or xy.ndim != 2
        or xy.shape[1] != 2
        or not len(xy)
        or resolution.ndim != 1
        or not resolution.size
        or heat.shape != (len(xy), len(resolution))
        or not all(np.isfinite(x).all() for x in (xy, heat, resolution))
        or np.any(heat < 0)
        or np.any(resolution < 0)
    ):
        raise ValueError("invalid field")
    keep = ~sh.contains_xy(fixed, *xy.T)
    xy, heat = xy[keep], heat[keep]
    # Avoid a polygons x all-elements dense matrix for large hosts.
    tree = sh.STRtree(sh.points(xy))
    hits = [tree.query(p, predicate="contains") for p in pool]
    scale = np.maximum(
        np.maximum(resolution, np.finfo(float).eps * heat.sum(0)), np.finfo(float).tiny
    )
    order = []
    while hits:
        sums = np.array([heat[idx].sum(0) for idx in hits])
        i = int(np.argmax((sums / scale).max(1)))
        if not sums[i].any():
            break
        order.append(i)
        heat[hits[i]] = 0
        if (heat.sum(0) <= resolution).all():
            break
    return order


def proposals(board, r, solve, *, pitches, step):
    """Yield additive alternatives ranked by solved foil power.

    solve(shape_or_none, pitch) returns (state losses W, node count,
    foil xy in mm, local watts by state) for fixed contacts and loading.
    The caller supplies the physical evaluator and any waveform weights.
    """
    pool = ribbons(board, r, step=step)
    if not pool:
        raise ValueError("no attached ribbons")

    def shape(items):
        return r.clean(sh.union_all(items).simplify(0.01))

    full = shape(pool)
    gains = []
    nodes = None
    last = np.inf
    for h in pitches:
        if not 0 < h < last:
            raise ValueError("pitches must refine")
        last = h
        old, n0, _, _ = solve(None, h)
        new, n1, xy, w = solve(full, h)
        counts = np.array([n0, n1], float)
        if (
            not np.isfinite(counts).all()
            or not counts.size
            or np.any(counts <= 0)
            or (
                nodes is not None
                and (nodes.shape != counts.shape or np.any(counts <= nodes))
            )
        ):
            raise ValueError("mesh did not refine")
        nodes = counts
        a, b = np.asarray(old, float), np.asarray(new, float)
        if (
            a.ndim != 1
            or not a.size
            or a.shape != b.shape
            or (gains and a.shape != gains[0].shape)
            or counts.shape not in [(2,), (2, a.size)]
            or not np.isfinite([a, b]).all()
            or np.any(a < 0)
            or np.any(b < 0)
        ):
            raise ValueError("unmatched losses")
        gains.append(a - b)
    if len(gains) < 2:
        raise ValueError("need two meshes")
    spread = np.ptp(gains, axis=0)
    if not (np.min(gains, axis=0) > spread).any():
        raise ValueError("unresolved saving")
    order = field_order(pool, r.fixed, xy, w, spread)
    if not order:
        raise ValueError("no driven addition")
    # Prefixes permit a measured fallback when a remote zone changes.
    k = len(order)
    while True:
        yield k, shape([pool[i] for i in order[:k]])
        if k == 1:
            break
        k = (k + 1) // 2


def sheet_field(board, fills, r, loads, *, cell_mm):
    """Build a solve callback from Stage's existing ideal-pad DC screen.

    Signed drive dictionaries are independent states. This approximation
    does not resolve physical current sharing within a pin.
    """
    from .dc_screen import screen

    if not 0 < cell_mm < np.inf or not loads:
        raise ValueError("missing excitation")
    x, y, u, v = sh.union_all(board.outline).bounds
    nx, ny = int(np.ceil((u - x) / cell_mm)), int(np.ceil((v - y) / cell_mm))

    known = {
        f"{fp.ref}.{pad.number}"
        for fp in board.footprints
        for pad in fp.pads
        if pad.net == r.net
    }

    def solve(shape, pitch):
        active = {n: dict(layers) for n, layers in fills.items()}
        layers = active.setdefault(r.net, {})
        if shape is not None:
            layers[r.layer] = list(layers.get(r.layer, ())) + parts(shape)
        power = []
        fields = []
        nodes = []
        for injection in loads:
            if (
                not injection
                or not known.issuperset(injection)
                or not np.isfinite(list(injection.values())).all()
                or abs(sum(injection.values())) > 1e-9
            ):
                raise ValueError("unbalanced drive")
            heat = {l: np.zeros((ny, nx)) for l in board.stackup.copper}
            rows = screen(
                board,
                active,
                [],
                injection,
                pitch=2 * pitch,
                heat_grid=(x, y, cell_mm, ny, nx),
                heat_out=heat,
            )
            if (
                len(rows) != 1
                or rows[0]["net"] != r.net
                or rows[0]["state"] != "nominal"
            ):
                raise ValueError("unsupported sheet drive")
            fields.append(heat[r.layer])
            nodes.append(rows[0]["nodes"])
            power.append(rows[0]["loss_W"])
        values = np.stack(fields, axis=2)
        j, i = np.nonzero(np.any(values > 0, axis=2))
        return (
            np.array(power),
            np.asarray(nodes),
            np.column_stack((x + (i + 0.5) * cell_mm, y + (j + 0.5) * cell_mm)),
            values[j, i],
        )

    return solve


def _priority_shift(board, editable):
    if not any(not z.priority for z in board.zones):
        return False
    owned = set(editable)
    if board.keepouts or any(
        not z.uuid or z.uuid not in owned or z.locked or z.footprint
        for z in board.zones
    ):
        raise ValueError("no safe priority translation")
    return True


def lowest_priority(source, dest, fills, r, *, editable=()):
    """Stage a lowest-priority control in a fresh directory.

    By default never change a zone. If zero is occupied, every translated
    zone must have a confirmed generator-owned UUID in editable. A neutral
    refill alone cannot establish permission to modify source objects.
    """
    from dataclasses import replace
    from pathlib import Path
    from shutil import copy2

    from haslam.board.kicad_file import load
    from haslam.route.critical_recheck import fills_of

    from .copper import _raise_zone_priorities

    src = Path(source)
    base = load(str(src))
    shift = _priority_shift(base, editable)
    out = Path(dest) / src.name
    out.parent.mkdir(parents=True, exist_ok=False)
    for ext in (".kicad_pcb", ".kicad_pro", ".kicad_dru"):
        if src.with_suffix(ext).exists():
            copy2(src.with_suffix(ext), out.with_suffix(ext))
    if shift:
        _raise_zone_priorities(out)
        zones = load(str(out)).zones
        if len(zones) != len(base.zones) or [(z.uuid, z.priority) for z in zones] != [
            (z.uuid, (z.priority or 0) + 1) for z in base.zones
        ]:
            raise ValueError("priority translation failed")
    gain, drift, _ = audit(fills, fills_of(str(out)), r.net, r.layer)
    if gain + drift > 1e-6:
        raise ValueError("baseline refill changed")
    return out, replace(r, priority=0)


def fronts(board, r):
    """Independent expanding alternatives up to the entire connected reserve.

    The geometric scale is a sampling schedule. Evaluate adjacent *refills*
    under the same drives before inferring diminishing returns.
    """
    anchor = sh.union_all(
        [
            sh.LineString([t.start, t.end]).buffer(t.width / 2)
            for t in board.tracks
            if t.net == r.net and t.layer == r.layer and not t.locked and not t.mid
        ]
    )
    if anchor.is_empty or r.allowed.is_empty:
        raise ValueError("no front anchor")
    radius = r.minimum
    x, y, u, v = sh.union_all([anchor.envelope, r.allowed.envelope]).bounds
    limit = np.hypot(u - x, v - y)
    previous = None
    while True:
        region = anchor.buffer(radius) if radius < limit else r.allowed
        done = region is r.allowed or region.covers(r.allowed)
        try:
            shape = r.clean(region)
        except ValueError:
            if done:
                raise
        else:
            if previous is None or not shape.equals(previous):
                yield radius, shape
                previous = shape
        if done:
            break
        radius = min(limit, radius * 2)


def complements(board, r, anchor, *, gap_mm, step):
    """Explore disconnected zone outlines attached to the same routed copper.

    Keep one validated polygon unchanged. Grow beyond each side of its
    envelope separately to avoid rejoining a neighboring zone on refill.
    Every output is a fresh alternative to be inserted on the control.
    """
    if (
        anchor.geom_type != "Polygon"
        or not 0 < gap_mm < np.inf
        or not 0 < step < np.inf
    ):
        raise ValueError("invalid anchor or gap")
    r.zones(anchor)
    pool = ribbons(board, r, step=step)
    x, y, u, v = anchor.bounds
    a, b, c, d = r.allowed.bounds
    seen = set()
    for side, bounds in [
        ("right", (u + gap_mm, b, c, d)),
        ("left", (a, b, x - gap_mm, d)),
        ("top", (a, b, c, y - gap_mm)),
        ("bottom", (a, v + gap_mm, c, d)),
    ]:
        i, j, k, l = bounds
        if i >= k or j >= l:
            continue
        box = sh.box(*bounds)
        patches = [p for p in pool if box.covers(p)]
        for mode, g in [
            ("ribbons", sh.union_all(patches)),
            ("region", box & r.allowed),
        ]:
            if g.is_empty:
                continue
            try:
                extra = r.clean(g.simplify(min(0.01, r.minimum / 10))).simplify(
                    min(0.001, r.minimum / 100)
                )
                if not box.covers(extra):
                    continue
                r.zones(extra)
            except ValueError:
                continue
            key = extra.normalize().wkb
            if key not in seen:
                seen.add(key)
                yield side, mode, sh.union_all([anchor, extra])


def reinforcements(board, r, *, step, margin):
    """Return unlocked, additive tracks for a source-priority conflict.

    Shift each sample across its original trace to maximize clearance.
    Adjacent samples share an endpoint. Width uses the minimum distance
    along the entire chord. Preserve all original tracks and pad locations.
    margin is a numerical inset in mm, also used to sample and compress.
    """
    if not 0 < step < np.inf or not 0 < margin < r.minimum / 2:
        raise ValueError("invalid sampling or inset")
    result = []
    edge = r.allowed.boundary
    sh.prepare(r.allowed)
    for t in board.tracks:
        if (
            t.net != r.net
            or t.layer != r.layer
            or t.locked
            or t.mid
            or t.width < r.minimum
        ):
            continue
        a, b = np.array(t.start), np.array(t.end)
        length = np.linalg.norm(b - a)
        if not length:
            continue
        normal = np.array([a[1] - b[1], b[0] - a[0]]) / length
        pts = np.linspace(a, b, int(np.ceil(length / step)) + 1)
        reach = t.width / 2 - margin
        half = int(np.ceil(reach / margin))
        offsets = np.linspace(0, reach, half + 1)[1:]
        samples = pts[:, None] + np.r_[0.0, offsets, -offsets][:, None] * normal
        sites = sh.points(samples)
        clearance = np.where(sh.contains(r.allowed, sites), sh.distance(sites, edge), 0)
        path = samples[np.arange(len(pts)), clearance.argmax(axis=1)]
        path[[0, -1]] = pts[[0, -1]]
        path = path.round(6)
        lines = sh.linestrings(np.stack((path[:-1], path[1:]), axis=1))
        widths = np.where(
            sh.contains(r.allowed, lines), 2 * (sh.distance(lines, edge) - margin), 0
        )
        start = 0
        while start < len(widths):
            w = widths[start]
            end = start + 1
            if w > t.width + margin:
                peak = w
                while end < len(widths) and widths[end] > t.width + margin:
                    segment = sh.LineString([path[start], path[end + 1]])
                    peak = max(peak, widths[end])
                    wide = 2 * (segment.distance(edge) - margin)
                    if wide < peak - margin or not r.allowed.covers(segment):
                        break
                    w = wide
                    end += 1
                width = float(np.floor(w * 1e6) / 1e6)
                if width > t.width and not np.array_equal(path[start], path[end]):
                    result.append(
                        (
                            r.net,
                            r.layer,
                            width,
                            tuple(path[start]),
                            tuple(path[end]),
                            None,
                            False,
                        )
                    )
            start = end
    return result


def _dangling(report, ids):
    bad = {
        item["uuid"]
        for v in report["violations"]
        if v["type"] == "track_dangling"
        for item in v["items"]
    }
    if not bad or not bad <= ids:
        raise ValueError("cannot attribute dangling tracks to proposal")
    return bad


def without_dangling(tracks, report):
    """Withdraw entire connected runs of proposed tracks flagged by KiCad.

    Pass ONLY generated track tuples with stable writer UUIDs. Rebuild on
    the untouched source and run fresh DRC and physics before use.
    """
    from collections import defaultdict

    by_id = {row[5]: row for row in tracks}
    if len(by_id) != len(tracks) or not all(by_id):
        raise ValueError("need unique proposal UUIDs")
    links = defaultdict(set)
    for key, row in by_id.items():
        for point in row[3:5]:
            links[row[0], row[1], tuple(point)].add(key)
    bad = _dangling(report, by_id.keys())
    todo = list(bad)
    while todo:
        row = by_id[todo.pop()]
        for point in row[3:5]:
            neighbors = links.pop((row[0], row[1], tuple(point)), set()) - bad
            todo.extend(neighbors)
            bad.update(neighbors)
    return [row for row in tracks if row[5] not in bad]


def compact_tracks(tracks, *, inset=0.0):
    """Remove covered proposal capsules on one net and layer, smallest first.

    inset (mm) is a one-sided distance budget on ideal copper, not a
    bound on loss, connectivity or minimum neck. No track grows. Cover
    circumscribed capsules with inscribed buffers expanded by inset.
    A second pass restores any early deletion that depended on a later
    deletion. Restoring can only add witnesses. Thus only the
    surviving tracks may witness a deletion. Refill and recheck endpoints
    after writing, as KiCad may still flag a dangling centreline.
    """
    if not 0 <= inset < np.inf:
        raise ValueError("invalid inset")
    rows = list(tracks)
    if not rows:
        return []
    if len({tuple(row[:2]) for row in rows}) != 1 or any(row[6] for row in rows):
        raise ValueError("expected unlocked proposals on one layer and net")
    lines = sh.linestrings([row[3:5] for row in rows])
    radii = np.array([row[2] for row in rows]) / 2
    if not np.all(sh.is_valid(lines) & (radii > 0) & np.isfinite(radii)):
        raise ValueError("invalid capsule")
    sides = 24
    inside = sh.buffer(lines, radii + inset, quad_segs=sides)
    outside = sh.buffer(lines, radii / np.cos(np.pi / (4 * sides)), quad_segs=sides)
    index = sh.STRtree(inside)
    keep = np.ones(len(rows), dtype=bool)

    def covered(i):
        ids = index.query(outside[i])
        return sh.union_all(inside[ids[keep[ids]]]).covers(outside[i])

    for i in np.argsort(sh.area(inside), kind="stable"):
        keep[i] = False
        if not covered(i):
            keep[i] = True
    for i in np.flatnonzero(~keep)[::-1]:
        if not covered(i):
            keep[i] = True
    return [row for row, ok in zip(rows, keep) if ok]


def restore_support(original, compact, report):
    """Reinsert incident proposal segments after a dangling warning.

    original is the DRC-clean generated set before compaction. Return a
    strict superset of compact in writer order or reject. Refill each time.
    """
    rows = list(original)
    by_id = {r[5]: r for r in rows}
    compact = list(compact)
    kept = {r[5] for r in compact}
    if (
        len(rows) != len(by_id)
        or len(compact) != len(kept)
        or any(r[6] for r in rows)
        or not all(by_id)
        or any(by_id.get(r[5]) != r for r in compact)
    ):
        raise ValueError("expected matching original proposal IDs")
    dangling = _dangling(report, kept)
    ends = {(r[0], r[1], tuple(p)) for r in rows if r[5] in dangling for p in r[3:5]}
    result = [
        r
        for r in rows
        if r[5] in kept or any((r[0], r[1], tuple(p)) in ends for p in r[3:5])
    ]
    if len(result) == len(kept):
        # An endpoint can land on a wider segment away from its centreline.
        # Only try this broader repair if no exact incident segment remains.
        def supports(row):
            line = sh.LineString(row[3:5])
            return any(
                row[0] == net
                and row[1] == layer
                and sh.Point(point).distance(line) <= row[2] / 2
                for net, layer, point in ends
            )

        result = [r for r in rows if r[5] in kept or supports(r)]
    if len(result) <= len(kept):
        raise ValueError("no adjacent support")
    return result


def trim_tips(tracks, report):
    """Withdraw only reported proposal tips, then require another refill.

    Only for additive tracks with an intact source route. Trimming may
    expose another dangling end. Reject any ambiguous attribution.
    """
    rows = list(tracks)
    ids = {r[5] for r in rows}
    if len(ids) != len(rows) or not all(ids) or any(r[6] for r in rows):
        raise ValueError("need unique unlocked proposal UUIDs")
    bad = _dangling(report, ids)
    return [r for r in rows if r[5] not in bad]
