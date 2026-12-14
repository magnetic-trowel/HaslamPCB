# SPDX-License-Identifier: GPL-3.0-or-later
"""Experimental additive DC sheet optimization. All geometry in mm.

Callers supply a connected fixed conductor and two equipotential contacts on
one layer. The design polygon must already exclude clearance-expanded foreign
copper, protected approaches, keepouts, via lands and unauthorized pad areas.
The result is a proposal only. Refill and requalify on a private board copy.
"""

from dataclasses import dataclass
from math import ceil, isfinite

import numpy as np
from scipy import ndimage as ndi
from scipy.sparse import coo_matrix
from scipy.sparse.linalg import spsolve
from shapely.geometry import Polygon

from haslam.board.model import poly_to_rings

from .copper import _mask_polys, _rasterize, net_clearance


@dataclass
class Field:
    ohms: float
    watts: np.ndarray
    amps: np.ndarray
    benefit: np.ndarray


def sheet(rho, source, sink, thickness_um, current_A):
    """Four-neighbour finite volumes. Harmonic faces, cubic material law.

    The derivative of resistance at fixed unit current is minus the
    voltage-drop squared times the face conductance derivative. Void has
    exactly zero conductivity. Each face contributes half its loss per end.
    """
    if not all(isfinite(v) and v > 0 for v in (thickness_um, current_A)):
        raise ValueError("positive thickness and current required")
    x = np.asarray(rho, float)
    a, b = (np.asarray(m, bool) for m in (source, sink))
    if (
        x.ndim != 2
        or x.shape != a.shape
        or x.shape != b.shape
        or not np.all((x >= 0) & (x <= 1))
        or not a.any()
        or not b.any()
        or (a & b).any()
        or not np.all(x[a | b] == 1)
    ):
        raise ValueError("invalid density or unresolved contacts")
    labels, _ = ndi.label(x > 0)
    live = labels == labels[a][0]
    if not live[a | b].all():
        raise ValueError("open path")
    ids = np.full(x.shape, -1)
    ids[live] = np.arange(live.sum())
    i, j = np.hstack([np.array([v[:-1].ravel(), v[1:].ravel()]) for v in (ids, ids.T)])
    ok = (i >= 0) & (j >= 0)
    i, j = i[ok], j[ok]
    sigma = thickness_um * 1e-6 / 1.724e-8
    d = x[live]
    k = sigma * d**3
    total = k[i] + k[j]
    g = 2 * k[i] * k[j] / total
    lap = coo_matrix(
        (np.r_[g, g, -g, -g], (np.r_[i, j, i, j], np.r_[i, j, j, i])),
        shape=(len(d), len(d)),
    ).tocsr()
    v = a[live].astype(float)
    free = ~(a | b)[live]
    if free.any():
        v[free] = spsolve(lap[free][:, free], -(lap @ v)[free])
    conductance = v @ (lap @ v)
    if not np.isfinite(conductance) or conductance <= 0:
        raise ValueError("sheet solve failed")
    dv = (v[i] - v[j]) / conductance
    flow = g * dv * current_A

    def scatter(left, right):
        out = np.zeros_like(x)
        out[live] = np.bincount(np.r_[i, j], np.r_[left, right], minlength=len(d))
        return out

    loss = flow**2 / (2 * g)
    derivative = 6 * sigma * (dv / total) ** 2
    benefit = scatter(
        derivative * d[i] ** 2 * k[j] ** 2, derivative * d[j] ** 2 * k[i] ** 2
    )
    return Field(
        1 / conductance, scatter(loss, loss), scatter(abs(flow), abs(flow)) / 2, benefit
    )


@dataclass
class Proposal:
    polygon: Polygon
    density: np.ndarray
    binary: np.ndarray
    relaxed: Field
    final: Field
    minimum: float
    target: tuple[str, str] | None = None

    def write_soft(self, src, dst, net, layer):
        """Write the lowest priority zone to a fresh KiCad 10 board copy.

        Copy project sidecars separately. Refuse to renumber locked zones or
        keepouts, and verify that all existing zone priorities kept their order.
        """
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from haslam.board.kicad_file import load
        from haslam.route import critical_write

        from .copper import _raise_zone_priorities

        board = load(str(src))
        zone = self.zone(board, net, layer)
        low = (*zone[:4], 0, *zone[5:])
        shift = any(not z.priority for z in board.zones)
        if shift and (
            board.keepouts or any(z.locked or z.footprint for z in board.zones)
        ):
            raise ValueError("cannot renumber protected zones")
        with TemporaryDirectory(dir=Path(dst).parent) as tmp:
            copy = Path(tmp) / "source.kicad_pcb"
            copy.write_bytes(Path(src).read_bytes())
            if shift:
                _raise_zone_priorities(copy)
                expected = {z.uuid: (z.priority or 0) + 1 for z in board.zones}
                if {z.uuid: z.priority for z in load(str(copy)).zones} != expected:
                    raise ValueError("priority shift failed")
            trial = Path(tmp) / "trial.kicad_pcb"
            critical_write.append_items(copy, trial, zones=[low])
            with Path(dst).open("xb") as output:
                output.write(trial.read_bytes())

    def zone(self, board, net, layer):
        """One ordinary zone for critical_write.append_items on the source board."""
        if (
            (self.target is not None and self.target != (net, layer))
            or layer not in board.stackup.copper
            or not net
            or self.minimum < board.rules.track_min
        ):
            raise ValueError("invalid layer, net or feature size")
        priority = 1 + max((z.priority or 0 for z in board.zones), default=0)
        return (
            net,
            layer,
            poly_to_rings(self.polygon),
            "stage-topology",
            priority,
            self.minimum,
            {"clearance": net_clearance(board, net)},
        )


