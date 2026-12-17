# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy
from types import SimpleNamespace as NS

import pytest

from haslam.stage import phase_capacity as pc


def bridge():
    # Duplicate land primitives for a single numbered pad do not double its current.
    board = NS(
        footprints=[NS(uuid="ic", ref="U", pads=[NS(net="P", number=k) for k in ["1", "2", "2"]])],
        stackup=NS(copper=["F.Cu", "B.Cu"], cu_thickness=[0.035, 0.035]),
    )
    cells = [dict(id="c", kind="commutation_cell", controller="ic", sw_nets=["P"], **{"class": "half_bridge"})]
    facts = {"cells": {"c": {"I_out_A": 1.0}}}
    exits = [dict(net="P", port=dict(layer="F.Cu", current_A=None, w_mm=0.6))]
    return board, cells, facts, exits


def unit_screen(board, fills, exits, flows):
    assert sum(flows.values()) == pytest.approx(exits[0]["port"]["current_A"])
    # Deliberately asymmetric branch. Equal split viable, one extreme overloaded.
    rise = 12 * flows.get("U.1", 0.0) ** 2
    return [dict(net="P", state="nominal", rise_K=rise, over_limit=rise > 10)]


def test_parallel_split_and_monotone_stress_bound(monkeypatch):
    monkeypatch.setattr(pc, "screen", unit_screen)
    b, cells, facts, exits = bridge()
    original = deepcopy(exits)
    normal = pc.stress(b, {}, cells, facts, exits)
    assert normal["state"] == "estimated"
    (row,) = normal["results"]
    assert row["cases"][0]["injection"] == {"U.1": 0.5, "U.2": 0.5}
    assert row["rise_K"] == 3
    worst = pc.stress(b, {}, cells, facts, exits, corners=True)
    assert worst["state"] == "overload"
    assert worst["results"][0]["rise_K"] == 12
    assert exits == original and not worst["capacity_verified"]


def test_externally_unresolved_and_undersized_are_distinct(monkeypatch):
    monkeypatch.setattr(pc, "screen", unit_screen)
    b, cells, facts, exits = bridge()
    assert pc.stress(b, {}, cells, facts, [])["state"] == "unresolved"
    assert pc.stress(b, {}, cells, facts, exits * 2)["state"] == "unresolved"
    assert pc.stress(b, {}, cells * 2, facts, exits)["state"] == "unresolved"
    assert pc.stress(b, {}, cells, {}, exits)["state"] == "unresolved"
    assert pc.stress(b, {}, [], facts, exits)["state"] == "not_applicable"
    exits[0]["port"]["w_mm"] = 0.11
    narrow = pc.stress(b, {}, cells, facts, exits)
    assert narrow["state"] == "overload"
    assert not narrow["results"][0]["meets_full_output"]


def test_keep_higher_boundary_demand_and_separate_discrete_switches(monkeypatch):
    monkeypatch.setattr(pc, "screen", unit_screen)
    b, cells, facts, exits = bridge()
    cells[0]["switches"] = dict(high="ic", low="other")
    exits[0]["port"]["current_A"] = 1.5
    assert pc.stress(b, {}, cells, facts, exits)["state"] == "unresolved"
    b.footprints.append(NS(uuid="other", ref="Q", pads=[NS(net="P", number="3")]))
    summary = pc.stress(b, {}, cells, facts, exits)
    (row,) = summary["results"]
    assert row["terminal"] == [["U.1", "U.2"], ["Q.3"]]
    assert [r["injection"] for r in row["cases"]] == [{"U.1": 0.75, "U.2": 0.75}, {"Q.3": 1.5}]


def test_discrete_leg_does_not_claim_sibling_outputs(monkeypatch):
    monkeypatch.setattr(pc, "screen", unit_screen)
    b, cells, facts, exits = bridge()
    cells[0].pop("sw_nets")
    cells[0].update(sw="P", bridge=dict(sw_nets=["P", "Q", "R"]), switches=dict(high="ic", low="other"))
    b.footprints.append(NS(uuid="other", ref="Q", pads=[NS(net="P", number="3")]))
    result = pc.stress(b, {}, cells, facts, exits)
    assert [r["net"] for r in result["results"]] == ["P"]
    assert result["state"] == "estimated"


def test_land_corners_are_analysis_only(monkeypatch):
    from shapely.geometry import box
    from haslam.route import critical_recheck

    b, cells, facts, exits = bridge()
    fp = b.footprints[0]
    fp.side = "F"
    for i, pad in enumerate(fp.pads):
        pad.uuid, pad.layers, pad.kind, pad.x = str(i), ["F.Cu"], "smd", i
    monkeypatch.setattr(critical_recheck, "pad_poly", lambda f, p, side: box(p.x, 0, p.x + 0.5, 0.25))
    monkeypatch.setattr(pc, "screen", unit_screen)
    (row,) = pc.stress(b, {}, cells, facts, exits, corners=True)["results"]
    assert len(row["cases"]) == 3
    assert row["parallel_lands"]["U.2"] == ["U.stress-land-1", "U.stress-land-2"]
    assert [p.number for p in b.footprints[0].pads] == ["1", "2", "2"]
    fp.pads[2].x = 1
    assert pc._land_views(b, "P", [["U.2"]]) == (b, {})


def test_uncertain_threshold_rechecks_boundary_instead_of_passing(monkeypatch):
    b, cells, facts, exits = bridge()
    steps = []

    def uncertain(board, fills, exits, flows, pitch=0.25):
        steps.append(pitch)
        coarse = pitch == 0.25
        return [
            dict(
                state="nominal",
                nodes=100 if coarse else 350,
                rise_K=9.95 if coarse else 10.2,
                rise_delta_K=0.1,
                over_limit=not coarse,
            )
        ]

    monkeypatch.setattr(pc, "screen", uncertain)
    result = pc.stress(b, {}, cells, facts, exits)
    assert steps == [0.25, 0.125]
    assert result["state"] == "overload"
    assert result["results"][0]["cases"][0]["pitch_mm"] == 0.0625
