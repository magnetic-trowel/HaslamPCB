# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.intent.advise: what-ifs re-priced through the intent, the node edit exact against Thevenin."""
import json
import math
import re

import pytest

from haslam.excite import harm as HA
from haslam.excite import models as M
from haslam.excite.circuit import Circuit
from haslam.excite.observe import Observer
from haslam.intent import advise as AD
from haslam.intent import objective as OB

BRIEF = {"parts": {"u7": {"ref": "U7"}}, "structures": []}
CORNERS = [dict(I_A=1.0, t_i_s=3e-9, D=0.5), dict(I_A=0.5, t_i_s=1e-9, D=0.3), dict(I_A=1.5, t_i_s=1e-8, D=0.7)]
F_FUND, F_EDGE = 1e6, 1e7


def _ob(zf, ze, corners=CORNERS, observer="victim:feedback:U7.3", source="cell:buck:U3"):
    ob = dict(id="pickup.peak", unit="V", u=[0.0] * len(corners),
              scope=dict(kind="victim", observer=observer, source=source, from_parts=["U3"], to_parts=["U7"],
                         to_nets=["FB"]),
              reference=dict(value=0.01, basis="prior"), label=f"{observer} <- {source}",
              transfer=dict(fund=dict(f_Hz=F_FUND, z=[zf.real, zf.imag]), edge=dict(f_Hz=F_EDGE, z=[ze.real, ze.imag])))
    ob["values"] = AD.peak_values(ob, corners)
    return ob


def _ev(*obs, questions=()):
    return {"board": "synthetic", "total": {"complete": True}, "questions": list(questions),
            "observations": list(obs), "corners": {"cell:buck:U3": CORNERS}}


INTENT = {"terms": [{"id": "T-FB", "tier": "limit", "obs": "pickup.peak", "where": {"net": "FB"}, "max": "5 mV",
                     "rate": "1 mW_eq/mV", "why": "test"}], "defaults": "none"}


def test_stored_transfers_reproduce_the_evaluators_peaks():
    ob = _ob(0.01 + 0.002j, 0.05j)
    Le = 0.05 / (2 * math.pi * F_EDGE)
    for c, v in zip(CORNERS, ob["values"]):
        assert v == pytest.approx(HA.peak(0.01 + 0.002j, Le, c["I_A"], c["D"], c["t_i_s"])[0])
    assert AD._reproduces(ob, CORNERS)
    assert not AD._reproduces(dict(ob, values=[2 * v for v in ob["values"]]), CORNERS)


def test_halving_a_coupling_is_priced_through_the_intent():
    ob = _ob(0.0, 0.05j)
    ev = _ev(ob)
    st = OB.evaluate(ev, INTENT, BRIEF)
    adv = AD.advise(ev, INTENT, BRIEF)
    cp = next(a for a in adv if a["kind"] == "layout.coupling")
    worst = max(ob["values"])
    assert st["tiers"]["limit"] == pytest.approx((worst - 0.005) * 1e3, rel=1e-3)
    assert cp["estimate"]["total_after"] == pytest.approx((worst / 2 - 0.005) * 1e3, rel=1e-3)
    assert cp["estimate"]["delta"] == pytest.approx(-worst / 2 * 1e3, rel=1e-3)


def test_the_question_that_moves_the_total_most_is_asked_and_ranked_by_half_its_swing():
    q = dict(subject="cell:buck:U3", name="t_i_s", lo=1e-9, hi=1e-8, unit="s", basis="prior class range")
    ev = _ev(_ob(0.0, 0.05j), questions=[q])
    adv = AD.advise(ev, INTENT, BRIEF)
    fq = next(a for a in adv if a["kind"] == "facts.question")
    tr = fq["decide"]["tradeoff"]
    Le = 0.05 / (2 * math.pi * F_EDGE)
    worst = lambda ti: max(Le * c["I_A"] / ti for c in CORNERS)        # noqa: E731 (edge only: zf = 0)
    assert tr["total_if_lo"] == pytest.approx((worst(1e-9) - 0.005) * 1e3, rel=1e-3)
    assert tr["total_if_hi"] == pytest.approx(max(0.0, worst(1e-8) - 0.005) * 1e3, rel=1e-3, abs=1e-6)
    assert fq["estimate"]["delta"] == pytest.approx(-tr["swing"] / 2, rel=1e-6)
    assert [a["id"] for a in adv] == [f"A{k}" for k in range(1, len(adv) + 1)]


