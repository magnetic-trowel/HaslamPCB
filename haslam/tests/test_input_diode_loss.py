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
    ohmic = I ** 2 * sum(R for f in pl.feeds.values() for R in (f.get("ohms") or {}).values())   # the fuse's, in the copper solve (heat.lumped_heat)
    assert heat["D5"] + ohmic + heat["U1"] == pytest.approx((12 - 5) * I)                      # what comes in less what goes out
    assert (ohmic > 0) == any(q.ref == "F1" for q in path)


def test_a_rail_whose_voltage_the_facts_state_keeps_it():
    pl, inj, _, val, heat = _plan(_parts(D5), **{"+12V": dict(V_V=11.2)})
    assert pl.volts["+12V"] == 11.2 and heat["U1"] == pytest.approx((11.2 - 5) * .2)
    assert pl.volts["VJ"] == pytest.approx(11.2 + val["heat:D5", "V_f_V"], abs=1e-6) and not pl.volt_params      # nothing to ask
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


def _two_diodes(*order):
    parts = [D("D5", "SS34-E3/57T", "VX", "VJ", lib=SMA), D("D6", "SS34-E3/57T", "+12V", "VX", lib=SMA)]
    return _parts(*[parts[k] for k in order])


@pytest.mark.parametrize("rail", ["VX", None])
def test_two_diodes_in_series_each_take_their_drop(rail):
    """Also where the net between them is a rail of its own."""
    parts = _two_diodes(0, 1) + ([C("C3", "10uF", "VX", "GND")] if rail else [])
    pl, inj, _, val, heat = _plan(parts)
    a, b = val["heat:D5", "V_f_V"], val["heat:D6", "V_f_V"]
    assert pl.volts["VX"] == pytest.approx(12 - a, abs=1e-6) and pl.volts["+12V"] == pytest.approx(12 - a - b, abs=1e-6)
    assert heat["D5"] + heat["D6"] + heat["U1"] + 5 * .2 == pytest.approx(12 * inj["J1.1"], abs=1e-6)


def test_the_order_of_the_parts_changes_nothing():
    v = [_plan(p)[0].volts for p in (_two_diodes(0, 1), _two_diodes(1, 0), _two_diodes(0, 1)[::-1])]
    assert v[0] == pytest.approx(v[1]) and v[0] == pytest.approx(v[2])


@pytest.mark.parametrize("ref,value,lib", [("F1", "2A", "Fuse:Fuse_1206_3216Metric"), ("L1", "10uH", "Inductor_SMD:L_1210_3225Metric"),
                                           ("R1", "0.05", "Resistor_SMD:R_1206_3216Metric")])
def test_an_input_diode_before_a_second_named_rail(ref, value, lib):
    """J1 -> D5 -> +12V -> a fuse, choke or shunt -> +12VA -> U1: each rail named the other as its source, and neither was fed."""
    pl, inj, _, val, heat = _plan(_parts(D5, C("C3", "10uF", "+12V", "GND"), _two(ref, value, "+12V", "+12VA", lib), rail="+12VA"))
    assert pl.feeds["+12V"]["ref"] == "D5" and inj["J1.1"] == pytest.approx(.2)
    assert heat["D5"] == pytest.approx(val["heat:D5", "V_f_V"] * .2)
    assert pl.volts["+12VA"] == pytest.approx(pl.volts["+12V"]) and pl.volts["+12V"] == pytest.approx(12 - val["heat:D5", "V_f_V"], abs=1e-6)


def test_an_input_rail_diode_before_a_second_named_rail():
    """As above, where the jack's side of the diode is a rail of its own."""
    pl, inj, *_ = _plan(_parts(D("D5", "SS34-E3/57T", "+12V", "VIN", lib=SMA), C("C4", "10uF", "VIN", "GND"), C("C3", "10uF", "+12V", "GND"),
                               FUSE("+12V", "+12VA"), rail="+12VA", jack="VIN"), VIN=dict(V_V=12.))
    assert pl.feeds["+12V"]["ref"] == "D5" and pl.feeds["+12V"]["rin"] == "VIN" and inj["J1.1"] == pytest.approx(.2)


