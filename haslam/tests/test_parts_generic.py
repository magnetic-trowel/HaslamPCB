# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Generic parts (haslam.parts.generic) and their way into the board's circuit (haslam.excite.generics)."""
import json
import sys
from math import log
from pathlib import Path

import numpy as np
import pytest

from haslam.circuit import capacitors, values as V
from haslam.excite import generics as X, loads, models as M
from haslam.excite.beliefs import lookup
from haslam.parts import generic as G, library, rowtable

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/parts"))
TEN = dict(inductance_uH=10, side_mm=4)


def _library(folder, makers=5, series=6, values=3, spread=0.2):
    """Inductor records with DCR = 14 L / side^2 mOhm times a seeded factor a series, saturation current in none."""
    base = json.loads((library.ROOT / "inductor" / "XAL4020-222MEC.json").read_text())
    rng = np.random.default_rng(1)
    (folder / "inductor").mkdir(parents=True)
    for m in range(makers):
        for s in range(series):
            side, factor = 3 + s, np.exp(rng.normal(0, spread))
            for L in 2.0 ** np.arange(values):
                r = dict(base, mpn=f"M{m}S{s}-{L:g}", manufacturer=f"Maker{m}", family=f"XY{s}00")
                r["package"] = dict(base["package"], body_mm=[side, side, 2])
                r["params"] = {k: dict(typ=float(v)) for k, v in dict(inductance_uH=L, dcr_mohm=14 * L / side ** 2 * factor).items()}
                (folder / "inductor" / f"{r['mpn']}.json").write_text(json.dumps(r))
    return folder


def test_an_estimate_is_a_range_that_names_what_it_rests_on():
    e = G.estimate("inductor", "dcr_mohm", TEN)
    assert 0 < e.low < e.typ < e.high
    assert e.facts == (("inductance_uH", 10), ("side_mm", 4)) and e.votes >= G.SERIES_MIN and " more" in e.basis
    assert "no record of this part" in e.basis and f"{e.records} records of {e.of} series" in e.basis and "coilcraft" in e.basis


def test_refusals_are_false_and_say_why():
    for known, why in ((dict(side_mm=4), "needs inductance_uH"), (dict(TEN, inductance_uH=1e6), "outside what the records cover"),
                       (dict(TEN, dcr_mohm=30), "is stated")):
        e = G.estimate("inductor", "dcr_mohm", known)
        assert not e and why in e.reason
    e = G.estimate("capacitor", "esr_mohm", dict(capacitance_uF=1e-4, area_mm2=.5), "class 3")
    assert not e and "independent series" in e.reason


def test_a_law_in_the_records_is_found_and_unknown_quantities_stay_unknown(tmp_path):
    root = _library(tmp_path / "a")
    e = G.estimate("inductor", "dcr_mohm", dict(inductance_uH=2, side_mm=5), root=root)
    assert e.low < 14 * 2 / 25 < e.high and e.typ == pytest.approx(14 * 2 / 25, rel=.25) and e.of == 30 and 19 <= e.votes < 30
    e = G.estimate("inductor", "isat_A", dict(inductance_uH=2, side_mm=5), root=root)
    assert not e and "0 independent series" in e.reason
    d = X.inductor(2e-6, "2uH", 5.0, root=root)
    assert "Isat" not in d and "saturation current unknown" in d["basis"]


def test_many_values_of_one_series_are_one_vote(tmp_path):
    few, many = _library(tmp_path / "a", makers=3, values=20), _library(tmp_path / "b", makers=5, values=2)
    e = G.estimate("inductor", "dcr_mohm", dict(inductance_uH=2, side_mm=5), root=few)
    assert not e and "18 independent series" in e.reason            # 360 records
    assert G.estimate("inductor", "dcr_mohm", dict(inductance_uH=2, side_mm=5), root=many)


def test_one_makers_library_gives_no_range(tmp_path):
    e = G.estimate("inductor", "dcr_mohm", dict(inductance_uH=2, side_mm=5), root=_library(tmp_path / "a", makers=1, series=25))
    assert not e and "1 maker" in e.reason
    assert not G.estimate("inductor", "dcr_mohm", dict(inductance_uH=2, side_mm=5), root=_library(tmp_path / "b", makers=2, series=15))


@pytest.mark.parametrize("n", [19, 40, 200])
def test_conformal_quantiles_hold_a_new_series_nine_times_in_ten(n):
    rng = np.random.default_rng(n)
    hit = []
    for _ in range(400):
        x = rng.normal(size=n + 1)
        lo, hi = (G.quantile(x[:n], np.ones(n), q) for q in (G.TAIL, 1 - G.TAIL))
        hit.append(lo <= x[n] <= hi)
    assert .86 < np.mean(hit) <= .97
    assert G.quantile(np.arange(18.), np.ones(18), G.TAIL) == -np.inf


def test_held_out_series_fall_inside_their_ranges():
    """The laws the board physics uses, every series estimated from the others: the share inside, and better than no facts at all."""
    import generic_report as R
    for kind, same, q, facts in (("inductor", "magnetic core", "dcr_mohm", ("inductance_uH", "side_mm")),
                                 ("inductor", "magnetic core", "isat_A", ("inductance_uH", "side_mm")),
                                 ("capacitor", "class 2", "esr_mohm", ("capacitance_uF", "area_mm2")),
                                 ("capacitor", "class 2", "esl_nH", ("capacitance_uF", "area_mm2")),
                                 ("capacitor", "class 2", "loss_ratio", ("capacitance_uF", "area_mm2", "bias_V")),
                                 ("diode", "Schottky", "cj_5V_pF", ("area_mm2",)), ("mosfet", "N-channel silicon", "coss_pF", ("area_mm2",))):
        rows = [r for r in G.rows(kind) if r.get("same") == same]
        law = G.Law(rows, q, facts)
        score = lambda law: (lambda P, ok: R.score(law.y, law.w, P[0], ok))(*R.left_out(law, "series"))
        refused, inside, *_, points = score(law)
        assert refused < .12 and inside > .84 and points < score(G.Law(law.rows, q, ()))[5], (kind, q)


def test_a_record_goes_before_an_estimate():
    row, record = G.named("inductor", "XAL4020-222MEC Inductor_SMD:L_4x4mm")
    d = M.inductor_dcr(2.2e-6, "XAL4020-222MEC", 4.0)
    assert d["source"] == "part_table" and d["DCR"] == d["lo"] == pytest.approx(row["dcr_mohm"] * 1e-3) and d["hi"] == pytest.approx(record["params"]["dcr_mohm"]["max"] * 1e-3)
    assert record["mpn"] == "XAL4020-222MEC" and G.named("inductor", "XAL4020") is None
    mpn = next(r["mpn"] for r in G.rows("capacitor") if r["same"] == "class 2" and r["capacitance_uF"] == 10 and r["rated_V"] >= 10 and r["esr_mohm"])
    c = X.ceramic(10e-6, 5.0, 2.5, mpn)
    assert c["source"] == "part_table" and c["k"][0] == c["k"][1] < 1 and mpn in c["basis"]
    assert lookup("AO3400A SOT-23")["r_on_ohm"][3].startswith("Alpha")


def test_a_stated_value_goes_before_an_estimate():
    d = M.inductor_dcr(1e-6, "1uH DCR=30mOhm", 7.0)
    assert d["source"] == "board" and d["DCR"] == .03 and "Irms" not in d
    bd = type("B", (), dict(inductors={"L1": M.inductor_dcr(1e-5, "10uH 3A", 4.0)}, _sides={}))
    assert loads.inductor_rating("L1", "10uH 3A", bd)["source"] == "board"
    r = loads.inductor_rating("L1", "10uH", bd)
    assert r["source"] == "prior" and r["lo"] < r["I"] < r["hi"]
    f = lookup("N-MOSFET 20V 4A 52mΩ SOT-23")
    assert f["r_on_ohm"][:3] == pytest.approx((.052,) * 3) and X.source(f["r_on_ohm"][3]) == "board"


