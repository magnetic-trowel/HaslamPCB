# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A part's core source reads its facts (bme280-array F48: a 2 uA TCA9548A I2C switch kept a 10 mA, 50 MHz class
core and showed a 245 mV supply.peak), and haslam says which parts run on class priors (F36)."""
import math
from types import SimpleNamespace as NS

import pytest

from haslam.circuit import brief as B
from haslam.excite import models as M, params as PA, prior_parts as PP, sources as S
from haslam.excite.beliefs import Ledger
from haslam.intent import facts as F

from test_excite_physics_set import _board, _fp, _pad


def _core(meta=None):
    tr = 2e-9
    return NS(name="core:U4:+1V8", kind="core",
              meta=dict(dict(kind="core", ref="U4", rail="+1V8", I=0.01, f_e=1 / (math.pi * tr), f_rep=50e6), **(meta or {})))


def _gen(facts):
    return PA.generic(Ledger(), _core(), "core", facts)


def test_without_facts_a_core_is_its_class_prior():
    p = _gen(None)
    assert (p["I"].typ, p["I"].lo, p["I"].hi, p["I"].source) == (0.01, pytest.approx(0.01 / 3), 0.03, "prior")
    assert p["t_i"].source == p["f_sw"].source == "prior"
    assert _gen({"parts": {"U9": {"core": False}}})["I"].source == "prior"


def test_a_stated_supply_draw_does_not_cap_the_core_current():
    """A core's edge currents are not bounded by its average draw: a stated I_A leaves the class step alone (only
    core_I_A or core: false change it). The removed charge-balance cap understated supply noise on every board
    that states I_A (review of 6379503)."""
    for draw in ([1e-7, 2e-6, 1e-5], 0.02):
        p = _gen({"parts": {"U4": {"I_A": draw}}})["I"]
        assert (p.typ, p.source) == (0.01, "prior") and "core_I_A" in p.basis


def test_core_facts_replace_the_class_values_and_the_basis_names_them():
    p = _gen({"parts": {"U4": {"I_A": 0.02, "core_I_A": [1e-6, 1e-5, 1e-4], "core_t_s": [5e-9, 2e-8],
                               "core_f_Hz": 1e5}}})
    assert (p["I"].typ, p["I"].source) == (1e-5, "intent") and "parts.U4.core_I_A" in p["I"].basis
    assert (p["t_i"].typ, p["t_i"].source) == (pytest.approx(1e-8), "intent") and "core_t_s" in p["t_i"].basis
    assert (p["f_sw"].typ, p["f_sw"].source) == (1e5, "intent") and "core_f_Hz" in p["f_sw"].basis


@pytest.mark.parametrize("bad, msg", [
    ({"parts": {"U4": {"core": "no"}}}, "true or false"),
    ({"parts": {"U4": {"core_f_Hz": 0}}}, "positive"),
    ({"parts": {"U4": {"core_t_s": [-1e-9, 1e-9]}}}, "positive"),
    ({"parts": {"U4": {"core_I_A": [1e-3, 1e-5, 1e-4]}}}, "lo <= typ <= hi"),
])
def test_check_facts_validates_the_core_keys(bad, msg):
    with pytest.raises(F.FactsError, match=msg):
        F.check_facts(bad)


def test_check_facts_takes_the_core_keys():
    F.check_facts({"parts": {"U4": {"core": False, "core_I_A": 0, "core_t_s": 1e-9, "core_f_Hz": [1e5, 4e5]}}})
    assert "core_I_A" in F.PART_CORE_KEYS


def _ic_board(tmp_path, value="KSZ9999X", pin="XI", crystal=False):
    """A board with the IC U1, a supply connector and, on U1's third and fourth pins, a crystal or nothing. The default is an Ethernet PHY without a part
    record: a recorded one takes its supply current from the record, not the class prior."""
    nets = ["+3V3", "GND", "A", "B"]
    j1 = [_pad("1", 0, 1, "+3V3"), _pad("2", 1, 2, "GND")]
    u1 = [_pad("1", 0, 1, "+3V3", "VCC" if pin else "", "power_in"), _pad("2", 1, 2, "GND", "GND" if pin else "", "power_in"),
          _pad("3", 2, 3, "A", pin, "bidirectional"), *([_pad("4", 3, 4, "B", "", "bidirectional")] if crystal else [])]
    y1 = [_fp("Y1", "8MHz", "Crystal:Crystal_SMD_3225-4Pin", 40, [_pad("1", 0, 3, "A"), _pad("2", 1, 4, "B")], 3)] if crystal else []
    return _board(tmp_path, nets, [_fp("J1", "Conn_01x02", "Connector:Conn_01x02", 5, j1, 1), _fp("U1", value, "Lib:U", 20, u1, 2), *y1])


def _cores(b, intent=None):
    br = B.build(b)
    return [s.name for s in S.add_all(M.build(b, br), br, intent=intent) if s.kind == "core"]


@pytest.mark.parametrize("value, pin, crystal, has", (
    ("74LVC1G125", "A", False, False), ("74HC595", "SRCLK", False, False), ("TS5A3166", "IN", False, False),          # a gate, a register, an analog switch
    ("74HCU04", "A", True, False), ("MAX809", "RESET", False, False),                                                   # an inverter at a crystal, a supervisor
    ("TXB0104", "A1", False, False), ("PCA9548A", "SCL", False, False), ("PCAL6416AHF", "SCL", False, False),           # a level shifter, an I2C switch, a port expander
    ("24LC256", "SCL", False, False), ("W25Q128JV", "CLK", False, False), ("AS6C4008-55PCN", "A0", False, False),       # EEPROM, flash, static RAM
    ("SP3491", "DI", False, False), ("MCP2551", "TXD", False, False), ("MAX3232", "T1IN", False, False), ("MCP2562", "", False, False),       # line transceivers
    ("DS90LV027A", "DI", False, False), ("DS90LV001", "", False, False), ("TUSB322", "CC1", False, False),              # what the names call a PHY
    ("ADS1115", "SCL", False, False), ("DAC8552", "SCLK", False, False),
    ("MT41K256M16TW-107", "CKE", False, True), ("W9825G6KH-6", "", False, True), ("S27KS0642", "RWDS", False, True), ("EMMC", "CMD", False, True),
    ("KSZ9031RNX", "XI", False, True), ("LAN8720A", "", False, True), ("DS90CR286", "RxCLKIN+", False, True),
    ("AD9215", "CLK", False, True), ("ADS1220", "MCLK", False, True), ("AD9910", "", False, True), ("MCP3911", "", False, True), ("AD7172-2BRUZ", "", False, True),
    ("MCP2515", "OSC1", False, True), ("CP2102N", "D+", False, True), ("MCP2515", "", True, True),
    ("74HC4046A", "", False, True), ("ADS7822U", "DCLOCK", False, False), ("ISOW7841", "", False, True), ("ADM2587E", "", False, True),       # an oscillator inside
    ("ADS1256", "", False, True), ("LTC2387-18", "", False, True), ("IS61LPS25636A", "", False, True), ("PCA9955B", "", False, True)))
def test_only_a_part_with_a_clocked_core_draws_a_core_current(tmp_path, value, pin, crystal, has):
    """Whole classes (logic, interface, memory) had one: an RS-485 transceiver was the loudest source of a charger board."""
    assert _cores(_ic_board(tmp_path, value, pin, crystal)) == ["core:U1:+3V3"] * has


def test_processors_have_a_core_and_a_converters_serial_clock_is_none():
    def said(sub, text, *fns):
        bd = NS(net_of={f"U1.{i}": f"n{i}" for i in range(len(fns))}, pin_fn={f"U1.{i}": f for i, f in enumerate(fns)}, grounds=set(), rails={},
                pads_of={}, part_kind={})
        return S.clocked(bd, "U1", sub, text)
    assert all(said(sub, "?", "IO1") for sub in ("mcu", "fpga", "processor", "soc", "module")) and not said("logic", "?", "CLK") and not said(None, "?", "CLK")
    assert not said("adc_dac", "MCP3208", "CLK", "DIN", "DOUT", "CS") and not said("adc_dac", "MCP4922", "SCK", "SDI")
    assert said("adc_dac", "ADS1220", "CLK", "SCLK", "DIN") == "its pin CLK" and said("adc_dac", "ADC10065", "CLK", "D0", "D1") == "its pin CLK"


@pytest.mark.parametrize("sub, name, fns, why", (
    *(("phy", "?", (f,), f"its pin {f}") for f in ("CLK_25M", "25MHz_CLK", "CLKIN_25M", "XTLI", "XTI", "TCLK", "PCLKIN", "CLK_XTALN")),
    ("adc_dac", "?", ("CLK_P", "CLK_N", "D0"), "its pin CLK_N"), ("adc_dac", "XPT2046", ("DCLK", "DIN", "DOUT"), None),
    ("memory", "?", ("CK", "CK#", "RAS#", "CAS#"), "its pin CK"), ("memory", "?", ("CKE_A",), "its pin CKE_A"), ("memory", "?", ("CK0_A",), "its pin CK0_A"),
    ("memory", "?", ("CLK", "ADSC#"), "its pin ADSC"), ("memory", "?", ("CLK", "CEN#"), "its pin CLK"), ("memory", "?", ("RAS#", "CAS#"), None),
    ("memory", "MX25UM25645G", ("SCLK", "DQS"), None),
    ("phy", "KSZ9999", ("TXD0", "MDC"), S.ASSUMED_PHY), ("phy", "DS90LV804", ("IN0+", "OUT0+"), None)))
def test_the_pins_that_show_a_clocked_core(sub, name, fns, why):
    bd = NS(net_of={f"U1.{i}": f"n{i}" for i in range(len(fns))}, pin_fn={f"U1.{i}": f for i, f in enumerate(fns)}, grounds=set(), rails={}, pads_of={}, part_kind={})
    assert S.clocked(bd, "U1", sub, name) == why


def _memory_board(tmp_path, value="W25Q128JV", pin="CLK", nets=("QSPI_SCLK", "QSPI_SCLK"), types=("bidirectional", "input")):
    """A processor U1, a memory U2 and, where their clock nets differ, a series resistor between them."""
    u1 = [_pad("1", 0, 1, "+3V3", "VCC", "power_in"), _pad("2", 1, 2, "GND", "GND", "power_in"), _pad("3", 2, 3, nets[0], "PB2" if pin else "", types[0])]
    u2 = [_pad("1", 0, 1, "+3V3", "VCC" if pin else "", "power_in"), _pad("2", 1, 2, "GND", "GND" if pin else "", "power_in"), _pad("3", 2, 3, nets[1], pin, types[1])]
    r1 = [_fp("R1", "22", "Resistor_SMD:R_0402_1005Metric", 30, [_pad("1", 0, 3, nets[0]), _pad("2", 1, 4, nets[1])], 4)] if nets[0] != nets[1] else []
    j1 = _fp("J1", "Conn_01x02", "Connector:Conn_01x02", 5, [_pad("1", 0, 1, "+3V3"), _pad("2", 1, 2, "GND")], 1)
    return _board(tmp_path, ["+3V3", "GND", *dict.fromkeys(nets)], [j1, _fp("U1", "STM32F405RG", "Lib:U", 20, u1, 2), _fp("U2", value, "Lib:U", 40, u2, 3), *r1])


def _clocks(b, role=None):
    """[(net, driver)] of the clock sources; role: every clock net's role in the brief instead of the one found."""
    br = B.build(b)
    for d in br["nets"].values():
        if role and d.get("role") in ("signal", "clock", "high_speed"):
            d["role"] = role
    bd = M.build(b, br)
    return [(s.meta["net"], s.pb) for s in S.add_all(bd, br) if s.kind == "clock"], bd.assumptions


