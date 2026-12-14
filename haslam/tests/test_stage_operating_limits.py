# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy

import pytest
from haslam.stage import operating_limits as limits
from haslam.stage import thermal
from test_stage_thermal import fixture


def sample(x):
    return {"state": "within_model" if x <= 3.123 else "exceeds"}


def test_bracket_is_replayed_and_requested_point_preserved():
    r = limits.boundary(sample, 0, 5, 4, 0.005)
    assert r["limit"] <= 3.123 < r["bracket"][1] <= r["limit"] + 0.005
    assert r["at_request"]["state"] == "exceeds"
    assert r["next_point"]["state"] == "exceeds"
    assert r["edge"]["state"] == "within_model"


@pytest.mark.parametrize("state", ["unknown", "exceeds", "within_model"])
def test_no_false_ceiling(state):
    r = limits.boundary(lambda _: {"state": state}, 0, 1, 0.75, 0.01)
    assert r["limit"] is None


def test_holes_and_narrow_ccm_window():
    r = limits.boundary(
        lambda x: {"state": "unknown"} if x == 1 else sample(x), 0, 4, 4, 0.01
    )
    assert r["state"] == "disconnected_or_unknown" and r["limit"] is None
    r = limits.boundary(
        lambda x: {"state": "unknown"} if x < 3.05 else sample(x), 0, 8, 7, 0.01
    )
    assert 3.05 <= r["limit"] <= 3.123


@pytest.mark.parametrize("x", [False, float("nan"), float("inf"), "3"])
def test_invalid_numbers(x):
    with pytest.raises(ValueError):
        limits.boundary(sample, 0, 5, x, 0.1)


def test_copper_screen_uses_worst_of_via_and_trace():
    rows = [
        {"net": "a", "state": "nominal", "drop_mV": 2, "rise_K": 40.0},
        {
            "net": "b",
            "state": "nominal",
            "max_via_util": 4.0,
            "rise_K": 1.0,
            "drop_mV": 1,
        },
    ]
    r = limits.copper_limits(rows)
    assert r["by_net"]["a"]["scale"] == 0.5
    assert r["by_net"]["b"]["scale"] == 0.25
    assert limits.copper_limits([])["state"] == "unknown"


def test_fixed_ambient_rebuild_and_no_mutation():
    b, plan = fixture()
    initial = deepcopy(plan)
    scene = thermal.Scene(b, {}, plan, pitch=0.25)
    result = limits.fixed(scene, 100.0, [-10.0, 140.0])
    assert plan == initial
    left, right = result["ambient_C"]["bracket"]
    for t in (left, right):
        trial = thermal.Scene(b, {}, limits.at_ambient(plan, t), pitch=0.25)
        assert (trial.solve()["junction_C"] <= 125) == (t == left)
    assert right - left <= 0.25


def test_missing_intent_returns_actionable_unknown(tmp_path):
    p = tmp_path / "board.kicad_pcb"
    p.write_text("fixture")
    r = limits.run(p)
    assert r["state"] == "unknown" and not r["verified"] and "intent" in r["missing"][0]
    assert r["state"] != "internal_error"


@pytest.mark.parametrize("kind", ["buck", "boost"])
@pytest.mark.parametrize("i", [0.4, 3.0])
def test_ideal_current_ceiling_inverts_cooling_floor(kind, i):
    from haslam.stage.cycle_export import cooling_floor

    plan = {
        "ambient": 25.0,
        "area": 2300.0,
        "h": 10.0,
        "parts": {k: {"source": "model", "W": 0.1} for k in "abc"},
    }
    vi, vo = (12.0, 5.0) if kind == "buck" else (5.0, 12.0)
    op = {"I": i, "V_in": vi, "V_out": vo, "f": 200000.0}
    dev = {
        "ctrl": "a",
        "ind": "b",
        "rect": "c",
        "alpha": 0.003,
        "ron": 0.07,
        "ron_sync": 0.07,
        "dcr": 0.09,
        "vf": 0.4,
    }
    b = limits.ideal_bound(plan, kind, op, dev, 10.0)
    current = b["ideal_upper_bound_A"]
    assert cooling_floor(plan, kind, dict(op, I=current), dev)[
        "ideal_rise_K"
    ] == pytest.approx(10.0)
    assert not b["verified"]


def test_mesh_disagreement_and_dc_veto():
    def row(pitch, bracket):
        return {
            "output_A": {"edge": {"actual_pitch_mm": pitch}, "bracket": bracket},
            "mean_paths": {"thermal_edge": {"state": "within_model"}},
        }

    a, b = row(0.3, [1.0, 1.01]), row(0.15, [1.04, 1.05])
    assert limits.compare_meshes(a, b)["state"] == "mesh_sensitive"
    assert limits.compare_meshes(a, a)["state"] == "unresolved"
    b["mean_paths"]["thermal_edge"]["state"] = "exceeds"
    assert "veto" in limits.compare_meshes(a, b)["state"]


def test_ambient_limit_never_substitutes_for_a_rating(tmp_path):
    board = tmp_path / "test.kicad_pcb"
    board.write_text("input")
    r = limits.run(board)
    assert not r["summary"]["verified"]
    assert r["summary"]["state"] == "unknown"
    assert r["summary"]["blockers"]


def _intent(tmp_path):
    board = tmp_path / "b.kicad_pcb"
    board.write_text("board")
    (tmp_path / "b.haslam_intent.json").write_text('{"cells": {"c": {"I_out_A": 1}}}')
    return board


def test_model_errors_are_missing_inputs(tmp_path, monkeypatch):
    def unsupported(*a, **kw):
        raise ValueError("no supported converter")

    monkeypatch.setattr(limits, "assess", unsupported)
    monkeypatch.setattr("haslam.board.kicad_file.load", lambda p: None)
    r = limits.run(_intent(tmp_path))
    assert r["state"] == "unknown" and "no supported converter" in r["missing"][0]


def test_a_bug_is_an_internal_error_not_a_missing_input(tmp_path, monkeypatch):
    def bug(*a, **kw):
        return None + 1

    monkeypatch.setattr(limits, "assess", bug)
    monkeypatch.setattr("haslam.board.kicad_file.load", lambda p: None)
    r = limits.run(_intent(tmp_path))
    assert r["state"] == "internal_error" and r["error"]["type"] == "TypeError"
    assert "missing" not in r and r["summary"]["error"]["type"] == "TypeError"


def test_ambient_span_from_part_limits_and_ambient():
    plan = {"ambient": 30.0, "parts": {"U1": {"limit_C": 125.0}, "C1": {"limit_C": 105.0}}}
    span, basis = limits.ambient_span(plan, {"requirements": {"thermal": {"T_amb_C": [-20, 60]}}})
    assert span == [-20.0, 105.0] and "C1" in basis
    span, _ = limits.ambient_span({"ambient": 30.0, "parts": {}}, {})
    from haslam.stage.thermal import environment_priors
    assert span == [min(environment_priors({})["T_amb_C"].lo, 30.0), environment_priors({})["T_amb_C"].hi]