def test_kinds_without_a_part_number_are_priors_and_ratings_are_not_estimated():
    f = lookup("D_Schottky Diode_SMD:D_SMA")
    assert set(f) == {"cj_F"} and X.source(f["cj_F"][3]) == "prior" and f["cj_F"][1] < f["cj_F"][2]
    f = lookup("Q_NMOS_GSD Package_TO_SOT_SMD:SOT-23")
    assert set(f) == {"c_sw_F"}                                      # a package alone says nothing of the on-resistance
    assert set(lookup("PMOS_20V_4.2A_SOT-23-3")) == {"r_on_ohm", "c_sw_F"}
    assert X.PN_RX.search("D_US1M ultrafast rectifier") and not any(
        X.NO_PN_RX.search(t) is None and X.PN_RX.search(t) for t in ("bridge rectifier", "Bridge_Rectifier KBP", "SiC rectifier"))
    assert lookup("D Diode_SMD:D_SMA") == {} and lookup("10k R_0402") == {}


def test_ceramics_keep_the_class_values_where_the_library_refuses():
    for C, diel in ((47e-6, "C0G"), (1e-6, "Y5V")):
        m = M.ceramic(C, 5.0, "0603", "", diel)
        assert m["ranges"] == {} and m["ESR"] == M.mlcc_esr(C) and m["ESL"] == M.ESL["0603"] and m["k"] == M.mlcc_bias_factor(C, 5.0, "0603", diel)[0]
    m = M.ceramic(10e-6, 5.0, "0805")
    assert set(m["ranges"]) == {"ESR", "ESL", "k"} and all(lo < m[q] < hi for q, (lo, hi) in m["ranges"].items()) and m["ranges"]["k"][1] <= 1
    for size in ("0402", "0603", "0805", "1206"):                    # more nominal capacitance is more capacitance at the bias
        left = [C * M.ceramic(C, 5.0, size)["k"] for C in (1e-7, 1e-6, 4.7e-6, 1e-5, 2.2e-5, 4.7e-5)]
        assert left == sorted(left)


def test_heights_in_footprint_names():
    assert X.height("Inductor_SMD:L_12x12mm_H6mm") == 6 and X.height("KiCad:INDPM7366X300N") == 3 and X.height("L_0805_2012Metric") is None


def test_a_capacitance_the_board_states_against_the_record_is_an_ambiguity():
    m = M.ceramic(10e-6, 3.3, "0402", "10u_0402_CL05A105KA5NQNC")
    assert "AMBIGUOUS: the board states 10 uF, but its part number CL05A105KA5NQNC is 1 uF" in m["basis"]
    assert m["k"] == M.ceramic(10e-6, 3.3, "0402")["k"] < M.ceramic(1e-6, 3.3, "0402", "CL05A105KA5NQNC")["k"]
    assert "record CL10B104KB8NNNC" in (basis := M.ceramic(1e-7, 3.3, "0603", "100n CL10B104KB8NNNC")["basis"]) and "AMBIGUOUS" not in basis


def test_an_inductance_the_board_states_against_the_record_is_an_ambiguity():
    d = M.inductor_dcr(10e-6, "10uH SRP4020TA-150M", 4.0)
    assert "AMBIGUOUS" in d["note"] and d["source"] == "prior" and "note" not in M.inductor_dcr(15e-6, "15uH SRP4020TA-150M", 4.0)


def test_a_part_number_beside_a_value_or_alone_finds_its_record():
    for text in ("2.2uH/NRS3015T2R2MNGH", "L_2u2_NRS3015T2R2MNGH", "NRS3015T2R2MNGH"):
        assert G.named("inductor", text)[0]["mpn"] == "NRS3015T2R2MNGH"
    assert X.value_of("inductor", "XAL4020-222MEC")[0] == pytest.approx(2.2e-6)
    assert X.value_of("capacitor", "CL05A105KA5NQNC")[0] == pytest.approx(1e-6)
    assert X.value_of("inductor", "ABC4020-222XYZ") == (None, "")
    assert lookup("30V/AO3400A SOT-23")["r_on_ohm"][3].startswith("Alpha") and lookup("40V/SS34 D_SMA")["I_f_max_A"][0] == 3


@pytest.mark.parametrize("C, size, text", [
    (100e-6, "1206", "100uF electrolytic"), (10e-6, "1206", "10uF tantalum Capacitor_SMD:C_1206_3216Metric"), (100e-6, None, "100uF 25V PANASONIC_D"),
    (100e-6, None, "100uF CAP-SMD_BD6.3-L6.6"), (1e-6, "1210", "1uF film"), (4.7e-6, "0805", "4.7uF 0805POL"), (10e-6, "1206", "10uF C_1206_Polarized"),
    (1e-6, "1206", "1uF T491A105K035AT"), (1e-7, None, "100nF"), (.1, "0603", "100mF"), (1e-4, "0402", "100uF")])
def test_what_is_no_ceramic_chip_or_unlike_every_record_keeps_the_class_values(C, size, text):
    m = M.ceramic(C, 5.0, size, text)
    assert m["ranges"] == {} and m["ESR"] == M.mlcc_esr(C) and m["k"] == M.mlcc_bias_factor(C, 5.0, size)[0]


def test_words_that_only_look_like_another_technology_are_ceramics():
    for text in ("1u oresat-passives:0603-C-NOSILK", "10u Dipoles_SMD:C_0603", "10u SM0603 non-polar"):
        assert M.ceramic(4.7e-6, 5.0, "0603", text)["ranges"], text


@pytest.mark.parametrize("C, size", [(1e-6, "0603"), (1e-7, "0402"), (10e-6, "0805"), (22e-6, "1206")])
def test_the_bias_loss_never_falls_and_never_jumps(C, size):
    volts = np.arange(.1, 100, .1)
    k = np.array([M.ceramic(C, float(v), size)["k"] for v in volts])
    assert (np.diff(k) <= 1e-12).all() and (k[1:] / k[:-1])[9:].min() > .9 and k[0] > .98


def test_a_records_bias_curve_goes_on_past_its_end_without_a_jump():
    mpn = "CL05A105KA5NQNC"
    end = G.named("capacitor", mpn)[1]["curves"]["capacitance_vs_dc_bias"]["points"][-1][0]
    k = [M.ceramic(1e-6, end + d, "0402", mpn)["k"] for d in (-.01, 0, .01, 5, 20)]
    assert k == sorted(k, reverse=True) and k[2] > .99 * k[0] and k[4] < .9 * k[0]


def test_rf_inductors_are_not_answered_from_power_inductors():
    """The DCR of a wound or multilayer RF chip is 50 times that of a power inductor of its value and size: only records of its own kind answer."""
    for L, side in ((10e-9, .71), (100e-9, 1.13), (43e-9, 1.13), (56e-9, 1.55), (220e-9, 1.55)):
        d = X.inductor(L, "LQW18ANR10G00D 100nH" if L == 100e-9 else "", side)
        assert d == {} or "no magnetic core" in d["basis"], (L, side)


def test_without_a_body_the_typical_value_is_not_the_librarys_mix_of_sizes():
    d = M.inductor_dcr(10e-6, "10uH")                               # (nor is it the class value at an unsaid 4 mm)
    assert "its size unknown" in d["basis"] and d["DCR"] == M.DCR_K[1] * 10e-6 / 16 and d["lo"] < d["DCR"] < d["hi"] and "Irms" not in d
    m = M.ceramic(10e-6, 5.0, None, "10uF")
    assert m["ESR"] == M.mlcc_esr(10e-6) and m["ESL"] == M.ESL_DEFAULT


def test_currents_in_a_parts_text():
    for text, amps in (("4u7 500mA", .5), ("10uH 3A", 3), ("4.7uH/2.33A/DCR=70mR", 2.33), ("L_1u_1.8A_0603", 1.8), ("PMOS -20V -4.2A", 4.2), ("R-0603A", None),
                       ("74479887310A", None), ("L_Bourns_SRP-1245A", None), ("SRP7028A-1R8M", None), ("AO3400A", None)):
        assert X.amps(text) == amps, text
    d = M.inductor_dcr(10e-6, "10uH 3A", 4.0)
    assert "Isat" not in d and "Irms" not in d and "3 A stated, whether for heating or saturation is not" in d["basis"]
    assert loads.inductor_rating("L1", "4u7 500mA", type("B", (), dict(inductors={}, _sides={})))["I"] == .5


