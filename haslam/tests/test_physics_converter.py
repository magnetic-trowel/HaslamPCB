# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.physics.converter against hand calculations (TI SLVA477, SLVA372, SLVA721, SLVA535, SLYT309), and the
sites that call it: a boost cell's ledger and hot-loop loss, and the DC input current of a boost."""
from types import SimpleNamespace

import pytest

from haslam.excite import dc as DC
from haslam.excite import params as PA
from haslam.excite.beliefs import Ledger, corners
from haslam.physics import converter as CV


def test_buck_by_hand():
    # 12 V -> 3.3 V, 2 A, eta 0.9, 4.7 uH at 500 kHz
    o = CV.operating("buck", 12.0, 3.3, 2.0, 0.9, L=4.7e-6, f_sw=500e3)
    assert o.D == pytest.approx(0.275)
    assert o.I_sw == o.I_L == 2.0 and o.loop == "input"
    assert o.I_in == pytest.approx(2.0 * 3.3 / (12.0 * 0.9))          # 0.6111 A
    assert o.dI == pytest.approx((12.0 - 3.3) * 0.275 / (4.7e-6 * 500e3))   # 1.018 A
    assert o.I_pk == pytest.approx(2.0 + 1.01809 / 2, rel=1e-4)


def test_boost_by_hand():
    # 3.7 V -> 5 V, 1 A out, eta 0.9, 4.7 uH at 1.2 MHz: the switch carries the input current
    o = CV.operating("boost", 3.7, 5.0, 1.0, 0.9, L=4.7e-6, f_sw=1.2e6)
    assert o.D == pytest.approx(1 - 3.7 * 0.9 / 5.0)                    # 0.334
    assert o.I_sw == o.I_L == o.I_in == pytest.approx(5.0 / (3.7 * 0.9))   # 1.5015 A, not 1 A
    assert o.I_L == pytest.approx(1.0 / (1 - o.D))
    assert o.loop == "output"
    assert o.dI == pytest.approx(3.7 * 0.334 / (4.7e-6 * 1.2e6))       # 0.2191 A
    assert o.I_pk == pytest.approx(1.5015 + 0.2191 / 2, rel=1e-3)


def test_inverting_buck_boost_by_hand():
    # 5 V -> -5 V, 0.5 A, eta 0.9: D = 5 / (4.5 + 5), I_L = I_out / (1 - D) = I_in + I_out
    o = CV.operating("inverting_buck_boost", 5.0, -5.0, 0.5, 0.9)
    assert o.D == pytest.approx(5.0 / 9.5)
    assert o.I_L == pytest.approx(0.5 / (1 - 5.0 / 9.5))               # 1.0556 A
    assert o.I_L == pytest.approx(o.I_in + o.I_out)
    assert o.V_bus == 10.0 and o.loop == "series"


def test_4switch_buck_boost_by_region():
    # the sstv badge's TPS63001: 3.7 V -> 3.3 V is its buck region; the output leg is static
    bk = CV.operating("buck_boost_4switch", 3.7, 3.3, 0.8, 0.9, leg="buck")
    bo = CV.operating("buck_boost_4switch", 3.7, 3.3, 0.8, 0.9, leg="boost")
    assert bk.mode == bo.mode == "buck"
    assert bk.I_sw == 0.8 and bk.D == pytest.approx(3.3 / 3.7)
    assert bo.I_sw == 0.0 and bo.loop == "none"
    # 2.5 V -> 3.3 V: boost region, the input leg is static, the output leg carries the input current
    bk = CV.operating("buck_boost_4switch", 2.5, 3.3, 0.8, 0.9, leg="buck")
    bo = CV.operating("buck_boost_4switch", 2.5, 3.3, 0.8, 0.9, leg="boost")
    assert bk.I_sw == 0.0 and bo.I_sw == pytest.approx(0.8 * 3.3 / (2.5 * 0.9))
    # between, both legs switch at the inductor current
    a = CV.operating("buck_boost_4switch", 3.3, 3.3, 0.8, 0.9, leg="buck")
    b = CV.operating("buck_boost_4switch", 3.3, 3.3, 0.8, 0.9, leg="boost")
    assert a.mode == "buck_boost" and a.I_sw == b.I_sw == pytest.approx(0.8 / 0.9)


