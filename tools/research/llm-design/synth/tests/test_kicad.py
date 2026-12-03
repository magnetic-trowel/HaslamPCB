# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""End to end against kicad-cli: ERC clean, schematic netlist identical to the IR, DRU parses."""
import json
from pathlib import Path

import pytest

from haslamsynth.build import build
from haslamsynth.checks import Checker
from haslamsynth.lib import C, LED, NMOS, PINMAP_SOT23_FET, R, Conn

from conftest import HAVE_LIBS
from test_core import isolated_design, opto

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "usb-led" / "design.py"


@pytest.mark.kicad
def test_example_builds_clean(tmp_path):
    d, findings, status, kicad = build(EXAMPLE, tmp_path, date="2026-01-01")
    assert kicad["ran"]
    assert kicad["netlist_problems"] == []
    assert kicad["erc_summary"].startswith("0 errors")
    assert status["error"] == 0
    assert (tmp_path / "usb-led.kicad_sch").exists() and not (tmp_path / "intent.yaml").exists()   # retired (G14)


@pytest.mark.kicad
def test_deterministic_output(tmp_path):
    build(EXAMPLE, tmp_path / "a", date="2026-01-01")
    build(EXAMPLE, tmp_path / "b", date="2026-01-01")
    for name in ("usb-led.kicad_sch", "power.kicad_sch", "led.kicad_sch", "netlist.json"):
        assert (tmp_path / "a" / name).read_text() == (tmp_path / "b" / name).read_text(), name


def opto_input_design(led_k_on_mains, coated=True):
    """A mains opto input (L -> opto LED -> LED_K -> 100k -> N) with a SELV transistor and connectors.

    led_k_on_mains: LED_K declared as a MAINS net at (-170, 170) V. Interval arithmetic then puts 340 V between L and
    LED_K, so the MAINS net class gets IPC-2221B B2's 301-500 V spacing (2.5 mm) and the class clearance also covers
    L-N. Otherwise LED_K is modelled as it is: a domain floating on L, within (-3, 170) V of it (a diode drop
    forward; reverse biased by up to the 170 V peak, when the LED is off and the 100k holds LED_K at N).
    coated: conformally coated (IPC-2221B B4) rather than bare (B2)."""
    d, b, u = isolated_design(opto().with_(footprint="Package_DIP:SMDIP-4_W9.53mm"))
    # Conformally coated (IPC-2221B B4): LED_K and L may differ by 340 V, which uncoated (B2) needs 2.5 mm inside
    # MAINS. KiCad 10.0.8's regenerated footprints (version 20260206) leave 2.48 mm between the MKDS 5.08 terminal's
    # 2.6 mm pads and 1.55 mm beside the SMDIP pads: a test sitting at the library's tolerance failed on a library
    # revision. B4 asks 0.8 mm, so every pad here clears its rule by >= 0.7 mm; the checks themselves are unchanged
    # (test_pad_rules_catch_uncoated_mains_pads keeps the uncoated case).
    if coated:
        d.board(width_mm=60, height_mm=40, coating="acrylic conformal coat, IPC-CC-830")
    else:
        d.board(width_mm=60, height_mm=40)
    d.nets["L"].connect(u["A"])
    if led_k_on_mains:
        rl = b.add(R("100k", "2512", v_max=200), p_diss=0.15)      # (120 V - 2 V)^2 / 100k
        n_a = b.net("LED_K", domain="MAINS", v=(-170, 170))
    else:
        # the 100k sees L - N less a diode drop while the LED conducts, ~0 V while it is off: 170 V at most
        rl = b.add(R("100k", "2512", v_max=200), p_diss=0.15, v_across=170)
        d.domain("OPTO_LED", ref="L", kind="mains")
        n_a = b.net("LED_K", domain="OPTO_LED", v=(-3, 170))
    d.nets["N"].connect(rl[1]); n_a.connect(rl[2], u["K"])
    q = b.add(NMOS("2N7002", "Package_TO_SOT_SMD:SOT-23", vds=60, vgs=20, i_d=0.3, pinmap=PINMAP_SOT23_FET))
    d.nets["IO"].connect(u["C"], q["G"]); d.nets["GND"].connect(u["E"], q["S"])
    led = b.add(LED(), v_across=3.0)     # never reverse biased: anode pulled to +5V
    rr = b.add(R("1k"))
    j = b.add(Conn(3, "Connector_PinHeader_2.54mm:PinHeader_1x03_P2.54mm_Vertical", v_max=50, i_max=1))
    v5 = d.net("+5V", domain="SELV", v=(0, 5.25), kind="power")
    k = b.net("K", domain="SELV", v=(0, 5.25))
    a = b.net("A", domain="SELV", v=(0, 5.25))
    v5.connect(j[1], rr[1]); a.connect(rr[2], led["A"]); k.connect(led["K"], q["D"])
    d.nets["GND"].connect(j[2]); d.nets["IO"].connect(j[3])
    jm = b.add(Conn(2, "TerminalBlock_Phoenix:TerminalBlock_Phoenix_MKDS-1,5-2-5.08_1x02_P5.08mm_Horizontal",
                    v_max=250, i_max=10))
    d.nets["L"].connect(jm[1]); d.nets["N"].connect(jm[2])
    d.place.separate("MAINS", "SELV")
    return d


