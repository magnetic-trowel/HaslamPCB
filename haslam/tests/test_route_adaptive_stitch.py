# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Alternate through-via evidence, placement, and post-refill checks."""
from shapely.geometry import Point, box

from haslam.route import constraints as C, critical_write as W, pour_stitch as PS, repair
from test_route_pour_stitch import _board, _space, _fills


def _narrow(tmp_path, source):
    walls = [("+3V3", "F.Cu", .15, (133.0, y), (139.5, y), W.new_uuid(), False)
             for y in (114.25, 115.75)]
    p, info, items = _board(tmp_path, extra_tracks=walls)
    info["netclasses"]["Default"].update(via_diameter=1.8, via_drill=.8)
    net, D, d = source
    W.append_items(p, p, vias=[(net, 132., 125., D, d, W.new_uuid(), False)])
    return p, info, items, box(134., 114.55, 139., 115.45)


def test_stitch_rim_fits_and_reuses_same_net_drill_only_when_needed(tmp_path):
    p, info, items, front = _narrow(tmp_path, ("GND", .6, .3))
    sp = _space(p, info)
    assert list(PS.stitch_sizes(sp, "GND")) == [(1.8, .8), (.6, .3)]
    got = PS.plan({"GND"}, items, _fills(front), info, sp)
    assert got["joins"][0]["via_source"] == "same-net through"
    for net, x, y, D, d in got["vias"]:
        assert (net, D, d) == ("GND", .6, .3)
        assert front.covers(Point(x, y).buffer(D / 2))
    wide = PS.plan({"GND"}, items, _fills(), info, _space(p, info))
    assert {v[3:] for v in wide["vias"]} == {(1.8, .8)}


def test_stitch_rejects_foreign_and_undersize_drills(tmp_path):
    for i, source in enumerate([("+3V3", .6, .3), ("GND", .6, .2), ("GND", .6, .5)]):
        root = tmp_path / str(i)
        root.mkdir()
        p, info, items, front = _narrow(root, source)
        sp = _space(p, info)
        assert list(PS.stitch_sizes(sp, "GND")) == [(1.8, .8)]
        assert not PS.plan({"GND"}, items, _fills(front), info, sp)["vias"]


def test_clean_drc_cannot_authorize_lost_specialist_fill(tmp_path, monkeypatch):
    p, info, items = _board(tmp_path)
    source = p.read_bytes()
    def fills(path):
        zones = _fills() if path.parent.name == "base" else _fills(box(134., 114., 138., 120.))
        zones[0]["name"] = "haslam-pst:cell:gnd"
        return dict(zones=zones)
    monkeypatch.setattr(repair.pcbnew_io, "zone_fills", fills)
    monkeypatch.setattr(repair.pcbnew_io, "copper_items", lambda *a, **k: dict(items=items))
    monkeypatch.setattr(repair.drc, "run", lambda *a, **k: dict(violations=[], unconnected_items=[]))
    before = dict(violations=[], unconnected_items=[dict(items=[dict(description="Zone [GND] on F.Cu"),
                                                               dict(description="Zone [GND] on B.Cu")])])
    rounds = []
    assert repair.stitch_pours(p, p, tmp_path / "round", info, C.plan(info, p, {}), {}, 1e9,
                               repair.drc.summary(before), before, rounds, "stitch0") is None
    assert rounds[0]["lost_core_mm2"]["zf/F.Cu"] > 0
    assert not rounds[0]["kept"] and p.read_bytes() == source
