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
from haslamsynth.circuit import inductor_current, usb_side
from haslamsynth.converter import Converter
from haslamsynth.lib import C, L, R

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
    p = b.add(part, ref=ref, **kw)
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


# -- USB data lines ------------------------------------------------------------------------------------

def of(d, *checks, sym=None):
    return [f for f in Checker(d, sym).run() if f.check in checks]


@pytest.mark.parametrize("name,side", [
    ("D+", "+"), ("USB_DM (PA11)", "-"), ("PU.0/DP", "+"), ("UD-", "-"), ("USB_OTG_FS_DP", "+"), ("USBDP_DN1", "+"),
    ("USB0_DM", "-"), ("PA11", ""), ("USB_SSTXP_DN4", ""), ("USB_OTG_HS_ULPI_D3", ""), ("VDDUSB", ""), ("SHDN", ""),
    ("USB_VBUS", ""), ("DTR", ""), ("USB_D_+", "+"), ("USB1.D-", "-"), ("USBD0_N", "-"), ("USBOTG_P", "+"),
    ("USB_STP", ""), ("IO2/D1P145", "")])
def test_usb_line_named_by_a_pin(name, side):
    assert "".join(usb_side(name)) == side


def part(mpn, cat, names, **kw):
    return PartDef(mpn=mpn, category=cat, pins=[PinDef(str(i), n) for i, n in enumerate(names, 1)], **kw)


def usb(plus, minus, between="22", mcu=("PA11/USB_DM", "PA12/USB_DP"), plug=("D+", "D-")):
    """Connector, series resistors, flow-through ESD part, then the MCU: its D- pin on net `minus`, its D+ pin
    on `plus`. C1 is the connector's D+. The net names say nothing."""
    d, b = circuit(*[(n, (0, 3.6), "diff") for n in ("A1", "A2", "B1", "B2", "C1", "C2")])
    wire(d, b, part("PLUG", "connector", plug), "J1", "A1", "A2")
    wire(d, b, RES(between), "R1", "A1", "B1")
    wire(d, b, RES(between), "R2", "A2", "B2")
    esd = wire(d, b, part("ESD", "tvs", ["I/O1", "GND", "I/O2", "I/O2", "NC", "I/O1"]), "U2", "B1", "GND", "B2", "C2")
    d.nets["C1"].connect(esd[6])
    wire(d, b, part("MCU", "ic", mcu), "U1", minus, plus)
    return of(d, "circuit.crossed_pair")


def test_usb_pair_exchanged_behind_resistors_and_esd():
    assert not usb("C1", "C2")
    bad = usb("C2", "C1")
    assert [f.severity for f in bad] == ["error"] * 2
    assert "J1 pin 1 (D+) is D+" in bad[0].message and "U1 pin 1 (PA11/USB_DM) is D-" in bad[0].message


def test_usb_pair_says_nothing_without_two_names():
    assert not usb("C2", "C1", mcu=("PA11", "PA12"))
    assert not usb("C2", "C1", between="1.5k")                       # a pull-up to a pin, not a series resistor
    assert not usb("C2", "C1", mcu=("DP", "SEG_A"))                  # a display's decimal point
    assert not usb("C2", "C1", mcu=("USB_DM/USB1_DP", "USB_DP/USB1_DM"))


def test_charging_port_that_shorts_the_pair_is_not_crossed():
    d, b = circuit(("X", (0, 3.6), "signal"))
    wire(d, b, part("PLUG", "connector", ["D+", "D-"]), "J1", "X", "X")
    wire(d, b, part("DET", "ic", ["DP", "DM"]), "U1", "X", "X")
    assert not of(d, "circuit.crossed_pair")


@needs_libs
@pytest.mark.parametrize("dp,dm,bad", [("PA10/PA12", "PA9/PA11", 0), ("PA9/PA11", "PA10/PA12", 2)])
def test_usb_line_from_the_symbols_alternate_functions(dp, dm, bad):
    """The STM32's pins are PA11 and PA12; only the alternate functions of KiCad's symbol say USB."""
    d, b = circuit(("L1", (0, 3.6), "diff"), ("L2", (0, 3.6), "diff"))
    wire(d, b, part("PLUG", "connector", ["D+", "D-"]), "J1", "L1", "L2")
    u = b.add(PartDef(mpn="STM32F042F6P6", category="ic", symbol="MCU_ST_STM32F0:STM32F042F6Px"), "U1")
    d.nets["L1"].connect(u[dp])
    d.nets["L2"].connect(u[dm])
    assert len(of(d, "circuit.crossed_pair", sym=kicadlib.SymbolLibs())) == bad


# -- converters ----------------------------------------------------------------------------------------

