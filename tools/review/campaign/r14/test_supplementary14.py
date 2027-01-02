# SPDX-License-Identifier: GPL-3.0-or-later
"""Adversarial evidence cases for the R14 supplementary studies."""
from itertools import product

import pytest

from common_audit14 import answer,compare_fv,intervals
from allocation14 import compare as compare_limits
from registration14 import supports
from report14 import decision_counts
from showcase14 import render


def fv(value,contacts=("land","wall"),overlay=(False,True)):
    x=dict(complete=True,grid=[.125,.1625],terminals=["p","q","s","t"],
           versions=["DC","FV","ports"],net="ground")
    x["samples"]=[
        dict(contact=c,phase=p,pitch_mm=g,overlay=o,forward_uohm=value,
             reverse_uohm=value,kcl=0.,energy=0.,residual_uohm=0.)
        for c,p,g,o in product(contacts,[(0,0),(.5,.5)],x["grid"],overlay)
    ]
    return x


def test_no_model_voting_or_signed_minimum():
    x=fv(-1)
    y=fv(2)
    assert compare_fv(x,y)=="lower"
    assert compare_fv(y,x)=="higher"
    assert set(v[-1] for v in intervals(x).values())=={8}
    # A single reverse excitation, overlay and registration overlap.
    x["samples"][-1]["reverse_uohm"]=-2
    assert compare_fv(x,y)=="mixed"
    assert answer("lower","mixed")=="mixed"
    x["samples"][-1]["reverse_uohm"]=.09
    assert compare_fv(x,y)=="missing"
    assert answer("lower","missing")=="missing"
    assert answer("higher","lower")=="opposite"


def test_missing_contact_overlay_or_source():
    x=fv(1)
    assert compare_fv(x,fv(2,contacts=("land",)))=="missing"
    assert compare_fv(x,fv(2,overlay=(False,)))=="missing"
    for key,value in (("complete",False),("net","shield"),("versions",["v"]),
                      ("terminals",["p","q","t","s"]),("grid",[.125,.1626])):
        assert compare_fv(x,{**fv(2),key:value})=="missing"


@ pytest.mark.parametrize("defect",["missing","duplicate","nonfinite"])
def test_refuse_incomplete_sample_product(defect):
    y=fv(2)
    samples=y["samples"]
    if defect=="missing":
        samples.pop()
    elif defect=="duplicate":
        samples[-1]=dict(samples[0])
    else:
        samples[0]["reverse_uohm"]=float("nan")
    with pytest.raises((ArithmeticError,ValueError)):
        compare_fv(fv(1),y)


def test_previous_layout_equality_and_rank_swap():
    def pair(a,b):
        return dict(low=a,high=a+1,ref_low=b,ref_high=b+1)
    assert compare_limits(pair(1,2),pair(2,3))["comparison"]=="neither"
    assert compare_limits(pair(1,2),pair(3,3))["comparison"]=="screen only"
    assert compare_limits(pair(1,5),pair(3,2))["comparison"]=="opposite"


def test_no_generated_grid_for_original_or_unbound_heat():
    from pathlib import Path
    for arms,fields in [(["raw","human"],["loss"]),(["fit","retry"],["aux"])]:
        with pytest.raises(ValueError):
            render(Path("both-boards"),1,arms,fields,"example",generated_support=True)
    with pytest.raises(ValueError):
        decision_counts([{"outcome":"unreported"}],"outcome",["same","lower"])


def test_registration_diagnostic_cannot_ignore_an_electrode():
    origin=[[0,0],[0,0],[.5,.5]]
    saved=dict(pitch_mm=[2.,1.,1.],origin_mm=origin,axes={"source_pF":[[1,1],[1,1]]})
    screen=dict(charge=dict(order=["x","y"],sources={"v":saved}))
    series=[dict(pitch_mm=h,level=i,label=lab,origin=origin[i],invalid=[],
                 values={"source_pF":[1],"victim_pF/a":[.03,.03],"world_pF":[.1]})
            for i,h in enumerate(saved["pitch_mm"]) for lab in ["x","y"]]
    series.sort(key=lambda r:r["level"])
    solved=dict(table=series,net="v",method="released")
    spec=dict(net="v",victims=["a"])
    assert supports(solved,screen,spec)[0]=="available"
    with pytest.raises(ValueError):
        supports({**solved,"table":list(reversed(series))},screen,spec)
    series[2]["invalid"].append("world_pF")
    assert supports(solved,screen,spec)==("electrode",{})
    series[0]["origin"]=[1,0]
    with pytest.raises(ValueError):
        supports(solved,screen,spec)