def test_an_evaluation_without_transfers_asks_for_a_new_one():
    ev = _ev(dict(_ob(0.0, 0.05j), transfer=None))
    ev["corners"] = {}
    assert AD.advise(ev, INTENT, BRIEF)[0]["kind"] == "none"


def _toy():
    """A feedback node FB read by U7.3 (10 MOhm || 5 pF to U7's die ground), divided by R1 (to the rail OUT,
    decoupled by C1 to GND) and R2 (to GND); U7's ground pin U7.4 on GND."""
    c = Circuit("GND")
    bd = M.Board(c, "GND", {"GND"}, {"OUT": 5.0}, {}, {}, {})
    pads = {"U7.3": "FB", "U7.4": "GND", "R1.1": "OUT", "R1.2": "FB", "R2.1": "FB", "R2.2": "GND", "C1.1": "OUT",
            "C1.2": "GND"}
    bd.net_of.update(pads)
    for p, n in pads.items():
        bd.pads_of.setdefault(n, []).append(p)
    c.z("U7.4:pkg", "GND", "U7:gnd", M._rl(5e-3, 1e-9), "U7.4", None, "pkg")
    c.z("U7.3:in", "FB", "U7:gnd", M._par(M._rl(10e6, 1e-9), M._rlc(0, 1e-9, 5e-12)), "U7.3", None, "in")
    c.z("R1", "OUT", "FB", M._rl(1e6, 0.5e-9), "R1.1", "R1.2", "R")
    c.z("R2", "FB", "GND", M._rl(100e3, 0.5e-9), "R2.1", "R2.2", "R")
    c.z("C1", "OUT", "GND", M._rlc(0.01, 0.5e-9, 10e-6), "C1.1", "C1.2", "C")
    bd.ic_nodes["U7"] = {"g": "U7:gnd"}
    cir = AD._Circuit.__new__(AD._Circuit)
    cir.M, cir.bd, cir.brief, cir.srcs = M, bd, {"structures": []}, []
    o = Observer("victim:feedback:U7.3", "victim", "U7:gnd", "FB", None, "U7.3", 0.01, "", "prior", dict(net="FB"))
    cir.obs = {o.name: o}
    return cir, o


@pytest.mark.parametrize("f", [F_FUND, F_EDGE])
def test_a_capacitor_at_the_pin_divides_the_pickup_by_one_plus_y_zth(f):
    """Copper noise between the output capacitor's ground pad and the IC's ground pin (dv at C1.2): the pickup
    with a capacitor C from the pin to U7.4 is the old one over (1 + jwC Z_th), Z_th the node's impedance."""
    cir, o = _toy()
    J, zth = cir.pattern(o, f)
    dv = {"C1.2": [1e-3, 2e-4], "R2.2": [5e-4, 0.0]}
    zj = sum(J[p] * complex(*d) for p, d in dv.items())
    C = 1e-9
    el = cir.cap("whatif:C", "U7.3", "U7.4", C)
    J2, _ = cir.pattern(o, f, lambda es: es + [el])
    r, cov = AD._ratio(J2, dv, zj)
    y = 1 / el.z(2 * math.pi * f)
    assert r == pytest.approx(1 / (1 + y * zth), rel=2e-3)
    assert AD._ratio(J, dv, zj)[0] == pytest.approx(1.0)


def test_node_advice_finds_the_smallest_capacitor_that_meets_the_limit():
    cir, o = _toy()
    dv = {"C1.2": [0.0, 1.0], "U7.4": [0.0, 0.0]}
    ob = _ob(0j, 0j)
    for band, f in (("fund", F_FUND), ("edge", F_EDGE)):
        J, _ = cir.pattern(o, f)
        zj = sum(J[p] * complex(*d) for p, d in dv.items())
        ob["transfer"][band].update(z=[zj.real, zj.imag], zj=[zj.real, zj.imag], dv=dv)
    ob["values"] = AD.peak_values(ob, CORNERS)
    ev = _ev(ob)
    pr = AD._Pricer(ev, OB.load(INTENT), BRIEF)
    out = AD._node_advice(pr, cir, o, [(0, ob)], ev["corners"], ev, INTENT)
    sh = next(a for a in out if a["kind"] == "node.shunt_c")
    assert sh["estimate"]["terms"][0]["met_after"] is True
    # the curve stops at the first value that meets it: the one before does not
    assert len(sh["curve"]) >= 2
    assert sh["curve"][-1]["total"] == pytest.approx(0.0, abs=1e-9) and sh["curve"][-2]["total"] > 0
    assert sh["edit"] == [f"add:C:U7.3:U7.4:{sh['curve'][-1]['C']}"] and "--edit add:C:U7.3:U7.4:" in sh["verify"]
    assert not any(a["kind"] == "node.divider_scale" for a in out)     # no divider in this brief


