# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Explain unavoidable assembly conflicts under a single-height, no-overhang model."""
from math import asin, atan2, degrees, hypot, sin

from haslam.board.transform import courtyard, rotate


def _basis(fp):
    """The KiCad reader's fallback box includes both pads and closed Fab graphics.

    A box explained by the pads alone provides no independent evidence of the
    assembled body's size or height, even if a Fab outline coincides with it.
    """
    if fp.courtyard:
        return "declared_courtyard"
    corners = []
    for pad in fp.pads:
        w, h = pad.size
        x, y = pad.offset
        for dx in (-w/2, w/2):
            for dy in (-h/2, h/2):
                u, v = rotate(x + dx, y + dy, pad.lrot)
                corners.append((pad.lx + u, pad.ly + v))
    if corners and len(fp.body) == 1:
        xs, ys = zip(*corners)
        bounds = min(xs), min(ys), max(xs), max(ys)
        if all(abs(a - b) <= 1e-6 for a, b in zip(bounds, fp.body[0].bounds)):
            return "assumed_pad_envelope"
    return "fallback_body"


def _core(short, long, width):
    """An axis-aligned rectangle inside *every* orientation that fits the narrow axis.

    With width < long, short*cos(t) + long*sin(t) <= width bounds the tilt
    from the narrow orientation by the first crossing. Subtract the largest
    cross-term from each dimension so every core corner fits at every tilt.
    """
    angle = asin(width/hypot(short, long)) - atan2(short, long)
    return short - long*sin(angle), long - short*sin(angle), degrees(angle)


def conflicts(board, fixed=()):
    """Sufficient evidence only, independent of placement grids and sampled poses.

    Ignore irregular or rotated obstacles that would need a more precise test.
    Use the board bounding box, a superset even when there are cutouts.
    """
    if not board.outline:
        return []
    bounds = [g.bounds for g in board.outline if not g.is_empty]
    if not bounds:
        return []
    x, y, X, Y = zip(*bounds)
    x, y, X, Y = min(x), min(y), max(X), max(Y)
    swap = X-x > Y-y
    if swap:
        x, y, X, Y = y, x, Y, X
    width = X-x
    fixed = set(fixed)
    anchors, moving = [], []
    for fp in board.footprints:
        if not fp.pads:
            continue
        if fp.locked or fp.uuid in fixed or fp.edge_cuts:
            anchors.append(fp)
        else:
            moving.append(fp)
    if not anchors:
        return []
    findings, obstacles = [], None
    for fp in moving:
        own = fp.courtyard or fp.body
        if len(own) != 1 or own[0].is_empty:
            continue
        a, b, c, d = own[0].bounds
        short, long = sorted([c-a, d-b])
        if not (0 < short <= width < long and own[0].is_valid and own[0].equals(own[0].envelope)):
            continue
        w, h, angle = _core(short, long, width)
        if w <= 0:
            continue
        if obstacles is None:
            obstacles = _rectangles(anchors, swap)
        bars = []
        for side, (a, b, c, d), other, kind in obstacles:
            if side == fp.side and max(a-x, X-c) < w - 1e-6 and min(d, Y) > max(b, y):
                bars.append(dict(ref=other.ref, interval_mm=[max(b, y), min(d, Y)],
                                 basis=_basis(other) if kind == "extent" else "declared_opposite_courtyard"))
        if not bars:
            continue
        start, longest = y, 0.
        for lo, hi in sorted(r["interval_mm"] for r in bars):
            longest = max(longest, lo-start)
            start = max(start, hi)
        longest = max(longest, Y-start)
        if h > longest + 1e-6:
            findings.append(dict(ref=fp.ref, side=fp.side, basis=_basis(fp), envelope_mm=[short, long],
                                 narrow_axis="Y" if swap else "X", width_mm=width, max_tilt_deg=angle,
                                 guaranteed_core_mm=[w, h], largest_free_span_mm=longest, blockers=bars))
    return findings


def _rectangles(anchors, swap):
    obstacles = []
    for fp in anchors:
        for side, kind in ((fp.side, "extent"), ("F" if fp.side == "B" else "B", "opposite")):
            for g in courtyard(fp, which=kind):
                if not g.is_empty and g.is_valid and g.equals(g.envelope):
                    a, b, c, d = g.bounds
                    rect = (b, a, d, c) if swap else (a, b, c, d)
                    obstacles.append((side, rect, fp, kind))
    return obstacles


def report(board, fixed, rep, log):
    for row in conflicts(board, fixed):
        refs = sorted({b["ref"] for b in row["blockers"]})
        message = (f"{row['ref']} on {row['side']}.Cu ({row['basis']}) cannot clear {', '.join(refs)} "
                   f"under the full, nonstacked envelope model. Any fitting rotation needs at least "
                   f"{row['guaranteed_core_mm'][1]:.3f} mm of uninterrupted span. "
                   f"The longest available is {row['largest_free_span_mm']:.3f} mm.")
        rep.setdefault("hazards", []).append(dict(
            code="fixed_envelope_conflict", severity="warn", category="assembly",
            message=message, objects=[row["ref"], *refs], evidence=row,
            fix="Verify package outlines, stack heights and permitted overhang, or change fixed locations."))
        log(f"fixed_envelope_conflict: {message}")
