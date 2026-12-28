# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""How long a MOSFET takes to switch, from its record and its driver's (haslam.parts.commutation)."""
import numpy as np
import pytest

from haslam.parts import board as B
from haslam.parts import commutation as C


def _fet(polarity="N", package="VSON-8", **kw):
    rows = dict(vgs_th_V=(2.0, ""), vgs_plateau_V=(3.0, ""), ciss_pF=(1000.0, ""), qgs_nC=(4.0, "VGS = 10 V, ID = 10 A"), qgd_nC=(3.0, ""),
                rg_ohm=(1.0, ""), ls_model_nH=(0.5, ""), tf_ns=(8.0, "RL = 1 ohm, RG = 3 ohm, VGS = 10 V"))
    rows.update(kw)
    return {"class": "mosfet", "mpn": "FET", "polarity": polarity, "package": {"name": package},
            "params": {k: v if isinstance(v, dict) else dict(typ=v[0], cond=v[1]) for k, v in rows.items() if v}}


def _driver(down=2.0, up=6.0, supply=10.0, **kw):
    kw = dict(gate_pulldown_ohm=down, gate_pullup_ohm=up, vcc_V=supply, **kw)
    return {"class": "controller", "mpn": "DRV", "params": {k: dict(typ=v) for k, v in kw.items()}}


def _parts(fet, drv, amps, ohm=(0.0, 0.0), **kw):
    """The four times ((current, voltage) at turn-off, the same at turn-on) by the square law."""
    return C.driven(C.gate(fet), C.outputs(drv), amps, ohm, **kw)[1]


def test_both_edges_follow_from_charge_resistance_and_source_inductance():
    # at the sheet's own current: Q2 = Ciss (Vpl - Vth) = 1 nC, Qgd = 3 nC, 0.5 nH x 10 A; 2 + 1 ohm down, 6 + 1 ohm up from 10 V
    off, on = _parts(_fet(), _driver(), 10.0)
    assert off == pytest.approx(((3e-9 + 5e-9) / 2.5, 3 * 3e-9 / 3.0))
    assert on == pytest.approx(((7e-9 + 5e-9) / (10 - 2.5), 7 * 3e-9 / (10 - 3.0)))
    e = C.commutate(_fet(), _driver(), 10.0)
    assert e.known and e.off == pytest.approx((off[0],) * 3) and e.on == pytest.approx((on[0],) * 3) and e.overlap.typ == pytest.approx(sum(off) + sum(on))
    assert e.voltage.typ == pytest.approx(off[1] + on[1])
    # a resistor in one direction only slows that edge
    e = C.commutate(_fet(), _driver(), 10.0, (50.0, 0.0))
    assert e.off.typ == pytest.approx(off[0]) and e.on.typ > 5 * on[0] and "50 ohm at turn-on, 0 ohm at turn-off" in e.basis
    # a driver that gives 0.2 A takes at least each charge over it
    assert _parts(_fet(), _driver(gate_sink_A=0.2), 10.0)[0] == pytest.approx((5e-9, 15e-9))


def test_the_boards_supply_comes_before_the_sheets_and_one_below_the_plateau_gives_no_turn_on():
    at = lambda **kw: C.commutate(_fet(), _driver(), 10.0, (0.0, 0.0), **kw)      # noqa: E731
    assert at(volts=5.0).overlap.typ > at().overlap.typ and "5 V supply on the board" in at(volts=5.0).basis and "10 V supply, its sheet's" in at().basis
    assert "no turn-on time" in at(volts=2.5).basis and at(volts=2.5).on.typ == pytest.approx(_parts(_fet(), _driver(), 10.0)[0][0])


def test_away_from_the_test_current_the_two_channel_limits_are_the_interval():
    t = C.commutate(_fet(), _driver(), 2.5, (1e3, 0.0)).off
    long, short = ((3.0 * x * 1e-9 + 0.5e-9 * 2.5) / (2.0 + x / 2) for x in (0.5, 0.25))
    assert (t.lo, t.hi) == pytest.approx((short, long)) and t.typ == pytest.approx((long * short) ** 0.5)


def test_equal_fets_side_by_side_take_the_time_of_one_at_its_share_with_n_charges_on_the_driver():
    assert _parts(_fet(), _driver(), 20.0, n=2)[0] == pytest.approx((((2.0 + 1.0 / 2) * 2e-9 + 0.5e-9 * 10.0) / 2.5, 2.5 * 6e-9 / 3.0))


def test_an_unknown_driver_leaves_the_sheets_times_which_are_voltage_and_current_together():
    e = C.commutate(_fet(tr_ns=(4.0, "")), None, 10.0)
    assert not e.known and e.off.typ == pytest.approx(8e-9 / 0.8 * 1.0 / 4.0) and e.off.lo <= e.off.typ <= e.off.hi
    assert e.on.typ == pytest.approx(4e-9 / 0.8 * 1.0 / 4.0)
    assert e.voltage.typ == pytest.approx(12e-9 / 0.8 * 3.0 / 4.0)
    assert "resistive-load fall time 8 ns and rise time 4 ns" in e.basis and "RG = 3 ohm" in e.basis and "driver's strength is not known" in e.basis


