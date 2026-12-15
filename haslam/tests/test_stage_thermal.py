# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace as NS

import math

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


def test_conductive_sink_without_temperature_is_a_missing_input():
    b, p = fixture()
    p["sinks"] = [dict(side="bottom", region="board", theta_C_W=2.0)]
    p["vals"] = {("heat:sink0", "G_W_K"): 0.5}
    with pytest.raises(thermal.MissingInput, match="T_C"):
        thermal.Scene(b, {}, p, pitch=0.25)
    p["sinks"][0]["T_C"] = 40.0
    assert thermal.Scene(b, {}, p, pitch=0.25).temps == [15.0]
    # surface cooling over a region (forced air) is at the ambient air's temperature
    p["sinks"] = [dict(side="top", region="board", h_W_m2K=30.0)]
    p["vals"] = {("heat:sink0", "h_W_m2K"): 30.0}
    assert thermal.Scene(b, {}, p, pitch=0.25).temps == [0.0]


def test_switch_resistance_is_each_switch_own():
    from haslam.physics.priors import R_ON_DISCRETE_OHM
    ctx = NS(text=lambda u: "", value=lambda u: None)
    params = {("heat:U1", "R_on_ohm"): NS(typ=.05, lo=.04, hi=.06, source="part_table", basis="table")}
    kw = dict(ctrl="U1", params=params, corner={}, ctx=ctx)
    assert thermal.switch_resistance("U1", "u1", facts={}, **kw)[:4] == (.05, .04, .06, "part_table")
    fet = thermal.switch_resistance("Q1", "", facts={}, **kw)
    assert fet[:3] == R_ON_DISCRETE_OHM and fet[3] == "prior"
    stated = thermal.switch_resistance("Q1", "", facts={"parts": {"Q1": {"R_on_ohm": .007}}}, **kw)
    assert stated[:4] == (.007, .007, .007, "intent")


def test_duty_from_the_rails_else_labelled():
    nets = {"IN": {"volts": 12.0}, "OUT": {"volts": 3.0}}
    cell = dict(id="c", vin="IN", vout="OUT", topology="buck")
    assert thermal.cell_duty(cell, {}, nets) == (pytest.approx(.25), None)
    assert thermal.cell_duty(cell, {"D": .4}, nets) == (.4, None)
    d, row = thermal.cell_duty(dict(cell, vout="X"), {}, nets)
    assert row["source"] == "prior" and row["interval"] == [0.0, 1.0] and row["fact"] == "cells.c.V_out_V"


def test_junction_limit_class_prior_is_labelled():
    ctx = NS(text=lambda u: "", value=lambda u: None)
    t, row = thermal.junction_limit("C1", "", "capacitor", {}, ctx)
    assert t == thermal.heat.T_MAX["capacitor"] and row["source"] == "prior"
    t, row = thermal.junction_limit("F1", "", "fuse", {}, ctx)
    assert t == min(thermal.heat.T_MAX.values()) and "no class rating" in row["basis"]
    assert thermal.junction_limit("C1", "", "capacitor", {"parts": {"C1": {"T_j_max_C": 85}}}, ctx) == (85.0, None)


def test_mesh_refines_to_convergence():
    b, p = fixture()
    t = thermal.evaluate(b, {}, p, pitch=0.5, requests=False)
    mesh = t["mesh"]
    assert mesh["state"] == "converged" and mesh["history"][-1]["delta_K"] <= thermal.MESH_TOL_K
    assert len(mesh["history"]) >= 2 and t["pitch_mm"] == mesh["history"][-1]["pitch_mm"]


def test_a_finer_level_that_runs_out_of_memory_keeps_the_solved_one(monkeypatch):
    b, p = fixture()
    real = thermal.Scene.solve

    def solve(self, *a, **k):
        if self.grid.pitch < 0.5:
            raise MemoryError
        return real(self, *a, **k)
    monkeypatch.setattr(thermal.Scene, "solve", solve)
    t = thermal.evaluate(b, {}, p, pitch=0.5, requests=False)
    mesh = t["mesh"]
    assert mesh["state"] == "memory_bound" and t["state"] == "estimated" and t["pitch_mm"] == 0.5
    assert "ran out of memory" in mesh["history"][-1]["note"]
    monkeypatch.setattr(thermal.Scene, "solve", lambda self, *a, **k: (_ for _ in ()).throw(MemoryError()))
    with pytest.raises(MemoryError):
        thermal.evaluate(b, {}, p, pitch=0.5, requests=False)


def test_mesh_coarsens_only_for_memory_and_says_so(monkeypatch):
    from haslam.physics import memory
    b, p = fixture()
    fine = thermal.grid_bytes(math.ceil(12 / 0.25) * math.ceil(10 / 0.25) * 2, 2)
    monkeypatch.setattr(memory, "plan_bytes", lambda: fine * 1.01)
    t = thermal.evaluate(b, {}, p, pitch=0.5, requests=False)
    assert t["mesh"]["state"] == "memory_bound" and t["pitch_mm"] >= 0.25
    assert "GB" in (t["mesh"]["history"][-1].get("note") or t.get("mesh_coarsened", {}).get("reason", ""))
    g = thermal.Grid(b, {}, 0.1)
    assert g.coarsened and g.coarsened["requested_mm"] == 0.1 and g.pitch > 0.1