@pytest.mark.parametrize("role", ("clock", "high_speed", "signal"))
def test_the_clock_of_a_serial_memory_is_one_source_whatever_its_nets_role(tmp_path, role):
    assert _clocks(_memory_board(tmp_path), role)[0] == [("QSPI_SCLK", "U1.3")]


def test_a_serial_memorys_clock_is_found_by_its_pin_then_by_its_net_and_behind_a_series_resistor(tmp_path):
    assert _clocks(_memory_board(tmp_path, nets=("N1", "N1")), "signal")[0] == [("N1", "U1.3")]
    assert _clocks(_memory_board(tmp_path, pin="", types=("", "")), "signal")[0] == [("QSPI_SCLK", "U1.3")]              # never the memory itself
    assert _clocks(_memory_board(tmp_path, nets=("PB2", "FLASH_CK")), "signal")[0] == [("PB2", "U1.3")]
    assert _clocks(_memory_board(tmp_path, types=("input", "input")), "clock")[0] == [("QSPI_SCLK", "U1.3")]           # KiCad's symbol of the RP2040
    got, said = _clocks(_memory_board(tmp_path, pin="", nets=("N1", "N1")), "signal")
    assert got == [] and any(a.startswith("clk:U2: neither a pin nor a net") for a in said)


@pytest.mark.parametrize("value", ("24LC256", "93LC46B", "AS6C4008-55PCN"))
def test_a_slow_or_parallel_memory_gets_no_clock_source_of_its_own(tmp_path, value):
    assert _clocks(_memory_board(tmp_path, value=value), "signal")[0] == []


