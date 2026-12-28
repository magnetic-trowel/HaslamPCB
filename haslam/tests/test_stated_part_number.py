# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A part number the facts state (parts.<ref>.mpn) goes over the board's text in every reader that looks a part up."""
from types import SimpleNamespace as NS

import pytest

from haslam.excite import beliefs as B
from haslam.excite import loads as LD
from haslam.intent import facts as F

BOARD = {"U1": "LM2596S-ADJ", "Q1": "Q_NMOS_GSD", "D1": "D_Schottky", "U2": "MCU"}          # what the board says
SAID = {"U1": "LMR51430", "Q1": "AO3400A", "D1": "SS34", "U2": "ESP32-WROOM-32"}             # what the facts say


def _brief():
    kind = dict(U1=("ic", "regulator_switching"), Q1=("transistor", None), D1=("diode", None), U2=("module", None))
    return dict(parts={"u" + r: dict(ref=r, kind=kind[r][0], subtype=kind[r][1], value=v, lib_id="lib:X") for r, v in BOARD.items()},
                nets={}, structures=[])


def _facts(*refs):
    return {"parts": {r: {"mpn": SAID[r]} for r in refs}}


def test_a_stages_default_load_takes_the_stated_parts():
    bd = NS(inductors={}, _sides={}, net_of={}, cell_refs={}, _drill={})
    st = dict(id="c1", **{"class": "buck"}, controller="uU1", vout="VOUT", switches=dict(high="uQ1", rectifier="uD1"))
    from haslam.excite.evaluate import part_texts

    def ratings(facts):
        d = LD.stage_default("c1", st, _brief(), bd, facts, part_texts(_brief(), facts)["U1"], "buck", 12.0, 3.3)
        return {r["what"].split()[1]: r["what"] for r in d["ratings"]}
    assert "Q1" not in ratings({}) and "D1" not in ratings({})
    said = ratings(_facts("U1", "Q1", "D1"))
    assert "switch Q1 5.7 A" in said["Q1"] and "D1 3 A" in said["D1"] and said["U1"].startswith("controller U1 3 A")
    assert B.lookup("LMR51430")["f_sw_Hz"][:3] == B.lookup("LM2596S-ADJ lib:X LMR51430", value="LMR51430")["f_sw_Hz"][:3]


def test_the_brief_carries_the_stated_number_to_readers_without_the_facts():
    from haslam.excite.observe import radio_parts
    bd = NS(part_kind={"U2": ("module", None)}, radios={})
    b = _brief()
    assert radio_parts(bd, b) == {}
    F.apply(b, _facts("U2"))
    assert b["parts"]["uU2"]["mpn"] == SAID["U2"] and radio_parts(bd, b) == {"U2": "wifi_bt"}
    assert any(a["what"] == "parts.U2.mpn" for a in b["facts"]["applied"])


def test_the_stage_ledger_looks_the_stated_controller_up():
    from haslam.stage.ledger import stage_facts
    b = _brief()
    b["structures"] = [dict(id="c1", kind="commutation_cell", controller="uU1", inductor=None, rail="VIN", vout="VOUT", switches={}, excite={},
                            **{"class": "buck"})]
    b["nets"] = {"VIN": dict(volts=12.0, role="rail"), "VOUT": dict(volts=3.3, role="rail")}
    f = lambda facts: stage_facts(b, "c1", {"intent": facts, "datasheets": []})["f_sw_Hz"]["value"]
    assert f({}) == B.lookup("LM2596S-ADJ")["f_sw_Hz"][0] != f(_facts("U1")) == B.lookup("LMR51430")["f_sw_Hz"][0]


def test_the_circuit_is_recognised_from_the_stated_part_and_the_board_keeps_its_fields(tmp_path):
    from hotloop_fixtures import write_dc_board
    from haslam.board.kicad_file import load
    from haslam.circuit import brief
    b = load(write_dc_board(tmp_path))
    before = [dict(fp.fields or {}) for fp in b.footprints]
    cell = lambda facts: next(s for s in brief.build(b, facts=facts)["structures"] if s["kind"] == "commutation_cell")["excite"]
    was, now = cell(False), cell({"parts": {"U1": {"mpn": "TPS5430DDA"}}})
    assert now["V_abs"] == B.lookup("TPS5430DDA")["v_sw_max_V"][1] != was["V_abs"]
    assert [dict(fp.fields or {}) for fp in b.footprints] == before


def test_a_loads_supply_current_and_a_diodes_drop_read_the_stated_part():
    p = _brief()["parts"]
    assert F.part_name(p["uU2"], _facts("U2")) == SAID["U2"] and F.part_name(p["uU2"]) == "MCU"
    assert "I_supply_A" in B.lookup(F.part_text(p["uU2"], _facts("U2")), value=F.part_name(p["uU2"], _facts("U2")))
    from haslam.excite.heat import part_texts
    b = NS(footprints=[NS(ref=r, value=v, lib_id="lib:X", fields={}) for r, v in BOARD.items()])
    assert SAID["D1"] in part_texts(b, _facts("D1"))[0]["D1"].split()


