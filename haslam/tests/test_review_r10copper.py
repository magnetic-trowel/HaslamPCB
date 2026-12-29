# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Small named-net-free circuits. Verify predictors by independent direct solves."""
from copy import deepcopy

import numpy as np
import pytest
import shapely as sh
from scipy import sparse

from haslam.review import branch_width, copper_hybrid as hybrid
from haslam.review import copper_overlay, copper_transfer
from haslam.review.summary import digest
from test_review_r9branch import scene, stage_trial


def test_contact_sequence_matches_fresh_kirchhoff_solves():
    # Unit-resistor cycle folded across two faces and a cross-link.
    graph = np.zeros((6,6))
    eye = np.eye(6)
    def attach(matrix,a,b,r):
        incidence = eye[a]-eye[b]
        matrix += np.outer(incidence,incidence)/r
    for i,r in enumerate([.6,2.,3.,1.,.9,4.]):
        attach(graph,i,(i+1)%6,r)
    attach(graph,1,4,3.)
    keep = np.arange(6)!=0
    drives = np.array([eye[4]-eye[1],-2*(eye[4]-eye[1]),eye[5]-eye[2]]).T
    def direct(matrix):
        v = np.zeros_like(drives)
        v[keep] = np.linalg.solve(matrix[keep][:,keep],drives[keep])
        return v,float((drives*v).sum())
    voltage,old = direct(graph)
    positions = [(0,4),(2,5),(3,0),(1,4)]
    resistances = [.3,.8,.2,.9]
    order = list(copper_transfer._sequence(sparse.csr_matrix(graph),keep,positions,resistances,voltage))
    remaining = set(range(len(positions)))
    for i,delta in order:
        choices = {}
        for j in remaining:
            trial = graph.copy()
            attach(trial,*positions[j],resistances[j])
            choices[j] = direct(trial)[1]
        assert choices[i]==pytest.approx(min(choices.values()))
        assert delta==pytest.approx(old-choices[i],rel=1.e-10)
        old = choices[i]
        attach(graph,*positions[i],resistances[i])
        remaining.remove(i)
    assert not remaining


def test_measure_added_access_without_changing_source(tmp_path):
    snapshot,report,policy = scene(tmp_path)
    loads = {n:x["injection_A"] for n,x in report["results"].items()}
    request = {"geometry":{"pours":[dict(layer=l,net="V",board_clearance=True,
                 ring=[list(p) for p in sh.box(-1,-1,12,1).exterior.coords[:-1]])
                 for l in ("F.Cu","B.Cu")]}}
    view,exposed = copper_overlay.build(snapshot,request,{"V"})
    assert not exposed
    links = copper_transfer.contacts(view,"V",[(loads["V"],1.)],.5)
    assert links and all(power>0 for link,power in links)
    trial = deepcopy(request)
    trial["geometry"]["vias"] = [dict(net="V",at=[link.via.x,link.via.y],size=link.via.size,
                                    drill=link.via.drill,layers=["F.Cu","B.Cu"]) for link,power in links]
    out,_ = copper_overlay.build(snapshot,trial,{"V"})
    def watts(s):
        return s.solve("V",loads["V"],pitch=.5)["loss_W"]
    assert watts(out)<watts(view)<watts(snapshot)
    assert len(snapshot.board.vias)==2
    assert request["geometry"].keys()=={"pours"}


def test_compact_permissions_and_designer_edit_are_replayed(tmp_path):
    snapshot,report,policy = scene(tmp_path)
    loads = {n:x["injection_A"] for n,x in report["results"].items()}
    branch = next(branch_width.propose(snapshot,report,policy))
    proposal = dict(kind="projected",id="designer",edit=dict(geometry=dict(tracks=[
        dict(net="Z",layer="F.Cu",start=[0,3],end=[11,3],width=.5)])))
    parent = dict(kind="branch-width",branch=branch["branch"],nets=["V"],
                  edit=branch["request"],id="first")
    menu = [proposal,parent]
    saved = deepcopy(menu)
    # Bound the compact edit by the earlier exact centerline authorization.
    report["checks"]["switching"]["V"]["corners"]["run"].update(charge_W=1.e-6)
    variants = list(hybrid.propose(snapshot,report,loads,policy,.5,variants=menu,edit=proposal["edit"]))
    assert menu==saved
    assert {t["parent_edit_sha256"] for t in variants}=={digest(r["edit"]) for r in menu}
    for i,t in enumerate(variants):
        if t.get("designer_edit"):
            assert t["request"]["geometry"]["tracks"][0]==proposal["edit"]["geometry"]["tracks"][0]
        else:
            assert t["request"]["tracks"]==branch["request"]["tracks"]
        assert not any(v["net"]=="V" for v in t["request"]["geometry"]["vias"])
        stage_trial(snapshot,report,t,tmp_path/f"v{i}")


