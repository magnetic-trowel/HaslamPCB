# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The ring of a half bridge from its MOSFETs' records and gate drive (haslam.parts.ring), and what the evaluator makes of it."""
import copy
import math
from types import SimpleNamespace as NS

import numpy as np
import pytest

from haslam.excite import evaluate as EV
from haslam.excite import harm as HA
from haslam.excite import params as PA
from haslam.excite.beliefs import Param
from haslam.intent import advise as AD
from haslam.parts import board, commutation, ring

CAP = dict(x="vds_V", y="coss_pF", points=[[0, 1000], [100, 1000]])


def _fet(name="A", coss=1000, crss=50, qrr="10", cond="VDS 10 V, IF 10 A, di/dt 100 A/us", **more):
    """A record with constant capacitances, so that the ring has a solution by hand."""
    p = dict(vgs_th_V=2.0, vgs_plateau_V=3.0, ciss_pF=2000, qgs_nC=6.0, qgd_nC=4.0, rg_ohm=1.0, rds_on_mohm=10.0, ls_nH=0.5, ld_nH=0.5, qrr_nC=qrr)
    p = {k: dict(typ=float(v), cond=cond if k == "qrr_nC" else "ID 10 A, VGS 10 V") for k, v in {**p, **more}.items() if v is not None}
    curve = lambda c, y: dict(CAP, y=y, points=[[0, c], [1000, c]])      # noqa: E731
    return dict(mpn=name, polarity="N", params=p, package=dict(name="SON"), curves=dict(coss_vs_vds=curve(coss, "coss_pF"), crss_vs_vds=curve(crss, "crss_pF")), **{"class": "mosfet"})


DRIVER = dict(mpn="D", params=dict(gate_pulldown_ohm=dict(typ=1.0), gate_pullup_ohm=dict(typ=2.0), drive_voltage_V=dict(typ=10.0)), **{"class": "controller"})


def test_the_energy_of_the_excess_current_sets_the_ring():
    m, basis = ring.model(_fet(), _fet(), DRIVER)
    assert m["L_main_H"] == m["L_sync_H"] == pytest.approx(1e-9)
    V, C, L = 10.0, 1e-9, 3e-9
    # a turn-off in no time and no turn-on: the two equal capacitances share the 2 A, the main switch's 1 A stops: 1/2 L I^2 = 1/2 C r^2
    r = ring.ring(m, V, L, 0.0, 2.0, 0.0, 0.0)
    Z = math.sqrt(5e-9 / C)
    assert r["on"] == 0 and r["off"] == pytest.approx(1.0 * Z * math.exp(-math.pi / 4 * 0.01 / Z) * 4 / 5, rel=0.01)
    # turn-on with a loop that alone holds the current back: a constant capacitance rings to twice the bus, whatever L is
    m0 = dict(m, tau_s=0.0, crss_main=[[0.0, 1.0], [1e-18, 1e-18]])
    for L in (1e-9, 20e-9):
        a = ring.ring(m0, V, L, 5.0, 0.0, 1e12, 1e-9)
        keep = math.exp(-math.pi / 4 * 0.01 / math.sqrt((L + 2e-9) / C)) * (L + 1e-9) / (L + 2e-9)
        assert a["limit"] == "loop" and a["on"] == pytest.approx(V * keep, rel=0.01)
    assert "Q_rr 10 nC at 10 A, 100 A/us" in basis and "driven by D at 10 V" in basis
    assert basis == ring.model(_fet(), _fet(), DRIVER)[1]


def test_recovery_charge_follows_the_sheets_condition():
    m, _ = ring.model(_fet(), _fet(qrr=30), DRIVER)
    s, t = 1e8, m["tau_s"]
    assert s * t * t * (1 - math.exp(-10 / (s * t))) == pytest.approx(30e-9 - 10e-9, rel=1e-6)       # less C V = 10 nC of output charge
    more = lambda q, **k: ring.ring(ring.model(_fet(), _fet(qrr=q), DRIVER)[0], 12.0, 3e-9, 5.0, 5.0, 1e9, 5e-9, **k)["on"]      # noqa: E731
    assert more(60) > more(30) > more(10) and more(60, R=0.2) < more(60)
    assert ring.model(_fet(), _fet(qrr=10), DRIVER)[0]["tau_s"] == 0.0


