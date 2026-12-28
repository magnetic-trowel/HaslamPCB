# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Match KiCad copper-to-drill spacing on a common layer, independently of land spacing."""
import json

import pytest

from haslam.review.__main__ import inspect
from haslam.review.dc import Snapshot
from haslam.review.guide import Space, centered
from haslam.review.refine import grow, project
from test_review_dc import pad, pcb, track


UID = "12345678-aaaa-bbbb-cccc-123456789abc"
FLOW = {"V": {"A.1": 1., "B.1": -1.}}


def fixture(tmp_path, kind, *, net="G", y=1., layer="F.Cu", clearance=.2, hole=.5):
    route = track(0, 10, .5, layer=layer).replace("(segment", f'(segment (uuid "{UID}")')
    parts = pad("A", 0, layer=layer) + pad("B", 10, layer=layer) + route
    if kind == "pad":
        parts += f"""(footprint "PTH" (layer "F.Cu") (at 5 {y})
          (property "Reference" "P")
          (pad "1" thru_hole circle (at 0 0) (size .6 .6) (drill .3)
           (layers "*.Cu" "*.Mask") (net "{net}")))"""
    else:
        via, end = ("via blind", "In1.Cu") if kind == "blind" else ("via", "B.Cu")
        parts += (f'({via} (at 5 {y}) (size .6) (drill .3)'
                  f' (layers "F.Cu" "{end}") (net "{net}"))')
    parts += ('(gr_rect (start -3 -3) (end 13 4) (stroke (width 0.05) (type default))'
              ' (fill no) (layer "Edge.Cuts"))')
    path = pcb(tmp_path, parts)
    if kind == "blind":
        path.write_text(path.read_text().replace(
            '(2 "B.Cu"', '(4 "In1.Cu" power) (6 "In2.Cu" power) (2 "B.Cu"'))
    rules = dict(min_clearance=clearance, min_hole_clearance=hole)
    path.with_suffix(".kicad_pro").write_text(json.dumps({"board": {"design_settings": {"rules": rules}}}))
    snap = Snapshot(path)
    assert snap.board.rules.hole_clearance == hole
    return snap


parametrize = pytest.mark.parametrize


@parametrize("kind", ["pad", "via", "blind"])
@parametrize("clearance,hole", [(.2, .5), (.35, .25)])
def test_tightest_foreign_drill_or_land_controls_both_widths_and_additions(
        tmp_path, kind, clearance, hole):
    s = fixture(tmp_path, kind, clearance=clearance, hole=hole)
    # The drill is 0.3 mm, the land 0.6 mm, and both centres are 1.0 mm
    # from the route. The two rule pairs deliberately make different gaps bind.
    maximum = 2 * (1 - max(.15 + hole, .3 + clearance))
    report = inspect(s, FLOW, sections=True, widths=[.65, 1.])
    trials = report["results"]["V"]["width_probe"]["trials"]
    assert "delta_W" in trials[0]
    assert "delta_W" not in trials[1]
    new_track = dict(net="V", layer="F.Cu", start=[0, 0], end=[10, 0], width=1.)
    request = {"geometry": {"tracks": [new_track]}}
    candidate = project(s, report, request)["alternative"]["geometry"]["tracks"][0]
    for width in (Space(s).screened(s.board.tracks[0], 2.)["width_mm"],
                  centered(s, report)[UID],
                  grow(s, report, scale=2.)["alternative"]["tracks"][UID],
                  candidate["width"]):
        assert .65 <= width <= maximum + 1e-9
        assert 1 - width/2 - .15 >= hole - 1e-9
        assert 1 - width/2 - .30 >= clearance - 1e-9


@parametrize("kind", ["pad", "via"])
def test_plated_same_net_contact_remains_connectable(tmp_path, kind):
    s = fixture(tmp_path, kind, net="V", y=0.)
    report = inspect(s, FLOW, sections=True)
    assert grow(s, report, scale=2.)["alternative"]["tracks"][UID] == pytest.approx(1.)


def test_blind_drill_does_not_reserve_copper_on_unrelated_layer(tmp_path):
    s = fixture(tmp_path, "blind", layer="B.Cu")
    assert "B.Cu" not in s.board.vias[0].layers
    report = inspect(s, FLOW, sections=True)
    assert grow(s, report, scale=2.)["alternative"]["tracks"][UID] == pytest.approx(1.)


def test_both_directions_of_clearance_between_requested_vias(tmp_path):
    parts = ""
    for net, y in (("V", 0), ("G", 1)):
        for x, name in ((0, "A"), (10, "B")):
            parts += f"""(footprint "PTH" (layer "F.Cu") (at {x} {y})
                (property "Reference" "{net}{name}")
                (pad "1" thru_hole circle (at 0 0) (size .6 .6)
                 (drill .3) (layers "*.Cu" "*.Mask") (net "{net}")))"""
        for layer in ("F.Cu", "B.Cu"):
            parts += track(0, 10, .2, y, layer=layer, net=net)
    path = pcb(tmp_path, parts)
    rules = dict(min_clearance=.2, min_hole_clearance=.5)
    path.with_suffix(".kicad_pro").write_text(json.dumps({"board": {"design_settings": {"rules": rules}}}))
    s = Snapshot(path)
    loads = {n: {n+"A.1": 1., n+"B.1": -1.} for n in ("V", "G")}
    report = inspect(s, loads, sections=True)
    layers = ["F.Cu", "B.Cu"]
    small = dict(net="G", layers=layers, size=.6, drill=.3, at=[5, 1])
    large = dict(net="V", layers=layers, size=.9, drill=.3, at=[5, 0])

    def proposed(*vias):
        candidate = project(s, report, {"geometry": {"vias": list(vias)}})
        return candidate["alternative"].get("geometry", {}).get("vias", [])

    # Both pass in isolation. Together the land-to-land gap is .25 mm
    # but the small via drill to the large via land is only .40 mm.
    assert len(proposed(small, large)) == 1
    assert len(proposed(large, small)) == 1
    assert len(proposed(small)) == len(proposed(large)) == 1
    assert not s.board.vias