def test_a_rail_that_a_regulator_holds_is_found():
    """By its output pin, by its part number, or by the feedback divider that senses it."""
    brief = dict(parts={"u": dict(ref="U9", subtype="regulator_switching")}, nets={"+5V": dict(volts=5.)},
                 structures=[dict(kind="victim", **{"class": "feedback"}, divider=dict(sense_net="VBOOST"))])
    pads = {"U9": [("1", "+5V", "power_out", "VOUT"), ("2", "VIN", "power_in", "VIN")]}
    assert DC._regulated(pads, brief, {}) == {"+5V", "VBOOST"}
    brief["parts"]["u"]["subtype"], pads["U9"] = "regulator_linear", [("1", "+5V", "", ""), ("2", "VIN", "", "")]
    assert DC._regulated(pads, brief, dict(U9="LM7805 x")) == {"+5V", "VBOOST"}                # by its part number
    brief["nets"]["+5V"]["volts_assumed"] = dict(source="prior")
    assert DC._regulated(pads, brief, dict(U9="LM7805 x")) == {"VBOOST"}                       # an assumed 5 V may be its input


def test_a_diode_from_a_switch_node_does_not_lower_its_rail():
    pads = {"L1": [("1", "VIN", "", ""), ("2", "SW", "", "")], "U1": [("1", "SW", "", "LX"), ("2", "VIN", "power_in", "VIN")]}
    parts = {"L1": dict(kind="inductor"), "U1": dict(kind="ic")}
    assert DC._switched(pads, parts, {"GND"}, {}) == {"SW"}                                       # (a supply pin behind a choke is no switch)


