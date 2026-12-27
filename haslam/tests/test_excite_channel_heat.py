# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""One thermal charge per physical switching channel and excitation."""
from types import SimpleNamespace

import pytest

from haslam.excite import dc, heat, wideband
from haslam.excite.circuit import Circuit
from haslam.excite.models import _rl


def fixture(top="buck", integrated=False):
    dcp = dc.Plan()
    dcp.volts = {"VIN": 12., "OUT": 24. if top == "boost" else 5.}
    main, partner = ("U", "U") if integrated else ("Q", "F")
    high, low = (partner, main) if top == "boost" else (main, partner)
    cell = dict(id="a", cls=top, src="cell:a", vin="VIN", vout="OUT", sw="SW",
                ctrl="U", high=high, low=low, rect=None)
    dcp.feeds = {"OUT": dict(kind="cell", cell=cell, ref="U")}
    c = Circuit("GND")
    bd = SimpleNamespace(part_kind={}, circuit=c)
    s = c.src("cell:a", "VIN", "SW", kind="cell", sw="SW")
    c.z(partner+":sync", "SW", "GND", _rl(.06, 1e-9), kind="sync_on")
    c.z(partner+":sync:2", "SW2", "GND", _rl(.06, 1e-9), kind="sync_on")
    c.z(partner+":01", "SW", "GND", _rl(.01, 1e-9), kind="Q_cell")
    return bd, dcp, s


@ pytest.mark.parametrize("top", ["buck", "boost"])
@ pytest.mark.parametrize("integrated", [True, False])
def test_separate_resistances_and_temperature_sensitivities(top, integrated):
    bd, dcp, s = fixture(top, integrated)
    cv = {s.name: dict(I_A=2., D=.3, V_V=12., f_sw_Hz=0., R_on_ohm=.02, R_sync_ohm=.06)}
    sensitivities = {}
    watts = heat.part_heat(bd, dcp, cv, {}, {}, tsens=sensitivities)
    expected = {"Q": 4*.3*.02, "F": 4*.7*.06}
    if integrated:
        expected = {"U": sum(expected.values())}
    assert watts == pytest.approx(expected)
    assert {ref: v[0][0] for ref, v in sensitivities.items()} == pytest.approx(expected)


def test_own_channel_excluded_once_without_losing_other_heat():
    bd, dcp, s = fixture()
    other = bd.circuit.src("cell:b", "VIN", "SW2", kind="cell", sw="SW2")
    ac, extra = {}, {}
    own = wideband._accounted_channels(bd, dcp, {}, s)
    assert own == {"F:sync"}
    # A second source induces heat in this same switch. The model lacks
    # the second source's conduction ledger, so its entire power stays.
    cross = wideband._accounted_channels(bd, dcp, {}, other)
    assert not cross
    # A unipolar 2 A pulse gives 4 D(1-D) R watts in AC harmonics.
    harmonic = 4*.3*.7*.06
    wideband._collect_part_watts(ac, extra, {"F:sync": harmonic, "F:01": .003, "C1": .004}, own, 0, 1)
    wideband._collect_part_watts(ac, extra, {"F:sync": .002, "F:sync:2": .001}, cross, 0, 1)
    assert ac["F:sync"][0] == pytest.approx(harmonic + .002)
    cv = {s.name: dict(I_A=2., D=.3, V_V=12., f_sw_Hz=0., R_sync_ohm=.06)}
    heat_vals = {("heat:U", "R_on_ohm"): .02}
    watts = heat.part_heat(bd, dcp, cv, heat_vals, {}, {ref: v[0] for ref, v in extra.items()})
    assert watts == pytest.approx({"Q": .024, "F": .168 + .006, "C1": .004})


def test_unpriced_bridge_retains_its_ac_channel():
    bd, dcp, s = fixture(integrated=True)
    dcp.feeds.clear()
    dcp.bridge_legs = {s.name: ("U", "VIN")}
    assert not wideband._accounted_channels(bd, dcp, {}, s)
    assert wideband._accounted_channels(bd, dcp, {s.name: {"R_path": object()}}, s) == {"U:sync"}


def test_asynchronous_drive_does_not_own_synchronous_conduction():
    bd, dcp, s = fixture()
    dcp.feeds["OUT"]["cell"]["rect"] = "D"
    assert not wideband._accounted_channels(bd, dcp, {}, s)