def test_no_edits_or_no_regular_rail(tmp_path):
    s,r,p = scene(tmp_path)
    loads = {n:x["injection_A"] for n,x in r["results"].items()}
    assert not list(hybrid.propose(s,r,loads,p,.5,variants=()))
    policy = dict(p,editable_nets=["V"])
    assert not list(hybrid.propose(s,r,loads,policy,.5,variants=[{"kind":"paired"}]))


def test_fast_clipping_exception_uses_exact_area_even_on_touches(monkeypatch):
    from haslam.review import electric
    shape = sh.box(0,0,2,1).difference(sh.box(.8,.2,1.2,.7))
    tiles = np.array([sh.box(i,0,i+1,1) for i in range(4)])
    expected = sh.intersection(tiles,shape)
    def broken(*args):
        raise sh.errors.GEOSException("degenerate clipped ring")
    monkeypatch.setattr(sh,"clip_by_rect",broken)
    actual = electric._clip(tiles,shape)
    assert sh.equals(expected,actual).all()
    assert sh.area(actual).sum()==pytest.approx(shape.area)
    assert actual[2].area==0 and actual[3].is_empty
    panels = electric._panels(1,0.,shape,shape,np.array([1.,.5]),2.,.25,1024)
    np.testing.assert_allclose((panels[:,:2].T@panels[:,3])/panels[:,3].sum(),
                               np.asarray(shape.centroid.coords[0]))


def test_exact_clip_never_certifies_invalid_or_missing_area(monkeypatch):
    from haslam.review import electric
    tile = sh.box(0.,0.,1.,1.)
    invalid = sh.Polygon([(0,0),(1,1),(0,1),(1,0)])
    monkeypatch.setattr(sh,"intersection",lambda tiles,shape: np.array([invalid]*len(tiles)))
    with pytest.raises(ValueError,match="invalid switch panel"):
        electric._clip(np.array([tile]),tile)
    monkeypatch.setattr(sh,"intersection",lambda tiles,shape: np.asarray([sh.Polygon()]*len(tiles),dtype=object))
    shape = sh.Point(0.,0.).buffer(.85)
    with pytest.raises(ValueError,match="conserve"):
        electric._panels(1,0.,shape,shape,np.array([0.,0.]),2.,.5,1024,_exact=True)


def test_interpolated_port_and_current_signs_match_direct_edge():
    graph = np.array([[2.,-1.,-1.],[-1.,2.,-1.],[-1.,-1.,2.]])
    keep = np.array([False,True,True])
    loads = np.array([[1.,-.5],[-1.,.5],[0.,0.]])
    def solve(matrix):
        v = np.zeros_like(loads)
        v[keep] = np.linalg.solve(matrix[keep][:,keep],loads[keep])
        return v,float((loads*v).sum())
    weights = np.array([.3,.7,-1.])
    v,w = solve(graph)
    ports = [(np.arange(3),weights)]
    result = list(copper_transfer._sequence(sparse.csr_matrix(graph),keep,ports,[.2],v))
    _,after = solve(graph+np.outer(weights,weights)/.2)
    assert result[0][1]==pytest.approx(w-after)
    # Both physically independent load modes must contribute I²R.
    scaled = list(copper_transfer._sequence(sparse.csr_matrix(graph),keep,ports,[.2],v*1.e-9))
    assert scaled[0][1]*1.e18==pytest.approx(w-after)


def test_menu_keeps_measurement_control_and_all_existing_choices():
    automatic = dict(kind="pulse-held",id="a",estimated_layout_W=1.2)
    original = dict(kind="paired",id="b")
    projected = dict(kind="projected",id="c")
    relief = dict(kind="pulse-relief",thermal_reserve={"pads":1},id="d")
    proposal = dict(kind="pulse-transfer",id="e",source="contact-transfer",estimated_layout_W=1.)
    items = [automatic,original,relief,proposal]
    assert hybrid.prioritize(items)==[proposal,automatic,relief,original]
    before = deepcopy(items)
    extra = hybrid.prioritize([projected,*items])
    assert extra[0]==projected
    assert sorted(v["id"] for v in extra)==list("abcde")
    assert items==before
    assert hybrid.prioritize([automatic,original])==[automatic,original]


