# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Finite metal contacts in the saved geometry, independent of ideal electrodes."""
import pytest
import shapely as sh

from haslam.review.dc import Snapshot, _finite_joins
from test_review_dc import pad, pcb, track


DRIVE = {"A.1": 1., "B.1": -1.}


def via_case(tmp_path,x=.8,bridge=False):
    # The exposed via land is just tangent at x = 0.5. Its barrel is the
    # only way to reach B. The optional front trace overlaps both lands.
    metal = pad("A",0)+pad("B",3,layer="B.Cu")
    metal += f'(via (at {x} 0)(size .6)(drill .3)(layers "F.Cu" "B.Cu")(net "V"))'
    metal += track(x,3,w=.2,layer="B.Cu")
    if bridge:
        metal += track(0,x,w=.2)
    return Snapshot(pcb(tmp_path,metal))


def test_no_current_through_a_single_point(tmp_path):
    bare = via_case(tmp_path)
    assert bare.connectivity["split_nets"] == ["V"]
    limit, = bare.connectivity["contact_limits"]
    assert limit["net"]=="V" and not limit["alternate_path"]
    assert len(limit["electrodes"]) == 2 and "A.1" in limit["electrodes"]
    assert limit["xy_mm"] == pytest.approx([.5,0])
    for h in (.5,.25):
        assert "disconnected" in bare.solve("V",DRIVE,pitch=h)["error"]
    good = via_case(tmp_path,bridge=True)
    assert not good.connectivity["split_nets"]
    assert good.connectivity["contact_limits"][0]["alternate_path"]
    for h in (.5,.25):
        result = good.solve("V",DRIVE,pitch=h)
        assert result["loss_W"] > 0 and abs(result["vias"][0][3])==pytest.approx(1.)


def test_contact_evidence_survives_the_short_handoff(tmp_path):
    from haslam.review import trade, actions
    from haslam.review.summary import present
    def report(bridge):
        return trade.measure(via_case(tmp_path,bridge=bridge),{"V":DRIVE},{},.25)
    bad = report(False)
    for render in (present,actions.compact,actions.next_step):
        view = render(bad)
        assert view["contact_limits"]["without_alternate"]==1
        assert view["contact_limits"]["witness"]["layer"]=="F.Cu"
        assert "trial" not in view
    good = report(True)
    info = actions.next_step(good)["contact_limits"]
    assert info["without_alternate"]==0 and info["by_net"]=={"V":1}
    r=trade.record(good)
    assert not r["issues"]
    for render in (trade.compact,trade.decision,trade.table):
        assert render(trade.rank({"a":r,"b":r},"a"))["contact_limits"]==info


def test_separation_true_overlap_and_shared_edge(tmp_path):
    gap = via_case(tmp_path,x=.800001)
    assert gap.connectivity["split_nets"]==["V"]
    assert "error" in gap.solve("V",DRIVE)
    joined = via_case(tmp_path,x=.799999)
    assert not joined.connectivity.get("contact_limits")
    assert not joined.connectivity["split_nets"]
    assert joined.solve("V",DRIVE)["loss_W"]>0
    edge = Snapshot(pcb(tmp_path,pad("A",0)+pad("B",1)))
    assert not edge.connectivity["split_nets"] and not edge.connectivity.get("contact_limits")
    corner = Snapshot(pcb(tmp_path,pad("A",0)+pad("B",1,1)))
    assert corner.connectivity["split_nets"]==["V"]
    assert "error" in corner.solve("V",DRIVE)
    # An intermediate land provides finite interfaces to both other
    # terminals. The three contacts are now one terminal group.
    chain = Snapshot(pcb(tmp_path,pad("A",0)+pad("B",1,1)+pad("C",.5,.5)))
    assert chain.connectivity["terminal_groups"]=={"V":[["A.1","B.1","C.1"]]}
    assert chain.connectivity["contact_limits"][0]["alternate_path"]


def test_precision_only_filters_unresolvable_contact_dimensions():
    slab=sh.box(-1,-1,0,1)
    spans=[sh.box(x,-.1,.5,.1) for x in (-.02e-6,-1e-6,0)]
    parts=[slab,*spans,sh.box(0,1,.5,1.5)]
    pairs=[(0,i) for i in range(1,len(parts))]
    results=list(_finite_joins(parts,pairs*130))
    assert len(results)==520
    assert [x is None for i,j,x in results]==[False,True,True,False]*130
