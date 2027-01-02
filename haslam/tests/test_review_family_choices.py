# SPDX-License-Identifier: GPL-3.0-or-later
from itertools import permutations

import pytest

from haslam.review.families import choices, dc_bands


def test_intervals_protect_unresolved_and_explain_trade():
    bands=dict(loss=dict(a=[1,2],b=[3,4],c=[1,1.1],d=[8,9]),
               pickup=dict(a=[4,5],b=[1,2],c=[6,7],d=[8,10]))
    for order in permutations("abcd"):
        data={k:{n:v[n] for n in order} for k,v in bands.items()}
        out=choices(data,"a",True)
        assert out["frontier"]==["a","b","c"]
        assert out["diagnostic_only"] and out["inspect"]["layout"]=="a"
        assert out["alternatives"]==[dict(layout="b",against="a",lower=["pickup"],
                                         higher=["loss"],uncertain=[])]


def test_draft_can_lose_and_all_ties_survive():
    data={"loss":{"start":[10,20],"opt":[1,2],"other":[1,3]}}
    result=choices(data,"start")
    assert result["frontier"]==result["tied"]==["opt","other"]
    assert result["inspect"]["lower"]==["loss"]
    assert choices(data,"other")["inspect"]["layout"]=="other"
    with pytest.raises(ValueError):
        choices(dict(data,missing={"start":[0,0]}),"start")


def test_overlay_intervals_and_peak_across_nets(monkeypatch):
    from haslam.review import fill_precision

    class Simple:
        grid_variants={"b":None}

        def solve(self,net,amps,*,pitch):
            return dict(drop_V=amps,loss_W=amps*amps,j_eff_A_mm2=3-amps)

    monkeypatch.setattr(fill_precision,"measure",lambda *a:
                        dict(drop_V=5,loss_W=2,j_eff_A_mm2=8))
    row=dc_bands(Simple(),dict(a=1,b=2),[.3],preview=True)
    assert row==dict(overlay=["b"],drop_V=[2,5],loss_W=[3,5],j_eff_A_mm2=[2,8])
    assert dc_bands(Simple(),dict(a=1,b=2),[.3])==dict(loss_W=[3,5],overlay=["b"])
    monkeypatch.setattr(fill_precision,"measure",lambda *a:dict(loss_W=0))
    with pytest.raises(ValueError):
        dc_bands(Simple(),dict(a=1,b=2),[.3],preview=True)