def test_one_ended_pour_needs_a_paid_landing():
    from haslam.review.copper_channels import fed
    span = ("rail",sh.box(0,0,10,2),sh.Point(0,1),sh.Point(10,1))
    assert not fed([span],[])
    assert not fed([span],[dict(net="wrong",at=[9,1]),dict(net="rail",at=[1,1])])
    assert not fed([span],[dict(net="rail",at=[11,1])])
    assert fed([span],[dict(net="rail",at=[9,1])])


def test_parent_modes_are_local_to_the_board_and_case(tmp_path,monkeypatch,capsys):
    import json
    from haslam.review import commutate
    from test_review_r9switching import command,specimen,stimulus
    board,loads = specimen(tmp_path)
    (tmp_path/"loads").write_text(json.dumps(loads))
    checks = stimulus()
    command_line = [str(board),"--loads",str(tmp_path/"loads"),"--checks",str(tmp_path/"checks"),
                    "--pitch",".5","--assist"]
    original = commutate._drive
    seen = []
    def monitor(*args):
        rows = original(*args)
        seen.append({k:r["injection_A"] for k,r in rows.items()})
        return rows
    monkeypatch.setattr(commutate,"_drive",monitor)
    def run(phase):
        checks["switching"]["operating"] = phase
        (tmp_path/"checks").write_text(json.dumps(checks))
        result = command(capsys,command_line)["assist"]
        assert any("estimated_pulse_W" in r for r in result["variants"])
        return result
    run("run")
    changed = run("light")
    assert len(seen)==2 and seen[0]!=seen[1]
    # The standalone copper planner must still work with no supplied modes.
    generate = hybrid.propose
    def standalone(*args,**kwargs):
        kwargs.pop("drive_rows")
        return generate(*args,**kwargs)
    monkeypatch.setattr(hybrid,"propose",standalone)
    assert run("light")==changed
    assert len(seen)==4 and seen[-2]==seen[-1]==seen[1]


def test_local_via_query_preserves_contacts_clearance_and_pad_overrides(tmp_path):
    from dataclasses import replace
    from haslam.review.copper_reuse import ContactScreen
    from haslam.review.edits import _via_screen
    s,_,_ = scene(tmp_path)
    pad = next(g for n,g,_ in s._shapes["F.Cu"] if n=="Z")
    s._local_gap[id(pad)] = 1.71
    nearby = ContactScreen(s)
    accepted = blocked = 0
    for x in np.arange(-.5,12.,.45):
        for y in [-.83,0.,.35,.91,1.23,2.15,3.0]:
            via = replace(s.board.vias[0],x=float(x),y=y,uuid="")
            original = _via_screen(s,via,require_contacts=False)
            if isinstance(original,str):
                assert nearby.contacts(via) is None
                blocked += 1
            else:
                assert nearby.contacts(via)==original["contacted_layers"]
                accepted += 1
    assert accepted and blocked


def test_copper_reuse_keys_precision_order_and_session():
    from haslam.review import copper_reuse as C,distribute as D
    a = sh.box(0,0,1,1)
    b = sh.box(.5,0,2,1)
    with D.reuse_unions():
        original = C.difference(a,b)
        assert original is C.difference(a,b)
        assert original is not C.difference(b,a)
        assert original is not C.difference(sh.set_precision(a,.1),b)
        assert D._halo(a,.05) is D._halo(a,.05)
        assert D._halo(a,.05) is not D._halo(a,.06)
        with D.reuse_unions():
            assert original is not C.difference(a,b)
        assert original is C.difference(a,b)
    assert original is not C.difference(a,b)


