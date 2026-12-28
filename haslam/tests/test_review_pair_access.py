# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Current-pair witnesses on synthetic saved boards, without native CAD."""
import json
import math

import pytest
import shapely as sh

from haslam.board.model import Keepout
from haslam.review.dc import Snapshot
from haslam.review.pair_access import assess
from test_review_dc import pad, pcb, track


EDGE = '(gr_rect (start -2 -3)(end 13 5)(stroke(width .05)(type default))(fill no)(layer "Edge.Cuts"))'
DRIVE = [["V","A.1","B.1"]]
LOADS = {"V":{"A.1":2.5,"B.1":-2.5}}


def scene(path, copper="", right=None):
    return Snapshot(pcb(path,EDGE+pad("A",0)+(right or pad("B",10))+copper))


def via(x):
    return f'(via (at {x} 0)(size .7)(drill .3)(layers "F.Cu" "B.Cu")(net "V"))'


def test_placement_crossing_and_courtyard(tmp_path):
    b = scene(tmp_path, pad("X",5,net="Q"))
    f = next(f for f in b.board.footprints if f.ref=="X")
    f.locked = True
    f.courtyard.append(sh.box(-1,-1,1,1))
    before = (tuple(b._parent),b.board.to_dict())
    result = assess(b,drive=DRIVE,fixed=["A"],preserve_nets=["Q"])
    assert json.loads(json.dumps(result,allow_nan=False))==result
    assert before == (tuple(b._parent),b.board.to_dict())
    assert "locked" in result["poses"]["X"]["hold"]
    assert "preserved net" in result["poses"]["X"]["hold"]
    assert result["poses"]["X"]["courtyard"]=="present"
    assert result["poses"]["A"]["hold"]==["fixed"]
    assert result["poses"]["B"]["courtyard"]=="missing"
    pair = result["pairs"][0]
    assert pair["leg"]==0 and "dc_A" not in pair and not pair["linked"]
    face = pair["faces"][0]
    assert face["gap_mm"]==9 and not face["sheet"]
    assert face["crosses"]==[dict(kind="land",pin="X.1",net="Q",hold_net=True)]


def test_angle_changes_actual_land_gap(tmp_path):
    p = pad("B",10).replace("(at 0 0)", "(at 0 0 22.5)").replace("(size 1 1)", "(size 2 1)")
    face = assess(scene(tmp_path,right=p),loads=LOADS)["pairs"][0]["faces"][0]
    t = math.radians(22.5)
    assert face["gap_mm"]==pytest.approx(9.5 - math.cos(t) - .5*math.sin(t))
    assert not face["crosses"]


def test_distinct_layers_and_back_route(tmp_path):
    path = track(0,2)+via(2)+track(2,8,layer="B.Cu")+via(8)+track(8,10)
    b = scene(tmp_path,path+pad("X",5,net="Q"))
    p = assess(b,loads=LOADS)["pairs"][0]
    assert p["dc_A"]==2.5 and p["linked"] and not p["faces"][0]["sheet"]
    assert any(c.get("pin")=="X.1" for c in p["faces"][0]["crosses"])
    other = scene(tmp_path,track(0,5)+via(5)+track(5,10,layer="B.Cu"),pad("B",10,layer="B.Cu"))
    pair = assess(other,drive=DRIVE)["pairs"][0]
    assert pair["linked"] and pair["faces"]==[] and pair["land_layers"]==[["F.Cu"],["B.Cu"]]


def test_drills_artwork_route_and_edge(tmp_path):
    line = '(segment (start 1 -1)(end 1 1)(width .3)(layer "F.Cu")(net "Q")(locked yes))'
    hole = ('(footprint "hole" (layer "F.Cu") (at 8 0) (property "Reference" "H")'
            '(pad "" np_thru_hole circle (at 0 0) (size 1.6 1.6) (drill 1.6) (layers "*.Cu" "*.Mask")))')
    b = scene(tmp_path,line+track(0,10)+hole)
    b.board.outline = [sh.box(-2,-3,13,5).difference(sh.box(3,-1,3.1,1))]
    b.board.keepouts = [Keepout("", "", ["F.Cu"], sh.box(6,-1,7,1),tracks=True)]
    b._shapes["F.Cu"].append(("",sh.box(4,-1,5,1),99))
    face = assess(b,loads=LOADS)["pairs"][0]["faces"][0]
    crossed = {r["kind"]:r for r in face["crosses"]}
    assert set(crossed)=={"edge or slot","unassigned copper","track keepout","unplated hole","track"}
    assert crossed["track"]["hold_net"]
    assert face["sheet"] is None


def test_shared_layer_through_pad_and_locked_net(tmp_path):
    through = pad("B",10).replace("smd rect","thru_hole circle").replace(
        '(layers "F.Cu")','(drill .4)(layers "*.Cu" "*.Mask")')
    b = scene(tmp_path,track(0,10),through)
    b.board.tracks[0].locked = True
    r = assess(b,drive=DRIVE)
    assert "net with locked copper" in r["poses"]["B"]["hold"]
    p = r["pairs"][0]
    assert p["faces"][0]["sheet"] and len(p["faces"])==1
    assert p["linked"] and p["faces"][0]["gap_mm"]==9


def test_ambiguous_roles_and_bounded_output(tmp_path):
    b = scene(tmp_path,pad("C",4,1)+pad("D",4,-1))
    many = {"V":{"A.1":1,"B.1":2,"C.1":-1,"D.1":-2}}
    report = assess(b,loads=many,drive=DRIVE)
    assert len(report["pairs"])==1 and report["unresolved"][0]["net"]=="V"
    one = {"V":{"A.1":3,"C.1":-1,"D.1":-2}}
    report = assess(b,loads=one,drive=DRIVE,limit=2)
    assert report["omitted"]==1 and report["pairs"][1]["dc_A"]==2
    assert len(assess(b,loads=one,drive=DRIVE,limit=0)["pairs"])==3
    duplicated = scene(tmp_path,pad("A",8,2))
    response = assess(duplicated,drive=DRIVE)
    assert not response["pairs"] and response["unresolved"] and not response["omitted"]
    for kwargs in (dict(drive=[["V","A.1","A.1"]]),dict(loads={"V":{"B.1":1}}),
                   dict(loads={"V":{"A.1":float("nan")}}),dict(limit=True),dict(fixed=["Unknown"])):
        with pytest.raises(ValueError):
            assess(b,**kwargs)


def test_witness_only_and_ambiguity(tmp_path):
    s = scene(tmp_path,track(0,10))
    s.connectivity["contact_limits"] = [{"net":"V","layer":"F.Cu","kind":"point"}]
    pair = assess(s,drive=DRIVE)["pairs"][0]
    assert pair["linked"] and pair["faces"][0]["sheet"] is None
    s.board.footprints[0].flags.append("courtyard_malformed:F.CrtYd")
    s.board.footprints[0].edge_cuts.append(sh.LineString([(0,1),(0,2)]))
    r = assess(s,drive=DRIVE)
    p = r["poses"][s.board.footprints[0].ref]
    assert p["courtyard"]=="check" and "edge cuts" in p["hold"]


def test_both_sides_and_no_assumed_clearance(tmp_path):
    s = scene(tmp_path,track(0,10)+track(4,6,layer="B.Cu",net="Q"))
    r = assess(s,loads=LOADS)
    assert r["pairs"][0]["faces"][0]["crosses"]==[]
    assert r["pairs"][0]["faces"][0]["sheet"]
    assert "no width or clearance" in r["scope"]