def conv(topology, **kw):
    return Converter("U1", topology, "VIN", "VOUT", (0,) * 3, (0,) * 3, (0,) * 3, (0,) * 3, kw.get("eta"), kw.get("f"), "", "")


def test_inductor_current_equations():
    near = lambda *v: pytest.approx(v, rel=1e-3)
    # 12 to 3.3 V, 2 A, 4.7 uH, 500 kHz: ripple 3.3 (1 - 0.275) / 2.35 = 1.0181 A
    assert inductor_current(conv("buck", f=5e5), 12, 3.3, 2, 4.7e-6)[:4] == near(2, 1.0181, 2.0215, 2.5090)
    # 5 to 12 V, 0.5 A, 90 %, 10 uH, 1 MHz: 12 x 0.5 / 4.5 = 1.3333 A; ripple 5 (1 - 5/12) / 10 = 0.29167 A
    assert inductor_current(conv("boost", f=1e6, eta=(0.8, 0.9)), 5, 12, 0.5, 1e-5)[:4] == near(1.33333, 0.29167, 1.33599, 1.47917)
    # four switches use whichever applies
    assert inductor_current(conv("buck_boost", f=1e6), 5, 12, 0.5, 1e-5)[0] == pytest.approx(1.2)
    assert inductor_current(conv("buck_boost", f=1e6), 24, 12, 0.5, 1e-5)[0] == pytest.approx(0.5)
    # 0.1 A with 1.0181 A of ripple is discontinuous: a triangle of 0.4512 A
    assert inductor_current(conv("buck", f=5e5), 12, 3.3, 0.1, 4.7e-6)[2:4] == near(0.17344, 0.45124)
    assert inductor_current(conv("buck"), 12, 3.3, 2, 4.7e-6)[:4] == (2, None, 2, 2)


def buck(i_out=0.5, f=500e3, coil="6.8u", mpn="TPS62933DRLR", **ratings):
    """TPS62933 (3 A, 200 kHz to 2.2 MHz) with a 1.6 A, 2.75 A saturation inductor, as {check: (severity, message)}."""
    d, b = circuit(("VIN", (0, 24), "power"), ("VOUT", (0, 3.4), "power"), ("SW", (-0.7, 24.5), "switching"))
    u = wire(d, b, part(mpn, "ic", ["RT", "EN", "VIN", "GND", "SW", "BST", "SS", "FB"], manufacturer="Texas Instruments"), "U1")
    for pin, net in (("VIN", "VIN"), ("GND", "GND"), ("SW", "SW")):
        d.nets[net].connect(u[pin])
    wire(d, b, L(coil, None, **{"i_max": 1.6, "i_sat": 2.75, **ratings}).with_(symbol=None, pins=[PinDef("1"), PinDef("2")]),
         "L1", "SW", "VOUT")
    d.converter("U1", "buck", vin="VIN", vout="VOUT", v_in=(9, 12, 24), v_out=(3.2, 3.3, 3.4), i_out=(0.02, i_out / 3, i_out),
                f_sw_Hz=f, why="t")
    names = ("circuit.converter_current", "circuit.converter_frequency", "circuit.inductor_current", "circuit.converter_unverified")
    return {f.check.split(".")[1]: (f.severity, f.message) for f in of(d, *names)}


def test_a_converter_within_its_ratings_is_quiet():
    assert buck() == {} and buck(i_out=1.5) == {}


def test_converter_numbers_against_part_and_inductor():
    got = buck(i_out=5.0, f=500)
    assert {k: v[0] for k, v in got.items()} == {"converter_current": "error", "converter_frequency": "error",
                                                 "inductor_current": "error"}
    assert "the part gives 3 A" in got["converter_current"][1] and "200 kHz to 2.2 MHz" in got["converter_frequency"][1]
    assert set(buck(f=500)) == {"converter_frequency", "inductor_current"}      # half an ampere, 500 Hz for 500 kHz
    assert buck(i_out=2.0)["inductor_current"][0] == "error"                       # 2 A of heat in a 1.6 A part
    assert buck(i_out=1.5, i_sat=1.7)["inductor_current"][0] == "warning"          # only the peak saturates it


def test_a_missing_rating_is_unknown_and_not_an_alarm():
    got = buck(mpn="NOBODYS1", i_max=None, i_sat=None)
    assert set(got) == {"converter_unverified"} and got["converter_unverified"][0] == "info"
    for what in ("the output current U1", "the frequencies U1", "the current L1", "the saturation current of L1"):
        assert what in got["converter_unverified"][1]
    assert "switching frequency (f_sw_Hz=)" in buck(f=None)["converter_unverified"][1]
