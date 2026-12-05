# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""BUG, low (haslam.excite.dc _chain() / load_currents()): a feed marked flow_external because it is "linear"
between rails of opposite signs (+12V -> -5V; plan() notes it) delivers its current at its own pads and passes
nothing to its input rail (injections()), but _chain() still walks on to that rail, so load_currents() counts the
-5V load on +12V. With 0.9 A on +12V (J1 rated 1 A) and 0.2 A on -5V the +12V total reads 1.1 A and both loads are
scaled by 1 / 1.1, though J1 carries only the 0.9 A."""
from nc_dc_common import DC, GND, build, checked, typical

pads = {"J1": [("1", "+12V", "passive", ""), ("2", "GND", "passive", "")],
        "U1": [("1", "+12V", "power_in", "VIN"), ("2", "-5V", "power_out", "VOUT"), ("3", "GND", "power_in", "GND")],
        "U2": [("1", "+12V", "power_in", "VDD"), ("2", "GND", "power_in", "GND")],
        "U3": [("1", "-5V", "power_in", "VEE"), ("2", "GND", "power_in", "GND")]}
kind = {"J1": ("connector", "power"), "U1": ("ic", "regulator_linear"), "U2": ("ic", "mcu"), "U3": ("ic", "opamp")}
nets = {"+12V": dict(role="rail", volts=12.0, source={"part": "uJ1"}),
        "-5V": dict(role="rail", volts=-5.0, source={"part": "uU1"}), "GND": GND}
pl, P = build(pads, kind, nets, facts={"parts": {"U2": {"I_A": 0.9}, "U3": {"I_A": 0.2}}})
cv = typical(pl, P)
inj = checked(pl, cv)
assert pl.feeds["-5V"].get("flow_external") and pl.feeds["+12V"]["rating"] == 1.0
x = DC.load_currents(pl, cv)
print(f"loads stated 0.900 A (+12V) and 0.200 A (-5V); delivered {x[0]:.4f} and {x[1]:.4f} A (right: 0.9000, 0.2000)")
print(f"J1 delivers {inj['J1.1']:.4f} A against its 1 A rating (right: 0.9000, no limit reached)")
assert abs(x[0] - 0.9 / 1.1) < 1e-12, "the bug is gone"
