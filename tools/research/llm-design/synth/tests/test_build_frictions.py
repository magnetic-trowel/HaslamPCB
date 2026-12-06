# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Build checks from the dcdc-50v-buck and doorman-bus-gw brief-to-board runs (2026-12-05): a switching board
without a ground pour (dcdc-50v-buck test), the pair behind a widened clearance (doorman-bus-gw test), density by body for a courtyard
holding an antenna clearance (doorman-bus-gw test), every assembled part without an LCSC number (dcdc-50v-buck test), lib.PNP (doorman-bus-gw test).
"""
import textwrap

import pytest

from haslamsynth import Design, PartDef, PinDef, boardgeom
from haslamsynth.build import build

from conftest import HAVE_LIBS


def _buck(zones=(), layers=2):
    d = Design("pour")
    d.net("GND", v=0, kind="ground")
    d.domain("LV", ref="GND")
    d.net("VIN", domain="LV", v=(0, 24), kind="power")
    d.net("VOUT", domain="LV", v=(0, 5.5), kind="power")
    u = d.block("b").add(PartDef(mpn="BUCK", category="ic", footprint="Package_TO_SOT_SMD:SOT-23-5",
                                 pins=[PinDef("1", "VIN"), PinDef("2", "GND"), PinDef("3", "SW")]), ref="U1")
    d.nets["VIN"].connect(u["VIN"]); d.nets["GND"].connect(u["GND"]); d.nets["VOUT"].connect(u["SW"])
    d.board(width_mm=30, height_mm=20, layers=layers, zones=list(zones))
    return d


def _pour_findings(d, geometry=None):
    out = []
    boardgeom.check_ground_pour(d, geometry if geometry is not None else boardgeom.board_json(d)[0],
                                lambda c, s, m, o=(): out.append((c, s, m)))
    return out


def test_switching_board_without_a_ground_pour_is_an_error():
    """dcdc-50v-buck test: a converter cell on a 2-layer board with no GND zone got to physics (Tj 200 C, FB pickup 1.3 V)."""
    d = _buck()
    d.converter("U1", "buck", vin="VIN", vout="VOUT", v_in=(8, 24), v_out=5, i_out=1, why="x")
    d.finalize()
    out = _pour_findings(d)
    assert [(c, s) for c, s, m in out] == [("layout.no_ground_pour", "error")]
    assert "U1" in out[0][2] and 'zones=[{"net": "GND", "layer": "B.Cu"' in out[0][2]
    # a pour on GND, in d.board or in a hand board.json (doorman-bus-gw), clears it
    d2 = _buck(zones=[{"net": "GND", "layer": "B.Cu", "name": "GND_B"}])
    d2.converter("U1", "buck", vin="VIN", vout="VOUT", v_in=(8, 24), v_out=5, i_out=1, why="x")
    assert not _pour_findings(d2.finalize())
    assert not _pour_findings(d, {"zones": [{"net": "GND", "layer": "F.Cu"}]})
    # a pour on another net does not count
    assert _pour_findings(d, {"zones": [{"net": "VIN", "layer": "F.Cu"}]})


def test_no_pour_needed_without_a_switching_converter():
    """A relay coil (kind switching, 93 mA: rpi-mains-relay) or no converter at all: no finding."""
    d = _buck()
    assert not _pour_findings(d.finalize())
    d2 = _buck()
    d2.block("c").net("COIL", v=(0, 6), kind="switching", i_max=0.093).connect(
        d2.block("c2").add(PartDef(mpn="K", category="relay", footprint="Package_TO_SOT_SMD:SOT-23",
                                   pins=[PinDef("1", "A"), PinDef("2", "B")]), ref="K1")["A"])
    assert not _pour_findings(d2.finalize())


def test_no_ground_pour_is_waivable(tmp_path):
    d = _buck()
    d.converter("U1", "buck", vin="VIN", vout="VOUT", v_in=(8, 24), v_out=5, i_out=1, why="x")
    d.waive("layout.no_ground_pour", "U1", "test fixture: a bench prototype on a copper-clad carrier")
    _, findings, status, _ = build(d, tmp_path, use_kicad=False)
    f = [f for f in findings if f.check == "layout.no_ground_pour"]
    assert len(f) == 1 and f[0].waived_by


@pytest.mark.skipif(not HAVE_LIBS, reason="needs KiCad footprint libraries")
def test_pin_escape_names_the_pair_that_set_the_class_clearance(tmp_path):
    """doorman-bus-gw test: a 30.7 V switch node put the whole class at 0.6 mm (IPC-2221B's step at 30 V), and 102 errors on
    0.5 mm-pitch pins named no net pair. The finding names the pair and their ranges, and says working voltage."""
    d = Design("step")
    d.net("GND", v=0, kind="ground")
    d.domain("LV", ref="GND")
    d.net("SW", domain="LV", v=(-0.7, 30.7), kind="switching")
    d.net("EN", domain="LV", v=(0, 5), kind="signal")
    d.net("FB", domain="LV", v=(0, 1), kind="analog")
    u = d.block("b").add(PartDef(mpn="MSOP", category="ic", footprint="Package_SO:MSOP-10_3x3mm_P0.5mm",
                                 pins=[PinDef(str(i), f"P{i}") for i in range(1, 11)]), ref="U1")
    d.nets["SW"].connect(u["P1"]); d.nets["GND"].connect(u["P2"]); d.nets["EN"].connect(u["P3"])
    d.nets["FB"].connect(u["P4"])
    d.board(width_mm=20, height_mm=20)
    _, findings, _, _ = build(d, tmp_path, use_kicad=False)
    esc = [f for f in findings if f.check in ("rules.pin_escape", "rules.pad_gap")]
    assert esc
    m = next(f.message for f in esc if "EN" in f.message)
    assert "worst pair GND (0 V) to SW (-0.7..30.7 V), 30.7 V apart (IPC-2221B)" in m, m
    assert "working voltage" in m and "transient" in m


@pytest.mark.skipif(not HAVE_LIBS, reason="needs KiCad footprint libraries")
def test_density_counts_a_module_body_not_its_antenna_clearance():
    """doorman-bus-gw test: RF_Module:ESP32-S3-WROOM-1's courtyard is 48 x 41 mm (Espressif's antenna clearance) around an
    18 x 25.5 mm module. Density counts the body; mounting holes and solder jumpers keep their courtyards."""
    from haslamsynth import layout as LY
    from haslamsynth.kicadlib import FootprintLibs, footprint_dir
    fl = FootprintLibs(footprint_dir())
    a, (how, ca) = LY.placed_area(str(fl.path("RF_Module:ESP32-S3-WROOM-1")))
    assert how == "body" and ca > 1900 and 450 < a < 520
    for fp in ("MountingHole:MountingHole_3.2mm_M3", "Jumper:SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm",
               "Resistor_SMD:R_0402_1005Metric", "Package_SO:SOIC-8_3.9x4.9mm_P1.27mm"):
        assert LY.placed_area(str(fl.path(fp)))[1][0] == "courtyard", fp
    d = Design("rf")
    d.net("GND", v=0, kind="ground")
    d.domain("LV", ref="GND")
    m = d.block("b").add(PartDef(mpn="ESP32-S3-WROOM-1", category="module", footprint="RF_Module:ESP32-S3-WROOM-1",
                                 pins=[PinDef("1", "GND")]), ref="U2")
    d.nets["GND"].connect(m["GND"])
    d.board(width_mm=56, height_mm=58)
    d.finalize()
    out = []
    from haslamsynth.emit.project import NetClasses
    LY.check(d, fl, NetClasses(d).build(), {}, set(), lambda c, s, msg, o=(): out.append((c, s, msg, o)))
    dens = [x for x in out if x[0] == "layout.density"]
    assert dens[0][1] == "info" and "U2 1978 -> " in dens[0][2] and dens[0][3] == ["U2"]
    assert dens[0][2].startswith(f"courtyards {a:.0f} mm2 on 3248 mm2")    # size_search.py parses this


def test_every_assembled_part_without_lcsc_warns(tmp_path):
    """dcdc-50v-buck test: a generic LED card (no LCSC) passed build and jlc and was found only in the fab BOM."""
    (tmp_path / "design.py").write_text(textwrap.dedent('''
        from haslamsynth import Design
        from haslamsynth.lib import LED, MountingHole, IC, PinDef


        def build():
            d = Design("lcsc")
            d.net("GND", v=0, kind="ground")
            d.domain("LV", ref="GND")
            d.net("A", domain="LV", v=(0, 3.3))
            b = d.block("b")
            led = b.add(LED(), ref="LED1", v_across=2.2)
            ic = b.add(IC("XYZ1", [PinDef("1", "A"), PinDef("2", "GND")], "Package_TO_SOT_SMD:SOT-23",
                          fields={"LCSC": "C123"}), ref="U1")
            dnp = b.add(IC("DNP1", [PinDef("1", "A"), PinDef("2", "GND")], "Package_TO_SOT_SMD:SOT-23",
                           dnp=True), ref="U2")
            b.add(MountingHole(), ref="H1")
            d.nets["A"].connect(led["A"], ic["A"], dnp["A"]); d.nets["GND"].connect(led["K"], ic["GND"], dnp["GND"])
            return d
    '''))
    _, findings, _, _ = build(tmp_path / "design.py", tmp_path / "out", use_kicad=False)
    no = [f for f in findings if f.check == "bom.no_lcsc"]
    assert len(no) == 1 and no[0].severity == "warning" and no[0].objects == ["LED1"], [f.message for f in no]
    assert "JLC assembly leaves it unplaced" in no[0].message


def test_lib_pnp():
    """doorman-bus-gw test: lib.PNP beside lib.NPN."""
    from haslamsynth.lib import PINMAP_SOT23_BJT, PNP
    q = PNP("MMBT3906", "Package_TO_SOT_SMD:SOT-23", vce=40, i_c=0.2, pinmap=PINMAP_SOT23_BJT)
    assert q.symbol == "Device:Q_PNP" and q.category == "bjt" and q.description == "PNP 40V 0.2A"
    assert q.ratings.limits[0].v_max == 40 and q.ratings.pin_i_max == {"C": 0.2}
