# SPDX-License-Identifier: GPL-3.0-or-later
"""A saved reference can yield, a fixed or endangered one cannot."""
import pytest

from haslam.review import assist, refine, stage
from haslam.review.__main__ import inspect
from haslam.review.dc import Snapshot
from test_review_dc import pcb, pad, track
from test_review_r8assist import EDGE, ID


def setup(tmp_path, *, bridge=False, low=.39, high=.85, width=.2):
    # The lower edge of a broad plane runs beside V. A narrow bridge can be lost.
    xy = [(1,low),(10,low),(10,4)]
    if bridge:
        xy += [(6,4),(6,high),(5,high),(5,4)]
    xy += [(1,4)]
    ring = "(pts "+" ".join(f"(xy {x} {y})" for x,y in xy)+")"
    source = pcb(tmp_path,EDGE+pad("A",0)+pad("B",11)+pad("C",2,3,net="G")+pad("D",9,3,net="G")
                 +track(0,11,width)[:-1]+f'(uuid "{ID}"))'
                 +f"""(zone (net "G") (layer "F.Cu") (uuid "00000000-0000-0000-0000-000000000087")
                 (min_thickness .15) (fill yes) (polygon {ring})
                 (filled_polygon (layer "F.Cu") {ring}))""")
    snapshot = Snapshot(source)
    loads = {"V":{"A.1":1., "B.1":-1.},"G":{"D.1":1.,"C.1":-1.}}
    report = inspect(snapshot,loads,pitch=.25,sections=True)
    policy = dict(assist.intent(snapshot,loads,{}),editable_nets=sorted(loads))
    return source,snapshot,report,policy,loads


REQUEST = {"tracks":{ID:1.8}}


def test_retain_conservative_option_and_stage_separate_width(tmp_path):
    path,s,report,policy,loads = setup(tmp_path)
    before = path.read_bytes()
    original = refine.project(s,report,REQUEST)["alternative"]
    assert original["tracks"][ID]<1.
    report["assist"] = assist.build(s,report,loads,policy,pitch=.25,edit=REQUEST)
    variants = report["assist"]["variants"]
    assert variants[0]["edit"]==original
    alternative, = [r for r in variants if r["kind"]=="refill-width"]
    assert alternative["edit"]["tracks"][ID]==1.8 and alternative["exposed_planes"]==["G"]
    root = tmp_path/"copy"
    receipt = stage.stage(s,report,alternative["id"],root)
    assert not receipt["refilled"] and path.read_bytes()==before
    assert "filled_polygon" not in (root/"board.kicad_pcb").read_text()


cases = pytest.mark.parametrize


@cases("permission",["locked","protected","compact","unauthorized","unsolved"])
@cases("net",["V","G"])
def test_no_override(tmp_path,permission,net):
    _,s,report,policy,loads = setup(tmp_path)
    if permission=="locked":
        (s.board.tracks if net=="V" else s.board.zones)[0].locked = True
    elif permission=="protected":
        policy["preserve_nets"] = [net]
    elif permission=="compact":
        policy["compact_nets"] = [net]
    elif permission=="unauthorized":
        policy["editable_nets"].remove(net)
    else:
        report["results"][net] = {"error":"unknown"}
    assert not refine.refill_trial(s,report,policy,REQUEST,{})


def test_predicted_reference_cut_abstains(tmp_path):
    _,s,report,policy,loads = setup(tmp_path,bridge=True)
    report["assist"] = assist.build(s,report,loads,policy,pitch=.25,edit=REQUEST)
    assert "disconnect" in report["assist"]["skipped"]["refill-width"]
    assert not any(t["kind"]=="refill-width" for t in report["assist"]["variants"])


