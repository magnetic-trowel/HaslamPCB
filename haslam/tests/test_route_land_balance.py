# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Filled land balance controls including crossing copper without pad endpoints."""
import json
from types import SimpleNamespace

import pytest
from shapely import box

from haslam.board.model import Footprint, Pad, Track, Zone
from haslam.route.land_balance import screen


def fixture(width=0.2, *, side="F", size=0.8):
    layer = side + ".Cu"
    pads = [Pad(str(i), net, "smd", "rect", (size, size), x, 0, 0, x, 0, layers=[layer])
            for i, (net, x) in enumerate([("S", 0), ("P", 2)], start=1)]
    fp = Footprint("R1", "1K", "R_0603_1608Metric", "r", 0, 0, 0, side, False, pads=pads)
    tracks = [Track("s", "S", layer, width, (0, 0), (0, -1)),
              Track("p", "P", layer, width, (2, 0), (2, 1))]
    return SimpleNamespace(footprints=[fp], tracks=tracks, zones=[], vias=[], stackup=None)


def test_duplicate_and_sequential_tracks_are_counted_once():
    b = fixture()
    b.tracks += [Track("dup", "S", "F.Cu", .2, (0, -1), (0, 0)),
                 Track("join", "S", "F.Cu", .2, (0, 0), (0, -.35))]
    report = screen(b)
    assert report["complete"] and not report["warnings"]
    row = report["rows"][0]
    for pad in row["pads"]:
        assert pad["exits_mm"] == pytest.approx([.2] * 4)
    assert row["entry_reflow"]["dt"] == pytest.approx(0)
    json.dumps(report, allow_nan=False)


def test_crossing_track_without_endpoints_on_pad_and_layer_filter():
    b = fixture()
    b.tracks += [Track("wrong-layer", "P", "B.Cu", 1, (1, 0), (3, 0)),
                 Track("wrong-net", "Q", "F.Cu", 1, (1, 0), (3, 0))]
    assert not screen(b)["warnings"]
    b.tracks.append(Track("cross", "P", "F.Cu", .5, (1, 0), (3, 0)))
    assert screen(b)["warnings"][0]["pads"][1]["exits_mm"] == pytest.approx([1.2] * 4)


def test_spread_fill_overrides_nominal_no_connect_then_isolated_guard_restores_balance():
    b = fixture()
    plane = box(1, -1, 3, 1)
    b.zones = [Zone("z", "spread", "P", ["F.Cu"], plane, connect="none")]
    assert not screen(b)["complete"]
    assert not screen(b, {"P": {"B.Cu": [plane]}})["complete"]
    report = screen(b, {"P": {"F.Cu": [plane, plane]}})
    assert report["complete"] and report["warnings"][0]["ref"] == "R1"
    assert not report["rows"][0]["entry_reflow"]["ok"]
    island = box(1.49, -.5, 1.56, .5)  # close but not connected
    moat = plane.difference(box(1.39, -.61, 2.61, .61))
    report = screen(b, {"P": {"F.Cu": [moat, island]}})
    assert report["complete"] and not report["warnings"]
    assert report["rows"][0]["pads"][1]["exits_mm"] == pytest.approx([.2] * 4)


def test_missing_exits_unknown_refs_and_unresolved_geometry_are_not_clear():
    b = fixture()
    b.tracks.pop()
    report = screen(b, refs=["R1", "R2"])
    assert not report["complete"] and report["checked"] == 0
    assert {item["ref"] for item in report["incomplete"]} == {"R1", "R2"}
    assert not screen(fixture(size=.00001))["complete"]
    assert not screen(fixture(), refs=["R2"])["complete"]


def test_mixed_coverage_retains_undrawable_parts():
    b = fixture()
    invalid = fixture().footprints[0]
    invalid.ref, invalid.uuid = "R2", "r2"
    invalid.pads[0].layers = []
    b.footprints.append(invalid)
    report = screen(b)
    assert not report["complete"] and report["checked"] == 1
    assert report["incomplete"][0]["ref"] == "R2"
    assert screen(b, refs="R1")["complete"]


def test_process_assumptions_and_measured_widths_are_separate():
    b = fixture()
    b.tracks[1].width = .65
    report = screen(b, operating={"requirements": {"assembly": {"reflow_ramp_k_s": 1.0}}})
    assert report["ramp_k_s"] == 1 and report["ramp_source"] == "operating facts"
    row = report["rows"][0]
    assert row["entry_reflow"]["dt"] * 3 == pytest.approx(screen(b)["rows"][0]["entry_reflow"]["dt"])
    assert row["pads"][1]["exits_mm"] == pytest.approx([.65] * 4)


def test_refill_supplements_the_original_warning_set():
    from haslam.route.land_balance import augment
    b = fixture()
    b.tracks[1].width = .85
    measured = screen(b)
    original = dict(warnings=[dict(ref="R2", why="prior")])
    report = augment(original, measured)
    assert [w["ref"] for w in report["warnings"]] == ["R2", "R1"]
    assert augment(report, measured) == report
    assert augment(report, screen(fixture()))["warnings"] == original["warnings"]
