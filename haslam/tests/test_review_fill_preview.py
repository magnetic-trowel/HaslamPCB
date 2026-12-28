# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Tentative relief and return topology checks must never mutate the input."""
from haslam.review.dc import Snapshot
from haslam.review.edit_screen import evaluate

from test_review_dc import pad, pcb, track


def plane(tmp_path, *, web=.15, extra=""):
    items = (pad("A",0) + pad("B",10) + pad("C",5,-4,net="P") + pad("D",5,4,net="P") +
             f'''(zone (net "V") (layer "F.Cu") (uuid "79d5042f-3678-48dc-b488-19c332068e64")
          (connect_pads yes (clearance 0.20)) (min_thickness {web})
          (polygon (pts (xy -1 -2)(xy 11 -2)(xy 11 2)(xy -1 2)))
          (filled_polygon (layer "F.Cu") (pts (xy -1 -2)(xy 11 -2)(xy 11 2)(xy -1 2))))'''+extra)
    return Snapshot(pcb(tmp_path,items))


def line(a, b, layer="F.Cu", net="P"):
    return dict(net=net,layer=layer,start=a,end=b,width=.4)


def check(s, **geometry):
    return evaluate(s,dict(geometry=geometry),editable=["P","V"],preview_fill=True)


def test_new_split_on_a_clear_edit(tmp_path):
    s = plane(tmp_path)
    rows = check(s, tracks=[line([5,-4],[5,4])])
    assert not rows["conflict_count"]
    assert rows["fill_preview"]["splits"] == [
        dict(net="V",groups=2,examples=[["A.1"],["B.1"]])]
    assert "V" not in s.connectivity["split_nets"]
    assert "fill_preview" not in check(s, tracks=[line([5,-4],[5,4],layer="B.Cu")])
    # Touching the same pour in two distant places, with a bridge left.
    rows = check(s, tracks=[line([5,-4],[5,-1]),line([5,4],[5,1])])
    assert not rows["fill_preview"]["split_count"]


def test_minimum_web_and_joint_cuts(tmp_path):
    one = line([5,-4],[5,-.45])
    other = line([5,4],[5,.45])
    s = plane(tmp_path,web=.18)
    assert not check(s,tracks=[one])["fill_preview"]["split_count"]
    assert check(s,tracks=[one,other])["fill_preview"]["split_count"]==1
    assert not check(plane(tmp_path,web=.05),tracks=[other,one])["fill_preview"]["split_count"]


def test_existing_and_new_plated_detour(tmp_path):
    jump = track(1,9,y=0,layer="B.Cu")
    via = lambda x:f'(via (at {x} 0)(size 1)(drill .4)(layers "F.Cu" "B.Cu")(net "V"))'
    cut = [line([5,-4],[5,4])]
    existing = plane(tmp_path,extra=jump+via(1)+via(9))
    assert not check(existing,tracks=cut)["fill_preview"]["split_count"]
    barrel = lambda x:dict(net="V",at=[x,0],size=1,drill=.4,layers=["F.Cu","B.Cu"])
    add = cut+[line([1,0],[9,0],net="V",layer="B.Cu")]
    s = plane(tmp_path)
    assert check(s,tracks=add,vias=[barrel(1)])["fill_preview"]["split_count"]
    assert not check(s,tracks=add,vias=[barrel(9),barrel(1)])["fill_preview"]["split_count"]


def test_unfilled_outline_cannot_restore_contact(tmp_path):
    s = plane(tmp_path)
    cover = dict(net="V",layer="F.Cu",ring=[[-1,-1],[11,-1],[11,1],[-1,1]])
    result = check(s,tracks=[line([5,-4],[5,4])],pours=[cover])
    assert result["fill_preview"]["split_count"]==1
    s.zones["V"].add("refill_required")
    unsafe = check(s,tracks=[line([5,-4],[5,4])])["fill_preview"]
    assert "unavailable" in unsafe and "splits" not in unsafe
