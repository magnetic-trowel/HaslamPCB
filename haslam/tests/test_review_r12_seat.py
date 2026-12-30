# SPDX-License-Identifier: GPL-3.0-or-later
"""Functional placement is an alternative, never authority to reroute."""
import json

import pytest
import shapely as sh

from haslam.review.dc import Snapshot
from haslam.review.layout_search import propose
from haslam.review.layout_seat import seat
from test_review_dc import pad, pcb, track

FRAME = '(gr_rect (start -15 -11)(end 15 11)(stroke(width .05)(type default))(fill no)(layer "Edge.Cuts"))'
SERVICE = {"part":"C", "connections":[["C.1","U.1"],["C.2","U.2"]]}
REQ = {"C":[-7,0,180],"U":[1,0,0],"D":[8,0,180]}
PULSES = {"loops":{"load":{"drive":[["V","C.1","U.1"],["G","U.2","C.2"]]}}}


def component(n, pins, x=0, side="F"):
    pads = "".join(f'(pad "{pin}" smd rect (at {x0} {y0})(size .8 .8)'
                   f'(layers "{side}.Cu")(net "{net}"))' for pin, net, x0, y0 in pins)
    return f'(footprint "Part" (layer "{side}.Cu")(at {x} 0)(property "Reference" "{n}"){pads})'


def fixture(tmp_path, *, side="F", extra=""):
    c = [("1","V",0,-1), ("2","G",0,1)]
    u = [("1","V",-1,-1), ("2","G",-1,1), ("3","S",-1,0), ("4","Q",1,0)]
    s = Snapshot(pcb(tmp_path, FRAME + component("U",u) + component("C",c,-7,side) +
                     component("D",c,8) + pad("J",-12,0,net="S") + pad("P",12,net="Q") + extra))
    s.board.rules.track_min = .2
    s.board.rules.clearance = .15
    return s


def run(s, groups=(SERVICE,), request=REQ, fixed=("J","P"), **kwargs):
    return seat(s, request, fixed, groups, loads={}, checks=PULSES, **kwargs)


def test_facing_escape_and_repeatability(tmp_path):
    s = fixture(tmp_path)
    parent = s.board.to_dict()
    original = json.dumps(REQ)
    out = run(s, seed=2)
    assert out["ready"] and out["changed"] == ["C"]
    assert out["requested"]["U"] == REQ["U"] and out["requested"]["D"] == REQ["D"]
    assert out["estimates"]["service_mm"] < out["baseline"]["service_mm"]
    assert out["baseline"]["crossed_pairs"] == 1 and out["estimates"]["crossed_pairs"] == 0
    assert "U.3" not in out["estimates"]["crowded_pins"]
    assert s.board.to_dict() == parent and original == json.dumps(REQ)
    assert run(s, seed=2) == json.loads(json.dumps(out,allow_nan=False))
    report = propose(s, dict(fixed=["J","P"], requested=out["requested"], limit=1), checks=PULSES)
    assert report["alternatives"][0]["kind"] == "exact"


def test_distinct_owners_one_pin_and_repeated_service(tmp_path):
    s = fixture(tmp_path)
    groups = [{"part":"C","connections":[["C.1","U.1"],["C.2","D.2"]]},
              {"part":"D","connections":[["D.1","U.1"]]}]
    out = run(s, groups)
    assert out["ready"] and set(out["estimates"]["by_part_mm"]) == {"C","D"}
    assert out["requested"]["U"] == REQ["U"]
    assert set(out["changed"]) <= {"C","D"}


def test_illegal_satellite_is_fitted_without_moving_its_owner(tmp_path):
    s = fixture(tmp_path)
    start = {**REQ,"C":REQ["U"][:]}
    out = run(s, request=start)
    assert out["ready"] and out["legalized"] == ["C"]
    assert out["requested"]["U"] == start["U"]


def test_no_promotion_when_major_package_is_illegal(tmp_path):
    s = fixture(tmp_path)
    target = {**REQ,"U":[30,0,0]}
    out = run(s, request=target)
    assert not out["ready"] and out["requested"] == target
    f = next(p for p in s.board.footprints if p.ref == "U")
    f.courtyard = [sh.box(-13,-13,13,13)]
    out = run(s)
    assert not out["ready"] and out["diagnostics"][-1]["min_span_mm"] == 26


cases = pytest.mark.parametrize


@cases("flags,reason", [
    ({"side":"B"}, "common copper"),
    ({"extra":track(-4,5)}, "unrouted"),
    ({"extra":component("C",[("1","V",0,0)])}, "fixed reference")])