def test_add_part_places_a_capacitor_between_two_pads():
    from haslam.excite.evaluate import add_part
    cir, _ = _toy()
    rec = add_part(cir.bd, "C:U7.3:U7.4:2.2n")
    e = cir.bd.circuit.elems[-1]
    assert (e.a, e.b, e.pa, e.pb, e.kind) == ("FB", "GND", "U7.3", "U7.4", "C")
    assert rec["F"] == pytest.approx(2.2e-9)
    with pytest.raises(ValueError):
        add_part(cir.bd, "C:U7.3:U9.1:1n")


# ---------------------------------------------------------------------------------------- advisor v2
def _toy_ff():
    """The toy feedback node with a feed-forward capacitor CFF from OUT to FB, a second ground pin U7.5 and
    the divider named in the brief."""
    cir, o = _toy()
    bd, c = cir.bd, cir.bd.circuit
    for p, n in {"CFF.1": "OUT", "CFF.2": "FB", "U7.5": "GND"}.items():
        bd.net_of[p] = n
        bd.pads_of.setdefault(n, []).append(p)
    c.z("U7.5:pkg", "GND", "U7:gnd", M._rl(5e-3, 1e-9), "U7.5", None, "pkg")
    c.z("CFF", "OUT", "FB", M._rlc(0.1, 0.5e-9, 22e-12), "CFF.1", "CFF.2", "C")
    cir.brief = {"structures": [{"kind": "victim", "nets": ["FB"], "divider": {"top": "r1", "bottom": "r2"}}]}
    cir.ref_of = {"r1": "R1", "r2": "R2"}
    return cir, o


def _ob_on(cir, o, dv):
    ob = _ob(0j, 0j)
    for band, f in (("fund", F_FUND), ("edge", F_EDGE)):
        J, _ = cir.pattern(o, f)
        zj = sum(J[p] * complex(*d) for p, d in dv.items() if p in J)
        ob["transfer"][band].update(z=[zj.real, zj.imag], zj=[zj.real, zj.imag], dv=dv)
    ob["values"] = AD.peak_values(ob, CORNERS)
    return ob


def test_apply_edit_series_value_move_remove():
    from haslam.excite.evaluate import apply_edit
    cir, _ = _toy_ff()
    bd = cir.bd
    w = 2 * math.pi * 1e6
    e = next(x for x in bd.circuit.elems if x.name == "CFF")
    z0 = e.z(w)
    apply_edit(bd, None, "series:CFF:249k")
    assert e.z(w) == pytest.approx(z0 + 249e3 + 1j * w * 0.5e-9)
    apply_edit(bd, None, "value:R1:100k")
    r1 = next(x for x in bd.circuit.elems if x.name == "R1")
    assert r1.z(0.0).real == pytest.approx(100e3)
    apply_edit(bd, None, "value:C1:1u")
    c1 = next(x for x in bd.circuit.elems if x.name == "C1")
    k, _ = M.mlcc_bias_factor(1e-6, 5.0, None, None)          # OUT is a 5 V rail: the DC-bias loss applies
    assert k < 1 and 1 / abs(w * (c1.z(w).imag - w * M.ESL_DEFAULT)) == pytest.approx(k * 1e-6, rel=1e-3)
    apply_edit(bd, None, "move:C1:U7.4:R1.1")             # pads given in either order: nets follow
    assert (c1.pa, c1.pb) == ("R1.1", "U7.4")
    with pytest.raises(ValueError):
        apply_edit(bd, None, "move:C1:U7.3:U7.4")         # FB is not one of C1's nets
    apply_edit(bd, None, "remove:CFF")
    assert not any(x.name == "CFF" for x in bd.circuit.elems)
    with pytest.raises(ValueError):
        apply_edit(bd, None, "shift:C1:1")