@dataclass
class Window:
    fixed: Polygon
    design: Polygon
    source: Polygon
    sink: Polygon
    pitch: float
    thickness_um: float
    current_A: float
    minimum: float
    target: tuple[str, str] | None = None

    def __post_init__(self):
        if not all(isfinite(v) and v > 0 for v in (self.pitch, self.minimum)):
            raise ValueError("invalid dimensions")
        if self.design.is_empty or not self.design.is_valid:
            raise ValueError("missing or invalid design region")
        if (
            self.fixed.geom_type != "Polygon"
            or self.fixed.is_empty
            or not self.fixed.is_valid
        ):
            raise ValueError("need one physical conductor")
        x, y, u, v = self.fixed.union(self.design).bounds
        self.grid = (
            x,
            y,
            ceil((u - x) / self.pitch),
            ceil((v - y) / self.pitch),
            self.pitch,
        )
        if self.grid[2] * self.grid[3] > 100000:
            raise ValueError("reduce window")
        self.base = self.mask(self.fixed)
        self.a, self.b = (self.mask(c) & self.base for c in (self.source, self.sink))
        # A centre inside this erosion implies the entire square is authorized.
        self.allowed = self.mask(self.design.buffer(-0.71 * self.pitch - 2e-6))
        self.variable = self.allowed & ~self.base
        self.baseline = self.solve(self.base)

    def mask(self, shape):
        return _rasterize(shape, *self.grid)

    def solve(self, density):
        return sheet(density, self.a, self.b, self.thickness_um, self.current_A)

    def propose(
        self, area, method="density", steps=16, threshold=None, *, rank_components=False
    ):
        """Target added mm² before feature filtering. Measure actual area after refill.

        Boundary swaps spend a fixed pixel count along the conducting front.
        Density uses filtered optimality criteria with a volume multiplier.
        """
        if threshold is not None and not 0 < threshold <= 1:
            raise ValueError("invalid threshold")
        if not isfinite(area):
            raise ValueError("invalid area")
        n = int(area / self.pitch**2)
        var = self.variable
        if not 0 < n <= var.sum() or steps < 1:
            raise ValueError("infeasible budget")
        radius = self.minimum / (2 * self.pitch)

        def blur(values):
            return ndi.gaussian_filter(values, max(0.75, radius), mode="constant")

        def rank(score):
            chosen = np.zeros_like(var)
            order = np.argsort(-score[var], kind="stable")[:n]
            chosen.flat[np.flatnonzero(var)[order]] = True
            return chosen | self.base

        x = rank(-ndi.distance_transform_edt(~self.base)).astype(float)
        if method == "density":
            x[var] = n / var.sum()
            for _ in range(steps):
                score = blur(x * self.solve(x).benefit)[var] / np.maximum(x[var], 0.01)
                if score.max() <= 0:
                    raise ValueError("no sensitivity")
                target = x[var] * np.sqrt(score / score.max())
                lo, hi = 0.0, 2.0
                for _ in range(45):
                    mid = (lo + hi) / 2
                    update = np.clip(
                        target / mid,
                        np.maximum(0.001, x[var] - 0.2),
                        np.minimum(1.0, x[var] + 0.2),
                    )
                    if update.sum() > n:
                        lo = mid
                    else:
                        hi = mid
                x[var] = update
        elif method == "boundary":
            best = self.baseline.ohms
            saved = x
            for _ in range(steps):
                field = self.solve(x)
                if field.ohms < best:
                    saved, best = x, field.ohms
                score = blur(field.benefit)
                score[~ndi.binary_dilation(x)] = -1
                x = rank(score).astype(float)
            x = saved
        elif method != "uniform":
            raise ValueError("unknown method")
        raw = rank(x) if threshold is None else (x >= threshold) | self.base
        shape = _mask_polys(raw & self.allowed, *self.grid[:2], self.pitch)
        if shape is None:
            raise ValueError("empty proposal")
        r = self.minimum / 2
        opened = shape.buffer(-r).buffer(r)
        parts = [
            p
            for p in getattr(opened, "geoms", [opened])
            if p.intersection(self.fixed).area > 0
        ]
        if not parts:
            raise ValueError("no attached feature survives")
        # Obstacles can split the opened mask. Screen at most eight attached
        # islands on the binary sheet, avoiding any gray link between them.
        parts.sort(key=lambda p: p.difference(self.fixed).area, reverse=True)
        poly = parts[0]
        if poly.difference(self.fixed).area <= 1e-9:
            raise ValueError("no new copper survives")
        if rank_components and len(parts) > 1:
            poly = min(
                parts[:8], key=lambda p: self.solve(self.mask(p) | self.base).ohms
            )
        simple = poly.simplify(self.pitch / 10)
        if (
            self.design.covers(simple)
            and simple.hausdorff_distance(poly) <= self.pitch / 10
        ):
            poly = simple
        if not self.design.covers(poly) or poly.intersection(self.fixed).area <= 0:
            raise ValueError("outside design or detached")
        binary = self.mask(poly) | self.base
        return Proposal(
            poly,
            x,
            binary,
            self.solve(x),
            self.solve(binary),
            self.minimum,
            self.target,
        )


