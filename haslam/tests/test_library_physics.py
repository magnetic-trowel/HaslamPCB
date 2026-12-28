# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Small independent controls for the real-board replay."""
from types import SimpleNamespace as Obj

import pytest
from haslam.excite import heat, models, sources
from haslam.excite.beliefs import lookup
from haslam.physics.coverage import host_plan


def test_bridge_leg_identity_and_facts():
    row = dict(kind="commutation_cell", id="half_bridge:U1.B1", sw="B",
               bridge=dict(type="integrated", sw_nets=["A","B","A"]))
    sid = row["id"]
    facts = {"cells":{sid:{"I_A":1,"f_sw_Hz":10000},sid+":leg2":{"I_A":2}}}
    brief, intent = sources.resolved_legs({"structures":[row]}, facts)
    assert [x["sw"] for x in brief["structures"]] == ["B","A"]
    assert intent["cells"][sid+":leg2"] == {"I_A":2,"f_sw_Hz":10000}
    assert sources.resolved_legs(brief,intent) == (brief,intent)
    assert "bridge_leg" not in row and "f_sw_Hz" not in facts["cells"][sid+":leg2"]


def test_missing_output_even_when_recognizer_drops_group():
    for pin in ("AO2","BO1","OUTA1","OUT2"):
        board = Obj(footprints=[Obj(ref="U1",pads=[Obj(pinfunction=pin,net="motor")])])
        brief = {"parts":{"id":{"ref":"U1","kind":"ic","subtype":"motor_driver"}}}
        plan = host_plan(board,brief,{},[],[],None,7)
        assert ["unresolved_switch","@".join(("U1","motor"))] in plan["required"]


def test_bridge_counts_one_path_per_winding():
    plan = Obj(bridge_legs={x:("U1","VM") for x in "abcd"},loads=[],feeds={})
    cv = {k:dict(I_A=i,R_path_ohm=.4) for k,i in zip("abcd",[1,1,2,2])}
    losses = {}
    watts = heat.part_heat(Obj(),plan,cv,{}, {},losses=losses)
    assert watts["U1"] == pytest.approx(.4*(1**2+2**2))
    assert losses == watts


def test_winding_priority_and_replacement():
    d = models.inductor_dcr(4.7e-6,"XFL4020-472MEC")
    assert (d["DCR"],d["hi"]) == (.0522,.0574)
    # The complete record now supplies a typical value as well as the
    # maximum previously available through the scalar supplement.
    winding = models.inductor_dcr(2.2e-6, "DFE201612E-2R2M=P2")
    assert (winding["DCR"], winding["hi"]) == (.097, .116)
    bd = Obj(circuit=Obj(elems=[Obj(name="C1"),Obj(name="L1",kind="L")]),inductors={})
    assert not models.set_inductor_dcr(bd,"L2",d)
    assert models.set_inductor_dcr(bd,"L1",d)
    assert models.set_inductor_dcr(bd,"L1",dict(DCR=.01,source="intent"))
    assert bd.inductors["L1"]["DCR"] == .01


def test_device_specific_operating_points():
    assert lookup("TPS565201DDCR")["f_sw_Hz"][0] == 500000
    assert "f_sw_Hz" not in lookup("TPS613222A")
    # the record: active at the fastest clock of its table, 20 MHz at 5 V, as for the other tinyAVR parts; 10 MHz at 3 V (2.4 mA) lies in its range
    typ, lo, hi, _ = lookup("ATtiny804-SS")["I_supply_A"]
    assert typ == .0078 and lo < .0024 < hi
    assert lookup("DRV8837DSGR")["r_path_ohm"][0] == .28


def test_pinned_library_parts_and_operating_parameters():
    """Keep published lookup data reproducible without downloading the boards."""
    import json
    from pathlib import Path
    from haslam.circuit.values import inductance
    engine = Path(__file__).resolve().parents[2]
    evidence = json.loads((engine/"docs/research/physics/m19n4-evidence.json").read_text())
    assert len(evidence) == 12
    for board in evidence.values():
        for ref,mpn in board["parts"].items():
            if not (ref.startswith("L") and inductance(mpn) is not None):
                assert lookup(mpn), mpn
        for param in board["models"]:
            if param["parameter"] in {"R_path_ohm","R_sync_ohm","R_on_ohm","f_sw_Hz"}:
                ref = param["subject"].split(":")[2 if param["subject"].startswith("cell:") else 1]
                key = param["parameter"].replace("R_", "r_")
                mpn = board["parts"][ref]
                typ, lo, hi, source = lookup(mpn)[key]
                # The archived two-point spans used a geometric center. The
                # reviewed TI record now gives explicit typicals in kHz and mΩ.
                if mpn == "TPS5430DDA" and key in {"f_sw_Hz", "r_on_ohm"}:
                    assert param["typ"] == pytest.approx((lo * hi)**.5)
                    assert "TPS5430DDAR" in source
                    assert typ == (500e3 if key == "f_sw_Hz" else 100e-3)
                else:
                    assert typ == pytest.approx(param["typ"])


def test_terminal_currents_follow_connectivity():
    from haslam.excite.dc import terminal_bias
    table = {"I_pin_A_A":(1,.8,1.2,"a"),"I_pin_B_A":(2,1,3,"b")}
    pads = [(1,"X","","A"),(2,"X","","A"),(3,"X","","b"),(4,"Y","","sense")]
    assert terminal_bias(table,pads,"X") == ((3,1.8,4.2,"a + b"),True)
    assert terminal_bias(table,pads,"Y") == (None,True)
    assert terminal_bias(table,[],"X") == (None,False)
