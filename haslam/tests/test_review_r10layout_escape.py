# SPDX-License-Identifier: GPL-3.0-or-later
"""Preserve previously drawn copper while diagnosing explicitly named opens."""
import json

import pytest

from haslam.board.model import NetClass
from haslam.review import draft, drawing, escape_path, sketch
from haslam.review.__main__ import main
from haslam.review.dc import Snapshot
from test_review_r10drawing import blank, TRACE, STOP


LINE = '(segment (start 2 6) (end 18 6) (width .23) (layer "F.Cu") (net "N") (locked yes))'
PROTECT = {"preserve_nets":["P","N"]}
CONNECT = {"connect":TRACE,"route_sensitive":["P"]}


def test_retain_cli_names_one_open_and_keeps_a_locked_route(tmp_path,capsys):
    source = blank(tmp_path,LINE)
    before = source.read_bytes()
    def put(key,data):
        f = tmp_path/key
        f.write_text(json.dumps(data))
        return str(f)
    def run(*args):
        assert main(list(map(str,args)))==0
        return json.loads(capsys.readouterr().out)
    check = put("checks",PROTECT)
    trial = run(source,"--paths",put("request",CONNECT),"--checks",check)
    first = put("trial",trial)
    key = run("--report",first,"--next")["options"][0]["id"]
    assert key=="connect"
    receipt = run(source,"--report",first,"--variant",key,"--stage",tmp_path/"copy")
    f = tmp_path/"copy"/receipt["board"]
    assert source.read_bytes()==before and LINE in f.read_text()
    result = Snapshot(f)
    assert not result.connectivity["split_nets"] and not result.connectivity["possible_shorts"]
    assert result.board.tracks[0].locked
    assert result.board.tracks[1].width==.35
    assert not receipt["refilled"] and receipt["objects"]=={"tracks":1,"vias":0,"pours":0}
    assert receipt["board_sha256"]==result.saved.board_sha256
    with pytest.raises(ValueError):
        drawing.plan(result,CONNECT,checks=PROTECT,intent=None)


def test_bend_only_between_named_pads_and_detect_tamper(tmp_path):
    s = Snapshot(blank(tmp_path,STOP+LINE))
    trial = drawing.plan(s,CONNECT,checks=PROTECT,intent=None)
    changes, = trial["options"][0]["changes"]
    assert changes["points"][0]==[2,4] and changes["points"][-1]==[18,4]
    assert len(changes["points"])>2 and changes["width_mm"]==.35
    trial["options"][0]["geometry"]["tracks"][0]["start"]=[1,2]
    with pytest.raises(ValueError,match="changed drawing"):
        drawing.write(s,trial,"connect",tmp_path/"tamper")
    assert not (tmp_path/"tamper").exists()


parametrize = pytest.mark.parametrize


@parametrize("key,value",[
    ("connect",["P","F.Cu",.2,"J1.1","J1.2"]),
    ("connect",["P","F.Cu",.2,"J1.1","J1.1"]),
    ("connect",["P","B.Cu",.2,"J1.1","J2.1"]),
    ("connect",["P","F.Cu",.15123456,"J1.1","J2.1"]),
    ("connect",["P","F.Cu",.2,"J1.1",[18,4]]),
    ("connect",["P","F.Cu",.2,"J1.1","J2.1","J2.2"]),
    ("route_sensitive",[]),("route_sensitive",["N","P"]),
    ("steer",["N"]),("traces",[TRACE]),("minimum_mm",{"P":.18})])
def test_permission_and_contracts(tmp_path,key,value):
    s = Snapshot(blank(tmp_path,LINE))
    with pytest.raises(ValueError):
        drawing.plan(s,{**CONNECT,key:value},checks=PROTECT,intent=None)


def test_no_sensitive_backdoor_on_existing_copper_or_locked_net(tmp_path):
    stub = '(segment (start 2 4) (end 3 4) (width .23) (layer "F.Cu") (net "P") (locked yes))'
    s = Snapshot(blank(tmp_path,stub))
    with pytest.raises(ValueError,match="locked"):
        drawing.plan(s,{"connect":TRACE},checks={},intent=None)
    s = Snapshot(blank(tmp_path,stub.replace("locked yes","locked no")))
    with pytest.raises(ValueError,match="untouched"):
        drawing.plan(s,CONNECT,checks=PROTECT,intent=None)
    assert drawing.plan(s,{"connect":TRACE},checks={},intent=None)["options"]


