# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The DC plan keeps a part's current within what its record rates, and the mains input of a module out of the plan."""
import pytest

from circuit_fixtures import C, board, fp
from haslam.circuit.netlist import Netlist
from haslam.circuit.roles import infer_roles, module_vout
from haslam.excite import dc as DC


def _j(ref, v, g, lib="Connector:Conn_01x02"):
    return fp(ref, "Conn_01x02", lib, [("1", v, "", ""), ("2", g, "", "")])


def _run(parts, facts):
    b = board(parts)
    _, pl, cv = DC._nominal_plan(b, facts, None)
    return DC.injections(pl, cv), pl


def _isolated(value="U_ISO"):
    return [fp("U1", value, "Converter_DCDC:X", [("1", "GND", "", ""), ("2", "+5V", "", ""), ("3", "GNDD", "", ""), ("4", "+5VD", "", "")]),
            _j("J1", "+5V", "GND"), _j("J2", "+5VD", "GNDD"), C("C1", "10uF", "+5V", "GND"), C("C2", "10uF", "+5VD", "GNDD")]


def _beside(value="U_ISO"):
    """The same with a second module in parallel: the plan takes the output's flow through the first, so the second is a load by its class."""
    parts = _isolated(value)
    return parts + [fp("U3", value, "Converter_DCDC:X", [("1", "GND", "", ""), ("2", "+5V", "", ""), ("3", "GNDD", "", ""), ("4", "+5VD", "", "")])]


@pytest.mark.parametrize("number, most", (("RFM-0505S", 0.25), ("AM1S-0512SZ", 0.3), ("ROE-0505S", 0.2 / 0.79)))          # the last: 0.2 A out of 5 V at 79 %
def test_an_isolated_module_draws_no_more_than_its_record_takes(number, most):
    inj, pl = _run(_beside(), {"parts": {"U1": {"mpn": number}, "U3": {"mpn": number}}})
    assert -inj["U3.2"] <= most + 1e-9
    p = next(p for p in pl.params if p.subject == "dc:U3@+5V")
    assert p.hi == pytest.approx(most) and f"bounded by the {most:.3g} A that it takes at full load (" in p.basis and p.basis.endswith("data sheet)")
    assert any(n.startswith("+5V: U3 draws at most") for n in pl.notes)


def test_a_stated_current_is_not_bounded():
    inj, _ = _run(_beside(), {"parts": {"U1": {"mpn": "RFM-0505S"}, "U3": {"mpn": "RFM-0505S", "I_A": 0.8}}})
    assert inj["U3.2"] == pytest.approx(-0.8) and "U3.4" not in inj        # all of it on the input: the other rail is its output


def test_an_isolated_module_with_unnamed_pins_feeds_its_output_from_its_input():
    """Its record's pin map says which pad is which; the connector on its output is no source of it."""
    inj, pl = _run(_isolated("RFM-0505S"), {"parts": {"J2": {"I_A": 0.1}}})
    f = pl.feeds["+5VD"]
    assert (f["kind"], f["ref"], f["rin"], f["rating"]) == ("switching", "U1", "+5V", 0.2)
    assert [inj["U1.4"], -inj["U1.3"], -inj["U1.2"]] == pytest.approx([0.1, 0.1, inj["U1.1"]]) and inj["U1.1"] > 0.1 and not any(ld["ref"] == "U1" for ld in pl.loads)


MODULE_PINS = (("RFM-0505S", ("GND", "+5V", "GNDD", "/V"), ("",) * 4), ("RFM-0505S", ("GND", "+5V", "GNDD", "/V"), ("-Vin", "+Vin_2", "-V_{O}", "V_{O}")),
               ("IRM-02-5", ("/L", "/N", "GND", "/V"), ("AC/L", "AC/N", "V-", "V+")), ("IRM-02-5", ("/L", "/N", "GND", "/V"), ("AC", "AC", "0V", "+Vo")))


