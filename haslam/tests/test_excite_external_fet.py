# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A converter whose switches are parts of their own takes each switch's values from that part's record, not from the
controller's (haslam.excite.params.external_fets)."""
from types import SimpleNamespace as NS

import pytest

from haslam.excite import dc as DC
from haslam.excite import evaluate as EV
from haslam.excite import heat as H
from haslam.excite import params as PA
from haslam.excite.beliefs import lookup
from haslam.parts import board, commutation

HI, LO = "AO3400A", "AON7410"


def _ledger(high=HI, low=LO, ctrl="NOSUCHIC", cls="buck", intent=None, integrated=False, inside=None, twins=False, more=None):
    """more: {pad: (net, pin name)} beside the inductor's; inside: the one switch the controller holds; twins: Q3 beside Q2."""
    part = lambda ref, kind, value, sub=None: dict(ref=ref, kind=kind, subtype=sub, value=value, lib_id="")      # noqa: E731
    parts = {"u": part("U1", "ic", ctrl, "regulator_switching"), "h": part("Q1", "transistor", high), "l": part("Q2", "transistor", low),
             "i": part("L1", "inductor", "10uH 5A"), **({"l2": part("Q3", "transistor", low)} if twins else {})}
    pads = dict({"L1.1": ("SW", ""), "L1.2": ("VOUT", "")}, **(more or {}), **(TWIN if twins else {}))
    vin, vout = ("VOUT", "VIN") if cls == "boost" else ("VIN", "VOUT")
    st = {"id": "c", "kind": "commutation_cell", "class": cls, "controller": "u", "inductor": "i", "sw": "SW", "vin": "VIN", "vout": "VOUT",
          "rail": vin, "excite": dict(f_sw_Hz=3e5, I=3.0), "loop": [], "switches": dict(high="u", low="u") if integrated else dict(dict(high="h", low="l"), **({inside: "u"} if inside else {}))}
    volts = {"VIN": 12.0, "VOUT": 5.0} if cls == "buck" else {"VIN": 5.0, "VOUT": 12.0}
    brief = dict(parts=parts, structures=[st], nets={n: dict(volts=v) for n, v in volts.items()})
    s = NS(name="cell:c", kind="cell", meta=dict(cell="c", cls=cls, bus=vin, sw="SW"))
    bd = NS(part_kind={}, inductors={}, _sides={}, net_of={t: v[0] for t, v in pads.items()},
            pin_fn={t: v[1] for t, v in pads.items()}, pads_of={n: [t for t, v in pads.items() if v[0] == n] for n, _ in pads.values()}, grounds={"GND"}, cell_refs={}, _drill={})
    P, _ = EV.ledger_for(bd, brief, [s], intent or {})
    return P["cell:c"], s, brief, st


@pytest.mark.parametrize("cls, main, sync", [("buck", ("Q1", HI), ("Q2", LO)), ("boost", ("Q2", LO), ("Q1", HI))])
def test_each_switch_takes_its_own_records_values(cls, main, sync):
    P, *_ = _ledger(cls=cls)
    for name, (ref, text) in (("R_on", main), ("R_on_sync", sync)):
        assert (P[name].typ, P[name].lo, P[name].hi) == lookup(text)["r_on_ohm"][:3]
        assert P[name].source == "part_table" and P[name].basis.startswith(f"{ref}: ") and text in P[name].basis
    c = P["C_sw"]
    assert (c.typ, c.lo, c.hi) == pytest.approx([a + b for a, b in zip(lookup(HI)["c_sw_F"][:3], lookup(LO)["c_sw_F"][:3])])
    assert c.source == "part_table" and "Q1 C_oss" in c.basis and "Q2 C_oss" in c.basis


def test_a_stated_on_resistance_wins_and_an_unknown_part_stays_a_prior():
    P, *_ = _ledger(high="NOSUCHFET", intent={"parts": {"Q2": {"R_on_ohm": 0.05}}})
    assert "R_on" not in P and P["R_on_sync"].typ == 0.05 and P["R_on_sync"].source == "intent"
    assert P["C_sw"].source == "prior" and "Q1 C_oss 30-1000 pF (no record of it)" in P["C_sw"].basis


