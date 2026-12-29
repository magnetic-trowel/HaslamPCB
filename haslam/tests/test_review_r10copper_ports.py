# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Receiver sign, sheet sensitivity and ordinary additive-edit replay."""
from copy import deepcopy
import json

import numpy as np
import pytest
import shapely as sh
from scipy import sparse

from haslam.review import assist, checks, copper_hybrid, copper_overlay, copper_ports, copper_transfer
from haslam.review.__main__ import inspect
from haslam.review.dc import Snapshot
from haslam.review.summary import digest
from test_review_dc import pad, pcb, track
from test_review_r8assist import EDGE, ID
from test_review_r9branch import stage_trial


def test_signed_contacts_match_direct_resolves_and_reversed_receiver():
    eye = np.eye(7)
    G = np.zeros((7,7))

    def link(i, j, r):
        return np.outer(eye[i]-eye[j], eye[i]-eye[j])/r

    for i,r in enumerate([.6, 2., .7, 1., .9, 4., .3]):
        G += link(i,(i+1)%7,r)
    b,c = eye[4]-eye[1], eye[5]-eye[2]
    ports = [(0,4), (2,5), (3,0), (1,4), (2,4), (2,6)]
    via = [.3, .8, .2, .9, .4, .25]
    keep = np.arange(7)!=0
    extra_leg = -.15  # Separate, unchanged contribution to the same loop.

    def direct(A):
        v = np.zeros((7,2))
        v[keep] = np.linalg.solve(A[keep][:,keep], np.column_stack((b,c))[keep])
        return extra_leg+c @ v[:,0], v

    old, voltage = direct(G)
    def sequence(v, t):
        return list(copper_transfer._sequence(sparse.csr_matrix(G), keep, ports, via, v, objective=t))
    seq = sequence(voltage,old)
    assert seq==sequence(voltage*[1.,-1.],-old)==sequence(voltage[:,::-1],old)
    assert len(seq)>1
    available = set(range(len(ports)))
    for i, delta in seq:
        trial = {j:direct(G+link(*ports[j],via[j]))[0] for j in available}
        assert abs(trial[i])==pytest.approx(min(map(abs,trial.values())))
        assert abs(old)-abs(trial[i])==pytest.approx(delta,abs=1.e-13)
        G += link(*ports[i], via[i])
        old = trial[i]
        available.remove(i)
    assert all(abs(direct(G+link(*ports[i],via[i]))[0])>=abs(old) for i in available)


def test_cross_derivative_matches_paired_counterfactuals_and_gauge():
    element = np.array([[2.,-1.,-1.],[-1.,1.,0.],[-1.,0.,1.]])
    full = element+np.diag([.5,.8,.6])
    b,c,load = np.array([[1.,-1.,0.],[0.,-1.,1.],[-.6,1.,-.4]])
    u = np.linalg.solve(full,np.column_stack((b,c,load)))
    cross, draw = copper_ports._sensitivity(element[None], (u+np.array([10., -6., 3.]))[None])
    h = 1.e-5
    dx = (np.linalg.inv(full-h*element)-np.linalg.inv(full+h*element))/(2*h)
    assert cross[0]==pytest.approx(b @ dx @ c,rel=1.e-8)
    assert draw[0]==pytest.approx(load @ dx @ load,rel=1.e-8)
    u[:,1] *= -1
    other, fixed = copper_ports._sensitivity(element[None],u[None])
    assert other[0]==pytest.approx(-cross[0]) and fixed[0]==pytest.approx(draw[0])


def test_common_legs_need_a_verified_receiver():
    drive = dict(net="a",source="s",sink="d")
    receiver = dict(net="b",source="x",sink="y")
    row = dict(shared_ohm=0.,drive=dict(legs=[drive]),receiver=dict(legs=[receiver]))
    assert not copper_ports._ports(row)
    receiver["net"] = "a"
    assert not copper_ports._ports(dict(row,unverified_links={"drive":[["s","d"]]}))
    assert copper_ports._ports(row)=={"a":({"s":1.,"d":-1.},"x","y")}