def test_a_chip_that_drives_or_holds_a_mosfet_is_not_one():
    for text in ("DRV8301 dual N-FET driver", "UCC27211 N-channel MOSFET driver SOIC-8", "Load switch with N-FET SOT-23-5", "synchronous buck with N-MOSFET"):
        assert X.facts(text) == {}, text
    assert X.facts("PMOS local-IC-footprints:SOT-23") and X.facts("60 V N-FET buck bottom 12V_Buck_Footprints:SO-8")


def test_a_package_is_read_however_a_library_spells_it():
    """KiCad adds the leads to the outline (TO-252-2), others the lead order, the maker or the soldering; a lead count that changes the body is not dropped."""
    area = lambda kind, name: G.package_area(kind, f"NMOS lib:{name}")
    for name, same in (("TO-252-2", "TO-252"), ("TO-252-3_TabPin2", "TO-252"), ("SOT-223-3_TabPin2", "SOT-223"), ("SOT23GDS", "SOT-23"),
                       ("SOT23-WIDE", "SOT-23"), ("SOT95P240X110-3N", "SOT-23"), ("SOIC-8-MOSFET", "SOIC-8"), ("SOT-404", "D2PAK")):
        assert area("mosfet", name) == area("mosfet", same) is not None, name
    assert area("mosfet", "TO-263-2") == pytest.approx(area("mosfet", "TO-263"), rel=0.03)
    assert area("diode", "DO-214AC") == area("diode", "SMA-KA") == area("diode", "D_SMA")
    assert area("mosfet", "SOT-23-5") == area("mosfet", "SOT-23-6") > 1.1 * area("mosfet", "SOT-23")
    assert area("mosfet", "SOIC-14") is None and area("mosfet", "DPAKGDS-Q2") is None        # no other lead count; Q2 is no package here
    # what a name states of the body goes before the records; the pads' and the exposed pad's size are not the body's
    assert area("mosfet", "DFN-8-1EP_3x3mm_P0.65mm_EP1.7x2.05mm") == 9
    assert area("diode", "D_0603_1608Metric_Pad1.05x0.95mm_HandSolder") == pytest.approx(1.28)


def test_a_mosfet_in_a_kicad_to_252_2_has_a_generic():
    from haslam.excite import generics
    for text in ("Q_NMOS_GDS Package_TO_SOT_SMD:TO-252-2", "Q_NMOS_GDS Package_TO_SOT_SMD:TO-263-2", "Q_PMOS_GDS Package_TO_SOT_SMD:SOT-223-3_TabPin2"):
        assert "c_sw_F" in generics.facts(text), text


def test_a_packages_own_spread():
    """The width follows the package: 13 Schottky diodes in SMA bodies span 54 .. 524 pF, the small signal ones another decade."""
    e, small = (G.estimate("diode", "cj_5V_pF", dict(area_mm2=G.package_area("diode", p)), "Schottky") for p in ("D_SMA", "D_SOD-323"))
    pooled = [r["cj_5V_pF"] for r in G.rows("diode") if r.get("same") == "Schottky" and r.get("cj_5V_pF")]
    assert max(e.high / e.low, small.high / small.low) < .5 * max(pooled) / min(pooled) and small.typ < e.typ / 2


def test_the_pdn_report_shows_what_was_assumed_of_the_capacitors(tmp_path):
    from test_excite_physics_set import _board, _fp, _pad
    from haslam.excite import pdn
    fps = [_fp(f"C{k}", v, f"Capacitor_SMD:C_{s}Metric", 5 * k, [_pad("1", 0, 1, "3V3"), _pad("2", 1, 2, "GND")], k)
           for k, (v, s) in enumerate((("100nF", "0402_1005"), ("10u_0402_CL05A105KA5NQNC", "0402_1005"), ("100nF", "0402_1005")), 1)]
    bd = M.build(_board(tmp_path, ["3V3", "GND"], fps))
    said = pdn._capacitor_assumptions(bd)
    assert said[0].startswith("C2:") and "AMBIGUOUS" in said[0] and any(a.startswith("C1, C3: 100 nF: generic class 2 ceramic, ESR") for a in said)
    assert pdn.compact(dict(assumptions=list("abcdefghij")))["assumptions"][-1] == "2 more assumptions in the full report"


def _steps(kind, quantity, same, known, fact, values):
    out = [G.estimate(kind, quantity, dict(known, **{fact: float(v)}), same) for v in values]
    return np.array([(log(e.typ), log(e.low), log(e.high)) if e else (np.nan,) * 3 for e in out])


@pytest.mark.parametrize("kind, quantity, same, known, fact, span, slope", [
    ("inductor", "dcr_mohm", None, dict(side_mm=4), "inductance_uH", (.47, 47), 1), ("inductor", "dcr_mohm", None, dict(inductance_uH=4.7), "side_mm", (3, 10), 2),
    ("inductor", "isat_A", None, dict(side_mm=4), "inductance_uH", (.47, 47), 1), ("inductor", "irms_A", None, dict(inductance_uH=.47), "side_mm", (2.5, 7), 1.3),
    ("capacitor", "loss_ratio", "class 2", dict(area_mm2=5.12, bias_V=12), "capacitance_uF", (1, 22), 1.5),
    ("capacitor", "loss_ratio", "class 2", dict(area_mm2=5.12, capacitance_uF=4.7), "bias_V", (1, 40), 2)])
def test_a_small_step_in_a_fact_is_a_small_step_in_the_answer(kind, quantity, same, known, fact, span, slope):
    """1 % steps of value, size and voltage move the typical value and the range no more than the law plus the 5 % to which sheets are read; the
    19 nearest series, cut off hard, moved the 40 K current of 0.47 uH 2.4 times from 3.00 to 3.06 mm."""
    y = _steps(kind, quantity, same, known, fact, np.exp(np.arange(log(span[0]), log(span[1]), .01)))
    moved = np.abs(np.diff(y, axis=0))
    assert np.isfinite(moved).mean() > .8 and np.nanmax(moved[:, 0]) < slope * .01 + .05 and np.nanmax(moved) < .15


def test_the_board_side_of_an_inductor_is_monotonic():
    """More turns on one body: the resistance never falls and the current rating never rises."""
    values = np.exp(np.arange(log(.2), log(40), .05)) * 1e-6
    for side in (3.0, 4.0, 7.0):
        bd = type("B", (), dict(inductors={}, _sides={}))
        d = [M.inductor_dcr(float(L), "", side) for L in values]
        amps = []
        for L, m in zip(values, d):
            bd.inductors = {"L1": dict(m, L=L)}
            bd._sides = {"L1": (side, "body")}
            amps.append(loads.inductor_rating("L1", "", bd)["I"])
        assert (np.diff([m["DCR"] for m in d]) >= 0).all() and (np.diff(amps) <= 1e-9).all() and all(m["lo"] < m["DCR"] < m["hi"] for m in d)


def test_a_typical_value_no_better_than_the_class_value_gives_its_range_only():
    e = G.estimate("inductor", "dcr_mohm", TEN)
    d, tall, bare = M.inductor_dcr(10e-6, "10uH", 4.0), M.inductor_dcr(10e-6, "10uH", 4.0, "", 2.0), M.inductor_dcr(10e-6, "10uH")
    assert (d["DCR"], d["lo"], d["hi"]) == pytest.approx((e.typ * 1e-3, e.low * 1e-3, e.high * 1e-3)) and "Irms" not in d
    assert tall["DCR"] == pytest.approx(G.estimate("inductor", "dcr_mohm", dict(TEN, height_mm=2.0)).typ * 1e-3) and tall["Irms"][0] > 0
    assert bare["DCR"] == M.DCR_K[1] * 10e-6 / 16 and bare["lo"] < bare["DCR"] < bare["hi"]           # without a body the class value stays
    m = M.ceramic(1e-6, 5.0, "0603")
    assert m["ESL"] == M.ESL["0603"] and m["ranges"]["ESL"][0] < m["ESL"] < m["ranges"]["ESL"][1] and m["ESR"] != M.mlcc_esr(1e-6)


def _write(folder, kind, base, mpn, maker, family, params, **more):
    r = dict(base, mpn=mpn, manufacturer=maker, family=family, params=params, **more)
    (folder / kind).mkdir(parents=True, exist_ok=True)
    (folder / kind / f"{mpn}.json").write_text(json.dumps(r))


