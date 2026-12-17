# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Opt-in series-resistance screen for constrained neck widening, in mm."""
from math import isfinite

from shapely.geometry import LineString
from shapely.ops import unary_union


def constrained_strip(line, width, scale, obstacles):
    """Clip the proposed pour to clearance-expanded foreign copper.

    Only retain a single simple polygon covering the original centerline.
    Reject split, holed and detached shapes instead of bridging exclusions.
    """
    if (not isfinite(width) or not isfinite(scale) or width <= 0 or scale <= 1
            or len(line.coords) != 2 or not line.length):
        raise ValueError("expected straight segment and positive widening")
    full = line.buffer(width * scale / 2)
    shape = full.difference(obstacles)
    if shape.is_empty or shape.geom_type != "Polygon" or shape.interiors or not shape.covers(line):
        return None
    return shape


def series_gain(line, width, scale, existing, proposed, samples=16):
    """Estimate fractional loss reduction at fixed current.

    Integrate inverse connected width along a straight strip. Truncate each
    cross section at the trial width. Ignore detached copper and end caps.
    This cannot capture spreading, changes in injection or parallel paths.
    """
    if (samples < 1 or width <= 0 or scale <= 1 or len(line.coords) != 2
            or not line.length or not isfinite(width * scale)):
        raise ValueError("invalid strip or sample count")
    (x, y), (u, v) = line.coords
    radius = width * scale / 2
    dx, dy = (y - v) * radius / line.length, (u - x) * radius / line.length
    updated = existing.union(proposed)
    before = after = 0.
    for i in range(samples):
        p = line.interpolate((i + .5) / samples, normalized=True)
        section = LineString([(p.x - dx, p.y - dy), (p.x + dx, p.y + dy)])
        def connected(copper):
            cut = section.intersection(copper)
            for piece in getattr(cut, "geoms", [cut]):
                if piece.length > 0 and piece.distance(p) < 1e-8:
                    return piece.length
            raise ValueError("missing centerline copper")
        before += 1 / connected(existing)
        after += 1 / connected(updated)
    return max(0., 1 - after / before)


def displaced(before, after, target):
    """Foreign copper removed per layer and net, including remote refill changes."""
    losses = []
    for (layer, net), parts in before.items():
        if net == target or not parts:
            continue
        old = unary_union(parts)
        new = unary_union(after.get((layer, net), []))
        area = old.difference(new).area
        if area > 1e-6:  # 1 square micrometre
            losses.append(dict(layer=layer, net=net, lost_mm2=area))
    return losses


def sheet_squares(mask):
    """Resistance of one connected sheet in squares, full left/right contacts.

    Cell-centered finite volumes with square pixels and insulating sides.
    Reject a missing contact or disconnected geometry rather than silently
    returning a low loss. A half cell separates boundary nodes and contacts.
    """
    import numpy as np
    from scipy.ndimage import label
    from scipy.sparse import coo_matrix
    from scipy.sparse.linalg import spsolve

    mask = np.asarray(mask, bool)
    if (mask.ndim != 2 or not mask.size or not mask[:, 0].any()
            or not mask[:, -1].any() or label(mask)[1] != 1):
        raise ValueError("expected a connected sheet spanning both contacts")
    ids = np.full(mask.shape, -1)
    ids[mask] = np.arange(mask.sum())
    edges = []
    for a, b in [(ids[:-1], ids[1:]), (ids[:, :-1], ids[:, 1:])]:
        keep = (a >= 0) & (b >= 0)
        edges.append(np.stack([a[keep], b[keep]]))
    u, v = np.concatenate(edges, axis=1)
    left = ids[mask[:, 0], 0]
    right = ids[mask[:, -1], -1]
    diag = np.bincount(np.r_[u, v, left, left, right, right], minlength=mask.sum())
    matrix = coo_matrix((-np.ones(len(u)), (u, v)), shape=(len(diag),) * 2).tocsr()
    matrix = matrix + matrix.T
    matrix.setdiag(diag)
    rhs = np.zeros(len(diag))
    rhs[left] = 2
    volts = spsolve(matrix, rhs)
    current = 2 * (1 - volts[left]).sum()
    if not isfinite(current) or current <= 0:
        raise ValueError("invalid sheet current")
    return float(1 / current)