def _low(**nets):
    """A diode before a 3.3 V regulator, on an input whose voltage nothing says (the brief assumes 3.3 V), or which the facts state."""
    parts = [_two("J1", "DC jack", "VIN", "GND", JACK), D("D5", "SS34-E3/57T", "VCC", "VIN", lib=SMA), C("C1", "10uF", "VCC", "GND"), C("C4", "10uF", "VIN", "GND"),
             IC("U1", "AMS1117-3.3", "Package_TO_SOT_SMD:SOT-223-3_TabPin2", [("3", "VI", "VCC", "power_in"), ("1", "GND", "GND", "power_in"), ("2", "VO", "+3V3", "power_out")]),
             C("C2", "10uF", "+3V3", "GND"), _two("J2", "Out", "+3V3", "GND", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical")]
    intent = dict(parts=dict(J2=dict(I_A=.2)), nets=nets)
    b = board(parts)
    br = B.build(b, facts=intent)
    bd = M.build(b, br)
    srcs = S.add_all(bd, br)
    P, _ = ledger_for(bd, br, srcs, intent)
    return DC.plan(b, br, bd, P, srcs, intent), br


def test_an_assumed_input_too_low_for_its_regulator_is_raised_and_asked_for():
    pl, br = _low()
    was = br["nets"]["VIN"]["volts"]
    p, = pl.volt_params
    assert br["nets"]["VIN"]["volts_assumed"] and pl.volts["VIN"] == p.typ > was and p.source == "prior" and p.subject == "dc:VIN"
    assert pl.volts["VCC"] >= 3.3 - 1e-9 and pl.volts["VIN"] - pl.volts["VCC"] > .15
    assert p not in pl.params                                                                # asked for, not sampled
    row, = [a for a in br["assumptions"] if a["subject"] == "VIN" and a["what"].startswith("volts")]
    assert row["what"] == "volts_dc" and row["value"] == pytest.approx(p.typ, abs=1e-4) and row["fact"] == "nets.VIN.V_V"
    assert DC.export_questions(pl)["dc:VIN", "V_V"]["field"] == "nets.VIN.V_V"
    assert any("assumed" in n and "raised" in n for n in pl.notes)


def test_a_stated_input_too_low_for_its_regulator_stays_and_is_reported():
    pl, br = _low(VIN=dict(V_V=3.3))
    assert pl.volts["VIN"] == 3.3 and pl.volts["VCC"] < 3.2 and not pl.volt_params
    assert any("out of regulation" in n for n in pl.notes)


def test_a_rail_moved_by_an_assumed_drop_says_so_in_the_note_and_in_the_brief():
    for value, guess in (("SS34-E3/57T", False), ("Schottky", True)):
        parts = [_two("J1", "DC jack", "VIN", "GND", JACK), D("D5", value, "+12V", "VIN", lib=SMA), C("C4", "10uF", "VIN", "GND"), *_parts()[1:]]
        pl, *_ = _plan(parts, VIN=dict(V_V=12.))
        note, = [n for n in pl.notes if n.startswith("+12V: 11")]
        assert ("ASSUMED: the drop of D5" in note) == guess


def test_a_zener_from_the_jack_is_no_series_diode():
    b = board([_two("J1", "DC jack", "VJ", "GND", JACK), D("D2", "ZMM16", "+12V", "VJ", lib="Diode_SMD:D_MiniMELF"), *_parts()[1:]])
    br = B.build(b)
    bd = M.build(b, br)
    srcs = S.add_all(bd, br)
    P, _ = ledger_for(bd, br, srcs, {})
    assert "D2" not in {f["ref"] for f in DC.plan(b, br, bd, P, srcs, {}).feeds.values()}


def test_a_rail_that_a_regulator_makes_keeps_its_voltage_beside_a_battery_diode():
    """+3V3 from the LDO U1 and, through D7, from a battery: the brief may name either as the source."""
    pl, _ = _low()
    f = dict(kind="linear", ref="D7", rin="VBAT", out=["D7.1"], inp=["D7.2"], gnd=[])
    pl.feeds["+3V3"], pl.volts["VBAT"], pl.volts["+3V3"] = f, 3.3, 3.3
    pl.feeds["VBAT"] = dict(kind="external", ref="J1", out=["J1.1"], gnd=["J1.2"])
    brief = dict(nets={"+3V3": dict(volts=3.3), "VBAT": dict(volts=3.3)}, structures=[], parts={"u": dict(ref="U1", subtype="regulator_linear")})
    parts = {"D7": dict(kind="diode", subtype="schottky"), "U1": dict(kind="ic")}
    DC._lower_rails(pl, parts, board([]), {}, brief, {}, {}, {})
    assert pl.volts["+3V3"] == 3.3
    brief["parts"] = {}                                                                        # nothing else makes it
    pl.loads = [dict(ref="J2", rail="+3V3", sup=["J2.1"], gnd=["J2.2"], key=("k", "I"), prior=False, part_share=1.)]
    DC._lower_rails(pl, parts, board([]), {}, brief, {}, {("k", "I"): .2}, {})
    assert pl.volts["+3V3"] < 3.1


def _r(a, b):
    return _two("R1", "0.5", a, b, "Resistor_SMD:R_1206_3216Metric")


@pytest.mark.parametrize("path", [
    [D5, C("C3", "10uF", "+12V", "GND"), _r("+12V", "+12VA")],
    [_r("+12V", "+12VB"), C("C3", "10uF", "+12V", "GND"), C("C4", "10uF", "+12VB", "GND"), D("D5", "SS34-E3/57T", "+12VA", "+12VB", lib=SMA)],
    [_r("VJ", "VR"), D("D5", "SS34-E3/57T", "+12VA", "VR", lib=SMA)]],
    ids=["diode then resistor", "resistor then diode", "resistor then diode, unnamed nets"])
def test_the_input_power_is_the_load_and_every_loss(path):
    """A linear regulator behind them, 0.2 A at 5 V: what each part turns into heat is what the source delivers beyond the load."""
    named = any(q.ref == "C4" for q in path)
    pl, inj, _, val, heat = _plan(_parts(*path, rail="+12VA", jack="+12V" if named else "VJ"), **({"+12V": dict(V_V=12.)} if named else {}))
    I = inj["J1.1"]
    assert I == pytest.approx(.2) and heat["D5"] == pytest.approx(val["heat:D5", "V_f_V"] * I)
    assert heat.get("R1", 0.) == 0. and [f["ohms"] for f in pl.feeds.values() if f.get("ohms")] == [dict(R1=pytest.approx(.5))]
    ohmic = .5 * I ** 2                                                                       # R1's own, in the copper solve (heat.lumped_heat)
    assert heat["D5"] + ohmic + heat["U1"] + 5 * .2 == pytest.approx(12 * I, abs=1e-6)


def test_the_raised_input_covers_the_regulators_dropout_and_has_a_range():
    """AMS1117-3.3 needs its dropout above 3.3 V at its input, and the jack the diode's drop more; no value stands for a range of no width."""
    pl, br = _low()
    d = DC._dropout("AMS1117-3.3 SOT-223", 3.3, .2)
    p, = pl.volt_params
    assert d > .5 and pl.volts["VCC"] == pytest.approx(3.3 + d) and pl.volts["VIN"] - pl.volts["VCC"] > .15
    assert p.lo == p.typ < p.hi
    for a in br["assumptions"]:
        if a["what"] == "volts_dc":
            assert a["interval"][0] <= a["value"] <= a["interval"][1] and a["interval"][0] < a["interval"][1], a
    assert DC._dropout("7805 TO-220", 5., .2) is None                                          # a type number that names no record
    assert not any("out of regulation" in n for n in pl.notes)


def test_a_converters_output_is_no_switch_node_and_its_diode_lowers_the_next_rail():
    """The output choke and an unnamed IC pin (its feedback) meet on +5V too, but a capacitor holds it to ground."""
    pads = {"L1": [("1", "SW", "", ""), ("2", "+5V", "", "")], "U1": [("1", "SW", "", "LX"), ("5", "+5V", "", ""), ("2", "VIN", "power_in", "VIN")],
            "C1": [("1", "+5V", "", ""), ("2", "GND", "", "")]}
    parts = {"L1": dict(kind="inductor"), "U1": dict(kind="ic"), "C1": dict(kind="capacitor")}
    assert DC._switched(pads, parts, {"GND"}, {}) == {"SW"}
    assert DC._switched({}, {}, {"GND"}, dict(summary=dict(switch_nodes=["LX2"]))) == {"LX2"}


def test_a_regulators_input_is_not_held_by_it():
    pads = {"U9": [("1", "+5V_IN", "", ""), ("2", "+5V", "", ""), ("3", "GND", "", "")]}
    brief = dict(parts={"u": dict(ref="U9", subtype="regulator_linear")}, nets={"+5V": dict(volts=5.), "+5V_IN": dict(volts=5.)}, structures=[])
    assert DC._regulated(pads, brief, dict(U9="LM7805 x"), {("U9", "+5V_IN")}) == {"+5V"}
    pads["U9"][0] = ("1", "+5V_IN", "power_in", "VI")
    assert DC._regulated(pads, brief, dict(U9="LM7805 x")) == {"+5V"}
    # pins without names, a part number whose voltage nothing reads: the record of the part tells the output
    pads["U9"] = [("1", "GND", "", ""), ("2", "+5V", "", ""), ("3", "+5V_IN", "", "")]
    assert DC._regulated(pads, brief, dict(U9="AMS1117-5 SOT-223")) == {"+5V"}


def _named(rail, source="+3V3", V=3.3):
    parts = [_two("J1", "DC jack", source, "GND", JACK), C("C4", "10uF", source, "GND"), D("D5", "Schottky", rail, source, lib=SMA), C("C1", "10uF", rail, "GND"),
             _two("J2", "Out", rail, "GND", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical")]
    return _plan(parts, **{source: dict(V_V=V)})


def test_a_name_below_its_sources_voltage_states_the_diodes_drop():
    pl, inj, _, val, heat = _named("+2V8")
    assert pl.volts["+2V8"] == 2.8 and val["heat:D5", "V_f_V"] == pytest.approx(.5) and heat["D5"] == pytest.approx(.5 * inj["J1.1"])
    pl, *_ = _named("+3V3", "+3V3A")                                                          # the source's own voltage is no statement of the drop
    assert pl.volts["+3V3"] < 3.1
    pl, _, _, val, _ = _named("+1V8")                                                         # 1.5 V: more than a diode drops
    assert pl.volts["+1V8"] == 1.8 and val["heat:D5", "V_f_V"] < 1. and any("its name states 1.8 V" in n for n in pl.notes)


def test_the_drop_that_the_names_state_is_taken_once():
    """3.3 V in, a rail named +2V8 behind the diode, a consumer on the board: what comes in is the load and the diode's loss."""
    pl, inj, _, val, heat = _named("+2V8")
    assert DC.left_volts(pl, {}, lambda f, I: val["heat:D5", "V_f_V"])["+2V8"] == pytest.approx(2.8)
    assert heat["D5"] + 2.8 * inj["J1.1"] == pytest.approx(3.3 * inj["J1.1"])


def _fused(jack="+BATT", rail="VBUS", *extra):
    return [_two("J1", "DC jack", jack, "GND", JACK), C("C4", "10uF", jack, "GND"), FUSE(jack, rail), C("C1", "10uF", rail, "GND"), *extra,
            _two("J2", "Out", rail, "GND", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical")]


def _brief_plan(parts, intent):
    b = board(parts)
    br = B.build(b, facts=intent)
    bd = M.build(b, br)
    srcs = S.add_all(bd, br)
    P, _ = ledger_for(bd, br, srcs, intent)
    return DC.plan(b, br, bd, P, srcs, intent), br


def test_an_assumed_net_before_a_fuse_has_the_stated_voltage_behind_it():
    """No diode on the board: the net at the jack was assumed apart from the 5 V that VBUS, behind the fuse, has by its name."""
    pl, br = _brief_plan(_fused(), dict(parts=dict(J2=dict(I_A=.2)), nets={}))
    assert br["nets"]["+BATT"]["volts_assumed"] and pl.feeds["VBUS"]["rin"] == "+BATT"
    assert DC.left_volts(pl, {})["VBUS"] == pytest.approx(5.)                                   # what the fuse drops is taken once
    assert pl.volts["VBUS"] == 5. and 5. < pl.volts["+BATT"] < 5.1 and not pl.volt_params       # the fuse's own few milliohm; nothing to ask
    assert not [a for a in br["assumptions"] if a["subject"] == "+BATT"] and not br["nets"]["+BATT"]["volts_dc"]["assumed"]
    pl, _ = _brief_plan(_fused(), dict(parts=dict(J2=dict(I_A=.2)), nets={"+BATT": dict(V_V=4.8)}))
    assert pl.volts["+BATT"] == 4.8                                                              # a stated one stays


def test_a_usb_socket_beats_a_programming_header_on_the_other_side_of_a_fuse():
    isp = fp("J3", "AVR-ISP-6", "Connector_PinHeader_2.54mm:PinHeader_2x03_P2.54mm_Vertical", [("2", "+5V", "", "passive"), ("6", "GND", "", "passive"), ("1", "MISO", "", "passive")])
    usb = fp("J1", "USB_C_Receptacle_USB2.0", "Connector_USB:USB_C_Receptacle", [("A4", "VCC", "", "passive"), ("A1", "GND", "", "passive")])
    parts = [usb, C("C4", "10uF", "VCC", "GND"), FUSE("VCC", "+5V"), C("C1", "10uF", "+5V", "GND"), isp]
    for order in (parts, parts[::-1]):
        nets = B.build(board(order))["nets"]
        assert nets["VCC"]["source"]["ref"] == "J1" and nets["+5V"]["source"]["upstream"] == "VCC"


def _assumed_battery():
    pl, _ = _low()
    f = dict(kind="linear", ref="D3", rin="+BATT", out=["D3.1"], inp=["D3.2"], gnd=[])
    pl.feeds = {"+BATT": dict(kind="external", ref="J1", out=["J1.1"], gnd=["J1.2"]), "VIN2": f}
    pl.volts = {"+BATT": 10.95, "VIN2": 3.8}
    pl.loads = [dict(ref="J2", rail="VIN2", sup=["J2.1"], gnd=["J2.2"], key=("k", "I"), prior=False, part_share=1.)]
    brief = dict(nets={n: dict(volts=v, volts_assumed=dict(interval=[2., 60.])) for n, v in pl.volts.items()}, structures=[], parts={})
    DC._lower_rails(pl, {"D3": dict(kind="diode", subtype="rectifier")}, board([]), {}, brief, {}, {("k", "I"): .2}, {})
    return pl


def test_an_assumed_rail_follows_an_assumed_source_that_lies_above_it():
    pl = _assumed_battery()
    assert pl.volts["+BATT"] == 10.95 and 9.5 < pl.volts["VIN2"] < 10.6


def test_no_regulation_check_behind_an_ac_rail():
    for name, is_ac in (("12VAC", True), ("15V_AC", True), ("AC_IN", True), ("+3V3_ACC", False), ("VACC", False), ("VCC", False)):
        assert bool(DC._AC_NAME.search(name)) == is_ac, name
    for jack, said in (("6VAC", "is an AC rail by its name"), ("6V", "out of regulation")):
        parts = [_two("J1", "DC jack", jack, "GND", JACK), C("C4", "10uF", jack, "GND"), D("D5", "1N4007", "VR", jack, lib=SMA), C("C1", "10uF", "VR", "GND"),
                 IC("U1", "L7805CV", "Package_TO_SOT_THT:TO-220-3_Vertical", [("1", "VI", "VR", "power_in"), ("2", "GND", "GND", "power_in"), ("3", "VO", "+5V", "power_out")]),
                 C("C2", "10uF", "+5V", "GND"), _two("J2", "Out", "+5V", "GND", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical")]
        pl, _ = _brief_plan(parts, dict(parts=dict(J2=dict(I_A=.2)), nets={}))
        notes = [n for n in pl.notes if "is an AC rail" in n or "out of regulation" in n]
        assert len(notes) == 1 and said in notes[0], pl.notes


@pytest.mark.parametrize("farads,is_switch", [(470e-12, True), (22e-6, False), (None, False)])
def test_only_a_capacitor_that_holds_the_net_over_a_cycle_makes_it_an_output(farads, is_switch):
    pads = {"L1": [("1", "SW", "", ""), ("2", "VIN", "", "")], "U1": [("1", "SW", "", ""), ("2", "GND", "", "")], "C1": [("1", "SW", "", ""), ("2", "GND", "", "")]}
    parts = {"L1": dict(kind="inductor", value="10uH"), "U1": dict(kind="ic"), "C1": dict(kind="capacitor", attrs=dict(farads=farads))}
    assert (DC._switched(pads, parts, {"GND"}, {}) == {"SW"}) == is_switch


@pytest.mark.parametrize("value", ["0nH", "0u", "0"])
def test_an_inductor_of_value_zero_is_one_of_unknown_value(value):
    pads = {"L1": [("1", "SW", "", ""), ("2", "VIN", "", "")], "U1": [("1", "SW", "", ""), ("2", "GND", "", "")], "C1": [("1", "SW", "", ""), ("2", "GND", "", "")]}
    parts = {"L1": dict(kind="inductor", value=value), "U1": dict(kind="ic"), "C1": dict(kind="capacitor", attrs=dict(farads=470e-12))}
    assert DC._switched(pads, parts, {"GND"}, {}) == set()


@pytest.mark.parametrize("source,kept", [("derived", True), ("prior", False)])
def test_a_rail_derived_from_the_board_does_not_follow_a_prior(source, kept):
    """A USB net that is 5 V by the FET beside it, behind a diode from a connector of which nothing is known; before, it went to 6 V."""
    pl, _ = _low()
    pl.feeds = {"VIN": dict(kind="external", ref="J1", out=["J1.1"], gnd=["J1.2"]),
                "V_USB": dict(kind="linear", ref="D3", rin="VIN", out=["D3.1"], inp=["D3.2"], gnd=[])}
    pl.loads = [dict(ref="J2", rail="V_USB", sup=["J2.1"], gnd=["J2.2"], key=("k", "I"), prior=False, part_share=1.)]
    for V in (6.29, 5.):                                                                       # one source above it, one that its drop would take it below
        pl.volts = {"VIN": V, "V_USB": 5.}
        brief = dict(nets=dict(VIN=dict(volts=V, volts_assumed=dict(source="prior", interval=[3.3, 12.])),
                               V_USB=dict(volts=5., volts_assumed=dict(source=source, interval=[4.75, 5.25]))), structures=[], parts={})
        DC._lower_rails(pl, {"D3": dict(kind="diode", subtype="schottky")}, board([]), {}, brief, {}, {("k", "I"): .2}, {})
        assert (pl.volts["V_USB"] == 5.) == kept and pl.volts["VIN"] == V


def test_the_note_of_a_raise_says_where_the_rails_own_voltage_ends_it():
    """5 V by its name behind the diode, and a 5 V regulator with a dropout on it: the raise ends at 5 V, short of what the regulator needs."""
    parts = [_two("J1", "DC jack", "VIN", "GND", JACK), D("D5", "SS34-E3/57T", "VBUS", "VIN", lib=SMA), C("C1", "10uF", "VBUS", "GND"), C("C4", "10uF", "VIN", "GND"),
             IC("U1", "AMS1117-5.0", "Package_TO_SOT_SMD:SOT-223-3_TabPin2", [("3", "VI", "VBUS", "power_in"), ("1", "GND", "GND", "power_in"), ("2", "VO", "+5V", "power_out")]),
             C("C2", "10uF", "+5V", "GND"), _two("J2", "Out", "+5V", "GND", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical")]
    pl, _ = _brief_plan(parts, dict(parts=dict(J2=dict(I_A=.2)), nets={}))
    p, = pl.volt_params
    assert pl.volts["VBUS"] == 5. and "raised to the 5 V of VBUS, which is less than what U1 needs" in p.basis
    assert any("out of regulation" in n for n in pl.notes)
    p, = _low()[0].volt_params
    assert "raised to what U1 needs" in p.basis and "less than" not in p.basis


def test_a_stated_rail_behind_a_fuse_and_a_diode_reaches_the_input():
    """J1 -> D5 -> F1 -> +12V, nothing known of J1's net: 12 V there, not the 6.3 V it was assumed, and one drop less on both sides of the fuse."""
    parts = [_two("J1", "DC jack", "+BATT", "GND", JACK), C("C4", "10uF", "+BATT", "GND"), D("D5", "SS34-E3/57T", "VF", "+BATT", lib=SMA), FUSE("VF", "+12V"),
             C("C1", "10uF", "+12V", "GND"), _two("J2", "Out", "+12V", "GND", "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical")]
    pl, br = _brief_plan(parts, dict(parts=dict(J2=dict(I_A=.2)), nets={}))
    assert br["nets"]["+BATT"]["volts"] != 12. and pl.volts["+BATT"] == pytest.approx(12.) and 11.4 < pl.volts["+12V"] < 11.9
    assert pl.volts["VF"] == pytest.approx(pl.volts["+12V"], abs=.05)
    assert [a for a in br["assumptions"] if a["subject"] == "+BATT"][0]["value"] == 12. and any(n.startswith("+BATT: 12 V") for n in pl.notes)
