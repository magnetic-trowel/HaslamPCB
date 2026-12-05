# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""BUG (haslam.excite.dc _ratio() and injections(), kind "switching"): a switching regulator without a cell model
takes I_out |V_out| / (eta |V_in|) with _mag()'s default of 1.0 for a rail whose voltage is unknown, so a rail of
unknown voltage is priced as a 1 V rail. 12 V -> unknown: 0.098 A in per A out; unknown -> 5 V: 5.88 A in per A
out. The cell path's own rule for the same case (a 4-switch cell in _ratio: `(vo / vi if vo and vi else 1.0) /
eta`) gives 1 / eta = 1.18, which is also what both rails unknown gives here. The external-FET 4-switch branch of
injections() has the same `_mag(pl, r) / (eta * _mag(pl, rin))`."""
from nc_dc_common import DC, GND, build, checked, typical

print("V_in   V_out   I_in per A out   same rule as the cell path")
for vi, vo in ((12.0, 5.0), (12.0, None), (None, 5.0), (None, None)):
    pads = {"J1": [("1", "VIN", "passive", ""), ("2", "GND", "passive", "")],
            "U1": [("1", "VIN", "power_in", "VIN"), ("2", "VO", "power_out", "VOUT"), ("3", "GND", "power_in", "GND")],
            "U2": [("1", "VO", "power_in", "VDD"), ("2", "GND", "power_in", "GND")]}
    kind = {"J1": ("connector", "power"), "U1": ("ic", "regulator_switching"), "U2": ("ic", "mcu")}
    nets = {"VIN": dict(role="rail", volts=vi, source={"part": "uJ1"}),
            "VO": dict(role="rail", volts=vo, source={"part": "uU1"}), "GND": GND}
    pl, P = build(pads, kind, nets, facts={"parts": {"U2": {"I_A": 0.1}}})
    assert pl.feeds["VO"]["kind"] == "switching"
    inj = checked(pl, typical(pl, P))
    right = (vo / vi if vo and vi else 1.0) / DC.ETA[1]
    print(f"{vi!s:6} {vo!s:7} {inj['J1.1'] / 0.1:14.4f}   {right:.4f}")
