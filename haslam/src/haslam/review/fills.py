# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Read copper actually saved in a board. Never substitute zone outlines."""
from collections import Counter
from dataclasses import dataclass, replace
from hashlib import sha256
from math import isfinite
from pathlib import Path

from shapely import Polygon, make_valid

from haslam.board import geom, sexpr
from haslam.board.kicad_file import _Reader, _netless_copper, _pts, legacy_names
from haslam.board.sexpr import first, kids, value
from . import rule_inputs


def drill_mask(snapshot):
    """Clip the finished face, since a stroke or fill can cover a drilled land.

    Non-plated drills run through the board. Snapshot indexes plated shapes
    on the layers the hole traverses, including slotted pads and blind vias.
    Keep the spatial index local to this observation of the board.
    """
    import shapely as sh
    trees = {}

    def clip(layer, face):
        if layer not in trees:
            drills = list(getattr(snapshot, "_holes", ()))
            drills.extend(g for _, g in getattr(snapshot, "_plated", {}).get(layer, ()))
            trees[layer] = sh.STRtree(drills) if drills else None
        tree = trees[layer]
        if tree is None or face.is_empty:
            return face
        hits = tree.query(face, predicate="intersects")
        return face.difference(sh.union_all(tree.geometries.take(hits))) if len(hits) else face
    return clip


@dataclass(frozen=True)
class ZoneLayer:
    zone: str
    net: str
    layer: str
    polygons: tuple[Polygon, ...]
    status: str


@dataclass(frozen=True)
class SavedCopper:
    board_sha256: str
    layers: tuple[ZoneLayer, ...]
    warnings: tuple[str, ...]
    artwork: dict
    inputs: dict[str, str]
    teardrops: dict | None = None
    reliefs: tuple | None = None
    conditional_pads: tuple = ()

    def compared_to(self, previous):
        """Reused islands on an edited layer need a refill check, even across nets.

        Do not depend on stable zone UUIDs or ordering. A matching polygon can
        still be a legitimate refill, so this is suspicion, never proof.
        """
        changed = {l for l, key in self.inputs.items() if previous.inputs.get(l) != key}
        if not changed:
            return self
        def islands(rows):
            return {(r.layer, g.normalize().wkb) for r in rows if r.layer in changed
                    for g in r.polygons}
        old = islands(previous.layers)
        layers = tuple(replace(r, status="refill_required")
                       if r.layer in changed and any((r.layer, g.normalize().wkb) in old for g in r.polygons)
                       else r for r in self.layers)
        return replace(self, layers=layers)


def _fill_inputs(tree, sidecars, copper):
    """Fingerprint layer-specific strokes and global dependencies separately.

    A via, footprint or rule edit can affect copper on multiple layers.
    Skip saved fill outputs, and localize only unambiguous single-layer tracks.
    """
    common = sha256()
    strokes = {l: sha256() for l in copper}
    for node in tree[1:]:
        if not isinstance(node, list) or not node:
            continue
        h = common
        if node[0] == "zone":
            node = [e for e in node if not (isinstance(e, list) and e and e[0] in
                                            ("filled_polygon", "fill_segments"))]
        elif node[0] in ("segment", "arc"):
            h = strokes.get(value(node, "layer"), common)
        h.update(repr(node).encode())
    for suffix, stamp in sidecars.items():
        common.update(suffix.encode())
        common.update(stamp)
    return {l: common.hexdigest() + h.hexdigest() for l, h in strokes.items()}


def _areas(g):
    if g.geom_type == "Polygon":
        if g.area > 0:
            yield g
    elif hasattr(g, "geoms"):
        for part in g.geoms:
            yield from _areas(part)


def _rings(fill):
    pts = first(fill, "pts")
    if not pts or any(not isinstance(p, list) or not p or p[0] not in ("xy", "arc") for p in pts[1:]):
        raise ValueError("unsupported polygon points")
    points = _pts(pts, geom.ARC_TOL)
    if len(points) < 3 or not all(isfinite(x) and isfinite(y) for x, y in points):
        raise ValueError("invalid polygon coordinates")
    # KiCad walks a zero-width bridge into and out of each hole. The
    # even-odd linework repair retains holes. Discard leftover bridge lines.
    polygon = Polygon(points)
    areas = tuple(_areas(polygon if polygon.is_valid else make_valid(polygon)))
    if not areas:
        raise ValueError("no filled area")
    return areas


def _teardrops(tree, reader, generated):
    """Item settings and generated copper are independent pieces of evidence.

    A refill can add, remove or reshape a teardrop. One enabled pad may have
    several tracks, none eligible, or different geometry after an edit.
    """
    kinds, nets = Counter(), set()
    for node in tree[1:]:
        if not isinstance(node, list) or not node:
            continue
        if node[0] in ("footprint", "module"):
            items = kids(node, "pad")
        elif node[0] in ("segment", "arc", "via"):
            items = (node,)
        else:
            continue
        for item in items:
            settings = first(item, "teardrops")
            if settings and sexpr.flag(settings, "enabled"):
                kinds[item[0]] += 1
                nets.add(reader.net(item))
    if kinds or generated:
        return dict(enabled_items=sum(kinds.values()), enabled_by_kind=dict(kinds),
                    enabled_nets=sorted(nets - {""}), generated_zones=len(generated),
                    generated_nets=sorted({net for net, _ in generated if net}),
                    generated_with_fill=sum(filled for _, filled in generated),
                    action="KiCad can reshape teardrops on refill. Regenerate and refill the input "
                           "and each trial in KiCad before comparing. Counts cannot prove freshness.")