def test_reflow_contrast_is_independent_of_operating_temperature(tmp_path):
    import json
    from haslam.review import assist,copper_reflow
    from haslam.review.dc import Snapshot
    from haslam.review.__main__ import inspect
    from test_review_dc import pad,pcb,track
    from test_review_r8assist import EDGE

    body = """(footprint "R_0603" (layer "F.Cu") (at 4.5 0)
      (property "Reference" "R1")
      (pad "1" smd rect (at 0 0)(size 1 1)(layers "F.Cu")(net "V"))
      (pad "2" smd rect (at 2 0)(size 1 1)(layers "F.Cu")(net "Z")))"""
    path = pcb(tmp_path,EDGE+body+pad("A",0)+track(0,4.5,.2)+pad("B",11,net="Z")+track(6.5,11,.2,net="Z"))
    rules = dict(min_track_width=.13,min_clearance=.16,min_copper_edge_clearance=.3)
    path.with_suffix(".kicad_pro").write_text(json.dumps(dict(board=dict(design_settings=dict(rules=rules)))))
    s = Snapshot(path)
    loads = {"V":{"A.1":1.,"R1.1":-1.},"Z":{"R1.2":1.,"B.1":-1.}}
    report = inspect(s,loads,pitch=.5)
    report["lands"] = assist.lands(s)
    zone = dict(net="V",layer="F.Cu",board_clearance=True,
                ring=[list(p) for p in sh.box(-.5,-1,4.85,1).exterior.coords[:-1]])
    request = dict(geometry=dict(pours=[zone],tracks=[],vias=[]))
    original = deepcopy(request)
    view,_ = copper_overlay.build(s,request,set(loads))
    predicted,rows = copper_reflow.predict(view,report)
    assert predicted["available"] and predicted["new_flags"]==["R1"]
    assert predicted["after"]["worst_K"]>=predicted["after"]["nominal_K"]
    trial = dict(request=request,kind="transfer",source="contact-transfer",nets=["V"],
                 estimated_reflow=predicted,exposed_planes=[])
    cases = {n:[(v,1.)] for n,v in loads.items()}
    from haslam.review.distribute import reuse_unions
    with reuse_unions():
        balanced = hybrid._relief(s,view,trial,report,rows,set(loads),{"V"},cases,None,.5)
        assert balanced==hybrid._relief(s,view,trial,report,rows,set(loads),{"V"},cases,None,.5)
    assert balanced["estimated_reflow"]["new_flags"]==[]
    assert balanced["estimated_reflow"]["after"]["worst_K"]<predicted["after"]["worst_K"]
    assert "estimated_copper_rise_K" not in balanced
    assert balanced["reflow_targets"]==["R1"] and request==original
    assert balanced["parent_edit_sha256"]==digest(request)
    assert not copper_reflow.relief(s,view,trial,report,rows,set(loads),{"Z"})
    policy = assist.intent(s,loads,{})
    trial["estimated_delta_W"] = {"V":0.}
    def variant(item):
        v = dict(item)
        v["edit"] = v.pop("request")
        v["id"] = assist._identity(report,policy,v)
        return v
    report["assist"] = dict(policy=policy,variants=[variant(trial),variant(balanced)])
    first,other = assist.options(report)["trials"]
    assert first["reflow_alternative"]["id"]==other["id"]
    assert other["estimated_reflow"]["available"]
    assert first["reflow_alternative"]["probe_change_uW"]==pytest.approx(
        sum(balanced["estimated_delta_W"].values())*1.e6,rel=1.e-5)


def test_reflow_never_turns_missing_evidence_into_clearance():
    from haslam.review import copper_reflow
    result,rows = copper_reflow.predict(None,{})
    assert rows is None and result["available"] is False
    partial = dict(complete=False,incomplete=[dict(why="unknown contact")])
    result = copper_reflow.summary(partial,None)
    assert result["reason"]=="unknown contact" and "after" not in result


def test_reflow_rejects_new_floating_islands_but_accepts_existing_ones():
    from types import SimpleNamespace
    from haslam.review import copper_reflow
    def preview(*pieces):
        fixed = sh.box(0,0,2,1)
        return SimpleNamespace(_proposed={id(p) for p in pieces},
                               _shapes={"F.Cu":[("rail",g,None) for g in (fixed,*pieces)]})
    existing = sh.box(8,0,9,1)
    active = sh.box(1,0,5,1)
    before = preview(existing,active)
    masks = {("rail","F.Cu"):[("C",sh.box(1,0,2,1))]}
    assert not copper_reflow._detached(before,preview(existing,sh.box(1,0,4,1)),masks,{"C"})
    isolated = preview(existing,sh.box(2,0,4,1))
    assert copper_reflow._detached(before,isolated,masks,{"C"})=={"C"}
    assert not copper_reflow._detached(before,isolated,masks,{"D"})
