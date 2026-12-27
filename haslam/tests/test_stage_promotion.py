# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from types import SimpleNamespace as NS
import shapely as sh
import pytest
from haslam.stage import promotion as p, routed_feedback as feedback, incumbent, planes


def test_ambiguous_pair_only_and_grid_reversal():
    def grid(a,b):
        return [dict(L=x,vias=2) for x in (a,b)]
    data={"old":grid(1,1.3),"new":grid(1.3,1.1),"bad":grid(5,5)}
    result=p.decide(data,lambda k:dict(L={"old":1.08,"new":1.22}[k],vias=2))
    assert set(result["refined"])=={"old","new"}
    assert result["front"]==["old","new"] and result["unresolved"]
    with pytest.raises(ValueError):
        p.box([dict(L=2),dict(R=1)])
    with pytest.raises(ValueError):
        p.box(grid(1,float("nan")))


def test_tradeoffs_and_missing_coverage_are_preserved():
    data={k:[v,v] for k,v in {"a":dict(x=2,y=1),"b":dict(x=1,y=2),
                                "c":dict(x=3,y=2),"d":dict(x=0)}.items()}
    assert p.decide(data,lambda k:pytest.fail(k))["front"]==["a","b","d"]


def test_board_frame_copper_and_disconnected_layers(monkeypatch):
    from haslam.route import critical_recheck
    monkeypatch.setattr(critical_recheck,"pad_poly",lambda f,p,l:sh.Point(f.x,50).buffer(.4))
    def part(r,x):
        return NS(ref=r,x=x,pads=[NS(layers=["F.Cu"],net="P")])
    def segment(a,b):
        return NS(net="P",layer="F.Cu",start=(a,50),end=(b,50),width=.3)
    b=NS(tracks=[segment(40,45),segment(45,50),segment(45,42)],vias=[],
         footprints=[part("A",40),part("B",50)],stackup=NS(copper=["F.Cu","B.Cu"]))
    def get():
        return feedback.path(b,"P","A","B")
    assert get()["tracks"]==[0,1] and get()["burden"]>0
    b.tracks[1].layer="B.Cu"
    assert get()["burden"] is None
    assert feedback.signals(b,{"P"})["signal_mm"]==0


def test_plane_extent_and_distribution(monkeypatch):
    monkeypatch.setattr(planes,"board_inside",lambda b:sh.box(0,0,20,20))
    b=NS(stackup=NS(copper=["F.Cu","B.Cu"],gaps=[1.5]),zones=[],
         tracks=[NS(layer="F.Cu",net="IN",start=(5,10),end=(15,10),width=1)])
    cells=[dict(nets=dict(gnd="G",vin="IN",vout="OUT",sw="SW"))]
    small,big=[planes.regions(b,cells,s,d) for s,d in ((.5,False),(1,True))]
    assert len(small)==1 and small[0]["layer"]=="B.Cu"
    assert {z["net"] for z in big}=={"G","IN"}
    assert sh.Polygon(big[1]["outline"]).area>sh.Polygon(small[0]["outline"]).area


def test_no_reuse_if_copper_or_outline_changed(tmp_path):
    f=tmp_path/"b"
    f.write_text("altered")
    with pytest.raises(ValueError,match="modified"):
        incumbent.admit(tmp_path,"tag",f,[],"bad")
    b=NS(footprints=[],stackup=[],keepouts=[],outline=[sh.box(0,0,2,2)])
    assert not incumbent.compatible(b,NS(**dict(vars(b),outline=[sh.box(0,0,3,2)])))


def test_resume_imports_each_front_board_once_and_replays(tmp_path,monkeypatch):
    from haslam.stage import population
    root=tmp_path/"new"
    prior=tmp_path/"old"
    (prior/"first"/"offers").mkdir(parents=True)
    population.save(prior/"population.json",dict(front=["first"],members=[
        dict(tag="first",output="abc"),dict(tag="failed")]))
    seen=[]
    def replay(root,tag,path,offers,expected):
        seen.append((path,expected))
        return dict(tag=tag)
    monkeypatch.setattr(incumbent,"admit",replay)
    assert incumbent.restore(root,[prior,prior])==[dict(tag="keep-abc")]
    assert seen==[(prior/"first"/"out.kicad_pcb","abc")]


def test_uncertainty_can_change_dominance():
    def sample(a,b):
        return [dict(loss=x) for x in (a,b)]
    # The coarser solve would retire B. A matched refinement reverses it.
    inputs={"A":sample(.9,1.),"B":sample(2.,1.1)}
    result=p.decide(inputs,lambda k:dict(loss={"A":1.8,"B":.5}[k]))
    assert set(result["front"])=={"A","B"}
    inputs={"A":sample(.9,1.),"B":sample(2.,1.1)}
    result=p.decide(inputs,lambda k:dict(loss={"A":1.01,"B":1.11}[k]))
    assert result["front"]==["A"]


def test_signal_shortcut_removes_only_unprotected_pair(monkeypatch):
    from haslam.stage import shortcuts,integrate
    monkeypatch.setattr(integrate,"board_inside",lambda b:sh.box(0,0,20,20))
    layers=["F.Cu","B.Cu"]
    def via(x):
        return NS(net="DATA",uuid=str(x),x=x,y=5,size=.6,locked=False)
    def line(i,x,y,l):
        return NS(net="DATA",uuid=i,start=(x,5),end=(y,5),width=.2,layer=layers[l],locked=False)
    board=NS(footprints=[],stackup=NS(copper=layers),vias=[via(5),via(9)],
             tracks=[line("a",2,5,0),line("b",5,9,1),line("c",9,12,0)])
    assert shortcuts.propose(board,{"DATA"})=={}
    edits=shortcuts.propose(board,set())
    assert len(edits)==5 and sum(bool(v) for v in edits.values())==1
    board.tracks[1].locked=True
    assert shortcuts.propose(board,set())=={}
