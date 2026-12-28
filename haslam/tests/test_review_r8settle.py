# SPDX-License-Identifier: GPL-3.0-or-later
"""Behavioral tests for simultaneous pre-route placement proposals."""
import json
import math

import pytest
import shapely as sh

from haslam.board.model import Footprint, Keepout, NetClass
from haslam.review.dc import Snapshot
from haslam.review.settle import _channel, propose
from test_review_dc import pad, pcb, track

FRAME = '(gr_rect (start -15 -10)(end 15 10)(stroke(width .05)(type default))(fill no)(layer "Edge.Cuts"))'
LOAD = {"V":{"A.1":.1,"B.1":-.1}}


def make(tmp_path, objects=None):
    return Snapshot(pcb(tmp_path,FRAME+(objects or pad("A",-5)+pad("B",5))))


def test_joint_positions_share_correction(tmp_path):
    s=make(tmp_path,pad("A",-5)+pad("B",5,net="W"))
    s.board.rules.netclasses["Default"]=NetClass("Default",clearance=.2)
    request={"A":[0,0,0],"B":[.5,0,180]}
    result=propose(s,request,limit=1)
    assert result["conflicts"]
    first,=result["alternatives"]
    assert first["kind"]=="joint"
    a,b=[first["place"][n] for n in "AB"]
    assert a==pytest.approx([-.35,0,0],abs=1e-5)
    assert b==pytest.approx([.85,0,180],abs=1e-5)
    again=propose(s,dict(reversed(request.items())),limit=1)
    assert again["alternatives"]==[first]
    assert first==json.loads(json.dumps(first,allow_nan=False))
    assert s.board.footprints[0].x==-5
    assert request=={"A":[0,0,0],"B":[.5,0,180]}
    brief=first["correction"]
    assert brief["rms_mm"]==pytest.approx(.35,abs=1e-5)
    assert brief["max_mm"]==pytest.approx(.35,abs=1e-5)
    assert brief["angle_changes"]==brief["omitted"]==0
    assert "correction" not in result["frontier_axes"]
    assert set(result["corrections"][first["id"]])=={"A","B"}


def test_corrections_on_rollback_distinguish_noop_and_unmeasurable(tmp_path):
    from haslam.review.placement import project
    s=make(tmp_path)
    req={"A":[7,0,270],"B":[5,0,360],"unknown":[0,1,90]}
    for planner in (propose,project):
        r=planner(s,req,fixed=["A"])
        assert not r["alternatives"]
        brief=r["baseline"]["retained_correction"]
        assert brief==dict(requested=3,unknown=1,rms_mm=round(12/math.sqrt(2),6),
                           max_ref="A",max_mm=12,angle_changes=1,omitted=1)
        assert r["corrections"]["retained"]=={
            "A":dict(dx_mm=-12,dy_mm=0,angle_deg=90,omitted=True),
            "unknown":dict(unknown=True)}
        assert planner(s,{"unknown":[0,1,0]})["baseline"]["retained_correction"]["max_mm"] is None
        assert "corrections" not in planner(s,{})


def test_actions_show_size_and_keep_per_part_detail_in_saved_report(tmp_path,capsys):
    from haslam.review.__main__ import main
    path=pcb(tmp_path,FRAME+pad("A",-5)+pad("B",5)+track(-5,5))
    request=tmp_path/"requested.json"
    request.write_text(json.dumps({"requested":{"A":[5,0,0]}}))
    for flag in ("--settle","--plan"):
        assert main([str(path),flag,str(request)])==0
        full=json.loads(capsys.readouterr().out)
        saved=tmp_path/"result.json"
        saved.write_text(json.dumps(full))
        assert main(["--report",str(saved),"--actions","--limit","1"])==0
        small=json.loads(capsys.readouterr().out)["placement"]
        assert "corrections" not in small
        trial,=small["alternatives"]
        assert trial["correction"]["max_ref"]=="A"
        assert trial["correction"]["max_mm"]>=1
        assert set(full["placement"]["corrections"][trial["id"]])=={"A"}


def test_row_reflows_instead_of_rejecting_middle_part(tmp_path):
    s=make(tmp_path,pad("A",-4)+pad("B",1)+pad("C",5)+pad("J",8))
    for f in s.board.footprints:
        f.courtyard=[sh.box(-1,-3,1,3)]
    result=propose(s,{n:[x,0,0] for n,x in zip("ABC",[0,1,2])},fixed=["J"],limit=1)
    p=result["alternatives"][0]["place"]
    assert p["A"][0]==pytest.approx(-1.,abs=1e-5)
    assert p["C"][0]==pytest.approx(3.,abs=1e-5)
    assert not {"B","J"}.intersection(p)


