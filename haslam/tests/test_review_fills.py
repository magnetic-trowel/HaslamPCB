# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from hashlib import sha256

from pytest import mark
from shapely import Point

from haslam.review.fills import read_saved_copper


def read(tmp_path, zones, version=20260101):
    p = tmp_path / "test.kicad_pcb"
    data = f'(kicad_pcb (version {version}) (net 1 "GND") {zones})'.encode()
    p.write_bytes(data)
    result = read_saved_copper(p)
    assert p.read_bytes() == data and result.board_sha256 == sha256(data).hexdigest()
    return result.layers


def test_cutout_islands_and_layer_coverage(tmp_path):
    layers = read(tmp_path, """
        (zone (net "VCC") (layers "F.Cu" "B.Cu")
          (filled_polygon (layer "F.Cu") (pts (xy 0 0) (xy 10 0) (xy 10 10)
            (xy 0 10) (xy 0 0) (xy 2 2) (xy 2 4) (xy 4 4) (xy 4 2) (xy 2 2) (xy 0 0)))
          (filled_polygon (layer "F.Cu") (island) (pts (xy 11 0) (xy 13 0) (xy 11 1))))
        (zone (layer "F.Cu") (keepout (tracks not_allowed)))""")
    top, bottom = sorted(layers, key=lambda r: r.layer, reverse=True)
    assert top.net == "VCC" and top.status == "saved_unverified"
    assert sorted(g.area for g in top.polygons) == [1, 96]
    assert not any(g.covers(Point(3, 3)) for g in top.polygons)
    assert bottom.status == "absent" and not bottom.polygons


def test_legacy_net_and_implicit_layer(tmp_path):
    row, = read(tmp_path, '(zone (net 1) (layer "B.Cu") (filled_polygon (pts (xy 0 0)(xy 3 0)(xy 0 2))))', 20230101)
    assert row.net == "GND" and row.layer == "B.Cu" and row.polygons[0].area == 3


@ mark.parametrize("content,status", [
    ("", "absent"),
    ("(filled_polygon (pts (xy 0 0)(xy 1 0)(xy 2 0)))", "unavailable"),
    ("(filled_polygon (layer B.Cu) (pts (xy 0 0)(xy 1 0)(xy 0 2)))", "unavailable"),
    ("(fill_segments (pts (xy 0 0)(xy 2 0)))", "unavailable"),
])
def test_no_outline_substitution(tmp_path, content, status):
    row, = read(tmp_path, f'(zone (layer F.Cu) (polygon (pts (xy 0 0)(xy 4 0)(xy 0 4))) {content})')
    assert row.status == status and not row.polygons
