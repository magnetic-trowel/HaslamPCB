# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The match patterns of the board records (haslam.parts.board): a model writes them from datasheets (tools/research/physics/
build_part_table.py), and every board's parts are looked up in them, so each must name one part family and match
in bounded time (haslam.parts.library.match_problem). Checked over the committed records, whatever wrote it."""
import importlib.util
import json
import re
from pathlib import Path

import pytest

from haslam.excite.beliefs import best_match, lookup, match_of, match_problem, parts_table
from haslam.parts import board, library, lookuptable

ROOT = Path(__file__).resolve().parents[2]


def test_passive_identity_needs_an_unambiguous_order_code():
    assert not board.passive_path("LPS3015")
    assert not board.passive_path("LPS3015-102MRC CL10A475KO8NNNC")
    facts = lookup("1uH LPS3015-102MRC")
    assert facts["L_H"][0] == pytest.approx(1e-6)
    assert facts["DCR_max_ohm"][0] == pytest.approx(.075)
    assert "DCR_ohm" not in facts
    assert lookup("CL10A226MQ8NRNC")["C_F"][0] == pytest.approx(22e-6)


def test_passive_records_reach_host_circuit_and_respect_overrides():
    from types import SimpleNamespace as NS
    from haslam.excite import models
    from haslam.excite.circuit import Circuit
    bd = NS(circuit=Circuit("GND"), rails={"BAT": 3.15}, grounds={"GND"}, assumptions=[], inductors={}, stated_R={}, _alike={})
    pins = [NS(net="BAT", number="1"), NS(net="GND", number="2")]

    def add(ref, kind, value, mpn, fields=None):
        part = NS(value=value, lib_id="", fields=fields, text=lambda: f"{value} {mpn}")
        models._part(bd, ref, part, pins, kind, "", "", {}, False)
        return bd.circuit.elems[-1].par

    cap = add("C1", "capacitor", "CL10A475KO8NNNC", "")
    assert cap["C_nominal"] == pytest.approx(4.7e-6)
    assert cap["C"] == pytest.approx(3.35685e-6)
    assert cap["ESL"] == pytest.approx(.552e-9, abs=1e-15)
    other = add("C2", "capacitor", "100nF", "CL10A475KO8NNNC")
    assert other["C_nominal"] == pytest.approx(100e-9)
    add("L1", "inductor", "LPS3015-102MRC", "")
    assert bd.inductors["L1"]["L"] == pytest.approx(1e-6)
    assert bd.inductors["L1"]["DCR"] == pytest.approx(.075)
    add("L2", "inductor", "LPS3015-102MRC", "", {"facts.parts.DCR_ohm": .06})
    assert bd.inductors["L2"]["DCR"] == pytest.approx(.06)
    add("C3", "capacitor", "UNKNOWN", "")
    add("L3", "inductor", "UNKNOWN", "")
    from haslam.excite.evaluate import passive_evidence
    facts = passive_evidence(bd)
    assert facts["C1"]["nominal_source"] == "part_table" and facts["C1"]["bias_curve"]
    assert facts["C2"]["nominal_source"] == "board" and not facts["C2"]["bias_curve"]
    assert facts["L2"]["DCR_source"] == "intent"
    assert {ref for ref, row in facts.items() if row["nominal_source"] == "fallback"} == {"L3", "C3"}


def test_part_table_matches_are_narrow_and_bounded():
    bad = {e["match"]: match_problem(e["match"]) for e in parts_table() if match_problem(e["match"])}
    assert not bad, bad


@pytest.mark.parametrize("pat", [".*", "(?i).*", "(?i)^.?", "(?i)^TPS", "(?i)^(TPS62130|.?)", "(?i)^TPS62130|x",
                                 "(?x)#TPS62130", "(?i)^(a|a)+TPS62130", "(?i)^a?a?a?a?a?TPS62130",
                                 "(?i)^TPS62130[", "(?i)^" + "TPS62130" * 6, "(?i)LM35", "(?i)LM3(?![0-9])", "(?i)LM35(?![A-Z])"])
def test_broad_or_unbounded_matches_are_refused(pat):
    assert match_problem(pat)


@pytest.mark.parametrize("pat", ["MT3608", "(?i)^MC3[24]PF1510", "(?i)^LTC3525(E?SC6)?-5", "(?i)^LT1944(EMS|#|$)",
                                 "(?i)^MCP1640[BCD]?(?![0-9])", "(?i)TPSM5D1806", "(?i)^XL1509-3\\.3\\b", "(?i)LM35(?![0-9])"])
def test_part_family_matches_pass(pat):
    assert match_problem(pat) is None


STATIC = {"quiescent_uA", "input_capacitance_pF", "power_dissipation_capacitance_pF"}


def test_every_board_record_is_valid_and_reaches_the_evaluator():
    recs = board.records()
    assert not {p.name: library.check(r, p) for p, r in recs.items() if library.check(r, p)}
    # only CMOS logic, or a driver array without a supply pin, may give the evaluator nothing: its supply current follows from clock and load, which the sheet does not know
    static = [r for r in recs.values() if not board.facts(r)]
    assert [r["match"] for r in static if not set(r["params"]) & STATIC] == []
    assert len(parts_table()) == len(recs) and sum(not e["data"] for e in parts_table()) == len(static)


def test_a_record_without_facts_keeps_a_sister_from_answering(tmp_path):
    """The part's own record states no fact the evaluator reads: nothing is the answer, not the numbers of the family's broader pattern."""
    full = next(r for r in board.records().values() if r["class"] == "ic" and board.facts(r).get("I_supply_A"))
    bare = {k: v for k, v in full.items() if k not in ("params", "library")}
    for name, r in (("a", dict(full, mpn="XQ2003", match="XQ2003[A-Z]?")), ("b", dict(bare, mpn="XQ2003B", match="XQ2003B(?![0-9])[A-Z]?", params={}))):
        (tmp_path / f"{name}.json").write_text(json.dumps(r))
    parts = board.table(tmp_path)
    found = lambda text: board.lookup(text, best_match(parts, lambda e: e["match"], text))
    assert found("XQ2003A")["I_supply_A"][0] == board.facts(full)["I_supply_A"]
    assert best_match(parts, lambda e: e["match"], "XQ2003BD")["mpn"] == "XQ2003B" and found("XQ2003BD") == {}


def test_the_evaluator_uses_every_supply_state_a_record_gives():
    """facts() falls back on a third and three times the typical current; a record whose quietest or busiest state it
    passes over that way (a low end above the typical value, a high end below it) is wrong."""
    for path, r in board.records().items():
        got, p = board.facts(r).get("I_supply_A"), r["params"]
        if got and p["supply_A"].get("type") != board.DESIGN_RANGE:
            low, top = p.get("supply_min_A"), p.get("supply_max_A")
            assert low is None or got[0] == (low.get("typ") or pytest.approx(low["max"] * board.share(r)[0])), path.name
            assert top is None or got[2] == (top.get("max") or top["typ"]), path.name


def test_programmable_logic_gets_the_published_range_and_no_nominal_value():
    fpga = [r for r in board.records().values() if r["params"].get("supply_A", {}).get("type") == board.DESIGN_RANGE]
    assert len(fpga) >= 10
    for r in fpga:
        p, got = r["params"], board.facts(r)["I_supply_A"]
        assert got == [p["supply_min_A"]["typ"] if "supply_min_A" in p else p["supply_A"]["min"], p["supply_A"]["max"]]
        assert "typ" not in p["supply_A"] and 0 < got[0] < got[1]
        assert "RANGE: the current depends on the design" in board.sources(r)["I_supply_A"]


def test_facts_of_a_record():
    ds = dict(cond="", src="ds", loc="p. 1")
    rec = {"class": "controller", "params": {"clock_kHz": dict(ds, min=500, typ=570, max=640), "switch_high_side_mohm": dict(ds, typ=90),
                                             "iout_max_A": dict(ds, max=3)}}
    assert board.facts(rec) == {"f_sw_Hz": [5e5, 5.7e5, 6.4e5], "r_on_ohm": 0.09, "I_out_max_A": 3}
    assert board.facts({"class": "mcu", "params": {"supply_A": dict(ds, typ=0.03), "supply_max_A": dict(ds, max=0.05)}}) == \
        {"I_supply_A": [0.01, 0.03, 0.05]}
    assert board.facts({"class": "ic", "params": {"supply_A": dict(ds, typ=0.0015), "supply_max_A": dict(ds, max=0.003)}}) == \
        {"I_supply_A": [0.0005, 0.0015, 0.003]}
    # the quietest and the busiest state of a part that is in use in both (a bus transceiver, recessive and dominant)
    assert board.facts({"class": "ic", "params": {"supply_A": dict(ds, typ=0.05), "supply_min_A": dict(ds, typ=0.005),
                                                   "supply_max_A": dict(ds, max=0.07)}}) == {"I_supply_A": [0.005, 0.05, 0.07]}
    assert board.facts({"class": "ic", "params": {"supply_A": dict(ds, typ=0.01), "supply_max_A": dict(ds, typ=0.05)}}) == \
        {"I_supply_A": [0.01 / 3, 0.01, 0.05]}
    # a radio that mostly listens: transmitting draws over ten times the nominal current and is ordinary operation
    assert board.facts({"class": "module", "params": {"supply_A": dict(ds, typ=0.005), "supply_max_A": dict(ds, typ=0.09)}}) == \
        {"I_supply_A": [0.005 / 3, 0.005, 0.09]}
    assert board.facts({"class": "diode", "params": {"supply_A": dict(ds, typ=0.0015)}}) == {}
    assert library.check(dict(schema=library.SCHEMA, mpn="TL072", manufacturer="TI", **{"class": "ic"}, status="board record",
                              match="(?i)^TL072", sources=[dict(id="ds", kind="datasheet", url="https://x.example/a.pdf", revision="r",
                                                                retrieved="2026-12-24")],
                              params={"supply_A": dict(ds, typ=0.0014)}), None) == []
    # the key, not the ratio, says that a peak is the part's own; a load's current is iout_max_A and no supply current
    assert board.facts({"class": "module", "params": {"supply_A": dict(ds, typ=0.005), "supply_max_A": dict(ds, max=0.13)}}) == \
        {"I_supply_A": [0.005 / 3, 0.005, 0.13]}
    assert board.facts({"class": "module", "params": {"supply_A": dict(ds, typ=0.03), "iout_max_A": dict(ds, max=5)}}) == \
        {"I_supply_A": [0.01, 0.03, 0.09]}
    # a switch current limit is no output current, and an absolute maximum is its upper value
    rec = {"class": "controller", "params": {"current_limit_A": dict(ds, min=1.5, typ=1.8), "sw_abs_max_V": dict(ds, min=-0.3, max=30),
                                             "switch_low_side_mohm": dict(ds, typ=80, max=150)}}
    assert board.facts(rec) == {"I_sw_max_A": 1.5, "v_sw_max_V": 30, "r_on_ohm": [0.08, 0.08, 0.15]}
    assert "I_sw_max_A" not in board.facts(dict(rec, summary="synchronous buck controller for external MOSFETs"))
    # a clock set on the board: its range, and nothing when only the value at the data sheet's test resistor is known
    at = dict(ds, min=450, typ=500, max=550, cond="RT 200 kohm")
    assert board.facts({"class": "controller", "params": {"clock_kHz": at}}) == {}
    assert board.facts({"class": "controller", "params": {"clock_kHz": at, "clock_range_kHz": dict(ds, min=100, max=2500)}}) == {"f_sw_Hz": [1e5, 2.5e6]}
    clock = lambda by, **p: board.facts({"class": "controller", "params": {"clock_kHz": dict(ds, typ=500), **p}, "equations": {"clock_setting": {"set_by": by}}})
    assert clock("fixed") == {"f_sw_Hz": 5e5} and clock("resistor") == {} == clock("pin")
    assert clock("pin", clock_range_kHz=dict(ds, min=400, max=1200)) == {"f_sw_Hz": [4e5, 1.2e6]}
    # a boost switches its low side; a buck its high side
    both = {"switch_high_side_mohm": dict(ds, typ=68), "switch_low_side_mohm": dict(ds, typ=47)}
    on = lambda s: board.facts({"class": "controller", "params": both, "summary": s})["r_on_ohm"]
    assert on("5 V synchronous step-up (boost) converter") == 0.047 and on("5 V synchronous step-down converter") == 0.068


def test_a_sheet_with_only_a_maximum_gives_a_marked_range():
    ds = dict(cond="", src="ds", loc="p. 1")
    r = {"class": "ic", "mpn": "X", "manufacturer": "M", "sources": [dict(id="ds", kind="datasheet", url="https://x.example/a.pdf")],
         "params": {"supply_A": dict(ds, max=0.001)}}
    lo, typ, hi = board.facts(r)["I_supply_A"]
    assert hi == 0.001 and typ == pytest.approx(board.TYP_OF_MAX[board.OTHER][0] * 0.001) and lo == typ / 3
    assert "ASSUMED (typical)" in board.sources(r)["I_supply_A"]
    for m in (0.003, 0.080):                                 # a busier state with its own maximum
        r["params"]["supply_max_A"] = dict(ds, max=m)
        assert board.facts(r)["I_supply_A"] == [lo, typ, m]
    r["params"]["supply_max_A"] = dict(ds, max=0.003)
    r["params"]["supply_A"]["typ"] = 0.0005                  # a printed typical value is never replaced
    assert board.facts(r)["I_supply_A"] == [0.0005 / 3, 0.0005, 0.003]
    assert "ASSUMED" not in board.sources(r)["I_supply_A"]
    # a quiet state printed as a maximum alone: its assumed typical value is the low end, by the share of the part's function
    r["function"], r["params"]["supply_A"] = "can", dict(ds, typ=0.05)
    r["params"]["supply_min_A"], r["params"]["supply_max_A"] = dict(ds, max=0.01), dict(ds, max=0.07)
    share, n, _, _ = board.TYP_OF_MAX["can"]
    assert board.facts(r)["I_supply_A"] == [pytest.approx(share * 0.01), 0.05, 0.07]
    said = board.sources(r)["I_supply_A"]
    assert "ASSUMED (quiet state)" in said and f"{share} of it, the median for can ({n} sheets" in said and "ASSUMED (typical)" not in said


def test_a_typical_current_of_the_busiest_state_is_not_multiplied():
    ds = dict(cond="", src="ds", loc="p. 1")
    assert board.facts({"class": "ic", "params": {"supply_A": dict(ds, typ=0.003), "supply_max_A": dict(ds, typ=0.003)}}) == \
        {"I_supply_A": [0.001, 0.003, 0.003]}


def test_the_greatest_power_of_a_chip_is_no_running_current():
    ds = dict(cond="", src="ds", loc="p. 1")
    r = {"class": "mcu", "mpn": "X", "manufacturer": "M", "sources": [dict(id="ds", kind="datasheet", url="https://x.example/a.pdf")],
         "params": {"supply_A": dict(ds, max=0.1, type=board.CHIP_MAX)}}
    assert board.facts(r) == {}
    r["params"]["supply_min_A"] = dict(ds, typ=0.004)
    assert board.facts(r) == {"I_supply_A": [0.004, 0.1]}
    assert "ASSUMED" not in board.sources(r)["I_supply_A"] and "no nominal value is assumed" in board.sources(r)["I_supply_A"]


def test_the_assumed_shares_are_the_records_own_medians():
    # python -m haslam.parts shares prints the table to copy when this fails
    assert board.moved_shares(board.records().values()) == {}
    assert all(n >= board.PAIRS_MIN and lo <= x <= hi for x, n, lo, hi in board.TYP_OF_MAX.values())


def _printed(share, n, **more):
    ds = dict(src="ds", loc="p. 1")
    return [{"class": "ic", "mpn": "X", "params": {"supply_A": dict(ds, typ=share, max=1.0, cond="run")}, **more}] * n


def test_a_group_with_its_own_share_is_not_in_that_of_the_others():
    can, rest = _printed(0.4, board.PAIRS_MIN, function="can"), _printed(0.9, 3, function="rtc")
    assert board.typ_of_max(can + rest) == {board.OTHER: (0.9, 3, 0.9, 0.9), "can": (0.4, board.PAIRS_MIN, 0.4, 0.4)}
    assert board.typ_of_max(can[1:] + rest)[board.OTHER][1] == board.PAIRS_MIN + 2
    avr, other = dict(_printed(0.6, 1)[0], mpn="ATmega328P"), dict(_printed(0.6, 1)[0], mpn="ATxmega32A4U")
    assert [board.share({**r, "class": "mcu"})[1] for r in (avr, other)] == ["classic AVR", "mcu"]


def test_only_a_moved_median_breaks_the_shares():
    x, n, lo, hi = board.TYP_OF_MAX["can"]
    parts = lambda v: [r for g, (y, *_) in board.TYP_OF_MAX.items() if g not in ("can", board.OTHER, "mcu", "classic AVR")
                       for r in _printed(y, 2, function=g)] + _printed(v, 2, function="can") + \
        _printed(board.TYP_OF_MAX[board.OTHER][0], 2) + _printed(board.TYP_OF_MAX["mcu"][0], 2, **{"class": "mcu"}) + \
        _printed(board.TYP_OF_MAX["classic AVR"][0], 2, **{"class": "mcu", "mpn": "ATtiny85"})
    assert board.moved_shares(parts(x + 0.04)) == {} and board.moved_shares(parts(x + 0.2)) == {"can": (x, round(x + 0.2, 2))}


def test_only_a_pair_of_one_operating_state_counts():
    same = board.same_state
    assert same("ICC normal mode, dominant, RL = 60 ohm: typ 45 mA", "ICC normal mode, dominant, RL = 60 ohm: max 70 mA")
    assert same("active, 8 MHz, VCC = 5 V: typ 5 mA", "same condition, maximum")
    assert same("run, 48 MHz, VDD = 3.3 V, TA = 25 C: typ 5 mA", "run, 48 MHz, VDD = 3.3 V, up to 125 C: max 7 mA")
    assert same("IQ, per amplifier, IO = 0, VS = 5 V", "IQ, per amplifier, maximum")                 # says less, contradicts nothing
    assert not same("ICC3 operating current, read at 80 MHz", "ICC4 to ICC8 operating current, program / erase")
    assert not same("Active 8 MHz, VCC = 5 V", "Active 16 MHz, VCC = 5 V")
    assert not same("run mode from Flash, 72 MHz: typ 36 mA", "run mode from Flash, 48 MHz: max 50 mA")
    # the difference stands late in the text
    assert not same("high-speed mode, code from Flash, 48 MHz: typ 18.5 mA", "high-speed mode, code from SRAM, 48 MHz: max 50 mA")
    assert not same("run mode from Flash, 120 MHz, all peripherals on but the Ethernet MAC", "run mode from Flash, 120 MHz, all peripherals on with the Ethernet MAC")
    assert not same("running from the external clock, 64 MHz, VDD = 3.0 V", "running from the external clock, 64 MHz, VDD = 5.0 V")
    assert not same("active, 8 MHz: typ 5 mA", "same condition, 16 MHz")


@pytest.mark.parametrize("value, lib, same_as", [
    # the value names another part than the footprint: known, or unknown to the records (no fact at all)
    ("BMP580", "Package_LGA:BMP388", None), ("BMX160", "digikey-footprints:LGA-14L_2.5x3mm__LSM6DS3", "BMX160"),
    ("RV-8803", "RV-3028", "RV-8803"), ("SK6812", "keyboard_parts:LED_RGB_SK6812Mini-E", "SK6812"),
    ("SK6803Mini-E", "prettylib:Tonyu-SK6812MINI-E", None), ("LSM6DS3TR", "LCSC_parts:LSM6DSOTR_LGA-14", "LSM6DS3"),
    ("WS2812B", "LED_SMD:LED_SK6812MINI_PLCC4_3.5x3.5mm_P1.75mm", "WS2812B"),
    # the footprint library's nickname names the library's subject
    ("NCP115AMX330TCG", "RP2040_minimal:OnSemi_XDFN4-1EP_1.0x1.0mm_EP", None), ("RED", "SparkFun_IMU_Breakout_ICM-20948:LED-0603", None),
    # the footprint spells out the part that the value names, or the value extends the footprint's name
    ("ESP32", "Espressif:ESP32-S3-WROOM-1", "ESP32-S3-WROOM-1"), ("SK6812MINI", "libs2:YS-SK6812MINI-E_REVERSE", "SK6812MINI-E"),
    ("SK6812", "keyboard_parts:LED_RGB_SK6812Mini-E", "SK6812MINI-E"), ("SK6812", "LED_SMD:LED_SK6812_PLCC4_5.0x5.0mm_P3.2mm", "SK6812"),
    ("SK6812-E", "irex_LED_SMD:LED_SK6812-E_3.2x2.8mm", "SK6812MINI-E"),
    ("WS2812B", "XL-1010RGBC-WS2812B", "XL-1010RGBC-2812B"), ("LM2596-5.0", "LM2596", "LM2596"),
    # a value that names no part leaves it to the footprint: a description, a quantity, a size, an order code, a land pattern
    ("~", "Module:Raspberry_Pi_Pico", "Raspberry_Pi_Pico"), ("MCU", "x:RP2040-QFN-56", "RP2040"), ("C2040123", "x:RP2040-QFN-56", "RP2040"),
    ("SOT95P251X112-3N", "x:NDS331N", "NDS331N"),
    # spellings
    ("SK6812_MINI_E", "", "SK6812MINI-E"), ("WS2812_2020", "", "WS2812B-2020"), ("SN74LS32N", "", "74LS32"), ("AVR-64DA32", "", "AVR64DA32"),
    ("ESP-12", "", "ESP-12E"), ("Raspberry-Pi-Pico-W", "", None)])
def test_the_value_names_the_part_before_the_footprint_does(value, lib, same_as):
    got = {k: v[:3] for k, v in lookup(f"{value} {lib}", value=value).items()}
    assert got == ({k: v[:3] for k, v in lookup(same_as).items()} if same_as else {})
    assert bool(got) == bool(same_as)


def test_a_full_part_number_gets_its_own_record_and_a_family_its_range():
    f = lambda t: lookup(t)["f_sw_Hz"]
    assert f("LMR51430XDDCR Package_TO_SOT_SMD:SOT-23-6")[:3] == (5e5, 4.5e5, 5.6e5)
    assert f("LMR51430YFDDCR")[:3] == (1.1e6, 9.5e5, 1.25e6)
    assert f("LMR51430")[1:3] == (4.5e5, 1.25e6)
    assert f("LMR16006X")[1:3] == (5.95e5, 8.05e5) and f("LMR16006Y")[1:3] == (1.785e6, 2.415e6)
    assert f("LMR16006")[1:3] == (5.95e5, 2.415e6)
    many = f("LMR33620")
    assert many[1:3] == (3.4e5, 2.4e6) and many[3].startswith("AMBIGUOUS (variant)") and "LMR33620CDDAR" in many[3]
    assert lookup("TPS62130RGTT")["r_on_ohm"][:3] == (0.09, 0.09, 0.17)       # the small reel of TPS62130RGTR
    assert lookup("TPS6213") == {}                                            # stops inside a number
    assert lookup("AP3015")["I_sw_max_A"][0] == 0.3                           # not the AP3015A's 75 mA


@pytest.mark.parametrize("text,peak", [
    ("ESP32", .379), ("ESP32-D0WD-V3", .379), ("ESP32_DEVKIT_V1", .379), ("ESP32-WROOM-32D", .379), ("ESP32-CAM", .379), ("ESP32-WROOM-32E", .379),
    ("ESP32-PICO-D4", .37), ("ESP32-S2", .31), ("ESP32-S2-MINI-1-N4R2", .302), ("ESP32-S2-WROOM", .34), ("ESP32-S3R8", .34),
    ("ESP32-S3-WROOM-1-N16R8", .355), ("ESP32-S3-WROOM-2", .355), ("ESP32-C3FH4", .335), ("ESP32 C3 super mini", .335), ("XIAO ESP32C3", .335),
    ("ESP32-C3-MINI-1", .35), ("ESP32-C3-WROOM-02-H4", .345), ("ESP32-C5-WROOM-1", .403), ("ESP32-C6", .354), ("ESP32-C6-MINI-1", .382),
    ("ESP32-H2-MINI-1", .123), ("ESP32P4", .15)])
def test_every_esp32_variant_gets_its_own_sheet(text, peak):
    assert lookup(text)["I_supply_A"][2] == peak


@pytest.mark.parametrize("text,record", [
    ("NRF24L01+PA+LNA", "nrf24l01-pa-lna"), ("nRF24L01_PA_LNA_ceramic", "nrf24l01-pa-lna"), ("NRF24L01_Breakout", "nrf24l01p"),
    ("LM2576HVS-5", "lm2576hv"), ("LM2576S-ADJ", "lm2576tv-5g"), ("ProMicro", "promicro"), ("ProMicro_RP2040", "rp2040"), ("PROMICROLOCK", None),
    ("ProMicro Lily58:ProMicro", "promicro"), ("ESP32-S3-MINI-1 RF_Module:ESP32-S2-MINI-1", "esp32-s3-mini-1-n4r2"),
    ("ESP32-H2-MINI-1 RF_Module:ESP32-C3-MINI-1", "esp32-h2-mini-1"),
    ("RP2040-Zero", "rp2040"), ("Raspberry Pi Pico", "raspberrypi-pico"), ("Raspberry_Pi_Pico_W", None), ("AP62301_TSOT", "ap62301wu-7")])
def test_a_text_finds_the_record_of_its_own_part(text, record):
    hit = best_match([dict(r, name=p.stem) for p, r in board.records().items()], lambda r: r["match"], text)
    assert (hit and hit["name"]) == record


def test_the_largest_input_voltage_is_the_one_for_operation():
    for path, r in board.records().items():
        top, limit = r["params"].get("vin_max_V"), r["params"].get("vin_abs_max_V")
        if top:
            assert "absolute" not in top["loc"].lower() and "limiting" not in top["loc"].lower(), path.name
            assert limit is None or limit["max"] >= top["max"], path.name


def test_corrected_records():
    mt = lookup("MT3608 SOT-23-6")
    assert mt["v_sw_max_V"][0] == 30 and mt["r_on_ohm"][:3] == (0.08, 0.08, 0.15) and "I_out_max_A" not in mt
    assert lookup("MT3608L") == {}                                            # another data sheet
    assert lookup("TPS63802DLAR")["f_sw_Hz"][1:3] == (1.4e6, 2.1e6)


def test_board_and_full_records_agree_or_say_why():
    from haslam.parts.__main__ import compare
    assert compare() == []


def _build():
    spec = importlib.util.spec_from_file_location("build_part_table", ROOT / "tools/research/physics/build_part_table.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _facts(match, part="TPS62130"):
    return {"identified": True, "kind": "switching_regulator", "part": part, "query": part, "match": match,
            "manufacturer": "TI", "datasheet": {"url": "https://example.com/a.pdf", "revision": "A", "pdf": "pdf/a.pdf"},
            "values": {"f_sw_Hz": {"typ": 2.5e6, "verified": True, "page": 5}}}


def test_build_part_table_refuses_a_broad_match_and_keeps_a_part_family(tmp_path, capsys):
    b = _build()
    for pat in (".*", "(?i).*", "(?i)^TPS|x", "(?i)^.?", "(("):     # refused: the values stay on the part number
        assert b.record(_facts(pat), "2026-01-01")["match"] == "TPS62130"
        assert "refused" in capsys.readouterr().err
    assert b.record(_facts(".*", part="TPS"), "2026-01-01") is None             # a part number too short to name one part
    assert b.record(_facts("(?i)^TPS62130(?!\\d)"), "2026-01-01")["match"] == "(?i)^TPS62130(?!\\d)"
    assert b.record(_facts("(?i)^TPS62130$"), "2026-01-01")["match"] == "(?i)^TPS62130\\b"
    # a whole run: a hostile facts file's numbers reach only its own part, the hand-written entry stays
    (tmp_path / "facts").mkdir()
    (tmp_path / "facts" / "bad.json").write_text(json.dumps(_facts(".*", "EVIL1")))
    (tmp_path / "facts" / "ok.json").write_text(json.dumps(_facts("(?i)^TPS62130")))
    out = tmp_path / "board"
    out.mkdir()
    hand = {k: v for k, v in b.record(_facts("MT3608", "MT3608"), "2026-01-01").items() if k != "library"}
    (out / "mt3608.json").write_text(json.dumps(hand))
    b.main([str(tmp_path), "--out", str(out)])
    parts = board.table(out)
    assert [e["match"] for e in parts] == ["MT3608", "EVIL1", "(?i)^TPS62130"]
    assert [best_match(parts, lambda e: e["match"], n, n)["match"] for n in ("MT3608", "TPS62130RGT")] == \
        ["MT3608", "(?i)^TPS62130"]
    assert best_match(parts, lambda e: e["match"], "LM2596S-5.0", "LM2596S-5.0") is None


def test_add_only_leaves_existing_values(tmp_path):
    b = _build()
    out, facts = tmp_path / "board", tmp_path / "facts"
    facts.mkdir()
    f = _facts("(?i)^TPS62130")
    (facts / "a.json").write_text(json.dumps(f))
    b.main([str(tmp_path), "--out", str(out)])
    f["values"] = {"f_sw_Hz": {"typ": 1e6, "verified": True, "page": 5}, "I_out_max_A": {"typ": 3, "verified": True, "page": 1}}
    (facts / "a.json").write_text(json.dumps(f))
    b.main([str(tmp_path), "--out", str(out), "--add-only", "f_sw_Hz,I_out_max_A"])
    board.table.cache_clear()
    assert board.table(out)[0]["data"] == {"f_sw_Hz": 2.5e6, "I_out_max_A": 3}


def test_equally_long_names_are_taken_in_the_order_of_the_text():
    """Two whole part numbers of one length: the first counts, whatever the hash seed (110 corpus texts name two)."""
    assert board.full('1N4148 Diode_SMD:D_SOD-123 B5819W')[2]=='1N4148'
    assert board.full('B5819W Diode_SMD:D_SOD-123 1N4148')[2]=='B5819W'


def test_a_printed_maximum_of_the_supply_current_is_the_high_end():
    """The evaluator reads the high end from supply_max_A only: without it a maximum beside a typical is lost to three times the typical."""
    lost = []
    for p in sorted((library.ROOT.parent / "board").glob("*.json")):
        params = json.loads(p.read_text())["params"]
        a = params.get("supply_A") or {}
        if a.get("typ") is not None and a.get("max") is not None and "supply_max_A" not in params:
            lost.append(p.name)
    assert not lost


def test_no_board_record_hides_another():
    """Of two board records that match one part number the longer match answers alone, so each part needs its facts in one record."""
    entries = [(json.loads(p.read_text()), p.name) for p in sorted((library.ROOT.parent / "board").glob("*.json"))]
    assert len(entries) > 400
    for r, name in entries:
        own = match_of(r["match"], r["mpn"])
        for q, other in entries:
            if q is not r and own and (m := match_of(q["match"], r["mpn"])):
                assert len(m.group(0)) < len(own.group(0)), f"{other} hides {name}"


# classes the evaluator does not read, whose facts share a key with one it does
UNREAD = library.WOUND+('bridge','igbt','jfet','sense_resistor','fuse','resettable_fuse','ntc','inrush_limiter',
                        'led','crystal','resonator','photodiode','phototransistor')


@pytest.mark.parametrize('kind',UNREAD)
def test_a_class_the_evaluator_does_not_read_changes_no_lookup(kind):
    paths = sorted((library.ROOT/kind).glob('*.json'))
    assert paths and kind not in board.FULL_CLASSES
    names,at = board._names()
    assert {p.parent.name for p in at.values()}==set(board.FULL_CLASSES)
    for p in paths:
        r = library.load(p)
        assert board.facts(r)=={} and board._sources(r)=={}
        assert p not in board.full(r['mpn'])[0]


# board records whose mpn field names a family, a module board or a placeholder instead of an order code: {record: an order code of the family, or the
# module as boards write it}, which has to find the record
FAMILY_NAMES = {
    "avr64da": "AVR64DA48", "avr64dd": "AVR64DD28-I/STX", "stm32f030": "STM32F030C8T6", "stm32f070": "STM32F070CBT6",
    "stm32f303xb-xc": "STM32F303CCT6", "stm32f401xb-xc": "STM32F401CCU6", "stm32l15x-a": "STM32L151C8T6A",
    "nrf24l01-pa-lna": "NRF24L01+PA+LNA", "adafruit-16channel-servo-driver": "Adafruit_16-Channel_Servo_Driver",
    "atsamd10-d11": "ATSAMD10D13A-SS", "atsamd20": "ATSAMD20E17A-MU", "atsaml21": "ATSAML21E18B-AUT",
    "attiny4-10": "ATTINY10-TS8R", "ch32v203": "CH32V203C8T6", "gal16v8-q": "GAL16V8B-25QP", "lpc13xx": "LPC1315FBD48",
    "lpc81x": "LPC812M101JDH20", "lpc82x": "LPC824M201JHI33", "mcimx6y": "MCIMX6Y7DVM09AB",
    "mk20dx-72": "MK20DX256VLH7", "mk22fn512": "MK22FN512VLH12", "mkl26z": "MKL26Z256VLH4", "mkl27z": "MKL27Z256VFM4",
    "msp430g2x13-g2x53": "MSP430G2553IPW20R", "pic18f2xk22-4xk22": "PIC18F46K22-I/PT", "stm32f100": "STM32F100C4T6B",
    "stm32f303re": "STM32F303RE", "stm32f401xd-xe": "STM32F401RET6", "stm32wb55": "STM32WB55CEU6",
    "atsam3s": "ATSAM3S1AA-AU", "atsam4s4-s2": "ATSAM4S2AA-AU", "ch554": "CH554T", "ch559": "CH559T",
    "cy8c58lp": "CY8C5868LTI-LP039", "efr32mg24-10dbm": "EFR32MG24B310F1536IM48-B", "mk22fn1m0": "MK22FN1M0AVLH12",
    "mkl03z": "MKL03Z32VFK4", "mkl17z": "MKL17Z256VFM4", "mkl26z-small": "MKL26Z128VFM4",
    "pic18f2x-4xj50": "PIC18F26J50", "pic18f2x-4xj53": "PIC18F26J53", "pic18f2x-5xk42": "PIC18F47K42",
    "pic32mx1xx-2xx": "PIC32MX270F256B", "stm32f102x8-xb": "STM32F102C8", "stm32f303x6-x8": "STM32F303K8T6",
    "stm32l151-l152xc": "STM32L152RCT6",
    "adm560": "ADM560JRZ", "cc3120": "CC3120RNMRGK", "drv5032": "DRV5032FADBZR", "lm19": "LM19CIZ/NOPB",
    "lm20": "LM20CIM7X", "lm26": "LM26CIM5-TPA", "lm34d": "LM34DMX/NOPB", "lm50": "LM50CIM3", "lm56": "LM56CIM",
    "lm57": "LM57CISD-5", "lm61": "LM61CIM3X/NOPB", "lm62": "LM62CIM3/NOPB", "lm63": "LM63CIMA",
    "lm64": "LM64CILQ-F/NOPB", "lm70": "LM70CIMM-3", "lm71": "LM71CIMF", "lm73": "LM73CIMK-0", "lm74": "LM74CITP-3",
    "lm76": "LM76CHM-5", "lm77": "LM77CIM-3", "lm86": "LM86CIM", "lm89": "LM89CIM", "lm90": "LM90CIMM/NOPB",
    "lm92": "LM92CIM", "lm99": "LM99CIMM/NOPB", "m24c04": "M24C04-W", "opt101": "OPT101P", "pn7160": "PN7160A1HN",
    "sx1308": "SX1308IMLTRT", "tle9250": "TLE9250SJ", "tmp302": "TMP302ADRLR", "tmp303": "TMP303ADRLR",
    "w65c21": "W65C21N6TPLG-14"}


def test_every_board_record_is_found_by_the_parts_it_names():
    entries = [dict(json.loads(p.read_text()), name=p.stem) for p in sorted((library.ROOT.parent / "board").glob("*.json"))]
    lost = set()
    for r in entries:
        for mpn in filter(None, re.split(r"\s*[,;]\s*|\s+/\s+|\s+and\s+", re.sub(r"\([^)]*\)", "", r["mpn"]).strip())):
            if best_match(entries, lambda e: e["match"], mpn, mpn) is not r:
                lost.add(r["name"])
    assert lost - set(FAMILY_NAMES) == set()
    found = {n: best_match(entries, lambda e: e["match"], code, code) for n, code in FAMILY_NAMES.items()}
    assert {n: e and e["name"] for n, e in found.items()} == {n: n for n in FAMILY_NAMES}


@pytest.mark.parametrize("record, own, others", [
    ("am26ls31", "AM26LS31CDR AM26LS31CN AM26LS31CNSR AM26LS31CDBR", "AM26LS31MFKB AM26LS32ACDR"),
    ("m27c512", "M27C512 27C512 M27C512-10F1 M27C512-90B1", "W27C512-45Z AT27C512R-70PU TMS27C512-10JL AM27C512"),
    ("lm35", "LM35 LM35AH LM35CAZ/NOPB LM35CZ LM35DH LM35DMX/NOPB LM35DP LM35DT LM35DZ/NOPB", "LM358 LM3578 LM350"),
    ("lm45", "LM45 LM45B LM45C LM45BIM3 LM45CIM3X/NOPB", "LM4562 LM35"),
    ("bq40z50-r2", "BQ40Z50-R2 BQ40Z50RSMR-R2 BQ40Z50RSMT-R2 BQ40Z50RSMR-R2G4", "BQ40Z50 BQ40Z50RSMR BQ40Z50RSMR-R1 BQ40Z50RSMR-R3"),
    ("bq28z610", "BQ28Z610 BQ28Z610DRZR BQ28Z610DRZT BQ28Z610DRZRG4", "BQ28Z610-R1 BQ28Z610DRZR-R1 BQ28Z610DRZT-R1"),
    ("tps25751", "TPS25751 TPS25751DREFR TPS25751SRSMR", "TPS25751A TPS25751ADREFR TPS25750DRJKR"),
    ("hmc349", "HMC349ALP4CE HMC349ALP4CETR", "HMC349AMS8G HMC349MS8G"),
    ("tps65983b", "TPS65983B TPS65983BAZBHR", "TPS65983 TPS65983AZBHR TPS65983ABZBHR"),
    ("asek", "ASEK-32.768kHz ASEK-32.768KHZ-L-R-T", "")])
def test_order_codes_find_their_record(record, own, others):
    entries = [dict(json.loads(p.read_text()), name=p.stem) for p in sorted((library.ROOT.parent / "board").glob("*.json"))]
    found = lambda mpn: (best_match(entries, lambda e: e["match"], mpn, mpn) or {}).get("name")
    assert {m: found(m) for m in own.split()} == dict.fromkeys(own.split(), record)
    assert record not in {found(m) for m in others.split()}


def test_the_lookup_table_is_up_to_date():
    assert lookuptable.FILE.read_text(encoding="utf-8") == lookuptable.build(board.records()), \
        "run `python -m haslam.parts index` as docs/topics/workflow/adding-parts.md says"


@pytest.mark.parametrize("pattern, starts", [
    ("(?i)LM2596", ["LM259"]), ("(SN)?74HC08(?![0-9])", ["74HC0", "SN74H"]), ("X[CA]7A", ["XA7A", "XC7A"]),
    ("R-?78K", ["R-78K", "R78K"]), ("(?<!EK-)TM4C", ["TM4C"]), ("AB{2,3}C", ["ABBBC", "ABBC"]), ("AB*C", ["ABBBB", "ABBBC", "ABBC", "ABC", "AC"]),
    (r"AB\d+", ["AB"]), (".?AB", [""]), ("A(?=B)", ["A"])])
def test_the_starts_of_a_pattern(pattern, starts):
    assert lookuptable.starts(pattern) == starts


def test_the_lookup_table_gives_the_answers_of_all_the_patterns(tmp_path):
    """The candidates of a text hold every entry whose pattern matches it, in the same order."""
    entries = parts_table()
    names = [n for e in entries[::150] for n in re.findall(r"[A-Za-z0-9./+-]+", e["mpn"])]
    texts = [*names, *(f"100nF_{n.lower()} Package_SO:SOIC-8 {m}" for n, m in zip(names, names[1:])), "", None, "espſ32 KSZ8081 µC"]
    for t in texts:
        assert [e["match"] for e in lookuptable.candidates(t) if match_of(e["match"], t)] == \
            [e["match"] for e in entries if match_of(e["match"], t)]
        best = best_match(entries, lambda e: e["match"], t)
        mine = best_match(lookuptable.candidates(t), lambda e: e["match"], t)
        assert best == (mine and board.entry(mine["name"]))
