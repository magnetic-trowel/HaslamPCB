# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Wrong circuits must not pass the build, and correct ones must (haslamsynth.circuit, haslamsynth.partlib).

PLANTED are the 15 mistakes of the 2026-12-24 audit; the build accepted all of them, 14 without any new warning.
circuit_cases.CASES were written without sight of the checks."""
from pathlib import Path

import pytest
from circuit_cases import CASES, HEAD, TAIL
from conftest import HAVE_LIBS

from haslamsynth import Design, PartDef, PinDef, Ratings, VLimit, kicadlib, partlib
from haslamsynth.build import build
from haslamsynth.checks import Checker, Finding, summarize
from haslamsynth.lib import C, R

EXAMPLE = Path(__file__).resolve().parents[1] / "examples/usb-led/design.py"
needs_libs = pytest.mark.skipif(not HAVE_LIBS, reason="needs the KiCad symbol and footprint libraries")


@pytest.fixture(autouse=True)
def parsed_once(monkeypatch, _parsed={}):
    """A build parses KiCad's symbol libraries again, some 10 s; keep them between these builds."""
    read = kicadlib.SymbolLibs._lib

    def _lib(self, lib):
        key = str(self.path(lib))
        if key not in _parsed:
            _parsed[key] = read(self, lib)
        return _parsed[key]
    monkeypatch.setattr(kicadlib.SymbolLibs, "_lib", _lib)


def edited(edits):
    text = EXAMPLE.read_text()
    for old, new in edits:
        assert text.count(old) >= 1, old
        text = text.replace(old, new, 1)
    return text


def findings(tmp_path, text):
    (tmp_path / "design.py").write_text(text)
    _, found, status, _ = build(tmp_path / "design.py", use_kicad=False)
    return found, status


def told(found):
    """{check: severity} of what stops the build or is counted at the gate."""
    return {f.check: f.severity for f in found if f.consequence or f.severity == "error" and not f.waived_by}


FET, LDO = "pinmap=PINMAP_SOT23_FET", 'PinDef(4, "NC", "no_connect")'
ADJ = [("AP2112K-3.3TRG1", "AP2112K-ADJTRG1"), (LDO, 'PinDef(4, "ADJ", "input")'),
       ('u.nc_pins("NC", reason="no internal connection (datasheet pin table)")', '''fb = pwr.net("FB", v=(0, 1.0))
    ra = pwr.add(R("RTOP", "0603")); rb = pwr.add(R("10k", "0603"))
    v33.connect(ra[1]); fb.connect(ra[2], rb[1], u["ADJ"]); gnd.connect(rb[2])
    d.converter("U101", "linear", vin="+5V", vout="+3V3", v_in=(4.4, 5.0, 5.5), v_out=(3.2, 3.3, 3.4),
                i_out=(0, 0.05, 0.1), fb="power/FB", v_ref=0.8, why="LDO", source="ds")''')]
# mistake: (edits of the example, what must be reported)
PLANTED = {
    "fet_drain_source_swapped": ([(FET, 'pinmap={"G": "1", "S": "3", "D": "2"}')], {"part.pins_vs_library": "error"}),
    "fet_gate_drain_swapped": ([(FET, 'pinmap={"G": "3", "S": "2", "D": "1"}')], {"part.pins_vs_library": "error"}),
    "led_reversed": ([('led["A"]', 'led["K"]'), ('led["K"], q', 'led["A"], q')], {"circuit.led_reversed": "error"}),
    "ldo_vin_vout_swapped": ([('PinDef(1, "VIN"', 'PinDef(5, "VIN"'), ('PinDef(5, "VOUT"', 'PinDef(1, "VOUT"')],
                             {"part.pins_vs_library": "error"}),
    "ldo_enable_on_ground": ([('u["VIN"], u["EN"], cin', 'u["VIN"], cin'), ('u["GND"], cin', 'u["GND"], u["EN"], cin')],
                             {"circuit.enable_off": "error"}),
    "ldo_without_capacitors": ([('cin = pwr.add(C("1u", 16, "0603"))', ""), ('cout = pwr.add(C("1u", 16, "0603"))', ""),
                                (", cin[2], cout[2]", ""), (", cin[1])", ")"), (", cout[1])", ")"),
                                ('d.place.near(cin, u["VIN"], "tight")', "")], {"circuit.missing_capacitor": "error"}),
    "ldo_ground_pin_not_on_card": ([('PinDef(2, "GND", "power_in"), ', ""), ('u["GND"], ', ""),
                                    ('("GND",), 6.5)', '("EN",), 6.5)')],
                                   {"part.pins_vs_library": "error", "lib.unused_pads": "warning"}),
    "ldo_wrong_package": ([("SOT-23-5", "SOT-353_SC-70-5")], {"part.package_vs_library": "error"}),
    "led_resistor_150k": ([('R("150"', 'R("150k"')], {"circuit.led_current": "warning"}),
    "gate_pulldown_missing": ([('rg = drv.add(R("10k", "0603"))', ""), (", rg[1])", ")"), (", rg[2])", ")")],
                              {"circuit.floating_gate": "warning"}),
    "usb_connector_reversed": ([("j[1], f", "j[2], f"), ("gnd.connect(j[2]", "gnd.connect(j[1]")],
                               {"circuit.pin_on_wrong_net": "error"}),
    "resistor_power_claimed": ([('R("150", "0603")', 'R("150", "0603", p_max=0.5)')], {"part.generic_rating": "error"}),
    "p_channel_part_on_n_channel_card": ([('NMOS("2N7002"', 'NMOS("BSS84"')],
                                         {"part.polarity_vs_library": "error", "part.rating_vs_library": "error"}),
    "feedback_divider_for_8v8": ([*ADJ, ("RTOP", "100k")], {"circuit.feedback_divider": "error"}),
    # the LCSC code of a resistor on a regulator: only jlc.py's catalogue lookup can tell (not these checks)
    "lcsc_code_of_another_part": ([("ratings=Ratings(limits=[VLimit((\"VIN\",)",
                                    'fields={"LCSC": "C25804"}, ratings=Ratings(limits=[VLimit(("VIN",)')], {}),
}


