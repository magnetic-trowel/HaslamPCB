# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Supply-current terminals and rail-drop references are distinct from feedback pins.

The held-out down1 controller's grounded ON/OFF is a logic input. TI LM2596
rev G pp. 4, 7 (https://www.ti.com/lit/ds/symlink/lm2596.pdf) specifies
5 µA maximum at 0.5 V, unlike the 10.79 mA previously assigned to it.
The converter loss current is an efficiency-based equivalent at the power
return. No bias current model is inferred for logic or feedback inputs.
"""
from types import SimpleNamespace

import numpy as np
import pytest

from circuit_fixtures import C, D, IC, L, board, fp
from haslam.excite import dc


def _port(ref, rail):
    return fp(ref, "Conn_01x02", "Connector:TerminalBlock_1x02",
              [("1", rail, "", "passive"), ("2", "GND", "", "passive")])


@ pytest.mark.parametrize("controller,ctrl_net", [("LM2596T-5", "GND"), ("LM2576-5", "+12V")])
def test_grounded_or_pulled_high_control_carries_no_load_and_drop_starts_at_winding(controller, ctrl_net):
    b = board([
        IC("U8", controller, "Package_TO_SOT_THT:TO-220-5", [
            ("1", "VIN", "+12V", "power_in"), ("2", "OUT", "n37", "output"),
            ("3", "GND", "GND", "power_in"), ("4", "FB", "+5V", "input"),
            ("5", "~{ON}/OFF" if ctrl_net == "GND" else "EN", ctrl_net, "input")]),
        L("L5", "68uH", "+5V", "n37"), C("C3", "47uF", "+12V", "GND"),
        C("C7", "100uF", "+5V", "GND"), D("D9", "SS34", "n37", "GND"),
        _port("J1", "+12V"), _port("J2", "+5V")])
    facts = {"nets": {"+12V": {"V_V": 12.}, "+5V": {"I_A": .6, "V_V": 5., "eta": .9}}}
    _, pl, cv = dc._nominal_plan(b, facts, None)
    inj = dc.planned_injections(b, facts, per_net=True)
    assert "U8.5" not in inj and "U8.4" not in inj
    assert inj["U8.1"] == pytest.approx(-.25 / .9)
    assert inj["U8.3"] == pytest.approx(.25 / .9 - .25)
    assert inj["L5.1"] == pytest.approx(.6)
    assert inj["D9.1"] == pytest.approx(.35)
    assert sum(inj.values()) == pytest.approx(0., abs=1e-10)
    ld, = pl.loads
    assert dc._load_sources(pl, ld) == (["L5.1"], ["U8.3"])
    assert "L5.1" in pl.dc_pads
    # 8 mV on the outgoing trace and 2 mV on the return. The local sense
    # and enable potentials differ deliberately from both power contacts.
    voltage = {"L5.1": .008, "J2.1": 0., "J2.2": .002, "U8.3": 0., "U8.4": .001, "U8.5": .007}
    dummy = dict(net=SimpleNamespace(off={"l": 0}, n_br=0), x=np.zeros(0), sys=SimpleNamespace())
    drop, = dc.observe(pl, cv, voltage, dummy)["drops_signed"]
    assert drop[:2] == ("J2", "+5V") and drop[2] == pytest.approx(.010)


def test_parallel_ground_and_supply_pins_and_unannotated_imports():
    pads = {"X": [("1", "N", "power_in", "PGND"), ("2", "N", "power_in", "VSS"),
                  ("3", "N", "input", "RESET"), ("4", "N", "input", "FB"),
                  ("5", "V", "power_in", "VIN"), ("6", "V", "input", "VSENSE"),
                  ("7", "V", "power_in", "PVIN")],
            "Y": [("1", "N", "", ""), ("2", "N", "", "")]}
    assert dc._path_pads(pads, "X", {"N"}, "ground") == ["X.1", "X.2"]
    assert dc._path_pads(pads, "X", {"V"}, "input") == ["X.5", "X.7"]
    assert dc._path_pads(pads, "Y", {"N"}, "ground") == ["Y.1", "Y.2"]


def test_boost_uses_output_rectifier_not_winding_or_feedback():
    cell = dict(cls="boost", sw="SW", ctrl="U", ind="L", rect="D")
    pads = {"U": [("1", "O", "input", "FB")], "D": [("K", "O", "passive", "K")],
            "L": [("1", "I", "passive", ""), ("2", "SW", "passive", "")]}
    pl = SimpleNamespace(feeds={"O": dict(kind="cell", cell=cell)}, pads=pads)
    assert dc._feed_pads(pl, "O") == ["D.K"]
