# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent read-only inspection of actual saved copper using KiCad Python."""
from __future__ import annotations

from hashlib import sha256
import json
from pathlib import Path
import sys


def outline_controls(k, path):
    """Exact native board primitives, independent of polygon tessellation."""
    board = k.LoadBoard(path)
    if not board:
        raise ValueError("KiCad could not read the outline")
    if any(g.GetLayer() == k.Edge_Cuts for fp in board.GetFootprints()
           for g in fp.GraphicalItems()):
        return None

    def xy(p):
        return int(p.x), int(p.y)

    allowed = {k.SHAPE_T_SEGMENT, k.SHAPE_T_ARC, k.SHAPE_T_RECT, k.SHAPE_T_CIRCLE}
    controls = []
    for q in board.GetDrawings():
        if q.GetLayer() != k.Edge_Cuts:
            continue
        if not isinstance(q, k.PCB_SHAPE) or q.GetShape() not in allowed:
            return None
        # GetLineStyle() exposes a SWIG pointer in KiCad 10. The physical
        # primitive is defined by its shape, width, fill and integer controls.
        record = [int(q.GetShape()), int(q.GetWidth()), int(q.GetFillMode()),
                  xy(q.GetStart()), xy(q.GetEnd())]
        if q.GetShape() in (k.SHAPE_T_ARC, k.SHAPE_T_CIRCLE):
            record.extend([xy(q.GetCenter()), int(q.GetRadius())])
        if q.GetShape() == k.SHAPE_T_ARC:
            record.append(xy(q.GetArcMid()))
        controls.append(record)
    return sorted(controls) or None


def compare_outlines(k, first, second):
    a, b = outline_controls(k, first), outline_controls(k, second)

    def proof(values):
        if not values:
            return None
        raw = json.dumps(values, separators=(",", ":")).encode()
        return dict(count=len(values), controls_sha256=sha256(raw).hexdigest())

    return dict(equal=bool(a and b and a == b), source=proof(a), submitted=proof(b))


def snapshot(k, path):
    board = k.LoadBoard(path)
    if not board:
        raise ValueError("KiCad could not open staged board")

    def ring(c):
        return [[int(c.CPoint(i).x), int(c.CPoint(i).y)] for i in range(c.PointCount())]

    # KiCad saves fractured contours. Recover every hole and every island
    # before passing polygons to either numerical method. Do not refill here.
    cu = list(board.GetEnabledLayers().CuStack())
    zones = []
    for z in board.Zones():
        if z.GetIsRuleArea():
            continue
        for layer in cu:
            if not z.IsOnLayer(layer):
                continue
            polygons = []
            if z.HasFilledPolysForLayer(layer):
                ps = k.SHAPE_POLY_SET(z.GetFilledPolysList(layer))
                ps.Unfracture()
                for i in range(ps.OutlineCount()):
                    polygons.append([ring(ps.Outline(i)),
                                     *[ring(ps.Hole(i, j)) for j in range(ps.HoleCount(i))]])
            zones.append(dict(layer=board.GetStandardLayerName(layer), net=z.GetNetname(),
                              uuid=z.m_Uuid.AsString(), polygons_nm=polygons))
    board.BuildConnectivity()
    return dict(zones=zones, opens=board.GetConnectivity().GetUnconnectedCount(False),
                version=k.GetBuildVersion())


if __name__ == "__main__":
    import pcbnew
    if sys.argv[1:] == ["--version"]:
        print(pcbnew.GetBuildVersion())
        raise SystemExit(0)
    if len(sys.argv) == 5 and sys.argv[1] == "--compare-outlines":
        proof = compare_outlines(pcbnew, *sys.argv[3:])
        Path(sys.argv[2]).write_text(json.dumps(proof), encoding="utf-8")
        raise SystemExit(0)
    Path(sys.argv[1]).write_text(json.dumps([snapshot(pcbnew, p) for p in sys.argv[2:]]),
                                 encoding="utf-8")