def test_sepic_switch_carries_both_inductors():
    o = CV.operating("sepic", 3.3, 5.0, 0.5, 0.9)
    assert o.D == pytest.approx(5.0 / (3.3 * 0.9 + 5.0))
    assert o.I_sw == pytest.approx(0.5 * 5.0 / (3.3 * 0.9) + 0.5)
    # it turns off both peaks (TI SLYT309): with a known L the second inductor's ripple counts too
    p = CV.operating("sepic", 3.3, 5.0, 0.5, 0.9, L=10e-6, f_sw=1e6)
    ripple = 3.3 * p.D / (10e-6 * 1e6)
    assert p.I_pk == pytest.approx((0.5 * 5.0 / (3.3 * 0.9) + ripple / 2) + (0.5 + ripple / 2), rel=0.02)


def test_intent_override_and_legacy_current():
    assert CV.from_intent({"I_switch_A": 2.0, "I_out_A": 1.0, "V_in_V": 3.7, "V_out_V": 5}, "boost").I == (2.0, 2.0, 2.0)
    assert CV.from_intent({"I_A": [0.3, 1.0]}, "boost").source == "intent"
    cc = CV.from_intent({"I_out_A": 1.0}, "boost")                       # no voltages: kept, and said so
    assert cc.I == (1.0, 1.0, 1.0) and "not converted" in cc.basis


def _boost_cell(intent):
    # a resolved brief's cell carries its operating values (haslam.circuit.resolve); the evaluator reads V off its rails
    brief = {"structures": [{"id": "cell:boost:U1", "class": "boost", "vin": "VBAT", "rail": "+5V", "vout": "+5V",
                             "excite": {"I": 1.0, "f_sw_Hz": 1e6, "t_sw_ns": 2.0}}],
             "nets": {"VBAT": {"volts": 3.7}, "+5V": {"volts": 5.0}}}
    s = SimpleNamespace(meta={"cell": "cell:boost:U1", "cls": "boost", "bus": "+5V"}, name="cell:boost:U1")
    L = Ledger()
    return PA.cell(L, s, brief, None, intent, ""), s


def test_a_boost_cells_hot_loop_loss_against_a_hand_estimate():
    """The adafruit powerboost 500c's boost (3.7 V -> 5 V, 1 A): the ledger's commutated current is the input
    current, and the hot loop's 1/2 L I^2 f_sw (haslam.excite.evaluate's loss.loop) at a 2 nH loop and 500 kHz is
    the hand estimate at I_in, 2.3 x what the output current gives."""
    intent = {"cells": {"cell:boost:U1": {"I_out_A": 1.0, "V_in_V": 3.7, "V_out_V": 5.0, "eta": 0.9, "f_sw_Hz": 500e3}}}
    P, s = _boost_cell(intent)
    I_in = 1.0 * 5.0 / (3.7 * 0.9)
    assert P["I"].typ == pytest.approx(I_in) and P["I"].source == "physics"
    assert P["D"].typ == pytest.approx(1 - 3.7 * 0.9 / 5.0)
    val = {k[1]: v for k, v in corners(P.values(), n=4)[0].items()}       # the typical point, as evaluate reads it
    L_loop = 2e-9
    loss = 0.5 * L_loop * val["I_A"] ** 2 * val["f_sw_Hz"]
    assert loss == pytest.approx(0.5 * 2e-9 * I_in ** 2 * 500e3)         # 1.13 mW
    assert loss / (0.5 * 2e-9 * 1.0 ** 2 * 500e3) == pytest.approx((5.0 / 3.33) ** 2)
    assert s.meta["eta"] == 0.9


def test_a_boost_without_intent_takes_eta_into_its_duty():
    P, _ = _boost_cell({})
    assert P["D"].typ == pytest.approx(1 - 3.7 * CV.ETA[1] / 5.0)


