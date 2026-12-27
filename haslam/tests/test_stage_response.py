# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

import numpy as np
from types import SimpleNamespace as NS
import pytest
from haslam.stage import allocation,bus,loop_response as lr,promotion,shortcuts


def test_signed_gradient_and_finite_rotation():
    pts=np.array([[1.,2.],[7.,2.],[6.,4.],[2.,6.]])
    def area(x):
        return lr.cross(x,np.roll(x,-1,axis=0)).sum()/2
    d=np.random.default_rng(16).normal(size=pts.shape)
    assert (lr.gradient(pts)*d).sum()==pytest.approx((area(pts+d)-area(pts-d))/2)
    paths=np.stack([pts,pts+d,pts+300])
    cycle=[("A","P"),("C","P"),("C","G"),("A","G")]
    model=dict(offset=0.,vertical=0.,slopes=[1.,1.])
    expected=[np.sqrt(abs(area(q)))+sum(np.linalg.norm(q[j]-q[j+1]) for j in (0,2))/2 for q in paths]
    np.testing.assert_allclose(lr.trial_cost(paths,cycle,model),expected)


def test_closed_rectangle_and_return_direction():
    def part(ref,x):
        return NS(ref=ref,pads=[NS(net="P",number="1",x=x,y=2),NS(net="G",number="2",x=x,y=4)])
    board=NS(footprints=[part("A",0),part("B",3)])
    paths=[dict(a="A",b="B",net="P",span=[3,0,0],moment=[0,0,-3],self_ohm=1),
           dict(a="B",b="A",net="G",span=[-3,0,0],moment=[0,0,6],self_ohm=1)]
    row,=lr.response(board,paths,[[("A","P"),("B","P"),("B","G"),("A","G")]])
    assert row["closure_mm"]==0 and row["area_mm2"]==6 and row["offset"]==0


def test_uncertainty_and_failed_attempts_influence_search():
    assert allocation.expected(0,.5)>allocation.expected(0,.1)>0
    a=dict(tag="a",axes=dict(loss=1.,noise=2.))
    b=dict(tag="b",axes=dict(loss=2.,noise=1.),uncertainty=dict(loss=2.))
    r,op=allocation.choose([a,b],[a,b,dict(tag="failed",parent="b",focus="bad")],["bad","new"])
    assert op=="new" and r["tag"]=="b"
    assert promotion.box([{"converter.negative_margin_deg":-45.}]*2)["converter.negative_margin_deg"]==(-45.,-45.)


def test_free_sites_and_barrel_rewrite():
    via=NS(x=3.,y=4.,size=.6)
    p=list(bus.sites(("F.Cu",1.,1.),("B.Cu",5.,1.),via))
    assert (3.,1.) in p and any(y>1. for x,y in p)
    text='(kicad_pcb\n\t(via (at 3 4) (size 0.6) (uuid "test"))\n)'
    assert "(at 3.000000 1.000000)" in shortcuts.rewrite(text,{"test":(3.,1.)})


def test_converter_deck_required_and_geometry_bound(tmp_path,monkeypatch):
    from haslam.board import kicad_file
    from haslam.stage import host_models as models
    from haslam.optimization import CoverageError
    path=tmp_path/"out.kicad_pcb"
    path.write_text("copper A")
    assert models.measure(tmp_path,path,{})=={}
    deck=tmp_path/"power-model.json"
    deck.write_text("{}")
    board=NS(footprints=[])
    monkeypatch.setattr(kicad_file,"load",lambda _:board)
    calls=[]
    def checked(*args):
        calls.append(args)
        return {"converter.peak_A":3.},{"complete":True}
    monkeypatch.setattr(models,"solve",checked)
    for _ in range(2):
        assert models.measure(tmp_path,path,{})["converter.peak_A"]==3.
    assert len(calls)==1
    path.write_text("copper B")
    models.measure(tmp_path,path,{})
    assert len(calls)==2
    deck.write_text('{"changed":true}')
    models.measure(tmp_path,path,{})
    assert len(calls)==3
    monkeypatch.setattr(models,"inventory",lambda _:object())
    with pytest.raises(CoverageError):
        models.measure(tmp_path,path,{})