def test_a_part_number_in_a_board_field_names_the_part_to_every_reader(tmp_path):
    """A library symbol as value and the number in a field, as KiCad's own symbols are used: the circuit read it, the heat band and the ledger
    took a generic diode."""
    from hotloop_fixtures import write_dc_board
    from haslam.board.kicad_file import load
    from haslam.circuit import brief
    from haslam.excite import evaluate as EV, heat as H
    b = load(write_dc_board(tmp_path))
    fp = next(f for f in b.footprints if f.ref == "C1")
    fp.value, fp.lib_id, fp.fields = "D_Schottky", "Diode_SMD:D_SOD-323", {"MPN": "1N5819WS"}
    br = brief.build(b)
    part = next(p for p in br["parts"].values() if p["ref"] == "C1")
    text = EV.part_texts(br)["C1"]
    assert text == H.part_texts(b)[0]["C1"] and text.split() == ["D_Schottky", "Diode_SMD:D_SOD-323", "1N5819WS"]
    assert B.lookup(text, value=EV.part_values(br)["C1"])["cj_F"] == B.lookup("1N5819WS")["cj_F"]
    assert F.part_text(part).split().count("1N5819WS") == 1 and "1N5819WS" in H.forward_drop("C1", None, {"C1": text}, None).basis


def test_what_a_records_diode_or_mosfet_leaves_out_is_estimated_and_said():
    t = B.lookup("FS8205 SOT-23-6", value="FS8205")
    assert t["r_on_ohm"][3].startswith("Fortune") and t["c_sw_F"][3].startswith("GENERIC: record FS8205 states no output capacitance")
    assert t["c_sw_F"][1] < t["c_sw_F"][2]
    assert "GENERIC" not in "".join(v[3] for v in B.lookup("AO3400A SOT-23", value="AO3400A").values())
    assert not any(k in B.lookup("TPS5430DDA", value="TPS5430DDA") for k in ("c_sw_F",))              # a converter is neither


def test_the_questions_on_a_rectifier_name_the_facts_that_settle_them():
    """Its capacitance stands in the cell's C_sw, its drop in the heat band; no fact was said to settle either."""
    from haslam.excite import evaluate as EV, heat as H, params as PA
    from haslam.intent import objective as OB
    st = {"id": "cell:buck:U1", "kind": "commutation_cell", "class": "buck", "rail": "VIN", "vout": "OUT", "controller": "u", "loop": [["d", "1"]],
          "excite": {"V": 12.0, "I": 0.3, "f_sw_Hz": 5e5, "t_sw_ns": 5.0}}
    src = NS(meta={"cell": st["id"], "cls": "buck", "bus": "VIN"}, name=f"cell:{st['id']}", kind="cell")
    bd = NS(part_kind={"D1": ("diode",), "U1": ("ic",)}, inductors={}, _sides={}, net_of={}, cell_refs={}, _drill={})

    def ask(value, intent=None):
        brief = {"structures": [st], "nets": {"VIN": {"volts": 12.0}, "OUT": {"volts": 3.3}},
                 "parts": {"u": {"ref": "U1", "value": "TPS5430DDA", "lib_id": "SO-8", "kind": "ic"}, "d": {"ref": "D1", "value": value, "lib_id": "Diode_SMD:D_SMA", "kind": "diode"}}}
        text = EV.part_texts(brief, intent)
        L = B.Ledger()
        PA.cell(L, src, brief, bd, intent, text["U1"], text["D1"], rect_value=EV.part_values(brief, intent)["D1"], value="TPS5430DDA")
        L.add(H.forward_drop("D1", None, {"D1": text["D1"]}, None) or B.Param("heat:D1", "V_f_V", .4, .3, .5, "V", "prior", "class"))
        qs = [q for q in EV._questions(L, None, None, brief, intent) if q["name"] in ("C_sw_F", "V_f_V")]
        return {q["name"]: q.get("settled_by") for q in qs}, OB._questions(dict(questions=qs), {}, [], [])
    was, words = ask("D_Schottky")
    assert was == {n: ["facts.parts.D1.mpn", "facts.parts.D1.rated_A"] for n in ("C_sw_F", "V_f_V")}
    assert not any("No fact states" in w["ask"] for w in words)
    assert ask("D_Schottky", {"parts": {"D1": {"mpn": "SS34-E3/57T"}}})[0] == {}
    assert ask("D")[0] == {n: ["facts.parts.D1.mpn"] for n in ("C_sw_F", "V_f_V")}