def test_ring_grows_with_loop_current_and_bus_and_is_the_same_on_a_negative_one():
    m, _ = ring.model(_fet(), _fet(qrr=40), DRIVER)
    f = lambda V=12.0, L=3e-9, on=5.0, off=6.0, s=2e9: ring.ring(m, V, L, on, off, s, 3e-9)["volts"]      # noqa: E731
    assert f() < f(L=6e-9) and f() < f(on=20.0, off=24.0, s=8e9) and f() < f(V=24.0) and f(V=-12.0) == f()
    assert f(V=0.0) == 0.0 and f(on=0.0, off=0.0, s=0.0) == 0.0


def test_equal_switches_side_by_side_are_one_with_the_sum():
    two, _ = ring.model(_fet(), _fet(), DRIVER, n=(2, 2))
    one, _ = ring.model(_fet(), _fet(), DRIVER)
    assert two["L_main_H"] == one["L_main_H"] / 2 and two["coss_sync"][1] == [2 * c for c in one["coss_sync"][1]]


@pytest.mark.parametrize("kw, said", [
    (dict(driver=None), "the gate drive's strength"),
    (dict(sync=None), "a record of the synchronous switch"),
    (dict(sync=_fet("B", qrr=None)), "B: recovery charge Q_rr"),
    (dict(sync=_fet("B", cond="IF = IS")), "B: the test current and dI/dt"),
    (dict(main=dict(_fet(), polarity="P")), "an N-channel main switch"),
    (dict(main=_fet("M", qgd_nC=None)), "M: gate charge"),
    (dict(driver=dict(DRIVER, params={k: v for k, v in DRIVER["params"].items() if k != "drive_voltage_V"})), "the gate drive's supply")])
def test_what_is_missing_is_named_and_nothing_is_put_in_its_place(kw, said):
    a = dict(dict(main=_fet(), sync=_fet(), driver=DRIVER), **kw)
    m, lack = ring.model(a["main"], a["sync"], a["driver"])
    assert m is None and any(said in x for x in lack)


def test_a_capacitance_needs_a_curve_or_a_point_with_its_voltage():
    f = _fet()
    del f["curves"]["coss_vs_vds"]
    assert ring.model(f, f, DRIVER)[0] is None
    f["params"]["coss_pF"] = dict(typ=500.0, cond="VDS 15 V, VGS 0 V")
    m, basis = ring.model(f, f, DRIVER)
    assert np.interp(15.0, *m["coss_main"]) == pytest.approx(500e-12, rel=0.01) and "abrupt junction" in basis


def test_a_name_that_fits_several_mosfets_takes_the_middle_ring(monkeypatch):
    lib = {n: _fet(n, qrr=q) for n, q in (("QX1800A", 15), ("QX1800B", 30), ("QX1800C", 90), ("QX1800D", None))}
    monkeypatch.setattr(PA.part_records, "alike", lambda text, kinds, use: tuple(r for n, r in lib.items() if n.startswith(text) and use(r)))
    monkeypatch.setattr(PA.part_records, "record", lambda text, *a: DRIVER if text == "D" else lib.get(text))
    monkeypatch.setattr(PA, "_drive", lambda *a: ("D", (0.0, 0.0), None))
    at = dict(V=12.0, L=0.0, I_on=5.0, I_off=5.0, didt=1e9, t_off=5e-9)
    fets = lambda high, low: dict(main=("Q1", high, ("Q1",)), sync=("Q2", low, ("Q2",)))      # noqa: E731
    est = PA.ring_estimate(None, {}, {}, fets("QX1800", "QX1800"), "", False, at)
    assert est["missing"] == [] and "3 pairs of records" in est["basis"] and "main QX1800B, synchronous QX1800B" in est["basis"]
    assert est["model"]["tau_s"] == ring.model(lib["QX1800B"], lib["QX1800B"], DRIVER)[0]["tau_s"]
    est = PA.ring_estimate(None, {}, {}, fets("QX1800A", "QX1800"), "", False, at)
    assert "main QX1800A, synchronous QX1800B" in est["basis"]
    one = PA.ring_estimate(None, {}, {}, fets("QX1800A", "QX1800D"), "", False, at)
    assert one["model"] is None and one["edge"] == "record" and "QX1800D: recovery charge Q_rr" in one["missing"]
    assert PA.ring_estimate(None, {}, {}, fets("NONE", "QX1800A"), "", False, at)["missing"] == ["a record of the main switch"]