def test_missing_branch_requires_permission_and_never_stages(tmp_path):
    s = Snapshot(blank(tmp_path,LINE))
    s.board.rules.netclasses["Default"] = NetClass("Default",clearance=.15,track_width=.25)
    hint = escape_path.missing(s,"P",{},None)
    assert hint["trace"]==["P","F.Cu",.25,"J1.1","J2.1"]
    restricted = escape_path.missing(s,"P",PROTECT,None)
    assert restricted["protected"] and "trace" not in restricted
    blocked = draft.compose(blank(tmp_path),
        {"layout":{"fixed":["J1"],"requested":{"J2":[17,4,0]}},
         "paths":{"traces":[["N","F.Cu",.3,"J1.2","J2.2"]]}},
         loads={},checks={"preserve_nets":["P"]},destination=tmp_path/"forbidden")
    assert not blocked["ready"] and not (tmp_path/"forbidden").exists()
    assert draft.compact(blocked)["split"]["net"]=="P"


def test_escape_retains_legal_seed_without_automatic_relocation(tmp_path):
    s = Snapshot(blank(tmp_path))
    spec = dict(fixed=["J1"],requested={"J2":[16,4,0]},escape=TRACE,limit=1)
    result = sketch.planning(s,spec,solve=True,loads={},checks=PROTECT)
    assert result["placement"]["escape"]["moved"] is None
    assert result["placement"]["alternatives"][0]["kind"]=="exact"
    assert sketch.compact(result)["routing"]["escape"]["points_mm"]==[[2,4],[16,4]]
    assert not s.board.tracks

def test_axis_hints_know_terminals_without_using_seed_poses(tmp_path):
    with_part = STOP.replace('(size 2 2)', '(size 1 0.7)').replace('10 4','4 8')
    samples = []
    for x in (5,11):
        file = blank(tmp_path,with_part)
        file.write_text(file.read_text().replace('(at 2 4)',f'(at {x} 4)'))
        s = Snapshot(file)
        s.board.rules.netclasses["Default"] = NetClass("Default",clearance=.15,track_width=.25)
        samples.append(escape_path.pin_exits(s,{"P"}))
    assert samples[0]==samples[1]
    pick = samples[0]["example"]
    assert pick["escape"]==["P","F.Cu",.25,"J1.1","J2.1"]
    assert "+Y" not in pick["clear"] and "-Y" in pick["clear"]


def test_unreachable_lane_cannot_move_a_held_part_or_shrink_width(tmp_path):
    wall = STOP.replace("(size 2 2)","(size 2 11.7)").replace("(at 10 4)","(at 10 6)")
    s = Snapshot(blank(tmp_path,wall))
    plan = drawing.plan(s,CONNECT,checks=PROTECT,intent=None)
    assert not plan["options"]
    assert plan["initial"]["connect"]==TRACE
    assert plan["rejections"][0]["id"]=="connect"
    layout = dict(fixed=["J1","K1"],requested={"J2":[18,4,0]},escape=TRACE,limit=1)
    result = sketch.planning(s,layout,solve=True,loads={},checks=PROTECT)
    assert not result["placement"]["alternatives"]
    assert sketch.compact(result)["escape"]["blockers"]==["K1"]

def test_same_face_return_cut_blocks_even_an_otherwise_clear_trace(tmp_path):
    from test_review_dc import pad
    stripe = """(zone (net "G") (layer "F.Cu") (uuid "00000000-0000-0000-0000-000000000098")
       (min_thickness 0.15) (fill yes)
       (polygon (pts (xy 9 1) (xy 11 1) (xy 11 11) (xy 9 11)))
       (filled_polygon (layer "F.Cu") (pts (xy 9 1) (xy 11 1) (xy 11 11) (xy 9 11))))"""
    s = Snapshot(blank(tmp_path,pad("A",10,2,net="G")+pad("B",10,9,net="G")+stripe))
    trial = drawing.plan(s,CONNECT,checks=PROTECT,intent=None)
    assert not trial["options"]
    preview = trial["initial"]["fill_preview"]
    assert preview["split_count"]==1 and preview["splits"][0]["net"]=="G"
    assert "return-plane" in trial["rejections"][0]["reason"]

def four_layer(path, extra=""):
    pcb = blank(path,extra)
    pcb.write_text(pcb.read_text().replace('(2 "B.Cu"','(4 "In1.Cu" power)(6 "In2.Cu" power)(2 "B.Cu"'))
    return Snapshot(pcb)