def test_series_r_on_a_feed_forward_capacitor_meets_the_limit_and_keeps_its_zero():
    """Noise on OUT's copper at the feed-forward capacitor's pad reaches FB through it: a resistor in series
    (the smallest of R_SERIES that meets the limit) is advised, with the zero, corner and phase lead."""
    cir, o = _toy_ff()
    ob = _ob_on(cir, o, {"CFF.1": [0.0, 0.03], "R1.1": [0.0, 0.0], "U7.4": [0.0, 0.0], "U7.5": [0.0, 0.0]})
    ev = _ev(ob)
    pr = AD._Pricer(ev, OB.load(INTENT), BRIEF)
    out = AD._node_advice(pr, cir, o, [(0, ob)], ev["corners"], ev, INTENT)
    kinds = {a["kind"] for a in out}
    assert {"coupling_c.series_r", "node.remove_c"} <= kinds
    sr = next(a for a in out if a["kind"] == "coupling_c.series_r")
    assert sr["estimate"]["terms"][0]["met_after"] is True
    R = sr["decide"]["tradeoff"]["R_ohm"]
    assert sr["edit"] == [f"series:CFF:{AD._fmt_r(R)}"]
    # the curve stops at the first R that meets the limit
    assert len(sr["curve"]) == AD.R_SERIES.index(R) + 1
    assert sr["decide"]["tradeoff"]["zero_Hz"] == pytest.approx(1 / (2 * math.pi * 1e6 * 22e-12), rel=1e-3)
    assert sr["decide"]["tradeoff"]["lead_max_deg_after"] < sr["decide"]["tradeoff"]["lead_max_deg_before"]
    assert any("f_c_Hz" in n["field"] for n in sr["decide"]["needs"])


def test_the_quietest_return_pad_is_chosen_and_named():
    """The divider's ground end R2.2 and the output capacitor's ground pad C1.2 (3 mm from the pin) sit on
    noisy ground copper, U7's own ground pins on quiet copper: the filter capacitor returns to one of U7's
    pins, and the entry lists every candidate with its result."""
    cir, o = _toy_ff()
    cir.bd.pad_xy.update({"U7.3": (0.0, 0.0), "U7.4": (1.0, 0.0), "U7.5": (1.5, 0.0), "C1.2": (3.0, 0.0)})
    ob = _ob_on(cir, o, {"R2.2": [0.0, 0.01], "C1.2": [0.0, 0.01], "U7.4": [0.0, 0.0], "U7.5": [0.0, 0.0]})
    ev = _ev(ob)
    pr = AD._Pricer(ev, OB.load(INTENT), BRIEF)
    out = AD._node_advice(pr, cir, o, [(0, ob)], ev["corners"], ev, INTENT)
    sh = next(a for a in out if a["kind"] == "node.shunt_c")
    pads = {r["pad"]: r["total"] for r in sh["return_pads"]}
    assert set(pads) == {"U7.4", "U7.5", "C1.2"}
    assert sh["edit"][0].split(":")[3] in ("U7.4", "U7.5") and pads["C1.2"] > pads["U7.4"]
    assert "C1.2" in sh["return_note"]


def test_a_part_that_carries_the_aggressors_current_needs_a_solve():
    """A capacitor on the aggressor's own rail carries its current (first order does not hold); a filter
    capacitor at the high-impedance node does not."""
    from haslam.excite.circuit import Source
    cir, o = _toy_ff()
    bd = cir.bd
    for p, n in {"U9.1": "OUT", "U9.2": "GND"}.items():
        bd.net_of[p] = n
        bd.pads_of.setdefault(n, []).append(p)
    cir.srcs = [Source("core:U9:OUT", "GND", "OUT", "U9.2", "U9.1")]
    assert cir.carried(["move:C1:U9.1:U9.2"], "core:U9:OUT", F_EDGE) > 0.5
    assert cir.carried(["add:C:U7.3:U7.4:1nF"], "core:U9:OUT", F_EDGE) < AD.CARRY_MAX