def test_no_route_side_or_identity_overrides(tmp_path, flags, reason):
    out = run(fixture(tmp_path,**flags))
    assert not out["ready"] and not out["changed"]
    assert reason in str(out["diagnostics"]) + out["reason"]


def test_fixed_and_wrong_net_do_not_move(tmp_path):
    s = fixture(tmp_path)
    for endpoint in ("U.2","D.2","C.1","X.1"):
        group = {"part":"C","connections":[["C.1",endpoint]]}
        out = run(s,[group])
        assert not out["ready"] and out["diagnostics"][0]["part"]=="C"
    out = run(s,request={"U":REQ["U"],"D":REQ["D"]},fixed=["C","J","P"])
    assert not out["ready"] and not out["changed"]
    with pytest.raises(ValueError):
        run(s, [SERVICE,SERVICE])


def test_declared_orientation_and_shape_of_access(tmp_path):
    s = fixture(tmp_path)
    out = run(s, intent={"orientation":{"C":{"side":"F","confidence":"declared","angle_deg":90}}})
    assert out["ready"] and out["requested"]["C"][2] == 90
    out = run(s, intent={"orientation":{"C":{"side":"B","confidence":"declared","angle_deg":90}}})
    assert not out["ready"]

def test_dont_invent_a_closure_or_equate_a_spare_landing_with_an_open(tmp_path):
    s = fixture(tmp_path)
    checks = {"loops":{"pulse":{
        "drive":[["V","C.1","U.1"],["G","U.2","C.2"]],
        "receiver":[["S","J.1","U.3"]]}}}
    out = seat(s,REQ,["J","P"],[SERVICE],loads={},checks=checks)
    for stage in ("baseline", "estimates"):
        role = out[stage]["contours"]
        assert role["pulse/drive"]["fan_area_mm2"] > 0
        assert role["pulse/drive"]["probed_legs"] == 2
        assert "fan_area_mm2" not in role["pulse/receiver"]
        assert role["pulse/receiver"]["span_mm"] == pytest.approx(12)
        assert out[stage]["observed_pin_blocks"] == out[stage]["observed_net_blocks"] == 0
    assert out["estimates"]["contours"]["pulse/drive"]["max_box_gap_mm"] < (
        out["baseline"]["contours"]["pulse/drive"]["max_box_gap_mm"])


def test_open_names_are_validated_and_stale_feedback_is_ignored(tmp_path):
    s = fixture(tmp_path)
    for bad in ({"failed_exits":["U.8"]}, {"failed_exits":"U.3"}, {"failed_nets":["other"]}):
        with pytest.raises(ValueError):
            run(s,**bad)
    unknown = run(s,failed_exits=["C.2"])
    assert unknown["open_evidence"]["unprobed_pins"] == ["C.2"]
    start = {**REQ, "C":REQ["U"][:]}
    out = run(s,request=start,failed_exits=["U.3"])
    assert out["ready"] and out["legalized"] and "open_evidence" not in out
    assert "native opens ignored" in str(out["diagnostics"])


def test_a_native_open_gets_priority_over_a_shorter_bypass(tmp_path):
    # A tight-fitting bypass blocks the package's nominal outward signal
    # track. Its location is only speculative evidence until a router fails.
    c = [("1","V",0,-.5), ("2","G",0,.5)]
    u = [("1","V",-1,-1), ("2","G",-1,1), ("3","S",-1,0), ("4","Q",1,0)]
    s = Snapshot(pcb(tmp_path, FRAME + component("U",u) + component("C",c,-7) +
                     component("D",c,8) + pad("J",-12,0,net="S") + pad("P",12,net="Q")))
    s.board.rules.track_min = .2
    s.board.rules.clearance = .15
    s.board.rules.via_min = .9
    s.board.rules.via_drill_min = .35
    start = {**REQ,"C":[-1,0,0]}
    keep = run(s,request=start)
    assert keep["requested"] == start and "U.3" in keep["estimates"]["crowded_pins"]
    pin = run(s,request=start,failed_exits=["U.3"])
    net = run(s,request=start,failed_nets=["S"])
    assert pin["baseline"]["observed_pin_blocks"] == 1
    assert net["baseline"]["observed_pin_blocks"] == 0
    assert net["baseline"]["observed_net_blocks"] == 1
    assert net["baseline"]["contours"]["load/drive"]["fan_area_mm2"] == pytest.approx(1.5)
    for out in (pin,net):
        assert out["changed"] == ["C"] and "U.3" not in out["estimates"]["crowded_pins"]
        assert out["estimates"]["service_mm"] > keep["estimates"]["service_mm"]
        assert out["estimates"]["contours"]["load/drive"]["projected_obstruction_mm"] == 0
