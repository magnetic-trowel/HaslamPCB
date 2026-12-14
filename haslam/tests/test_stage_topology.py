# SPDX-License-Identifier: GPL-3.0-or-later
"""Source identity, declared-current paths and optimistic thermal bounds."""

from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from circuit_fixtures import C, D, IC, L, Q, R, board, buck_board
from haslam.circuit.brief import build
from haslam.elastic.stages import whole_cells
from haslam.excite.dc import draws_from, load_currents
from haslam.stage import stage_anchor
from haslam.stage.exposed import enclosed_returns
from haslam.stage.output_capacity import output_targets
from haslam.stage.thermal import cooling_budget


def cells(fps):
    return [s for s in build(board(fps), facts=False)["structures"] if s["kind"] == "commutation_cell"]


def test_driver_bias_and_source_return():
    (c,) = cells(
        [
            L("L1", "22uH", "+5V", "SW"),
            D("D1", "SS14", "+12V", "SW"),
            Q("Q1", "AO3400A", "DRIVE", "SW", "SENSE"),
            R("R1", "2.2", "SENSE", "GND"),
            R("R2", "100k", "DRIVE", "GND"),
            C("C1", "10uF", "+12V", "GND"),
            IC("U1", "MCU", "QFN", [("1", "VDD", "+5V", "power_in"), ("2", "GND", "GND", "power_in")]),
        ]
    )
    assert c["class"] == "boost" and not c.get("controller")
    assert c["members_ref"][stage_anchor(c)] == "Q1"
    assert [c["members_ref"][u] for u in c["series_shunt"]] == ["R1"]


def test_commutation_return_exact():
    (c,) = cells(buck_board() + [C("C22", "1uF", "+12V", "GNDA")])
    assert c["caps"] and all(c["members_ref"][u] != "C22" for u in c["caps"])


