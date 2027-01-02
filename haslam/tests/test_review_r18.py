# SPDX-License-Identifier: GPL-3.0-or-later
import pytest
import shapely as sh
from haslam.review.joint_search import sections
from haslam.review.evolution import validate
from haslam.review.selection import queue,shift
from haslam.review.layout_search import propose
from test_review_r10layout import fixture, LOADS, CHECKS
from test_review_r17 import OPTS


def test_one_sided_space():
    full=sh.box(-1,-.1,11,2)
    cut=full-sh.box(3,.3,6,1)
    a,b=[0,0],[10,0]
    left=sections(a,b,.2,full,.2)
    right=sections(b,a,.2,full,.2)
    assert [v for _,v in left]==pytest.approx([v for _,v in reversed(right)])
    assert max(v for _,v in left)==pytest.approx(2.1)
    assert sections(a,b,.2,cut,.2)[22][1]==pytest.approx(.4)


def test_joint(tmp_path):
    s=fixture(tmp_path)
    spec=dict(fixed=["J","P"],route_trials=True,limit=5)
    initial=propose(s,spec,loads=LOADS,checks=CHECKS)["alternatives"][1]
    opts=dict(OPTS,j_eff_A_mm2={"IN":22.})
    spec.update(evolve=opts,requested=initial["place"])
    plan=propose(s,spec,loads=LOADS,checks=CHECKS)
    assert plan==propose(s,spec,loads=LOADS,checks=CHECKS)
    assert plan["exit_plan"]["evolved"]!=initial["id"]
    assert plan["evolution"]["pressure_nets"]==["IN"]
    for row in plan["alternatives"]:
        assert "grown_feed" in row["estimates"]
        assert not set(row["place"])&set(spec["fixed"])
        for g in row["routing"]["growth"].values():
            assert g["grown_squares"]<=g["nominal_squares"]+1e-9
    for invalid in ({"V":5},{"IN":float("nan")},{"IN":True},None):
        with pytest.raises(ValueError):
            validate(dict(opts,j_eff_A_mm2=invalid),LOADS,5)


def test_shift_never_crosses_zero():
    key="copper_partial_pH/main"
    doc=dict(order=["p","q"],measurements={key:[[4,6],[3,5]]},signed={key:{"p":[4,6],"q":[3,5]}})
    assert shift([doc],key,"p","q")=="lower"
    assert shift([doc,dict(doc,order=["q","p"])],key,"p","q") is None
    doc["signed"][key]["q"]=4.
    assert shift([doc],key,"p","q")=="lower"
    doc["signed"][key]["q"]=-4.
    assert shift([doc],key,"p","q") is None
    doc["signed"][key]["q"]=[-3,5]
    assert shift([doc],key,"p","q") is None


def test_specialist_and_hold():
    doc=dict(order=["p","q","r"],baseline="p",board_sha256=dict(p="p",q="q",r="r"),
             retained=["q","r"])
    columns={"dc_uW":{"p":8,"q":3,"r":5},"board_K":{"p":6,"q":1,"r":5}}
    electric={"SW":{"victim_pF/A":{"p":9,"q":6,"r":1}}}
    plan=queue(doc,columns,electric)
    assert plan["first"]=="q" and "r" in plan["alternatives"]
    assert set(plan["retain"])==set(doc["order"])
    assert queue(dict(doc,holds=["refill"]),columns,electric) is None


def test_invalid_refinement_withdraws_without_false_conflict():
    from haslam.review.selective import verify
    hashes={"a":"a","b":"b"}
    parent=dict(order=["a","b"],baseline="a",board_sha256=hashes,holds={},charge={},
                measurements={"board_K":[1.,2.]},only_separated_minimum={"board_K":"a"})
    holds={"missing":["transfer"]}
    verify(parent,dict(boards=hashes),["board_K"],lambda spec:dict(parent,holds=holds))
    assert parent["holds"]==dict(verification=["refinement held"])
    check=parent["verification"]
    assert check["refinement_holds"]==holds and check["conflicts"]==[]
    assert check["withdrawn"]==["board_K"]
    assert not parent["only_separated_minimum"]
