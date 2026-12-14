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


def test_f_sw_reaches_the_cells_and_a_missing_one_warns():
    """f_sw_Hz is written on every cell haslam reads (the dcdc-50v-buck test, 2026-12-05); without one, a warning."""
    d, u, c = design()
    d.converter("U1", "buck_boost", vin="VIN", vout="VOUT", v_in=(10, 24), v_out=5, i_out=1, f_sw_Hz=388e3,
                why="x", theta_jb_C_W=10)
    doc, problems = d.haslam.document()
    assert not problems
    cells = doc["facts"]["cells"]
    assert cells["cell:buck:U1"]["f_sw_Hz"] == 388e3 and cells["cell:boost:U1"]["f_sw_Hz"] == 388e3
    assert not d.haslam.fsw_priors(d.haslam.parts)
    d2, u2, c2 = design()
    d2.converter("U1", "buck", vin="VIN", vout="VOUT", v_in=(10, 24), v_out=5, i_out=1, why="x")
    assert [w[0] for w in d2.haslam.fsw_priors(d2.haslam.parts)] == ["haslam_intent.fsw_prior"]
    d2.haslam.part("U1", f_sw_Hz=5e5, why="RT")                        # the part fact covers its cells
    assert not d2.haslam.fsw_priors(d2.haslam.parts)


def test_part_facts_keep_one_reason_per_source():
    """d.converter(theta_jb_C_W=) does not overwrite the reason of the design's other U1 facts."""
    d, u, c = design()
    d.haslam.part("U1", v_sw_max_V=85, why="DS s.7.1: 85 V")
    d.converter("U1", "buck", vin="VIN", vout="VOUT", v_in=(10, 24), v_out=5, i_out=1, why="x", source="DS s.7.3",
                theta_jb_C_W=13.6)
    why = d.haslam.document()[0]["facts"]["parts"]["U1"]["why"]
    assert "v_sw_max_V: DS s.7.1: 85 V" in why and "theta_jb_C_W: U1 junction to board: DS s.7.3" in why
    d.haslam.part("U1", v_sw_max_V=80, why="derated")                  # a restated value replaces its reason
    why = d.haslam.document()[0]["facts"]["parts"]["U1"]["why"]
    assert "85 V" not in why and "v_sw_max_V: derated" in why


def test_part_card_reason_kept_beside_a_converter_fact():
    """The card's why (haslam= facts) stays for the facts it sets when d.converter adds theta_jb_C_W."""
    d, u, c = design()
    u.defn.haslam = dict(v_sw_max_V=85.0, why="card: SW abs max 85 V")
    d.converter("U1", "buck", vin="VIN", vout="VOUT", v_in=(10, 24), v_out=5, i_out=1, why="x", source="DS 7.3",
                theta_jb_C_W=13.6)
    why = d.haslam.document()[0]["facts"]["parts"]["U1"]["why"]
    assert why == "v_sw_max_V: card: SW abs max 85 V; theta_jb_C_W: U1 junction to board: DS 7.3"


def test_v_in_transient_sets_the_overshoot_room_not_the_corners():
    """v_in stays the operating range (cell V_V); the overshoot bound leaves room above the transient."""
    d, u, c = design()
    cv = d.converter("U1", "buck", vin="VIN", vout="VOUT", v_in=(7.4, 24, 50), v_out=5, i_out=1, why="x",
                     abs_max_V=85, v_in_transient=60)
    assert d.haslam.cells["cell:buck:U1"]["V_V"] == (7.4, 24, 50)
    terms = {t["id"]: t for t in d.haslam.terms}
    assert terms["T-OS-U1"]["max"] == "24.5 V" and "transient peak 60" in terms["T-OS-U1"]["why"]
    assert len([t for t in d.haslam.terms if t["obs"] == "overshoot.peak"]) == 1
    assert cv.v_switched_max == 50 and cv.v_switched_peak == 60
    with pytest.raises(DesignError):
        d.converter("U1", "buck", vin="VIN", vout="VOUT", v_in=(7.4, 50), v_out=5, i_out=1, why="x",
                    v_in_transient=40)