def test_a_model_of_a_package_with_leads_says_nothing_of_its_drain_inductance():
    more = dict(ls_nH=None, ld_nH=None, ls_model_nH=0.47, ld_model_nH=0.05)
    leaded, son = (dict(_fet(**more), package=dict(name=n)) for n in ("TO-220", "SON"))
    assert ring.model(son, son, DRIVER)[0]["L_main_H"] == pytest.approx(0.52e-9)
    m, basis = ring.model(leaded, leaded, DRIVER)
    assert m["L_main_H"] == commutation.source_inductance(leaded)[0][0] and "drain inductance not published" in basis


# ------------------------------------------------------------------------------------ in the evaluator
HB = dict(high="CSD18540Q5B", low="CSD18540Q5B")
PADS = {"Q1.4": ("G1", "G"), "Q1.5": ("VIN", "D"), "Q1.1": ("SW", "S"), "Q2.4": ("G2", "G"), "Q2.5": ("SW", "D"), "Q2.1": ("GND", "S"),
        "U1.7": ("G1", "HO"), "U1.8": ("G2", "LO"), "U1.1": ("VCC", "VDD")}


def _known(**kw):
    from test_excite_external_fet import _ledger
    return _ledger(ctrl="LM5107", more=PADS, **dict(HB, **kw))


def test_the_new_estimate_is_used_where_its_inputs_exist():
    P, s, *_ = _known()
    est = s.meta["ring"]
    assert est["model"] and est["missing"] == [] and "1/2 L_t I_x^2" in est["basis"] and "no board's own ring has confirmed it" in est["basis"]
    val = dict(V_V=24.0, I_A=10.0, I_pk_A=12.0, D=0.4, t_i_s=P["t_i"].typ, t_on_s=P["t_on"].typ, V_max_V=60.0)
    V, vf, r = HA.ring_volts(est, 0.001 + 0.002j, 2e-9, val)
    assert r["volts"] > HA.peak(0, 2e-9, 10.0, 0.4, HA.ring_edge(val, 2e-9), 12.0)[0] and V == vf + r["volts"]
    # the evaluator keeps both edges when it puts the faster one into t_i_s: the same answer
    kept = dict(val, t_off_s=val["t_i_s"], t_i_s=HA.ring_edge(val, 2e-9))
    assert HA.ring_volts(est, 0.001 + 0.002j, 2e-9, kept)[0] == pytest.approx(V)


@pytest.mark.parametrize("kw, low, missing", [
    (dict(integrated=True), "no integrated one was compared", "a switch inside its controller"),
    (dict(low="NOSUCHFET"), "0.39 (10-90 %: 0.1-1)", "a record of the synchronous switch"),
    (dict(high="NOSUCHFET"), "0.07 (10-90 %: 0.01-0.54)", "a record of the main switch")])
def test_where_they_do_not_exist_the_simple_one_says_that_it_reads_low(kw, low, missing):
    _, s, *_ = _known(**kw)
    est = s.meta["ring"]
    assert est["model"] is None and "reads low" in est["basis"] and low in est["basis"] and any(missing in x for x in est["missing"])
    val = dict(V_V=24.0, I_A=10.0, I_pk_A=12.0, D=0.4, t_i_s=4e-9)
    assert HA.ring_volts(est, 0.002j, 2e-9, val) == (*HA.peak(0.002j, 2e-9, 10.0, 0.4, 4e-9, 12.0)[:2], None)


def _report(V=(12.0, 12.0, 12.0), source="intent", rating=30.0, ring_V=(19.0, 21.0)):
    """The evaluator's report of a cell whose simple ring is ring_V at its typical and its top point."""
    P = {"V": Param("c", "V_V", *V, "V", source, "")}
    if rating:
        P["V_max"] = Param("c", "V_max_V", rating, rating, rating, "V", "part_table", "record")
    s = NS(name="cell:c", kind="cell", pa="Q1.1", pb="C1.1", a="SW", meta=dict(cell="c", bus="VIN", sw="SW", ring=dict(model=None, basis="b", settle="measure")))
    vals = [dict(V_V=v, I_A=1.0, D=0.5, t_i_s=1e-9 / r, **({"V_max_V": rating} if rating else {})) for v, r in zip((V[0], V[2]), ring_V)]
    pr = dict(s=s, Zf=0j, Le=1e-9)
    return EV._ring_report(pr, vals, [HA.ring_volts(None, 0j, 1e-9, v)[0] for v in vals], [0, 0], P, None)


