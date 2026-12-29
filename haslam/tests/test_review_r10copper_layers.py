# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Opt-in multilayer contact searches must preserve every ordinary choice."""
from copy import deepcopy
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
import shapely as sh

from haslam.review import assist, checks, copper_layers, copper_overlay, stage
from haslam.review.__main__ import inspect
from haslam.review.dc import Snapshot
from test_review_dc import pad, pcb, track
from test_review_r8assist import EDGE


def scene(tmp_path):
    def obj(text,i):
        return text[:-1]+f'(uuid "abc{i:05d}-abcd-1234-bcde-0123456789ab"))'
    def via(x):
        return f'(via (at {x} 0)(size .7)(drill .3)(layers "F.Cu" "B.Cu")(net "V"))'
    objects = EDGE+pad("A",0)+pad("B",11)
    objects += obj(track(0,11,.2),1)+obj(track(1,10,2.,layer="In1.Cu"),2)
    objects += obj(via(1),3)+obj(via(10),4)
    path = pcb(tmp_path,objects)
    path.write_text(path.read_text().replace('(2 "B.Cu"','(4 "In1.Cu" power)(6 "In2.Cu" power)(2 "B.Cu"'))
    rules = dict(min_track_width=.13,min_clearance=.16,min_copper_edge_clearance=.3)
    path.with_suffix(".kicad_pro").write_text(json.dumps(dict(board=dict(design_settings=dict(rules=rules)))))
    return Snapshot(path)


def build(s,**extra):
    loads = {"V":{"A.1":1.,"B.1":-1.}}
    requests = dict(compact_nets=[],**extra)
    policy = assist.intent(s,loads,requests)
    report = inspect(s,loads,pitch=.5,sections=True)
    report["checks_sha256"] = policy["checks_sha256"]
    report["checks"] = checks.analyze(s,requests,.5,False,results=report["results"])
    report["assist"] = assist.build(s,report,loads,policy,pitch=.5)
    return report


def test_disabled_and_blocked_leave_ordinary_slots_alone(tmp_path,monkeypatch):
    s = scene(tmp_path)
    with monkeypatch.context() as patch:
        patch.setattr(copper_layers,"propose",lambda *a,**k:pytest.fail("disabled action executed"))
        ordinary = build(s)
        assert "layers" not in assist.options(ordinary)["copper_choices"]
    prior = [v["edit"] for v in ordinary["assist"]["variants"]]
    for request in (False,{},{"through_stack":list(s.z)[::-1],"allow_through":["V"]},
                    {"through_stack":list(s.z),"allow_through":["V"],"yield_planes":{"V":["F.Cu"]}}):
        report = build(s,layer_trials=request)
        assert [v["edit"] for v in report["assist"]["variants"]]==prior
        handle = assist.preview(report)["copper_choices"]["layers"]
        assert handle["experimental"] and not handle["available"] and handle["reason"]


def test_through_stack_contacts_have_inner_witness_and_replay(tmp_path):
    s = scene(tmp_path)
    report = build(s,layer_trials=dict(through_stack=list(s.z),allow_through=["V"]))
    handle = assist.options(report)["copper_choices"]["layers"]
    assert handle["available"],handle
    item = report["assist"]["variants"][handle["slot"]-1]
    assert item["id"]==handle["id"] and item["layer_forecast"]["experimental"]
    assert set(item["layer_forecast"]["pair_sites"]["V"])=={"F.Cu/In1.Cu"}
    assert set(item["layer_forecast"]["landing_layers"]["V"])=={"F.Cu/In1.Cu"}
    assert item["estimated_delta_W"]["V"]<0
    receipt = stage.stage(s,report,item["id"],tmp_path/"staged")
    assert not receipt["refilled"]
    after = Snapshot(tmp_path/"staged"/"board.kicad_pcb")
    amps = {"A.1":1.,"B.1":-1.}
    assert after.solve("V",amps,pitch=.5)["loss_W"] < s.solve("V",amps,pitch=.5)["loss_W"]
    tampered = deepcopy(report)
    tampered["checks"]["layer_trials"]["permissions"]["request"]["allow_through"] = []
    with pytest.raises(ValueError,match="permission"):
        stage.stage(s,tampered,item["id"],tmp_path/"rejected")


def test_cut_permission_is_not_permission_to_sever_a_plane_or_lose_a_contact():
    plane = sh.box(0,0,10,4)
    pad = sh.box(1,1,2,2)
    before = SimpleNamespace(fills={"P":{"B.Cu":[plane]}},_shapes={"B.Cu":[("P",pad,1),("P",plane,2)]})
    def check(parts,permissions):
        after = SimpleNamespace(fills={"P":{"B.Cu":parts}})
        return copper_layers._cuts(before,after,permissions)
    allowed = {("P","B.Cu")}
    with pytest.raises(ValueError,match="permission"):
        check([sh.box(0,0,9,4)],set())
    with pytest.raises(ValueError,match="splits"):
        check([sh.box(0,0,3,4),sh.box(4,0,10,4)],allowed)
    with pytest.raises(ValueError,match="orphans"):
        check([sh.box(3,0,10,4)],allowed)
    assert check([sh.box(0,0,9,4)],allowed)=={"P":{"B.Cu":4.}}


