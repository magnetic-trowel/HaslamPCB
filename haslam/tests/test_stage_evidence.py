# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace
import pytest
from haslam.stage import dispatch, evidence


@ pytest.fixture
def converter(monkeypatch):
    legs=["cell:buck:U1","cell:boost:U1"]
    cell=dict(cell="cell:buck_boost_4switch:U1",leg_ids=legs,roles={"controller":["U1"]})
    monkeypatch.setattr(dispatch,"recognize",lambda board:[cell])
    identity=dict(ref="U1",value="test",footprint="QFN")
    board=SimpleNamespace(footprints=[SimpleNamespace(ref="U1",value="test",lib_id="QFN")])
    def item(key):
        f=dict(typ=2.,lo=1.,hi=3.,unit=evidence.UNITS[key],source="fixture",conditions="synthetic")
        return dict(**identity,facts={key:f})
    return board,cell,item


def test_common_clock_and_separate_devices(converter):
    b,c,item=converter
    a,z=c["leg_ids"]
    doc={c["cell"]:item("f_sw_Hz"),a:item("R_on_ohm"),z:item("R_sync_ohm")}
    facts=evidence.bind(b,doc)
    assert set(facts)=={a,z}
    assert set(facts[a])=={"f_sw_Hz","r_on_ohm"}
    assert set(facts[z])=={"f_sw_Hz","r_sync_ohm"}
    rows=[dict(item(k)["facts"][k],name=k,subject=s,basis=f"bound {k} fixture | synthetic")
          for s,k in ((a,"R_on_ohm"),(z,"R_sync_ohm"),(a,"f_sw_Hz"),(z,"f_sw_Hz"))]
    rows.append(dict(subject=z,name="I_A",typ=1.,source="intent"))
    assert evidence.receipt({"ledger":rows},facts)["operating"][z]["I_A"]["typ"]==1.
    rows.pop(-2)
    with pytest.raises(ValueError,match="unused"):
        evidence.receipt({"ledger":rows},facts)


def test_reject_unscoped_device_overlap_and_incomplete_pair(converter):
    b,c,item=converter
    with pytest.raises(ValueError,match="clock"):
        evidence.bind(b,{c["cell"]:item("C_sw_F")})
    with pytest.raises(ValueError,match="overlapping"):
        evidence.bind(b,{c["cell"]:item("f_sw_Hz"),c["leg_ids"][1]:item("f_sw_Hz")})
    c["reason"]="incomplete"
    with pytest.raises(ValueError,match="clock"):
        evidence.bind(b,{c["cell"]:item("f_sw_Hz")})


def test_thermal_prior_is_visible_but_not_controller_evidence():
    row=dict(subject="heat:U3",name="R_on_ohm",basis="class interval",source="prior",unit="ohm")
    result=evidence.receipt({"ledger":[row]},None)
    assert result["devices"]["heat:U3"]["R_on_ohm"]==row
    assert result["requests"]["heat:U3"]["R_on_ohm"]==["ohm","class interval"]
    assert result["controllers"]=={}
