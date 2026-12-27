# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""An inferred series feed must not inject current into the boost winding."""

import pytest

from circuit_fixtures import C, D, IC, L, R, board, fp
from haslam.circuit import brief as B
from haslam.excite import dc


def port(ref, rail):
    return fp(ref, "Conn_01x02", "Connector:TerminalBlock_1x02",
              [("1", rail, "", "passive"), ("2", "GND", "", "passive")])


def fixture(*inputs):
    b = board([
        IC("U4", "MT3608", "Package_TO_SOT_SMD:SOT-23-6", [
            ("1", "SW", "SW", "output"), ("2", "GND", "GND", "power_in"),
            ("3", "FB", "FB", "input"), ("4", "EN", "BAT+", "input"),
            ("5", "VIN", "BAT+", "power_in")]),
        C("C1", "22uF", "BAT+", "GND"), C("C2", "22uF", "VBUS", "GND"),
        D("D3", "1N5817", "VBUS", "SW"), L("L2", "22uH", "BAT+", "SW"),
        R("R1", "110k", "VBUS", "FB"), R("R2", "15k", "FB", "GND"),
        port("J9", "VBUS"), *(port(ref, "BAT+") for ref in inputs)])
    br = B.build(b)
    # Reproduce the upstream undirected source attribution even if the
    # circuit brief later learns to distinguish winding directions itself.
    winding = next(uid for uid, part in br["parts"].items() if part["ref"] == "L2")
    br["nets"]["BAT+"]["source"] = dict(kind="converter", switch_node="SW", part=winding, ref="L2")
    return b, br


def test_boost_winding_and_both_connectors_are_individually_balanced():
    b, br = fixture("J3")
    _, pl, _ = dc._nominal_plan(b, {}, br)
    assert pl.feeds["BAT+"]["ref"] == "J3"
    assert any("boost input assumed at J3" in n for n in pl.notes)
    boundaries = set()
    i = dc.planned_injections(b, {}, brief=br, per_net=True, boundaries=boundaries)
    assert not boundaries
    assert i["J3.1"] > -i["J9.1"] > 0
    assert i["L2.1"] == pytest.approx(-i["J3.1"])
    assert i["D3.1"] == pytest.approx(-i["J9.1"])
    for ref in ("J3", "J9", "D3", "L2"):
        assert i[ref+".1"] == pytest.approx(-i[ref+".2"])


def test_average_current_follows_stated_power_balance():
    b, _ = fixture("J3")
    facts = {"nets":{"BAT+":{"V_V":3.7},"VBUS":{"I_A":.2,"V_V":5.,"eta":.9}}}
    i = dc.planned_injections(b, facts, per_net=True)
    assert i["J9.1"] == pytest.approx(-.2)
    assert i["J3.1"] == pytest.approx(.2*5/(.9*3.7))
    assert i["U4.1"] == pytest.approx(-(i["J3.1"]-.2))


@ pytest.mark.parametrize("inputs", [(), ("J3", "J4")])
def test_ambiguous_or_missing_source_is_unresolved(inputs):
    b, br = fixture(*inputs)
    _, pl, _ = dc._nominal_plan(b, {}, br)
    assert "BAT+" not in pl.feeds
    assert any("input path unresolved" in n for n in pl.notes)
    boundaries = set()
    dc.planned_injections(b, {}, brief=br, per_net=True, boundaries=boundaries)
    assert boundaries == {"L2.1"}
    if inputs:
        _, pl, _ = dc._nominal_plan(b, {"nets":{"BAT+":{"source":"J4"}}}, br)
        assert pl.feeds["BAT+"]["ref"] == "J4"
    with pytest.raises(ValueError, match="boost winding"):
        dc.planned_injections(b, {"nets":{"BAT+":{"source":"L2"}}}, brief=br)