def test_an_isolator_with_a_converter_inside_switches_at_its_sheets_rate_else_at_the_class_value(tmp_path):
    def core(value):
        b = _ic_board(tmp_path, value, "")
        br = B.build(b)
        (s,) = [s for s in S.add_all(M.build(b, br), br) if s.kind == "core"]
        return PA.generic(Ledger(), s, "core")
    p = core("ADM2587E")
    assert (p["f_sw"].typ, p["f_sw"].source) == (180e6, "part_table") and p["I"].source == "prior" and "isolated DC/DC converter inside" in p["I"].basis
    p = core("ISOW7841")
    assert (p["f_sw"].typ, p["f_sw"].source) == (50e6, "prior") and "assumed" in p["I"].basis


def test_a_stated_core_current_makes_a_core_where_the_rule_sees_none(tmp_path):
    b = _ic_board(tmp_path, "74LVC1G125", "A")
    assert _cores(b, {"parts": {"U1": {"core_I_A": 1e-3}}}) == _cores(b, {"parts": {"U1": {"core": True}}}) == ["core:U1:+3V3"]
    assert _cores(b, {"parts": {"U1": {"core": False, "core_I_A": 1e-3}}}) == _cores(b, {"parts": {"U1": {"I_A": 1e-3}}}) == []


