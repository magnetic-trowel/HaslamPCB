# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Screen two-terminal SMD land balance using refilled, locally connected copper.

Widths are lengths on offset contours, including oblique entry and track fillets.
The process estimate uses the existing land model with an equivalent fin at the
first contour or a sheet for full enclosure. Neither this nor the ratio screen
proves solderability. In particular a local measurement cannot see distant heat
sinks, via barrel conduction, copper graphics or the actual oven profile.
"""
from __future__ import annotations

import math
from collections import defaultdict
from pathlib import Path

from shapely import LineString, Point, STRtree, get_parts, union_all
from shapely.errors import GEOSException

from . import land_model as PB
from . import tombstone as TS
from .copper import arc_points
from .land_model import pad_poly

_EPS = 1e-6  # KiCad's nanometre coordinate grid, in mm


def _index(board, fills, keys):
    metal = defaultdict(list)
    errors = {}

    def add(key, g):
        if g.is_empty or not g.is_valid or not math.isfinite(g.area) or g.area <= 0:
            errors[key] = "invalid copper geometry"
        else:
            metal[key].append(g)

    for net, layer in keys:
        for g in fills.get(net, {}).get(layer, ()):
            add((net, layer), g)
    for t in board.tracks:
        key = t.net, t.layer
        if key in keys:
            points = [t.start, t.end] if t.mid is None else arc_points(t.start, t.mid, t.end)
            add(key, LineString(points).buffer(t.width / 2))
    for v in board.vias:
        for layer in v.layers:
            if (v.net, layer) in keys:
                c = Point(v.x, v.y)
                add((v.net, layer), c.buffer(v.size / 2).difference(c.buffer(v.drill / 2)))
    for f in board.footprints:
        for p in f.pads:
            for layer in p.layers:
                if (p.net, layer) in keys:
                    add((p.net, layer), pad_poly(f, p, layer))
    return {key: STRtree(gs) for key, gs in metal.items()}, errors


def _land(tree, g, offsets):
    # Clip before tracing connectivity. A separate arm whose only connection
    # is outside the measurement contour must not count as an extra exit.
    indexes = tree.query(g.buffer(offsets[-1]))
    local = tree.geometries.take(indexes)
    widths, attachments = [], []
    for d in offsets:
        window = g.buffer(d)
        # Keep the measurement line strictly inside the clipping window. GEOS
        # may lose coincident arcs if the same boundary is used for both.
        clip = g.buffer(d + _EPS)
        pieces = union_all([p.intersection(clip) for p in local])
        connected = [p for p in get_parts(pieces) if p.area and p.intersection(g).area > 0]
        ring = window.boundary
        width = sum(p.intersection(ring).length for p in connected)
        if not math.isfinite(width) or width <= _EPS:
            raise ValueError("no resolved copper exit")
        widths.append(round(width, 6))
        if width >= ring.length - _EPS:
            attachments.append(TS.attachment(zone="solid", zone_name="full copper enclosure"))
        else:
            attachments.append(TS.attachment(tracks=1, track_w_mm=widths[-1]))
    return widths, attachments


def screen(board, fills=None, *, refs=None, sizes=PB.SIZES, operating=None):
    """JSON-ready diagnostics for the given refs, or all pad_balance sizes.

    Pass a KiCad path for a fresh refill. For a parsed board, supply its matching
    critical_recheck.fills_of mapping. A missing net/layer for an overlapping
    zone is uncertain. An explicitly empty list denotes a known empty fill.
    Never treat zero warnings alone as clearance. Check complete and coverage.
    """
    path = Path(board) if isinstance(board, (Path, str)) else None
    if path:
        from haslam.board.kicad_file import load
        board = load(path)
        if fills is None and board.zones:
            from .critical_recheck import fills_of
            fills = fills_of(path)
    fills = {} if fills is None else fills
    origin = path or getattr(board, "path", None)
    ramp, pasty, source = PB.declared_process(origin, operating)
    if not all(math.isfinite(value) and value > 0 for value in (ramp, pasty)):
        raise ValueError("invalid process assumptions")
    env, thickness = PB._board_env(board, ramp, pasty, origin)
    requested = None if refs is None else ({refs} if isinstance(refs, str) else set(refs))
    parts = [part for part in PB._parts(board, sizes) if requested is None or part[0].ref in requested]
    keys = {(p.net, layer) for _, lands, *_ in parts for p, _, layer in lands if p.net}
    trees, errors = _index(board, fills, keys)
    rows, missing = [], []
    for fp, lands, size, kind, _, _ in parts:
        try:
            shapes = [pad_poly(fp, p, layer) for p, _, layer in lands]
            w, length = min(PB._short_long(g) for g in shapes)
            # Limit the sample distances for fine pitch and narrow lands.
            radius = min(w / 4, TS.ENTRY_OFFSET_MM, shapes[0].distance(shapes[1]) / 2)
            offsets = [round(radius * f, 6) for f in (0.05, 0.4, 0.6, 0.95)]
            if offsets[0] <= _EPS or any(not g.is_valid or g.area <= 0 for g in shapes):
                raise ValueError("unresolved land or spacing")
            pads, samples = [], []
            for (p, _, layer), g in zip(lands, shapes):
                key = p.net, layer
                if not p.net or key not in trees or key in errors:
                    raise ValueError(errors.get(key, "missing net or copper"))
                if layer not in fills.get(p.net, {}) and any(
                        z.net == p.net and layer in z.layers and z.outline.distance(g) <= offsets[-1]
                        for z in board.zones):
                    raise ValueError(f"missing refill of {p.net} on {layer}")
                widths, records = _land(trees[key], g, offsets)
                samples.append(records)
                pads.append(dict(number=p.number, net=p.net, layer=layer, exits_mm=widths))
            part = dict(size=size, kind=kind, pad_w=w, pad_l=length)
            # Compare measured exit widths. A completely enclosed land next to
            # a nearly enclosed one is not a solid-vs-thin-track asymmetry.
            reasons = [TS.judge(TS.attachment(track_w_mm=x), TS.attachment(track_w_mm=y), round(w, 6))
                       for x, y in zip(*(p["exits_mm"] for p in pads))]
            a, b = (records[0] for records in samples)
            thermal = TS.balance(a, b, part, env)
            thermal["worst_abs_dt"] = TS.robust_dt(a, b, TS.variants(env, part, thickness == "stackup"))
            rows.append(dict(ref=fp.ref, uuid=fp.uuid, size=size, pads=pads, offsets_mm=offsets,
                             inferred_size=not bool(PB.SIZE_RE.search(fp.lib_id or "")),
                             why=next((r.replace("mm of track", "mm of copper exit")
                                       for r in reasons if r), None), entry_reflow=thermal))
        except (ValueError, GEOSException) as exc:
            missing.append(dict(ref=fp.ref, uuid=fp.uuid, why=str(exc)))
    # _parts intentionally skips undrawable lands. Preserve that omission as
    # explicit missing coverage for named packages even in whole-board mode.
    covered = {id(part[0]) for part in parts}
    for fp in board.footprints:
        if id(fp) in covered or (requested is not None and fp.ref not in requested):
            continue
        match = PB.SIZE_RE.search(fp.lib_id or "")
        if match and match[1] in sizes and len(fp.pads) == 2 and all(p.kind == "smd" for p in fp.pads):
            missing.append(dict(ref=fp.ref, uuid=fp.uuid, why="unresolved two-land geometry"))
    seen = {part[0].ref for part in parts} | {m["ref"] for m in missing}
    if requested is not None:
        missing.extend(dict(ref=r, why="unknown or unsupported footprint") for r in sorted(requested - seen))
    return dict(checked=len(rows), complete=bool(rows) and not missing, rows=rows,
                warnings=[row for row in rows if row["why"]], incomplete=missing,
                ramp_k_s=ramp, ramp_source=source, thickness_source=thickness)


def augment(report, measured):
    """Union the original KiCad warnings with measured exits without losing either reading."""
    original = report.get("attachment_warnings", report["warnings"])
    known = {w["ref"] for w in original}
    extra = [dict(ref=r["ref"], size=r["size"] + (" inferred" if r["inferred_size"] else ""),
                  why="refilled copper: " + r["why"])
             for r in measured["warnings"] if r["ref"] not in known]
    return dict(report, attachment_warnings=original, land_balance=measured, warnings=original + extra)


def main(board, path):
    import hashlib
    import json
    import tempfile
    path, board = Path(path), Path(board)
    prior = json.loads(path.read_text())
    stamp = hashlib.sha256(board.read_bytes()).hexdigest()
    sizes = prior.get("sizes")
    if isinstance(sizes, str):
        sizes = tuple(s.strip() for s in sizes.split(",") if s.strip())
    measured = screen(board, sizes=sizes or PB.SIZES)
    if stamp != hashlib.sha256(board.read_bytes()).hexdigest():
        raise ValueError("changed board during land balance check")
    measured["board_sha256"] = stamp
    payload = json.dumps(augment(prior, measured), allow_nan=False, indent=1)
    with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", delete=False) as tmp:
        tmp.write(payload)
    Path(tmp.name).replace(path)
    print("refilled copper", measured["checked"], "checked,", len(measured["warnings"]),
          "asymmetric,", len(measured["incomplete"]), "unresolved")


if __name__ == "__main__":
    import sys
    main(*sys.argv[1:])
