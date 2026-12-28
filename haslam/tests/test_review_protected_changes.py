# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Explain exact protected changes without silently relaxing protection."""
from copy import deepcopy
from dataclasses import replace
import json

import pytest
import shapely as sh

from haslam.review.access_guard import protected_changes
from haslam.review.trade import preserved
from test_review_r8stage import inputs


def difference(a, b, fixed=("G",)):
    changed = protected_changes(a,b,fixed)
    assert bool(changed) == (preserved(a,fixed)!=preserved(b,fixed))
    json.dumps(changed,allow_nan=False)
    return changed


def test_unchanged_or_unprotected_skips_fill_unions(tmp_path,monkeypatch):
    _,a,_ = inputs(tmp_path)
    b = deepcopy(a)
    b.board.zones[0].uuid="different"
    b.board.tracks[0].width=.5
    b.fills["G"]["B.Cu"]=[g.reverse() for g in b.fills["G"]["B.Cu"]]
    monkeypatch.setattr(sh,"union_all",lambda *args,**kwargs: pytest.fail("unchanged fill union"))
    assert not difference(a,b)


def test_show_only_changed_protected_layers_and_count_holes(tmp_path):
    _,a,_ = inputs(tmp_path)
    b = deepcopy(a)
    native, = a.fills["G"]["B.Cu"]
    reduced = native.difference(sh.box(1,-.5,2,.5)).difference(sh.box(3,-1,4,1))
    b.fills["G"]["B.Cu"] = list(sh.get_parts(reduced))
    result = difference(a,b)
    layer, = result["layers"]
    assert layer==dict(net="G",layer="B.Cu",changes=["saved_fill"],
                       before=dict(regions=1,holes=0),after=dict(regions=2,holes=1),
                       fill_symmetric_difference_mm2=3.,fill_topology_available=True)
    assert result["fill_symmetric_difference_mm2"]==3.
    # Count missing evidence separately. It cannot become a zero change.
    b.saved = replace(b.saved,layers=tuple(replace(r,status="refill_required") for r in b.saved.layers))
    result = difference(a,b)
    layer, = result["layers"]
    assert layer["before"] and layer["after"] is None and not layer["fill_topology_available"]
    assert layer["fill_symmetric_difference_mm2"] is result["fill_symmetric_difference_mm2"] is None


def test_tiny_or_zero_union_change_keeps_exact_lock(tmp_path):
    _,a,_ = inputs(tmp_path)
    a.board.zones[0].locked=True
    b = deepcopy(a)
    b.fills["G"]["B.Cu"]=[sh.box(-1,-1,3,1),sh.box(3,-1,12,1)]
    report = difference(a,b,())
    assert report["layers"][0]["changes"]==["saved_fill"]
    assert report["fill_symmetric_difference_mm2"]==0.
    b.fills["G"]["B.Cu"]=[sh.box(-1,-1,12-1e-6,1)]
    report = difference(a,b,())
    assert report["fill_symmetric_difference_mm2"]==pytest.approx(2e-6)
    b.fills["G"]["B.Cu"]=[sh.Polygon([(0,0),(1,1),(0,1),(1,0)])]
    report = difference(a,b,())
    assert not report["layers"][0]["fill_topology_available"]
    assert report["fill_symmetric_difference_mm2"] is None


def test_locked_solid_zone_and_pose_changes_are_distinct(tmp_path):
    _,a,_ = inputs(tmp_path)
    a.board.tracks[0].locked=True
    b = deepcopy(a)
    b.board.tracks[0].width=.22
    b.board.zones[0].priority+=1
    b.board.footprints[0].locked=True
    report = difference(a,b)
    assert report["other"]==["locked_poses"]
    assert [(r["net"],r["layer"],r["changes"]) for r in report["layers"]]==[
        ("G","B.Cu",["zone"]), ("V","F.Cu",["solid"])]
    assert report["fill_symmetric_difference_mm2"]==0.