@needs_libs
@pytest.mark.parametrize("name", PLANTED)
def test_planted_mistake_is_reported(tmp_path, name):
    edits, want = PLANTED[name]
    found, status = findings(tmp_path, edited(edits))
    assert told(found) == want
    assert status["ok"] == ("error" not in want.values())


@needs_libs
@pytest.mark.parametrize("edits", [[], [*ADJ, ("RTOP", "31.6k")]], ids=["example", "divider_for_3v3"])
def test_the_correct_board_is_clean(tmp_path, edits):
    found, status = findings(tmp_path, edited(edits))
    assert told(found) == {} and status["unacknowledged"] == 0


@needs_libs
@pytest.mark.parametrize("case", CASES, ids=[c["id"] for c in CASES])
def test_circuits_written_without_the_checks(tmp_path, case):
    text = edited(case["edits"]) if "edits" in case else \
        (HEAD + case["body"] + TAIL).replace("SLUG", repr(case["id"].replace("_", "-")))
    got = told(findings(tmp_path, text)[0])
    if case["wrong"]:
        assert set(case["find"]) <= set(got), case["why"]
        assert case["find"] or not got, "a known miss is now reported: add the check to `find`"
    else:
        assert set(got) == set(case["find"]) and "error" not in got.values(), case["why"]


# -- the gate ---------------------------------------------------------------------------------------


def test_only_unexplained_circuit_warnings_count():
    f = [Finding("circuit.floating_gate", "warning", "m"), Finding("part.pins_vs_library", "warning", "m"),
         Finding("circuit.no_pullup", "warning", "m", waived_by="me: the host pulls it up"),
         Finding("circuit.led_reversed", "error", "m"), Finding("circuit.gate_drive", "info", "m"),
         Finding("part.no_datasheet", "warning", "m"), Finding("rating.voltage", "warning", "m")]
    assert [x.consequence for x in f] == [True, True, False, False, False, False, False]
    assert summarize(f)["unacknowledged"] == 2


@needs_libs
def test_count_is_on_the_last_line_of_the_build(tmp_path, capsys):
    """pipeline.py records that line as the build stage's detail."""
    from haslamsynth.cli import main
    (tmp_path / "design.py").write_text(edited(PLANTED["gate_pulldown_missing"][0]))
    assert main(["build", str(tmp_path / "design.py"), "--no-kicad"]) == 0
    out = capsys.readouterr().out.strip().splitlines()
    assert "1 UNACKNOWLEDGED" in out[-1]
    assert any("circuit.floating_gate" in ln for ln in out[:-1])             # listed without -v
    report = (tmp_path / "out/report.md").read_text()
    assert "| Circuit warnings not acknowledged | 1 " in report and "warning (unacknowledged)" in report


# -- finding and reading a record ---------------------------------------------------------------------


def card(mpn, pins, footprint="", **kw):
    return PartDef(mpn=mpn, footprint=footprint, category="ic", pins=[PinDef(str(n), t) for n, t in pins.items()], **kw)


@pytest.mark.parametrize("card_mpn,record,same", [
    ("2N7002-7-F", "2N7002", "base"), ("SMAJ15A-E3/61", "SMAJ15A", "base"), ("PRTR5V0U2X,215", "PRTR5V0U2X", "base"),
    ("LM2596S-5.0/NOPB", "LM2596S-5.0", "base"), ("LM2596S-12", "LM2596S-5.0", None), ("2N7002K", "2N7002", None),
    ("TPS709B33DBVR", "TPS70933DBVR", None), ("AP2112K-ADJTRG1", "AP2112K-3.3TRG1", None),
    ("ESP32-C3", "ESP32", None), ("ESP32-S3", "ESP32", None), ("ESP32-C3FH4", "ESP32", None), ("ESP32-S3-WROOM-1", "ESP32", None)])