def test_a_what_if_solved_together_equals_its_solves_one_by_one():
    """The patterns and the carried currents of an edit take one factorization a frequency, with the same numbers to the last bit."""
    from haslam.excite.circuit import Source
    cir, o = _toy_ff()
    bd = cir.bd
    for p, n in {"U9.1": "OUT", "U9.2": "GND"}.items():
        bd.net_of[p] = n
        bd.pads_of.setdefault(n, []).append(p)
    cir.srcs = [Source("core:U9:OUT", "GND", "OUT", "U9.2", "U9.1")]
    spec, real, n = ["move:C1:U9.1:U9.2"], bd.circuit.solve, []
    one = {f: (cir.pattern(o, f, spec)[0], cir.carried(spec, "core:U9:OUT", f)) for f in (1e6, F_EDGE)}
    bd.circuit.solve = lambda f, *a, **k: n.append(f) or real(f, *a, **k)
    J, I = cir.solve_all(spec, {f: {o.name: o} for f in one}, {f: {"core:U9:OUT"} for f in one})
    assert sorted(n) == sorted(one)
    for f, (pattern, share) in one.items():
        assert J[o.name, f] == pattern and cir.carried(spec, "core:U9:OUT", f, I) == share
    assert sorted(n) == sorted(one)                         # the known currents are not solved again


def test_splice_takes_a_targeted_re_solve_into_the_evaluation():
    a = _ob(0j, 0.05j)
    b = _ob(0j, 0.05j, source="core:U9:OUT")
    ev = _ev(a, b)
    nb = dict(b, values=[1.0] * len(b["values"]))
    vals, missing = AD.splice(ev, {"observations": [nb], "partial": {"sources": ["core:U9:OUT"]}})
    assert vals == {1: nb["values"]} and missing == []


def test_session_helpers_value_and_fields():
    from haslam.intent import session as SE
    e = {"edit": ["series:C117:220k"]}
    assert SE._with_value(e, "249k") == ["series:C117:249k"]
    assert SE._with_value({"edit": ["add:C:U1.9:U1.11:1nF"]}, "2.2nF") == ["add:C:U1.9:U1.11:2.2nF"]
    it = {}
    SE._set_field(it, "facts.parts.U101.cout_min_eff_F", 2e-5)
    assert it["facts"]["parts"]["U101"]["cout_min_eff_F"] == 2e-5
    with pytest.raises(SystemExit):
        SE._set_field(it, "terms.T1", 1)
    assert SE._value("20u") == pytest.approx(2e-5) and SE._value("0.5") == 0.5


def test_a_sized_added_capacitor_takes_its_esl_and_dc_bias_loss():
    from haslam.excite.evaluate import add_part
    cir, _ = _toy()
    rec = add_part(cir.bd, "C:C1.1:C1.2:10u:1206:X5R")          # OUT is 5 V
    m = M.ceramic(10e-6, 5.0, "1206", "X5R")
    assert rec["bias_factor"] == pytest.approx(round(m["k"], 4)) and rec["esl_H"] == m["ESL"]
    vendor = 7.978 / 10.95                                      # Murata's curve of GRM31CR61E106KA12 (10 uF, 25 V, 1206) at 5 V and at 0 V
    lo, hi = m["ranges"]["k"]
    assert lo < vendor < hi and rec["bias_factor"] == pytest.approx(vendor, rel=.15)
    rec2 = add_part(cir.bd, "C:C1.1:C1.2:10u:1206:X5R")
    names = [e.name for e in cir.bd.circuit.elems if e.name.startswith("whatif:")]
    assert len(set(names)) == 2 and rec2["F"] == pytest.approx(10e-6)


def test_a_supply_pin_with_noise_beyond_a_tenth_of_its_rail_is_suspect():
    ob = dict(values=[0.5], scope=dict(kind="supply", observer="supply:U3:+3V3"))
    it = {"facts": {"nets": {"+3V3": {"V_V": 3.3}}}}
    assert AD._suspect([ob], [0], {}, it)
    assert not AD._suspect([dict(ob, values=[0.2])], [0], {}, it)
    assert not AD._suspect([ob], [0], {}, {})                  # no voltage known: not judged


def test_a_converters_stored_transfer_gives_its_own_values_with_the_turn_off_current():
    """The evaluator's edge has the current the switch turns off (I_pk_A), so the advisor's must too: without it no observation of a
    converter was reproduced, and none was advised on."""
    corners = [dict(I_A=1.0, I_pk_A=1.4, D=0.3, t_i_s=3e-9, f_sw_Hz=5e5), dict(I_A=2.0, I_pk_A=2.4, D=0.4, t_i_s=1e-9, f_sw_Hz=5e5)]
    tr = dict(fund=dict(f_Hz=5e5, z=[0.0, 0.01]), edge=dict(f_Hz=1e7, z=[0.0, 0.2]))
    Le = 0.2 / (2 * math.pi * 1e7)
    ob = dict(transfer=tr, values=[HA.pair_u("victim", 1.0, 0.01j, Le, c)[1]["volts"] for c in corners])
    assert AD._reproduces(ob, corners)
    assert not AD._reproduces(ob, [dict(c, I_pk_A=c["I_A"]) for c in corners])