def exit_window(
    board, fills, exits, net, terminal, current_A, *, pitch=0.1, margin=1.5, minimum=0.2
):
    """Construct a conservative single-layer window for a specified DC pad and exit.

    terminal is (reference, pad number). No plated transition is inferred.
    Existing copper remains in place. Reserve the area beyond every landing by
    restricting additions to the interior of the existing copper hull.
    """
    from shapely.geometry import Point
    from shapely.ops import unary_union

    from haslam.route.critical_recheck import pad_poly

    from . import escape
    from .copper import _track_geom, pour_keepouts

    if not isfinite(margin) or margin <= 0:
        raise ValueError("invalid margin")
    ports = [e["port"] for e in exits if e["net"] == net]
    if len(ports) != 1:
        raise ValueError("need one exit")
    port = ports[0]
    layer = port["layer"]
    pads = [
        ((fp.ref, pad.number), pad_poly(fp, pad, layer))
        for fp in board.footprints
        for pad in fp.pads
        if pad.net == net and escape._on(pad, layer)
    ]
    contacts = [g for key, g in pads if key == terminal]
    if len(contacts) != 1:
        raise ValueError("ambiguous or absent pad on exit layer")
    source = contacts[0]
    sink = Point(port["x"], port["y"]).buffer(port["w_mm"] / 2)
    local = source.union(sink).convex_hull.buffer(margin)
    tracks = [_track_geom(t) for t in board.tracks if t.net == net and t.layer == layer]
    lands = [Point(v.x, v.y).buffer(v.size / 2) for v in board.vias]
    fixed = unary_union(
        tracks + [g for _, g in pads] + list(fills.get(net, {}).get(layer, []))
    )
    clipped = fixed.intersection(local)
    paths = [
        g
        for g in getattr(clipped, "geoms", [clipped])
        if g.intersection(source).area and g.intersection(sink).area
    ]
    if len(paths) != 1:
        raise ValueError("no unique local same-layer path")
    inside = escape.inside(board, local)
    if inside is None:
        raise ValueError("missing board edge")
    obstacles = escape.obstacles(
        board, fills, net, local.buffer(margin), layers=[layer]
    )[layer]
    # Fills are grouped by net. Use the largest applicable local override
    # because the original zone identity is absent after union.
    gaps = {}
    for z in board.zones:
        if layer in (z.layers or []):
            gaps[z.net] = max(gaps.get(z.net, 0), z.clearance or 0)
    guards = []
    for kind, obj, clearance, g in obstacles:
        if kind == "fill":
            clearance = max(clearance, gaps.get(obj, 0))
        guards.append(g.buffer(clearance + 0.01))
    guards += lands + [g for _, g in pads] + pour_keepouts(board, layer, local)
    for e in exits:
        p = e["port"]
        if p["layer"] == layer:
            guards.append(
                Point(p["x"], p["y"]).buffer(
                    1.5 * p["w_mm"] + net_clearance(board, e["net"])
                )
            )
    # Keepout and edge rules must never enlarge the copper hull.
    hull = unary_union(
        [fixed]
        + [g for kind, _, _, g in obstacles if kind in {"track", "pad", "via", "fill"}]
    ).convex_hull
    design = inside.intersection(hull).difference(unary_union(guards))
    thickness = dict(zip(board.stackup.copper, board.stackup.cu_thickness))[layer]
    return Window(
        paths[0],
        design,
        source,
        sink,
        pitch,
        1000 * thickness,
        current_A,
        max(minimum, board.rules.track_min),
        (net, layer),
    )


def refill_delta(before, after, net, layer, *, tolerance=1e-6):
    """Return new zone fill, rejecting losses or other changes across all layers.

    Compare unioned per-net geometry in mm². This checks zone changes only.
    Run DRC, access, assembly, path and thermal checks separately.
    """
    from shapely import GeometryCollection
    from shapely.ops import unary_union

    added = GeometryCollection()
    changed = 0.0
    for n in sorted(set(before) | set(after)):
        old = before.get(n, {})
        new = after.get(n, {})
        for side in sorted(set(old) | set(new)):
            a = unary_union(old.get(side, []))
            b = unary_union(new.get(side, []))
            if (n, side) == (net, layer):
                added = b.difference(a)
                changed += a.difference(b).area
            else:
                changed += a.symmetric_difference(b).area
    if not 0 <= changed <= tolerance:
        raise ValueError(f"displaced fill ({changed:.8g} mm²)")
    if added.area <= tolerance:
        raise ValueError("no new fill")
    return added