def test_dc_input_current_of_a_boost_and_a_buck():
    """A boost draws more input current than it delivers, I_out V_out / (V_in eta); a buck draws D I_out / eta."""
    pl = DC.Plan()
    pl.grounds = {"GND"}
    pl.pads = {"J1": [("1", "VBAT", "", ""), ("2", "GND", "", "")],
               "U3": [("1", "SW", "", "SW"), ("2", "GND", "", "GND"), ("3", "VBAT", "power_in", "VIN")],
               "J2": [("1", "5V", "", ""), ("2", "GND", "", "")]}
    pl.volts = {"VBAT": 3.7, "5V": 5.0}
    D = CV.duty("boost", 3.7, 5.0, 0.9)
    cell = dict(id="c", cls="boost", top="boost", eta=0.9, src="cell:c", vin="VBAT", vout="5V", sw="SW", ctrl="U3",
                rect="D1", parts=set())
    pl.feeds = {"VBAT": dict(kind="external", ref="J1", out=["J1.1"], gnd=["J1.2"]),
                "5V": dict(kind="cell", cell=cell, ref="U3")}
    pl.loads = [dict(ref="J2", rail="5V", sup=["J2.1"], gnd=["J2.2"], key=("dc:J2", "I_A"))]
    inj = DC.injections(pl, {("dc:J2", "I_A"): 1.0, "cell:c": {"I_A": 1.5, "D": D}})
    assert inj["J1.1"] == pytest.approx(5.0 / (3.7 * 0.9))               # 1.50 A in for 1 A out
    assert sum(inj.values()) == pytest.approx(0.0, abs=1e-12)
    # the same rail from a buck: 12 V -> 5 V at 1 A draws 5 / (12 x 0.9) A
    pl.volts = {"VBAT": 12.0, "5V": 5.0}
    pl.pads["U3"].append(("4", "5V", "", "VOUT"))
    cell.update(cls="buck", top="buck")
    inj = DC.injections(pl, {("dc:J2", "I_A"): 1.0, "cell:c": {"I_A": 1.0, "D": 5.0 / 12.0}})
    assert inj["J1.1"] == pytest.approx(5.0 / (12.0 * 0.9))
    assert sum(inj.values()) == pytest.approx(0.0, abs=1e-12)


def test_turnoff_current_is_the_inductor_peak():
    assert CV.turnoff_current(1.5015, 0.2191) == pytest.approx(1.5015 + 0.2191 / 2)
    assert CV.turnoff_current(0.1, 0.2) == pytest.approx(0.2)        # the DCM boundary: valley zero, peak 2 I_L
    assert CV.turnoff_current(0.1, 0.5) == pytest.approx(0.5)        # DCM: a triangle from zero peaks at its ripple
    assert CV.turnoff_current(1.0, None) == 1.0                       # inductor unknown: the average


def test_overshoot_edge_term_at_the_turnoff_current():
    from haslam.excite import harm as HA
    v, vf, ve = HA.peak(0.01, 1e-9, 1.0, 0.5, 2e-9, I_off=1.2)
    assert ve == pytest.approx(1e-9 * 1.2 / 2e-9) and vf == pytest.approx(0.01 * 2 / 3.141592653589793 * 1.0)


def _op_tuple(o):
    return (o.mode, o.D, o.I_in, o.I_L, o.I_sw, o.V_bus, o.loop, o.dI)


@pytest.mark.parametrize("top,Vi,Vo,leg", [
    ("buck", 12.0, 5.0, None),                     # a -12 V -> -5 V buck is the mirror image of 12 -> 5
    ("boost", 5.0, 12.0, None),                    # a -5 V -> -12 V boost of 5 -> 12
    ("inverting_buck_boost", 12.0, -5.0, None),    # -12 V -> +5 V inverts as 12 V -> -5 V does
    ("sepic", 5.0, 12.0, None),
    ("buck_boost_4switch", 12.0, 5.0, "buck"),
    ("buck_boost_4switch", 5.0, 12.0, "boost"),
])
def test_a_converter_on_negative_rails_runs_as_its_magnitudes(top, Vi, Vo, leg):
    pos = CV.operating(top, Vi, Vo, 2.0, 0.9, L=10e-6, f_sw=1e6, leg=leg)
    neg = CV.operating(top, -Vi, -Vo, 2.0, 0.9, L=10e-6, f_sw=1e6, leg=leg)
    assert pos.D > CV.D_MIN and pos.I_in > 0 and pos.V_bus > 0
    p, n = _op_tuple(pos), _op_tuple(neg)
    assert (n[0], n[6]) == (p[0], p[6]) and [n[i] for i in (1, 2, 3, 4, 5, 7)] == pytest.approx([p[i] for i in (1, 2, 3, 4, 5, 7)])