def _shared(folder, marks):
    """24 series of 6 makers; `marks` puts the same table on the 12 of the last three."""
    base = json.loads((library.ROOT / "inductor" / "XAL4020-222MEC.json").read_text())
    base.pop("curves", None)
    for m in range(6):
        for s in range(4):
            for L in (1.0, 2.0, 4.0):
                first = f"M3S{s}-{L:g}"
                dcr = dict(typ=14 * L / (3 + s) ** 2 * (1 + .03 * m))
                if marks and m > 3:
                    dcr[marks] = first
                _write(folder, "inductor", base, f"M{m}S{s}-{L:g}", f"Maker{m}", f"XY{s}{m}", dict(inductance_uH=dict(typ=L), dcr_mohm=dcr),
                       package=dict(base["package"], body_mm=[3 + s, 3 + s, 2]))
    return folder


@pytest.mark.parametrize("marks, sources", [("", 24), ("same_as", 16), ("shared_as", 16)])
def test_repeated_evidence_is_one_vote(tmp_path, marks, sources):
    """A table that three makers print is one source; records without the marks each stand for their series."""
    law = G.Law(G.rows("inductor", _shared(tmp_path / "a", marks)), "dcr_mohm", ("inductance_uH", "side_mm"))
    assert len(law.series) == sources and law.w.sum() == pytest.approx(sources)


def _cans(folder, tech="aluminium electrolytic", makers=5, series=6):
    """Cans whose ESR is 10 ohm uF^0.5 mm / (C^0.5 D) times a seeded factor a series, ripple 0.05 A D."""
    base = json.loads((library.ROOT / "capacitor" / "CL05A105KA5NQNC.json").read_text())
    base.pop("curves", None)
    rng = np.random.default_rng(3)
    for m in range(makers):
        for s in range(series):
            f = float(np.exp(rng.normal(0, .3)))
            for D, C, V in ((4, 10, 50), (5, 47, 35), (6.3, 100, 25), (6.3, 47, 50), (8, 220, 25), (10, 1000, 10), (10, 220, 50), (4, 47, 6.3)):
                esr = 10e3 / C ** .5 / D * f
                p = dict(capacitance_uF=dict(typ=C), rated_V=dict(typ=V), esr_100kHz_mohm=dict(max=esr), ripple_current_100kHz_105C_A=dict(max=.05 * D / f))
                _write(folder, "capacitor", base, f"M{m}S{s}-{D}-{C}-{V}", f"Maker{m}", f"AL{s}{m}", p, technology=tech,
                       package=dict(name=f"SMD can {D} x 7 mm", body_mm=[D, D, 7]))
    return folder


def test_a_can_named_by_value_voltage_and_size_gets_esr_and_ripple(tmp_path):
    root = _cans(tmp_path / "a")
    m = X.polar(100e-6, "aluminium electrolytic", "100uF 25V", 6.3 ** 2, None, root)
    assert m["source"] == "prior" and m["ESR"][1] < 10 / 10 / 6.3 < m["ESR"][2] and m["ripple"][1] < .05 * 6.3 < m["ripple"][2]
    assert "maker's limits at 100 kHz" in m["basis"] and "30 series" in m["basis"]
    assert X.polar(100e-6, "aluminium electrolytic", "100uF 25V", root=root)["ESR"]       # value and voltage alone
    assert X.polar(100e-6, "aluminium electrolytic", "100uF", root=root) == {} and X.polar(100e-6, "tantalum", "100uF 25V", 5.0, None, root) == {}


@pytest.mark.parametrize("name, size", [
    ("Capacitor_SMD:CP_Elec_6.3x7.7", (6.3, 7.7)), ("Capacitors_SMD:c_elec_5x5.3", (5, 5.3)), ("Capacitor_THT:CP_Radial_D8.0mm_P3.50mm", (8, None)),
    ("Capacitor_THT:C_Radial_D6.3mm_H11.0mm_P2.50mm", (6.3, 11)), ("Capacitors_ThroughHole:C_Radial_D8_L11.5_P3.5", (8, 11.5)),
    ("easyeda:CAP-SMD_BD6.3-L6.6-W6.6-LS7.2-R-RD", (6.3, 6.6)), ("CAPAE660X610N", (6.3, 6.1)), ("kicad-libraries:ELKO_83", (8, None)),
    ("PANASONIC_D", (6.3, None)), ("CAPAE_SIZE_D", (6.3, None)), ("CAP_EL_SMD_SIZE_D", (6.3, None)), ("cbm:E2,5-6,3", (6.3, None)), ("OLIMEX_RLC-FP:CPOL-RM2mm_5x11mm_PTH", (5, 11)), ("Capacitor_THT:C_Disc_D5.0mm_W2.5mm_P5.00mm", None),
    ("Capacitor_SMD:C_0603_1608Metric", None), ("CAPAE9383X100M", None)])
def test_can_sizes_in_footprint_names(name, size):
    assert X.can(name) == size


# (value and fields, footprint, technology): texts of boards; the second group are those a reviewer found misread
KINDS = [
    ("100uF", "Capacitor_SMD:CP_Elec_6.3x7.7", "aluminium electrolytic"), ("39u 35SVPF39M polymer", "Capacitor_SMD:CP_Elec_8x6.7", "aluminium polymer"),
    ("100u 35V hybrid polymer", "CP_Elec_6.3x7.7", "aluminium hybrid"), ("10uF", "CP_EIA-3216-18_Kemet-A", "tantalum"), ("4.7uF", "0805POL", "tantalum"),
    ("330u T520B337M006ATE040", "C_Pol_EIA-B", "tantalum polymer"), ("100u TPSD107K020R0150", "CP_EIA-7343-30_AVX-N", "tantalum"),
    ("0.1uF", "EIA_0402_CAP_NOSILK", "ceramic"), ("1uF X7R", "C_0603_1608Metric", "ceramic"), ("1u(film)", "C_1206", "film"), ("100n", "C_Disc_D5.0mm", "ceramic"),
    ("1u", "C_Rect_L7.2mm_W2.5mm_P5.00mm_FKS2_FKP2_MKS2_MKP2", "film"), ("220u", "Libs:CAP-TH-D8mmP3.5mm", "aluminium electrolytic"),
    ("10u 10V X7R TPS62821 output A", "Capacitor_SMD:C_0603_1608Metric", "ceramic"), ("100n TPS25810 AUX", "Capacitor_SMD:C_0603_1608Metric", "ceramic"),
    ("C_22u_16V_0603 CL10A226MO7JZNC", "antmicro-footprints:C_0603_1608Metric_EIA", "ceramic"), ("C_22u_16V_0603", "x:C_0603_1608Metric_EIA", "ceramic"),
    ("C_100n_0402 GRM155R61H104KE14D", "antmicro-footprints:C_0402_1005Metric_EIA", "ceramic"), ("1uF", "HackSynth:C_Ceramic_D4.5mm_P5.00mm", "ceramic"),
    ("100uF/6.3V/X5R", "tom-passives:CP_EIA-3528-15_AVX-H", "ceramic"), ("1U C0G", "Capacitor_THT:CP_Radial_D5.0mm_P2.00mm", "ceramic"),
    ("220uF/10V", "WR_PASSIVE:CAPAE_SIZE_D", "aluminium electrolytic"), ("330uF/6V3", "WR_PASSIVE:CAP_EL_SMD_SIZE_D", "aluminium electrolytic"),
    ("C_470u_KEMET_D", "scalenode-adapter-footprints:KEMET_D", "tantalum"), ("10u", "TX2-Baseboard:KEMET_C", "tantalum"),
    ("1500uf A750KS158M0JAAE014", "CP_Radial_D8.0mm_P3.50mm", "aluminium polymer"), ("470uf A758KR477M1AAAE011", "CP_Radial_D8.0mm_P3.50mm", "aluminium polymer"),
    ("150u A765EB157M1ALAE022", "CP_Elec_6.3x5.9", "aluminium polymer"), ("1000 uF @ 16 V 399-A768MS108M1CLAE015CT-ND", "CP_Elec_10x10", "aluminium polymer"),
    ("22uF, 20V 20SVP22M", "CP_Elec_6.3x5.9", "aluminium polymer"), ("120uF 875105244013", "CP_Elec_6.3x4.9", "aluminium polymer"),
    ("56u EEH-AZF1H560B", "CP_Radial_D8.0mm_P3.50mm", "aluminium hybrid"), ("33u 565-HHXD630ARA330MHA0GCT-ND", "CAPAE830X1050N", "aluminium hybrid"),
    ("33u/50V poly.", "CAPAE830X1050N", "aluminium polymer"), ("1nf poly", "Capacitor_THT:C_Disc_D4.7mm_W2.5mm_P5.00mm", "film"),
    ("10uF", "Murata_Electronics_XYZ:C0402", "ceramic"), ("100nF", "Samsung_Electro_Mechanics_CL05B104KO5NNNC:C0402", "ceramic"),
    ("100nF", "Panasonic_Electronic_Components:C_0603", "ceramic"), ("10uF Samsung Electro-Mechanics", "C_0603", "ceramic"),
    ("47uF 63V solid", "Capacitor_SMD:CP_Elec_8x10.5", "aluminium polymer"), ("10uF solid tantalum", "CP_EIA-3528-21", "tantalum"),
    ("470u", "cbm:E2,5-7", "aluminium electrolytic"), ("30p", "my:C_Trim_D6.3mm_P5.50mm", None), ("100nF", "easyeda:CAP-TH_L13.0-W6.0-P10.00-D1.0", None)]