# a board whose value is itself a recorded part: (value, footprint, the numbers the facts state: shorter, equally long, longer, and one without a record)
NAMED = {"capacitor": ("CGA5L3X5R1V106K160AB", "Capacitor_SMD:C_1206_3216Metric", ("0603YD106KAT2A", "CGA3E1X7R1V105K080AC", "NOPART99")),
         "inductor": ("0420CDMCCDS-2R2MC", "Inductor_SMD:L_4x4mm", ("XGL4030-222MEC", "ASPI-0403S-2R2M-T", "NOPART99")),
         "diode": ("1N5819", "Diode_SMD:D_SMA", ("US1M", "UF4004", "SS3H10-E3/57T", "NOPART99")),
         "mosfet": ("AO3400A", "Package_TO_SOT_SMD:SOT-23", ("BSS138", "FDN358P", "DMG7430LFG-7", "NOPART99")),
         "controller": ("LM2596S-ADJ", "Package_TO_SOT_SMD:TO-263-5", ("LMR51430", "LM5168FDDAR", "TPS62130ARGTR", "NOPART99"))}
CASES = [(kind, value, lib, n) for kind, (value, lib, numbers) in NAMED.items() for n in numbers]


def _board(value, lib, said=None, **fields):
    fp = NS(ref="X1", value=value, lib_id=lib, fields=fields)
    b = NS(footprints=[fp])
    F.name_parts(b, {"parts": {"X1": {"mpn": said}}} if said else {})
    return b, fp


def _read(kind, fp):
    """What the records and the tables say of a part, by the readers of its kind."""
    from haslam.circuit import values as V
    from haslam.excite import generics as X, heat as H
    from haslam.parts import generic as G
    text = V.part_text(fp.value, fp.lib_id, fp.fields)
    if kind in ("capacitor", "inductor"):
        return getattr(G.path_of(kind, text), "stem", None), X.value_of(kind, text)
    drop = H.forward_drop("X1", None, {"X1": text}, None) if kind == "diode" else None
    return {k: v[:3] for k, v in B.lookup(text, value=F.part_name(dict(ref="X1", value=fp.value, mpn=fp.fields.get("facts.parts.mpn")))).items()}, drop and (drop.typ, drop.lo, drop.hi)


@pytest.mark.parametrize("kind, value, lib, number", CASES)
def test_a_stated_number_displaces_a_recorded_part_the_board_names(kind, value, lib, number):
    """However long the two numbers are, and whether the library knows the stated one."""
    was = _read(kind, _board(value, lib)[1])
    assert was[0]
    for fields in ({}, {"MPN": value, "Description": f"part {value}"}, {"Manufacturer Part Number": value}):
        now = _read(kind, _board(value, lib, number, **fields)[1])
        assert now == _read(kind, _board(number, lib)[1]) != was
    of_brief = F.part_text(dict(ref="X1", value=value, lib_id=lib), {"parts": {"X1": {"mpn": number}}})
    assert value not in of_brief and number in of_brief.split() and lib in of_brief


def test_what_the_board_says_of_ratings_value_and_body_stays_and_its_fields_come_back():
    from haslam.circuit import values as V
    from haslam.parts import identity as I
    fields = {"Description": "Schottky 40V 3A 1N5819 SOT-23-5 RS-485", "Voltage": "40V", "MPN": "1N5819"}
    b, fp = _board("1N5819/40V", "Diode_SMD:D_SMA", "US1M", **fields)
    assert fp.value == "US1M/40V" and V.part_text(fp.value, fp.lib_id, fp.fields).split() == ["US1M/40V", "Diode_SMD:D_SMA", "Schottky", "40V", "3A", "SOT-23-5", "RS-485", "US1M"]
    F.name_parts(b, {})
    assert (fp.value, fp.fields) == ("1N5819/40V", fields)
    for said in ("10uF/25V X7R", "600R@100MHz", "4u7", "0R05", "MCU", "D_Schottky", "L_0603", "SOT95P280X145-5N", "30mOhm", "100nF±10%"):
        assert I.restate("US1M", said) == (said, ())


@pytest.mark.parametrize("lib, left", (("RF_Module:ESP32-WROOM-32", "RF_Module:"), ("Samsung_CL05A104KA5NNNC:C0402", "Samsung:C0402"),
                                       ("Package_TO_SOT_SMD:SOT-23-5", "Package_TO_SOT_SMD:SOT-23-5"), ("Inductor_SMD:L_4x4mm", "Inductor_SMD:L_4x4mm")))
def test_a_footprint_named_after_another_part_no_longer_names_it(lib, left):
    from haslam.circuit import values as V
    from haslam.parts import identity as I
    assert I.footprint("STM32F103C8T6", lib) == left
    assert V.part_text("X", lib, {}).split()[1] == lib                                   # without a stated number nothing changes