@pytest.mark.parametrize("number, nets, names", MODULE_PINS)
def test_an_isolated_module_gives_its_output_rail_its_volts_whatever_its_pins_are_called(number, nets, names):
    b = board([fp("U1", number, "Converter:X", [(str(i + 1), nets[i], names[i], "") for i in range(4)]), _j("J2", "/V", nets[2]), C("C1", "10uF", "/V", nets[2])])
    r = infer_roles(Netlist.from_board(b))
    nr = r.nets["/V"]
    assert nr.role == "rail" and nr.attrs["volts"]["value"] == 5.0 and nr.attrs["source"]["ref"] == "U1" and not r.parts["U1"].told


def test_a_negative_rail_from_a_positive_module():
    """Its VOUT+ is on the ground, so its VOUT- is the rail."""
    b = board([fp("U1", "RFM-0505S", "Converter:X", [("1", "GND", "", ""), ("2", "+5V", "", ""), ("3", "/N", "", ""), ("4", "GND", "", "")]),
               _j("J1", "+5V", "GND"), _j("J2", "/N", "GND"), C("C1", "10uF", "/N", "GND")])
    r = infer_roles(Netlist.from_board(b))
    assert r.nets["/N"].attrs["volts"]["value"] == -5.0 and r.sem(r.nl.parts["U1"].pins[3]) == "ground"


def test_the_return_of_a_floating_input_is_no_rail():
    b = board([fp("U1", "TDN 5-0912WI", "Converter:X", [("1", "/P", "+VIN", ""), ("2", "/M", "-VIN", ""), ("6", "GND", "-VOUT", ""), ("7", "/V", "+VOUT", "")]),
               _j("J1", "/P", "/M"), _j("J2", "/V", "GND"), C("C1", "10uF", "/P", "/M"), C("C2", "10uF", "/V", "GND")])
    r = infer_roles(Netlist.from_board(b))
    assert r.nets["/M"].role != "rail" and r.sem(r.nl.parts["U1"].pins[0]) == "supply" and r.nets["/V"].attrs["volts"]["value"] == 12.0


def test_a_mains_module_on_another_footprint_is_read_from_its_circuit_and_says_so():
    """The pads are not those of its record's pin map (a module on 14 and 16 there, on 3 and 4 here) and have no names."""
    b = board([fp("U1", "IRM-03-5", "Converter:X", [("1", "/L", "", ""), ("2", "/N", "", ""), ("3", "/V", "", ""), ("4", "GND", "", "")]),
               _j("J1", "/L", "/N"), _j("J2", "/V", "GND"), C("C1", "10uF", "/V", "GND")])
    r = infer_roles(Netlist.from_board(b))
    assert r.nets["/V"].attrs["volts"]["value"] == 5.0 and "read from the circuit, the output is at 3" in r.parts["U1"].told
    _, pl, _ = DC._nominal_plan(b, {}, None)
    assert pl.feeds["/V"]["ref"] == "U1" and any("read from the circuit: U1.3" in n for n in pl.notes) and not {"/L", "/N"} & set(pl.feeds)


def test_the_input_limit_of_a_dual_output_module_counts_both_outputs():
    """RB-0509D gives 9 V and -9 V at 56 mA each, at 79 %: 0.255 A of 5 V."""
    from haslam.circuit.part_limits import limits
    lim = limits("RB-0509D")
    assert lim["vout_negative"][0] == 9.0 and lim["pin"][0] / 5 == pytest.approx(2 * 9 * 0.056 / 0.79 / 5, rel=2e-2)


