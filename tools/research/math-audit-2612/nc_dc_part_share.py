# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""BUG (haslam.excite.dc plan(), part_share): a part's stated current is split over its fed rails by supply pads,
and `supply()` falls back to every pad on a rail that has no supply-named pad there. An MCU with VDD on 3V3 and one
signal pin on 5V (a VBUS-detect input) is no load on 5V (draws_from is False, load_current 0), yet 5V takes half of
its stated current: the 3V3 load carries 0.05 A of the 0.1 A the facts state and the other 0.05 A is in no load.
Right: 0.1 A on 3V3 (the comment at the split says so: "an MCU's 3V3 pins carry its current, not its VBUS-detect
pin as well")."""
from nc_dc_common import DC, GND, build, checked, typical

pads = {"J1": [("1", "5V", "passive", ""), ("2", "GND", "passive", "")],
        "U1": [("1", "5V", "power_in", "VIN"), ("2", "3V3", "power_out", "VOUT"), ("3", "GND", "power_in", "GND")],
        "U2": [("1", "3V3", "power_in", "VDD"), ("2", "GND", "power_in", "VSS"), ("3", "5V", "input", "PA9")]}
kind = {"J1": ("connector", "power"), "U1": ("ic", "regulator_linear"), "U2": ("ic", "mcu")}
nets = {"5V": dict(role="rail", volts=5.0, source={"part": "uJ1"}),
        "3V3": dict(role="rail", volts=3.3, source={"part": "uU1"}), "GND": GND}
pl, P = build(pads, kind, nets, facts={"parts": {"U2": {"I_A": 0.1}}})
inj = checked(pl, typical(pl, P))
(ld,) = [l for l in pl.loads if l["ref"] == "U2"]
print("U2 loads:", [(l["rail"], l["part_share"]) for l in pl.loads if l["ref"] == "U2"])
print(f"facts parts.U2.I_A = 0.1 A; U2 draws {-inj['U2.1']:.3f} A on 3V3 (right: 0.100), the input J1 delivers "
      f"{inj['J1.1']:.3f} A (right: 0.100)")
assert abs(-inj["U2.1"] - 0.05) < 1e-12, "the bug is gone"