def test_preserve_feasible_and_swap(tmp_path):
    s=make(tmp_path)
    req={"A":[5,0,90],"B":[-5,0,270]}
    p=propose(s,req,loads=LOAD)
    assert p["alternatives"][0]["kind"]=="exact"
    assert p["alternatives"][0]["place"]==req
    assert len({a["id"] for a in p["alternatives"]})==len(p["alternatives"])
    for a in p["alternatives"]:
        assert set(a["place"])<={"A","B"}


def test_conflicts_are_explained_without_half_edits(tmp_path):
    s=make(tmp_path)
    req={"A":[0,0,0],"B":[0,0,0]}
    for opts in (dict(fixed=["A"]),dict(preserve_nets=["V"])):
        result=propose(s,req,**opts)
        assert not result["alternatives"] and result["conflicts"]
    s.board.footprints[0].locked=True
    assert not propose(s,req)["alternatives"]
    assert not propose(s,{"missing":[0,0,0]})["alternatives"]
    s.board.footprints[0].locked=False
    s.board.footprints[0].attrs.append("haslam_pose_unknown")
    assert not propose(s,req)["alternatives"]
    no_edge=Snapshot(pcb(tmp_path,pad("A",0)+pad("B",1)))
    assert not propose(no_edge,req)["alternatives"]


def test_edge_clearance_board_classes_and_tangency(tmp_path):
    s=make(tmp_path,pad("A",0)+pad("B",5,net="W"))
    s.board.rules.netclasses["Default"]=NetClass("Default",clearance=.35)
    s.board.rules.edge_clearance=2
    p=propose(s,{"A":[3.75,0,0]},limit=1)
    assert p["conflicts"][0]["reason"]=="copper or drill spacing"
    assert p["alternatives"][0]["place"]["A"][0] <= 3.65
    p=propose(s,{"A":[14,0,0]},limit=1)
    assert p["alternatives"][0]["place"]["A"][0] <= 12.5
    for f in s.board.footprints:
        f.courtyard=[sh.box(-1,-1,1,1)]
    p=propose(s,{"A":[3,0,0]},limit=1)
    assert p["alternatives"][0]["kind"]=="exact"


def test_attached_and_padless_keepouts(tmp_path):
    s=make(tmp_path,pad("A",0)+pad("B",6,layer="B.Cu"))
    a=s.board.footprints[0]
    s.board.keepouts.append(Keepout("ko","attached",["B.Cu"],sh.box(1,-.5,2,.5),
                                    footprints=True,footprint=a.uuid))
    result=propose(s,{"A":[6,1.5,90]},limit=1)
    assert result["conflicts"][0]["reason"]=="keepout"
    assert result["alternatives"][0]["kind"]=="joint"
    s.board.footprints.append(Footprint("H","","","hardware",2,0,0,"F",True,
                                         body=[sh.box(-1,-1,1,1)]))
    result=propose(s,{"A":[2,0,0]},limit=1)
    assert result["conflicts"] and result["alternatives"][0]["kind"]=="joint"


def test_locked_foreign_copper_veto(tmp_path):
    line=track(-6,6).replace('(net "V")','(net "W")')
    s=make(tmp_path,pad("A",-6,3)+pad("B",5,3)+line)
    s.board.tracks[0].locked=True
    p=propose(s,{"A":[0,0,0]},limit=1)
    assert p["conflicts"]
    for alternative in p["alternatives"]:
        assert abs(alternative["place"]["A"][1])>.75


def test_empty_request_derives_corridor_from_pins(tmp_path):
    s=make(tmp_path)
    p=propose(s,{},fixed=["A"],loads=LOAD)
    c=next(a for a in p["alternatives"] if a["kind"]=="corridor")
    assert set(c["place"])=={"B"}
    assert c["estimates"]["distribution_squares"]<p["baseline"]["distribution_squares"]
    assert any(a["kind"]=="unchanged" for a in p["alternatives"])
    scaled=propose(s,{},fixed=["A"],loads={"V":{"A.1":1e-5,"B.1":-1e-5}})
    assert scaled["alternatives"]==p["alternatives"]