@pytest.mark.parametrize("vo,vi,top", [
    (-5.0, 12.0, "inverting_buck_boost"),
    (5.0, -12.0, "inverting_buck_boost"),
    (-5.0, -12.0, "buck"),                         # a negative buck: rails of one sign
    (5.0, 12.0, "buck"),
    (-5.0, None, "inverting_buck_boost"),          # input unknown: a negative output taken as inverting
])
def test_a_buck_cell_inverts_only_between_rails_of_opposite_signs(vo, vi, top):
    assert CV.topology_of("buck", {}, vo, vi)[0] == top
    st = {"class": "buck", "rail": "IN", "vout": "OUT"}
    nets = {"IN": {"volts": vi}, "OUT": {"volts": vo}}
    assert DC.cell_topology(st, nets) == top


def test_the_router_classifies_a_cell_by_its_rails_signs():
    from haslam.route.critical_modules import _intent_converter

    def conv(Vi, Vo):
        nets = {"IN": {"volts": Vi}, "OUT": {"volts": Vo}}
        ctx = SimpleNamespace(opts={"intent": {"cells": {"c1": {"I_out_A": 0.5, "eta": 0.9}}}}, nets=nets,
                              volts=lambda n: abs(nets[n]["volts"]) if n in nets else None, brief={})
        return _intent_converter(ctx, SimpleNamespace(id="c1", spec={"class": "buck", "rail": "IN", "vout": "OUT"}))
    inv = conv(5.0, -5.0)
    assert inv.op.topology == "inverting_buck_boost" and inv.I[0] == pytest.approx(0.5 / (1 - 5.0 / 9.5))
    assert conv(-12.0, -5.0).op.topology == "buck" and conv(-12.0, -5.0).I[0] == pytest.approx(0.5)


def _duty_without_intent(cls, Vbus, Vother):
    """The no-intent duty of a cell: its bus Vbus (a buck's input, a boost's output) and its other rail."""
    other = "vout" if cls == "buck" else "vin"
    brief = {"structures": [{"id": "c1", "class": cls, "rail": "BUS", other: "OTHER", "excite": {"I": 1.0, "f_sw_Hz": 1e6, "t_sw_ns": 2.0}}],
             "nets": {n: {"volts": v, "volts_belief": {"interval": sorted((0.95 * v, 1.05 * v))}}
                      for n, v in (("BUS", Vbus), ("OTHER", Vother))}}
    s = SimpleNamespace(meta={"cell": "c1", "cls": cls, "bus": "BUS"}, name="c1")
    D = PA.cell(Ledger(), s, brief, None, None, "")["D"]
    return (D.typ, D.lo, D.hi), D.basis


@pytest.mark.parametrize("cls,Vbus,Vother", [("buck", 12.0, 5.0), ("boost", 12.0, 5.0)])
def test_a_cells_duty_on_negative_rails_is_its_magnitudes(cls, Vbus, Vother):
    pos, neg = _duty_without_intent(cls, Vbus, Vother), _duty_without_intent(cls, -Vbus, -Vother)
    assert neg[0] == pytest.approx(pos[0]) and neg[1] == pos[1] and "clipped" not in neg[1]


def test_an_inverting_cells_duty_without_intent():
    (typ, lo, hi), basis = _duty_without_intent("buck", 12.0, -5.0)
    assert typ == pytest.approx(5.0 / (12.0 * CV.ETA[1] + 5.0)) and 0 < lo < typ < hi < 1 and "inverting" in basis