@pytest.mark.parametrize("text, lib, tech", KINDS)
def test_the_technology_a_text_and_footprint_name(text, lib, tech):
    is_a = capacitors.of(text, lib)
    assert is_a.tech == tech and is_a.polarized == (tech or "").startswith(("aluminium", "tantalum")) and not is_a.ambiguous


@pytest.mark.parametrize("number, name", [("GRM155R71H102KA01D", "X7R"), ("GRM1555C1H102JA01D", "C0G"), ("CL05B102KB5NNNC", "X7R"), ("C0402C102K8RACAUTO", "X7R"),
                                          ("C0402C102J5GACTU", "C0G"), ("CC0402KRX7R9BB102", "X7R"), ("C1005X7R1H102K", "X7R"), ("04025C102KAT2A", "X7R"), ("1nF", None)])
def test_the_dielectric_a_part_number_codes(number, name):
    assert M.dielectric(number) == name


def test_a_number_that_opens_like_the_records_of_one_technology_is_of_it(tmp_path):
    root = _cans(tmp_path / "a", "aluminium polymer")
    for f in (root / "capacitor").glob("*.json"):
        r = json.loads(f.read_text())
        f.write_text(json.dumps(dict(r, mpn="QZX" + r["mpn"][1:].replace("S", "0").replace("-", "0"))))
    assert G.by_opening("100uF QZX9123456M", "same", root) == ("aluminium polymer", "QZX9123456M")
    assert G.by_opening("QZX123 PCF1175CT-ND", "same", root) is None


def test_an_unstated_dielectric_covers_both_classes():
    """1 nF in 0402 is C0G or X7R, an order apart in ESR; a part number or a word that tells it decides."""
    if not G.estimate("capacitor", "esr_mohm", dict(capacitance_uF=1e-3, area_mm2=.5), "class 1"):
        pytest.skip("the library has too few class 1 ceramics")
    open_, one, two = (M.ceramic(1e-9, 3.3, "0402", t) for t in ("1nF", "1nF C0G", "1nF X7R"))
    assert open_["ranges"]["ESR"][0] <= one["ranges"]["ESR"][0] < one["ESR"] < two["ESR"] < two["ranges"]["ESR"][1] <= open_["ranges"]["ESR"][1]
    assert open_["ESR"] == two["ESR"] and "covers class 1 and class 2" in open_["basis"] and "unstated" not in two["basis"]
    assert M.ceramic(1e-9, 3.3, "0402", "1nF GRM155R71H102KX99")["ESR"] == two["ESR"]
    assert "unstated" not in M.ceramic(1e-7, 3.3, "0402", "100nF")["basis"] and "unstated" not in M.ceramic(1e-11, 3.3, "0402", "10pF")["basis"]


def test_the_joined_text_names_the_same_technology():
    for text, lib, tech in KINDS:
        assert capacitors.of(f"{text} {lib}").tech == tech, text


def test_hints_of_equal_strength_that_contradict_each_other_are_an_ambiguity():
    text, lib = "22u_10V 647-F930J107KBA CL21A226KPCLRNC", "passive:C_0805"
    is_a = capacitors.of(text, lib)
    assert "contradict each other" in is_a.ambiguous and is_a.tech == "ceramic"           # the footprint decides
    m = M.ceramic(22e-6, 5.0, "0805", f"{text} {lib}")
    assert "AMBIGUOUS" in m["basis"] and m["ranges"] == {} and m["ESR"] == M.mlcc_esr(22e-6)
    both = capacitors.of("100u 25V tantalum film", "CP_Elec_6.3x7.7")
    p = M.polar_model(V.package("CP_Elec_6.3x7.7"), both.tech, "100u 25V tantalum film", 100e-6)
    assert both.tech == "aluminium electrolytic" and "AMBIGUOUS" in p["note"] and p["ranges"] == {} and p["ESR"] == .36


@pytest.mark.parametrize("text, lib", [("10uf NP", "PANASONIC_D"), ("10\u00b5F bi-polar", "Capacitor_SMD:CP_Elec_5x5.8"), ("47u-63V-BP", "CP_Radial_D10.0mm_P5.00mm"),
                                       ("10uF", "Capacitor_THT:C_Radial_D5.0mm_H11.0mm_P2.00mm"), ("10uF UVP1E100MDD", "CP_Radial_D5.0mm_P2.00mm")])
def test_a_non_polar_electrolytic_gets_no_polar_estimate(text, lib):
    is_a = capacitors.of(text, lib)
    m = M.polar_model(V.package(lib), is_a.tech, f"{text} 25V {lib}", 10e-6)
    assert is_a.non_polar and is_a.polarized and m["ranges"] == {} and "non-polar" in m["note"]
    assert not capacitors.of("10uF 25V Unpolarized capacitor", "CP_Radial_D5.0mm_P2.00mm").non_polar


@pytest.mark.parametrize("lib, text, esr", [
    ("scalenode-adapter-footprints:KEMET_D", "C_470u_KEMET_D", .5), ("TX2-Baseboard:KEMET_C", "10u", 1.0), ("footprints:X", "10u TAJB106K010RNJ", 2.0),
    ("Footprints:T491A", "10u T491A106K010AT7280", 3.0), ("WR_PASSIVE:CAPAE_SIZE_D", "220uF", .36), ("WR_PASSIVE:CAP_EL_SMD_SIZE_D", "330uF", .36)])
def test_a_case_letter_gives_the_class_value_of_its_case(lib, text, esr):
    assert M.polar_model(V.package(lib), capacitors.of(text, lib).tech, f"{text} {lib}")["ESR"] == esr


def test_simulation_roles_and_physics_take_one_decision(tmp_path):
    """A ceramic in a library named after Murata Electronics, a can and a tantalum by its part number: the same in every reader."""
    from test_excite_physics_set import _board, _fp, _pad
    from haslam.circuit.netlist import Netlist
    from haslam.circuit.roles import cap_class
    from haslam.sim import design
    fps = [_fp(f"C{k}", v, lib, 5 * k, [_pad("1", 0, 1, "3V3"), _pad("2", 1, 2, "GND")], k) for k, (v, lib) in enumerate((
        ("100nF", "Murata_Electronics_GRM155R71C104KA88D:C0402"), ("100uF", "Capacitor_SMD:CP_Elec_6.3x7.7"), ("1uF T491A105K025AT", "Capacitor_SMD:C_1206_3216Metric")), 1)]
    board = _board(tmp_path, ["3V3", "GND"], fps)
    nl, sim, bd = Netlist.from_board(board), design.build(board), M.build(board)
    for ref, polarized in (("C1", False), ("C2", True), ("C3", True)):
        assert nl.parts[ref].capacitor.polarized == polarized
        assert (next(p for p in sim.parts if p.ref == ref).esr == design.ELEC_ESR) == polarized
        assert next(e for e in bd.circuit.elems if e.name == ref).par["polarized"] == polarized
        assert not (polarized and cap_class(nl.parts[ref])[0] == "hf")


