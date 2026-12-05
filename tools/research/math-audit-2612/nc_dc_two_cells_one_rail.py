# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""BUG (haslam.excite.dc plan(), feeds): a rail fed by two commutation cells (a two-phase buck: controllers U1 and
U3, inductors L1 and L2, both VIN -> 1V0) gets the first cell only (`next(c for c in cells.values() if c["vout"] ==
r)`). The second cell's parts are cell parts (no loads), it carries no current, and the rail's loads are capped at
the first cell's top current (I_hi): 3 A stated, 2 A + 2 A available, 2 A delivered, all of it through U1."""
from types import SimpleNamespace as NS

from nc_dc_common import DC, GND, build, checked, typical

pads = {"J1": [("1", "VIN", "passive", ""), ("2", "GND", "passive", "")],
        "U1": [("1", "VIN", "power_in", "VIN"), ("2", "SWA", "power_out", "SW"), ("3", "GND", "power_in", "GND")],
        "U3": [("1", "VIN", "power_in", "VIN"), ("2", "SWB", "power_out", "SW"), ("3", "GND", "power_in", "GND")],
        "L1": [("1", "SWA", "passive", ""), ("2", "1V0", "passive", "")],
        "L2": [("1", "SWB", "passive", ""), ("2", "1V0", "passive", "")],
        "U2": [("1", "1V0", "power_in", "VDD"), ("2", "GND", "power_in", "GND")]}
kind = {"J1": ("connector", "power"), "U1": ("ic", "regulator_switching"), "U3": ("ic", "regulator_switching"),
        "L1": ("inductor", None), "L2": ("inductor", None), "U2": ("ic", "fpga")}
nets = {"VIN": dict(role="rail", volts=12.0, source={"part": "uJ1"}), "1V0": dict(role="rail", volts=1.0), "GND": GND,
        "SWA": {}, "SWB": {}}
cells = [dict(id="c1", **{"class": "buck"}, controller="uU1", inductor="uL1", vin="VIN", vout="1V0", sw="SWA"),
         dict(id="c2", **{"class": "buck"}, controller="uU3", inductor="uL2", vin="VIN", vout="1V0", sw="SWB")]
pl, P = build(pads, kind, nets, cells, cellI={"c1": (1.5, 0.3, 2.0), "c2": (1.5, 0.3, 2.0)},
              facts={"nets": {"VIN": {"V_V": 12.0}}, "parts": {"U2": {"I_A": 3.0}}},
              elems=[NS(name=f"{r}:L", kind="L", pa=f"{r}.1", pb=f"{r}.2") for r in ("L1", "L2")])
cv = typical(pl, P, D={"cell:c1": 1 / 12, "cell:c2": 1 / 12})
inj = checked(pl, cv)
f = pl.feeds["1V0"]
print(f"1V0 is fed by {f['cell']['id']} alone, I_hi {f['I_hi']} A (two cells of 2 A each feed it)")
print(f"load U2: stated 3.000 A, delivered {DC.load_currents(pl, cv)[0]:.3f} A (right: 3.000, within 2 x 2 A)")
print(f"phase 1 switch pin U1.2 {inj.get('U1.2', 0.0):.3f} A, phase 2 switch pin U3.2 {inj.get('U3.2', 0.0):.3f} A "
      f"(right: 1.5 A each); the input J1 delivers {inj['J1.1']:.4f} A (right: 3 x 1 / (12 x 0.9) = {3 / 10.8:.4f})")
assert abs(DC.load_currents(pl, cv)[0] - 2.0) < 1e-12 and "U3.2" not in inj, "the bug is gone"