@ pytest.mark.parametrize("topology, Vin, Vout", [("buck", 12.0, 3.3), ("boost", 5.0, 24.0), ("inverting", 12.0, 5.0)])
def test_a_pinned_current_or_duty_moves_the_turn_off_current_through_either_conduction_mode(topology, Vin, Vout):
    """The ripple by hand from the volts across the inductor while the switch is on, V_in - V_out of a buck and V_in of the others, over
    D / f; the turn-off current: I + dI / 2, or sqrt(2 I dI) once the valley would be below zero."""
    L, f = 10e-6, 5e5
    D, on = {"buck": (Vout / Vin, Vin - Vout), "boost": (1 - Vin / Vout, Vin), "inverting": (Vout / (Vin + Vout), Vin)}[topology]
    swing = {"buck": Vin, "boost": Vout, "inverting": Vin + Vout}[topology]             # held while the duty is pinned, as in the corners

    def pk(I, D1=D):
        dI = (on if D1 == D else swing * (1 - D1)) * D1 / (f * L)
        return I + dI / 2 if dI <= 2 * I else math.sqrt(2 * I * dI)
    for I0 in (0.05, 3.0):                 # the corner discontinuous, continuous
        for I1 in (0.02, 0.1, 2.0):
            assert AD._pinned(dict(I_A=I0, I_pk_A=pk(I0), D=D), "I_A", I1)["I_pk_A"] == pytest.approx(pk(I1), rel=1e-9)
        for D1 in (0.1, 0.6):
            assert AD._pinned(dict(I_A=I0, I_pk_A=pk(I0), D=D), "D", D1)["I_pk_A"] == pytest.approx(pk(I0, D1), rel=1e-9)
    assert "I_pk_A" not in AD._pinned(dict(I_A=1.0, D=D), "I_A", 2.0)
    assert AD._pinned(dict(I_A=1.0, I_pk_A=1.0, D=D), "I_A", 2.0)["I_pk_A"] == 2.0        # no ripple in the corner: none at the pinned current


def test_the_edges_share_of_a_peak_has_the_turn_off_current():
    c = dict(I_A=1.0, I_pk_A=3.0, D=0.3, t_i_s=3e-9, f_sw_Hz=5e5)
    ob = dict(transfer=dict(fund=dict(f_Hz=5e5, z=[0.01, 0.0]), edge=dict(f_Hz=1e7, z=[0.0, 0.2])))
    V, _, ve = HA.peak(0.01, 0.2 / (2 * math.pi * 1e7), 1.0, 0.3, 3e-9, 3.0)
    assert AD._edge_share(ob, [c]) == pytest.approx(ve / V) and AD._edge_share(ob, [c]) != AD._edge_share(ob, [dict(c, I_pk_A=1.0)])


def test_a_cells_assumed_value_is_priced_though_its_source_has_another_name():
    """The evaluator's ledger names a cell by its id (cell:buck:U3), its corners by the source's name (cell:cell:buck:U3)."""
    q = dict(subject="cell:buck:U3", name="t_i_s", lo=1e-9, hi=1e-8, unit="s", basis="prior class range")
    ev = _ev(_ob(0.0, 0.05j, source="cell:cell:buck:U3"), questions=[q])
    ev["corners"] = {"cell:cell:buck:U3": CORNERS}
    fq = next(a for a in AD.advise(ev, INTENT, BRIEF) if a["kind"] == "facts.question")
    assert fq["decide"]["needs"][0]["field"] == "facts.cells.cell:buck:U3.t_i_s"
    assert fq["decide"]["tradeoff"]["total_if_lo"] > fq["decide"]["tradeoff"]["total_if_hi"]
    ev["questions"] = [dict(q, name="I_A", lo=0.1, hi=3.0)]
    asked = lambda: [a["key"] for a in AD.advise(ev, INTENT, BRIEF) if a["kind"] == "facts.question"]                        # noqa: E731
    assert asked() == ["facts.question:cell:buck:U3:I_A"]
    still = [dict(CORNERS[0], I_A=0.0, I_pk_A=0.0)] + CORNERS[1:]
    ev["observations"][0]["values"] = AD.peak_values(ev["observations"][0], still)
    ev["corners"] = {"cell:cell:buck:U3": still}
    assert asked() == []                    # a corner at 0 A stores no ripple: its turn-off current at another load is not known


