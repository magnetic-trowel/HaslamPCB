# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Component priors of haslam.excite.models: MLCC DC bias and ESR, polarized ESL and ESR (docs/research/physics/component-priors.md)."""
import pytest

from haslam.circuit import capacitors, values as V
from haslam.excite import models as M


# ----------------------------------------------------------------------------- MLCC
@pytest.mark.parametrize("C,v,size,lo,hi", [
    (10e-6, 5.0, "0402", 0.1, 0.3),       # decoupling-pdn.md: 10 uF 6.3 V 0402 X5R ~1.5 uF at 5 V
    (10e-6, 3.3, "0805", 0.6, 0.9),       # EPCI: 10 uF 6.3 V 0805 keeps 68-88 % at 3.3 V (3 vendors)
    (100e-9, 3.3, "0402", 0.85, 0.97),
    (100e-9, 5.0, "0603", 0.88, 1.0),
])
def test_mlcc_bias_factor_matches_vendor_points(C, v, size, lo, hi):
    k, _ = M.mlcc_bias_factor(C, v, size)
    assert lo <= k <= hi


def test_mlcc_bias_factor_physics():
    assert M.mlcc_bias_factor(10e-6, 0.0, "0402")[0] == 1.0
    assert M.mlcc_bias_factor(.68e-9, 12.0, "0402")[0] == 1.0          # unmarked below 1 nF: class 1
    assert M.mlcc_bias_factor(100e-9, 12.0, "0402", "C0G")[0] == 1.0
    ks = [M.mlcc_bias_factor(10e-6, 5.0, s)[0] for s in ("0402", "0603", "0805", "1206")]
    assert ks == sorted(ks)                                              # a bigger body loses less
    assert M.mlcc_bias_factor(10e-6, 5.0, "0805", "Y5V")[0] < M.mlcc_bias_factor(10e-6, 5.0, "0805", "X5R")[0]
    assert M.dielectric("100nF 50V X7R 0603") == "X7R" and M.dielectric("10pF NP0") == "C0G"


def test_mlcc_esr_falls_with_capacitance():
    assert M.mlcc_esr(100e-9) == pytest.approx(0.0316, rel=0.01)
    assert M.mlcc_esr(10e-6) == pytest.approx(0.00316, rel=0.01)
    assert M.mlcc_esr(1e-12) == 0.5 and M.mlcc_esr(1e-3) == 0.002


# ----------------------------------------------------------------------------- polarized
@pytest.mark.parametrize("lib,text,esl_nH,esr", [
    ("Capacitor_Tantalum_SMD:CP_EIA-3216-18_Kemet-A", "10uF", 1.2, 3.0),
    ("Capacitor_Tantalum_SMD:CP_EIA-7343-31_Kemet-D", "100uF", 2.7, 0.5),
    ("Capacitor_Tantalum_SMD:CP_EIA-7343-31_Kemet-D", "100uF T520 polymer", 2.7, 0.04),
    ("Capacitor_SMD:CP_Elec_6.3x5.8", "100uF", 4.0, 0.36),
    ("Capacitor_SMD:CP_Elec_10x10", "1000uF", 4.0, 0.08),
    ("Capacitor_THT:CP_Radial_D5.0mm_P2.00mm", "47uF", 10.0, 0.3),
    ("Capacitor_THT:CP_Radial_D10.0mm_P5.00mm", "1000uF", 20.0, 0.08),
    ("Capacitor_THT:CP_Radial_D18.0mm_P7.50mm", "4700uF", 34.0, 0.04),
])
def test_polarized_models_by_body(lib, text, esl_nH, esr):
    pkg = V.package(lib)
    is_a = capacitors.of(text, lib)
    assert is_a.polarized
    m = M.polar_model(pkg, is_a.tech, text)
    l, r, why = m["ESL"], m["ESR"], m["basis"]
    assert l * 1e9 == pytest.approx(esl_nH) and r == pytest.approx(esr) and why


def test_legacy_switch(monkeypatch):
    monkeypatch.delenv("HASLAM_PART_MODELS", raising=False)
    assert not M.legacy_parts()
    monkeypatch.setenv("HASLAM_PART_MODELS", "legacy")
    assert M.legacy_parts()


def test_an_unclassified_part_is_an_ic_only_with_a_supply_pin(tmp_path):
    """An 'unknown' part with more than 3 pads was an IC by pad count: a 4-pin tactile switch between 3V3 and GND got
    a die capacitance across the rail. Its pins now must say it draws supply (or say nothing at all)."""
    from test_excite_physics_set import _board, _fp, _pad
    from haslam.circuit import brief as B
    from haslam.excite import models as M
    pads = [_pad("1", 0, 1, "3V3", "A", "passive"), _pad("2", 1, 1, "3V3", "A", "passive"),
            _pad("3", 2, 2, "GND", "B", "passive"), _pad("4", 3, 2, "GND", "B", "passive")]
    b = _board(tmp_path, ["3V3", "GND"], [_fp("XX1", "Thing", "Lib:Thing", 10, pads, 1)])
    br = B.build(b)
    br["nets"]["3V3"].update(role="rail", volts=3.3)
    next(p for p in br["parts"].values() if p["ref"] == "XX1")["kind"] = "unknown"
    bd = M.build(b, br)
    assert "XX1" not in bd.ic_nodes
    pads[0] = _pad("1", 0, 1, "3V3", "VDD", "power_in")
    b = _board(tmp_path, ["3V3", "GND"], [_fp("XX1", "Thing", "Lib:Thing", 10, pads, 1)])
    bd = M.build(b, br)
    assert "XX1" in bd.ic_nodes