def test_a_radio_is_told_by_the_stated_module():
    from haslam.excite.observe import radio_parts
    b = _brief()
    b["parts"]["uU2"].update(value="ESP32-WROOM-32", lib_id="RF_Module:ESP32-WROOM-32")
    bd = NS(part_kind={"U2": ("module", None)}, radios={})
    assert radio_parts(bd, b) == {"U2": "wifi_bt"}
    F.apply(b, {"parts": {"U2": {"mpn": "STM32F103C8T6"}}})
    assert radio_parts(bd, b) == {}


@pytest.mark.parametrize("value, number, volts", (("AMS1117-3.3", "AMS1117-5.0", 5.0), ("AP2112K-3.3", "AMS1117-5.0", 5.0), ("AMS1117-3.3TRG1", "AP2112K-1.8", 1.8),
                                                  ("AMS1117-3.3", "NOPART99", None), ("LDO 3.3V", "NOPART99", 3.3), ("AMS1117-3.3", "AMS1117-ADJ", None)))
def test_a_regulators_voltage_is_the_stated_parts(value, number, volts):
    from circuit_fixtures import board, fp
    from haslam.circuit import brief
    b = board([fp("U1", value, "Package_TO_SOT_SMD:SOT-223", [("1", "GND", "GND", "power_in"), ("2", "+3V3", "VO", "power_out"), ("3", "+5V", "VI", "power_in")])])
    part = next(p for p in brief.build(b, facts={"parts": {"U1": {"mpn": number}}})["parts"].values() if p["ref"] == "U1")
    assert ((part.get("attrs") or {}).get("vout") or {}).get("value") == volts
    assert next(iter(b.footprints.values() if isinstance(b.footprints, dict) else b.footprints)).value == value


def test_a_number_without_a_record_is_told_and_takes_nothing_of_the_boards_part(tmp_path):
    from hotloop_fixtures import write_dc_board
    from haslam.board.kicad_file import load
    from haslam.excite import models as M

    def said(value, number):
        b = load(write_dc_board(tmp_path))
        next(f for f in b.footprints if f.ref == "C1").value = value
        F.name_parts(b, {"parts": {"C1": {"mpn": number}}})
        return [a for a in M.build(b).assumptions if a.startswith("C1:")]
    told = said("CGA5L3X5R1V106K160AB", "NOPART99")
    assert any("NOPART99, of which the library has no record" in a and "CGA5L3X5R1V106K160AB, which the board names" in a for a in told)
    assert not any("record CGA5L3X5R1V106K160AB" in a for a in told)
    assert any("NOPART99, of which" in a for a in said("10uF", "NOPART99"))
    known = said("CGA5L3X5R1V106K160AB", "0603YD106KAT2A")
    assert not any("no record" in a for a in known) and any("record 0603YD106KAT2A" in a for a in known)


# ------------------------------------------------------------------ identity, kind and quantities are three things (haslam.parts.identity)
QUANTITIES = (("C", "4u7F", 4.7e-6), ("C", "0u1F", 1e-7), ("C", "100nF-50V-10p-Ceramic-0603", 1e-7), ("C", "C-1u-0402", 1e-6), ("C", "10u-GRM188R61E106KA73J", 1e-5),
              ("C", "4u7-TMK212AB7475KG-T", 4.7e-6), ("C", "CAP_3n90_5%_16V_PPS_0805", 3.9e-9), ("C", "100u./16V", 1e-4), ("C", "15nF?", 1.5e-8),
              ("R", "10k1%", 1e4), ("R", "1M67", 1.67e6), ("R", "RES-10K-0402", 1e4), ("R", "2M2-RC0603", 2.2e6), ("R", "WSL2512-0.005R", .005),
              ("R", "600R-BLM18KG601", 600.), ("R", "BLM18PG121SN1D-120R@100MHz", 120.), ("R", "10k-1%-0402", 1e4), ("L", "VLC5045-6.8uH", 6.8e-6), ("L", "2.2uH DCR=35mR", 2.2e-6))


@pytest.mark.parametrize("kind, text, si", QUANTITIES)
def test_a_value_beside_a_part_number_stays_when_another_part_is_stated(kind, text, si):
    from haslam.circuit import values as V
    from haslam.excite import models as M
    read = {"C": V.capacitance, "R": V.resistance, "L": V.inductance}[kind]
    fp = _board(text, "", "NOPART99")[1]
    assert read(text) == pytest.approx(si) and read(fp.value) == read(text)
    whole = V.part_text(fp.value, "", fp.fields)
    assert V.rated_voltage(whole) == V.rated_voltage(text)
    if "DCR" in text:
        assert M.inductor_dcr(si, whole, 4.0, "", None)["DCR"] == .035


