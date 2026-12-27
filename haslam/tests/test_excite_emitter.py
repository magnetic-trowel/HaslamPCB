# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The dedicated grounded emitter carries switch current independently of logic ground."""
import pytest

from circuit_fixtures import C, D, IC, L, R, board, fp
from haslam.circuit import brief, roles
from haslam.excite import dc


def _boost(emitter="SwE", net="GND"):
    def port(ref, rail):
        return fp(ref, "Conn_01x02", "Connector:TerminalBlock_1x02",
                  [("1", rail, "", "passive"), ("2", "GND", "", "passive")])
    # Deliberately permute both reference and pin numbers.
    return board([
        IC("U9", "MC34063A", "Package_SO:SOIC-8", [
            ("7", "SwC", "SW", "open_collector"), ("3", emitter, net, "open_emitter"),
            ("6", "TC", "T", "passive"), ("8", "GND", "GND", "power_in"),
            ("1", "FB", "FB", "input"), ("4", "VIN", "BAT+", "power_in")]),
        C("C1", "22uF", "BAT+", "GND"), C("C2", "22uF", "VBUS", "GND"),
        D("D3", "1N5817", "VBUS", "SW"), L("L2", "22uH", "BAT+", "SW"),
        R("R1", "110k", "VBUS", "FB"), R("R2", "15k", "FB", "GND"),
        port("J3", "BAT+"), port("J9", "VBUS")])


def test_boost_dc_ac_and_loop_identify_the_same_power_return():
    b = _boost()
    facts = {"nets": {"BAT+": {"V_V": 3.7}, "VBUS": {"I_A": .2, "V_V": 5., "eta": .9}}}
    br = brief.build(b, facts=facts)
    st, = [s for s in br["structures"] if s.get("kind") == "commutation_cell"]
    assert st["class"] == "boost"
    assert [p for ref, p in st["loop"] if ref == st["controller"]] == [["7"], ["3"]]
    i = dc.planned_injections(b, facts, per_net=True)
    assert i["U9.3"] == pytest.approx(.2*5/(3.7*.9)-.2)
    assert i["U9.7"] == pytest.approx(-i["U9.3"])
    assert not i.get("U9.8")
    bd, plan, _ = dc._nominal_plan(b, facts, br)
    load = next(ld for ld in plan.loads if ld["rail"] == "VBUS")
    assert dc._load_sources(plan, load)[1] == ["U9.3"]
    source, = [s for s in bd.circuit.sources if s.kind == "cell"]
    assert source.b != bd.ic_nodes["U9"]["g"]
    for freq in (100_000, 1_000_000):
        pins = bd.circuit.solve(freq, [source])[source.name]["J"]
        assert abs(pins["U9.7"]) > 0
        assert pins["U9.3"] == pytest.approx(-pins["U9.7"])


def test_no_grounded_emitter_no_switch_ground_override():
    for b in (_boost("SYNC"), _boost(net="E")):
        bd, _, _ = dc._nominal_plan(b, None, None)
        assert not bd.switch_returns
    assert roles.switch_emitter("switch_emitter")
    assert roles.switch_emitter("Switch Emitter")
    assert not any(roles.switch_emitter(fn) for fn in ("EN", "SW_EN", "SWEET", "E", "GND", "SwC", None))