def test_a_linear_charger_passes_its_current_through():
    """With unnamed pins its record's pin map says what feeds it; it takes what it gives and its own supply current."""
    from haslam.circuit.part_limits import limits
    assert limits("MCP73831T-2ACI/OT")["iin"][0] == pytest.approx(limits("MCP73831T-2ACI/OT")["iout"][0] + 1.5e-3, abs=1e-3)
    b = board([fp("U1", "MCP73831T-2ACI/OT", "Package_TO_SOT_SMD:SOT-23-5", [("1", "/STAT", "", ""), ("2", "GND", "", ""), ("3", "VBAT", "", ""), ("4", "+5V", "", ""), ("5", "/PROG", "", "")]),
               _j("J1", "+5V", "GND"), _j("J2", "VBAT", "GND"), C("C1", "10uF", "+5V", "GND"), C("C2", "10uF", "VBAT", "GND")])
    _, pl, _ = DC._nominal_plan(b, {"parts": {"J2": {"I_A": 0.3}}}, None)
    assert (pl.feeds["VBAT"]["kind"], pl.feeds["VBAT"]["ref"], pl.feeds["VBAT"]["rin"]) == ("linear", "U1", "+5V")
    assert not any(ld["ref"] == "U1" for ld in pl.loads)


def test_the_limits_of_a_step_down_converter_count_all_its_outputs_and_a_harvesters_buck_its_storage_bus():
    from haslam.circuit.part_limits import bus_range, limits
    assert limits("TPS65265RHBR")["iin"][0] == 10.0 and "iin" not in limits("BQ24195LRGER")          # a switching charger's follows from its power
    assert bus_range("BQ25570RGRR", "buck")[:2] == bus_range("BQ25570RGRR", "boost")[:2] and bus_range("BQ25570RGRR", "input")[0] < 1


@pytest.mark.parametrize("names", (("",) * 4, ("VIN-", "VIN+", "VOUT-", "VOUT+")))
def test_the_feed_of_an_isolated_module_is_no_measurement_input(names):
    """VIN+ is an amplifier's differential input, but a converter's supply; both returns are grounds."""
    parts = _isolated("RFM-0505S")
    parts[0] = fp("U1", "RFM-0505S", "Converter_DCDC:X", [(str(i + 1), n, names[i], "") for i, n in enumerate(("GND", "+5V", "GNDD", "+5VD"))])
    r = infer_roles(Netlist.from_board(board(parts)))
    assert [r.sem(p) for p in r.nl.parts["U1"].pins[:3]] == ["ground", "supply", "ground"]
    assert {n: r.nets[n].role for n in ("+5V", "+5VD", "GND", "GNDD")} == {"+5V": "rail", "+5VD": "rail", "GND": "ground", "GNDD": "ground"}


def _dual(common):
    return board([fp("U1", "RB-0509D", "Converter_DCDC:X", [("1", "+5V", "", ""), ("2", "GND", "", ""), ("4", "/A", "", ""), ("5", common, "", ""), ("6", "/B", "", "")]),
                  _j("J1", "+5V", "GND"), _j("J2", "/A", "/B"), C("C1", "10uF", "+5V", "GND"), C("C2", "10uF", "/A", common), C("C3", "10uF", "/B", common)])


def test_the_outputs_of_an_isolated_module_hold_what_its_record_fixes():
    r = infer_roles(Netlist.from_board(_dual("GNDD")))
    assert [r.nets[n].attrs['volts']['value'] for n in ("/B", "/A")] == [9.0, -9.0]
    r = infer_roles(Netlist.from_board(_dual("/MID")))               # its common floats: no volts to ground
    assert not any(module_vout(r, p) for p in r.nl.parts["U1"].pins)


def test_the_return_of_a_single_output_is_no_rail():
    parts = _isolated("RFM-0505S")
    parts[0] = fp("U1", "RFM-0505S", "Converter_DCDC:X", [("1", "GND", "", ""), ("2", "+5V", "", ""), ("3", "/LOW", "", ""), ("4", "/HIGH", "", "")])
    r = infer_roles(Netlist.from_board(board(parts + [C("C3", "10uF", "/HIGH", "/LOW")])))
    assert r.nets["/LOW"].role != "rail" and r.sem(r.nl.parts["U1"].pins[2]) is None