def test_a_targeted_re_solve_and_a_sessions_verify_take_the_evaluations_own_points(monkeypatch, tmp_path):
    """Another number of samples is another set of points: the spliced values would belong to other corners than those beside them."""
    import argparse
    import json
    from haslam.excite import evaluate as EV
    from haslam.excite.beliefs import n_points
    from haslam.intent import session as SN
    asked = []

    class Asked(Exception):
        pass

    def evaluate(board, **kw):
        asked.append(kw["n_corners"])
        raise Asked
    monkeypatch.setattr(EV, "evaluate", evaluate)
    corners = (CORNERS * 7)[:n_points(16)]
    ev = _ev(_ob(0.0, 0.05j, corners))
    ev["corners"] = {"cell:buck:U3": corners}
    with pytest.raises(Asked):
        AD.solve_entry(dict(edit=["remove:C1"]), ev, INTENT, BRIEF)
    (tmp_path / "ev.json").write_text(json.dumps(ev))
    (tmp_path / "intent.json").write_text(json.dumps(INTENT))
    (tmp_path / "session.json").write_text(json.dumps(dict(board="b", eval=str(tmp_path / "ev.json"), round=1, edits=[], pending=[])))
    monkeypatch.setattr(SN, "_ctx", lambda s: (ev, INTENT, BRIEF, None))
    with pytest.raises(Asked):
        SN.cmd_verify(argparse.Namespace(session=str(tmp_path)))
    assert asked == [16, 16]


@ pytest.mark.parametrize("name, value, edit, refused", [("t_i_s", 5e-9, "remove:C1", True), ("I_pk_A", 9.0, "remove:C1", True),
                                                        ("I_pk_A", 9.0, "value:L1:22u", False)])
def test_a_re_solve_at_other_corners_is_refused(name, value, edit, refused, monkeypatch):
    """An evaluation of 19 points is asked for 14 samples and gets 19 other points: as many values, of other corners."""
    from haslam.excite import evaluate as EV
    corners = [dict(c, I_pk_A=c["I_A"] * 1.2) for c in (CORNERS * 7)[:19]]
    ob = dict(_ob(0.0, 0.05j, corners), scope=dict(_ob(0.0, 0.05j)["scope"], source="cell:buck:U3"))
    ev = _ev(ob)
    ev["corners"] = {"cell:buck:U3": corners}
    moved = [dict(c) for c in corners]
    brief = dict(BRIEF, parts={**BRIEF.get("parts", {}), "l": dict(ref="L1", kind="inductor")})
    part = dict(observations=[dict(ob, values=[1.0] * 19)], corners={"cell:buck:U3": moved}, partial=dict(sources=["cell:buck:U3"]))
    monkeypatch.setattr(EV, "evaluate", lambda board, **kw: part)
    assert AD.solve_entry(dict(edit=[edit]), ev, INTENT, brief)["confidence"]["level"] == "solved"
    moved[7][name] = value
    if refused:
        with pytest.raises(AD.OtherPoints, match=f"point 7: {name} .*Evaluate the board again"):
            AD.solve_entry(dict(edit=[edit]), ev, INTENT, brief)
    else:
        AD.solve_entry(dict(edit=[edit]), ev, INTENT, brief)


