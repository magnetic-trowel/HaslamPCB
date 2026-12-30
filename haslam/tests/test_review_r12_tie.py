# SPDX-License-Identifier: GPL-3.0-or-later
"""A tie declaration is neither a physical jumper nor a global short waiver."""
import json

import pytest

from haslam.review.dc import Snapshot
from test_review_dc import pad, pcb, track


def metal(x1, x2, y1=-.2, y2=.2):
    return f'''(fp_rect (start {x1} {y1}) (end {x2} {y2})
       (stroke (width 0) (type default)) (fill yes) (layer "F.Cu"))'''


def tie(*, bridge=None, ref="JP", group='"1, 2"', x=0, y=0, extra="", offset=1, dy=0):
    if bridge is None:
        bridge = metal(-.75, .75)
    return f'''(footprint "Tie" (layer "F.Cu") (at {x} {y})
        (property "Reference" "{ref}") (net_tie_pad_groups {group})
        {bridge}
        (pad "1" smd rect (at -1 0) (size 1 1) (layers "F.Cu") (net "A"))
        (pad "2" smd rect (at {offset} {dy}) (size 1 1) (layers "F.Cu") (net "B"))
        {extra})'''


def status(s):
    return s.connectivity["net_ties"][0]


def test_local_bridge_has_a_hold_and_per_net_solve_stays_unavailable(tmp_path):
    s = Snapshot(pcb(tmp_path, tie()+pad("J",-4,net="A")+track(-4,-1.25,net="A")))
    row = status(s)
    assert row["ref"] == "JP" and row["pads"] == ["1","2"] and row["nets"] == ["A","B"]
    assert row["status"] == "local_metal_bridge"
    assert len(row["contacts"]) == 2 and "external_contacts" not in row
    assert all(c["area_mm2"] > 0 and c["layer"] == "F.Cu" for c in row["contacts"])
    shorts = s.connectivity["possible_shorts"]
    assert len(shorts) == 2 and all(r["tie_ref"] == "JP" for r in shorts)
    assert "joined_conductor_analysis_required" in str(s.solve("A",{"J.1":1,"JP.1":-1})["error"])
    assert s.connectivity["terminal_groups"]["A"] == [["J.1","JP.1"]]
    assert s.connectivity["terminal_groups"]["B"] == [["JP.2"]]
    json.dumps(s.connectivity, allow_nan=False)


cases = pytest.mark.parametrize


@cases("bridge,offset,dy,expected",[
    ("", 0, 0, "local_metal_bridge"),                # pads share an edge
    ("", 0, 1, "unresolved"),                        # only a vertex
    ("", 1, 0, "unresolved"),                        # no copper between them
    (metal(-.75,-.1)+metal(.1,.75),1,0,"unresolved"),
    (metal(-.75,.1)+metal(-.1,.75),1,0,"local_metal_bridge"),
])
def test_contacts_require_a_finite_owner_only_path(tmp_path, bridge, offset, dy, expected):
    s = Snapshot(pcb(tmp_path, tie(bridge=bridge,offset=offset,dy=dy)))
    assert status(s)["status"] == expected
    if expected == "unresolved":
        assert all("tie_ref" not in r for r in s.connectivity["possible_shorts"])
        assert all("inspect_declared_net_tie" in str(s.issues[net]) for net in ("A","B"))


def test_missing_repeat_or_extra_pad_never_earns_a_waiver(tmp_path):
    extra = '(pad "3" smd rect (at 0 0) (size .4 .4) (layers "F.Cu") (net "OUT"))'
    for i, component in enumerate((tie(group='"1,3"'), tie(group='"1,2" "1,3"'),
                                   tie(extra=extra), tie()+tie(x=9))):
        s = Snapshot(pcb(tmp_path, component, f"bad{i}"))
        assert all(r["status"] == "unresolved" for r in s.connectivity["net_ties"])
        assert s.connectivity["possible_shorts"]
        assert not any("tie_ref" in r for r in s.connectivity["possible_shorts"])


