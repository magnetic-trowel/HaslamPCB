# SPDX-License-Identifier: GPL-3.0-or-later
"""An allowed net-tie set describes possible jumpers, not their physical state."""
import json

import pytest

from haslam.review import edit_screen, exchange, net_tie, trade
from haslam.review.__main__ import main
from haslam.review.dc import Snapshot
from haslam.review.readback import connection_context
from test_review_dc import pad, pcb, track
from test_review_r12_tie import metal, status, tie


def extra(i,x,n):
    return (f'(pad "{i}" smd rect (at {x} 0) (size 1 1) (layers "F.Cu") (net "{n}"))')


def fill(net, right):
    pts = f'(pts (xy -1.4 -.1) (xy {right} -.1) (xy {right} .1) (xy -1.4 .1))'
    return f'''(zone (net "{net}") (layer "F.Cu") (uuid "ebcd9377-5af7-4b7d-b038-8e658ee0c5fe")
                (connect_pads (clearance .2)) (min_thickness .1)
                (polygon {pts}) (filled_polygon (layer "F.Cu") {pts}))'''


def test_partial_bridge_is_not_a_three_way_connection(tmp_path):
    part = tie(group='"1,2,3"', extra=extra(3,3,"C"))
    snap = Snapshot(pcb(tmp_path,part))
    row = status(snap)
    assert row["status"] == "partial_local_bridge"
    assert row["bridges"] == [dict(layer="F.Cu",pads=["1","2"],nets=["A","B"])]
    assert row["unconfirmed_pads"] == ["3"]
    assert all(r["tie_pads"] == ["1","2"] for r in snap.connectivity["possible_shorts"])
    assert "joined_conductor_analysis_required" in str(snap.issues["A"])
    assert "joined_conductor_analysis_required" not in str(snap.issues["C"])
    assert "inspect_declared_net_tie" in str(snap.issues["C"])
    assert snap.connectivity["terminal_groups"]["C"] == [["JP.3"]]
    card = connection_context(snap.connectivity)["tie"]
    assert card["unconfirmed_pads"] == ["3"] and card["bridges"] == row["bridges"]


def test_disjoint_bridges_are_distinct_and_never_borrow_an_open_pad(tmp_path):
    part = tie(group='"1,2,3,4"', bridge=metal(-.75,.75)+metal(3.25,4.75),
               extra=extra(3,3,"C")+extra(4,5,"D"))
    snap = Snapshot(pcb(tmp_path,part))
    row = status(snap)
    assert row["status"] == "partial_local_bridge" and row["unconfirmed_pads"] == []
    assert sorted(b["pads"] for b in row["bridges"]) == [["1","2"],["3","4"]]
    assert sorted(b["nets"] for b in row["bridges"]) == [["A","B"],["C","D"]]
    # Pad 3 is a real member on this footprint, but on the other bridge.
    crossed = Snapshot(pcb(tmp_path,part+track(-2,-1,w=.6,net="C"),"crossed"))
    assert status(crossed)["external_contacts"][0]["net"] == "C"
    assert "possible_shorts" in net_tie.contact_holds(crossed.connectivity)


variants = pytest.mark.parametrize


@variants("copper,kind", [(track(-2,-1,w=.6,net="A"),"track"),(fill("A",-.55),"saved_fill")])
def test_positive_landing_inside_one_member_does_not_clear_the_hold(tmp_path,copper,kind):
    snap = Snapshot(pcb(tmp_path,tie()+copper))
    row = status(snap)
    landing, = row["pad_landings"]
    assert landing["kind"] == kind and landing["pad"] == "1" and landing["area_mm2"] > 0
    assert "external_contacts" not in row
    assert "foreign or unassigned copper contact" not in snap.issues["A"]
    assert "joined_conductor_analysis_required" in str(snap.issues["A"])
    assert net_tie.contact_holds(snap.connectivity) == {"joined_conductor_analysis_required":2}


@variants("copper", [
    fill("A",-.499), fill("B",-.55), track(-2,-1,w=.5,net="A"),
    '(via (at -.8 0) (size .4) (drill .1) (layers "F.Cu" "B.Cu") (net "A"))',
])
def test_uncovered_wrong_member_point_and_extra_drill_still_held(tmp_path,copper):
    snap = Snapshot(pcb(tmp_path,tie()+copper))
    assert status(snap)["external_contacts"]
    assert not status(snap).get("pad_landings")
    assert any("tie_ref" not in r for r in snap.connectivity["possible_shorts"])
    assert "possible_shorts" in net_tie.contact_holds(snap.connectivity)


def test_same_pair_short_visible_in_deltas_and_solver_stays_blocked(tmp_path,capsys):
    leg = pad("J",-4,net="A")
    before = pcb(tmp_path,tie()+leg+track(-4,-1,w=.6,net="A"),"before")
    after = pcb(tmp_path,tie()+leg+track(-4,-.6,w=.6,net="A"),"after")
    a,b = Snapshot(before), Snapshot(after)
    delta = edit_screen.connectivity_changes(a,b)
    assert delta["changes"] == [dict(kind="new possible short",layer="F.Cu",nets=["","A"])]
    assert not edit_screen.connectivity_changes(a,a)["count"]
    loads = tmp_path/"loads.json"
    loads.write_text('{"A":{"J.1":1,"JP.1":-1}}')
    main([str(before),"--loads",str(loads)])
    report = json.loads(capsys.readouterr().out)
    assert "joined_conductor_analysis_required" in str(report["results"]["A"]["error"])
    issues = trade.record(trade.measure(a,json.loads(loads.read_text()),{},.5))["issues"]
    assert "joined_conductor_analysis_required" in issues
    assert "possible_shorts" not in issues
    check,blocked = exchange.open_review(report)
    assert blocked and check["held"] and check["retain_input"]
    assert check["connection_holds"] == dict(joined_conductor_analysis_required=2)
    main([str(after),"--before",str(before),"--loads",str(loads)])
    report = json.loads(capsys.readouterr().out)
    assert report["change"]["possible_shorts"]["added"] == [["F.Cu","","A"]]
    assert "possible_shorts" in trade.record(trade.measure(b,json.loads(loads.read_text()),{},.5))["issues"]
    assert "foreign or unassigned copper contact" in report["results"]["A"]["error"]


def test_graphic_overlay_inside_pad_with_external_edge_is_not_a_landing(tmp_path):
    # A stepped fill has a positive interior overlap and a line protruding
    # along the graphic edge. Looking only at excess area would miss it.
    pts = '(pts (xy -1.4 -.1)(xy -.55 -.1)(xy -.55 .2)(xy 0 .2)(xy 0 .4)(xy -1.4 .4))'
    zone = f'''(zone (net "A") (layer "F.Cu") (uuid "91bb18e7-94cf-452c-aebc-eea3e7d18c21")
            (connect_pads (clearance .2)) (min_thickness .1)
            (polygon {pts}) (filled_polygon (layer "F.Cu") {pts}))'''
    snap = Snapshot(pcb(tmp_path,tie()+zone))
    row, = status(snap)["external_contacts"]
    assert row["area_mm2"] > 0 and row["outside_member_pad_mm2"] == 0
    assert row["inside_member_pad"] is False
    assert "foreign or unassigned copper contact" in snap.issues["A"]