def test_quiet_finger_survives_broadening_without_replacing_the_control(tmp_path):
    route = track(0,11,.3)[:-1]+f'(uuid "{ID}"))'
    finger = '(segment (start 0 0)(end 0 2)(width .2)(layer "F.Cu")(net "V"))'
    path = pcb(tmp_path,EDGE+pad("A",0)+pad("B",11)+pad("T",0,2)+route+finger)
    settings = dict(min_track_width=.13,min_clearance=.16,min_copper_edge_clearance=.3)
    path.with_suffix(".kicad_pro").write_text(json.dumps(dict(board=dict(design_settings=dict(rules=settings)))))
    s = Snapshot(path)
    loads = {"V":{"A.1":1., "B.1":-1.}}
    asked = dict(sense={"tiny":dict(net="V",positive="T.1",negative="A.1")})
    policy = assist.intent(s,loads,asked)
    policy.update(editable_nets=["V"])
    report = inspect(s, loads, pitch=.5)
    report.update(checks_sha256=policy["checks_sha256"], checks=checks.analyze(s,asked,.5,False,results=report["results"]))
    report["assist"] = dict(schema="haslam.review.assist/1",policy=policy,variants=[],pending=[])
    zone = dict(net="V", layer="F.Cu", board_clearance=True,
                ring=[list(p) for p in sh.box(-1,-1,12,3).exterior.coords[:-1]])
    req = dict(tracks={ID:1.}, geometry=dict(tracks=[],vias=[],pours=[zone]))
    original = deepcopy(req)
    control = dict(kind="paired",edit=req,nets=["V"])
    trials = list(copper_hybrid.propose(s,report,loads,policy,.5,variants=[control]))
    option, = [q for q in trials if q["source"]==copper_ports.SOURCE]
    assert option["parent_edit_sha256"]==digest(req)
    assert req==original and option["request"]!=req
    assert not list(copper_hybrid.propose(s,report,loads,dict(policy,preserve_nets=["V"]),.5,variants=[control]))
    summary = option["reference_forecast"]["loaded_sense_V"]["tiny"]
    assert abs(summary["trial"])<abs(summary["parent"])
    assert option["estimated_delta_W"]["V"]<0
    projected,_ = copper_overlay.build(s,option["request"],{"V"})
    for pitch in (.5,.25):
        reading = projected.solve("V",loads["V"],pitch=pitch)
        assert checks.offset(reading,asked["sense"]["tiny"])==pytest.approx(0.,abs=1.e-12)
    staged = stage_trial(s,report,option,tmp_path/"staged")
    assert not staged["refilled"]
    assert assist.options(report)["trials"][0]["reference_forecast"]==option["reference_forecast"]


def test_reference_does_not_evict_existing_active_slots():
    controls = [dict(id=str(i), kind="paired") for i in range(6)]
    ref = dict(id="r",kind="transfer",source=copper_ports.SOURCE)
    for row in (controls,[*controls,dict(id="p",kind="projected"),dict(id="c",kind="transfer",source="contact-transfer")]):
        previous = copper_hybrid.prioritize(row)
        current = copper_hybrid.prioritize([*row,ref])
        assert current==[*previous[:3],ref,*previous[3:]]

def test_paired_signed_receiver_projection_and_explicit_orientation(tmp_path):
    from test_review_r9branch import scene
    s, old, _ = scene(tmp_path)
    loads = {n:row["injection_A"] for n,row in old["results"].items()}
    req = {"geometry":{"pours":[dict(layer=l,net="V",board_clearance=True,
            ring=[list(p) for p in sh.box(-1,-1,12,1).exterior.coords[:-1]])
            for l in ("F.Cu","B.Cu")]}}
    results = []
    for start, stop in (("A.1","B.1"),("B.1","A.1")):
        links = [["B.1","A.1"]]
        if stop=="A.1":
            links.append([stop,start])
        spec = dict(loops=dict(path=dict(drive=[["V","A.1","B.1"]],
            receiver=[["V",start,stop]],external_links=links)))
        report = inspect(s,loads,pitch=.5)
        report["checks"] = checks.analyze(s,spec,.5,False,results=report["results"])
        options = list(copper_ports.alternatives(s,report,loads,set(loads),.5,req,None,{}))
        ((parent,(trial,view,_,detail)),) = options
        assert parent==req and detail["method"]=="reciprocal-contact"
        datum = detail["shared_ohm"]["path"]
        assert abs(datum["trial"])<abs(datum["parent"])
        assert datum["trial"]==pytest.approx(checks.analyze(view,spec,.5,False)["loops"]["path"]["shared_ohm"])
        results.append((trial,datum["trial"]))
    assert results[0][0]==results[1][0]
    assert results[0][1]==pytest.approx(-results[1][1])