def test_a_gate_resistor_on_the_board_replaces_the_sheets_gate_drive():
    e = C.commutate(_fet(), None, 10.0, (47.0, 47.0))
    assert not e.known and "47 ohm on the board" in e.basis and "resistive-load" not in e.basis
    assert e.off.lo <= e.off.typ <= e.off.hi and e.voltage.typ > 47.0 * 3e-9 / 3.0            # at least the resistor's own share
    u = C.commutate(None, None, 10.0, (47.0, 47.0))
    assert u.overlap.typ > 3 * C.commutate(None, None, 10.0).overlap.typ and "median gate drive" in u.basis


def test_a_p_channel_is_turned_off_by_the_drivers_pull_up():
    n, p = (_parts(_fet(polarity=x), _driver(), 10.0)[0][0] for x in "NP")
    assert p - n == pytest.approx((6.0 - 2.0) * 1e-9 / 2.5)


def test_a_maximum_is_not_read_as_a_typical_charge():
    """IRF3205's sheet prints 35 nC of Qgs as a maximum: read as typical, its plateau lay at 11 V, above the 10 V of its own test."""
    most = _fet(qgs_nC=dict(max=20.0, cond="VGS = 10 V, ID = 10 A"), vgs_plateau_V=None, gfs_S=(20.0, ""))
    g = C.gate(most)
    assert g.how == "Ciss I / gfs" and g.dv == pytest.approx(0.5) and g.q2 == pytest.approx(0.5e-9)
    above = _fet(qgs_nC=(20.0, "VGS = 10 V, ID = 10 A"), vgs_plateau_V=None)
    assert C.gate(above) is None                                        # typical, but the plateau would be at 20 V
    assert C.gate(_fet(vgs_th_V=dict(min=1.0, max=3.0, cond=""))).vth == 2.0
    assert C.gate(_fet(qgd_nC=dict(max=10.0, cond=""))).qgd == pytest.approx(10e-9 * C.typical_share("qgd_nC")) and 0.5 < C.typical_share("qgd_nC") < 1
    for g in C.library_gates():
        test = C._gate_test_volts(next(r for r in C._mosfets() if r["mpn"] == g.mpn))
        assert g.q2 > 0 and (test is None or g.vth + g.dv < test), g.mpn


def test_the_source_inductance_goes_by_the_package():
    at = lambda name, **kw: C.source_inductance(_fet(package=name, **kw))      # noqa: E731
    leaded, how = at("SO-8 (MS-012)", ls_model_nH=None)
    assert leaded == pytest.approx((5 ** 0.5 * 1e-9, 1e-9, 5e-9)) and "with leads" in how and "small a package" not in how
    assert "no value for so small a package" in at("SOT23 (TO-236AB)", ls_model_nH=None)[1]
    leadless, how = at("PowerPAK SO-8 single", ls_model_nH=None)
    assert leadless == C.leadless_ls() and leadless[2] < 1e-9 and "leadless" in how
    assert at("TO-220AB", ls_model_nH=None, ls_nH=(7.5, ""))== (pytest.approx((7.5e-9,) * 3), None)
    e = C.commutate(_fet(package="SO-8", ls_model_nH=None), _driver(), 10.0, (1e3, 0.0))
    assert (e.off.lo, e.off.hi) == pytest.approx(((3e-9 + 10e-9) / 2.5, (3e-9 + 50e-9) / 2.5))


def test_a_model_of_a_package_with_leads_says_nothing_of_their_inductance():
    lead, how = C.source_inductance(_fet(package="TO-263", ls_model_nH=(0.47, "")))
    assert lead == C.source_inductance(_fet(package="TO-263", ls_model_nH=None))[0] and lead[1:] == C.LEADED_LS and "leads" in how
    assert C.source_inductance(_fet(ls_model_nH=(0.47, "")))[0] == pytest.approx((0.47e-9,) * 3)
    assert C.leadless_ls()[2] < 1e-9