def test_a_part_number_field_that_describes_the_part_keeps_its_words():
    from haslam.circuit import capacitors, values as V
    fp = _board("1000uF 6.3V", "Capacitor_SMD:CP_Elec_8x10", "NOPART99", MPN="1000uF 6.3V SMD electrolytic D8x10")[1]
    assert fp.fields["MPN"] == "NOPART99" and capacitors.of(V.part_text(fp.value, fp.lib_id, fp.fields), fp.lib_id).tech == "aluminium electrolytic"


def test_a_code_inside_the_displaced_number_is_no_value_of_the_board():
    from haslam.circuit import values as V
    from haslam.excite.models import inductance_of
    assert inductance_of("SRP5030-3R3M", "SRP5030-3R3M")[0] == pytest.approx(3.3e-6)
    assert inductance_of(*[_board("SRP5030-3R3M", "", "NOPART99")[1].value] * 2)[0] is None and V.inductance(_board("SRP5030-3R3M", "", "NOPART99")[1].value) is None


def two(ref, value, lib_id, a, b):
    from circuit_fixtures import fp
    return fp(ref, value, lib_id, [("1", a, "", "passive"), ("2", b, "", "passive")])


def _buck(value):
    from circuit_fixtures import board, fp
    p = lambda n, net, fn, t="passive": (n, net, fn, t)
    return board([fp("U1", value, "Package_TO_SOT_SMD:SOT-23-5", [p("1", "+5V", "VIN", "power_in"), p("2", "GND", "GND", "power_in"), p("3", "SW", "SW", "output"),
                                                                 p("4", "FB", "FB", "input"), p("5", "+5V", "EN", "input")]),
                  two("L1", "4.7uH", "Inductor_SMD:L_4x4mm", "SW", "+3V3"), two("C1", "10uF", "Capacitor_SMD:C_0805_2012Metric", "+5V", "GND"),
                  two("C2", "22uF", "Capacitor_SMD:C_0805_2012Metric", "+3V3", "GND"), two("R1", "100k", "Resistor_SMD:R_0402_1005Metric", "+3V3", "FB"),
                  two("R2", "22k", "Resistor_SMD:R_0402_1005Metric", "FB", "GND")])


def _shape(b, number=None):
    from haslam.circuit import brief
    r = brief.build(b, facts={"parts": {"U1": {"mpn": number}}} if number else False)
    part = next(p for p in r["parts"].values() if p["ref"] == "U1")
    rows = [a for a in r["assumptions"] if a["subject"] == "U1" and a["what"] == "kind"]
    return (part["kind"], part["subtype"]), [s["class"] for s in r["structures"] if s["kind"] == "commutation_cell"], \
        [n for n, d in r["nets"].items() if d["role"] == "switch_node"], rows, r


@pytest.mark.parametrize("number", ("LM22677TJ-5.0", "LM2831ZMF", "LM2595T-3.3", "TPS62130", "TMI3112", "FR9888", "SCT2430", "NOPART99"))
def test_a_stated_regulator_keeps_its_cell_and_switch_node(number):
    """By the class of its record, without one by what the board says, which is told. The number took the kind away, the cell and the switch node with it."""
    from haslam.circuit.resolve import questions_text
    from haslam.parts import identity as I
    was, now = _shape(_buck("TPS62133")), _shape(_buck("TPS62133"), number)
    assert was[:3] == now[:3] == (("ic", "regulator_switching"), ["buck"], ["SW"])
    assert bool(now[3]) == (I.kind_of(number) is None)
    assert not now[3] or number in now[3][0]["basis"] and "taken from the board" in now[3][0]["basis"] and number in questions_text(now[4])


def test_a_record_against_the_boards_kind_holds_and_is_told():
    kind, cells, _, rows, _ = _shape(_buck("TPS62133"), "AMS1117-3.3")
    assert kind == ("ic", "regulator_linear") and "AMS1117-3.3 (class regulator) says ic (regulator_linear)" in rows[0]["basis"] and "the record is taken" in rows[0]["basis"]