def test_one_capacitor_one_pose(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools/research/elastic"))
    from stage_synth import groups_of

    data = [dict(id=ref, controller=ref, caps=["C1"]) for ref in ("U1", "U2")]
    assert len(groups_of(data, {})) == 1
    kept, issues = whole_cells([dict(parts={c["id"]: {}, "C1": {}}, cells=[c["id"]]) for c in data], {})
    assert not kept and len(issues) == 2


def test_supply_budget_and_reference():
    assert not draws_from([("2", "REF", "power_in", "VREF/ILIM")], "REF", {"REF"})
    assert draws_from([("2", "REF", "power_in", "VDD")], "REF", {"REF"})
    plan = NS(loads=[dict(key=k, rail="V") for k in "AB"], feeds={"V": dict(kind="source", rating=2.0)})
    limits = []
    assert load_currents(plan, dict(A=1.0, B=3.0), limits=limits) == [0.5, 1.5]
    assert limits == [dict(rail="V", demand_A=4.0, available_A=2.0, feed_kind="source", factor=0.5)]


def test_cooling_counts_both_faces():
    p = dict(parts={"U": dict(W=0.3)}, area=1000.0, h=10.0)
    r = cooling_budget(p, 10.0)
    assert r["ideal_rise_K"] == pytest.approx(15)
    assert r["equivalent_extra_board_mm2"] == pytest.approx(500)
    assert cooling_budget(dict(p, sinks=[1]))["state"] == "requires_sink_model"


def test_enclosed_return_is_a_question():
    fp = IC("U", "IC", "QFN", [(str(i), str(i), "GND" if i == 0 else "A", "passive") for i in range(5)])
    b = NS(rules=NS(clearance=0.15, via_drill_min=0.3, annular_min=0.15, via_min=0.6))
    for p, (x, y, w, h) in zip(
        fp.pads, [(0, 0, 2, 2), (1.4, 0, 0.3, 2.4), (-1.4, 0, 0.3, 2.4), (0, 1.4, 2.4, 0.3), (0, -1.4, 2.4, 0.3)]
    ):
        p.lx, p.ly, p.size = x, y, (w, h)
        p.x, p.y, p.layers = x, y, ["F.Cu"]

    def ask():
        return enclosed_returns(b, fp, [dict(pad="0", net="GND", footprint_drills=[])], {"GND"})

    (r,) = ask()
    assert not r["authorizes_new_holes"] and r["on_land_area_mm2"] > 0
    fp.pads.pop()
    assert not ask()


def test_source_is_not_a_feedback_pin():
    b = board(buck_board())
    (c,) = cells(b.footprints)
    facts = {"cells": {c["id"]: {"I_out_A": 2.0}}}
    port = dict(layer="F.Cu", current_A=0.1, w_mm=0.15)
    b.stackup = NS(copper=["F.Cu", "In1.Cu", "B.Cu"], cu_thickness=[0.035, 0.018, 0.035])

    def check():
        return output_targets(b, [c], facts, [dict(net="+3V3", port=port)])[0]

    r = check()
    assert r["terminal"] == [["L1.2"]] and not r["meets_full_output"]
    assert r["load_A"] == 2.0 and port["current_A"] == 0.1
    port["layer"] = "In1.Cu"
    assert check()["full_output_width_mm"] > r["full_output_width_mm"]


def test_shared_four_switch_output():
    u = IC("U1", "IC", "QFN", [("1", "VOUT", "V", "power_out"), ("2", "FB", "V", "input")])
    b = board([u])
    data = [
        dict(
            id=k,
            topology="buck_boost_4switch",
            controller=u.uuid,
            loop=[[u.uuid, ["1"]]],
            rail="V",
            **{"class": k},
        )
        for k in ("buck", "boost")
    ]
    facts = {"cells": {k: {"I_out_A": 1.0} for k in ("buck", "boost")}}
    inputs, outputs = output_targets(b, data, facts, [dict(net="V", port=dict(w_mm=0.5, layer="F.Cu"))])
    assert inputs["state"] == "input_leg" and outputs["terminal"] == [["U1.1"]]


def test_legacy_ambiguous_capacitors():
    from haslam.stage.interface import check_references

    refs = [NS(ref=k) for k in ("CL1", "CL2", "CL1")]
    check_references(refs, ["CL2"])
    with pytest.raises(ValueError, match="nonunique"):
        check_references(refs, ["CL1", "CL2"])


def test_ineligible_export_and_port_load():
    from haslam.stage.interface import port_load

    assert port_load(dict(current_A=None, design_current_A=2.2)) == 2.2
    assert port_load(dict(current_A=2.5, design_current_A=1.5)) == 2.5
    kept, issues = whole_cells([dict(parts={"Q1": {}}, cells=["x"], path_screen={"state": "overload"})], {})
    assert not kept and issues


def test_reinforce_requires_resolved_gain_and_no_thermal_regression(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools/research/elastic"))
    from stage_efficiency import dominates
    from stage_accept import check_heat

    def design(loss, amperes=1.0):
        return dict(
            dc_screen={"results": []},
            phase_stress={"results": []},
            output_stress={
                "results": [
                    dict(
                        net="OUT",
                        load_A=amperes,
                        state="nominal",
                        rise_K=2.0,
                        rise_delta_K=0.2,
                        loss_W=loss,
                        loss_delta_W=0.001,
                    )
                ]
            },
            quotes={"buck": dict(quote_W=0.1, L_nH=0.2, R_mohm=1.0)},
        )

    assert dominates(design(0.01), design(0.006))
    assert not dominates(design(0.01), design(0.009))
    assert not dominates(design(0.01), design(0.004, 0.5))
    t = dict(state="estimated", peak_rise_K=9.0, junction_C=64.0, solved_rails=3, excess_K=0.0)
    check_heat(t, dict(t, junction_C=62.0))
    with pytest.raises(ValueError, match="thermal regression"):
        check_heat(t, dict(t, peak_rise_K=10.0))
