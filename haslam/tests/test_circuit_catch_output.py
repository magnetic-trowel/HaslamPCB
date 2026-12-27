# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A switching regulator's OUT can feed either an LC filter or a freewheel path.

Held-out down1 originally returned no cells. Its anonymous winding terminal
gave only weak evidence from D1. Both the source and stripped layouts now
return one buck with U1, L1, D1, C1, C2 and upper sense resistor R1. This
is recognition evidence only. The unvalued capacitors and trimmer do not
provide the component data needed to verify operating performance.
"""

import pytest
from circuit_fixtures import C, D, IC, L, R, board, fp
from haslam.stage.dispatch import recognize


def fixture(*, controller="LM2596T-5", direct=False, feedback="sense", diode="forward",
            missing=None, extra=False, bypass=False, drive_type="output"):
    parts = [
        IC("U8", controller, "Package_TO_SOT_THT:TO-220-5", [
            ("1", "VIN", "source", "power_in"), ("2", "OUT", "n37", drive_type),
            ("3", "GND", "GND", "power_in"), ("4", "FB", "load" if direct else feedback, "input")]),
        L("L5", "68uH", "load", "n37"), C("C3", "~", "source", "GND"),
        C("C7", "~", "load", "GND")]
    if diode == "unnamed":
        parts.append(fp("D9", "SS34", "Diode_SMD:D_SMA",
                        [("1", "n37", "", "passive"), ("2", "GND", "", "passive")]))
    else:
        terminals = ("n37", "GND") if diode == "forward" else ("GND", "n37")
        parts.append(D("D9", "SS34", *terminals))
    if not direct:
        parts.extend([R("R4", "1k", "load", "sense"), R("R5", "3k", "sense", "GND")])
    if extra:
        parts.append(R("R6", "2k", "n37", "GND"))
    if bypass:
        parts.append(C("C8", "1uF", "n37", "GND"))
    return board([p for p in parts if p.ref != missing])


@ pytest.mark.parametrize("controller,direct", [("LM2596T-5", False), ("LM2576-5", True)])
def test_anonymous_node_with_catch_and_sensed_winding(controller, direct):
    cell, = recognize(fixture(controller=controller, direct=direct))
    assert cell["topology"] == "buck" and cell["reason"] is None
    assert cell["nets"] == dict(vin="source", vout="load", sw="n37", gnd="GND")
    roles = cell["roles"]
    assert roles["controller"] == ["U8"] and roles["inductor"] == ["L5"]
    assert roles["input_caps"] == ["C3"] and roles["output_caps"] == ["C7"]
    assert "D9" in roles["switches"]
    if not direct:
        assert "R4" in roles["feedback"]


@ pytest.mark.parametrize("change", [
    dict(controller="LM317"), dict(diode="reverse"), dict(diode="unnamed"),
    dict(feedback="unrelated"), dict(missing="R4"), dict(missing="D9"),
    dict(missing="C3"), dict(missing="C7"), dict(extra=True), dict(bypass=True),
    dict(drive_type="input"),
])
def test_filters_clamps_and_ambiguous_outputs_do_not_prove_switching(change):
    assert recognize(fixture(**change)) == []