@ pytest.mark.parametrize("value", ["XAL4020-222MEC", "UNKNOWN-222"])
def test_an_unread_inductor_value_is_said(tmp_path, value):
    """Use the catalog for an exact MPN and disclose the fallback for an unknown winding."""
    from test_excite_physics_set import _board, _fp, _pad
    from haslam.circuit import brief as B
    from haslam.excite import models as M
    b = _board(tmp_path, ["SW", "OUT"], [_fp("L1", value, "Inductor_SMD:L_Coilcraft_XAL4020", 10,
                                             [_pad("1", 0, 1, "SW"), _pad("2", 2, 2, "OUT")], 1)])
    br = B.build(b)
    next(p for p in br["parts"].values() if p["ref"] == "L1")["kind"] = "inductor"
    bd = M.build(b, br)
    if value == "UNKNOWN-222":
        assert any(a.startswith(f"L1: value '{value}' unread; 10 uH assumed") for a in bd.assumptions)
        assert bd.inductors["L1"]["L"] == pytest.approx(10e-6)
    else:
        coil = bd.inductors["L1"]
        assert coil["source"] == "part_table"
        assert (coil["L"], coil["DCR"], coil["hi"]) == pytest.approx((2.2e-6, .0352, .0387))
        assert any(a.startswith("L1: 2.2 uH from its") for a in bd.assumptions) and not any("unread" in a for a in bd.assumptions)


def test_inductor_value_from_a_part_numbers_r_code():
    from haslam.excite.models import inductance_of
    assert inductance_of("SRP7028A-1R8M")[0] == pytest.approx(1.8e-6)
    assert inductance_of("SRP4020TA-R47M")[0] == pytest.approx(0.47e-6)
    assert inductance_of("2R2")[0] == pytest.approx(2.2e-6)
    assert inductance_of("4.7uH")[0] == pytest.approx(4.7e-6)
    for t in ("R1", "LED_R1", "0R0", "XAL4020-222MEC", "10R"):      # references, a jumper, an nH code: not read
        assert inductance_of(t)[0] is None, t


def test_inductor_body_side_from_the_footprint_name():
    from haslam.excite.models import body_side
    assert body_side("KiCad:INDPM7366X300N")[0] == pytest.approx((7.3 * 6.6) ** 0.5)
    assert body_side("lib:INDPM108102X400N")[0] == pytest.approx((10.8 * 10.2) ** 0.5) and body_side("INDPM135125X650N")[0] == pytest.approx((13.5 * 12.5) ** 0.5)
    assert body_side("INDP400400X250")[0] == 4.0                              # in 0.01 mm: no part is 40 mm wide and 2.5 mm high
    assert body_side("lib:L2X1.6X1MM")[0] == pytest.approx(3.2 ** 0.5) and body_side("lib:IND_2P_0400x0400_0237CC")[0] is None
    assert body_side("Inductor_SMD:L_12x12mm_H6mm")[0] == 12.0
    assert body_side("Inductor_SMD:L_1210_3225Metric")[0] == pytest.approx((3.2 * 2.5) ** 0.5)
    assert body_side("Inductor_SMD:L_Wuerth_MAPI-4020") == (None, "")
    # the body, not the pads for hand soldering; dimensions without "mm"; a chip's code; the series the records know
    assert body_side("Inductor_SMD:L_0805_2012Metric_Pad1.15x1.40mm_HandSolder")[0] == pytest.approx((2.0 * 1.2) ** 0.5)
    assert body_side("Inductor_SMD:L_6.3x6.3_H3")[0] == 6.3 and body_side("lib:L_0201_0603Metric")[0] == pytest.approx(0.18 ** 0.5)
    assert body_side("lib:L0603")[0] == pytest.approx(1.28 ** 0.5)
    assert body_side("Inductor_SMD:L_Bourns-SRN6045")[0] == 6.0 and body_side("Inductor_SMD:L_Bourns_SRR1210A")[0] == 12.0


def test_inductor_dcr_prior_brackets_datasheet_parts():
    """The 5-95 % range over the library's inductors of one value and body holds the fit's parts (Bourns SRP7028A-1R8M: 1.8 uH,
    7 mm, 14 mOhm typ; Bourns SRN3015-4R7M: 4.7 uH, 3 mm, 136 mOhm; Murata's
    metal-alloy DFE252012F-1R0M, 33 mOhm at 2.5 x 2.0 mm, sits at the fit's low edge); a DCR written on the part wins."""
    from haslam.excite.models import inductor_dcr
    d = inductor_dcr(1.8e-6, "SRP7028A-1R8M", 7.0)
    assert d["source"] == "part_table" and (d["DCR"], d["hi"]) == pytest.approx((.014, .017))
    d = inductor_dcr(1.8e-6, "1.8uH", 7.0)
    assert d["source"] == "prior" and d["lo"] < 0.014 < d["hi"]
    d = inductor_dcr(4.7e-6, "4.7uH", 3.0)
    assert d["lo"] < 0.136 < d["hi"]
    assert inductor_dcr(4.7e-6, "SRN3015-4R7M", 3.0)["DCR"] == pytest.approx(0.136)      # its record
    d = inductor_dcr(1e-6, "1uH", (2.5 * 2.0) ** 0.5)
    assert 0.9 * d["lo"] < 0.033 < d["DCR"]
    d = inductor_dcr(1e-6, "1uH DCR=30mOhm", 7.0)
    assert d["source"] == "board" and d["DCR"] == pytest.approx(0.03)
    d = inductor_dcr(10e-6, "10uH", None)               # no size: a wide range around a 4 mm part
    assert d["lo"] < d["DCR"] < d["hi"] and d["hi"] / d["lo"] > 50