def test_a_name_that_fits_several_mosfets_takes_the_range_over_them(monkeypatch):
    slow = _fet(qgd_nC=(6.0, ""))
    lib = {"QX3400A": _fet(), "QX3400B": slow, "QX3400": {**_fet(), "params": {}}, "QX34009": _fet(qgd_nC=(60.0, ""))}
    lib = {k: {**r, "mpn": k} for k, r in lib.items()}
    monkeypatch.setattr(B, "_files", lambda kind: {k: k for k in lib})
    monkeypatch.setattr(B.library, "load", lib.get)
    B.alike.cache_clear()
    # the record of the whole number states no charges: it does not hide those that do, and a longer number is another part
    fits = B.alike("QX3400 SOT-23", ("mosfet",), C.gate)
    assert [r["mpn"] for r in fits] == ["QX3400A", "QX3400B"]
    assert [r["mpn"] for r in B.alike("QX3400B", ("mosfet",), C.gate)] == ["QX3400B"] and B.alike("QX3401", ("mosfet",), C.gate) == ()
    each = [C.commutate(r, _driver(), 10.0) for r in fits]
    e = C.over(each, [r["mpn"] for r in fits])
    assert e.known and "AMBIGUOUS" in e.basis and "QX3400A, QX3400B" in e.basis and C.over(each[:1], ["QX3400A"]) is each[0]
    assert e.overlap.typ == pytest.approx(np.mean([x.overlap.typ for x in each])) and each[0].overlap.typ < e.overlap.typ < each[1].overlap.typ
    assert (e.overlap.lo, e.overlap.hi) == (each[0].overlap.lo, each[1].overlap.hi)
    B.alike.cache_clear()


def test_a_switch_without_a_record_takes_the_librarys_share_of_mosfets():
    t, d = C.commutate(None, None, 10.0), C.commutate(None, _driver(), 10.0)
    each = [C._typ(x)[0] for g in C.library_gates() for x in [C.sheet(g, 10.0)] if x]
    assert not t.known and (t.off.lo, t.off.typ, t.off.hi) == pytest.approx(np.quantile(each, (0.1, 0.5, 0.9))) and str(len(each)) in t.basis
    assert not d.known and "driven by DRV" in d.basis


def test_the_class_range_is_the_records_own():
    """DISCRETE_S: 10-90 % of the library's MOSFETs at their sheets' own test currents. A changed library changes it: set the new
    numbers there."""
    each = [C.together(x[0])[0] for g in C.library_gates() for x in [C.sheet(g, g.amps)] if x]
    assert len(each) > 100 and C.DISCRETE_S == pytest.approx(np.quantile(each, C.SHARE), rel=0.05)


def test_every_reader_of_the_class_range_has_the_same_one():
    from haslam.excite import params as PA
    from haslam.stage import emission, ledger
    assert PA.T_I["discrete"] == emission.T_SW_PRIOR[False] == ledger.PRIORS["t_i_s"]["discrete"] == C.DISCRETE_S
    assert PA.T_I["integrated"] == emission.T_SW_PRIOR[True] == ledger.PRIORS["t_i_s"]["integrated"]


def test_a_small_current_takes_no_less_than_the_drivers_edge_and_weak_inversion():
    g = C.gate(_fet())
    out = {k: v._replace(slew=1e8) for k, v in C.outputs(_driver()).items()}          # 0.1 V/ns
    first = lambda o, amps: C.driven(g, o, amps)[0][0][0]                              # noqa: E731
    assert first(out, 1e-6) == pytest.approx(C.WEAK / C.FULL_SWING / 1e8) == first(out, 1e-4)
    slow = first(C.outputs(_driver()), 1e-6)
    assert slow > 0 and first(C.outputs(_driver()), 1e-5) == pytest.approx(slow, rel=0.01)
    assert first({k: v._replace(slew=1e12) for k, v in out.items()}, 10.0) == first(C.outputs(_driver()), 10.0)       # a fast driver changes nothing
    assert "own output edge is not published" in C.commutate(_fet(), _driver(), 1.0).basis


def test_each_edge_of_the_sheets_times_has_its_own_voltage_over_the_source_inductance():
    # 5 nH x 10 A: 2.5 V (threshold to plateau, halfway) drives the turn-off, 10 V less that the turn-on
    row = C.sheet(C.gate(_fet(ls_model_nH=(5.0, ""), tr_ns=(4.0, ""))), 10.0)[1]
    assert row[0][0] == pytest.approx(50e-9 / 2.5) and row[1][0] == pytest.approx(50e-9 / 7.5)
    for amps, mpn, want in ((9.0, "CSD18540Q5B", 1.31e-9), (0.98, "IRF8721PBF", 0.91e-9)):
        assert np.sqrt(np.prod([r[1][0] for r in C.sheet(C.gate(B.record(mpn, ("mosfet",))), amps)])) == pytest.approx(want, rel=0.01)


def test_the_sheets_times_too_end_at_weak_inversion():
    g = C.gate(_fet(ls_model_nH=(1e-6, "")))
    least = 8e-9 / 0.8 / 4.0 * C.WEAK / C.FULL_SWING / g.dv
    assert [r[0][0] for r in C.sheet(g, 1e-6)] == pytest.approx([least] * 2)
    small = C.sheet(C.gate(B.record("CSD25310Q2", ("mosfet",))), 0.106)
    assert np.sqrt(small[0][0][0] * small[1][0][0]) == pytest.approx(0.35e-9, rel=0.02)
