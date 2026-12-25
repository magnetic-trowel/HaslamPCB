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
    assert H.switch_parts(_cell(high="U1", rect=None, low="U1"), 0.5) == [("U1", 1.0, True)]


def test_a_4_switch_stage_with_external_fets_heats_the_fets_that_conduct():
    ext = dict(in_high="Q1", in_low="Q2", out_high="Q3", out_low="Q4", shunt=None)
    cell = _cell(cls="buckboost", rect=None, low="Q2", ext=ext, src2="cell:o")
    ron = {("heat:Q1", "R_on_ohm"): 0.01, ("heat:Q2", "R_on_ohm"): 0.02, ("heat:Q3", "R_on_ohm"): 0.03, ("heat:Q4", "R_on_ohm"): 0.04}
    sw = H.switching_loss(16.5, 0.6, CV["cell:c"])
    heat = H.part_heat(BD, _plan(cell, False), CV, ron, {})             # 16.5 V to 13.5 V: bucking, Q3 stays on
    assert heat == pytest.approx({"Q1": 0.36 * 0.01 * 0.82 + sw, "Q2": 0.36 * 0.02 * 0.18, "Q3": 0.36 * 0.03})
    up = _plan(cell, False)
    up.volts = {"VIN": 9.0, "OUT": 13.5}
    cv = dict(CV, **{"cell:o": dict(CV["cell:c"], D=0.4, V_V=13.5)})
    heat = H.part_heat(BD, up, cv, ron, {})                             # boosting: Q1 stays on, the output leg switches
    assert heat == pytest.approx({"Q1": 0.36 * 0.01, "Q4": 0.36 * 0.04 * 0.4 + H.switching_loss(13.5, 0.6, cv["cell:o"]), "Q3": 0.36 * 0.03 * 0.6})
    assert H.switch_parts(_cell(cls="buckboost", rect=None, high="U1", low="U1"), 0.5) == [("U1", 2.0, True)]


def test_sustained_load_corner_applies_rail_share_and_keeps_other_parameters():
    plan = DC.Plan()
    key = ("dc:U2@OUT", "I_A")
    plan.params = [Param(*key, 0.3, 0.1, 1.0, "A", "intent", "test")]
    plan.loads = [dict(ref="U2", key=key, part_share=0.5)]
    nominal = {key: 0.3, ("ambient", "T_C"): 40}
    facts = {"parts": {"U2": {"I_sustained_A": 1.5}}}
    assert H.sustained_load_corner(BD, plan, facts, nominal) == {**nominal, key: 0.75}
    assert nominal[key] == 0.3