def _electrical_design():
    d, u, c = design()
    b = d.block("io")
    for ref, net in (("J1", "VIN"), ("J2", "VOUT")):
        j = b.add(PartDef(mpn="CONN", category="connector", footprint="Connector:Conn_01x02",
                          pins=[PinDef(1, "P", "passive"), PinDef(2, "N", "passive")]), ref=ref)
        d.net_by_name(net).connect(j[1]); d.net_by_name("GND").connect(j[2])
    return d


ENVELOPE = dict(source=["J1.1", "J1.2"], load=["J2.1", "J2.2"], limits={"capacitor_A": 1.},
                evidence="Test envelope", assumptions=["Source model"],
                cases=dict(nominal=dict(source_ohm=.02, source_H=1e-8, cap_scale={"C1": .7},
                                        why="fixture impedance, C1 bias curve")))


def test_electrical_package_for_host():
    d = _electrical_design()
    d.converter("U1", "buck", vin="VIN", vout="VOUT", v_in=12, v_out=5, i_out=1, why="test",
                f_sw_Hz=500000, electrical=ENVELOPE, t_i_s=4e-9)
    d.finalize()
    doc, problems = d.haslam.document()
    assert not problems
    assert doc["facts"]["cells"]["cell:buck:U1"]["t_i_s"] == 4e-9
    assert doc["facts"]["cells"]["cell:buck:U1"]["I_out_A"] == [1., 1., 1.]
    assert doc["knobs"]["stage"]["electrical"] == dict(ENVELOPE, frequency_Hz=500000, cell="cell:buck:U1")
    with pytest.raises(DesignError, match="one stage electrical request"):
        d.haslam.stage_electrical(doc["knobs"]["stage"]["electrical"])


@pytest.mark.parametrize("change, field", [
    (dict(priority=["peak_ohm"]), "unknown fields \\['priority'\\]"),
    (dict(cases=dict(n=dict(source_ohm=.02, source_H=1e-8, cap_scale={"C1": -1}))), "cases.n.cap_scale.C1"),
    (dict(cell="cell:buck:U9"), "come from the converter"),
    (dict(limits={"ripple": 1}), "limits: unknown metrics")])
def test_electrical_errors_name_the_field(change, field):
    d = _electrical_design()
    with pytest.raises(DesignError, match=field):
        d.converter("U1", "buck", vin="VIN", vout="VOUT", v_in=12, v_out=5, i_out=1, why="test",
                    f_sw_Hz=500000, electrical=dict(ENVELOPE, **change))


def test_electrical_pins_and_caps_checked_against_parts():
    d = _electrical_design()
    bad = dict(ENVELOPE, source=["J2.1", "J1.2"], load=["J3.1", "J2.2"],
               cases=dict(nominal=dict(source_ohm=.02, source_H=1e-8, cap_scale={"U1": .7, "C9": 1.})))
    d.converter("U1", "buck", vin="VIN", vout="VOUT", v_in=12, v_out=5, i_out=1, why="test",
                f_sw_Hz=500000, electrical=bad)
    d.finalize()
    _, problems = d.haslam.document()
    text = "\n".join(problems)
    assert "source[0] 'J2.1': the positive source pin must be on VIN" in text
    assert "load[0] 'J3.1': no part 'J3'" in text
    assert "cap_scale.U1: U1 is a ic, not a capacitor" in text and "cap_scale.C9: no part" in text


def test_frequency_must_be_one_number():
    d, _, _ = design()
    with pytest.raises(DesignError, match="f_sw_Hz=\\(400000, 500000\\)"):
        d.converter("U1", "buck", vin="VIN", vout="VOUT", v_in=12, v_out=5, i_out=1, why="test",
                    f_sw_Hz=(400000, 500000))


def test_stage_electrical_is_not_in_the_llm_listing():
    from haslamsynth import api
    assert "stage_electrical" in api.INTERNAL["HaslamIntent"]