def test_the_boards_own_number_changes_nothing():
    """Nor does an orderable variant of it: another reel of the same part."""
    import json
    from haslam.circuit import brief

    def clean(r):
        r = {k: v for k, v in r.items() if k != "facts"}
        r["summary"] = {k: v for k, v in r["summary"].items() if k != "runtime_s"}
        return json.dumps(r, sort_keys=True, default=str)
    for value, number in (("TPS62130RGTR", "TPS62130RGTR"), ("TPS62130RGTR", "TPS62130RGTT"), ("TPS62130RGTR (3A)", "TPS62130RGTR"), ("NOSUCH4711", "NOSUCH4711")):
        assert clean(_shape(_buck(value))[4]) == clean(_shape(_buck(value), number)[4]), (value, number)
    b = _buck("TPS62133")
    b.footprints[4].fields = {"MPN": "FRC0402J1R0 TS"}
    assert clean(brief.build(b, facts=False)) == clean(brief.build(b, facts={"parts": {b.footprints[4].ref: {"mpn": "FRC0402J1R0 TS"}}}))
    from haslam.parts import identity as I
    assert not I.own("XL1509-3.3E1", "XL1509-5.0E1") and not I.own("1N5819", "1N5819/SS14") and not I.own("LM2596S-5.0", "LM2596")
    assert I.own("LM2596S-5.0", "LM2596", ["LM2596S-5.0"])
    assert I.own("MCP1703T-3302", "MCP1703T-3302 LDO 72dB-PSRR")


def test_a_controller_that_only_its_record_names_is_recognised_from_the_boards_own_text():
    """No naming rule knows it; the class of its record does, for the board's own text as for a stated number."""
    from haslam.circuit.netlist import Netlist
    from haslam.circuit.roles import named_subtype
    from haslam.parts import identity as I, library
    part = lambda number: Netlist.from_board(_buck(number)).parts["U1"]
    numbers = [library.load(p)["mpn"] for p in sorted((library.ROOT / "controller").glob("*.json"))[::60]]
    unnamed = [n for n in numbers if " " not in n and (I.kind_of(n) or ("", ""))[1] == "regulator_switching" and named_subtype(part(n))[0] is None]
    assert unnamed
    for number in unnamed:
        kind, cells, nodes, rows, _ = _shape(_buck(number))
        assert kind == ("ic", "regulator_switching") and cells and nodes == ["SW"] and not rows, number


def test_a_sample_of_all_controller_records_keeps_or_makes_the_cell():
    from haslam.parts import identity as I, library
    lost = []
    for path in sorted((library.ROOT / "controller").glob("*.json"))[::60]:
        number = library.load(path)["mpn"]
        sub = I.kind_of(number).subtype
        for value in ("TPS62133", "U_REG"):
            got = _shape(_buck(value), number)
            if sub == "regulator_switching" and (got[1] != ["buck"] and got[1] != ["boost"] or got[2] != ["SW"]):
                lost.append((number, value, got[:3]))
    assert not lost


def _module(value, lib="Converter_DCDC:X", names=("GND", "VIN", "0V", "VOUT")):
    from circuit_fixtures import board, fp
    J = lambda ref, v, g: fp(ref, "Conn_01x02", "Connector:Conn_01x02", [("1", v, "", ""), ("2", g, "", "")])
    return board([fp("U1", value, lib, [(str(i + 1), n, f, "") for i, (n, f) in enumerate(zip(("GND", "+5V", "GNDD", "+5VD"), names))]),
                  J("J1", "+5V", "GND"), J("J2", "+5VD", "GNDD"), two("C1", "10uF", "Capacitor_SMD:C_0805_2012Metric", "+5V", "GND"),
                  two("C2", "10uF", "Capacitor_SMD:C_0805_2012Metric", "+5VD", "GNDD")])


@pytest.mark.parametrize("number, isolated", (("RFM-0505S", True), ("TDN 5-0912WI", True), ("VRB1212S-6WR3", True), ("LMZM23601", False)))
def test_an_isolated_converter_makes_no_cell(number, isolated):
    """Its record says so (isolation_kV), for a stated number and for the board's own. A module that is not isolated keeps its cell."""
    from haslam.circuit.part_limits import limits
    assert limits(number).get("isolated", False) == isolated
    assert _shape(_module("LMZM23601"), number)[1] == _shape(_module(number))[1] == ([] if isolated else ["buck"])


def test_an_inductor_behind_an_isolated_converter_is_a_filter():
    from circuit_fixtures import board
    b = _module("ROE-0505S", names=[""] * 4)
    b.footprints[0].pads[3].net = "Net-(C2-Pad1)"
    got = _shape(board(b.footprints + [two("L1", "4.7uH", "Inductor_SMD:L_4x4mm", "Net-(C2-Pad1)", "+5VD"), two("C3", "10uF", "Capacitor_SMD:C_0805_2012Metric", "+5VD", "GNDD")]))
    assert got[1] == [] and got[2] == []


def test_the_lines_of_a_protection_record_tell_an_array():
    from haslam.parts import identity as I
    assert [I.kind_of(n).subtype for n in ("TPD4S012DRYR", "SMF5.0A")] == ["esd_array", "tvs"]


def test_a_charge_pump_without_an_inductor_is_one():
    from haslam.parts import identity as I
    assert I.kind_of("AP3602A").subtype == "charge_pump" and I.kind_of("TPS61023").subtype == "regulator_switching"


