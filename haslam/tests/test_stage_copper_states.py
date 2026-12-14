# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np
import pytest
from haslam.stage.copper_states import StateWindow, solve_states
from shapely.geometry import box
from shapely.ops import unary_union

from haslam import materials


def strip():
    mask = np.ones((4, 13), bool)
    pads = np.zeros((3, *mask.shape), bool)
    for pad, col in zip(pads, [0, 4, 12]):
        pad[:, col] = True
    return mask, pads


def test_series_tap_and_reciprocity():
    mask, pads = strip()
    states = [[2, -1, -1], [1, -1, 0], [1, 0, -1], [-2, 1, 1]]
    f = solve_states(mask, pads, states, 0.035)
    unit = materials.RHO_CU_OHM_MM / 0.035
    # Four parallel rows. First section has one square, second has two.
    np.testing.assert_allclose(f.watts, unit * np.array([6, 1, 3, 6]))
    np.testing.assert_allclose(f.volts[0], unit * np.array([0, -2, -4]))
    np.testing.assert_allclose(f.heat[0], f.heat[3])
    np.testing.assert_allclose(f.heat.sum(axis=(1, 2)), f.watts)
    np.testing.assert_allclose(f.volts[1, 2], f.volts[2, 1])
    np.testing.assert_allclose(
        solve_states(mask, pads, np.array(states) * 2, 0.070).watts, 2 * f.watts
    )
    perm = [2, 0, 1]
    other = solve_states(mask, pads[perm], np.array(states)[:, perm], 0.035)
    np.testing.assert_allclose(other.watts, f.watts)


@pytest.mark.parametrize(
    "rows", [[[1, -1]], [[2, -1, 0]], [[0, 0, 0]], [[np.nan, 0, 0]], []]
)
def test_no_implicit_return(rows):
    with pytest.raises(ValueError):
        solve_states(*strip(), rows, 0.035)


def test_no_shortcuts():
    mask, pads = strip()
    mask[:, 8] = False
    with pytest.raises(ValueError, match="open"):
        solve_states(mask, pads, [[1, 0, -1]], 0.035)
    mask[:, 8] = True
    pads[0, 0, 4] = True
    with pytest.raises(ValueError, match="overlapping"):
        solve_states(mask, pads, [[1, 0, -1]], 0.035)
    pads[0, 0, 4] = False
    pads[0, 0, 7] = True
    with pytest.raises(ValueError, match="disconnected"):
        solve_states(mask, pads, [[1, 0, -1]], 0.035)


@pytest.mark.parametrize("method", ["uniform", "nominal", "envelope"])
def test_both_sides_of_guard(method):
    fixed = box(0, 1, 8, 1.4)
    room = box(0, 0, 8, 3) - box(3.7, 0, 4.3, 3)
    w = StateWindow(
        fixed,
        room,
        [box(0, 1, 0.4, 1.4), box(7.6, 1, 8, 1.4)],
        [[1, -1]],
        pitch=0.1,
        minimum=0.2,
        thickness_mm=0.035,
    )
    p = w.propose(2, method)
    shape = unary_union(p.parts)
    assert len(p.parts) >= 2 and room.covers(shape)
    assert p.area_mm2 == pytest.approx(shape.difference(fixed).area)
    assert 1.8 < p.area_mm2 <= 2
    assert np.all(p.predicted.watts < w.baseline.watts)
    assert w.propose(2, method).parts == p.parts


def test_screen_vetoes():
    from haslam.stage.copper_states import screen_gain

    def checks(power, rise=9):
        return {
            h: {
                "normal": {"mW": p, "mV": 3.0, "rise_K": rise},
                "stress": {"mW": 1.0, "mV": 2.0, "rise_K": 12.0},
            }
            for h, p in zip((0.2, 0.1), power)
        }

    ref = checks([10.0, 10.0])

    def reason(candidate):
        return screen_gain(ref, candidate, rise_limit_K=10.0)

    assert reason(checks([8.0, 8.1])) is None
    assert reason(checks([8.0, 10.1])) == "loss did not improve on every mesh"
    assert reason(checks([8.0, 9.9])) == "mesh sensitive"
    assert reason(checks([8.0, 8.0], 11.0)) == "new thermal violation"
    assert reason(checks([8.0, 8.0], 13.0)) == "worse peak rise_K"
    assert reason(checks([8.0, np.nan])) == "missing or invalid measurement"
    assert reason(checks([8.0])) == "unmatched meshes"
    missing = checks([8.0, 8.0])
    del missing[0.1]["normal"]
    assert reason(missing) == "unmatched states"


def test_explicit_exit_contract():
    from types import SimpleNamespace

    from haslam.stage.copper_topology import Window

    pad = box(0, 1, 0.4, 1.4)
    base = Window(
        box(0, 1, 8, 1.4),
        box(0, 0, 8, 3),
        pad,
        box(7.6, 1, 8, 1.4),
        0.1,
        35,
        1,
        0.2,
        ("rail", "F.Cu"),
    )
    k = ("J", "1")
    with pytest.raises(ValueError, match="missing"):
        StateWindow.from_exit_window(base, {k: pad}, [{k: 1}])
    w = StateWindow.from_exit_window(base, {k: pad}, [{k: 1, None: -1}])
    assert w.thickness == 0.035
    addition = w.propose(2)
    board = SimpleNamespace(stackup=SimpleNamespace(copper=["F.Cu", "B.Cu"]))
    for args in [("other", "F.Cu", 0.2), ("rail", "B.Cu", 0.2), ("rail", "F.Cu", 0.1)]:
        with pytest.raises(ValueError):
            addition.zones(board, *args)


def test_default_uses_whole_legal_region_and_keeps_corridors():
    fixed = box(0, 1, 12, 1.4)
    guard = box(5, 0, 6, 4)
    room = (box(0, 0, 12, 4) - guard).union(box(13, 1, 14, 2))
    w = StateWindow(
        fixed,
        room,
        [box(0, 1, 0.4, 1.4), box(11.6, 1, 12, 1.4)],
        [[2, -2]],
        pitch=0.1,
        minimum=0.2,
        thickness_mm=0.035,
    )
    full = w.propose()
    shape = unary_union(full.parts)
    assert len(full.parts) == 2 and room.covers(shape)
    assert not shape.intersects(guard)
    assert full.area_mm2 > 39
    assert full.predicted.watts[0] < w.propose(4.0).predicted.watts[0]
    with pytest.raises(ValueError, match="resolution"):
        w.trim_trial(full, [0])
    trim = w.trim_trial(full, full.predicted.watts * 0.01)
    assert 0 < trim.area_mm2 < full.area_mm2


def test_stop_requires_all_states_and_observables():
    from copy import deepcopy

    from haslam.stage.copper_states import unresolved_change

    ref = {
        pitch: {"on": {"mW": 1 + delta, "mV": 2 + delta, "rise_K": 9.99 - delta}}
        for pitch, delta in [(0.2, 0.1), (0.1, 0)]
    }

    def acceptable(x):
        return unresolved_change(ref, x, rise_limit_K=10.0)

    assert acceptable(ref)
    trial = deepcopy(ref)
    trial[0.1]["on"]["mW"] += 0.01
    assert acceptable(trial)
    trial[0.1]["on"]["rise_K"] = 10.01
    assert not acceptable(trial)
    trial[0.1]["on"]["rise_K"] = 9.99
    trial[0.1]["on"]["mV"] = 2.5
    assert not acceptable(trial)
    del trial[0.1]["on"]["mV"]
    assert not acceptable(trial)
    assert not acceptable({0.2: ref[0.2]})
