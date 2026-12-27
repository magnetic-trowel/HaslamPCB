# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace
import pytest
from haslam.excite import params
from haslam.excite.beliefs import Ledger
from haslam.intent import facts
from haslam.physics import converter as cv


def brief():
    nets = {"VIN":{"volts":12.6},"OUT":{"volts":12.},"VIN2":{"volts":5.},"OUT2":{"volts":18.}}
    parts = {"ic":{"ref":"U1","value":"fixture"},"fet":{"ref":"Q1","value":"fixture"}}
    structures = []
    for coil,suffix in (("L1",""),("L2","2")):
        for kind,net in (("buck","VIN"),("boost","OUT")):
            structures.append({"id":f"cell:{kind}:{coil}","class":kind,"kind":"commutation_cell",
                "rail":net+suffix,"controller":"ic","inductor":coil,"integrated_switches":True,
                "topology":"buck_boost_4switch","excite":{"I":1.,"f_sw_Hz":1e6}})
    return dict(nets=nets,parts=parts,structures=structures)


def excite(b,idx,op,parts=None):
    st = b["structures"][idx]
    s = SimpleNamespace(name=st["id"],meta={"cell":st["id"],"cls":st["class"],"bus":st["rail"]})
    intent = dict(cells={st["id"]:op},parts=parts or {},nets={"OUT":{"eta":.92},"OUT2":{"eta":.85}})
    return params.cell(Ledger(),s,b,None,intent,"fixture")


def test_common_transition_duty_also_with_explicit_current():
    b = brief()
    for idx in (0,1):
        for op in ({"I_switch_A":.74},{"I_A":.74},{"I_out_A":.74}):
            p = excite(b,idx,op)
            assert p["D"].typ==pytest.approx(12/(12+12.6*.92))
            assert "equal-duty screening" in p["D"].basis
            if "I_out_A" not in op:
                assert p["I"].typ==.74
    assert excite(b,1,{"I_A":1.,"V_in_V":11.,"V_out_V":11.,"eta":.9})["D"].typ==pytest.approx(1/1.9)


def test_second_winding_never_uses_first_channel():
    b = brief()
    p = excite(b,3,{"I_out_A":1.})
    assert p["I"].typ==pytest.approx(18/(5*.85))
    assert p["D"].typ==pytest.approx(1-5*.85/18)
    assert excite(b,2,{"I_out_A":1.})["D"].typ==0
    st = b["structures"][3]
    updated = facts.apply(b,dict(cells={st["id"]:{"I_out_A":1.}},nets={"OUT2":{"eta":.85}}))
    assert updated["structures"][3]["excite"]["I"]==pytest.approx(p["I"].typ)
    del b["structures"][2]
    assert facts.four_switch_rails(st,b["structures"])==(None,"OUT2")


def test_transition_envelope_includes_mode_boundaries():
    for leg in ("buck","boost"):
        (typ,lo,hi),_ = params._paired_duty(leg,(12,5,20),(12,12,12),(.9,.85,.95))
        assert lo<=typ<=hi
        for j in range(50,201):
            for e in (.85,.9,.95):
                assert lo<=cv.duty("buck_boost_4switch",j/10,12,e,leg)<=hi


def test_discrete_device_and_explicit_edge_evidence():
    b = brief()
    st = b["structures"][0]
    st.update(integrated_switches=False,switches={"high":"fet"})
    t = excite(b,0,{"I_A":1.})["t_i"]
    assert (t.lo,t.hi)==params.T_I["discrete"] and t.source=="prior"
    facts = {"Q1":{"R_on_ohm":.075,"t_i_s":8e-9}}
    p = excite(b,0,{"I_A":1.},facts)
    assert p["R_on"].typ==.075 and p["R_on"].source=="intent"
    assert p["t_i"].typ==8e-9
    assert excite(b,0,{"I_A":1.,"t_i_s":5e-9},facts)["t_i"].typ==5e-9
    assert excite(b,1,{"I_A":1.},facts)["t_i"].hi==params.T_I["integrated"][1]


def test_switch_current_override_in_brief_and_excitation():
    b = brief()
    st = b["structures"][1]
    op = {"I_A":.8,"I_switch_A":.24,"I_out_A":.5}
    b["nets"]["VIN"]["volts_assumed"] = {"source":"prior"}
    facts.apply(b,dict(cells={st["id"]:op},nets={"VIN":{"V_V":12.6}}))
    assert st["excite"]["I"]==.24
    assert "volts_assumed" not in b["nets"]["VIN"]
    assert excite(b,1,op)["I"].typ==.24


def test_boost_main_and_synchronous_switch_are_distinct():
    b = brief()
    b["parts"]["sync"]={"ref":"Q2","value":"fixture"}
    st = b["structures"][1]
    st.update(integrated_switches=False,switches={"low":"fet","high":"sync"})
    device = {"Q1":{"R_on_ohm":.05},"Q2":{"R_on_ohm":.025}}
    p = excite(b,1,{"I_A":.3},device)
    assert p["R_on"].typ==.05 and p["R_sync"].typ==.025
    st["switches"]["rectifier"]="sync"
    assert "R_sync" not in excite(b,1,{"I_A":.3},device)