def test_another_part_is_not_taken_for_this_one(card_mpn, record, same):
    assert partlib._same_part(card_mpn, record) == same


@pytest.mark.parametrize("a,b,same", [
    ("VIN", "IN", True), ("VOUT", "OUT", True), ("VSS", "GND", True), ("~{EN}", "CE", True), ("ADJ", "FB", True),
    ("VIN", "OUT", False), ("G", "D", False), ("SW1", "SW2", False), ("GND1", "GND2", True), ("VIN", "VCC", True),
    ("OUT", "SW", True), ("K (cathode band)", "K", True), ("PA5", "GPIO5", None), ("EP", "GND", None)])
def test_pin_names_are_compared_by_function(a, b, same):
    assert partlib.same_function(a, b) in ((same, None) if same else (same,))


def test_record_with_other_pin_names_agrees():
    ref = partlib.Reference("library", "X", True, {"1": "IN", "2": "GND", "3": "EN", "4": "NC", "5": "OUT"})
    pins = lambda **k: [(n, k.get("p" + n, t), "passive") for n, t in
                        {"1": "VIN", "2": "VSS", "3": "CE", "4": "NC", "5": "VO"}.items()]
    assert not [d for d in partlib.compare_pins(pins(), ref) if d[0] != "unknown"]
    assert {k for k, _ in partlib.compare_pins(pins(p1="VO", p5="VIN"), ref)} >= {"differs"}


@pytest.mark.parametrize("footprint,package,fits", [
    ("SOT-23-5", "SOT-25", True), ("TSOT-23-5", "SOT-23-5", True), ("SOT-353_SC-70-5", "SOT-25 (SOT-23-5)", False),
    ("TO-252-3_TabPin2", "DPAK", True), ("D_SMC", "SMA (JEDEC DO-214AC)", False), ("My_Part", "LGA-12", None)])
def test_package_names(footprint, package, fits):
    assert partlib.compare_package(footprint, partlib.Reference("library", "X", True, {}, package))[0] is fits


# -- single rules, no KiCad ---------------------------------------------------------------------------

RES = lambda v: R(v, "0603").with_(symbol=None, pins=[PinDef("1"), PinDef("2")])
CAP = lambda v: C(v, 16, "0603").with_(symbol=None, pins=[PinDef("1"), PinDef("2")])


def circuit(*nets):
    d = Design("x")
    d.domain("LV", ref="GND")
    d.net("GND", domain="LV", v=0, kind="ground")
    for name, v, kind in nets:
        d.net(name, domain="LV", v=v, kind=kind, external=kind == "power")
    return d, d.block("b")


def wire(d, b, part, ref, *nets, **kw):
    p = b.add(part, ref, **kw)
    for i, n in enumerate(nets, 1):
        d.nets[n].connect(p[i])
    return p


def test_divider_against_the_declared_range():
    """A 12 V rail over 10k / 10k puts 6 V on a pin declared (and rated) for 3.3 V; the declared range hid it."""
    adc = PartDef(mpn="ADC1", category="ic", pins=[PinDef("1", "AIN", "input"), PinDef("2", "GND", "power_in")],
                  ratings=Ratings(limits=[VLimit(("AIN",), ("GND",), 3.6)]))

    def run(top):
        d, b = circuit(("VBAT", (0, 12), "power"), ("AIN", (0, 3.3), "analog"))
        wire(d, b, RES(top), "R1", "VBAT", "AIN")
        wire(d, b, RES("10k"), "R2", "AIN", "GND")
        wire(d, b, adc, "U1", "AIN", "GND")
        return [f for f in Checker(d).run() if f.check == "circuit.divider_range"]
    assert not run("30k")
    bad, = run("10k")
    assert bad.severity == "error" and "6 V" in bad.message and "rated 3.6 V" in bad.message


def test_bypass_to_the_parts_own_floating_ground():
    """The high side of an isolated amplifier has its capacitor to its own ground, which is not the domain's 0 V."""
    amp = PartDef(mpn="ISO1", category="ic", pins=[PinDef("1", "DCDC_OUT", "power_in"), PinDef("2", "HGND", "power_in")])
    d, b = circuit(("HSUP", (0, 5), "power"), ("HRTN", (0, 400), "power"))
    wire(d, b, amp, "U1", "HSUP", "HRTN")
    assert any(f.check == "circuit.no_bypass" for f in Checker(d).run())
    wire(d, b, CAP("100n"), "C1", "HSUP", "HRTN")
    assert not any(f.check == "circuit.no_bypass" for f in Checker(d).run())


def test_converter_keeps_its_feedback_facts():
    d, _ = circuit(("VIN", (0, 12), "power"), ("VOUT", (0, 3.4), "power"))
    cv = d.converter("U1", "buck", vin="VIN", vout="VOUT", v_in=12, v_out=3.3, i_out=1, f_sw_Hz=5e5, fb="FB", v_ref=0.8,
                     why="t")
    assert (cv.fb, cv.v_ref) == ("FB", 0.8)
