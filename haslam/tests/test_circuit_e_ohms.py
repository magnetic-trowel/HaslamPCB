# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""E for ohm in value fields ('330E' = 330 ohm, haslam.circuit.values.e_ohms): it read as nothing, so the circuit took 1 kOhm for
such a resistor and 600 ohm for such a bead. The strings marked `corpus` are value fields of real boards."""
import numpy as np
import pytest

import critical_fixtures as CF
from haslam.board.kicad_file import load
from haslam.circuit import values as V
from haslam.circuit.brief import build
from haslam.excite import models as M

CORPUS = {"100E": 100, "470E": 470, "10E": 10, "330E": 330, "390E": 390, "47E": 47, "120E": 120, "130E": 130, "22E": 22, "27E": 27,
          "220E": 220, "470E,1206": 470, "10E,1206": 10, "150E": 150, "2E": 2, "240E": 240, "49.9E": 49.9, "91E": 91, "300E": 300,
          "90E": 90, "0E": 0, "150E/800mA": 150}
CORPUS_NOT = ["3314J-1-503E 50K", "TC33X-2-204E", "3313J-1-103E", "TC33X-2-103E", "SW_MEC_5E", "MCP1501T-30E", "MCP111-450E/TO", "BT136-600E",
              "ESP-12E", "ACPL-217-500E", "TS-1188E 6C81", "R-78E5-0.5", "MT47H128M8SH-25E IT_M"]


@pytest.mark.parametrize("text,ohm", [*CORPUS.items(), ("4E7", 4.7), ("0E1", 0.1), ("49,9E", 49.9), ("330E 1/4W", 330), ("330E 1%", 330),
                                      ("0603 330E", 330), ("600E", 600), ("R_0402_330E", 330), ("330E_0603", 330)])
def test_e_reads_as_ohm(text, ohm):
    assert V.resistance(text) == pytest.approx(ohm)


@pytest.mark.parametrize("text", [*CORPUS_NOT, "WSL2512E", "CRCW060310K0FKEA", "CRCW0603-10E3", "10E-6", "1E+3", "4.7E3", "E24", "10E 47E"])
def test_e_in_an_exponent_or_a_part_number_is_no_ohm(text):
    assert V.e_ohms(text) == (None, None)


@pytest.mark.parametrize("text,two", [("1E3", (1.3, 1000)), ("10E6", (10.6, 10e6)), ("2E2", (2.2, 200)), ("103E", (103, 10e3)),
                                      ("204E", (204, 200e3))])
def test_two_readings_leave_the_value_unread(text, two):
    assert V.e_ohms(text)[0] is None and V.e_ohms(text)[1] == pytest.approx(two) and V.resistance(text) is None


@pytest.mark.parametrize("text,ohm", [("4K7", 4.7e3), ("330R", 330), ("0R05", 0.05), ("10k 1%", 10e3)])
def test_the_other_notations_read_as_before(text, ohm):
    assert V.resistance(text) == pytest.approx(ohm)


def _element(tmp_path, monkeypatch, ref, value, lib):
    pads = [("1", "+3V3", -0.5, 0.0, 0.5, 0.6, "smd", 0.0, "", "passive"), ("2", "/VDDA", 0.5, 0.0, 0.5, 0.6, "smd", 0.0, "", "passive")]
    tmp_path.mkdir(exist_ok=True)
    with monkeypatch.context() as m:
        m.setattr(CF, "PARTS", CF.PARTS + [(ref, value, lib, 134.0, 118.0, 0.0, pads, (0.9, 0.5))])
        b = load(str(CF.write_board(tmp_path)))
    bd = M.build(b, build(b))
    e = next(e for e in bd.circuit.elems if e.name == ref)
    return e.kind, e.z(2 * np.pi * 100e6), [a for a in bd.assumptions if a.startswith(f"{ref}:")]


R, FB = "Resistor_SMD:R_0402_1005Metric", "Inductor_SMD:L_0402_1005Metric"


@pytest.mark.parametrize("ref,lib,e,r", [("R99", R, "330E", "330R"), ("R99", R, "4E7", "4R7"), ("FB1", FB, "150E/800mA", "150R/800mA")])
def test_the_circuit_gets_what_the_r_notation_gives(ref, lib, e, r, tmp_path, monkeypatch):
    a, b = _element(tmp_path / "e", monkeypatch, ref, e, lib), _element(tmp_path / "r", monkeypatch, ref, r, lib)
    assert a == b and not a[2]


@pytest.mark.parametrize("ref,lib,value,said", [("R99", R, "1E3", "1.3 or 1000 ohm"), ("R99", R, "103E", "103 or 10000 ohm"),
                                                ("FB1", FB, "601E", "601 or 600 ohm")])
def test_an_ambiguous_value_is_assumed_and_said(ref, lib, value, said, tmp_path, monkeypatch):
    kind, z, notes = _element(tmp_path, monkeypatch, ref, value, lib)
    assert len(notes) == 1 and said in notes[0] and "assumed" in notes[0]
    if ref == "R99":
        assert z.real == pytest.approx(1e3)


@pytest.mark.parametrize("ref,lib,value,kind", [("X9", "Lib:0402", "49.9E", "resistor"), ("L9", FB, "150E", "ferrite"), ("L9", FB, "4.7uH", "inductor")])
def test_the_value_tells_the_kind_as_the_r_notation_does(ref, lib, value, kind):
    from haslam.circuit.netlist import Part
    from haslam.circuit.roles import classify_part
    part = lambda v: Part(ref=ref, refdes=ref, value=v, lib_id=lib, fields={}, attrs=frozenset(), pins=[], npads=2, sheet=None, uuid=None)      # noqa: E731
    assert classify_part(part(value))[0] == classify_part(part(value.replace("E", "R")))[0] == kind