@pytest.mark.parametrize("number, what", (("TPS61023DRLR", "a boost converter"), ("AMS1117-3.3", "regulator_linear"), ("RFM-0505S", "an isolated converter, which switches nothing outside itself"),
                                          ("TPS62130", None), ("LMZM23601", None)))
def test_a_stated_converter_that_contradicts_its_circuit_is_told(number, what):
    """The circuit decides the cell; the number that cannot make it is not passed over."""
    _, cells, _, rows, _ = _shape(_buck("TPS62133"), number)
    assert cells == ["buck"]
    told = [r["basis"] for r in rows if "the cell is kept, so the number or the circuit is wrong" in r["basis"]]
    assert bool(told) == bool(what) and (not what or f"says {what}, the board's circuit around it is a buck cell" in told[0])


def test_the_function_word_of_a_board_record_does_not_outvote_a_kind_that_the_text_names():
    from circuit_fixtures import board, fp
    from haslam.circuit import brief
    from haslam.parts import identity as I
    pins = [("1", "SD", "SD", "output"), ("2", "+3V3", "VDD", "power_in"), ("3", "GND", "GND", "power_in"), ("4", "SCK", "SCK", "input"), ("5", "WS", "WS", "input")]
    part = lambda ref, value: next(iter(brief.build(board([fp(ref, value, "Sensor_Audio:InvenSense_ICS-43434-6_3.5x2.65mm" if ref == "MK1" else "", pins)]), facts=False)["parts"].values()))
    assert (I.kind_of("ICS-43434").subtype, I.kind_of("ICS-43434").coarse) == ("sensor", True) and part("MK1", "ICS-43434")["kind"] == "microphone"


@pytest.mark.parametrize("number, turned", (("TPS61023DRLR", True), ("MT3608", True), ("TPS61088RHLR", True), ("TPS62130", False), ("NOPART99", False)))
def test_a_stated_number_that_turns_an_unnamed_cell_round_is_told(number, turned):
    """Without pin names the record's topology is a vote for the cell's class, so the cell agrees with a wrong number by itself."""
    from circuit_fixtures import board, fp
    b = board([fp("U1", "TPS62133", "Package_TO_SOT_SMD:SOT-23-6", [("1", "GND", "", ""), ("2", "SW", "", ""), ("3", "/A", "", ""), ("4", "FB", "", ""), ("5", "/A", "", ""), ("6", "BST", "", "")]),
               two("L1", "4.7uH", "Inductor_SMD:L_4x4mm", "SW", "/B"), two("C1", "10uF", "Capacitor_SMD:C_0805_2012Metric", "/A", "GND"),
               two("C2", "22uF", "Capacitor_SMD:C_0805_2012Metric", "/B", "GND"), two("C3", "100nF", "Capacitor_SMD:C_0402_1005Metric", "BST", "SW"),
               two("R1", "100k", "Resistor_SMD:R_0402_1005Metric", "/B", "FB"), two("R2", "22k", "Resistor_SMD:R_0402_1005Metric", "FB", "GND")])
    assert _shape(b)[1] == ["buck"]
    _, cells, _, _, r = _shape(b, number)
    told = [a["basis"] for a in r["assumptions"] if "without it the circuit reads as a buck" in a["basis"]]
    assert cells == (["boost"] if turned else ["buck"]) and len(told) == turned and all(f"with the stated {number}" in t for t in told)


def test_the_record_of_the_boards_own_module_decides_its_cell():
    """The words of older rules read 'RAC' in 'TRACO' as a mains module; the record of a TSR 1 says a step-down one."""
    own = _module("TSR1-2433 TRACO", names=("GND", "VIN", "GND", "VOUT"))
    own.footprints[0].pads[2].net = "GND"
    assert _shape(own)[1] == ["buck"]


def test_a_stated_number_without_a_record_leaves_an_isolated_module_isolated():
    assert _shape(_module("RFM-0505S", names=[""] * 4), "NOPART99")[1] == [] == _shape(_module("RFM-0505S"), "NOPART99")[1]


def test_the_current_of_a_net_does_not_depend_on_who_read_the_board_before():
    from circuit_fixtures import board, fp
    from haslam.circuit import brief
    from haslam.physics import net_current as N
    said = {"parts": {"F1": {"mpn": "nanoSMDC020F"}}}

    def ask(before):
        b = board([two("F1", "MF-MSMF050", "Fuse:Fuse_1812_4532Metric", "VBUS", "+5V"), fp("J1", "USB_B", "Connector_USB:USB_B", [("1", "VBUS", "VBUS", "power_out"), ("4", "GND", "GND", "power_in")]),
                   fp("U1", "ATmega328P", "Package_QFP:TQFP-32", [("1", "+5V", "VCC", "power_in"), ("2", "GND", "GND", "power_in")])])
        if before:
            F.name_parts(b, before)
        return N.part_ratings(b, brief.build(b, facts=said), "+5V", said)
    assert ask(None) == ask(said) and ask(None)[0][0][0] == .2


