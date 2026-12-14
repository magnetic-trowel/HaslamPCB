# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace

import numpy as np
import pytest

from haslam.em.mesh import Layer, Mesh
from haslam.stage.electrical_moves import (
    LoopScreen, Prediction, calibrated_loss, fit_scales, loop_priority, order,
    sheet_bounds, sheet_change,
)


def snapshot():
    m = Mesh(5, -3, 6, 6, .25, [Layer("F.Cu", 1, .035), Layer("B.Cu", 0, .035)])
    m.lab[1, 1:4, 1:4] = 0
    grad = np.full(m.lab.shape, -2e-6)
    grad[1, 1, 1] = np.nan
    return LoopScreen(SimpleNamespace(m=m, op_point={"I_A": 1}), {"maps": {"loss": grad}})


def test_signed_area_and_origin():
    screen = snapshot()
    c = screen.pixel("B.Cu", 6.125, -2.375)
    assert c == (1, 2, 4)
    with pytest.raises(ValueError):
        screen.pixel("B.Cu", 4.99, -2)
    changes = {c: 0, (1, 3, 1): -1}
    raw = screen.score(changes)
    assert raw.valid and raw.delta == {"loss": 0}
    assert raw.units == {"loss": "W"}
    assert raw.gained_mm2 == raw.lost_mm2 == .0625
    p = calibrated_loss(screen, changes, {"add": .5, "remove": 2})
    assert p.delta["loss"] == pytest.approx(3e-6)
    assert not calibrated_loss(screen, changes, {}).valid


@pytest.mark.parametrize("edits", [
    {(1, 1, 1): -1}, {(0, 1, 1): 0}, {(1, 2, 4): 1},
    {(1, j, 2): -1 for j in range(1, 4)}, {},
])
def test_unknown_is_not_free(edits):
    p = snapshot().score(edits)
    assert not p.valid and not p.delta and p.reasons


def test_topology():
    screen = snapshot()
    for reason in ["via", "terminal", "exit", "source"]:
        assert not screen.score({(1, 2, 4): 0}, changed=(reason,)).valid


def test_sheet_fixed_current_central_difference():
    # Two parallel conductances, fixed 3 A, perturb one by +/- epsilon.
    p = sheet_change([2., 1.], [1., 0.], current_A=3)
    h = 1e-5
    slope = (9/(3+2*h) - 9/(3-2*h))/(2*h)
    assert p.delta["sheet"] == pytest.approx(slope)
    assert p.delta["drop"] == pytest.approx(slope/3)
    assert not sheet_change([1.], [-1.]).valid
    assert not sheet_change([np.nan], [0.]).valid


def test_calibration_and_order():
    assert fit_scales([("add", -1, -.25), ("add", -2, -.5), ("remove", 0, 4)], .01) == {"add": .25}
    rows = [(0, 1, 1), (1, 2, 3), (2, 3, 2)]
    def predict(k):
        return Prediction({"loss": -k}, 1, 0) if k else Prediction({}, 0, 0)
    assert order(rows, predict, "loss") == [2, 1, 0]
    assert order(rows, predict, "loss", policy="loss") == [1, 2, 0]
    assert order(rows, predict, "loss", policy="distance") == [0, 1, 2]
    assert order(rows, predict, "loss", policy="uniform") == order(rows, predict, "loss", policy="uniform")


def test_changed_attachment_and_disjoint_islands():
    s = snapshot()
    assert not s.score({(1, 2, 4): 0, (1, 2, 3): -1}).valid
    s.lab[1, 2, 5] = 0
    p = s.score({(1, 2, 4): 0})
    assert "component count changed" in p.reasons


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


def test_loop_priority_preserves_dc_order_inside_resolution():
    moves = [None, 2e-11, 2e-6, -1e-9, -4e-6, -3e-11]
    assert sorted(moves, key=lambda d: loop_priority(d, 1e-9)) == [
        -4e-6, None, 2e-11, -1e-9, -3e-11, 2e-6]
    with pytest.raises(ValueError):
        loop_priority(1, -1)