@pytest.mark.kicad
def test_barrier_rules_and_lib_parts(tmp_path):
    _, findings, status, kicad = build(opto_input_design(led_k_on_mains=False), tmp_path, date="2026-01-01")
    assert kicad["netlist_problems"] == [], kicad["netlist_problems"]
    assert kicad["dru"] == "ok", kicad["dru"]
    dru = (tmp_path / "iso.kicad_dru").read_text()
    assert "creepage (min 5mm)" in dru and "hasNetclass('MAINS')" in dru
    # the renumbered MOSFET symbol lands in the project library with numeric pins
    lib = (tmp_path / "haslamsynth.kicad_sym").read_text()
    assert 'Q_NMOS_G1S2D3' in lib
    errs = {f.check for f in findings if f.severity == "error" and not f.waived_by}
    assert not errs, [f.message for f in findings if f.severity == "error"]


def test_pad_rules_catch_uncoated_mains_pads(tmp_path):
    """The case test_barrier_rules_and_lib_parts steps away from: 340 V uncoated inside one domain needs 2.5 mm,
    which the pads of a 2.54 mm-pitch SMDIP cannot give (their 1.78 mm height fills most of the pitch)."""
    from conftest import HAVE_LIBS
    if not HAVE_LIBS:
        pytest.skip("needs KiCad footprint libraries")
    d, b, u = isolated_design(opto())
    d.nets["L"].connect(u["A"])
    b.net("LED_K", domain="MAINS", v=(-170, 170)).connect(u["K"])
    d.nets["IO"].connect(u["C"]); d.nets["GND"].connect(u["E"])
    d.board(width_mm=60, height_mm=40)
    _, findings, _, _ = build(d, tmp_path, use_kicad=False)
    assert any(f.check == "rules.pin_escape" and "U101.1" in f.message for f in findings)


@pytest.mark.kicad
def test_an_interval_blown_class_clearance_is_caught(tmp_path):
    """LED_K on MAINS at +-170 V: 340 V L-LED_K sets the MAINS class to 2.5 mm, which the library parts cannot keep.

    KiCad 10.0.8's MKDS-1,5-2-5.08 has 2.6 mm pads at 5.08 mm pitch (2.48 mm apart, L-N); SMDIP-4's pins 1-2 at
    2.54 mm pitch leave 1.55 mm beside a 0.2 mm track (L-LED_K). Both would fail KiCad's DRC, so both are errors
    (obd-solar FRICTION.md #30: this design was the test above until it was modelled as built)."""
    _, findings, _, _ = build(opto_input_design(led_k_on_mains=True, coated=False), tmp_path, date="2026-01-01")
    errs = {(f.check, f.objects[0]) for f in findings if f.severity == "error" and not f.waived_by}
    assert errs == {("rules.pad_gap", "J102"), ("rules.pin_escape", "U101")}, errs


def two_board_design(with_connector=True):
    from haslamsynth import Design
    from haslamsynth.lib import Conn, Fuse
    d = Design("twob")
    d.net("GND", domain="LV", v=0, kind="ground")
    d.domain("LV", ref="GND")
    d.board("main", width_mm=40, height_mm=30)
    d.board("remote", width_mm=20, height_mm=15)
    hv = d.net("PWR", domain="LV", v=(0, 12), kind="power", i_max=1)
    hdr = lambda: Conn(2, "Connector_PinHeader_2.54mm:PinHeader_1x02_P2.54mm_Vertical", v_max=50, i_max=3)
    a = d.block("a", board="main")
    j1 = a.add(hdr(), ref="J1")
    r1 = a.add(R("10k"))
    b = d.block("b", board="remote")
    j2 = b.add(hdr(), ref="J2")
    r2 = b.add(R("10k"))
    h = d.block("harness", board="off")
    f = h.add(Fuse(2, 32, None, mpn="ATO-2", manufacturer="Littelfuse"))
    mid = d.net("PWR_F", domain="LV", v=(0, 12), kind="power", i_max=1)
    hv.connect(j1[1], r1[1], f[1])
    mid.connect(f[2], j2[1] if with_connector else r2[2], r2[1])
    d.nets["GND"].connect(j1[2], r1[2], j2[2])
    if with_connector:
        d.nets["GND"].connect(r2[2])
    return d


