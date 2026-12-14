# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace as NS

import pytest
from shapely.geometry import box, Polygon

from haslam.board import transform
from haslam.board.model import Board, Stackup, Rules, Pad, Footprint, Track
from haslam.elastic.stages import thermal_requests
from haslam.stage import thermal


def fixture():
    def part(ref, x):
        pad = Pad("1", "return", "smd", "rect", (1, 1), 0, 0, 0, x, 5, ["F.Cu"])
        return Footprint(ref, "", "", ref, x, 5, 0, "F", False, pads=[pad])

    b = Board(
        "",
        0,
        footprints=[part("a", 3), part("b", 9)],
        outline=[box(0, 0, 12, 10)],
        stackup=Stackup(["F.Cu", "B.Cu"], [0.035, 0.018], [1.547], [4.2]),
        rules=Rules(clearance=0.15, edge_clearance=0.3, track_min=0.15),
        tracks=[Track("", "return", "F.Cu", 0.5, (3, 5), (9, 5))],
    )
    plan = dict(
        parts={r: dict(W=0.025, slope=0.00005, R=10.0, sink_G=0.0, limit_C=125.0) for r in ("a", "b")},
        unknown=[],
        notes=[],
        ambient=25.0,
        h=12.0,
        area=120.0,
        injection={"a.1": 1.0, "b.1": -1.0},
        sinks=[],
        cells=[dict(id="stage", ret="return", sw="noisy")],
    )
    return b, plan


def test_coupled_hot_watts_and_cross_heating():
    b, p = fixture()
    scene = thermal.Scene(b, {}, p, pitch=0.25)
    all_on = scene.solve()
    assert all_on["state"] == "estimated"
    assert scene.q.sum() == pytest.approx(scene.rows[0]["loss_W"])
    assert all_on["copper_W"] > scene.q.sum() > 0
    assert all_on["package_W"] > 0.05
    assert abs(all_on["energy_residual_W"]) < 1e-7
    scene.q.fill(0.0)
    no_sheet = scene.solve()
    scene.p[1] = scene.s[1] = 0.0
    one = scene.solve()
    assert all_on["junction_C"] > no_sheet["junction_C"] > one["junction_C"]


def test_spreading_uses_connected_increment_and_retains_unsatisfied_demand():
    b, p = fixture()
    t = thermal.evaluate(b, {}, p, pitch=0.25)
    assert not t["verified"] and t["excess_K"] > 0
    (req,) = t["requests"]
    assert req["net"] == "return" and req["layer"] == "F.Cu" and req["thickness_mm"] == 0.035
    area = sum(Polygon(g["outline"], g["holes"]).area for g in req["geometry"])
    assert 0 < req["added_mm2"] < area
    assert req["gain_K"] > 0 and req["remaining_K"] > 0 and not req["target_met"]
    p["cells"][0]["sw"] = "return"
    assert not thermal.evaluate(b, {}, p)["requests"]


def test_no_false_pass_for_empty_or_unstable_screen():
    b, p = fixture()
    p["parts"]["a"]["slope"] = 1.0
    t = thermal.evaluate(b, {}, p)
    assert t["state"] == "runaway" and not t["requests"]
    p.update(parts={}, injection={})
    t = thermal.evaluate(b, {}, p)
    assert t["state"] == "unexcited" and not t["verified"] and not t["requests"]


def test_handoff_tracks_flip_rotation_holes_and_current_pose():
    anchor = NS(x=7, y=4, rot=90, side="B")
    shape = box(1, 2, 8, 6).difference(box(2, 3, 3, 4))
    req = dict(layer="In1.Cu", geometry=thermal._encode(shape, anchor), added_mm2=21.0)
    body = NS(
        stage=dict(thermal=dict(frame="anchor", state="estimated", requests=[req])),
        side="B",
        name="stage",
        place=lambda g: transform.place_geom(g, anchor.x, anchor.y, 90, "B"),
    )
    design = NS(bodies=[body], flip_layer=lambda l: transform.flip_layer(l, 4))
    (moved,) = thermal_requests(design)
    assert moved["layer"] == "In2.Cu" and moved["geometry"][0].symmetric_difference(shape).area < 1e-9
    anchor.x += 1
    assert next(thermal_requests(design))["geometry"][0].bounds[0] == pytest.approx(2.0)
    assert req["layer"] == "In1.Cu"


def test_explicit_part_heat_replaces_prior():
    b, _ = fixture()
    p = thermal.package_plan(b, {"parts": {"a": {"P_sustained_W": 0.065}}})
    assert p["parts"]["a"]["W"] == pytest.approx(0.065)
    assert p["parts"]["a"]["slope"] == 0.0
