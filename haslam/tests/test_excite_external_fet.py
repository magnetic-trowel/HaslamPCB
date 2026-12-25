# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A converter whose switches are parts of their own takes each switch's values from that part's record, not from the
controller's (haslam.excite.params.external_fets)."""
from types import SimpleNamespace as NS

import pytest

from haslam.excite import evaluate as EV
from haslam.excite import heat as H
from haslam.excite import params as PA
from haslam.excite.beliefs import lookup

HI, LO = "AO3400A", "AON7410"


def _ledger(high=HI, low=LO, ctrl="NOSUCHIC", cls="buck", intent=None, integrated=False):
    part = lambda ref, kind, value, sub=None: dict(ref=ref, kind=kind, subtype=sub, value=value, lib_id="")      # noqa: E731
    parts = {"u": part("U1", "ic", ctrl, "regulator_switching"), "h": part("Q1", "transistor", high), "l": part("Q2", "transistor", low),
             "i": part("L1", "inductor", "10uH 5A")}
    vin, vout = ("VOUT", "VIN") if cls == "boost" else ("VIN", "VOUT")
    st = {"id": "c", "kind": "commutation_cell", "class": cls, "controller": "u", "inductor": "i", "sw": "SW", "vin": "VIN", "vout": "VOUT",
          "rail": vin, "excite": dict(f_sw_Hz=3e5, I=3.0), "loop": [], "switches": dict(high="u", low="u") if integrated else dict(high="h", low="l")}
    volts = {"VIN": 12.0, "VOUT": 5.0} if cls == "buck" else {"VIN": 5.0, "VOUT": 12.0}
    brief = dict(parts=parts, structures=[st], nets={n: dict(volts=v) for n, v in volts.items()})
    s = NS(name="cell:c", kind="cell", meta=dict(cell="c", cls=cls, bus=vin, sw="SW"))
    bd = NS(part_kind={}, inductors={}, _sides={}, net_of={"L1.1": "SW", "L1.2": "VOUT"}, cell_refs={}, _drill={})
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


def test_an_external_switch_commutates_as_a_discrete_one():
    assert (_ledger()[0]["t_i"].lo, _ledger()[0]["t_i"].hi) == PA.T_I["discrete"]
    assert (_ledger(integrated=True)[0]["t_i"].lo, _ledger(integrated=True)[0]["t_i"].hi) == PA.T_I["integrated"]
    assert _ledger(high="EPC2045")[0]["t_i"].hi == PA.T_I["gan"][1]