def test_crossing_needs_connector():
    from haslamsynth.checks import Checker
    errs = [f for f in Checker(two_board_design(False)).run() if f.check == "board.crossing_without_connector"]
    assert errs and "remote" in errs[0].message


@pytest.mark.kicad
def test_multi_board_projects(tmp_path):
    d = two_board_design()
    _, findings, status, kicad = build(d, tmp_path, date="2026-01-01")
    errs = [f.message for f in findings if f.severity == "error" and not f.waived_by]
    assert not errs, errs
    assert kicad["boards"] == {"main": [], "remote": []}
    assert (tmp_path / "board-main" / "twob-main.kicad_sch").exists()
    assert not (tmp_path / "board-main" / "intent.yaml").exists()
    bom = (tmp_path / "bom.csv").read_text()
    assert "off,F" in bom.replace('"', "") and "harness" in bom


def test_width_check_ipc2221():
    import importlib.util
    from pathlib import Path
    spec = importlib.util.spec_from_file_location("width_check", Path(__file__).parents[1] / "scripts/width_check.py")
    wc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wc)
    # IPC-2221 chart point: 1 A, 10 C rise, 1 oz outer ~ 0.3 mm (12 mil); 3.5 A at 20 C ~ 1.1 mm
    assert 0.25 < wc.ipc2221_width_mm(1.0, 10, 35) < 0.35
    assert 1.0 < wc.ipc2221_width_mm(3.5, 20, 35) < 1.2
    assert wc.ipc2221_width_mm(3.5, 20, 35, outer=False) > 2 * wc.ipc2221_width_mm(3.5, 20, 35)
    assert wc.ipc2221_width_mm(0.0, 10, 35) == 0.0                   # a zero-current stub needs nothing


OBD_SOLAR = Path(__file__).resolve().parents[2] / "designs" / "obd-solar" / "design.py"


@pytest.mark.skipif(not HAVE_LIBS or not OBD_SOLAR.exists(), reason="needs the KiCad symbol libraries")
def test_obd_solar_correlation_zener_and_standby():
    """The obd-solar friction items on the real design: PV_G correlated with PV_IN (#71), zeners rated by power
    (#20), the REQ-5 standby budget from the netlist (#13; the hand calculation said 11.7 uA)."""
    from haslamsynth.build import load_design
    d = load_design(OBD_SOLAR).finalize()
    ck = Checker(d)
    f = ck.run()
    pv_g, vbat = d.net_by_name("CHG/PV_G"), d.net_by_name("VBAT")
    assert max(map(abs, ck.vdiff(pv_g, vbat))) < 30                       # was 33 V: a 0.6 mm rule
    assert not [x for x in f if x.check == "rating.voltage" and ("D401" in x.message or "D205" in x.message)]
    info = next(x for x in f if x.check == "standby.budget" and x.severity == "info")
    assert "11.8 uA typical" in info.message and "R214/R215 1.15 uA" in info.message
    assert not [x for x in f if x.check == "standby.undeclared"]


def test_width_check_judges_length_piecewise():
    """A long pad-to-pad run is not exempt just because both ends sit in pads; a track half under a pour gets
    credit for that half (obd-solar width gate)."""
    shapely = pytest.importorskip("shapely")
    import importlib.util
    from shapely.geometry import LineString, Point, box
    spec = importlib.util.spec_from_file_location("width_check", Path(__file__).parents[1] / "scripts/width_check.py")
    wc = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(wc)
    seg = LineString([(0, 0), (20, 0)])
    reach = Point(0, 0).buffer(1.0).union(Point(20, 0).buffer(1.0))          # pads at both ends, 1 mm neck reach
    under, near, short = wc.split_narrow(seg, None, reach)
    assert under == 0 and abs(near - 2.0) < 0.01 and abs(short - 18.0) < 0.01
    under, near, short = wc.split_narrow(seg, box(5, -1, 15, 1), reach)     # middle 10 mm under a pour
    assert abs(under - 10.0) < 0.01 and abs(near - 2.0) < 0.01 and abs(short - 8.0) < 0.01
