# SPDX-License-Identifier: GPL-3.0-or-later
"""Thermal sensitivity and sign diagnostics cannot fill a missing primary measurement."""
from copy import deepcopy

import pytest

from effects12 import bind,inspect_pair,summarize
from test_evidence12 import row


def sensitivity(r,x=1):
    temp={"low":x,"high":x,"median":x}
    item={k:r[k] for k in ("arm","board","seed","id","job","strict","chosen")}
    item.update(artifact=r["artifact_sha"],scopes={
        name:dict(pitches=v["probe_mm"],original_thermal=v["axes"].get("thermal_rise_K"),
                  original_complete=v["complete"],original_missing=v["missing"],secondary=temp)
        for name,v in r["measurements"].items()})
    return dict(primary="p",precedence="supplemental only",fieldplan="f",records=[item])


def test_missing_not_filled_by_area_check():
    a,b=row("hybrid",thermal=False),row(value=2)
    b["job"]="K"
    a["inventory"]=b["inventory"]={}
    ba=bind(dict(manifest="p",fieldplan="f",records=[a]),sensitivity(a))
    bb=bind(dict(manifest="p",fieldplan="f",records=[b]),sensitivity(b,2))
    z,values=inspect_pair(a,b,"nominal",dict(**ba,**bb))
    assert z==dict(complete="held",evidence="electrical-only",secondary="left-dominates",
                   via=[0,0],plan_area_mm2=[0,0],floating_islands=[0,0])
    assert values["source_F/rail"][1]=="unavailable"
    report=summarize([(z,values)])
    assert report["directions"]["thermal_rise_K"]=={"unavailable":1}
    assert report["directions"]["cut_cell_K"]=={"lower":1}
    assert "thermal_rise_K" not in a["measurements"]["nominal"]["axes"]


def test_reject_unbound_heat_or_grid():
    r=row()
    block=dict(manifest="p",fieldplan="f",records=[r])
    for k,v in (("primary","x"),("fieldplan","x"),("precedence","primary"),("records",[])):
        with pytest.raises(ValueError):
            bind(block,{**sensitivity(r),k:v})
    for k,v in (("pitches",[.1,.2]),("original_missing",["thermal"]),
                ("secondary",dict(low=2.,high=3.,median=4.))):
        alternate=deepcopy(sensitivity(r))
        alternate["records"][0]["scopes"]["nominal"][k]=v
        with pytest.raises(ValueError):
            bind(block,alternate)


def test_unchanged_input_and_unqualified_case_are_not_effects():
    a,b=row("hybrid"),row()
    z,values=inspect_pair(a,b,"nominal",{})
    assert not values and z["evidence"]=="same-artifact"
    b["strict"]=False
    z,values=inspect_pair(a,b,"nominal",{})
    assert not values and z["evidence"]=="held"