def test_every_reader_of_an_evaluation_sees_the_evaluators_circuit(tmp_path, monkeypatch):
    """An inverting converter on a board whose file carries no pin names (the evaluation's `pins` do): the session and
    the status's own brief left out the pins or the inverting cells, so the evaluation's source had no cell there."""
    from hotloop_fixtures import write_inverting_board
    from haslam.board.kicad_file import load
    from haslam.intent import sections as SE
    from haslam.intent import session as SS
    p = write_inverting_board(tmp_path)
    pins = {}
    for fp in load(str(p)).footprints:
        pins[fp.ref] = {str(q.number): [q.pintype or "", q.pinfunction or ""] for q in fp.pads if q.number}
    p.write_text(re.sub(r'\s*\((?:pinfunction|pintype) "[^"]*"\)', "", p.read_text()))
    assert not any(q.pintype or q.pinfunction for fp in load(str(p)).footprints for q in fp.pads)
    ev = {"board": str(p), "pins": pins, "observations": [], "corners": {}, "total": {"complete": True}}
    (tmp_path / "ev.json").write_text(json.dumps(ev))
    cell = "cell:inverting:U1"

    class Session:
        state = {"eval": str(tmp_path / "ev.json"), "edits": []}

        def intent(self):
            return OB.load(None)
    _, _, brief, board = SS._ctx(Session())
    assert cell in [s["id"] for s in brief["structures"]]
    assert "SW" in [q.pinfunction for fp in board.footprints for q in fp.pads]
    seen = []
    real = SE.from_brief
    monkeypatch.setattr(OB.SE, "from_brief", lambda b: seen.append(b) or real(b))
    OB.evaluate(ev)
    assert cell in [s["id"] for s in seen[0]["structures"]]
    # the brute-force tool's status step runs as a program of its own
    import subprocess
    import sys
    from pathlib import Path
    tool = (Path(__file__).resolve().parents[2] / "tools" / "maxeffort" / "run.py").read_text()
    scope = {}
    exec(re.search(r"^STATUS = \(.*?\"\)$", tool, re.S | re.M).group(0), scope)
    subprocess.run([sys.executable, "-c", scope["STATUS"], str(tmp_path / "ev.json"), str(tmp_path / "st.json"), ""], check=True)
    assert json.loads((tmp_path / "st.json").read_text())["schema"] == OB.evaluate(ev)["schema"]


def test_a_sessions_prediction_reads_the_circuit_with_the_intents_facts(monkeypatch):
    from haslam.intent import session as SS
    asked = []

    class Stop(Exception):
        pass

    def circuit(board, brief, edits=(), intent=None):
        asked.append(intent)
        raise Stop
    monkeypatch.setattr(AD, "_Circuit", circuit)
    ev = _ev(_ob(0.0, 0.05j))
    monkeypatch.setattr(SS, "_ctx", lambda s: (ev, INTENT, BRIEF, None))
    with pytest.raises(Stop):
        SS._predict(type("S", (), {"state": {"edits": []}})(), ["remove:C1"])
    assert asked == [INTENT]


@ pytest.mark.parametrize("source,name", [("core:U9:OUT", "I_A"), ("core:U9:OUT", "t_i_s"), ("cell:buck:U3", "t_i_s"),
                                         ("cell:buck:U3", "D")])
def test_a_question_names_facts_that_replace_the_assumed_value(source, name):
    """A core's question asked for parts.<ref>.I_A (the part's supply draw, not its core's step) and parts.<ref>.t_i_s
    (its cells'), a duty's for cells.<id>.D, which the facts refuse: an answer changed nothing or was an error."""
    from haslam.excite import params as PA
    from haslam.excite.beliefs import Ledger
    from haslam.intent.facts import check_facts
    lo, hi = {"I_A": (0.1, 3.0), "t_i_s": (1e-9, 1e-8), "D": (0.1, 0.5)}[name]
    q = dict(subject=source, name=name, lo=lo, hi=hi, unit="", basis="prior class range")
    a = _ob(0.05, 0.05j, source=source)
    ev = _ev(a, questions=[q])
    ev["corners"] = {source: CORNERS}
    fq = next(e for e in AD.advise(ev, INTENT, BRIEF) if e["kind"] == "facts.question")
    fields = [n["field"].split(".") for n in fq["decide"]["needs"]]
    facts = {}
    for _, sec, key, field in fields:
        facts.setdefault(sec, {}).setdefault(key, {})[field] = 0.5
    check_facts(facts)
    if source.startswith("core"):
        class Core:
            meta, kind = {"ref": "U9"}, "core"
            name = source
        P = PA.generic(Ledger(), Core(), "core", facts)
        assert [p.source for p in P.values() if p.name == name] == ["intent"]
    elif name == "D":
        from haslam.physics import converter as CV
        cc = CV.from_intent({**facts["cells"][source], "V_in_V": 12.0, "V_out_V": 3.3}, "buck")
        assert cc.D is not None and set(facts["cells"][source]) == {"V_in_V", "V_out_V", "I_out_A"}