def test_without_current_use_geometry_only(tmp_path):
    s=make(tmp_path)
    p=propose(s,{},fixed=["A"])
    wire=next(a for a in p["alternatives"] if a["kind"]=="wire")
    assert wire["estimates"]["distribution_squares"] is None
    assert wire["estimates"]["net_span_mm"]<p["baseline"]["net_span_mm"]
    assert set(wire["place"])=={"B"}


def test_one_sided_room_and_full_block_have_distinct_costs():
    a,b=(-.5,-.5,.5,.5),(9.5,-.5,10.5,.5)
    free=_channel(a,b,[],.2,.2)
    tight=_channel(a,b,[((1,.3,8,2.),.2)],.2,.2)
    closed=_channel(a,b,[((1,-.3,8,2.),.2)],.2,.2)
    assert free[0]<tight[0]<closed[0]
    assert free[1]==tight[1]==0 and closed[1]>6


def test_corridor_integral_matches_exact_taper_and_edge_clipping():
    a,b=(-.5,-.5,.5,.5),(9.5,-.5,10.5,.5)
    assert _channel(a,b,[],.2,.2)[0]==pytest.approx(math.log(10))
    assert _channel(a,b,[],.2,.2,(-2,-.5,12,20))[0]==pytest.approx(2*math.log(5.5))
    clipped=_channel(a,b,[],.2,.2,(-2,-.5,12,.5))
    assert clipped==pytest.approx((9.,0.,10.))
    # Measure exactly how much of the route cannot meet a given target width.
    assert _channel(a,b,[],.2,3)[1]==pytest.approx(2.)


def test_no_missing_metrics_used_as_false_zero(tmp_path):
    p=propose(make(tmp_path),{},fixed=["A"],loads=LOAD)
    assert "drive_mm" not in p["frontier_axes"]
    assert "fan_mm2" not in p["frontier_axes"]
    assert "distribution_squares" in p["frontier_axes"]
    assert set(x["kind"] for x in p["frontier"])=={"corridor","unchanged"}


def test_distinguish_incomplete_paths_and_mixed_layers(tmp_path):
    s=make(tmp_path,pad("A",-5)+pad("B",5,layer="B.Cu"))
    p=propose(s,{"B":[3,0,0]},drive=[["V","A.1","B.1"]],loads=LOAD,limit=1)
    assert not p["drive_closed"]
    assert p["baseline"]["fan_mm2"] is None
    assert p["baseline"]["unresolved_legs"]==2
    assert p["baseline"]["distribution_squares"] is None
    assert all(c["squares"] is None for c in p["baseline"]["corridors"])


def test_reject_malformed_requests(tmp_path):
    s=make(tmp_path)
    for req in ([],{"A":[0,0,math.nan]},{"A":[0,0,False]},{"A":[1.,3.]}):
        with pytest.raises(ValueError):
            propose(s,req)
    for opts in (dict(loads={"V":{"A.1":1}}),dict(drive=[["V","missing","B.1"]]),
                 dict(limit=0),dict(fixed="A"),dict(loads={"V":{"A.1":1,"B.1":-math.inf}})):
        with pytest.raises(ValueError):
            propose(s,{},**opts)


def test_cutout_and_oblique_rotations_are_never_box_only(tmp_path):
    s=make(tmp_path)
    s.board.outline=[sh.box(-15,-10,15,10).difference(sh.box(-1,-1,1,1))]
    request={"A":[0,0,22.5]}
    result=propose(s,request,fixed=["B"],limit=1)
    assert result["conflicts"]
    candidate,=result["alternatives"]
    assert candidate["kind"]=="joint"
    x,y,angle=candidate["place"]["A"]
    assert angle==22.5
    g=sh.affinity.rotate(sh.box(x-.5,y-.5,x+.5,y+.5),-angle,origin=(x,y))
    assert s.board.outline[0].covers(g)


def test_copper_corridor_is_reciprocal_for_unequal_pads_and_clipped_angles():
    a=(-.5,-.75,.5,.75)
    obstacles=[((1.,-.3,3.,.1),.25),((3.,1.,7.,1.3),.16)]
    for angle in (0,22.5,45,67.5,90,135,200,280):
        x,y=8*math.cos(math.radians(angle)),8*math.sin(math.radians(angle))
        b=(x-.25,y-.55,x+.25,y+.55)
        args=(obstacles,.2,.17,(-9,-9,9,9))
        assert _channel(a,b,*args)==pytest.approx(_channel(b,a,*args),abs=1e-8)


