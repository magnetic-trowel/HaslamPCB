# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np
import pytest

from haslam.stage.electrical_moves import sheet_bounds, sheet_change


def test_sheet_fixed_current_central_difference():
    # Two parallel conductances, fixed 3 A, perturb one by +/- epsilon.
    p = sheet_change([2., 1.], [1., 0.], current_A=3)
    h = 1e-5
    slope = (9/(3+2*h) - 9/(3-2*h))/(2*h)
    assert p.delta["sheet"] == pytest.approx(slope)
    assert p.delta["drop"] == pytest.approx(slope/3)
    assert not sheet_change([1.], [-1.]).valid
    assert not sheet_change([np.nan], [0.]).valid


def test_planner_rebuilt_only_after_acceptance(monkeypatch):
    from haslam.stage import feedback
    calls = []

    def planner(pair, cells):
        calls.append(pair[1])
        return [("neck", ("rail",), 1.5, {"layer": "F.Cu"})] * 2

    def evaluate(pair, move, i, row):
        return {"i": i}, i

    monkeypatch.setattr(feedback, "summary", lambda m: m)
    monkeypatch.setattr(feedback, "compare", lambda a, b: "reject" if b["i"] == 0 else None)
    selected, history = feedback.search(({}, -1), evaluate, [], 3, lambda: False, planner=planner)
    assert calls == [-1, 1]
    assert selected[1] == 2
    assert all(row["spread"] is None for row in history)


def test_shorter_outbound_can_enclose_more_area():
    from shapely.geometry import LineString, Polygon

    # Fixed endpoints. An outgoing detour hugs a bent return conductor.
    # A straight replacement saves length but separates the two paths.
    return_path = [(4, 0), (4, 2), (0, 2), (0, 0)]
    hugging = [(0, 0), (.2, 1.8), (3.8, 1.8), (4, 0)]
    direct = [(0, 0), (4, 0)]
    assert LineString(direct).length < LineString(hugging).length
    assert Polygon(direct + return_path).area > Polygon(hugging + return_path).area


def test_missing_window_keeps_fallback():
    from haslam.stage import feedback

    def unavailable(*args):
        raise ValueError("open loop")

    seed = ({}, "verified")
    saved, rows = feedback.search(seed, None, [], 2, lambda: False, planner=unavailable)
    assert saved is seed
    assert rows[0]["rejection"] == "open loop"


@pytest.mark.parametrize("f", [.25, -.25])
def test_sheet_bounds_series_and_parallel(f):
    # Two unit resistors, 1 A total. Change the first conductance.
    lo, hi = sheet_bounds([1], [f])
    assert lo <= hi
    assert hi == pytest.approx(1 / (1 + f) - 1)
    lo, hi = sheet_bounds([.25], [f])
    assert lo < 1 / (2 + f) - .5 < hi


def test_sheet_bounds_mixed_and_invalid():
    # Equal opposing changes leave parallel conductance unchanged.
    lo, hi = sheet_bounds([.25, .25], [.25, -.25])
    assert lo == 0 < hi
    with pytest.raises(ValueError):
        sheet_bounds([1], [-1])