def _mains(names):
    t = lambda way: f"power_{way}" if names[0] else ""
    pads = [("1", "Net-(F1-Pad2)", names[0], t("in")), ("2", "/AC (N)", names[1], t("in")), ("3", "GND", names[2], t("out")), ("4", "+5V", names[3], t("out"))]
    return [fp("PS1", "U_PSU", "Converter_ACDC:X", pads), fp("F1", "500mA", "Fuse:Fuse_1206", [("1", "/AC (L)", "", ""), ("2", "Net-(F1-Pad2)", "", "")]),
            _j("J1", "/AC (L)", "/AC (N)", "TerminalBlock:TB_1x02"), _j("J2", "/SIG", "GND"), C("C1", "10uF", "+5V", "GND"),
            fp("U2", "TPS54202", "Package_TO_SOT_SMD:SOT-23-6", [("1", "GND", "GND", "power_in"), ("3", "+5V", "VIN", "power_in")])]


@pytest.mark.parametrize("names", (("AC/L", "AC/N", "-Vo", "+Vo"), ("AC", "AC", "Vout-", "Vout+"), ("",) * 4))
def test_the_mains_input_of_a_module_carries_no_dc(names):
    inj, pl = _run(_mains(names), {"parts": {"PS1": {"mpn": "TMLM10105"}, "U2": {"I_A": 0.1}}})
    assert not [t for t in inj if t in ("PS1.1", "PS1.2", "J1.1", "J1.2", "F1.1", "F1.2")]
    assert "PS1.4" not in inj or inj["PS1.4"] == pytest.approx(0.1) == -inj["PS1.3"]
    assert not {"/AC (L)", "/AC (N)", "Net-(F1-Pad2)"} & set(pl.feeds)
    assert not any(ld["ref"] == "PS1" for ld in pl.loads)


def test_a_feed_gives_no_more_than_its_record_rates():
    inj, pl = _run(_mains(("AC/L", "AC/N", "-Vo", "+Vo")), {"parts": {"PS1": {"mpn": "TMLM10105"}, "U2": {"I_A": 0.1}}})
    f = pl.feeds["+5V"]
    assert f["ref"] == "PS1" and f["rating"] == 2.0 and inj["PS1.4"] == pytest.approx(-inj["PS1.3"])
    assert any("PS1 gives at most 2 A, its rated output (" in n and "TMLM 10105 data sheet)" in n for n in pl.notes)


def _charger(*more, value="TP4056", prog="1.2k"):
    """A linear charger from +5V to VBAT, its pads without names: the record's pin map tells them."""
    from circuit_fixtures import R
    nets = ("GND", "/PROG", "GND", "+5V", "VBAT", "", "", "+5V")
    return board([fp("U1", value, "Package_SO:SOIC-8", [(str(i + 1), n, "", "") for i, n in enumerate(nets)]), *([R("R1", prog, "/PROG", "GND")] if prog else []),
                  _j("J1", "+5V", "GND"), C("C1", "10uF", "+5V", "GND"), C("C2", "10uF", "VBAT", "GND"), *more])


def _cell(b, facts, ref):
    _, pl, cv = DC._nominal_plan(b, facts, None)
    p = next((p for p in pl.params if p.subject == f"dc:{ref}@VBAT"), None)
    return pl, p, DC.injections(pl, cv)


@pytest.mark.parametrize("prog, amps", (("1.2k", 1.0), ("12k", 0.1), ("100", 1.0)))          # the last: no more than it is rated for
def test_the_cell_takes_what_the_chargers_program_resistor_sets(prog, amps):
    pl, p, inj = _cell(_charger(_j("J2", "VBAT", "GND"), prog=prog), {}, "J2")
    assert (p.typ, p.lo, p.hi, p.source) == (pytest.approx(amps), pytest.approx(amps / 10), pytest.approx(amps), "part_table") and "R1" in p.basis
    assert inj["J2.1"] == pytest.approx(-amps) and inj["U1.5"] == pytest.approx(amps)
    assert not any(ex["ref"] == "J2" for ex in pl.exports_assumed)                  # the circuit tells it: no question


def test_without_a_program_resistor_the_charge_current_is_the_class_current_and_a_question():
    pl, p, _ = _cell(_charger(_j("J2", "VBAT", "GND"), prog=None), {}, "J2")
    assert p.source == "prior" and p.typ == pytest.approx(1.0)
    assert DC.export_questions(pl)[("dc:J2@VBAT", "I_A")]["from_feed"] == "U1"