def test_detached_trial_zone_is_pruned_before_pricing(tmp_path):
    from haslam.review.copper_reflow import _unfed
    s = Snapshot(pcb(tmp_path,EDGE+pad("A",0)+pad("B",11)+track(0,11)))
    def patch(y):
        return dict(layer="F.Cu",net="V",board_clearance=True,
                    ring=[list(p) for p in sh.box(2,y-1,9,y+1).exterior.coords[:-1]])
    request = dict(geometry=dict(pours=[patch(0),patch(4)]))
    initial,_ = copper_overlay.build(s,request,{"V"})
    assert _unfed(initial,("V","F.Cu"))
    fixed,_ = copper_ports._clip_and_prune(s,request,{"V"})
    assert not _unfed(fixed,("V","F.Cu"))
    assert len(request["geometry"]["pours"])==1

def test_compact_handles_distinguish_supplied_projection_and_derived(tmp_path):
    from test_review_r9branch import scene
    _, r, policy = scene(tmp_path)
    policy["compact_nets"] = []
    supplied = dict(tracks={ID:.85})
    r["assist"].update(skipped={},projection=dict(edit_sha256=digest(supplied),changes=[]))
    def option(kind, width, **details):
        row = dict(kind=kind, edit=dict(tracks={ID:width}), **details)
        row["id"] = assist._identity(r,policy,row)
        return row
    designer = option("projected",.85)
    control = option("paired",1.)
    child = option("transfer",1.1,source="contact-channels",designer_edit=True,
                   parent_edit_sha256=digest(supplied))
    reference = option("transfer",1.2,source=copper_ports.SOURCE,parent_edit_sha256=digest(control["edit"]),
                       reference_forecast=dict(method="tap-reserve"))
    r["assist"]["variants"] = [designer,control,child,reference]
    menu = assist.options(r)
    assert [q["slot"] for q in menu["trials"]]==[1,2,3,4]
    assert [q["origin"] for q in menu["trials"]]==["designer","automatic","derived","automatic"]
    handle = menu["copper_choices"]
    assert assist.preview(r,limit=1)["copper_choices"]==handle
    assert not handle["compact"]["available"]
    assert handle["reference"]==dict(id=reference["id"],available=True,slot=4,origin="automatic",
                                     method="tap-reserve",parent_id=control["id"])
    assert handle["designer_child"]["parent_id"]==designer["id"]
    r["assist"]["variants"][0] = option("projected",.80)
    handle = assist.options(r)["copper_choices"]
    assert handle["designer"]["origin"]=="projected" and "parent_id" not in handle["designer_child"]

def test_automatic_pour_gap_survives_preflight_projection_and_staging(tmp_path):
    from haslam.review import distribute, edit_screen, refine
    from haslam.review.stage import _geometry
    from test_review_r9branch import scene
    s, report, _ = scene(tmp_path)
    ring = [[-.5,-1],[11.5,-1],[11.5,1],[-.5,1]]
    default = dict(net="V",layer="F.Cu",ring=ring)
    # The default net class requires 0.2 mm even though the board minimum is 0.16 mm.
    for p,gap in ((default,distribute._ZONE_GAP),(dict(default,board_clearance=True),.2)):
        req = dict(geometry=dict(pours=[p]))
        result = edit_screen.evaluate(s,req,editable={"V"})
        assert result["conflict_count"]==0
        items,_ = edit_screen._requests(s,req,{"V"},set(),edit_screen._Findings(0))
        assert items["F.Cu"][0].gap==pytest.approx(gap)
        projected = refine.project(s,report,req)
        assert not projected["changes"]
        assert projected["alternative"]["geometry"]["pours"][0].get("board_clearance")==p.get("board_clearance")
        (_,text,_), = _geometry(req["geometry"],s,{"V"},set(),0)
        assert f"(clearance {gap}" in text


parametrize = pytest.mark.parametrize


@parametrize("mode",[False,1,0,None,"true","board"])
def test_invalid_pour_gap_rejected_consistently(tmp_path,mode):
    from haslam.review import edit_screen, refine
    from haslam.review.stage import _geometry
    from test_review_r9branch import scene
    s, report, _ = scene(tmp_path)
    item = dict(net="V",layer="F.Cu",board_clearance=mode,ring=[[1,-1],[9,-1],[9,1],[1,1]])
    req = dict(geometry=dict(pours=[item]))
    assert edit_screen.evaluate(s,req,editable={"V"})["conflict_count"]==1
    result = refine.project(s,report,req)
    assert not result["alternative"] and result["changes"]
    with pytest.raises(ValueError,match="invalid pours"):
        list(_geometry(req["geometry"],s,{"V"},set(),0))
    with pytest.raises(ValueError,match="invalid pours"):
        copper_overlay.build(s,req,{"V"})


