# SPDX-License-Identifier: GPL-3.0-or-later
"""Direction, evidence, abstention and noninterference on a blank."""
import json

import pytest

from haslam.review import layout_pickup as pickup, sketch, draft
from haslam.review.dc import Snapshot
from test_review_r10drawing import blank, STOP


def pair(path,extra=""):
    # Two planar closed loops with different component footprints at each end.
    sense = "".join(f"""(footprint "Sense" (layer "F.Cu") (at {x} 8)
        (property "Reference" "S{i}")
        (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net "A"))
        (pad "2" smd rect (at 0 2) (size 1 1) (layers "F.Cu") (net "B")))"""
        for i,x in enumerate((2,18),1))
    f = blank(path,sense+extra)
    net = dict(net_settings=dict(classes=[dict(name="Default",track_width=.25,clearance=.15)]))
    f.with_suffix(".kicad_pro").write_text(json.dumps(net))
    return Snapshot(f)


REQUEST = dict(drive=[["P","J1.1","J2.1"],["N","J2.2","J1.2"]],
               receiver=[["A","S1.1","S2.1"],["B","S2.2","S1.2"]])
SPEC = dict(fixed=["J1","S1","S2"],requested={"J2":[17,4,0]},limit=1)
CHECKS = dict(loops={"control":REQUEST})


def test_both_orderings_reciprocal_and_reversal_keeps_magnitude(tmp_path):
    s = pair(tmp_path)
    old = pickup.project(s,REQUEST)
    assert old["status"]=="projection",old
    assert len(old["scenarios"])==4 and old["polarity_consistent"]
    assert old["magnitude_span_nH"][0]>0
    assert old["shared_nets"]==[]
    reverse = dict(REQUEST,receiver=[[n,b,a] for n,a,b in reversed(REQUEST["receiver"])])
    backwards = pickup.project(s,reverse)
    dual = pickup.project(s,dict(drive=REQUEST["receiver"],receiver=REQUEST["drive"]))
    for a,b,c in zip(old["scenarios"],backwards["scenarios"],dual["scenarios"]):
        for k in ("partial_nH","closed_nH"):
            assert a[k]==pytest.approx(-b[k])
            assert a[k]==pytest.approx(c[k])
    assert not s.board.tracks and not s.board.vias


def test_unobtainable_nominal_width_never_falls_back_to_a_flyline(tmp_path):
    wall = STOP.replace("(size 2 2)","(size 2 11.7)").replace("(at 10 4)","(at 10 6)")
    result = pickup.project(pair(tmp_path,wall),REQUEST)
    assert result["status"]=="unresolved" and "no provisional" in result["reason"]
    assert "magnitude_span_nH" not in result


def test_projection_has_no_placement_or_route_authority(tmp_path):
    s = pair(tmp_path)
    source = s.board.path
    base,with_hint = [sketch.planning(s,spec,solve=True,loads={},checks=CHECKS)
                      for spec in [SPEC,dict(SPEC,pickup="control")]]
    assert base["request_sha256"]!=with_hint["request_sha256"]
    assert "pickup" not in sketch.compact(base).get("routing",{})
    summary = sketch.compact(with_hint)["routing"]["pickup"]
    assert summary["status"]=="projection" and "scenarios" not in summary
    left,right = [report["placement"]["alternatives"][0] for report in (base,with_hint)]
    assert left["place"]==right["place"] and left["id"]==right["id"]
    for i,report in enumerate((base,with_hint)):
        token = sketch.stage_layout(s,report,left["id"],tmp_path/str(i))
        if not i:
            expected = token["board_sha256"]
        else:
            assert token["board_sha256"]==expected
    layout = dict(SPEC,pickup="control")
    layout.pop("limit")
    paths = {"traces":[[n,"F.Cu",.25,a,b] for legs in REQUEST.values() for n,a,b in legs]}
    result = draft.compose(source,dict(layout=layout,paths=paths),loads={},checks=CHECKS)
    assert result["ready"] and draft.compact(result)["pickup"]==summary


parametrize = pytest.mark.parametrize


@parametrize("patch",[
    {"receiver":[]},
    {"receiver":[["A","S1.1","S2.1"]]},
    {"receiver":[["A","S1.1","S2.1"],["B","S1.2","S2.2"]]},
    {"external_links":[["S2.2","S2.1"]]},
    {"wrong":.001}])
def test_cannot_guess_orientation_or_closure(tmp_path,patch):
    with pytest.raises(ValueError):
        pickup.project(pair(tmp_path),dict(REQUEST,**patch))


def test_split_plane_or_multi_contact_is_explicit(tmp_path):
    zone = """(zone (net "N") (layer "B.Cu") (uuid "00000000-0000-0000-0000-000000000098")
       (min_thickness 0.15) (fill yes)
       (polygon (pts (xy 1 1) (xy 9 1) (xy 9 11) (xy 1 11))))"""
    s = pair(tmp_path,zone)
    r = pickup.project(s,REQUEST)
    assert r["status"]=="unresolved" and "reference sheet" in r["reason"]
    disconnected = pair(tmp_path,zone.replace("(xy 9 ","(xy 19 "))
    disconnected.board.zones[0].connect = "none"
    assert "reference sheet" in pickup.project(disconnected,REQUEST)["reason"]
    s = pair(tmp_path)
    s.pads["P"][0][2].append("B.Cu")
    assert "contact layer" in pickup.project(s,REQUEST)["reason"]
    explicit = dict(REQUEST,contact_layers={"J1.1":"F.Cu"})
    assert pickup.project(s,explicit)["status"]=="projection"
    assert pickup.project(s,dict(explicit,receiver=REQUEST["drive"]))["shared_nets"]==["N","P"]
