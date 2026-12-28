# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A 0-ohm link fitted in a bead's or an inductor's position is a 0-ohm resistor to every reader (haslam.circuit.values.zero_ohm):
the bead model scales with the impedance at 100 MHz and gave exactly 0 ohm, which stopped the field solve ("Factor is
exactly singular"); a bead valued '0' read as 600 ohm and an inductor valued '0R' as 10 uH."""
import types

import numpy as np
import pytest

import critical_fixtures as CF
from haslam.board.kicad_file import load
from haslam.circuit import roles as R
from haslam.circuit import values as V
from haslam.circuit.brief import build
from haslam.circuit.resolve import questions_text
from haslam.em import solve as ES
from haslam.em.mesh import Lumped
from haslam.excite import models as M
from haslam.intent import objective as OBJ
from haslam.sim import design as D


@pytest.mark.parametrize("text", ["0", "0R", "0.0", "0R0", "0 ohm", "0Ω", "THT-0ohm", "0402/0R/5%", "0R_0402", "0R/R0402",
                                  "0R link", "R_0402_0", "0E", "0E,1206"])
def test_a_field_that_says_zero_and_nothing_else_is_a_link(text):
    assert V.zero_ohm(text) and V.resistance(text) == 0


@pytest.mark.parametrize("text", ["", None, "TDK_MMZ1608S601ATA00_0_0", "IHLP1212_470n_0", "PCV-0-223-10L", "0.47uH", "0R05",
                                  "0.1 Ohm, 0805", "0.5A 60R", "R0402", "Bit0", "0pF", "10R", "600R", "0nH", "0u", "0H", "10E",
                                  "0E/NC", "3313J-1-103E"])
def test_a_zero_inside_another_value_is_not(text):
    assert not V.zero_ohm(text)


def _z(tmp_path, monkeypatch, ref, value, lib):
    """The elements of the circuit model, the brief and the simulator's design with a part between +3V3 and /VDDA."""
    pads = [("1", "+3V3", -0.5, 0.0, 0.5, 0.6, "smd", 0.0, "", "passive"), ("2", "/VDDA", 0.5, 0.0, 0.5, 0.6, "smd", 0.0, "", "passive")]
    monkeypatch.setattr(CF, "PARTS", CF.PARTS + [(ref, value, lib, 134.0, 118.0, 0.0, pads, (0.9, 0.5))])
    b = load(str(CF.write_board(tmp_path)))
    br = build(b)
    e = next(e for e in M.build(b, br).circuit.elems if e.name == ref)
    return br, e, next(p for p in D.build(b, br).parts if p.ref == ref), next((p for p in D.build(b).parts if p.ref == ref), None)


BEAD, COIL, RES = "Inductor_SMD:L_0402_1005Metric", "Inductor_SMD:L_0402_1005Metric", "Resistor_SMD:R_0402_1005Metric"


@pytest.mark.parametrize("ref,value,lib", [("FB1", "0R", BEAD), ("FB1", "0", BEAD), ("FB1", "THT-0ohm", BEAD), ("L9", "0R", COIL),
                                           ("L9", "0", COIL), ("L9", "0 ohm", COIL), ("L9", "0E", COIL), ("L9", "0nH link", COIL),
                                           ("L9", "0nH", "Jumper:L_0402_1005Metric"), ("R9", "0E", RES)])
def test_a_link_gets_what_a_zero_ohm_resistor_gets(ref, value, lib, tmp_path, monkeypatch):
    (tmp_path / "r").mkdir()
    _, r, _, _ = _z(tmp_path / "r", monkeypatch, "R99", "0R", RES)
    br, e, with_brief, alone = _z(tmp_path, monkeypatch, ref, value, lib)
    w = 2 * np.pi * np.array([0.5e6, 100e6, 1e9])
    assert [e.z(x) for x in w] == [r.z(x) for x in w] and e.kind == r.kind == "R"
    assert abs(e.z(w[0])) > 0
    assert next(p for p in br["parts"].values() if p["ref"] == ref)["kind"] == "resistor"
    assert with_brief.kind == "R"
    assert alone.kind == "R" if alone else V.zero_inductance(value)     # without a brief the simulator has the value field only


@pytest.mark.parametrize("ref,value,kind", [("FB1", "600R", "FB"), ("L9", "4.7uH", "L")])
def test_a_real_bead_and_a_real_inductor_keep_their_models(ref, value, kind, tmp_path, monkeypatch):
    _, e, with_brief, alone = _z(tmp_path, monkeypatch, ref, value, BEAD)
    assert e.kind == with_brief.kind == alone.kind == kind


def test_the_solver_names_the_part_without_impedance():
    lump = [(0, 1, Lumped("a", "b", R=1.0, name="R1")), (1, 2, Lumped("FB2.1", "FB2.2", name="FB2", zf=lambda w: 0j))]
    net = types.SimpleNamespace(n_br=2, R=np.zeros(2), Lc=np.zeros(2), off={"l": 0}, lump=lump)
    with pytest.raises(ValueError, match=r"FB2 \(FB2\.1 to FB2\.2\)"):
        ES.System(types.SimpleNamespace(net=net), 0.5e6)


@pytest.mark.parametrize("value", ["600R", "0R"])
def test_the_net_behind_a_bead_position_stays_a_rail(value, tmp_path, monkeypatch):
    """A supply branch behind a filter position with capacitors on both sides is a rail, whether a bead or a link is fitted."""
    def two(ref, val, lib, x, y, a, b):
        return (ref, val, lib, x, y, 0.0, [("1", a, -0.5, 0.0, 0.5, 0.6, "smd", 0.0, "", "passive"),
                                           ("2", b, 0.5, 0.0, 0.5, 0.6, "smd", 0.0, "", "passive")], (0.9, 0.5))
    monkeypatch.setattr(CF, "PARTS", CF.PARTS + [two("FB1", value, BEAD, 134.0, 118.0, "+3V3", "Net-(C31-Pad1)"),
                                                 two("C31", "1uF", "Capacitor_SMD:C_0402_1005Metric", 134.0, 121.0, "Net-(C31-Pad1)", "GND"),
                                                 two("C32", "100nF", "Capacitor_SMD:C_0402_1005Metric", 134.0, 123.0, "Net-(C31-Pad1)", "GND")])
    br = build(load(str(CF.write_board(tmp_path))))
    assert br["nets"]["Net-(C31-Pad1)"]["role"] == "rail"
    assert next(p for p in br["parts"].values() if p["ref"] == "C31")["role"] == "decoupling"


@pytest.mark.parametrize("value", ["0u", "0nH", "0H"])
def test_an_inductance_of_zero_is_an_unfilled_value(value, tmp_path, monkeypatch):
    """No link: an inductor of unknown value, as one without a value, and asked for."""
    assert V.zero_inductance(value) and V.inductance(value) is None
    (tmp_path / "n").mkdir()
    blank = _model(tmp_path / "n", monkeypatch, CF.PARTS + [_l9("L")])[1]
    br, bd = _model(tmp_path, monkeypatch, CF.PARTS + [_l9(value)])
    e, n = _elem(bd, "L9"), _elem(blank, "L9")
    assert e.kind == n.kind == "L" and e.z(1e6) == n.z(1e6)
    _asked(br, bd, "L9", value, converter=False)


def _l9(value):
    return ("L9", value, COIL, 134.0, 118.0, 0.0, [("1", "+3V3", -0.5, 0.0, 0.5, 0.6, "smd", 0.0, "", "passive"),
                                                   ("2", "/VDDA", 0.5, 0.0, 0.5, 0.6, "smd", 0.0, "", "passive")], (0.9, 0.5))


def _model(path, monkeypatch, parts):
    with monkeypatch.context() as m:
        m.setattr(CF, "PARTS", parts)
        b = load(str(CF.write_board(path)))
    br = build(b)
    return br, M.build(b, br)


def _elem(bd, ref):
    return next(e for e in bd.circuit.elems if e.name == ref)


def _asked(br, bd, ref, value, converter):
    """The part, what its field says and that the inductance must be stated: in both lists of assumptions and the questions."""
    row = next(r for r in br["assumptions"] if r["subject"] == ref)
    assert row["what"] == "L" and row["value"] == M.L_DEFAULT and f"'{value}'" in row["basis"] and "state its inductance" in row["basis"]
    assert f"value field of {ref}" in questions_text(br)
    assert any(a.startswith(f"{ref}: value '{value}'") and "assumed" in a for a in bd.assumptions)
    ev = {"questions": M.inductance_questions(bd)}
    q = OBJ._questions(ev, {}, [], [])[0]
    assert ref in q["ask"] and f"'{value}'" in q["ask"] and "state it" in q["ask"]
    assert q["id"] == (f"Q-value-{ref}" if converter else "Q-value-inductors")


@pytest.mark.parametrize("named", [True, False])
@pytest.mark.parametrize("value", ["0", "0R", "0u", "0nH"])
def test_a_converter_keeps_its_cell_when_its_inductor_says_zero(value, named, tmp_path, monkeypatch):
    """The switch pin, by its name or as the unnamed pin of a switching regulator, cannot run into a link."""
    def cells(path, v):
        parts = [(p[0], v, *p[2:]) if p[0] == "L1" else p for p in CF.PARTS]
        if not named:
            parts = [(*p[:6], [(*q[:8], "", "") for q in p[6]], *p[7:]) if p[0] == "U1" else p for p in parts]
        br, bd = _model(path, monkeypatch, parts)
        return br, bd, [(s["id"], s["excite"]["V"], s["excite"]["I"]) for s in br["structures"] if s["kind"] == "commutation_cell"]
    (tmp_path / "n").mkdir()
    _, blank, want = cells(tmp_path / "n", "L")
    br, bd, got = cells(tmp_path, value)
    assert got == want and len(got) == 1
    assert _elem(bd, "L1").kind == "L" and _elem(bd, "L1").z(1e6) == _elem(blank, "L1").z(1e6)
    _asked(br, bd, "L1", value, converter=True)


def test_a_record_name_that_says_nothing_leaves_the_switch_pin_unnamed(tmp_path, monkeypatch):
    """The parts library calls the switch pin L: the unfilled inductor on it is still no link."""
    u1 = next(p for p in CF.PARTS if p[0] == "U1")
    l1 = next(p for p in CF.PARTS if p[0] == "L1")
    ends = {q[1] for q in l1[6]}
    names = {str(q[0]).upper(): "L" if q[1] in ends else "GND" if q[1] == "GND" else f"X{i}" for i, q in enumerate(u1[6])}
    monkeypatch.setattr(R, "_record_pins", lambda text: (("U1", names, set(), set()),))
    bare = (*u1[:6], [(*q[:8], "", "") for q in u1[6]], *u1[7:])
    br, bd = _model(tmp_path, monkeypatch, [bare if p[0] == "U1" else (p[0], "0", *p[2:]) if p[0] == "L1" else p for p in CF.PARTS])
    assert [s["kind"] for s in br["structures"]].count("commutation_cell") == 1 and _elem(bd, "L1").kind == "L"


def test_an_unfilled_inductor_with_a_part_number_takes_its_value(tmp_path, monkeypatch):
    br, bd = _model(tmp_path, monkeypatch, [(p[0], "0", "Inductor_SMD:SRP7028A-1R8M", *p[3:]) if p[0] == "L1" else p for p in CF.PARTS])
    assert bd.inductors["L1"]["L"] == pytest.approx(1.8e-6) and not bd.L_unstated
    assert not any(r["subject"] == "L1" for r in br["assumptions"])