def test_no_implicit_clearance_when_board_rule_is_missing(tmp_path,monkeypatch):
    from haslam.review import edit_screen, refine
    from haslam.review.stage import _geometry
    from test_review_r9branch import scene
    s, report, _ = scene(tmp_path)
    item = dict(net="V",layer="F.Cu",board_clearance=True,ring=[[1,-1],[9,-1],[9,1],[1,1]])
    req = dict(geometry=dict(pours=[item]))
    monkeypatch.setattr(refine,"_clearance",lambda *_:0.)
    assert edit_screen.evaluate(s,req,editable={"V"})["conflict_count"]==1
    result = refine.project(s,report,req)
    assert not result["alternative"] and result["changes"]
    with pytest.raises(ValueError,match="missing board clearance"):
        list(_geometry(req["geometry"],s,{"V"},set(),0))


def test_width_reservation_matches_writer_via_rounding(tmp_path):
    import math
    from collections import defaultdict
    from haslam.review import stage
    from haslam.review.branch_vias import reserve
    from test_review_r9branch import scene
    s, _, _ = scene(tmp_path)
    stroke = next(t for t in s.board.tracks if t.net=="V" and min(t.start[0],t.end[0])==0.)
    req = dict(tracks={stroke.uuid:3.},geometry=dict(tracks=[],vias=[
        dict(at=[1.,1.9],net="Z",size=.6,drill=.3,layers=["F.Cu","B.Cu"])]))
    model,_ = copper_overlay.build(s,dict(tracks=req["tracks"]),{"V","Z"})
    solid = copper_overlay.solid_access(model,{"V","Z"})
    reserve(solid,req["geometry"],defaultdict(list))
    copper_overlay.preserve_access(solid,req,{"V","Z"})
    width = req["tracks"][stroke.uuid]
    assert stroke.width<width<=2.*math.cos(math.pi/64)*(1.9-.2-.3)
    _,_,via = next(stage._geometry(req["geometry"],s,{"V","Z"},set(),0))
    stage._screen(s,req["tracks"],dict(vias=[via],tracks=[]),set())


def test_derived_handle_prefers_complete_superset_and_preserves_pour_priority(tmp_path):
    from test_review_r9branch import scene
    _,report,policy = scene(tmp_path)
    report["assist"]["skipped"] = {}
    piece = dict(layer="F.Cu",net="Z",start=[1.,3.],end=[3.,3.],width=.3)
    pour = dict(layer="F.Cu",net="Z",ring=[[0.,0.],[2.,0.],[1.,1.]])
    more = dict(layer="B.Cu",net="Z",ring=pour["ring"])
    initial = dict(tracks={ID:.7},geometry=dict(tracks=[piece,piece],pours=[pour]))
    request = digest(initial)
    report["assist"]["projection"] = dict(edit_sha256=request,changes=[])
    def offer(kind,edit,**extra):
        v = dict(kind=kind,edit=edit,**extra)
        v["id"] = assist._identity(report,policy,v)
        report["assist"]["variants"].append(v)
        return v["id"]
    p = offer("projected",initial)
    early = offer("pulse",dict(tracks={ID:1.1}),corridors_from_edit=1)
    full = deepcopy(initial)
    full["geometry"]["pours"].append(more)
    proof = dict(designer_edit=True,parent_edit_sha256=request)
    missing = deepcopy(full)
    missing["geometry"]["tracks"].pop()
    offer("transfer",missing,**proof)
    reversed_order = deepcopy(full)
    reversed_order["geometry"]["pours"].reverse()
    offer("transfer",reversed_order,**proof)
    last = offer("transfer",full,**proof)
    menu = assist.options(report)
    assert [r["relation"] for r in menu["trials"][1:]]==[
        "inspired_by_projection","inspired_by_projection","inspired_by_projection","preserves_projection"]
    assert menu["trials"][1]["id"]==early
    assert assist.preview(report,limit=1)["copper_choices"]["designer_child"]==dict(
        available=True,origin="derived",relation="preserves_projection",slot=5,id=last,parent_id=p)
    assert not assist.preserves_projection(dict(width={"V":.7}),dict(width={"V":.7},tracks={ID:.8}))
    assert not assist.preserves_projection(initial,dict(full,remove={ID:"segment"}))
    report["assist"]["variants"].pop()
    assert assist.options(report)["copper_choices"]["designer_child"]["relation"]=="inspired_by_projection"
