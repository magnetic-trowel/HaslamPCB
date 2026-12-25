# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A shunt's amplifier is observed between its two inputs (haslam.excite.observe.kelvin_pairs), not each input against
its ground."""
from types import SimpleNamespace

import pytest

from circuit_fixtures import IC, C, R, board
from haslam.circuit import brief as B
from haslam.excite import models as M
from haslam.excite import observe as O
from haslam.excite import sources as S


def _parts(low_side=False):
    a, b = ("LOAD", "GND") if low_side else ("BUS", "LOAD")
    return [IC("U1", "INA180A1", "Package_TO_SOT_SMD:SOT-23-5",
               [("1", "OUT", "ISENSE", "output"), ("2", "GND", "GND", "power_in"), ("3", "IN+", a, "input"),
                ("4", "IN-", b, "input"), ("5", "VS", "+3V3", "power_in")]),
            R("R1", "0R02", a, b, lib="Resistor_SMD:R_2512_6332Metric"), C("C1", "100nF", "+3V3", "GND"),
            C("C2", "10uF", "BUS", "GND"), R("R2", "10k", "LOAD", "GND")]


def _observers(parts):
    b = board(parts)
    br = B.build(b)
    bd = M.build(b, br)
    return bd, {o.name: o for o in O.observers(bd, br, S.add_all(bd, br)) if o.kind == "victim"}


def test_the_amplifier_is_observed_between_its_two_inputs():
    bd, obs = _observers(_parts())
    sense = [o for n, o in obs.items() if n.startswith("victim:sense")]
    assert [{o.pa, o.pb} for o in sense] == [{"U1.3", "U1.4"}]
    # a pickup common to both inputs is no harm; only what the two differ by is
    J = O.pattern(bd, sense[0], 1e7)
    common = {p: 0.35 for p in ("U1.3", "U1.4")}
    assert abs(O.bilinear(J, common)) < 1e-4 * 0.35
    assert abs(O.bilinear(J, {**common, sense[0].pb: 0.354})) == pytest.approx(0.004, rel=0.01)


def test_a_low_side_shunt_stays_measured_from_ground():
    _, obs = _observers(_parts(low_side=True))
    sense = [o for n, o in obs.items() if n.startswith("victim:sense")]
    assert sense and all(o.pa is None for o in sense)


def _bd(fns, sub="charger"):
    nets = {"U1.1": "VSYS", "U1.7": "SRN", "U1.8": "SRP", "U1.9": "SRP"}
    pads = {}
    for t, n in nets.items():
        pads.setdefault(n, []).append(t)
    return SimpleNamespace(grounds={"GND"}, pads_of=pads, net_of=nets, pin_fn=fns, ic_nodes={"U1": {"g": "U1:g"}},
                           part_kind={"U1": ("ic", sub, "")})


def test_the_pair_is_the_two_sense_inputs_not_a_supply_or_output_pin():
    st = dict(nets=["SRP", "SRN"], shunt="R1")
    bd = _bd({"U1.7": "SRN", "U1.8": "SRP", "U1.9": "VCC"})
    assert O.kelvin_pairs(bd, st) == {"U1": ("U1.8", "U1.7")}
    assert O.kelvin_pairs(_bd({"U1.7": "BAT", "U1.8": "VCC", "U1.9": "VDD"}), st) == {}
    assert O.kelvin_pairs(bd, dict(nets=["SRP", "SRN"])) == {}               # no shunt: two separate victims
    assert O.kelvin_pairs(bd, dict(nets=["SRP", "GND"], shunt="R1")) == {}
