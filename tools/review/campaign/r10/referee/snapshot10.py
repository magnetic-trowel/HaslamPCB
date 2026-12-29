# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent read-only inspection of actual saved copper using KiCad Python."""
from __future__ import annotations

import json
from pathlib import Path
import sys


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
    Path(sys.argv[1]).write_text(json.dumps([snapshot(pcbnew, p) for p in sys.argv[2:]]),
                                 encoding="utf-8")
