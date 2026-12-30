# SPDX-License-Identifier: GPL-3.0-or-later
"""The model chooses functions. Haslam checks actual contacts and reversible poses."""
import copy
import json

import pytest

from haslam.review import sketch
from haslam.review.layout_service import Service
from test_review_r12_seat import REQ, PULSES, fixture, component

cases = pytest.mark.parametrize
F = ["J","P"]


def call(s, service, **more):
    spec = dict(fixed=F,requested=REQ,priorities=["loop"],service=service,**more)
    return sketch.planning(s,spec,solve=True,checks=PULSES,loads={})


def test_distinct_targets_and_replay(tmp_path):
    s = fixture(tmp_path)
    before = s.board.to_dict()
    spec = {"targets":{"C":["U.1","U.2"]}}
    report = call(s,spec)
    plan = report["placement"]
    seats = plan["concept_audit"]["original"]["service"]
    assert seats["ready"] and seats["changed"]==["C"]
    assert seats["id"]!=seats["parent"]
    both = {r["id"]:r for r in plan["alternatives"]}
    assert both[seats["parent"]]["place"]==REQ
    assert both[seats["id"]]["estimates"]["service_total_mm"]<both[seats["parent"]]["estimates"]["service_total_mm"]
    assert set(both[seats["id"]]["routing"]["declared_spans_mm"])=={"C.1","C.2"}
    assert not sketch.compact(report)["service"]["original"]["inferred"]
    assert s.board.to_dict()==before
    assert json.loads(json.dumps(report,allow_nan=False))
    destination = tmp_path/"copy"
    receipt = sketch.stage_layout(s,report,seats["id"],destination)
    assert receipt["parent_sha256"]==s.saved.board_sha256
    report["inputs"]["spec"]["service"]["targets"]["C"].pop()
    with pytest.raises(ValueError,match="request"):
        sketch.stage_layout(s,report,seats["id"],tmp_path/"stale")


def test_catalog_has_no_coordinates_and_keeps_ambiguous_pins(tmp_path):
    s = fixture(tmp_path,extra=component("U2",[("7","V",0,0),("9","G",1,0),("3","A",0,1)],x=20))
    service = {"suggest":True}
    spec = dict(fixed=F,service=service)
    catalog = sketch.planning(s,spec,solve=False,checks=PULSES,loads={})["service"]
    assert catalog["parts"]["C"]["C.1"]=={"probe":["U.1"]}
    pool = catalog["parts"]["D"]["D.1"]["pool"]
    assert set(catalog["pools"][pool]["pins"])=={"U.1","U2.7"}
    for f in s.board.footprints:
        if f.ref=="U2":
            f.x = -11
    assert catalog==sketch.planning(s,spec,solve=False,checks=PULSES,loads={})["service"]
    plan = Service(s.board,dict(service,targets={"D":["U2.7"]},exclude=["C"]),F,[],PULSES)
    groups,audit = plan.resolve(REQ)
    assert audit["D.1"]==dict(peer="U2.7",basis="declared",options=1)
    assert len(groups)==1 and groups[0]["part"]=="D"
    assert "D.2" not in plan.spans(REQ)


def test_opt_in_and_disabled_assignments(tmp_path):
    s = fixture(tmp_path)
    req = dict(fixed=F,requested=REQ,priorities=["routing"])
    baseline = sketch.planning(s,req,solve=True,checks=PULSES,loads={})
    assert "service" not in sketch.compact(baseline)
    spec = dict(suggest=True,exclude=["C"])
    report = call(s,spec)
    a = report["placement"]["concept_audit"]["original"]["service"]
    assert set(a["matched"])=={"D.1","D.2"}
    assert all(r["basis"]=="same net" for r in a["matched"].values())
    assert "service_total_mm" not in report["placement"]["frontier_axes"]
    assert "C" not in a["changed"]


@cases("service", [False, {}, {"extra":1}, {"suggest":"no"}, {"targets":None},
    {"targets":{"C":["C.1"]}}, {"targets":{"U":["C.1"]}}, {"targets":{"C":["P.1"]}},
    {"targets":{"C":["U.1","D.1"]}}, {"targets":{"C":["U.8"]}}, {"targets":{"X":["U.1"]}},
    {"suggest":True,"exclude":["Y"]}, {"targets":{"C":["U.2"]},"exclude":["C"]}])
