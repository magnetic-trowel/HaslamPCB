# SPDX-License-Identifier: GPL-3.0-or-later
"""Pad numbers do not establish whether a mechanical object exists."""
from copy import deepcopy
from dataclasses import replace

import pytest
import shapely as sh

from haslam.review import sketch
from haslam.review.intent import fixed_geometry, with_fixed_objects
from haslam.review.layout_seat import seat
from haslam.stage import mechanics
from test_review_r8settle import make


def fixture(tmp_path):
    view=make(tmp_path)
    a,b=view.board.footprints
    a.courtyard=[sh.box(-1,-1,1,1)]
    a.locked=True
    for i,x in enumerate((-5.,9.)):
        view.board.footprints.append(replace(a,uuid=f"private-{i}",ref="G***",pads=[],
                                             locked=False,x=x))
    return view


def test_fixed_collision_agrees_across_sketch_search_seating_and_reset(tmp_path):
    s=fixture(tmp_path)
    def ask(solve,**kw):
        return sketch.planning(s,kw,solve=solve,loads={},checks={})
    brief=ask(False)
    info,=brief["geometry"]["fixed_geometry"]
    assert "private-" not in str(brief["geometry"])
    assert info["status"]=="approval_required" and info["pair"]==["A","fixed-art-1"]
    blocked=ask(True)
    assert not blocked["placement"]["alternatives"]
    assert blocked["placement"]["fixed_geometry"]==[info]
    assert blocked["placement"]["padless"]=={"fixed-art-1":{"F":"courtyard"},
                                             "fixed-art-2":{"F":"courtyard"}}
    obj=seat(s,{"B":[4.,0.,0.]},["A"],[],loads={},checks={})
    assert not obj["ready"] and info in obj["diagnostics"]
    approval={k:info[k] for k in ("side","pair","witness")}
    approval["source"]="fixture-specific clearance review"
    assert ask(True,fixed_overlaps=[approval])["placement"]["fixed_geometry"][0]["status"]=="approved"
    s.board.footprints[-2].x+=.01
    with pytest.raises(ValueError,match="stale"):
        ask(False,fixed_overlaps=[approval])


def test_inferred_padless_extent_is_advisory_unknown_is_visible(tmp_path):
    s=fixture(tmp_path)
    a,_,q,r=s.board.footprints
    q.body,q.courtyard=q.courtyard,[]
    r.courtyard=r.body=[]
    plan=sketch.planning(s,{},solve=True,loads={},checks={})["placement"]
    assert plan["fixed_geometry"][0]["status"]=="advisory"
    assert plan["padless"]["fixed-art-2"]=={}
    assert plan["alternatives"]
    assert any("padless" in q for q in plan["coverage"]["pending"])
    q.side="B"
    assert not fixed_geometry(with_fixed_objects(s.board,{"A":a}))
    q.courtyard_back=q.body
    assert fixed_geometry(with_fixed_objects(s.board,{"A":a}))[0]["status"]=="approval_required"


def test_padless_reset_identity_and_repeated_reference(tmp_path):
    b=fixture(tmp_path).board
    anchors=mechanics.anchor_parts(b)
    check=mechanics.inspect(b,anchors)
    assert check["overlap"] and not check["clear"]
    c=deepcopy(b)
    c.footprints.reverse()
    mechanics._verify_reset(b,c,anchors)
    c.footprints[0].x+=1
    with pytest.raises(ValueError,match="fixed object"):
        mechanics._verify_reset(b,c,anchors)
    missing=deepcopy(b)
    missing.footprints.pop()
    with pytest.raises(ValueError,match="fixed object"):
        mechanics._verify_reset(b,missing,anchors)