def test_a_known_rating_and_bus_warn():
    rep, hz, notes = _report()
    assert [h["severity"] for h in hz] == ["warn"] and not notes
    assert (rep["share_typ"], rep["share_top"]) == (pytest.approx(31 / 30, abs=1e-4), 1.1) and (rep["V_bus_source"], rep["V_abs_source"]) == ("known", "part_table")
    assert not _report(ring_V=(5.0, 6.0))[1]


def test_an_assumption_alone_is_no_finding_but_names_the_fact():
    rep, hz, notes = _report(V=(12.0, 3.3, 28.0), source="prior", ring_V=(10.0, 10.0))
    assert not hz and rep["V_bus_source"] == "assumed" and len(notes) == 1 and "nets.VIN.V_V" in notes[0] and "1.27 (top)" in notes[0]
    rep, hz, notes = _report(rating=None)
    assert not hz and rep["V_abs_source"] == "assumed" and "cells.c.v_sw_max_V" in notes[0]
    # what holds at the lowest voltage of the assumed range holds whatever the bus is
    _, hz, notes = _report(V=(12.0, 10.0, 28.0), source="prior", ring_V=(21.0, 21.0))
    assert [h["severity"] for h in hz] == ["warn"] and "lowest of the assumed range" in hz[0]["message"] and "state the bus voltage" in hz[0]["message"] and not notes


def test_the_share_of_the_rating_used_is_a_note_without_cost():
    rep, hz, notes = _report(ring_V=(5.0, 18.0))                            # 12 + 18 V: exactly the rating
    assert (rep["share_top"], rep["V_abs"], rep["V_abs_source"], hz) == (1.0, 30.0, "part_table", [])
    assert len(notes) == 1 and "0.57 (typical) and 1.00 (top)" in notes[0] and "no cost up to the rating" in notes[0]
    assert "near the limit: above 85% of it" in notes[0]
    assert "near" not in _report(ring_V=(5.0, 13.0))[2][0]
    # an assumed bus past the rating by itself: no finding, but the whole share and why the price does not hold it
    rep, hz, notes = _report(V=(12.0, 10.0, 36.0), source="prior", ring_V=(5.0, 9.0))
    assert hz == [] and rep["share_top"] == 1.5 and "1.50 (top)" in notes[0] and "the bus alone is 1.20 of the rating; there the price counts the ring only" in notes[0]
    rep, _, notes = _report(rating=None, ring_V=(1.0, 2.0))
    assert rep["V_abs_source"] == "assumed" and "rating (assumed)" in notes[0]


def test_a_what_if_asks_the_same_estimate():
    P, s, *_ = _known()
    c = dict(V_V=24.0, I_A=10.0, I_pk_A=12.0, D=0.4, t_i_s=3e-9, t_off_s=P["t_i"].typ, t_on_s=P["t_on"].typ)
    w = 2 * math.pi * 1e8
    ob = dict(ring=dict(model=copy.deepcopy(s.meta["ring"]["model"])), transfer=dict(fund=dict(z=[0.001, 0.002]), edge=dict(z=[0.0, 2e-9 * w], f_Hz=1e8)))
    ob["values"] = [HA.ring_volts(ob["ring"], 0.001 + 0.002j, 2e-9, c)[0]]
    assert AD._reproduces(ob, [c])
    assert AD.peak_values(ob, [c], ze=1j * 1e-9 * w)[0] < ob["values"][0]
    assert AD.peak_values(ob, [c], pin=("t_i_s", 50e-9))[0] < ob["values"][0]
    assert 0.5 < AD._edge_share(ob, [c]) <= 1


def test_the_library_gives_the_new_estimate_for_common_half_bridges():
    drv = board.record("LM5107", ("gate_driver",), commutation.outputs)
    for n in ("CSD18540Q5B", "IRF8721PBF", "IRF3205PBF"):
        r = board.record(n, ("mosfet",))
        m, basis = ring.model(r, r, drv, volts=10.0)
        assert m, basis
        assert 0 < ring.ring(m, 12.0, 3e-9, 5.0, 6.0, 1e9, 5e-9)["volts"] < 60
