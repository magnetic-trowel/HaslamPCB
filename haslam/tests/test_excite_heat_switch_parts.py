# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""A cell's switch losses heat its external switch FETs, not the controller that drives them (obd-solar's CN3767 and
its PFET Q202: the 10-pin controller read 1.36 W). Adapted from 7db04632 (fix/em-bridge-ends-2611)."""
from types import SimpleNamespace

import pytest

from haslam.excite import dc as DC
from haslam.excite import heat as H
from haslam.excite.beliefs import Param


def _plan(cell, stated):
    pl = DC.Plan()
    pl.volts = {"VIN": 16.5, "OUT": 13.5}
    f = dict(kind="cell", cell=cell, ref="U1")
    if stated:
        f["eta"] = Param("dc:U1", "eta", 0.9, 0.85, 0.92, "", "intent", "t")
    pl.feeds = {"OUT": f}
    pl.loads = []
    return pl


BD = SimpleNamespace(part_kind={}, circuit=SimpleNamespace(elems=[]), net_of={})
CV = {"cell:c": {"I_A": 0.6, "D": 0.82, "V_V": 16.5, "t_i_s": 5e-9, "t_v_s": 5e-9, "f_sw_Hz": 3e5}}


def _cell(**kw):
    return dict(dict(id="c", cls="buck", src="cell:c", vin="VIN", vout="OUT", sw="SW", ctrl="U1", rect="D1", high="Q1",
                     low=None, parts=set()), **kw)


@pytest.mark.parametrize("stated", [False, True])
def test_an_external_switch_fet_takes_the_switch_loss_not_the_controller(stated):
    heat = H.part_heat(BD, _plan(_cell(), stated), CV, {}, {})
    assert heat.get("Q1", 0) > 0 and heat.get("D1", 0) > 0 and heat.get("U1", 0.0) == 0.0


def test_both_fets_external_conduction_by_duty_switching_at_the_main_switch():
    cell = _cell(rect=None, low="Q2")
    ts = {}
    heat = H.part_heat(BD, _plan(cell, False), CV, {}, {}, tsens=ts)
    ron = H.R_ON[1]
    cond = 0.6 ** 2 * ron
    assert heat["Q2"] == pytest.approx(0.18 * cond)                       # the synchronous FET: its conduction only
    assert heat["Q1"] == pytest.approx(0.82 * cond + H.switching_loss(16.5, 0.6, CV["cell:c"]))
    assert heat.get("U1", 0.0) == 0.0
    # R_on(T) follows the FET that conducts
    assert set(ts) == {"Q1", "Q2"} and ts["Q2"][0][0] == pytest.approx(0.18 * cond)


def test_a_stated_efficiency_splits_by_on_time():
    heat = H.part_heat(BD, _plan(_cell(rect=None, low="Q2"), True), CV, {}, {})
    assert heat["Q1"] / heat["Q2"] == pytest.approx(0.82 / 0.18) and heat.get("U1", 0.0) == 0.0


def test_an_integrated_switch_stays_at_the_controller():
    heat = H.part_heat(BD, _plan(_cell(high=None), False), CV, {}, {})
    assert heat["U1"] > 0 and "Q1" not in heat


def test_a_floating_output_needs_no_volts_to_ground():
    pl = _plan(_cell(high=None), False)
    known = H.part_heat(BD, pl, CV, {}, {})
    del pl.volts["OUT"]
    assert H.part_heat(BD, pl, CV, {}, {}) == known
    assert H.switch_parts(_cell(high="U1", rect=None, low="U1"), 0.5) == [("U1", 1.0, True)]


def test_a_four_switch_stage_heats_the_two_fets_in_the_inductors_path():
    c = _cell(rect=None, low="Q2", ext={"in_high": "Q5", "in_low": "Q6", "out_high": "Q7", "out_low": "Q8"})
    assert H.switch_parts(c, 0.4) == [("Q5", 0.2, True), ("Q6", 0.3, False), ("Q7", 0.5, False)]
    assert H.switch_parts(c, 0.4, boosting=True) == [("Q5", 0.5, False), ("Q8", 0.2, True), ("Q7", 0.3, False)]


def test_four_switch_heat_evidence_tracks_active_leg_and_two_channels():
    import json
    cell = _cell(cls="buckboost", src2="cell:b", rect=None, high=None)
    pl = _plan(cell, False)
    for vin, active, volts, freq in [(18., "cell:c", 18., 300000.), (10., "cell:b", 13.5, 600000.)]:
        pl.volts["VIN"] = vin
        cv = {key: dict(I_A=2., V_V=v, R_on_ohm=.03, f_sw_Hz=f, C_sw_F=1e-10, t_i_s=2e-9)
              for key, v, f in [("cell:c", vin, 300000.), ("cell:b", 13.5, 600000.)]}
        rows = []
        result = H.part_heat(BD, pl, cv, {}, {}, evidence=rows)
        row, = json.loads(json.dumps(rows))
        assert row["active_source"] == active
        assert row["scale"] == 1
        assert row["raw_conduction_W"] == pytest.approx(.24)
        switching = (volts * 2 * 2e-9 + volts**2 * 1e-10) * freq
        assert result == row["allocated_W"] == {"U1": pytest.approx(.24 + switching)}


def test_heat_evidence_distinguishes_idle_efficiency_and_prior_cap():
    rows = []
    pl = _plan(_cell(), True)
    H.part_heat(BD, pl, {"cell:c": {"I_q_A": .001}}, {}, {}, evidence=rows)
    H.part_heat(BD, pl, CV, {}, {}, evidence=rows)
    H.part_heat(BD, _plan(_cell(), False), {"cell:c": dict(CV["cell:c"], C_sw_F=1e-6)}, {}, {}, evidence=rows)
    idle, stated, capped = rows
    assert idle["allocated_W"] == {"U1": pytest.approx(.0165)}
    assert stated["allocated_W"]["Q1"] + stated["rectifier_W"] == pytest.approx(.9)
    assert capped["scale"] < 1
    assert capped["allocated_W"]["Q1"] == pytest.approx(capped["cap_W"])                       # what is assumed is held to the cap,
    assert capped["rectifier_W"] == capped["raw_rectifier_W"] > 0                              # the diode's V_f I is not


def test_sustained_load_corner_applies_rail_share_and_keeps_other_parameters():
    plan = DC.Plan()
    key = ("dc:U2@OUT", "I_A")
    plan.params = [Param(*key, 0.3, 0.1, 1.0, "A", "intent", "test")]
    plan.loads = [dict(ref="U2", key=key, part_share=0.5)]
    nominal = {key: 0.3, ("ambient", "T_C"): 40}
    facts = {"parts": {"U2": {"I_sustained_A": 1.5}}}
    assert H.sustained_load_corner(BD, plan, facts, nominal) == {**nominal, key: 0.75}
    assert nominal[key] == 0.3
