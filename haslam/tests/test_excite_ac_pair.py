# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent current-divider check of discrete commutation paths."""
import math

import pytest

from haslam.excite import sources
from haslam.excite.circuit import Circuit
from haslam.excite.models import Board, _rl, _rlc


def fixture(top="buck", parallel=False, shunt=False):
    ret = "CS" if shunt else "GND"
    nets = {"QH.1": "BUS", "QH.2": "GH", "QH.3": "SW",
            "QL.1": "SW", "QL.2": "GL", "QL.3": ret}
    pins = ["1", "4"] if parallel else "1"
    if parallel:
        nets.update({"QH.4": "BUS", "QL.4": "SW"})
    loop = [["h", pins], ["h", "3"], ["l", pins], ["l", "3"]]
    cell = {"kind": "commutation_cell", "class": top, "id": "test", "rail": "BUS",
            "sw": "SW", "gnd": "GND", "integrated_switches": False, "loop": loop,
            "switches": {"high": "h", "low": "l"},
            "excite": {"I": 1., "V": 12., "t_sw_ns": 3., "f_sw_Hz": 500e3}}
    brief = {"structures": [cell], "parts": {"h": {"ref": "QH"}, "l": {"ref": "QL"}}, "nets": {}}
    pads = {n: [p for p in nets if nets[p] == n] for n in set(nets.values())}
    c = Circuit("GND")
    bd = Board(c, "GND", {"GND"}, {}, pads, nets, {"QH": ("transistor",), "QL": ("transistor",)})
    c.z("cap", "BUS", "GND", _rlc(.012, .8e-9, 1e-6), "C.1", "C.2", "C")
    c.z("winding", "SW", "GND", _rl(.03, 2e-6), "L.1", "L.2", "L")
    if shunt:
        c.z("R", "CS", "GND", _rl(.015, .5e-9), "R.1", "R.2", "R")
    return bd, brief


@ pytest.mark.parametrize("top", ["buck", "boost", "half_bridge"])
@ pytest.mark.parametrize("parallel", [False, True])
@ pytest.mark.parametrize("shunt", [False, True])
@ pytest.mark.parametrize("ron", [.01, .05, .1])
def test_discrete_channel_against_current_divider(top, parallel, shunt, ron):
    bd, brief = fixture(top, parallel, shunt)
    active, sync = ("QL", "QH") if top == "boost" else ("QH", "QL")
    intent = {"parts": {sync: {"R_on_ohm": ron}}}
    src, = sources.add_all(bd, brief, intent=intent)
    assert "nominal" in bd.assumptions[-1]
    assert sum(e.kind == "sync_on" for e in bd.circuit.elems) == (2 if parallel else 1)
    for f in (1e4, 1e5, 1e6, 1e7, 5e7, 1e8):
        jw = 2j * math.pi * f
        # Independent series/parallel reduction. The shunt is on the
        # driven side for boost and on the rectifying side for buck.
        winding = .03 + jw*2e-6
        bypass = .012 + jw*.8e-9 + 1/(jw*1e-6)
        sense = .015 + jw*.5e-9 if shunt else 0
        partner = ron + jw*1e-9 + (bypass if top == "boost" else sense)
        current = winding / (winding + partner)
        sol = bd.circuit.solve(f)[src.name]
        j = sol["J"]
        # Circuit.solve adds 1 nS per node to stabilize floating nets.
        # The unregularized divider amplifies that difference at resonance.
        assert j[f"{sync}.3"] == pytest.approx(current, abs=1e-7)
        assert j[f"{active}.3"] == pytest.approx(1, abs=1e-7)
        assert j[f"{sync}.1"] == pytest.approx(-current/(2 if parallel else 1), abs=1e-7)
        assert j[f"{active}.1"] == pytest.approx(-1/(2 if parallel else 1), abs=1e-7)
        if parallel:
            for ref in (active, sync):
                assert j[f"{ref}.4"] == pytest.approx(j[f"{ref}.1"], abs=1e-8)
        if shunt:
            assert sol["I"]["R"] == pytest.approx(1 if top == "boost" else current, abs=1e-7)
        assert "QH.2" not in j and "QL.2" not in j


@ pytest.mark.parametrize("case", ["rectifier", "unknown", "missing_pin", "gate", "missing_shunt", "shared"])
def test_no_inferred_conductance_on_incomplete_or_asynchronous_leg(case):
    bd, brief = fixture(shunt=case == "missing_shunt")
    cell = brief["structures"][0]
    if case == "rectifier":
        cell["switches"]["rectifier"] = "d"
    if case == "unknown":
        del cell["switches"]["low"]
    if case == "missing_pin":
        cell["loop"].pop()
    if case == "gate":
        bd.pin_fn["QL.3"] = "GATE"
    if case == "missing_shunt":
        bd.circuit.elems.pop()
    if case == "shared":
        cell["switches"]["low"] = "h"
    sources.add_all(bd, brief)
    assert not any(e.kind == "sync_on" for e in bd.circuit.elems)


def test_priors_and_duplicate_physical_channel():
    bd, brief = fixture()
    brief["structures"].append(dict(brief["structures"][0], id="duplicate"))
    sources.add_all(bd, brief)
    assert "class prior" in bd.assumptions[-1]
    assert sum(e.kind == "sync_on" for e in bd.circuit.elems) == 1


def test_multiple_terminals_both_ends_do_not_duplicate_total_admittance():
    bd, brief = fixture(parallel=True)
    for i, ref in [(1, "QH"), (3, "QL")]:
        brief["structures"][0]["loop"][i][1] = ["3", "5", "3"]
        net = bd.net_of[f"{ref}.3"]
        bd.net_of[f"{ref}.5"] = net
        bd.pads_of[net].append(f"{ref}.5")
    src, = sources.add_all(bd, brief)
    sync = [e for e in bd.circuit.elems if e.kind == "sync_on"]
    assert len(sync) == 4
    w = 2 * math.pi * 1e6
    assert sum(1 / e.z(w) for e in sync) == pytest.approx(1 / (.05 + 1j*w*1e-9))
    j = bd.circuit.solve(1e6)[src.name]["J"]
    assert j["QH.5"] == pytest.approx(.5)
    assert j["QL.5"] == pytest.approx(j["QL.3"])


def test_nonphysical_companion_resistance_rejected():
    bd, brief = fixture()
    with pytest.raises(ValueError, match="must be positive"):
        sources.add_all(bd, brief, intent={"parts": {"QL": {"R_on_ohm": -1.}}})


def test_unresolved_shunt_does_not_turn_boost_rectifier_into_driver():
    bd, brief = fixture("boost", shunt=True)
    bd.circuit.elems.pop()
    src, = sources.add_all(bd, brief)
    assert (src.pa, src.pb) == ("QL.1", "QL.3")
    assert "unresolved" in bd.assumptions[-1]
    assert not any(e.kind == "sync_on" for e in bd.circuit.elems)
