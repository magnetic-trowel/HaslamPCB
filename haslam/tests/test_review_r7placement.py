# SPDX-License-Identifier: GPL-3.0-or-later
import pytest
import shapely as sh

from haslam.board.model import Footprint, Keepout
from haslam.board.transform import place_geom
from haslam.review.dc import Snapshot
from haslam.review.placement import plan
from test_review_dc import pad, pcb, track


EDGES = '(gr_rect (start -15 -15)(end 25 15)(stroke(width .05)(type default))(fill no)(layer "Edge.Cuts"))'
PAIR = [["V", "A.1", "B.1"]]


def test_project_batch_or_rollback(tmp_path):
    from haslam.review.placement import project

    s = Snapshot(pcb(tmp_path,EDGES+pad("A",0)+pad("B",4)+pad("J",8)))
    requested = {"A":[3,0,90],"B":[3,0,180]}
    r = project(s,requested)
    assert r==plan(s,dict(requested=requested))
    p = r["projection"]
    assert p["status"]=="projected" and p["conflicts"][0]["blocker"]=="A"
    assert p["place"]["A"][2]==90 and p["place"]["B"][2]==180
    assert r["alternatives"][0]["place"]==p["place"]
    assert max(p["deviation_mm"].values())<=1.25
    assert s.board.footprints[0].x==0
    for spec in (dict(requested=requested,radius_mm=0),dict(requested=requested,fixed=["B"]),
                 dict(requested={"A":[10,0,90],"unknown":[1,2,3]})):
        row=plan(s,spec)
        assert row["projection"]["status"]=="rollback" and row["projection"]["conflicts"]
        assert not row["alternatives"] and not row["projection"]["place"]
    assert project(s,requested,protected={"V"})["projection"]["status"]=="rollback"
    assert project(s,{"A":[4,0,0],"B":[0,0,0]})["projection"]["status"]=="exact"
    assert project(s,{})["projection"]["status"]=="unchanged"
    with pytest.raises(ValueError):
        project(s,{"A":[0,0,float("nan")]})


def test_project_attached_area_and_boundary(tmp_path):
    from haslam.review.placement import project

    s = Snapshot(pcb(tmp_path,EDGES+pad("A",0)+pad("B",10,layer="B.Cu")))
    owner = next(f for f in s.board.footprints if f.ref=="A")
    s.board.keepouts.append(Keepout("ko","attached",["B.Cu"],sh.box(1,-.5,2,.5),
                                   footprints=True,footprint=owner.uuid))
    p = project(s,{"A":[10,1.5,90]})["projection"]
    assert p["status"]=="projected" and p["conflicts"][0]["reason"]=="keepout"
    p = project(s,{"A":[25,0,0]},clearance_mm=.25)["projection"]
    assert p["status"]=="projected" and p["place"]["A"][0]<=24.25
    assert any(c["reason"]=="board edge" for c in p["conflicts"])


def test_pad_edge_rule_applies_to_search_and_projection(tmp_path):
    s = Snapshot(pcb(tmp_path,EDGES+pad("A",0)+pad("B",24)))
    # A board-specific setback larger than the KiCad default.
    s.board.rules.edge_clearance = 2.5
    p = plan(s,dict(requested={"A":[22.5,0,0]}))["projection"]
    assert p["conflicts"]==[dict(ref="A",reason="pad copper edge clearance",required_mm=2.5)]
    assert p["place"]["A"]==(22,0,0)
    result = plan(s,dict(move=["A"],drive=PAIR,angles=[0]))
    assert result["frontier"] and result["pad_edge_clearance_mm"]==2.5
    assert all(item["place"]["A"][0]<=22.0 for item in result["frontier"])


def test_projection_distinguishes_body_tangency_from_pad_contact(tmp_path):
    s = Snapshot(pcb(tmp_path,EDGES+pad("A",0)+pad("B",4)))
    spec = dict(requested={"A":[2,0,0]},radius_mm=0)
    for f in s.board.footprints:
        f.courtyard=[sh.box(-1,-1,1,1)]
    assert plan(s,spec)["projection"]["status"]=="exact"
    assert plan(s,dict(spec,clearance_mm=.02))["projection"]["status"]=="rollback"
    for f in s.board.footprints:
        f.courtyard=[sh.box(-.5,-.5,.5,.5)]
    assert plan(s,dict(spec,requested={"A":[3,0,0]}))["projection"]["status"]=="rollback"


def test_project_compact(tmp_path,capsys):
    import json
    from haslam.review.__main__ import main

    src = pcb(tmp_path,EDGES+pad("A",0)+pad("B",4))
    request = tmp_path/"requested.json"
    request.write_text(json.dumps(dict(requested={"A":[4,0,90]},radius_mm=0)))
    assert main([str(src),"--plan",str(request),"--actions"])==0
    row = json.loads(capsys.readouterr().out)["placement"]
    assert row["projection"]["status"]=="rollback"
    assert row["projection"]["conflicts"][0]["blocker"]=="B"


