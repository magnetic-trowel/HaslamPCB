# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy

import numpy as np
import pytest
from haslam.stage import operating_limits as limits
from haslam.stage import thermal
from haslam.stage.heat_headroom import headroom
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


@pytest.mark.parametrize("kind", ["board", "package"])
def test_incremental_boundary(kind):
    b, plan = fixture()
    plan["injection"] = {}
    for p in plan["parts"].values():
        p.update(W=0.001, limit_C=27.0 if kind == "package" else 125.0)
    scene = thermal.Scene(b, {}, plan, pitch=0.25)
    q = np.zeros_like(scene.q)
    q[0, 10, 10] = 0.01
    p = np.array([0.02, 0.0])
    r = headroom(scene, q, p)
    assert kind == "package" if "package" in r["limiting"] else kind == "board"
    assert headroom(scene, q * 2, p * 2)["additional_W"] == pytest.approx(
        r["additional_W"]
    )
    assert r["additional_W"] > 0
    assert scene.p[0] == 0.001
    with pytest.raises(ValueError):
        headroom(scene, -q, p)


def test_no_allowance_if_background_already_hot():
    b, plan = fixture()
    s = thermal.Scene(b, {}, plan)
    assert headroom(s, np.zeros_like(s.q), s.p)["additional_W"] == 0


def test_missing_intent_returns_actionable_unknown(tmp_path):
    p = tmp_path / "board.kicad_pcb"
    p.write_text("fixture")
    r = limits.run(p)
    assert r["state"] == "unknown" and not r["verified"] and "intent" in r["missing"][0]


def test_tagged_load_optional():
    pytest.importorskip("haslam.stage.contact_stack")
    ch = pytest.importorskip("haslam.stage.contact_heat")
    from haslam.stage.contact_sheet import ContactSheet
    from shapely.geometry import box

    b, plan = fixture()
    b.tracks[0].width = 1.0
    plan["injection"] = {}
    for p in plan["parts"].values():
        p.update(W=0.001, slope=0.0)
    s = thermal.Scene(b, {}, plan, pitch=0.125)
    model = ContactSheet(
        box(2.5, 4.5, 9.5, 5.5),
        [box(x - 0.5, 4.5, x + 0.5, 5.5) for x in (3, 9)],
        layer="F.Cu",
        contact_ids=["a", "b"],
        pitch_mm=0.125,
        thickness_mm=0.035,
    )
    lands = [ch.Land(x, x, x, x, "synthetic") for x in "ab"]
    r, packets = ch.solve_tagged(
        model,
        "F.Cu",
        lands,
        [{"a": 3.0, "b": -3.0}, {"a": -1.0, "b": 1.0}],
        specific=2e-4,
        leads=0.001,
    )
    for f in (0.0, 0.5, 1.0):
        q, p = ch.partition(s, r, packets, fraction=f, weights=[0.75, 0.25])
        result = headroom(s, q, p)
        assert result["pattern_W"] == pytest.approx(r.total_W @ [0.75, 0.25])
        assert result["peak_rise_K"] == pytest.approx(10.0, abs=1e-4)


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
