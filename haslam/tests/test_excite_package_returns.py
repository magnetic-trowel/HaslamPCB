# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""AC package grounds and DC supply returns must identify the same power pins."""
from types import SimpleNamespace as NS

import pytest

from haslam.excite import dc, models


def package(lands):
    board = models.Board(models.Circuit("GND"), "GND", {"GND"}, {"VDD": 3.3}, {}, {}, {})
    pins = [NS(number=str(i), ptype=typ, fn=fn, net="GND") for i, (typ, fn) in enumerate(lands, 1)]
    pins.append(NS(number="P", ptype="power_in", fn="VDD", net="VDD"))
    models._ic(board, "U", None, pins, "", "")
    pads = {"U": [(p.number, p.net, p.ptype, p.fn) for p in pins]}
    returns = dc._path_pads(pads, "U", {"GND"}, "ground")
    leads = [e.pa for e in board.circuit.elems if e.name.endswith(":pkg") and e.a == "GND"]
    assert leads == returns
    return board, returns


def test_grounded_inputs_load_the_die_but_do_not_split_its_package_return():
    bd, returns = package([("input", "~{ON}/OFF"), ("power_in", "PGND"),
                           ("input", "RESET"), ("passive", "GND_SENSE"),
                           ("input", "VSS"), ("", "MODE"), ("power_in", "EN")])
    assert returns == ["U.2", "U.5"]
    assert {e.pa for e in bd.circuit.elems if e.name.endswith(":in")} == {
        "U.1", "U.3", "U.4", "U.6", "U.7"}
    c = bd.circuit
    probe = c.src("test", "GND", bd.ic_nodes["U"]["g"])
    currents = c.solve(150000., [probe])[probe.name]["J"]
    assert abs(currents["U.2"]) == pytest.approx(.5, rel=1e-5)
    assert currents["U.2"] == pytest.approx(currents["U.5"])
    assert abs(currents["U.1"]) < abs(currents["U.2"])*1e-5


def test_missing_metadata_and_missing_return_are_distinct():
    assert package([("", ""), ("passive", "2")])[1] == ["U.1", "U.2"]
    assert package([("power_in", "AGND"), ("passive", "EP"), ("", "")])[1] == ["U.1", "U.2"]
    bd, returns = package([("input", "FB"), ("input", "ENABLE")])
    assert not returns
    assert bd.ic_nodes["U"]["g"] == bd.ground
    assert any("no ground pin" in warning for warning in bd.assumptions)