def test_extra_contacts_outside_member_land_stay_flagged(tmp_path):
    s = Snapshot(pcb(tmp_path, tie()+track(-2,0,net="A")))
    extra, = status(s)["external_contacts"]
    assert extra["net"] == "A" and extra["outside_member_pad_mm2"] > 0
    assert "foreign or unassigned copper contact" in s.issues["A"]
    a, = [r for r in s.connectivity["possible_shorts"] if r["nets"] == ("","A")]
    assert "tie_ref" not in a


@cases("first", [False,True])
def test_net_names_do_not_exempt_other_locations_or_owners(tmp_path, first):
    other = pad("X",7,net="A") + pad("Y",7,net="B")
    owner = tie(bridge="", offset=0)
    s = Snapshot(pcb(tmp_path, other+owner if first else owner+other))
    assert status(s)["status"] == "local_metal_bridge"
    contact, = s.connectivity["possible_shorts"]
    assert contact["xy_mm"][0] == pytest.approx(7) and "tie_ref" not in contact
    assert "foreign or unassigned copper contact" in s.issues["B"]


def test_another_footprint_cannot_supply_bridge_or_hold_unrelated_net(tmp_path):
    other = f'(footprint "Logo" (layer "F.Cu")(at 0 0)(property "Reference" "LOGO"){metal(-.75,.75)})'
    objects = tie(bridge="")+other+pad("P",-3,4)+pad("Q",3,4)+track(-3,3,y=4)
    s = Snapshot(pcb(tmp_path, objects))
    assert status(s)["status"] == "unresolved"
    assert all("tie_ref" not in r for r in s.connectivity["possible_shorts"])
    assert s.solve("V",{"P.1":1,"Q.1":-1})["loss_W"] > 0


def test_rotated_back_face_and_unowned_point_contact(tmp_path):
    obj = tie().replace('"F.Cu"', '"B.Cu"').replace("(at 0 0)", "(at 5 3 90)", 1)
    s = Snapshot(pcb(tmp_path,obj))
    assert status(s)["status"] == "local_metal_bridge"
    assert {row["layer"] for row in status(s)["contacts"]} == {"B.Cu"}
    other = Snapshot(pcb(tmp_path,tie()+track(-4,-1,net="A"),"point"))
    assert status(other)["external_contacts"][0]["area_mm2"] == 0
    assert "foreign or unassigned copper contact" in other.issues["A"]


def test_joined_physics_has_a_cross_term_even_when_both_logical_loads_balance(tmp_path):
    # An explicitly joined 35 µm sheet. Two 19-square rails connect by
    # 3-square links at both ends, between four ideal 1 mm square lands.
    metal = "".join(pad(r,x,y) for r,x,y in [("A",-10,-2),("B",10,-2),("C",-10,2),("D",10,2)])
    metal += track(-10,10,w=1,y=-2) + track(-10,10,w=1,y=2)
    metal += "".join(f'(segment(start {x} -2)(end {x} 2)(width 1)(layer "F.Cu")(net "V"))'
                     for x in (-10,10))
    s = Snapshot(pcb(tmp_path,metal))
    sheet = 1.72e-5 / .035
    r, t = 19*sheet, 3*sheet
    for pitch in (.2,.1):
        def power(c):
            loads = {"A.1":1,"B.1":-1,"C.1":c,"D.1":-c}
            return s.solve("V",loads,pitch=pitch)["loss_W"]

        one = power(0)
        assert one == pytest.approx(r*(r+2*t)/(2*r+2*t),rel=1e-8)
        assert power(1) == pytest.approx(2*r,rel=1e-8)
        assert power(-1) == pytest.approx(2*r*t/(r+t),rel=1e-8)
        assert 2*r*t/(r+t) < 2*one < 2*r