def test_the_stage_library_keys_a_stated_controller():
    from haslam.stage import library as LB
    fp = NS(ref="U1", value="TPS62133", lib_id="", fields={})
    b = NS(footprints=[fp], nets=[])
    was = LB.board_features(b)
    assert LB.part_key(fp, "LM2831ZMF") == "LM2831"
    F.name_parts(b, {"parts": {"U1": {"mpn": "LM2831ZMF"}}})
    assert LB.part_key(fp) == "LM2831" and LB.board_features(b) == was


@pytest.mark.parametrize("text, mpn, exact", (("BSH103", "BSH103,215", True), ("BSH103,215", "BSH103,215", True), ("BAT85 30V", "BAT85,133", True),
                                              ("Q BSH103 SOT-23", "BSH103,215", True), ("2N7002,215", "2N7002,215", True)))
def test_a_number_is_found_without_the_ordering_code_behind_its_comma(text, mpn, exact):
    from haslam.parts import board, identity
    paths, whole, _ = board.full(text)
    assert [p.stem for p in paths] == [mpn] and whole is exact
    assert identity.same(text.split()[0], mpn) or not identity.names_a_part(text.split()[0])


def test_the_ordering_code_is_not_read_into_other_texts():
    """2N7002 is a record of its own; a text of one value and one rating names no part; a slash gives alternatives; a number is not cut short."""
    from haslam.parts import board, identity
    assert [p.stem for p in board.full("2N7002")[0]] != ["2N7002,215"]
    assert not any(board.full(t)[0] for t in ("10uF,25V", "100nF,50V X7R", "120R,3A", "BSH10", "BSH1032"))
    assert {p.stem for p in board.full("BAT85/BAT86")[0]} == {"BAT85,133", "BAT86,133"} and not board.full("BAT85/BAT86")[1]
    assert [p.stem for p in identity.paths_of("TCR2EF25")] == ["TCR2EF25,LM(CT"]
    assert not identity.paths_of("BSH10") and identity.paths_of("BSH103") == identity.paths_of("BSH103,215")


def _own(tmp_path, parts, mpns):
    """A board whose own intent file states part numbers, and the same board without one."""
    import json

    from circuit_fixtures import board
    for i, said in enumerate((mpns, None)):
        b = board(parts())
        b.path = str(tmp_path / str(i) / "b.kicad_pcb")
        (tmp_path / str(i)).mkdir()
        if said:
            F.sidecar(b.path).write_text(json.dumps({"schema": "haslam.intent/1", "generation": 1, "terms": [], "facts": {"parts": said}}))
        yield b


def test_the_simulated_passives_are_the_stated_parts(tmp_path):
    """sim.design read the board as filed: the inductor of the brief was another part than the one simulated."""
    from circuit_fixtures import C, L
    from haslam.sim import design as D
    stated, plain = _own(tmp_path, lambda: [L("L1", "L_buck", "SW", "+3V3"), C("C1", "10uF", "+3V3", "GND")],
                         {"L1": {"mpn": "XAL4020-222MEC", "DCR_ohm": 0.035}, "C1": {"mpn": "CGA5L3X5R1V106K160AB"}})
    at = {p.ref: p for p in D.build(stated).parts}
    assert at["L1"].value == pytest.approx(2.2e-6) and at["L1"].esr == pytest.approx(0.035) and at["C1"].value == pytest.approx(10e-6)
    assert D.build(plain).skipped["L1"].startswith("inductance unreadable") and D.build(stated, facts={}).skipped == D.build(plain).skipped
    assert {f.ref: f.value for f in stated.footprints} == {f.ref: f.value for f in plain.footprints}       # as filed again afterwards


def test_the_buses_and_the_antennas_are_those_of_the_stated_parts(tmp_path):
    from circuit_fixtures import fp
    from haslam.bus import detect
    from haslam.place import antenna
    chip = lambda: [fp("U1", "RAM", "lib:X", [(str(i), f"N{i}", "", "") for i in range(1, 9)]),
                    fp("U3", "RF_SEL", "lib:Y", [("1", "RF", "", ""), ("2", "GND", "", "")])]
    stated, plain = _own(tmp_path, chip, {"U1": {"mpn": "MT41K256M16TW-107"}, "U3": {"mpn": "2450AT18A100E"}})
    cls = lambda b: detect.detect_board(b).part["U1"]["cls"]
    assert cls(stated) == "dram" and cls(plain) != "dram" and detect.detect_board(stated, facts={}).part["U1"]["cls"] == cls(plain)
    assert len(antenna.antenna_parts(stated)) == 1 and not antenna.antenna_parts(plain)