def test_bypass_loop_uses_ordered_terminals_not_just_net_names(tmp_path):
    def two(ref,x):
        return pad(ref,x).replace('(at 0 0)','(at 0 -1)')[:-1]+(
            '(pad "2" smd rect (at 0 1)(size 1 1)(layers "F.Cu")(net "R")))')
    s=make(tmp_path,two("A",-5)+two("B",5))
    drive=[["V","A.1","B.1"],["R","B.2","A.2"]]
    result=propose(s,{},drive=drive)
    assert result["drive_closed"]
    assert result["baseline"]["fan_mm2"]==pytest.approx(20.)
    assert any(a["kind"]=="loop" for a in result["alternatives"])
    broken=propose(s,{},drive=[drive[0],["R","A.2","B.2"]])
    assert not broken["drive_closed"]
    assert broken["baseline"]["fan_mm2"] is None


def test_through_hole_partner_can_anchor_either_surface(tmp_path):
    through=(pad("A",-5).replace("smd rect","thru_hole circle")
             .replace('(layers "F.Cu")','(drill .5)(layers "*.Cu" "*.Mask")'))
    for layer in ("F.Cu","B.Cu"):
        s=make(tmp_path,through+pad("B",5,layer=layer))
        p=propose(s,{},fixed=["A"],loads=LOAD)
        option=next(a for a in p["alternatives"] if a["kind"]=="corridor")
        assert set(option["place"])=={"B"}
        assert option["estimates"]["distribution_squares"]<p["baseline"]["distribution_squares"]
        assert option["estimates"]["corridors"][0]["layer"]==layer
        assert option["place"]["B"][0]>-5


def test_propagate_only_to_requested_neighbors(tmp_path):
    s=make(tmp_path,pad("A",-5)+pad("B",0)+pad("C",2.5))
    for f in s.board.footprints:
        f.courtyard=[sh.box(-1,-2,1,2)]
    req={"A":[-.4,0,0],"B":[.4,0,0],"C":[2.5,0,0]}
    p=propose(s,req,limit=1)
    assert all("C" not in (c.get("ref"),c.get("blocker")) for c in p["conflicts"])
    moves=p["alternatives"][0]["place"]
    assert [moves[n][0] for n in "ABC"]==pytest.approx([-7/6,5/6,17/6],abs=1e-5)
    restricted=propose(s,{n:req[n] for n in "AB"},limit=1)["alternatives"][0]["place"]
    assert set(restricted)<={"A","B"}
    assert restricted["B"][0]<=.5


def test_unrelated_disjoint_polygons_are_not_forced_apart_by_bounding_boxes(tmp_path):
    s=make(tmp_path,pad("A",-7)+pad("B",-4)+pad("C",3)+pad("D",5))
    c=next(f for f in s.board.footprints if f.ref=="C")
    c.courtyard=[sh.box(-.6,-.6,.6,.6),sh.box(1.5,1.5,2.5,2.5)]
    req={"A":[-6,0,0],"B":[-5.9,0,0],"C":[3,0,0],"D":[5,0,0]}
    p=propose(s,req,limit=1)
    assert p["conflicts"]
    assert set(p["alternatives"][0]["place"])=={"A","B"}


def test_axis_projection_handles_long_chains_and_rejects_positive_cycles():
    from haslam.review.settle import _axes
    n=128
    chain=[(i,i+1,1.) for i in range(n-1)]
    limits=[(-128.,128.)]*n
    x=_axes([0.]*n,limits,chain)
    assert x==pytest.approx([i-(n-1)/2 for i in range(n)],abs=1e-8)
    assert _axes([0.]*n,limits,chain+[(n-1,0,1.)]) is None


def test_axis_projection_against_constructed_optima():
    # Choose feasible tight edges and nonnegative multipliers. Adding their
    # signed incident forces to the witness gives a target for which that
    # witness satisfies the optimality conditions of the convex projection.
    import random
    from haslam.review.settle import _axes
    rng=random.Random(271828)
    for _ in range(64):
        n=rng.randint(2,20)
        optimum=[rng.randrange(-6,7)/2 for i in range(n)]+[0.]
        target=optimum.copy()
        limits=[(x-3,x+3) for x in optimum[:-1]]
        cuts=[]
        for _ in range(2*n):
            i,j=rng.sample(range(n+1),2)
            force=rng.randint(0,11)
            slack=0 if force else rng.random()
            cuts.append((i,j,optimum[j]-optimum[i]-slack))
            target[i]+=force
            target[j]-=force
        assert _axes(target[:-1],limits,cuts)==pytest.approx(optimum[:-1],abs=1e-8)