def test_an_integrated_switch_takes_the_controllers_values_only():
    assert "r_on_ohm" in lookup("TPS54331")
    P, _, brief, st = _ledger(ctrl="TPS54331", integrated=True)
    assert PA.external_fets(st, brief) == {} and "R_on_sync" not in P
    assert P["R_on"].typ == lookup("TPS54331")["r_on_ohm"][0]


def test_the_controllers_class_rating_does_not_bound_an_external_switchs_current():
    """An unrated controller's class prior is that of converters with the switch inside; here the FETs and L1 carry it."""
    _, s, *_ = _ledger()
    rated = [r["what"] for r in s.meta["default_load"]["ratings"]]
    assert not any("controller" in w for w in rated) and any("switch Q1" in w for w in rated)
    _, s, *_ = _ledger(integrated=True)
    assert any("class prior" in r["what"] for r in s.meta["default_load"]["ratings"])


def _cell(**kw):
    return dict(dict(id="c", cls="buck", src="cell:c", vin="VIN", vout="VOUT", sw="SW", ctrl="U1", rect=None, high="Q1", low="Q2", ind="L1",
                     parts=set()), **kw)


def test_each_switch_conducts_through_its_own_resistance():
    P, *_ = _ledger()
    bd = NS(part_kind={}, circuit=NS(elems=[]), net_of={})
    for one in (False, True):
        c = _cell(one_fet=one)
        pl = NS(feeds={"VOUT": dict(kind="cell", cell=c, ref="U1")}, loads=[], self_loads=[], volts={"VIN": 12.0, "VOUT": 5.0})
        ps = {(p.subject, p.name): p.typ for p in H.params(bd, pl, {"cell:c": P}, {})}
        r1, r2 = P["R_on"].typ, P["R_on"].typ if one else P["R_on_sync"].typ
        assert ps["heat:Q1", "R_on_ohm"] == r1 and (("heat:Q2", "R_on_ohm") in ps) == (not one) and ("heat:U1", "R_on_ohm") not in ps
        w = H.part_heat(bd, pl, {"cell:c": dict(I_A=2.0, D=0.4, V_V=12.0, t_i_s=0.0, C_sw_F=0.0, f_sw_Hz=3e5)}, ps, {})
        assert w == pytest.approx({"Q1": 4 * r1 * 0.4, "Q2": 4 * r2 * 0.6})


def test_an_external_switch_commutates_by_its_own_gate_charge():
    t = _ledger()[0]["t_i"]
    want = commutation.turn_off(board.record(HI, ("mosfet",)), None, _ledger()[0]["I"].typ)
    assert (t.typ, t.lo, t.hi, t.source) == (want.typ, want.lo, want.hi, "prior") and "parts.Q1.t_i_s" in t.basis
    t = _ledger(ctrl="LM5146")[0]["t_i"]                        # the driver is recorded, the way to the gate is not seen
    assert t.source == "prior" and "driven by LM5146" in t.basis and "no gate resistor is counted" in t.basis
    for names in (True, False):                                 # footprints with and without pin names
        t = _ledger(ctrl="LM5146", more={k: (net, fn if names else "") for k, (net, fn) in GATES.items()})[0]["t_i"]
        assert t.source == "physics" and "driven by LM5146" in t.basis and "no gate resistor" not in t.basis
    assert _ledger(intent={"parts": {"Q1": {"t_i_s": 7e-9}}})[0]["t_i"].typ == 7e-9
    assert _ledger(intent={"parts": {"Q1": {"t_i_s": 7e-9}}, "cells": {"c": {"t_i_s": 8e-9}}})[0]["t_i"].typ == 8e-9
    assert (_ledger(integrated=True)[0]["t_i"].lo, _ledger(integrated=True)[0]["t_i"].hi) == PA.T_I["integrated"]
    assert _ledger(high="EPC2045")[0]["t_i"].hi == PA.T_I["gan"][1]