def _conditional_pads(tree, board):
    """Preserve file identity even when pad numbers and references repeat."""
    from haslam.board.sexpr import flag
    fps = (n for n in tree if isinstance(n, list) and n and n[0] in ("footprint", "module"))
    for i, (node, part) in enumerate(zip(fps, board.footprints, strict=True)):
        for j, (raw, pad) in enumerate(zip(kids(node, "pad"), part.pads, strict=True)):
            if pad.kind != "thru_hole" or not flag(raw, "remove_unused_layers"):
                continue
            # The saved zone decisions are in board coordinates.
            zones = first(raw, "zone_layer_connections") or []
            yield i, j, flag(raw, "keep_end_layers"), tuple(zones[1:])


def read_saved_copper(path, *, with_board=False):
    """Return saved islands per zone and layer, including copper with no net.

    A board hash identifies the snapshot, never the freshness of its fills.
    Missing layers may be empty by design or awaiting a refill.
    """
    path = Path(path)
    raw = path.read_bytes()
    neutral = path.suffix.lower() == ".json"
    if neutral:
        from .neutral import to_kicad
        text = to_kicad(raw)
    else:
        text = sexpr.strip_blocks(raw.decode("utf-8"), ("embedded_files",))
    tree = legacy_names(sexpr.parse(text))
    if tree[0] != "kicad_pcb":
        raise ValueError("expected kicad_pcb")
    reader = _Reader(tree, path, geom.ARC_TOL, explicit_stack=neutral)
    rows = []
    generated = []
    warnings = reader.warnings
    for i, z in enumerate(kids(tree, "zone")):
        if first(z, "keepout") is not None:
            continue
        key = value(z, "uuid") or value(z, "tstamp") or f"zone-{i}"
        net = reader._zone_net(z)
        names = [name for tag in ("layer", "layers") for e in kids(z, tag) for name in e[1:]]
        layers = {ly: [] for ly in reader.expand_layers(names) if ly in reader.cu_set}
        if not layers:
            if not names or any(n.endswith(".Cu") for n in names):
                warnings.append(f"{key} unknown copper layers")
            continue
        invalid = set()
        for fill in kids(z, "filled_polygon"):
            ly = value(fill, "layer")
            if ly is None and len(layers) == 1:
                ly = next(iter(layers))
            if ly not in layers:
                warnings.append(f"{key} ambiguous or undeclared fill layer {ly!r}")
                invalid.update(layers)
                continue
            try:
                layers[ly].extend(_rings(fill))
            except (ValueError, IndexError, TypeError) as exc:
                warnings.append(f"{key} {ly} invalid saved fill ({exc})")
                invalid.add(ly)
        if first(z, "fill_segments") is not None:
            warnings.append(f"{key} unsupported legacy fill segments")
            invalid.update(layers)
        attr = first(z, "attr")
        if attr is not None and first(attr, "teardrop") is not None:
            generated.append((net, any(p for ly, p in layers.items() if ly not in invalid)))
        for ly, polygons in layers.items():
            status = "unavailable" if ly in invalid else "saved_unverified" if polygons else "absent"
            rows.append(ZoneLayer(key, net, ly, () if ly in invalid else tuple(polygons), status))
    # The placement reader deliberately treats text bounding boxes as solid.
    # A box is not evidence of electrical contact with a glyph.
    graphics = [e for e in tree if not isinstance(e, list) or not e or e[0] != "gr_text"]
    artwork = _netless_copper(graphics, geom.ARC_TOL, reader)
    for label in kids(tree, "gr_text"):
        if value(label, "layer", "").endswith(".Cu"):
            warnings.append("copper text requires native glyph check")
    for fp in kids(tree, "footprint") + kids(tree, "module"):
        if any(first(z, "keepout") is None for z in kids(fp, "zone")):
            warnings.append("footprint zone requires native check")
    sidecars = rule_inputs.fingerprints(path, validate=with_board)
    reliefs = None
    if with_board and not neutral:
        from .spokes import capture
        reliefs = capture(tree,sidecars)
    saved = SavedCopper(sha256(raw).hexdigest(), tuple(rows), tuple(warnings), artwork,
                        _fill_inputs(tree, sidecars, reader.cu),
                        _teardrops(tree, reader, generated), reliefs)
    if with_board:
        from haslam.board.kicad_file import from_tree
        rules = False if neutral else rule_inputs.checked(path, tree, sidecars)
        board = from_tree(tree, path, text_length=len(text), rules=rules, explicit_stack=neutral)
        if "remove_unused_layers" in text:
            saved = replace(saved, conditional_pads=tuple(_conditional_pads(tree, board)))
        if neutral and board.stackup.source != "file":
            raise ValueError("could not resolve explicit stackup")
        return saved, board
    return saved