def test_a_converters_current_interval_spans_its_stated_voltages():
    """from_intent took I_out and eta's ends at the typical V_in and V_out only. A boost stated 2.7-4.2 V in, 5 V out,
    0.5 A out at eta 0.9: I_in = I_out V_out / (V_in eta), by hand 1.029 A at 2.7 V and 0.661 A at 4.2 V (typical 0.751 A
    at 3.7 V); a buck's duty V_out / V_in spans 3.3/12 .. 3.3/9 over 9-12 V in."""
    cc = CV.from_intent({"I_out_A": 0.5, "V_in_V": [2.7, 3.7, 4.2], "V_out_V": 5.0, "eta": 0.9}, "boost")
    assert cc.I == pytest.approx((0.5 * 5 / (3.7 * 0.9), 0.5 * 5 / (4.2 * 0.9), 0.5 * 5 / (2.7 * 0.9)))
    assert cc.D == pytest.approx((1 - 3.7 * 0.9 / 5, 1 - 4.2 * 0.9 / 5, 1 - 2.7 * 0.9 / 5))
    bk = CV.from_intent({"I_out_A": [0.2, 1.0], "V_in_V": [9.0, 12.0], "V_out_V": 3.3}, "buck")
    assert bk.D[1:] == pytest.approx((3.3 / 12.0, 3.3 / 9.0)) and bk.I[1:] == pytest.approx((0.2, 1.0))
    # an inverting buck-boost: I_L = I_out / (1 - D), D = |V_out| / (V_in eta + |V_out|), largest at the lowest V_in
    ib = CV.from_intent({"I_out_A": 0.1, "V_in_V": [10.0, 14.0], "V_out_V": -12.0, "eta": 0.85}, "inverting_buck_boost")
    D_hi = 12 / (10 * 0.85 + 12)
    assert ib.I[2] == pytest.approx(0.1 / (1 - D_hi)) and ib.D[2] == pytest.approx(D_hi)


def test_a_class_range_switch_node_capacitance_is_a_prior_the_ledger_asks_for():
    """C_sw from the class ranges (C_oss 30-1000 pF with no R_on, a small Schottky's C_j) was labelled 'physics', so
    the ledger never asked for it, though its C V^2 f is often the controller's largest loss."""
    P, _ = _boost_cell({})
    assert P["C_sw"].source == "prior"


def test_a_heat_sinks_resistance_with_a_prior_theta_jc_is_a_prior():
    """R_sink = theta_JC + theta_CS + theta_SA was 'intent' whenever theta_SA was stated, though theta_JC (5 K/W) and
    theta_CS (0.5 K/W) were class priors: 7.5 K/W of which the facts gave 2."""
    from haslam.excite import heat as H
    dcp = SimpleNamespace(loads=[], self_loads=[], feeds={})
    bd = SimpleNamespace(part_kind={}, net_of={})
    ps = {(p.subject, p.name): p for p in H.params(bd, dcp, {}, {"requirements": {"thermal": {"heatsinks": [
        {"part": "U1", "theta_sa_C_W": 2.0}]}}})}
    p = ps[("heat:U1", "R_sink")]
    assert (p.typ, p.source) == (pytest.approx(7.5), "prior")
    ps = {(p.subject, p.name): p for p in H.params(bd, dcp, {}, {"requirements": {"thermal": {"heatsinks": [
        {"part": "U1", "theta_sa_C_W": 2.0, "theta_cs_C_W": 0.3, "theta_jc_C_W": 1.0}]}}})}
    assert ps[("heat:U1", "R_sink")].source == "intent" and ps[("heat:U1", "R_sink")].typ == pytest.approx(3.3)


def test_a_parts_pin_count_for_the_heat_prior_is_its_distinct_pad_numbers():
    from haslam.physics import priors as PR
    from haslam.physics.build import n_pins
    qfn = SimpleNamespace(pad_num=[str(i) for i in range(1, 41)] + ["41"] * 9)
    assert n_pins(qfn) == 41
    assert PR.source_power_prior("mcu", n_pins=n_pins(qfn))[0] == PR.source_power_prior("mcu", n_pins=41)[0]
    assert n_pins(SimpleNamespace(pad_num=["", ""])) == 2