def test_no_bad_facts(tmp_path,service):
    with pytest.raises(ValueError):
        call(fixture(tmp_path),service)


def test_lands_are_not_interchangeable(tmp_path):
    s = fixture(tmp_path)
    u = next(f for f in s.board.footprints if f.ref=="U")
    u.pads.append(copy.deepcopy(u.pads[0]))
    with pytest.raises(ValueError,match="unique"):
        Service(s.board,{"targets":{"C":["U.1"]}},F,[],PULSES)
    _,audit = Service(s.board,{"suggest":True},F,[],PULSES).resolve(REQ)
    assert all(v["peer"]!="U.1" for v in audit.values())


def test_sketch_never_assumes_overlapping_service_packages_are_approved(tmp_path):
    s = fixture(tmp_path)
    fixed = F+["C"]
    with pytest.raises(ValueError,match="movable"):
        Service(s.board,{"targets":{"C":["U.1"]}},fixed,[],PULSES)


def test_bad_service_quarantined_as_a_whole(tmp_path):
    s = fixture(tmp_path)
    data = {"targets":{"C":["U.1","U.3"],"D":["U.2"]},"suggest":True,"on_invalid":"hold"}
    service = Service(s.board,data,F,[],PULSES)
    assert set(service.invalid)=={"C"}
    assert not any(p.startswith("C.") for p in service.named)
    groups,audit = service.resolve(REQ)
    assert [g["part"] for g in groups]==["D"]
    assert "C.2" not in audit
    assert service.catalog()["rejected"]==service.invalid
    assert sketch.compact(call(s,data))["service"]["original"]["rejected"]==service.invalid


def test_retry_requires_observed_failed_parent_and_directly_relieved_pin(tmp_path):
    from haslam.review.concepts import _exit_trial
    s = fixture(tmp_path)
    service = Service(s.board,dict(suggest=True,opens=["S"]),F,[],PULSES)
    trial = dict(ready=True,parent="p",id="q",baseline={"exit_witnesses":[
        dict(pin="U.3",layer="F.Cu",track_blockers=["D.1"]),
        dict(pin="U.1",layer="F.Cu",via_blockers=["D.2"])]},estimates={})
    service.exits(trial)
    assert trial["exit_change"]["cleared"]==[["S","U.3","F.Cu","track"]]
    audit = {"initial":{"service":trial}}
    rows = [dict(id="q",concepts=["initial"],kind="seated",estimates={})]
    meta = dict(shortlist=[],tried=[],frontier_axes=[])
    _exit_trial(meta,audit,rows)
    assert not meta["shortlist"]
    meta["tried"] = ["p"]
    _exit_trial(meta,audit,rows)
    assert meta["shortlist"][0]["id"]=="q"
    meta["shortlist"] = []
    trial["exit_change"]["crowded"] = [["S","J.1","F.Cu","track"]]
    _exit_trial(meta,audit,rows)
    assert not meta["shortlist"]


def test_designer_handoff_is_data_only(tmp_path):
    from haslam.review.exchange import handoff
    s = fixture(tmp_path)
    args = dict(fixed=F,service={"suggest":True})
    full = sketch.planning(s,args,solve=False,checks=PULSES,loads={})
    msg,held = handoff(full)
    assert msg["board_sha256"]==s.saved.board_sha256 and not held
    facts = msg["facts"]
    assert "outline" not in facts and "geometry" not in facts
    assert facts["observe"]["loops"]["load"]["drive"]==PULSES["loops"]["load"]["drive"]
    assert facts["service"]["parts"]["C"]["C.1"]=={"probe":["U.1"]}
    assert facts["fixed"]==F
    assert not any(str(tmp_path) in str(v) for v in msg.values())


def test_unrelated_return_does_not_fill_in_an_explicit_single_assignment(tmp_path):
    s = fixture(tmp_path,extra=component("U2",[("7","V",0,0),("9","S",1,0),("3","A",0,1)],x=20))
    plan = Service(s.board,dict(targets={"D":["U2.7"]},suggest=True),F,[],PULSES)
    groups,audit = plan.resolve(REQ)
    assert "D.1" in audit and "D.2" not in audit
    assert ["D.2","U.2"] not in [c for g in groups for c in g["connections"]]
