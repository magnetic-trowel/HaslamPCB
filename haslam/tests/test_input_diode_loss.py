# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A reverse-polarity diode or FET between an input connector and its rail: it carries the rail's current, its drop lowers the rail and heats it, once.

    J1 -> VJ (no rail of its own) -> D5 -> +12V -> U1 (LDO) -> +5V -> J2"""
import pytest

from circuit_fixtures import C, D, IC, Q, R, board, fp
from haslam.circuit import brief as B
from haslam.excite import dc as DC, heat as H, models as M, sources as S
from haslam.excite.evaluate import ledger_for

JACK, SMA = "Connector_BarrelJack:BarrelJack_Horizontal", "Diode_SMD:D_SMA"


def _two(ref, value, a, b, lib):
    return fp(ref, value, lib, [("1", a, "", "passive"), ("2", b, "", "passive")])


def _parts(*path, rail="+12V", jack="VJ"):
    """The series parts of the path, then the regulator and its 0.2 A load at J2."""
    return [_two("J1", "DC jack", jack, "GND", JACK), *path, C("C1", "10uF", rail, "GND"),
            IC("U1", "LM7805", "Package_TO_SOT_SMD:TO-252-2", [("1", "VI", rail, "power_in"), ("2", "GND", "GND", "power_in"), ("3", "VO", "+5V", "power_out")]),
            C("C2", "10uF", "+5V", "GND"), _two("J2", "Out", "+5V", "GND", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical")]


def _plan(parts, **nets):
    intent = dict(parts=dict(J2=dict(I_A=.2)), nets=nets)
    b = board(parts)
    br = B.build(b, facts=intent)
    bd = M.build(b, br)
    srcs = S.add_all(bd, br)
    P, _ = ledger_for(bd, br, srcs, intent)
    pl = DC.plan(b, br, bd, P, srcs, intent)
    cv, lost = DC._typical(pl, srcs, P), []
    inj = DC.injections(pl, cv, lost)
    assert not DC.imbalance(pl, inj, lost)
    amps = H.rectified_A(bd, pl, cv)
    ps = H.params(bd, pl, P, intent, {f.ref: f"{f.value} {f.lib_id}" for f in b.footprints}, amps, {f.ref: f.fields for f in b.footprints})
    val = {(p.subject, p.name): p.typ for p in ps}
    return pl, inj, amps, val, H.part_heat(bd, pl, cv, val, inj)


D5 = D("D5", "SS34-E3/57T", "+12V", "VJ", lib=SMA)
FUSE = lambda a, b: _two("F1", "2A", a, b, "Fuse:Fuse_1206_3216Metric")


@pytest.mark.parametrize("path", [
    [D5], [FUSE("VJ", "VF"), D("D5", "SS34-E3/57T", "+12V", "VF", lib=SMA)], [D("D5", "SS34-E3/57T", "VF", "VJ", lib=SMA), FUSE("VF", "+12V")]],
    ids=["diode", "fuse then diode", "diode then fuse"])
def test_an_input_diode_takes_from_the_rail_what_it_turns_into_heat(path):
    pl, inj, amps, val, heat = _plan(_parts(*path))
    I, V_f = inj["J1.1"], val["heat:D5", "V_f_V"]
    assert I == pytest.approx(.2) and amps == {"D5": pytest.approx(I)} and .15 < V_f < .4
    assert abs(pl.volts["+12V"]) == pytest.approx(12 - V_f, abs=1e-6)
    assert heat["D5"] == pytest.approx(V_f * I)
    assert heat["D5"] + heat["U1"] == pytest.approx((12 - 5) * I)                              # what comes in less what goes out


def test_a_rail_whose_voltage_the_facts_state_keeps_it():
    pl, inj, _, val, heat = _plan(_parts(D5), **{"+12V": dict(V_V=11.2)})
    assert pl.volts["+12V"] == 11.2 and heat["U1"] == pytest.approx((11.2 - 5) * .2)
    assert heat["D5"] == pytest.approx(val["heat:D5", "V_f_V"] * inj["J1.1"])


def test_a_fet_that_blocks_a_reversed_input_carries_its_current_too():
    q = Q("Q1", "DMP3017 PMOS", "GATE", "VJ", "+12V")
    pl, inj, _, val, heat = _plan(_parts(q, C("C3", "10uF", "VJ", "GND"), R("R1", "10k", "GATE", "GND")))
    R_on = val["heat:Q1", "R_on_ohm"]
    assert pl.feeds["+12V"]["ref"] == "Q1" and inj["J1.1"] == pytest.approx(.2)
    assert heat["Q1"] == pytest.approx(R_on * .2 ** 2) and pl.volts["+12V"] == pytest.approx(12 - R_on * .2)


def test_a_rail_stated_above_its_diodes_source_is_not_lowered_to_it():
    """+5V from a second source, or-ed with a 3.7 V battery: the name says 5 V, and the battery's diode does not make it 3.4 V."""
    pl, *_ = _plan([_two("J1", "DC jack", "+3V7", "GND", JACK), D("D5", "SS34-E3/57T", "+5V", "+3V7", lib=SMA), C("C2", "10uF", "+5V", "GND"),
                    _two("J2", "Out", "+5V", "GND", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical")])
    assert pl.volts["+5V"] == 5.