def test_the_provisional_brief_counts_pins_not_pads():
    """A QFN-28 whose exposed pad is drawn as 9 pads (37 pads, 29 pins) was a > 32-pin MCU heat source."""
    from haslam.physics.provisional_brief import provisional_brief
    pads = [dict(number=str(i), net=f"N{i}") for i in range(1, 29)] + [dict(number="29", net="GND")] * 9
    board = SimpleNamespace(footprints=[dict(uuid="u1", ref="U1", value="X", lib_id="Package_DFN_QFN:QFN-28", pads=pads)])
    br = provisional_brief(board)
    assert not [s for s in br["structures"] if s.get("kind") == "heat_source"]


def test_a_light_load_buck_peaks_at_the_dcm_triangle_not_at_twice_its_average():
    """12 V -> 3.3 V at 50 mA, 4.7 uH, 500 kHz: the CCM ripple (1.018 A) is 20x the load, so the inductor runs
    dry. Charge balance of the triangle: I_out = I_pk^2 L f V_in / (2 (V_in - V_out) V_out), I_pk = 0.319 A. The
    2 I_L cap read 0.10 A, and 1/2 L I_pk^2 f a tenth of the loss."""
    o = CV.operating("buck", 12.0, 3.3, 0.05, L=4.7e-6, f_sw=500e3)
    pk = (2 * 0.05 * (12.0 - 3.3) * 3.3 / (12.0 * 4.7e-6 * 500e3)) ** 0.5
    assert pk == pytest.approx(0.319, abs=1e-3)
    assert o.I_pk == pytest.approx(pk) and o.I_valley == 0.0 and o.dI == pytest.approx(pk)
    assert any("DCM" in b for b in o.basis)
    # the triangle's average is the load: on time I_pk L / (V_in - V_out), off time I_pk L / V_out
    t = pk * 4.7e-6 * (1 / (12.0 - 3.3) + 1 / 3.3)
    assert pk / 2 * t * 500e3 == pytest.approx(0.05)
    # continuous at the boundary, and CCM is untouched
    for top, vi, vo in (("buck", 12.0, 3.3), ("boost", 3.3, 12.0), ("inverting_buck_boost", 12.0, -5.0)):
        assert CV.inductor_ripple(1.0, 2.0) == pytest.approx(2.0)
        c = CV.operating(top, vi, vo, 2.0, L=10e-6, f_sw=1e6)
        assert c.dI < 2 * c.I_L and c.I_pk == pytest.approx(c.I_L + c.dI / 2)
    assert CV.inductor_ripple(0.0, 1.0) == 0.0          # a static leg has no ripple of its own


@pytest.mark.parametrize("top,vi,vo", [("buck", 12.0, 5.0), ("boost", 5.0, 12.0), ("inverting_buck_boost", 12.0, -5.0),
                                       ("sepic", 12.0, 5.0), ("cuk", 12.0, -5.0), ("boost_led", 5.0, 20.0)])
def test_the_helpers_invert_operating_for_every_topology(top, vi, vo):
    """operating() and the helpers are one model: from its commutated current and duty the helpers give back the
    output current, and from the output current the commutated one. A SEPIC's or Cuk's switch carries
    I_in + I_out; read as an inductor current that passes straight to the output, 0.5 A out came back as 0.731 A."""
    o = CV.operating(top, vi, vo, 0.5)
    assert CV.output_from_inductor(top, o.I_sw, o.D) == pytest.approx(0.5)
    assert CV.inductor_from_output(top, 0.5, o.D) == pytest.approx(o.I_sw)
    if top != "buck":            # a buck's D keeps eta = 1: its input comes from the power balance instead
        assert CV.input_from_inductor(top, o.I_sw, o.D) == pytest.approx(o.I_in)
        assert CV.rectifier_current(top, o.I_sw, o.D) == pytest.approx(0.5)
