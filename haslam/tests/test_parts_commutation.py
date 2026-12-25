# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The current's fall at a MOSFET's turn-off, from its record and its driver's (haslam.parts.commutation)."""
import numpy as np
import pytest

from haslam.parts import commutation as C


def _fet(**kw):
    rows = dict(vgs_th_V=(2.0, ""), vgs_plateau_V=(3.0, ""), ciss_pF=(1000.0, ""), qgs_nC=(4.0, "ID = 10 A"), qgd_nC=(3.0, ""), rg_ohm=(1.0, ""),
                ls_model_nH=(0.5, ""), tf_ns=(8.0, "RL = 1 ohm, RG = 3 ohm, VGS = 10 V"))
    rows.update(kw)
    return {"class": "mosfet", "mpn": "FET", "polarity": kw.pop("polarity", "N"),
            "params": {k: dict(typ=v[0], cond=v[1]) for k, v in rows.items() if isinstance(v, tuple)}}


def _driver(down=2.0, up=6.0, **kw):
    return {"class": "controller", "mpn": "DRV", "params": {k: dict(typ=v) for k, v in dict(gate_pulldown_ohm=down, gate_pullup_ohm=up, **kw).items()}}


def test_a_known_driver_empties_the_charge_between_plateau_and_threshold():
    t = C.turn_off(_fet(), _driver(), 10.0)
    # at the sheet's own current: Q2 = Ciss (Vpl - Vth) = 1 nC through 2 + 1 ohm, and 0.5 nH x 10 A, over (2 + 3) / 2 V
    want = (3.0 * 1e-9 + 0.5e-9 * 10.0) / 2.5
    assert t.known and (t.typ, t.lo, t.hi) == pytest.approx((want,) * 3)
    # a resistor on the board adds its R Q2; a driver that gives 0.2 A takes at least Q2 / 0.2 A
    assert C.turn_off(_fet(), _driver(), 10.0, 5.0).typ == pytest.approx(want + 5.0 * 1e-9 / 2.5)
    assert C.turn_off(_fet(), _driver(gate_sink_A=0.2), 10.0).typ == pytest.approx(5e-9)


def test_away_from_the_test_current_the_two_channel_limits_are_the_interval():
    t = C.turn_off(_fet(), _driver(), 2.5)
    long, short = ((3.0 * x * 1e-9 + 0.5e-9 * 2.5) / (2.0 + x / 2) for x in (0.5, 0.25))
    assert (t.lo, t.hi) == pytest.approx((short, long)) and t.typ == pytest.approx((long * short) ** 0.5)


def test_equal_fets_side_by_side_take_the_time_of_one_at_its_share_with_n_charges_on_the_driver():
    t = C.turn_off(_fet(), _driver(), 20.0, n=2)
    assert t.typ == pytest.approx(((2.0 + 1.0 / 2) * 2e-9 + 0.5e-9 * 10.0) / 2.5)


def test_an_unknown_driver_leaves_the_sheets_fall_time_which_is_voltage_and_current_together():
    t = C.turn_off(_fet(), None, 10.0)
    assert not t.known and t.typ == pytest.approx(8e-9 / 0.8 * 1.0 / (1.0 + 3.0)) and t.lo <= t.typ < t.hi
    assert "resistive-load fall time 8 ns" in t.basis and "RG = 3 ohm" in t.basis and "driver's strength is not known" in t.basis


def test_a_gate_resistor_on_the_board_replaces_the_sheets_gate_drive():
    t = C.turn_off(_fet(), None, 10.0, 47.0)
    assert not t.known and "47 ohm on the board" in t.basis and "resistive-load" not in t.basis
    assert t.lo <= t.typ <= t.hi and t.typ > 47.0 * 1e-9 / 2.5              # at least the resistor's own share
    u = C.turn_off(None, None, 10.0, 47.0)
    assert u.typ > 3 * C.turn_off(None, None, 10.0).typ and "median gate drive" in u.basis


def test_a_p_channel_is_turned_off_by_the_drivers_pull_up():
    p = dict(_fet(), polarity="P")
    n, q = C.turn_off(_fet(), _driver(), 10.0), C.turn_off(p, _driver(), 10.0)
    assert q.typ - n.typ == pytest.approx((6.0 - 2.0) * 1e-9 / 2.5)


def test_a_switch_without_a_record_takes_the_librarys_share_of_mosfets():
    t, d = C.turn_off(None, None, 10.0), C.turn_off(None, _driver(), 10.0)
    each = [(a * b) ** 0.5 for g in C.library_gates() for ts in [C.sheet(g, 10.0)] if ts for a, b in [ts]]
    assert not t.known and (t.lo, t.typ, t.hi) == pytest.approx(np.quantile(each, (0.1, 0.5, 0.9))) and str(len(each)) in t.basis
    assert not d.known and "driven by DRV" in d.basis


def test_the_class_range_is_the_records_own():
    """DISCRETE_S: 10-90 % of the library's MOSFETs at their sheets' own test currents. A changed library changes it: set the new
    numbers there."""
    each = [ts[0] for g in C.library_gates() for ts in [C.sheet(g, g.amps)] if ts]
    assert len(each) > 100 and C.DISCRETE_S == pytest.approx(np.quantile(each, C.SHARE), rel=0.05)


def test_every_reader_of_the_class_range_has_the_same_one():
    from haslam.excite import params as PA
    from haslam.stage import emission, ledger
    assert PA.T_I["discrete"] == emission.T_SW_PRIOR[False] == ledger.PRIORS["t_i_s"]["discrete"] == C.DISCRETE_S
    assert PA.T_I["integrated"] == emission.T_SW_PRIOR[True] == ledger.PRIORS["t_i_s"]["integrated"]