def _two_populations(folder):
    """The low-impedance cans of _cans and 5 series of 5 makers that print the ripple alone, with 3 times the ESR at the same heating."""
    _cans(folder)
    base = json.loads(next((folder / "capacitor").glob("M0S0-*.json")).read_text())
    for m in range(5):
        for D, C, V_ in ((4, 10, 50), (5, 47, 35), (6.3, 100, 25), (8, 220, 25), (10, 1000, 10), (10, 220, 50)):
            f = 3 * (.9 + .05 * m)
            p = dict(capacitance_uF=dict(typ=C), rated_V=dict(typ=V_), ripple_current_100kHz_105C_A=dict(max=.05 * D / f ** .5))
            _write(folder, "capacitor", base, f"GPX{m}{D}{C}{V_}", f"Other{m}", f"GP{m}", p, package=dict(name=f"SMD can {D} x 7 mm", body_mm=[D, D, 7]))
    return folder


def test_a_can_of_an_unknown_series_covers_both_populations(tmp_path):
    """General-purpose cans print a ripple current and no 100 kHz ESR: theirs follows from equal heating."""
    root = _two_populations(tmp_path / "a")
    gp = [r for r in G.rows("capacitor", root) if r.get("derived")]
    assert len(gp) == 30 and all(r["general"] > 1 and r["esr_100kHz_mohm"] for r in gp)
    known = dict(capacitance_uF=100, area_mm2=6.3 ** 2, rated_V=25)
    low, high, either = (G.estimate("capacitor", "esr_100kHz_mohm", dict(known, general=g), "aluminium electrolytic", root) for g in (1., G.GENERAL, None))
    assert high.typ > 2 * low.typ and either.low == min(low.low, high.low) and either.high == max(low.high, high.high)
    assert low.typ < either.typ < high.typ and either.typ == pytest.approx((low.typ * high.typ) ** .5)
    assert "covers both" in either.basis and "general-purpose series" in high.basis and "low-impedance series" in low.basis
    said = {t: X.polar(100e-6, "aluminium electrolytic", t, 6.3 ** 2, None, root) for t in ("100uF 25V", "100uF 25V low ESR", "100uF 25V GPX0999999")}
    assert "covers both" in said["100uF 25V"]["basis"] and said["100uF 25V low ESR"]["ESR"][0] == pytest.approx(low.typ * 1e-3)
    assert said["100uF 25V GPX0999999"]["ESR"][0] == pytest.approx(high.typ * 1e-3)


def test_the_end_of_the_records_in_capacitance_is_no_step(tmp_path):
    """The sheets of a can end at its largest capacitance: a little beyond it the last one counts, in both populations."""
    root = _two_populations(tmp_path / "a")
    y = np.log([X.polar(C * 1e-6, "aluminium electrolytic", "", 6.3 ** 2, None, root)["ESR"] for C in np.arange(90, 140, 1.0)])
    assert np.abs(np.diff(y, axis=0)).max() < .05
    assert "beyond the records" in G.estimate("capacitor", "esr_100kHz_mohm", dict(capacitance_uF=400, area_mm2=64, rated_V=25), "aluminium electrolytic", root).basis


def test_the_low_edge_does_not_jump_over_a_gap_between_residuals():
    """The 5 % point of 34 votes lies between the first and the second: it moves with the weights, not at a count."""
    v = np.array([-2., -.5, *np.linspace(-.4, 1, 32)])
    q = [G.quantile(v, np.r_[w, np.ones(33)], .05) for w in np.arange(.3, 1.3, .01)]
    assert np.abs(np.diff(q)).max() < .05


def test_a_v_chip_by_its_letter_is_a_can_on_the_board(tmp_path):
    from test_excite_physics_set import _board, _fp, _pad
    fps = [_fp("C1", "100uF 25V", "PANASONIC_D", 5, [_pad("1", 0, 1, "3V3"), _pad("2", 1, 2, "GND")], 1)]
    bd = M.build(_board(tmp_path, ["3V3", "GND"], fps))
    assert any(a.startswith("C1:") and "aluminium electrolytic, D 6.3 mm" in a for a in bd.assumptions)


def test_two_part_numbers_joined_by_a_slash_are_a_range_over_both():
    from haslam.parts import board
    one, two = lookup("SS14 D_SMA"), lookup("SS34 D_SMA")
    both = lookup("SS14/SS34 D_SMA")
    k = "I_f_max_A"
    assert (both[k][1], both[k][2]) == (min(one[k][0], two[k][0]), max(one[k][0], two[k][0])) and "AMBIGUOUS (variant): the board text names alternatives" in both[k][3]
    assert len(board.full("SS14/SS34 D_SMA")[0]) > len(board.full("SS14 D_SMA")[0]) and "AMBIGUOUS (variant)" not in str(lookup("40V/SS34 D_SMA"))


# ---------------------------------------------------------------- populations within a class
def _cores(folder, words="power inductor, metal composite core", coil="ceramic chip inductor, wire wound"):
    """24 series of 6 makers of magnetic cores with 14 L / side^2 mOhm and a saturation current, and as many without a magnetic core at 50 times
    the resistance, 0.1 to 1 uH in 1.6 and 2.5 mm."""
    base = json.loads((library.ROOT / "inductor" / "XAL4020-222MEC.json").read_text())
    base.pop("curves", None)
    for m in range(6):
        for s in range(4):
            for kind, summary, factor in (("P", words, 1), ("C", coil, 50)):
                for L in (.1, .22, .47, 1.0):
                    for side in (1.6, 2.5):
                        p = dict(inductance_uH=dict(typ=L), dcr_mohm=dict(typ=300 * factor * L / side ** 2 * (1 + .05 * m + .1 * s)))
                        if kind == "P":
                            p["isat_30pct_A"] = dict(typ=side / L ** .5 * (1 + .05 * s))
                        _write(folder, "inductor", base, f"{kind}QX{'ABCDEF'[m]}{'GHJK'[s]}{side * 10:.0f}{L * 100:03.0f}0000", f"Maker{m}", f"{kind}Q{s}{m}", p,
                               summary=summary, package=dict(base["package"], body_mm=[side, side, 1]))
    return folder


def test_an_inductors_core_is_what_its_record_says():
    """The core the sheet names goes before the use it is sold for; then a saturation current; a record that says nothing stays open."""
    r = lambda summary, **p: G.core(dict(summary=summary, family="", params=p))
    assert r("Wire-wound ferrite chip inductor with high Q, 470 nH") == r("Metal composite power inductor") == "magnetic core"
    assert r("Wire-wound ceramic chip inductor with high Q, 10 nH") == r("Air core inductor, 22 nH") == r("Thin-film RF inductor") == "no magnetic core"
    assert r("Multilayer ferrite inductor for RF chokes") == "magnetic core"
    assert r("Shielded inductor 10 uH", isat_30pct_A=dict(typ=1.)) == r("Power inductor 10 uH") == "magnetic core"
    assert r("Chip inductor 1 uH") is None


def test_a_record_silent_on_its_core_goes_with_the_numbers_that_open_alike(tmp_path):
    root = _cores(tmp_path)
    base = json.loads((root / "inductor" / "PQXAG160100000.json").read_text())
    for number in ("PQXAG169990000", "ZZTOP169990000"):
        _write(root, "inductor", base, number, "Maker0", "PQ00", dict(inductance_uH=dict(typ=.1), dcr_mohm=dict(typ=12.)), summary="Chip inductor")
    same = {r["mpn"]: r["same"] for r in G.rows("inductor", root)}
    assert same["PQXAG169990000"] == "magnetic core" and same.get("ZZTOP169990000") is None


def test_coils_without_a_magnetic_core_do_not_widen_a_power_inductor(tmp_path):
    """1 uH in 2.5 mm: no board holds a coil without a core there, so the range is that of the magnetic cores alone, and says so."""
    e = G.estimate("inductor", "dcr_mohm", dict(inductance_uH=1, side_mm=2.5), root=_cores(tmp_path))
    assert e.high / e.low < 3 and e.low < 300 / 2.5 ** 2 * 1.3 < e.high and "a magnetic core taken, by the numbered inductors of 357 boards" in e.basis


