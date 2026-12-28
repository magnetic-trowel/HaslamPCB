# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Locate R8 contact ambiguity on one face without changing or reranking any board.

Run with the full Haslam environment. The optional native pass needs a local
KiCad Python and extracts pad contours on an isolated copy. For example

    python contacts8.py board.kicad_pcb --net GND --layer F.Cu --native

This replays the sheet kernel's geometric labels only. A bridge witness
identifies a single track with finite overlap at each end. It cannot certify
manufacturability or justify an ideal short through a point of tangency.
"""
import argparse
import json
from pathlib import Path
import shutil
import tempfile

import numpy as np
import shapely as sh

from haslam.physics import copper_sheet
from haslam.review.dc import Snapshot


# Frozen R8 values in mm. The larger neighborhood is for reporting only.
MERGE, GRID, LABEL = 1e-10, 1e-7, 3e-7
REPORT = 2e-6  # Include controls a full 1 nm board-grid step apart, even after float conversion.


def proper(a, b):
    """Only accept overlap with positive area before and after mesh rounding."""
    common = a.intersection(b)
    return common.area > 0 and sh.set_precision(common, GRID).area > 0


def contact(a, b, strokes):
    gap, common = a.distance(b), a.intersection(b)
    if proper(a, b):
        kind = "area"
    elif common.area:
        kind = "subgrid overlap"
    elif common.length:
        kind = "shared edge"
    else:
        kind = "gap" if gap else "boundary only"
    return dict(kind=kind, gap_nm=gap*1e6, overlap_mm2=common.area,
                shared_edge_mm=common.length if not common.area else 0.,
                bridge_tracks=[key for key, g in strokes if proper(a, g) and proper(b, g)])


def labels(contacts, strokes, fills, pitches=(.5, .25)):
    """Replay exact pre-label grouping including transitive unions.

    A proximity search alone cannot establish that an actual vertex in
    the clipped mesh was claimed by two distinct ideal contacts.
    """
    shapes = [g for _,g in contacts]
    tree = sh.STRtree(shapes)
    edges = tree.query(shapes, predicate="dwithin", distance=MERGE).T

    def components(require_area):
        roots = list(range(len(shapes)))

        def root(i):
            while roots[i] != i:
                i = roots[i]
            return int(i)

        for i,j in edges:
            if i < j and (not require_area or proper(shapes[i], shapes[j])):
                roots[root(j)] = root(i)
        return [root(i) for i in range(len(shapes))]

    roots = components(False)
    solid = components(True)
    groups = {}
    for i,g in enumerate(shapes):
        groups.setdefault(roots[i], []).append(g)
    merged = {k:sh.union_all(items) for k,items in groups.items()}
    pairs = {}
    for i,j in tree.query(shapes, predicate="dwithin", distance=REPORT).T:
        if i >= j:
            continue
        row = contact(shapes[i], shapes[j], strokes)
        row.update(pair=[contacts[i][0], contacts[j][0]], merged=roots[i]==roots[j],
                   joined_by_area=solid[i]==solid[j], collisions=[])
        pairs[i,j] = row
    if not any(not v["merged"] for v in pairs.values()):
        return list(pairs.values())

    metal = sh.union_all([g for _,g in strokes] + list(fills), grid_size=GRID)
    domain = sh.difference(metal, sh.union_all(list(merged.values())), grid_size=GRID)
    if domain.is_empty:
        return list(pairs.values())
    for pitch in pitches:
        tri = copper_sheet._triangles(domain, pitch, False)
        points = np.unique(tri.reshape(-1, 2), axis=0)
        vertices = sh.STRtree(sh.points(points))
        claims = {i:set(vertices.query(g, predicate="dwithin", distance=LABEL))
                  for i,g in enumerate(shapes)}
        for (i,j),row in pairs.items():
            if not row["merged"] and (hits := claims[i] & claims[j]):
                xy = points[min(hits)]
                row["collisions"].append(dict(pitch_mm=pitch, count=len(hits), xy_mm=xy.tolist(),
                    distances_nm=[sh.Point(xy).distance(shapes[k])*1e6 for k in (i,j)]))
    return list(pairs.values())


def native_pads(snapshot, info):
    """Use the same native route-info adapter as the campaign's cold checker."""
    from haslam.route.bridge import severities
    from haslam.route.critical_space import Space
    space = Space(snapshot.board, info, sev=severities(snapshot.board.path), opts=dict(no_corridors=False))
    return [(p.net, f"{p.owner[0]}.{p.owner[1]}", p.geom, p.layers)
            for group in space.pads_by_fp.values() for p in group
            if p.kind == "pad" and isinstance(p.owner, tuple) and p.net]


def extract(path):
    from haslam.board import pcbnew_io
    with tempfile.TemporaryDirectory(prefix="contact8-") as tmp:
        source = Path(tmp)/"board.kicad_pcb"
        for suffix in (".kicad_pcb", ".kicad_pro", ".kicad_dru"):
            if path.with_suffix(suffix).is_file():
                shutil.copyfile(path.with_suffix(suffix), source.with_suffix(suffix))
        return pcbnew_io.export_dsn(source, source.with_suffix(".dsn"))


def inspect(snapshot, net, layer, info=None):
    if net not in snapshot.pads or layer not in snapshot.z:
        raise ValueError("choose an existing net with pads and a copper layer")
    pads = ([(n,g,ll) for q,n,g,ll in native_pads(snapshot,info) if q==net]
            if info is not None else snapshot.pads[net])
    contacts = [(name,g) for name,g,ll in pads if layer in ll]
    contacts += [(f"via({v.x},{v.y})", sh.Point(v.x,v.y).buffer(v.size/2))
                 for v in snapshot.board.vias if v.net==net and layer in v.layers]
    strokes = [(t.uuid or f"{t.start}-{t.end}",g) for t,g in snapshot._strokes.get((net,layer), ())]
    fills = snapshot.fills.get(net, {}).get(layer, ())
    if not contacts:
        raise ValueError("no selected contacts on this layer")
    rows = labels(contacts, strokes, fills)
    return dict(contacts=len(contacts), nearby=rows,
                conflicting_pairs=sum(bool(r["collisions"]) for r in rows),
                merged_without_area=sum(r["merged"] and not r["joined_by_area"] for r in rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("board", type=Path)
    parser.add_argument("--net", default="GND")
    parser.add_argument("--layer", default="F.Cu")
    parser.add_argument("--native", action="store_true", help="also extract local KiCad pad contours on a copy")
    args = parser.parse_args()
    snapshot = Snapshot(args.board)
    result = dict(board_sha256=snapshot.saved.board_sha256, net=args.net, layer=args.layer,
                  saved=inspect(snapshot,args.net,args.layer),
                  scope="Contact labeling diagnostic only. Recheck actual current paths and native rules.")
    if args.native:
        result["native"] = inspect(snapshot,args.net,args.layer,extract(args.board))
    print(json.dumps(result, allow_nan=False))


if __name__ == "__main__":
    main()