def test_single_landing_barrel_rejected(tmp_path):
    s = scene(tmp_path)
    via = dict(net="V",size=.6,drill=.3,at=[5.,.9],layers=["F.Cu","B.Cu"])
    view,_ = copper_overlay.build(s,dict(geometry=dict(vias=[via])),{"V"})
    with pytest.raises(ValueError,match="conducting layers"):
        copper_layers._support(view,{"V"},view.board.vias[-1:])


def test_exposure_mismatch_and_inactive_authority_blocked(tmp_path):
    s = scene(tmp_path)
    request = dict(through_stack=list(s.z),allow_through=["V"])
    report = build(s,layer_trials=request)
    handle = assist.options(report)["copper_choices"]["layers"]
    escaped = assist.expand(report,handle["id"])
    escaped["trial"]["layer_forecast"]["landing_layers"] = {}
    with pytest.raises(ValueError,match="exposure"):
        copper_layers.replay(s,report,escaped)
    for roles in (dict(compact_nets=["V"]),dict(preserve_nets=["V"]),dict(editable_nets=[])):
        with pytest.raises(ValueError,match="loaded"):
            copper_layers._authority(s,report,dict(escaped["policy"],**roles))


def test_enabled_cli_and_saved_report_are_readable(tmp_path,capsys):
    from test_review_r8assist import command
    s = scene(tmp_path)
    inputs = {"V":{"A.1":1.,"B.1":-1.}}
    file = tmp_path/"loads.json"
    file.write_text(json.dumps(inputs))
    spec = tmp_path/"checks.json"
    spec.write_text(json.dumps(dict(layer_trials=dict(through_stack=list(s.z),allow_through=["V"]))))
    args = [str(s.board.path),"--loads",str(file),"--pitch",".5","--assist","--checks",str(spec)]
    report = command(capsys,args)
    saved = tmp_path/"result.json"
    saved.write_text(json.dumps(report))
    brief = command(capsys,["--report",str(saved),"--actions"])
    handle = brief["assist"]["copper_choices"]["layers"]
    assert handle["available"] and handle["experimental"]


def test_outer_only_contact_is_not_reported_as_multilayer_evidence(tmp_path):
    s = scene(tmp_path)
    path = Path(s.board.path)
    path.write_text(path.read_text().replace('(layer "In1.Cu")','(layer "B.Cu")'))
    s = Snapshot(path)
    via = dict(net="V",size=.6,drill=.3,at=[5.,0.],layers=["F.Cu","B.Cu"])
    view,_ = copper_overlay.build(s,dict(geometry=dict(vias=[via])),{"V"})
    with pytest.raises(ValueError,match="inner-layer landing"):
        copper_layers._support(view,{"V"},view.board.vias[-1:])


def test_unchanged_pair_sweep_preserves_all_ports_and_reuses_no_other_mesh(tmp_path,monkeypatch):
    from itertools import combinations
    from haslam.review import copper_transfer as transfer
    s = scene(tmp_path)
    path = Path(s.board.path)
    more = track(1,10,1.7,layer="In2.Cu")[:-1]+'(uuid "eedcba98-abcd-1234-bcde-0123456789ab"))'
    path.write_text(path.read_text()[:-1]+more+")")
    s = Snapshot(path)
    drives = [({"A.1":1.,"B.1":-1.},1.)]
    mesh,_,_,active,V = transfer._states(s,"V",drives,.5)
    layers = [b[5] for b in mesh[2] if active[b[0][:,0]].any()]
    assert set(layers)==set(s.z)  # The through stack includes back annuli.
    examined = []
    contacts = transfer.ContactScreen.contacts
    def observe(screen,via):
        examined.append((via.x,via.y))
        return contacts(screen,via)
    monkeypatch.setattr(transfer.ContactScreen,"contacts",observe)
    def rows(pool):
        out = []
        for ll in combinations(layers,2):
            links = transfer._collect(s,"V",mesh,active,V,drives,s,layers=ll,pool=pool)
            out.extend((ll,p.via,p.arms,p.resistance,p.ends[0].tolist(),p.ends[1].tolist()) for p in links)
        return out
    expected = rows(None)
    prior = len(examined)
    examined.clear()
    local = transfer.PairAccess(s,s,"V",mesh,active)
    assert rows(local)==expected and expected
    assert len(examined)==len(set(examined))<prior
    assert set(local.index)==set(layers)
    with pytest.raises(ValueError,match="different rail or mesh"):
        transfer._collect(s,"V",mesh,active.copy(),V,drives,s,pool=local)