def test_an_inductor_of_unknown_core_covers_both_by_what_boards_use(tmp_path):
    """100 nH in 1.6 mm square: shares and what settles it are in the words; a text that settles it is answered by its own population alone."""
    root = _cores(tmp_path)
    ask = dict(inductance_uH=.1, side_mm=1.6)
    e, magnetic, coil = (G.estimate("inductor", "dcr_mohm", ask, k, root) for k in (None, "magnetic core", "no magnetic core"))
    assert e.low == pytest.approx(magnetic.low, rel=.2) and e.high == pytest.approx(coil.high, rel=.2) and coil.low > 10 * magnetic.high
    shares = dict(e.kinds)
    assert sum(shares.values()) == pytest.approx(1) and .2 < shares["no magnetic core"] < .8
    assert "357 boards" in e.basis and "`air core` or `ferrite`" in e.basis
    d, rf, power = (X.inductor(1e-7, text, 1.6, root=root) for text in ("100nH", "100nH air core", "100nH ferrite"))
    assert "settles it" in d["basis"] and "without one nothing saturates" in d["basis"]
    assert rf["DCR"][1] > 10 * power["DCR"][2] and "no saturation" in rf["basis"] and "Isat" in power
    assert not G.estimate("inductor", "isat_A", ask, "no magnetic core", root)


def test_draws_and_estimate_hold_the_same_populations(tmp_path):
    from haslam.parts import generic_joint as J
    root, ask = _cores(tmp_path), dict(inductance_uH=.1, side_mm=1.6)
    p, e = J.draws("inductor", ask, ("dcr_mohm",), root=root), G.estimate("inductor", "dcr_mohm", ask, root=root)
    assert {c.name: c.share for c in p.components} == pytest.approx(dict(e.kinds)) and all("357 boards" in c.basis for c in p.components)


def test_a_text_tells_the_core_by_a_word_that_does_or_a_series_and_not_by_both(tmp_path):
    root = _cores(tmp_path)
    for text, core in (("air core 47nH", "no magnetic core"), ("4.7uH shielded", "magnetic core"), ("4.7uH semi-shielded", "magnetic core"), ("CQXAG160100000", "no magnetic core"),
                       ("ferrite RF choke", "magnetic core"), ("air core with ferrite", None), ("100nH", None), ("RF_Module:L_0603", None), ("PERFECT 10uH", None),
                       ("100nH RF", None), ("100nH ceramic", None), ("100nH power", None), ("100nH unshielded", None), ("4.7uH shielded no magnetic core", "no magnetic core")):
        assert G.core_of(text, root) == core, text


def test_a_word_that_does_not_tell_the_core_by_itself_shifts_the_odds():
    """Both kinds of coil are unshielded, wound and sold as RF or ceramic chips: such a word is weighed by how many series of either kind say it."""
    odds = {w: G.coil_odds(f"100nH {w}") for w in ("", "unshielded", "ceramic", "RF", "power")}
    assert odds[""] == 1 and odds["power"] < .5 and all(odds[w] > 2 for w in ("unshielded", "ceramic", "RF")) and G.coil_odds("RF_Module:L_0603 100nH") == 1
    ask = lambda L, side, w: dict(G.populations("inductor", dict(inductance_uH=L, side_mm=side, coil_odds=odds[w]))[0]).get("no magnetic core", 0)      # noqa: E731
    assert ask(.1, 1.6, "power") < ask(.1, 1.6, "") < ask(.1, 1.6, "unshielded") < 1 and "the words of its text" in G.populations("inductor", dict(inductance_uH=.1, coil_odds=9))[1]
    wound = X.inductor(1e-7, "100 nH Unshielded Wirewound Inductor", 1.6)["DCR"]
    assert wound[2] > 1.4 and wound[1] < .1 and wound[0] > .4                      # the 13 coils of the records have 0.58 to 1.4 ohm
    chip, plain = (X.inductor(2.2e-6, t, 2.0) for t in ("Multilayer ceramic chip inductor 2.2uH", "2.2uH"))
    assert plain["DCR"][0] < chip["DCR"][0] < 2 * plain["DCR"][0] and "Isat" in chip


def _fets(folder):
    """20 series of 5 makers of each semiconductor, the maker's sheet naming the wide-bandgap ones; Coss a tenth at one body for GaN."""
    base = json.loads(next((library.ROOT / "mosfet").glob("*.json")).read_text())
    base.pop("curves", None)
    for of, words, factor, volts in (("S", "N-channel MOSFET", 1, (30, 650)), ("G", "GaN enhancement-mode transistor", .1, (100, 650)), ("C", "N-channel SiC MOSFET", .5, (650, 1200))):
        for m in range(5):
            for s in range(4):
                for V in volts:
                    p = dict(vds_max_V=dict(max=V), id_continuous_A=dict(max=20 + s), rds_on_10V_mohm=dict(max=10. + m), coss_pF=dict(typ=300 * factor * (1 + .1 * m + .05 * s)))
                    _write(folder, "mosfet", base, f"{of}{m}{s}{V}", f"{of}aker{m}", f"{of}{m}{s}{V}", p, summary=f"{V} V {words}", polarity="N", notes=[], gaps=[],
                           package=dict(base["package"], body_mm=[5, 6, 1]))
    return folder


def test_each_semiconductor_is_a_population(tmp_path):
    root = _fets(tmp_path)
    assert {r["same"] for r in G.rows("mosfet", root)} == {"N-channel silicon", "N-channel SiC", "N-channel GaN"}
    low, high = (G.estimate("mosfet", "coss_pF", dict(area_mm2=30, vds_max_V=v), "N-channel", root) for v in (30, 650))
    assert low.high / low.low < 4 and "silicon taken, by the numbered N-MOSFETs of 1,093 boards" in low.basis
    assert dict(high.kinds) == pytest.approx({f"N-channel {k}": 1 / 3 for k in ("silicon", "SiC", "GaN")})
    assert high.low < 60 and high.high > 250 and "boards do not tell" in high.basis and "settles it" in high.basis
    one = {w: X._asked(f"650V {w} N-MOSFET", root)[1] for w in ("SiC", "GaN", "silicon", "")}
    assert one == {"SiC": "N-channel SiC", "GaN": "N-channel GaN", "silicon": "N-channel silicon", "": "N-channel"}


@pytest.mark.parametrize("known", (dict(id_A=10.), dict(area_mm2=30.), dict(rds_on_mohm=50.)))
def test_a_gan_transistor_without_its_ratings_has_no_estimate(known):
    """Current or package does not tell a 100 V part from a 650 V one; the class range stands and the part number is asked for."""
    from haslam.excite import params as PA, unknowns as UN
    from haslam.parts import generic_joint as J
    for q in ("coss_pF", "rds_on_mohm"):
        got = G.estimate("mosfet", q, known, "N-channel GaN")
        assert isinstance(got, G.Refusal) and (known.get(q) or "vds_max_V" in got.reason)
    assert not J.draws("mosfet", known, ("coss_pF",), "N-channel GaN")
    assert bool(G.estimate("mosfet", "coss_pF", dict(known, vds_max_V=100.), "N-channel GaN")) is ("area_mm2" not in known) and G.estimate("mosfet", "coss_pF", known, "N-channel")
    q = dict(ref="Q1", value="GaN N-MOSFET 10A", lib_id="")
    typ, lo, hi, source, basis, _ = PA.fet_on_resistance(q)
    assert source == "prior" and "without its rated voltage" in basis and UN.settled_by("Q1", q["value"]) == ["facts.parts.Q1.mpn"]
    assert X.facts("GaN N-MOSFET 10A") == {} and set(X.facts("GaN N-MOSFET 10A 100V")) == {"r_on_ohm", "c_sw_F"}


def test_a_rectifier_and_a_switching_diode_are_asked_as_what_they_are():
    """The words of the text reach the law's fact (they did not: both got the mixed law of all PN diodes)."""
    ask = lambda text: X._asked(text, library.ROOT)[2].get("signal")
    assert ask("100V 1A fast recovery rectifier D_SMA") == 1.0 and ask("100V 200mA switching diode SOD-323") == G.SIGNAL and ask("fast recovery D_SMA") == 1.0
    assert "signal" not in X._asked("40V 1A schottky D_SMA", library.ROOT)[2]


