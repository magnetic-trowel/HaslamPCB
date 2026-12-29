# SPDX-License-Identifier: GPL-3.0-or-later
import copy

import pytest

from haslam.review.dc import Snapshot
from haslam.review.plane_access import predict
from test_review_dc import pad, pcb, track


def zone(layer="F.Cu", x=-1, end=11, net="V", *, extra=""):
    pts = f"(xy {x} -1) (xy {end} -1) (xy {end} 1) (xy {x} 1)"
    return f'(zone (net "{net}") (layer "{layer}") (polygon (pts {pts})) {extra})'


def transition(x):
    return f'(via (at {x} 0) (size .75) (drill .3) (layers "F.Cu" "B.Cu") (net "V"))'


def test_wrong_face_not_conductive(tmp_path):
    land = pad("A",0)+pad("B",10,layer="B.Cu")
    s = Snapshot(pcb(tmp_path,land+zone("B.Cu")))
    expected = copy.deepcopy(s.connectivity)
    roots = s._parent.copy()
    result = predict(s)
    assert not result["unsupported"] and not result["conditional"]
    a, = result["unreachable"]
    assert a["net"]=="V" and a["plane_layers"]==["B.Cu"]
    assert a["groups"]==[["A.1"],["B.1"]]
    assert a["witness"][0]==dict(layers=["F.Cu"],terminals=["A.1"],planes=[])
    assert a["witness"][1]["planes"]==["B.Cu"]
    assert s._parent==roots and s.connectivity==expected and predict(s)==result


parametrize = pytest.mark.parametrize


@parametrize("additional,reachable",[
    (zone("F.Cu"),False),
    (transition(4),False),
    (zone("F.Cu")+transition(4),True),
    (track(0,4)+transition(4),True),
    (track(0,4)+transition(5),False),
    (track(0,4)+transition(4).replace('(net "V")','(net "other")'),False),
])
def test_same_net_needs_plated_or_explicit_bridge(tmp_path,additional,reachable):
    land = pad("A",0)+pad("B",10,layer="B.Cu")
    s = Snapshot(pcb(tmp_path,land+zone("B.Cu")+additional))
    result = predict(s)
    assert bool(result["conditional"])==reachable
    if "other" in additional:
        assert s.connectivity["possible_shorts"]
        assert result["unsupported"]  # parent handles explicit shorts
    else:
        assert not result["unsupported"]
        assert bool(result["unreachable"])!=reachable


def test_through_pad_reaches_plane_on_opposite_face(tmp_path):
    plated = ('(footprint "Terminal" (layer "F.Cu") (at 1 0) (property "Reference" "A") '
              '(pad "1" thru_hole circle (at 0 0) (size 1 1) (drill .4) '
              '(layers "*.Cu") (net "V")))')
    s = Snapshot(pcb(tmp_path,plated+pad("B",10,layer="B.Cu")+zone("B.Cu")))
    assert predict(s)["conditional"]==["V"]


@parametrize("additional,reachable",[
    ("",False), (zone(x=3,end=7),True), (track(3,7),True),
    (zone(x=3,end=7,layer="B.Cu"),False),
    (zone(x=4,end=6),True),  # optimistic tangent join, native refill still required
    (zone(x=3,end=7,net="other"),False),
])
def test_disjoint_plane_envelopes(tmp_path,additional,reachable):
    split = zone(end=4)+zone(x=6)
    s = Snapshot(pcb(tmp_path,pad("A",0)+pad("B",10)+split+additional))
    result = predict(s)
    assert not result["unsupported"]
    assert bool(result["conditional"])==reachable
    assert bool(result["unreachable"])!=reachable


def test_no_claim_for_unrelated_or_solved_net(tmp_path):
    s = Snapshot(pcb(tmp_path,pad("A",0)+pad("B",10)+zone(net="other")))
    assert s.connectivity["split_nets"]==["V"]
    assert not any(predict(s)[k] for k in ("conditional","unsupported","unreachable"))
    s = Snapshot(pcb(tmp_path,pad("A",0)+pad("B",10)+track(0,10)+zone("B.Cu")))
    assert not any(predict(s)[k] for k in ("conditional","unsupported","unreachable"))


@parametrize("extra",[
    '(filled_polygon (layer "F.Cu") (pts (xy 0 -.4) (xy 1 -.4) (xy 1 0)))',
    '(attr (teardrop))',
])
def test_stale_or_generated_fill_requires_native_check(tmp_path,extra):
    s = Snapshot(pcb(tmp_path,pad("A",0)+pad("B",10)+zone(end=2,extra=extra)))
    result = predict(s)
    assert not result["conditional"] and not result["unreachable"]
    assert result["unsupported"][0]["net"]=="V"


@parametrize("zone_object",[
    '(zone (net "V") (layer "B.Cu") (polygon (pts (xy 0 0) (xy 1 0))))',
    '(zone (net "V") (layer "B.Cu") (polygon (pts (xy 0 0) (xy 1 1) (xy 0 1) (xy 1 0))))',
    zone("B.Cu",extra='(polygon (pts (xy 2 0) (xy 3 .5) (xy 3 0)))'),
])
def test_dropped_or_simplified_outlines_abstain(tmp_path,zone_object):
    s = Snapshot(pcb(tmp_path,pad("A",0)+pad("B",10)+zone_object))
    result = predict(s)
    assert result["unsupported"][0]["net"]=="V" and not result["unreachable"]


def test_changing_source_during_plane_check_abstains(tmp_path):
    path = pcb(tmp_path,pad("A",0)+pad("B",10)+zone("B.Cu"))
    s = Snapshot(path)
    path.write_text(path.read_text().replace('layer "B.Cu"','layer "F.Cu"'))
    result = predict(s)
    assert result["unsupported"][0]["net"]=="V" and not result["unreachable"]


def test_unrelated_multi_ring_zone_cannot_hide_an_isolated_terminal(tmp_path):
    other = zone("B.Cu",net="other",extra='(polygon (pts (xy 2 0) (xy 3 .5) (xy 3 0)))')
    s = Snapshot(pcb(tmp_path,pad("A",0)+pad("B",10)+other+zone("B.Cu")))
    assert predict(s)["unreachable"][0]["net"]=="V"