def test_a_battery_part_is_the_cell_and_the_other_loads_come_off_its_current():
    cell = fp("BT1", "Battery_Cell", "Battery:BatteryHolder_Keystone_1042_1x18650", [("1", "VBAT", "", ""), ("2", "GND", "", "")])
    pl, p, inj = _cell(_charger(cell, _j("J2", "VBAT", "GND")), {"parts": {"J2": {"I_A": 0.3}}}, "BT1")
    assert p.typ == pytest.approx(0.7) and inj["U1.5"] == pytest.approx(1.0) and inj["J2.1"] == pytest.approx(-0.3)


def test_a_stated_current_of_the_cell_or_the_charger_stands():
    pl, p, _ = _cell(_charger(_j("J2", "VBAT", "GND")), {"parts": {"J2": {"I_A": 0.2}}}, "J2")
    assert (p.typ, p.source) == (0.2, "intent")
    pl, p, _ = _cell(_charger(_j("J2", "VBAT", "GND")), {"parts": {"U1": {"I_A": 0.4}}}, "J2")
    assert (p.typ, p.source) == (0.4, "intent")


def test_two_connectors_that_may_be_the_cell_share_its_current():
    """What the charger gives is known, which of them is the cell is not: a question for each, with the whole as its top."""
    pl, p, inj = _cell(_charger(_j("J2", "VBAT", "GND"), _j("J3", "VBAT", "GND")), {}, "J2")
    assert (p.source, p.typ, p.hi) == ("prior", pytest.approx(0.5), pytest.approx(1.0)) and inj["U1.5"] == pytest.approx(1.0)
    assert {ex["ref"]: ex.get("from_feed") for ex in pl.exports_assumed if ex["rail"] == "VBAT"} == {"J2": "U1", "J3": "U1"}


def test_loads_that_take_the_whole_charge_current_leave_the_cell_none():
    pl, p, _ = _cell(_charger(_j("J2", "VBAT", "GND"), _j("J3", "VBAT", "GND")), {"parts": {"J3": {"I_A": 1.5}}}, "J2")
    assert p.typ < 0.1 and any("all taken by the rail's loads (1.5 A)" in n for n in pl.notes)


def test_a_charger_whose_battery_link_is_left_out_draws_nothing_from_the_battery():
    """adafruit-feather-32u4-fona: a diode from VBAT to VBUS and the charger from VBUS to VBAT feed each other, so one link is dropped. The charger's battery
    pin was then a load of its class current on the battery."""
    nets = ("/STAT", "GND", "VBAT", "VBUS", "/PROG")
    b = board([fp("U1", "MCP73831T-2ACI/OT", "Package_TO_SOT_SMD:SOT-23-5", [(str(i + 1), n, "", "") for i, n in enumerate(nets)]), _j("J1", "VBUS", "GND"), _j("J2", "VBAT", "GND"),
               fp("D1", "SS14", "Diode_SMD:D_SMA", [("1", "VBUS", "K", ""), ("2", "VBAT", "A", "")]), C("C1", "10uF", "VBUS", "GND"), C("C2", "10uF", "VBAT", "GND")])
    link = {"VBUS": {"source": "D1", "from": "VBAT", "kind": "linear"}, "VBAT": {"source": "U1", "from": "VBUS", "kind": "linear"}}
    _, pl, _ = DC._nominal_plan(b, {"nets": link}, None)
    assert any("form a cycle" in n and "U1 as VBAT's source" in n for n in pl.notes)
    assert [ld["rail"] for ld in pl.loads if ld["ref"] == "U1"] == ["VBUS"]
    _, pl, _ = DC._nominal_plan(b, {"nets": link, "parts": {"U1": {"I_A_by_rail": {"VBAT": 0.1}}}}, None)
    assert "VBAT" in [ld["rail"] for ld in pl.loads if ld["ref"] == "U1"]              # a stated draw stands