def test_a_record_goes_before_a_generic_whatever_else_the_text_says():
    """A text that names a kind beside the number of a part with a record gets the record alone; a stated part number replaces the board's value."""
    from haslam.excite import beliefs as B, evaluate as EV, heat as H
    for text in ("BSS138 N-MOSFET SOT-23", "2N7002 60V N-FET", "1N5819 schottky D_SMA"):
        got = lookup(text)
        assert got and all(X.source(v[3]) == "part_table" for v in got.values()) and B.recorded(text), text
    assert H.forward_drop("D1", None, {"D1": "1N5819 schottky D_SMA"}, None).basis.count("1N5819") > 0
    brief = {"parts": {"q": {"ref": "Q1", "value": "NMOS", "lib_id": "SOT-23"}}}
    intent = {"parts": {"Q1": {"mpn": "BSS138"}}}
    text, value = EV.part_texts(brief, intent)["Q1"], EV.part_values(brief, intent)["Q1"]
    assert lookup(text, value) and all(X.source(v[3]) == "part_table" for v in lookup(text, value).values())


def _gaps(kind, wants, **also):
    """The first record of a class that states all of `also` and none of `wants`, by its row."""
    for mpn in dict.fromkeys(r["mpn"] for r in G.rows(kind)):
        r = (G.named(kind, mpn) or [{}])[0]
        if r and not any(r.get(q) for q in wants) and all(r.get(k) if v is None else r.get(k) == v for k, v in also.items()):
            return r
    pytest.skip(f"every {kind} record states one of {wants}")


def test_a_ceramics_record_without_esr_or_bias_curve_gets_the_range_of_comparable_ones_and_says_so():
    r = _gaps("capacitor", ("esr_mohm",), same="class 2", area_mm2=None, rated_V=None)
    d = X.ceramic(r["capacitance_uF"] * 1e-6, 5.0, r["area_mm2"], r["mpn"])
    e = G.estimate("capacitor", "esr_mohm", dict(capacitance_uF=r["capacitance_uF"], area_mm2=r["area_mm2"], rated_V=r["rated_V"]), "class 2")
    assert d["ESR"] == pytest.approx((e.typ * 1e-3, e.low * 1e-3, e.high * 1e-3)) and "ESR" in d["filled"]
    assert f"record {r['mpn']}" in d["basis"] and "its record states no" in d["basis"] and "ESR" in d["basis"].partition("states no")[2]
    # and what a record does state stays as it is, without a range
    own = next(r for r in G.rows("capacitor") if r.get("esr_mohm") and r.get("same") == "class 2" and G.named("capacitor", r["mpn"]))
    d = X.ceramic(own["capacitance_uF"] * 1e-6, 5.0, own["area_mm2"], own["mpn"])
    assert d["ESR"] == (pytest.approx(own["esr_mohm"] * 1e-3),) * 3 and "ESR" not in d.get("filled", ())


def test_a_can_keeps_the_ripple_current_its_record_states_beside_an_estimated_esr():
    r = _gaps("capacitor", ("esr_100kHz_mohm",), same="aluminium electrolytic", ripple_A=None, area_mm2=None)
    d = X.polar(r["capacitance_uF"] * 1e-6, r["same"], r["mpn"], 30.0, 5.0)
    assert d["ripple"] == (r["ripple_A"],) * 3 and d["ESR"][1] < d["ESR"][2] and d["filled"] == ("ESR",)
    assert "its record states no ESR" in d["basis"]


def test_a_power_inductors_record_without_a_saturation_current_gets_that_of_comparable_ones():
    r = next((r for r in G.rows("inductor") if r["same"] == G.MAGNETIC and not r["isat_A"] and r["side_mm"] and r["dcr_mohm"] and G.named("inductor", r["mpn"])
              and G.estimate("inductor", "isat_A", dict(inductance_uH=r["inductance_uH"], side_mm=r["side_mm"], height_mm=r["height_mm"]), G.MAGNETIC)), None)
    if r is None:
        pytest.skip("every record states one")
    d = X.inductor(r["inductance_uH"] * 1e-6, r["mpn"], 99.0)
    assert d["DCR"] == (pytest.approx(r["dcr_mohm"] * 1e-3),) * 3 and d["source"] == "part_table" and d["filled"] == ("Isat",)
    assert d["Isat"][1] < d["Isat"][2] and "its record states no saturation current" in d["basis"]
    coil = next(r for r in G.rows("inductor") if r["same"] == G.COIL and G.named("inductor", r["mpn"]))
    d = X.inductor(coil["inductance_uH"] * 1e-6, coil["mpn"], coil["side_mm"])
    assert "Isat" not in d and "no saturation" in d["basis"]


def test_the_side_of_a_series_name_is_looked_up_once():
    G.side_of.cache_clear()
    assert G.side_of("L_Bourns-SRN6045") == G.side_of("L_Bourns-SRN6045") and G.side_of.cache_info()[:2] == (1, 1)


@pytest.fixture
def tables(tmp_path, monkeypatch):
    """A folder with the committed bead table, read in place of the committed folder; nothing of it stays in the caches."""
    fresh = lambda: [f.cache_clear() for f in (G._table, G.rows)]
    (tmp_path / "ferrite_bead.json").write_bytes((rowtable.DIR / "ferrite_bead.json").read_bytes())
    monkeypatch.setattr(rowtable, "DIR", tmp_path)
    fresh()
    yield tmp_path / "ferrite_bead.json"
    fresh()


def test_the_tables_of_the_rows_are_up_to_date():
    """The committed tables are what `python -m haslam.parts index` writes today, and give the same rows as the records, to the last digit."""
    new = G.tables()
    old = {p.stem: p.read_text(encoding="utf-8") for p in rowtable.DIR.glob("*.json")}
    assert sorted(old) == sorted(new) == sorted(G.READ)
    for kind in new:
        assert old[kind] == new[kind], f"{kind}: run `python -m haslam.parts index` as docs/topics/workflow/adding-parts.md says"
        got, called = rowtable.read(kind)
        assert got == G.read_rows(kind) and called == (G.read_called(got) if kind == "inductor" else None)


def test_a_table_of_today_is_used_without_a_word(tables, recwarn):
    assert len(G.rows("ferrite_bead")) > 1000 and not recwarn.list


@pytest.mark.parametrize("why", ["records changed", "code changed", "there is none", "cannot be read", "lines are not"])
def test_a_table_that_does_not_match_is_said_and_the_records_are_read(tables, monkeypatch, why):
    """Every number of the table is wrong here: one of them in the rows would be a table used after all."""
    head, body = tables.read_text().split("\n", 1)
    head, wrong = json.loads(head), body.replace("1", "2")
    head["lines"] = rowtable._digest([("", wrong.encode())])
    if why == "code changed":
        monkeypatch.setattr(rowtable, "_code", lambda: "other")
    elif why == "records changed":
        head["records"] = "0" * 64
    if why == "there is none":
        tables.unlink()
    elif why == "cannot be read":
        tables.write_text("<<<<<<< ours\n" + wrong)
    else:
        tables.write_text(json.dumps(head) + "\n" + (wrong if why != "lines are not" else wrong[:len(wrong) // 2]))
    with pytest.warns(RuntimeWarning, match=f"ferrite_bead.json is not used: .*{why}.*run `python -m haslam.parts index`"):
        got = G.rows("ferrite_bead")
    assert got == G.read_rows("ferrite_bead")


def test_a_changed_or_added_record_changes_the_digest(tmp_path):
    root = _library(tmp_path, makers=1, series=1, values=2)
    seen, one = [rowtable.digests("inductor", root)["records"]], next((root / "inductor").glob("*.json"))
    one.write_text(one.read_text() + " ")
    seen.append(rowtable.digests("inductor", root)["records"])
    one.rename(one.with_name("other.json"))
    seen.append(rowtable.digests("inductor", root)["records"])
    one.unlink(missing_ok=True)
    (root / "inductor" / "other.json").unlink()
    seen.append(rowtable.digests("inductor", root)["records"])
    assert len(set(seen)) == 4 and rowtable.read("inductor", root) is None       # another library has no table