def local_gain(line, width, scale, existing, proposed, resolution=8):
    """Relative two-terminal gain for a cropped strip, for ranking only.

    Both solves use the same local box and ideal full end contacts. The
    old and new contact widths can differ. Ignore disconnected islands.
    """
    import numpy as np
    from scipy.ndimage import label
    from shapely import contains_xy

    if (len(line.coords) != 2 or not line.length or resolution < 4
            or width <= 0 or scale <= 1 or not isfinite(width * scale)):
        raise ValueError("invalid local sheet")
    cols = max(1, round(line.length * resolution / width))
    pitch = line.length / cols
    half = round(scale * width / (2 * pitch))
    if not half or pitch > width / 2 or 2 * half * cols > 30000:
        raise ValueError("local sheet outside resolution budget")
    (x, y), (u, v) = line.coords
    dx, dy = (u - x) / line.length, (v - y) / line.length
    along = (np.arange(cols) + .5) * pitch
    across = (np.arange(-half, half)[:, None] + .5) * pitch
    xx = x + along * dx - across * dy
    yy = y + along * dy + across * dx

    def solve(geometry):
        components, _ = label(contains_xy(geometry, xx, yy))
        center = components[half, 0]
        if not center or not np.all(components[half] == center):
            raise ValueError("unresolved centerline")
        return sheet_squares(components == center)

    return 1 - solve(existing.union(proposed)) / solve(existing)


def affected_paths(module, nets):
    """Capture every affected screen including unpriced neighbors for a retry."""
    from copy import deepcopy
    from .feedback import SCREENS

    rows = []
    for net in sorted(set(nets)):
        found = False
        for screen in SCREENS:
            for row in module[screen]["results"]:
                if row["net"] != net:
                    continue
                found = True
                rows.append(dict(net=net, screen=screen, cell=row.get("cell"),
                                 state=row["state"], load_A=row.get("load_A"),
                                 terminal=row.get("terminal"),
                                 injections=[case.get("injection") for case in row.get("cases", [])]))
        if not found:
            rows.append(dict(net=net, screen=None, state="unpriced"))
    return deepcopy(rows)


def attach_retry(record, module, move, losses, retry):
    """Report pending nets to exploration and carry path scope on the new move."""
    nets = sorted(set(move[1]).union(item["net"] for item in losses)
                  .union(record.get("obligations", [])))
    paths = affected_paths(module, nets)
    record.update(obligations=nets, affected_paths=paths)
    if retry is not None:
        request = dict(retry[3], recheck_paths=paths)
        record["retry_profile"] = (*retry[:3], request)


def check_retry(record, parent, trial):
    """Discharge only after the caller has rechecked geometry and exit access."""
    from collections import Counter
    import json

    pending = record["affected_paths"]
    nets = record["obligations"]

    def key(rows):
        return Counter(json.dumps(row, sort_keys=True, allow_nan=False) for row in rows)

    if not pending or any(row["state"] != "nominal" for row in pending):
        raise ValueError("unpriced retry path")
    if any(row["screen"] != "dc_screen" and
           (not row["injections"] or not all(row["injections"])) for row in pending):
        raise ValueError("missing retry injection")
    measurements = []
    for module in (parent, trial):
        measured = {}
        if key(affected_paths(module, nets)) != key(pending):
            raise ValueError("changed retry path or excitation")
        for scope in {row["screen"] for row in pending}:
            for row in module[scope]["results"]:
                if row["net"] in nets and not all(
                    row.get(k) is not None and isfinite(row[k]) and row[k] >= 0
                    for k in ("loss_W", "drop_mV", "rise_K")
                ):
                    raise ValueError("missing retry measurements")
                if row["net"] in nets:
                    path = (scope, row.get("cell"), row["net"])
                    if path in measured:
                        raise ValueError("ambiguous retry path")
                    measured[path] = row
        measurements.append(measured)
    before, after = measurements
    for path, old in before.items():
        for field in ("loss_W", "drop_mV", "rise_K"):
            if after[path][field] > old[field] + 1e-12:
                raise ValueError(f"retry {field} regression on {path[-1]}")
    record.update(rechecked_paths=pending, obligations=[])