def test_changed_but_connected_return_can_be_lossier(tmp_path):
    # Two synthetic resolved fills with a narrower conducting web after growth.
    # The live projection is only an extra option even when connectivity holds.
    path,s,r,policy,loads = setup(tmp_path,bridge=True,high=1.55)
    r["assist"] = assist.build(s,r,loads,policy,pitch=.25,edit=REQUEST)
    proposals = r["assist"]["variants"]
    chosen = next(t for t in proposals if t["kind"]=="refill-width")
    assert chosen["exposed_planes"]==["G"] and chosen!=proposals[0]
    assert "Refill" in next(t for t in assist.options(r)["trials"] if t["id"]==chosen["id"])["scope"]
    alt = tmp_path/"sample"
    alt.mkdir()
    _,other,new,_,_ = setup(alt,bridge=True,high=1.55,low=1.16,width=1.8)
    assert s.connectivity["split_nets"]==other.connectivity["split_nets"]==[]
    assert new["results"]["G"]["loss_W"]>r["results"]["G"]["loss_W"]
    assert new["results"]["V"]["loss_W"]<r["results"]["V"]["loss_W"]


def test_reserve_a_parent_stitch_and_respect_its_clearance(tmp_path):
    _,s,r,policy,loads = setup(tmp_path)
    via = dict(net="G",layers=["F.Cu","B.Cu"],at=[6,1.1],size=.6,drill=.3)
    parent = {"geometry":{"vias":[via]}}
    candidate = refine.refill_trial(s,r,policy,REQUEST,parent)
    assert candidate["request"]["geometry"]["vias"]==[via]
    assert .2<candidate["request"]["tracks"][ID]<1.8
    assert parent=={"geometry":{"vias":[via]}}


def links():
    pts = [(0,0),(.5,.4),(10.5,.4),(11,0)]
    return dict(geometry=dict(tracks=[dict(net="V",layer="F.Cu",start=a,end=b,width=.4)
                                      for a,b in zip(pts,pts[1:])]))


def test_missing_middle_link_is_a_separate_option(tmp_path):
    from copy import deepcopy
    path,s,r,policy,loads = setup(tmp_path)
    before = path.read_bytes()
    requested = links()
    original = deepcopy(requested)
    r["assist"] = assist.build(s,r,loads,policy,pitch=.25,edit=requested)
    variants = r["assist"]["variants"]
    projected = next(t for t in variants if t["kind"]=="projected")
    recovered, = [t for t in variants if t["kind"]=="refill-links"]
    assert len(projected["edit"]["geometry"]["tracks"])==2
    assert recovered["restored"]==1 and recovered["exposed_planes"]==["G"]
    assert len(recovered["edit"]["geometry"]["tracks"])==3
    dest = tmp_path/"branch"
    assert not stage.stage(s,r,recovered["id"],dest)["refilled"]
    assert path.read_bytes()==before and requested==original


def test_all_missing_links_required(tmp_path):
    _,s,r,policy,loads = setup(tmp_path)
    proposal = links()
    parent = refine.project(s,r,proposal)["alternative"]
    proposal["geometry"]["tracks"].append(dict(net="V",layer="F.Cu",start=(5,2),
                                              end=(2,3),width=.2))
    with pytest.raises(ValueError,match="entire requested"):
        refine.link_trial(s,r,policy,proposal,parent)
    assert not refine.link_trial(s,r,dict(policy,preserve_nets=["G"]),links(),parent)
    assert not refine.link_trial(s,r,dict(policy,compact_nets=["G"]),links(),parent)


def test_fully_preserved_reverse_direction_is_not_doubled(tmp_path):
    _,s,r,policy,loads = setup(tmp_path)
    proposal = links()
    reverse = links()
    for t in reverse["geometry"]["tracks"]:
        t["start"],t["end"] = t["end"],t["start"]
    assert refine.link_trial(s,r,policy,proposal,reverse) is None


def test_recovered_link_cannot_sever_a_return(tmp_path):
    _,s,r,policy,loads = setup(tmp_path,bridge=True)
    parent = refine.project(s,r,links())["alternative"]
    with pytest.raises(ValueError,match="disconnect"):
        refine.link_trial(s,r,policy,links(),parent)