def test_the_overshoot_limit_is_the_lowest_rating_of_the_parts_that_see_the_node():
    v = lambda **kw: _ledger(**kw)[0].get("V_max")      # noqa: E731
    assert lookup(HI)["v_ds_max_V"][0] == lookup(LO)["v_ds_max_V"][0] == 30.0
    assert v().typ == 30.0 and v().source == "part_table"                                   # the controller has no record
    ctrl = lookup("TPS54331")["v_sw_max_V"][1]
    assert v(ctrl="TPS54331", integrated=True).typ == ctrl
    hv, low = "CSD18540Q5B", lookup("CSD18540Q5B")["v_ds_max_V"][0]
    assert low > ctrl
    assert v(ctrl="TPS54331", high=hv, low=hv).typ == low                                   # its pin does not see the node
    on_node = v(ctrl="TPS54331", high=hv, low=hv, more={"U1.8": ("SW", "PH")})
    assert on_node.typ == ctrl and f"Q1 {low:g} V" in on_node.basis
    said = v(intent={"parts": {"Q2": {"v_sw_max_V": 20.0}}})
    assert said.typ == 20.0 and said.source == "intent" and "Q1 30 V" in said.basis
    assert v(intent={"cells": {"c": {"v_sw_max_V": 25.0}}, "parts": {"Q2": {"v_sw_max_V": 20.0}}}).typ == 25.0
    assert "no rating known of Q2" in v(low="NOSUCHFET").basis
    assert v(high="NOSUCHFET", low="NOSUCHFET") is None


def test_an_assumed_bus_stays_under_the_external_switchs_rating():
    """The brief assumes 3.3-60 V for a bus nothing states; it knows the controller's rating only. A 30 V FET is not run at 60 V."""
    P, s, brief, st = _ledger()
    brief["nets"]["VIN"] = dict(volts=12.0, volts_assumed=dict(interval=[3.3, 60.0], basis="its parts' bounds"))
    bd = NS(net_of={}, pin_fn={}, pads_of={}, grounds={"GND"}, part_kind={}, inductors={}, _sides={}, cell_refs={}, _drill={})
    V = EV.ledger_for(bd, brief, [s], {})[0]["cell:c"]["V"]
    assert (V.typ, V.lo, V.hi) == (12.0, 3.3, pytest.approx(30.0 / 1.25)) and "capped at the switch rating 30 V" in V.basis


def test_the_unmodelled_current_limit_is_said_and_asked_for():
    asks = lambda **kw: _ledger(**kw)[1].meta["default_load"]["ask"]      # noqa: E731
    said = asks()
    assert "Current limit not modelled" in said and "U1's sense voltage over the shunt" in said and "nets.VOUT.I_A" in said.split("not modelled")[1]
    assert "inductor L1 5 A" in said.split("not modelled")[1]
    assert "not modelled" not in asks(integrated=True) and "not modelled" not in asks(ctrl="TPS54331")


GATES = {"Q1.1": ("G1", "G"), "Q1.2": ("VIN", "D"), "Q1.3": ("SW", "S"), "Q2.1": ("G2", "G"), "Q2.2": ("SW", "D"), "Q2.3": ("GND", "S"),
         "U1.1": ("G1", "HO"), "U1.2": ("G2", "LO"), "U1.3": ("VIN", "VIN"), "U1.4": ("GND", "GND")}
TWIN = {"Q3.1": ("G2", "G"), "Q3.2": ("SW", "D"), "Q3.3": ("GND", "S")}


def _plan(**kw):
    """The ledger and the DC plan's cell of a wired stage, and heat's parameters."""
    intent = kw.get("intent")
    P, s, brief, st = _ledger(more={**GATES, **kw.pop("more", {})}, **kw)
    brief["nets"] = dict({n: dict(d, role="rail") for n, d in brief["nets"].items()}, GND=dict(role="ground"))
    pads = dict(GATES, **{"L1.1": ("SW", ""), "L1.2": ("VOUT", "")}, **(kw.get("twins") and TWIN or {}))
    fps = [NS(ref=p["ref"], uuid=u, attrs=[], value=p["value"], lib_id="", fields={}, pads=[
        NS(number=t.split(".")[1], net=net, pintype="", pinfunction=fn, drill=0.0) for t, (net, fn) in pads.items() if t.split(".")[0] == p["ref"]])
        for u, p in brief["parts"].items()]
    bd = NS(part_kind={}, grounds={"GND"}, circuit=NS(elems=[]), net_of={t: v[0] for t, v in pads.items()}, pin_fn={t: v[1] for t, v in pads.items()})
    pl = DC.plan(NS(footprints=fps), brief, bd, {"cell:c": P}, [s], intent)
    cell = next(f["cell"] for f in pl.feeds.values() if f["kind"] == "cell")
    ps = H.params(bd, pl, {"cell:c": P}, intent or {})
    assert len({(p.subject, p.name) for p in ps}) == len(ps)            # each parameter once
    return P, cell, bd, pl, {(p.subject, p.name): p for p in ps}