def test_through_escapes_use_every_layer(tmp_path):
    s = four_layer(tmp_path)
    proposal = {"traces":[TRACE,["N","F.Cu",.3,"J1.2","#1"],["N","In2.Cu",.4,"#1","#2"],
                                 ["N","F.Cu",.3,"#2","J2.2"]],
                "vias":[["N",[3.7,6],.8,.35],["N",[16.3,6],.8,.35]]}
    report = drawing.plan(s,proposal,checks={},intent=None)
    receipt = drawing.write(s,report,"exact",tmp_path/"internal")
    after = Snapshot(tmp_path/"internal"/receipt["board"])
    assert len(after.board.vias)==2 and not after.connectivity["split_nets"]
    assert all(v.layers==list(s.z) and "In1.Cu" in v.layers for v in after.board.vias)


def test_through_via_cannot_cut_an_internal_protected_plane(tmp_path):
    plane = """(zone (net "G") (layer "In1.Cu") (uuid "00000000-0000-0000-0000-000000000098")
       (min_thickness 0.15) (fill yes) (polygon (pts (xy 9 1) (xy 11 1) (xy 11 11) (xy 9 11))))"""
    s = four_layer(tmp_path,plane)
    paths = dict(traces=[TRACE],vias=[["N",[10,6],.8,.35]])
    blocked = drawing.plan(s,paths,checks={"preserve_nets":["G"]},intent=None)
    assert not blocked["options"] and "retained zone" in blocked["rejections"][0]["reason"]
    result = drawing.plan(s,{"connect":TRACE},checks={"preserve_nets":["G"]},intent=None)
    assert result["options"] and "return_web" not in result["initial"]


def test_four_layer_existing_via_kept_when_steering_on_outer_face(tmp_path):
    via = '(via (at 10 4) (size 1) (drill .4) (layers "F.Cu" "B.Cu") (net "N") (locked yes))'
    s = four_layer(tmp_path,via)
    report = drawing.plan(s,CONNECT,checks=PROTECT,intent=None)
    assert len(report["options"][0]["geometry"]["tracks"])>1
    receipt = drawing.write(s,report,"connect",tmp_path/"held")
    after = Snapshot(tmp_path/"held"/receipt["board"])
    assert after.board.vias==s.board.vias and len(after.board.vias[0].layers)==4

def test_proposed_escape_opens_a_gate_only_with_fit_authority(tmp_path):
    from test_review_dc import pad, pcb
    frame = '(gr_rect (start 0 0) (end 20 12) (stroke (width .05) (type default))(fill no)(layer "Edge.Cuts"))'
    gate = """(footprint "Socket" (layer "F.Cu") (at 2 6)
      (property "Reference" "J1")
      (pad "1" smd rect (at 0 0)(size .6 .6)(layers "F.Cu")(net "P"))
      (pad "2" smd rect (at 0 -1)(size 3 .8)(layers "F.Cu")(net "S1"))
      (pad "3" smd rect (at 0 1)(size 3 .8)(layers "F.Cu")(net "S2"))
      (pad "4" smd rect (at -1 0)(size .8 .6)(layers "F.Cu")(net "S3")))"""
    f = pcb(tmp_path,frame+gate+pad("J2",18,6,net="P")+pad("R1",4.3,6,net="X"))
    request = dict(layout=dict(fixed=["J1","J2"],requested={"R1":[4.3,6,0]},escape=TRACE),
                   paths=dict(traces=[TRACE]))
    before = draft.compose(f,request,loads={},checks={})
    assert not before["ready"] and before["escape"]["moved"]=="R1"
    after = draft.compose(f,dict(request,fit=True),loads={},checks={},destination=tmp_path/"draft")
    assert after["ready"] and after["placement"]=="joint"
    assert set(after["place"])=={"R1"} and after["place"]["R1"][2]==0
    assert after["escape"]["points_mm"]==[[2,6],[18,6]]
    assert draft.compact(after)["escape"]["moved"]=="R1"
    assert not Snapshot(tmp_path/"draft/board.kicad_pcb").connectivity["split_nets"]

def test_tangent_compression_stays_in_both_copper_footprints(tmp_path):
    import shapely as sh
    from haslam.review import path_search
    s = Snapshot(blank(tmp_path))
    space = path_search._space(s,{"vias":[]},None)
    points = [(2,4),(9.75,4),(9.925,4.075),(10,4.25),(10,9)]
    compressed = path_search.tidy(space,"P","F.Cu",.4,points)
    assert compressed==[(2,4),(10,4),(10,9)]
    a,b = sh.LineString(points),sh.LineString(compressed)
    assert a.buffer(.2).covers(b) and b.buffer(.2).covers(a)
    assert path_search.tidy(space,"P","F.Cu",.1,points) is None
    space.added["F.Cu"].append(("other",sh.Point(10,4),.15))
    assert path_search.tidy(space,"P","F.Cu",.4,points) is None