def test_core_false_removes_the_core_source(tmp_path):
    b = _ic_board(tmp_path)
    br = B.build(b)
    assert [s.name for s in S.add_all(M.build(b, br), br) if s.kind == "core"] == ["core:U1:+3V3"]
    bd = M.build(b, br)
    srcs = S.add_all(bd, br, intent={"parts": {"U1": {"core": False}}})
    assert not [s for s in srcs if s.kind == "core"]
    assert any("core:U1" in a and "core: false" in a for a in bd.assumptions)
    # a haslam.intent/1 document is read through its facts
    bd = M.build(b, br)
    doc = {"schema": F.SCHEMA, "facts": {"parts": {"U1": {"core": False}}}}
    assert not [s for s in S.add_all(bd, br, intent=doc) if s.kind == "core"]


def test_parts_on_priors_names_the_parts_and_the_facts_that_fix_them(tmp_path):
    b = _ic_board(tmp_path)
    rows = PP.parts_on_priors(b, {})
    assert [r["ref"] for r in rows] == ["U1"]
    fixes = {it["fix"] for it in rows[0]["items"]}
    assert fixes == {"parts.U1.I_A", "parts.U1.core_I_A (or core: false)"}
    ln = PP.lines(rows)
    assert len(ln) == 1 and ln[0].startswith("U1") and "parts.U1.I_A" in ln[0] and "class prior" in ln[0]
    # a stated draw clears the supply prior but not the core's (an average draw does not bound edge currents)
    rows = PP.parts_on_priors(b, {"parts": {"U1": {"I_A": [1e-7, 2e-6, 1e-5]}}})
    assert [it["fix"] for it in rows[0]["items"]] == ["parts.U1.core_I_A (or core: false)"]
    # core: false and a stated draw: nothing on priors; core_I_A alone leaves the draw
    assert PP.parts_on_priors(b, {"parts": {"U1": {"I_A": 2e-6, "core": False}}}) == []
    rows = PP.parts_on_priors(b, {"parts": {"U1": {"core_I_A": 1e-5}}})
    assert [it["fix"] for it in rows[0]["items"]] == ["parts.U1.I_A"]


def test_the_priors_cli_prints_one_line_per_part(tmp_path, capsys):
    import json

    from haslam.intent.__main__ import main
    _ic_board(tmp_path)
    f = tmp_path / "facts.json"
    f.write_text(json.dumps({"parts": {}}))
    assert main(["priors", str(tmp_path / "t.kicad_pcb"), "--intent", str(f)]) == 0
    out = capsys.readouterr().out.splitlines()
    assert out[0].startswith("U1") and out[-1].startswith("1 part(s) on class priors")
    assert main(["priors", str(tmp_path / "t.kicad_pcb"), "--intent", str(f), "--json"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["ref"] == "U1"