def _watts(bd, pl, ps, D=0.4):
    return H.part_heat(bd, pl, {"cell:c": dict(I_A=2.0, D=D, V_V=12.0, t_i_s=0.0, C_sw_F=0.0, f_sw_Hz=3e5)}, {k: p.typ for k, p in ps.items()}, {})


def test_a_fact_on_one_of_two_equal_fets_is_that_ones():
    P, cell, bd, pl, ps = _plan(low=HI)
    assert cell["one_fet"] and ps["heat:Q1", "R_on_ohm"].typ == lookup(HI)["r_on_ohm"][0]
    for ref, other in (("Q1", "Q2"), ("Q2", "Q1")):
        P, cell, bd, pl, ps = _plan(low=HI, intent={"parts": {ref: {"R_on_ohm": 0.08}}})
        assert not cell["one_fet"]
        assert (ps[f"heat:{ref}", "R_on_ohm"].typ, ps[f"heat:{other}", "R_on_ohm"].typ) == (0.08, lookup(HI)["r_on_ohm"][0])
        w = _watts(bd, pl, ps)
        assert w[ref] == pytest.approx(4 * 0.08 * (0.4 if ref == "Q1" else 0.6))


def test_controller_and_external_fet_never_take_each_others_resistance():
    at = {}
    for outside in ("low", "high"):
        P, cell, bd, pl, ps = _plan(ctrl="TPS54331", inside="high" if outside == "low" else "low")
        fet = "Q2" if outside == "low" else "Q1"
        at[outside] = ps["heat:U1", "R_on_ohm"]
        assert ps[f"heat:{fet}", "R_on_ohm"].typ == lookup(LO if outside == "low" else HI)["r_on_ohm"][0]
    assert at["low"].typ == lookup("TPS54331")["r_on_ohm"][0]           # its main switch: its own record
    assert at["high"].source == "prior" and at["high"].typ == H.R_ON[1]     # its synchronous switch: not known, and not the FET's


def test_equal_fets_side_by_side_share_the_current():
    one, two = _plan(), _plan(twins=True)
    r = lookup(LO)["r_on_ohm"][0]
    assert one[0]["R_on_sync"].typ == r and two[0]["R_on_sync"].typ == pytest.approx(r / 2) and "Q2 and Q3" in two[0]["R_on_sync"].basis
    assert two[0]["C_sw"].typ - one[0]["C_sw"].typ == pytest.approx(lookup(LO)["c_sw_F"][0])
    a, b = _watts(*one[2:]), _watts(*two[2:])
    assert b["Q2"] == b["Q3"] == pytest.approx(a["Q2"] / 4) and b["Q1"] == pytest.approx(a["Q1"])
    ids = [r["A"] for r in _ledger(twins=True, more=GATES)[1].meta["default_load"]["ratings"] if "Q2 and Q3" in r["what"]]
    assert ids == [pytest.approx(2 * lookup(LO)["I_d_max_A"][0])]


def test_a_gate_resistor_is_read_from_the_circuit():
    far = {**GATES, "U1.1": ("HO", "HO")}
    R = NS(kind="R", a="HO", b="G1", z=lambda w: 47.0 + 0j)
    brief = dict(parts={"u": dict(ref="U1", kind="ic", value="LM5146"), "h": dict(ref="Q1", kind="transistor", value=HI)})
    bd = lambda *e: NS(net_of={t: v[0] for t, v in far.items()}, pin_fn={t: v[1] for t, v in far.items()}, pads_of={"HO": ["U1.1"], "G1": ["Q1.1"]},      # noqa: E731
                       circuit=NS(elems=list(e)), grounds={"GND"})
    st = dict(sw="SW", vin="VIN", vout="VOUT")
    assert PA._drive(bd(R), brief, st, "Q1") == ("LM5146 ", 47.0)
    assert PA._drive(bd(R, NS(kind="D", a="G1", b="HO")), brief, st, "Q1") == ("LM5146 ", 0.0)
    assert PA._drive(bd(), brief, st, "Q1") == (None, None)
