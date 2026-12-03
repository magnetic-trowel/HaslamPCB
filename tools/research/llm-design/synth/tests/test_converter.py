# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""d.converter: one declaration writes a converter's facts, terms and relations (obd-solar FRICTION.md #43)."""
import pytest

from haslamsynth import Design, DesignError, PinDef
from haslamsynth.ir import PartDef


def two_pin(name, cat="resistor"):
    return PartDef(mpn=name, value="1", category=cat, footprint="Resistor_SMD:R_0603_1608Metric",
                   pins=[PinDef(1, "A"), PinDef(2, "B")])


def design():
    d = Design("cv")
    d.domain("D", ref="GND")
    gnd = d.net("GND", domain="D", v=0, kind="ground")
    vin, vout = d.net("VIN", domain="D", v=(10, 24)), d.net("VOUT", domain="D", v=(5, 12))
    b = d.block("x")
    u = b.add(PartDef(mpn="CTL", category="ic", footprint="Package_SO:SOIC-8_3.9x4.9mm_P1.27mm",
                      pins=[PinDef(1, "VIN", "power_in"), PinDef(2, "GND", "power_in"), PinDef(3, "OUT", "power_out")]),
              ref="U1")
    c = b.add(two_pin("C", "capacitor"), ref="C1")
    vin.connect(u["VIN"]); gnd.connect(u["GND"]); vout.connect(u["OUT"]); vin.connect(c[1]); gnd.connect(c[2])
    return d, u, c


def test_buck_boost_writes_everything_once():
    d, u, c = design()
    cv = d.converter("U1", "buck_boost", vin="VIN", vout="VOUT", v_in=(10, 12.6, 24), v_out=(5, 12, 12.1),
                     i_out=(0.05, 1, 2), eta=(0.85, 0.94), f_sw_Hz=1e6, fb="VOUT", v_ref=1.0, abs_max_V=45,
                     tj_max_C=125, hot_loops=[[u["VIN"], c[1], c[2], u["GND"]]], near=[(c, "tight", "input cap")],
                     why="test converter", source="DS p.1")
    k = d.haslam
    assert k.nets["VOUT"]["V_V"] == 12 and k.nets["VOUT"]["range_V"] == (5, 12.1) and k.nets["VOUT"]["source"] == "U1"
    assert set(k.cells) == {"cell:buck:U1", "cell:boost:U1"}
    assert k.cells["cell:buck:U1"]["V_V"] == (10, 12.6, 24) and k.cells["cell:boost:U1"]["V_V"] == (5, 12, 12.1)
    terms = {t["id"]: t for t in k.terms}
    assert terms["T-FB-U1"]["max"] == "10 mV"                         # 1 % of the 1.0 V reference
    assert terms["T-OS-U1"]["max"] == "20.5 V"                        # 45 - 24 (switched max) - 0.5
    assert terms["T-TJ-U1"]["max"] == "125 C"
    assert k.parts["U1"]["f_sw_Hz"] == 1e6                            # the cells' frequency (solar-ups F16)
    kinds = [r["kind"] for r in d.place.relations] if hasattr(d.place, "relations") else None
    assert cv.p_out == (0.25, 12.0, 24.2) and cv.v_switched_max == 24
    assert d.converters == [cv]
    if kinds is not None:
        assert "hot_loop" in kinds and "near" in kinds


def test_refuses_bad_input():
    d, u, c = design()
    with pytest.raises(DesignError):
        d.converter("U1", "flyback", vin="VIN", vout="VOUT", v_in=12, v_out=5, i_out=1, why="x")
    with pytest.raises(DesignError):
        d.converter("U1", "buck", vin="VIN", vout="VOUT", v_in=(24, 12), v_out=5, i_out=1, why="x")
    with pytest.raises(DesignError):                                   # no overshoot room
        d.converter("U1", "buck", vin="VIN", vout="VOUT", v_in=(10, 24), v_out=5, i_out=1, abs_max_V=24, why="x")


def test_theta_jb_reaches_facts_and_missing_one_warns():
    """theta_jb_C_W on d.converter becomes a part fact; a converter without it warns (FRICTION #89)."""
    d, u, c = design()
    d.converter("U1", "buck", vin="VIN", vout="VOUT", v_in=(10, 24), v_out=5, i_out=1, why="x",
                theta_jb_C_W=(10, 10, 15))
    assert d.haslam.parts["U1"]["theta_jb_C_W"] == (10, 10, 15)
    assert not [w for w in d.haslam.thermal_priors(d.haslam.parts)]
    d2, u2, c2 = design()
    d2.converter("U1", "buck", vin="VIN", vout="VOUT", v_in=(10, 24), v_out=5, i_out=1, why="x")
    assert [w[0] for w in d2.haslam.thermal_priors(d2.haslam.parts)] == ["haslam_intent.thermal_prior"]
