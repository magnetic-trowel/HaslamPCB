# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import pytest
from shapely.geometry import LineString, Polygon, box

from haslam.stage.neck_profile import constrained_strip, displaced, series_gain


@pytest.mark.parametrize("end", [(8, 0), (0, -8), (-6, 8)])
def test_uniform_strip_solution(end):
    axis = LineString([(0, 0), end])
    old = axis.buffer(.5)
    new = constrained_strip(axis, 1, 4, Polygon())
    assert series_gain(axis, 1, 4, old, new) == pytest.approx(.75)
    assert series_gain(axis, 1, 4, new, new) == pytest.approx(0)


def test_series_bottleneck_and_detached_pour():
    axis = LineString([(0, 0), (8, 0)])
    old = axis.buffer(.5)
    # First half has twice the width. A disconnected parallel strip
    # above the second half does not carry end-to-end current.
    proposed = box(0, -1, 4, 1).union(box(4, 1, 8, 2))
    assert series_gain(axis, 1, 4, old, proposed) == pytest.approx(.25)


def test_asymmetric_clearance_and_split_rejection():
    axis = LineString([(0, 0), (8, 0)])
    old = axis.buffer(.5)
    new = constrained_strip(axis, 1, 3, box(-2, .5, 10, 2))
    assert new.bounds[3] == pytest.approx(.5)
    assert series_gain(axis, 1, 3, old, new) == pytest.approx(.5)
    assert constrained_strip(axis, 1, 3, box(2, -2, 4, 2)) is None
    assert constrained_strip(axis, 1, 3, box(1, .6, 2, 1)) is None
    with pytest.raises(ValueError):
        constrained_strip(axis, 1, 1, Polygon())


def test_remote_refill_and_overlapping_solids():
    before = {("F", "power"): [box(0, 0, 1, 1)],
              ("B", "return"): [box(0, 0, 2, 1), box(1, 0, 3, 1)]}
    after = {("B", "return"): [box(0, 0, 2, 1)]}
    assert displaced(before, after, "power") == [
        dict(layer="B", net="return", lost_mm2=1)]
    assert displaced(before, before, "power") == []


def test_sheet_squares_contacts_and_open():
    import numpy as np
    from haslam.stage.neck_profile import sheet_squares

    for rows, cols in [(1, 1), (5, 10), (2, 35)]:
        assert sheet_squares(np.ones((rows, cols))) == pytest.approx(cols / rows)
    with pytest.raises(ValueError):
        sheet_squares([[1, 0, 1]])


def test_sheet_crop_rotation_and_island():
    from haslam.stage.neck_profile import local_gain

    axis = LineString([(1, 2), (4, 6)])
    old = axis.buffer(.5)
    new = axis.buffer(1)
    assert local_gain(axis, 1, 2, old, new) == pytest.approx(.5)
    axis = LineString([(0, 0), (8, 0)])
    assert local_gain(axis, 1, 4, axis.buffer(.5), box(0, 1, 8, 2)) == pytest.approx(0)


def test_equal_area_gain_depends_on_location():
    from haslam.stage.neck_profile import local_gain

    axis = LineString([(0, 0), (8, 0)])
    old = box(0, -.5, 8, .5)
    uniform = box(0, -1, 8, 1)
    pinch = box(0, -1.5, 4, 1.5).union(old)
    assert pinch.area == uniform.area
    assert local_gain(axis, 1, 3, old, pinch) < local_gain(axis, 1, 3, old, uniform)


def test_gained_copper_cannot_cancel_displacement():
    before = {("F", "signal"): [box(0, 0, 2, 1)]}
    after = {("F", "signal"): [box(1, 0, 4, 1)]}
    assert displaced(before, after, "return")[0]["lost_mm2"] == pytest.approx(1)


def test_budget_and_nonfinite_geometry():
    from haslam.stage.neck_profile import local_gain

    axis = LineString([(0, 0), (1000, 0)])
    with pytest.raises(ValueError):
        local_gain(axis, 1, 4, axis.buffer(.5), axis.buffer(2))
    with pytest.raises(ValueError):
        constrained_strip(axis, float("nan"), 2, Polygon())


@pytest.mark.parametrize("budget, expected", [(1, [.025]), (2, [.025, .1])])
def test_rejected_profile_retry_keeps_incumbent(budget, expected):
    from haslam.stage.feedback import search

    incumbent = ({"verified": True}, "stock")

    def option(margin):
        return "neck", ("V",), 4., {"margin_mm": margin}

    seen = []

    def evaluate(current, move, i, record):
        assert current is incumbent
        seen.append(move[3]["margin_mm"])
        if not i:
            record["foreign_losses"] = [{"net": "return", "lost_mm2": .01}]
            record["retry_profile"] = option(.1)
        raise ValueError("rejected")

    result, history = search(incumbent, evaluate, [], budget, lambda: False,
                             planner=lambda pair, cells: [option(.025), option(.05)])
    assert result is incumbent
    assert seen == expected
    assert len(history) == len(expected)
    assert "retry_profile" not in history[0]


def test_sheet_reference_power_scales_with_aspect_ratio():
    from haslam.physics.copper_sheet import evaluate

    def power(width):
        layer = "F.Cu"
        pads = [("a", box(-1, -2, 0, 2), [layer]), ("b", box(8, -2, 9, 2), [layer])]
        return evaluate("c", [], [], pads, {layer: [box(0, 0, 8, width)]},
                        {"a": 1., "b": -1.}, {layer: .035}, 1.6, {layer: 1e-4},
                        pitch=.25, electrical_only=True)["power"]

    assert power(1) == pytest.approx(2 * power(2))