def test_rigid_rotation_preserves_relative_orientation():
    from haslam.review.placement import _group_rotations

    state = ((0,0,0),(4,2,90))
    assert ((0,0,90),(2,-4,180)) in list(_group_rotations(state,[0,90,180]))
    assert not list(_group_rotations(state,[0,90]))


def test_rotated_pad_alignment(tmp_path):
    a = pad("A",0).replace("rect (at 0 0)", "rect (at 2 0)")
    snapshot = Snapshot(pcb(tmp_path, EDGES+a+pad("B",10)))
    result = plan(snapshot, dict(move=["A"],feed=PAIR,angles=[90],rounds=1))
    assert result["baseline"]["feed_mm"] == 8
    assert "fan_mm2" not in result["baseline"]
    # With 90 degree rotation the pad lies two mm above the footprint origin.
    assert any(p["place"]["A"][1:]==(2,90) and p["estimates"]["feed_mm"]==1.25
               for p in result["frontier"])


def test_independent_loop_and_open_paths(tmp_path):
    def pair(ref,x):
        return pad(ref,x)[:-1]+'(pad "2" smd rect (at 0 2)(size 1 1)(layers "F.Cu")(net "G")))'
    snapshot = Snapshot(pcb(tmp_path, EDGES+pair("A",0)+pair("B",10)+pair("J",-10)))
    spec = dict(move=["A"],angles=[0],rounds=1,drive=PAIR+[["G","B.2","A.2"]],
                feed=[["V","J.1","A.1"]],sensitive=[["G","J.2","B.2"]])
    spec["return"] = [["G","A.2","J.2"]]
    result = plan(snapshot,spec)
    baseline = result["baseline"]
    assert result["drive_closed"] and baseline["fan_mm2"]==20
    assert baseline["drive_mm"]==20 and baseline["feed_mm"]==baseline["return_mm"]==10
    assert baseline["sensitive_mm"]==20
    assert [row["focus"] for row in result["alternatives"]][:2]==["fan_mm2","feed_mm"]
    assert len({row["id"] for row in result["alternatives"]})==len(result["alternatives"])
    assert "fan_mm2" not in plan(snapshot,dict(spec,drive=PAIR))["baseline"]


def test_corridor_width_and_layers(tmp_path):
    snapshot = Snapshot(pcb(tmp_path, EDGES+pad("A",0)+pad("B",10)+
                            track(.2,5,.2,.4).replace('(net "V")','(net "OTHER")')))
    spec = dict(move=["A"],angles=[0],rounds=1,feed=PAIR)
    narrow = plan(snapshot,dict(spec,corridor_mm=.2))
    wide = plan(snapshot,dict(spec,corridor_mm=1.))
    assert narrow["baseline"]["congestion_mm"]==0
    assert wide["baseline"]["congestion_mm"]>4
    assert wide["baseline_corridors"][0]["blocked_entries"]==1
    assert min(p["estimates"]["blocked_entries"] for p in wide["alternatives"])==0
    mixed = Snapshot(pcb(tmp_path, EDGES+pad("A",0)+pad("B",10,layer="B.Cu")))
    result = plan(mixed,spec)
    assert result["unresolved_corridors"]==PAIR and "congestion_mm" not in result["baseline"]
    with pytest.raises(ValueError):
        plan(snapshot,dict(spec,corridor_mm=0))


def test_moving_back_keepout_and_no_pad_obstacle(tmp_path):
    snapshot = Snapshot(pcb(tmp_path, EDGES+pad("A",0)+pad("B",10)))
    board = snapshot.board
    owner = next(f for f in board.footprints if f.ref=="A")
    board.keepouts.append(Keepout("ko","attached",["B.Cu"],sh.box(1,-.5,2,.5),
                                  footprints=True,footprint=owner.uuid))
    # At 90 degrees the attached box is above A on B.Cu. F.Cu hardware
    # independently excludes the other side of B.
    back = sh.box(7.5,-2.5,10,-1)
    front = sh.box(10.6,-1,12,1)
    for face,body in (("B",place_geom(back,0,0,0,"B")),("F",front)):
        board.footprints.append(Footprint("H"+face,"","",face,0,0,0,face,True,body=[body]))
    result = plan(snapshot,dict(move=["A"],drive=PAIR,angles=[90],rounds=1))
    assert result["frontier"]
    for item in result["frontier"]:
        x,y,angle=item["place"]["A"]
        assert not place_geom(board.keepouts[-1].outline,x,y,angle,"F").intersects(back)
        assert not sh.box(x-.5,y-.5,x+.5,y+.5).intersects(front)
