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
from haslam.circuit import values as V
from haslam.circuit.brief import build
from haslam.em import solve as ES
from haslam.em.mesh import Lumped
from haslam.excite import models as M
from haslam.sim import design as D


@pytest.mark.parametrize("text", ["0", "0R", "0.0", "0R0", "0 ohm", "0Ω", "THT-0ohm", "0402/0R/5%", "0R_0402", "0R/R0402",
                                  "0R link", "R_0402_0", "0nH", "0u"])
def test_a_field_that_says_zero_and_nothing_else_is_a_link(text):
    assert V.zero_ohm(text) and V.resistance(text) == 0


@pytest.mark.parametrize("text", ["", None, "TDK_MMZ1608S601ATA00_0_0", "IHLP1212_470n_0", "PCV-0-223-10L", "0.47uH", "0R05",
                                  "0.1 Ohm, 0805", "0.5A 60R", "R0402", "Bit0", "0pF", "10R", "600R"])
def test_a_zero_inside_another_value_is_not(text):
    assert not V.zero_ohm(text)


def _z(tmp_path, monkeypatch, ref, value, lib):
    """The elements of the circuit model, the brief and the simulator's design with a part between +3V3 and /VDDA."""
    pads = [("1", "+3V3", -0.5, 0.0, 0.5, 0.6, "smd", 0.0, "", "passive"), ("2", "/VDDA", 0.5, 0.0, 0.5, 0.6, "smd", 0.0, "", "passive")]
    monkeypatch.setattr(CF, "PARTS", CF.PARTS + [(ref, value, lib, 134.0, 118.0, 0.0, pads, (0.9, 0.5))])
    b = load(str(CF.write_board(tmp_path)))
    br = build(b)
    e = next(e for e in M.build(b, br).circuit.elems if e.name == ref)
    return br, e, next(p for p in D.build(b, br).parts if p.ref == ref), next(p for p in D.build(b).parts if p.ref == ref)


BEAD, COIL, RES = "Inductor_SMD:L_0402_1005Metric", "Inductor_SMD:L_0402_1005Metric", "Resistor_SMD:R_0402_1005Metric"


@pytest.mark.parametrize("ref,value,lib", [("FB1", "0R", BEAD), ("FB1", "0", BEAD), ("FB1", "THT-0ohm", BEAD), ("L9", "0R", COIL),
                                           ("L9", "0", COIL), ("L9", "0 ohm", COIL), ("L9", "0nH", COIL)])
def test_a_link_gets_what_a_zero_ohm_resistor_gets(ref, value, lib, tmp_path, monkeypatch):
    (tmp_path / "r").mkdir()
    _, r, _, _ = _z(tmp_path / "r", monkeypatch, "R99", "0R", RES)
    br, e, with_brief, alone = _z(tmp_path, monkeypatch, ref, value, lib)
    w = 2 * np.pi * np.array([0.5e6, 100e6, 1e9])
    assert [e.z(x) for x in w] == [r.z(x) for x in w] and e.kind == r.kind == "R"
    assert abs(e.z(w[0])) > 0
    assert next(p for p in br["parts"].values() if p["ref"] == ref)["kind"] == "resistor"
    assert with_brief.kind == alone.kind == "R"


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
