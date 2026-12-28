# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A part number of digits only in a value field is no value (haslam.circuit.values.order_number): a bead valued '742792625' read as an
inductor of 743 H with a winding of 168 megohm, which cut a Wi-Fi module off its rail, and an electrolytic '865080142007' as 0.87 F."""
import pytest

import critical_fixtures as CF
from haslam.board.kicad_file import load
from haslam.circuit import values as V
from haslam.circuit.brief import build
from haslam.excite import models as M
from haslam.intent import objective as OBJ
from haslam.parts import board as PB

L0603, C0402 = "Inductor_SMD:L_0603_1608Metric", "Capacitor_SMD:C_0402_1005Metric"


@pytest.mark.parametrize("kind,text", [
    ("inductance", "742792625"), ("inductance", "74279204"), ("inductance", "74479335329222"), ("inductance", "2773001112"),
    ("inductance", "744 777 004"), ("inductance", "744-777-004"), ("inductance", "744.777.004"), ("inductance", "Wurth 74438323047"),
    ("inductance", "WE_7447798720"), ("inductance", "WE-744232090"), ("inductance", "Wurth 744 777 004"), ("inductance", "744777004 1210"),
    ("inductance", "742792662 / PE-0603FB102ST"), ("inductance", "74404300000"), ("inductance", "1206"), ("inductance", "0805"),
    ("capacitance", "865080142007"), ("capacitance", "885012206075"), ("capacitance", "7343"), ("capacitance", "0603"),
    ("resistance", "9238727"), ("resistance", "282837-4"), ("resistance", "744 777 004"), ("resistance", "Yageo 301010000"),
    ("frequency", "830108208709"), ("frequency", "0472720001"),
])
def test_a_number_that_no_such_part_has_is_no_value(kind, text):
    assert V.order_number(text, kind) and getattr(V, kind)(text) is None and V.ambiguity(text, kind) is None


@pytest.mark.parametrize("kind,text,want", [
    ("resistance", "100", 100.0), ("resistance", "4700", 4700.0), ("resistance", "0", 0.0), ("resistance", "1000000", 1e6),
    ("resistance", "18000000", 18e6), ("resistance", "499000", 499e3), ("resistance", "84500", 84.5e3), ("resistance", "4992", 49.9e3),
    ("resistance", "103", 10e3), ("resistance", "1 000 000", 1.0), ("resistance", "1.000.000", 1e6), ("resistance", "0402,22", 22.0),
    ("resistance", "100 0805", 100.0), ("resistance", "100-330", 100.0), ("resistance", "1000-3300", 1000.0),
    ("resistance", "0R / RC0402JR-070RL / 301010000", 0.0), ("resistance", "1608 10K", 10e3),
    ("capacitance", "104", 100e-9), ("capacitance", "22000", 22e-9), ("capacitance", "1000", 1e-9), ("capacitance", "0.0001", 100e-12),
    ("capacitance", "100nF 885012207016", 100e-9), ("capacitance", "4u7", 4.7e-6), ("capacitance", "47uf / TAJC476K006RNJ / 302020005", 47e-6),
    ("inductance", "101", 100e-6), ("inductance", "22uH 74437368220", 22e-6), ("inductance", "0.47uH/5A 744043", 0.47e-6), ("inductance", "2200", 2.2e-3),
    ("frequency", "32768", 32768.0), ("frequency", "14318180", 14.31818e6), ("frequency", "100000000", 100e6), ("frequency", "40MHz/306011364", 40e6),
])
def test_values_and_codes_stay_values(kind, text, want):
    assert V.order_number(text, kind) is None and getattr(V, kind)(text) == pytest.approx(want)


@pytest.mark.parametrize("fields,want", [
    ({"Val": "470n/3.4A", "MPN": "784383240047", "Size": "2x2.5"}, 470e-9), ({"L (µH)": "1.5", "Critical Parameter": "1.5 µH"}, 1.5e-6),
    ({"MPN": "742792625"}, None), ({"Val": "470n", "Comment": "1uH"}, None)])
def test_another_field_that_states_the_value(fields, want):
    got = V.field_value(fields, "inductance")
    assert got is None if want is None else got[0] == pytest.approx(want)


@pytest.mark.parametrize("text", ["744393465100", "744 393 465 100", "744-393-465-100", "744.393.465.100", "WE-744393465100", "WE_744393465100",
                                  "Wurth 744 393 465 100 Inductor_SMD:L_0805"])
def test_the_library_knows_the_number_however_it_is_written(text):
    assert PB.passive_path(text).stem == "744393465100"


def test_a_longer_number_is_not_the_part():
    assert PB.passive_path("7443934651001") is None and PB.passive_path("1744393465100") is None


def _part(ref, value, lib, a="+3V3", b="/VDDA"):
    return (ref, value, lib, 134.0, 118.0, 0.0, [("1", a, -0.5, 0.0, 0.5, 0.6, "smd", 0.0, "", "passive"),
                                                 ("2", b, 0.5, 0.0, 0.5, 0.6, "smd", 0.0, "", "passive")], (0.9, 0.5))


def _model(path, monkeypatch, *parts):
    monkeypatch.setattr(CF, "PARTS", CF.PARTS + list(parts))
    b = load(str(CF.write_board(path)))
    br = build(b)
    return br, M.build(b, br)


@pytest.mark.parametrize("ref,value,lib,kind,quantity", [
    ("L9", "742792625", L0603, "inductor", "inductance"), ("L9", "742 792 625", L0603, "inductor", "inductance"),
    ("FB9", "742792040", L0603, "ferrite", "impedance"), ("C99", "885012206075", C0402, "capacitor", "capacitance"),
    ("L9", "742792662", "Resistor_SMD:R_0603_1608Metric", "inductor", "inductance"),
    ("FB9", "742792097", "Resistor_SMD:R_0805_2012Metric", "ferrite", "impedance")])
def test_an_unknown_number_is_assumed_and_asked_for(ref, value, lib, kind, quantity, tmp_path, monkeypatch):
    br, bd = _model(tmp_path, monkeypatch, _part(ref, value, lib))
    part = next(p for p in br["parts"].values() if p["ref"] == ref)
    lo, typ, hi = V.class_value(quantity, lib)
    assert part["kind"] == kind and part["attrs"]["value_unstated"]["value"] == typ
    row = next(r for r in br["assumptions"] if r["subject"] == ref)
    assert row["what"] == quantity and row["interval"] == [lo, hi] and f"'{value}'" in row["basis"] and row["source"] == "prior"
    assert not any(r["ref"] == ref for r in br["summary"]["ambiguous_values"])
    q = next(q for q in OBJ._questions({"questions": M.inductance_questions(bd)}, {}, [], []) if q["id"] == f"Q-value-{ref}")
    assert f"'{value}'" in q["ask"] and ref in q["ask"]
    e = next(e for e in bd.circuit.elems if e.name == ref)
    assert abs(e.z(1.0)) < 10.0 if kind != "capacitor" else e.par["C_nominal"] == typ
    if kind == "inductor":
        d = bd.inductors[ref]
        assert d["lo"] < d["DCR"] < d["hi"] < 10.0


def test_a_bead_named_by_letters_and_digits_on_a_resistors_pads(tmp_path, monkeypatch):
    """'MFB-201209-0011PW' read as a resistor of 201 kohm in series with its supply."""
    br, bd = _model(tmp_path, monkeypatch, _part("L9", "MFB-201209-0011PW ", "Resistor_SMD:R_0805_2012Metric"))
    assert next(p for p in br["parts"].values() if p["ref"] == "L9")["kind"] == "inductor"
    assert abs(next(e for e in bd.circuit.elems if e.name == "L9").z(1.0)) < 10


@pytest.mark.parametrize("ref,value,lib,kind", [("L9", "100k", "Resistor_SMD:R_0603_1608Metric", "resistor"), ("L9", "100000", "Resistor_SMD:R_0603_1608Metric", "resistor"),
                                                ("R99", "9238727", "Resistor_SMD:R_0603_1608Metric", "resistor")])
def test_a_resistors_pads_say_resistor_otherwise(ref, value, lib, kind, tmp_path, monkeypatch):
    br, _ = _model(tmp_path, monkeypatch, _part(ref, value, lib))
    assert next(p for p in br["parts"].values() if p["ref"] == ref)["kind"] == kind


def test_the_same_number_on_two_parts_is_one_question(tmp_path, monkeypatch):
    br, bd = _model(tmp_path, monkeypatch, _part("L8", "742792625", L0603), _part("L9", "742792625", L0603, b="/VDDB"))
    assert [r["subject"] for r in br["assumptions"] if r["what"] == "inductance"] == ["L8, L9"]
    assert len(M.inductance_questions(bd)) == 1


def test_a_number_of_the_library_is_its_record(tmp_path, monkeypatch):
    br, bd = _model(tmp_path, monkeypatch, _part("L9", "744 393 465 100", L0603))
    assert "value_unstated" not in (next(p for p in br["parts"].values() if p["ref"] == "L9").get("attrs") or {})
    d = bd.inductors["L9"]
    p = PB._record(PB.passive_path("744393465100"))["params"]
    assert d["L"] == pytest.approx(p["inductance_uH"]["typ"] * 1e-6) and d["source"] == "part_table" and not bd.unstated


def test_a_value_in_another_field_is_the_value(tmp_path, monkeypatch):
    p = _part("L9", "784383240047", L0603)
    path = tmp_path / "b"
    path.mkdir()
    monkeypatch.setattr(CF, "PARTS", CF.PARTS + [p])
    b = load(str(CF.write_board(path)))
    next(f for f in b.footprints if f.ref == "L9").fields["Val"] = "470n/3.4A"
    bd = M.build(b, build(b))
    assert bd.inductors["L9"]["L"] == pytest.approx(470e-9) and not bd.unstated


@pytest.mark.parametrize("ref,value,lib", [("L9", "742792625", L0603), ("C99", "885012206075", C0402)])
def test_an_unknown_number_is_one_question_however_much_is_estimated_of_the_part(ref, value, lib, tmp_path, monkeypatch):
    """The generic parts estimate its winding or ESR for the assumed value; the advisor does not ask for its part number beside its value."""
    from haslam.excite import unknowns
    path = CF.write_board
    monkeypatch.setattr(CF, "PARTS", CF.PARTS + [_part(ref, value, lib)])
    b = load(str(path(tmp_path)))
    bd = M.build(b, build(b))
    assert [q["subject"] for q in M.inductance_questions(bd) if ref in q["subject"]] == [ref]
    assert not any(ref in r["refs"] for r in unknowns.rows(bd, b))
    if ref == "L9":                 # the spread of the assumed inductance is in that of the winding
        at_typ = M.inductor_dcr(bd.inductors[ref]["L"], value, *M.body_side(lib))
        assert bd.inductors[ref]["DCR"] == at_typ["DCR"] and bd.inductors[ref]["lo"] < at_typ["lo"] and bd.inductors[ref]["hi"] > at_typ["hi"]


def test_the_generic_parts_know_a_record_by_its_grouped_digits():
    from haslam.parts import generic
    assert generic.path_of("inductor", "744 393 465 100") == generic.path_of("inductor", "WE-744393465100") == PB.passive_path("744393465100")
