# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

import json
from types import SimpleNamespace

import pytest
from shapely.geometry import box
from haslam.stage import assurance, population, promotion, host_models


def test_assurance_keeps_realized_parent_operator_and_fallback(tmp_path):
    selection=dict(nominee="p0",realized_parent="incumbent",requested_focus="vias")
    row=dict(tag="final-p2",parent="incumbent",focus="reference",selection=selection,
             requested_focus="vias",operator="copper",local=dict(proposal=dict(mode="shield")))
    record=assurance.record(tmp_path,[row],{})["members"]["final-p2"]
    assert record["parent"]=="incumbent" and record["selection"]["nominee"]=="p0"
    assert record["requested_focus"]=="vias" and record["operator"]=="copper"
    assert record["proposal_mode"]=="shield" and record["fallback"] is True
    for mismatch in (dict(operator="vias"),dict(parent="p0"),dict(requested_focus="copper")):
        with pytest.raises(ValueError,match="conflicting"):
            assurance.record(tmp_path,[dict(row,**mismatch)],{})
    older=assurance.record(tmp_path,[dict(tag="p0",focus="reference")],{})["members"]["p0"]
    assert older["operator"] is None and older["fallback"] is None


def test_no_finalist_has_explicit_failure_receipt(tmp_path):
    p=promotion.certify(tmp_path,[dict(tag="rejected",errors=1,opens=2)])
    assert not p["clean"]
    assert json.loads((tmp_path/"promotion.json").read_text())["assurance"]["members"]["rejected"]["opens"]==2


def test_receipt_cannot_claim_models_without_coverage(tmp_path):
    state=dict(representative="a",coverage={})
    rows=[dict(tag="a",axes={"loss.copper":.1},evidence={"requests":{"U1":["I_A"]}})]
    with pytest.raises(ValueError,match="unverified"):
        assurance.record(tmp_path,rows,state)
    state["coverage"]={"a":{"0.24":{"complete":True}}}
    with pytest.raises(ValueError,match="coverage"):
        assurance.record(tmp_path,rows,state)
    state["coverage"]["a"]["0.32"]={"complete":True}
    r=assurance.record(tmp_path,rows,state)
    assert r["members"]["a"]["missing_evidence"]=={"U1":["I_A"]}
    assert r["members"]["a"]["objective_bounds"] is None
    state.update(bounds={"a":{"loss.copper":[.09,.11]}},confirmed={"a":{"loss.copper":.1}})
    member = assurance.record(tmp_path,rows,state)["members"]["a"]
    assert member["refinement_confirmed"] and member["objective_bounds"] == state["bounds"]["a"]
    assert not r["coupled_model_requested"]
    (tmp_path/"power-model.json").write_text("{}")
    with pytest.raises(ValueError,match="coverage"):
        assurance.record(tmp_path,rows,state)


def test_refills_and_rule_changes_invalidate_coupled_cache(tmp_path,monkeypatch):
    from haslam.board import kicad_file
    monkeypatch.setattr(kicad_file,"load",lambda _:SimpleNamespace(footprints=[]))
    monkeypatch.setattr(assurance,"research_digest",lambda:"a")
    path=tmp_path/"out.kicad_pcb"
    path.write_text("copper")
    (tmp_path/"power-model.json").write_text("{}")
    calls=[]
    def solve(*_):
        calls.append(1)
        return {"converter.loss_W":.003},{"complete":True}
    monkeypatch.setattr(host_models,"solve",solve)
    def run(*parts):
        host_models.measure(tmp_path,path,{"VIN":{"F.Cu":parts}})
    a,b=box(0,0,2,2),box(5,5,6,6)
    run(a,b)
    run(b,a)
    assert len(calls)==1
    run(a)
    assert len(calls)==2
    path.with_suffix(".kicad_dru").write_text("changed clearance")
    run(a)
    assert len(calls)==3
    monkeypatch.setattr(assurance,"research_digest",lambda:"b")
    run(a)
    assert len(calls)==4


def test_corrupt_coupled_cache_is_recomputed_but_corrupt_final_evidence_blocks(tmp_path,monkeypatch):
    from haslam.board import kicad_file
    monkeypatch.setattr(kicad_file,"load",lambda _:SimpleNamespace(footprints=[]))
    monkeypatch.setattr(assurance,"research_digest",lambda:"v1")
    folder=tmp_path/"a"
    folder.mkdir()
    path=folder/"out.kicad_pcb"
    path.write_text("copper")
    host=dict(cell="buck",boundary="capacitor terminals")
    deck=dict(host=host,request={},design={},interface={})
    (tmp_path/"power-model.json").write_text(json.dumps(deck))
    from haslam.stage import interfaces
    monkeypatch.setattr(interfaces,"evaluate",lambda _:dict(complete=True,limits_ok=True))
    calls=[]
    field=dict(span_mm=.72,faces=10,residual=1e-10,kcl=1e-12)
    def solve(*_,pitch=.24):
        calls.append(1)
        energy=dict(mean_input_W=.02045,mean_output_W=.01845,mean_loss_W=.002,
                    profile_efficiency=.01845/.02045,worst_line_efficiency=.89)
        observation=dict(host,field=dict(field,span_mm={.24:.72,.32:1.}[pitch]),
                         battery_h=100,copper_W=2e-5,profile_energy=energy,excludes=["external wiring"])
        op=dict(status="ran",evidence=dict(observations=[observation]))
        return {"converter.battery_loss_W":.002,"converter.inverse_hours":.01},dict(complete=True,operators=dict(battery_buck=op))
    monkeypatch.setattr(host_models,"solve",solve)
    axes=host_models.measure(tmp_path,path,{})
    state=dict(representative="a",coverage={"a":{str(p):dict(complete=True) for p in assurance.BASE_PITCHES}})
    def record():
        return assurance.record(tmp_path,[dict(tag="a",axes=axes)],state)["members"]["a"]
    with pytest.raises(ValueError,match="stale copper refinement"):
        record()
    host_models.measure(tmp_path,path,{},pitch=.32)
    assert record()["converter_convergence"]=="mesh sampled"
    assert record()["battery_meshes"]["0.32"]["span_mm"]==1.
    assert record()["battery"][0]["field"]==field
    receipt=folder/"coupled.json"
    for i,damage in enumerate(("truncated","axes","proof","interface","field","span","energy"),3):
        row=json.loads(receipt.read_text())
        if damage=="axes":
            row["axes"]["converter.battery_loss_W"]=0
        elif damage=="proof":
            row["proof"]["interface"]["limits_ok"]=False
        elif damage=="interface":
            del row["proof"]["interface"]
            row["sha256"]=host_models.checksum(row)
        elif damage=="field":
            del row["proof"]["operators"]["battery_buck"]["evidence"]["observations"][0]["field"]
            row["sha256"]=host_models.checksum(row)
        elif damage in ("span","energy"):
            observation=row["proof"]["operators"]["battery_buck"]["evidence"]["observations"][0]
            if damage=="span":
                observation["field"]["span_mm"]=1.
            else:
                observation["profile_energy"]["mean_input_W"]=.002
            row["sha256"]=host_models.checksum(row)
        receipt.write_text("{" if damage=="truncated" else json.dumps(row))
        with pytest.raises(ValueError,match="converter evidence"):
            record()
        assert host_models.measure(tmp_path,path,{})==axes
        assert len(calls)==i
    path.write_text("new copper")
    with pytest.raises(ValueError,match="stale"):
        record()


def test_research_cache_tracks_component_evidence(tmp_path,monkeypatch):
    import importlib.util
    module=tmp_path/"converter"/"physics19n2.py"
    module.parent.mkdir()
    module.write_text("model")
    monkeypatch.setattr(importlib.util,"find_spec",lambda name:SimpleNamespace(origin=str(module)))
    part=module.parent/"capacitor.json"
    part.write_text("old curve")
    digest=assurance.research_digest.__wrapped__
    old=digest()
    part.write_text("new curve")
    assert old!=digest()


def test_grouped_layout_requires_both_physical_loops_at_every_mesh():
    key="cell:buck_boost_4switch:U3"
    legs=["cell:buck:U3","cell:boost:U3"]
    cell=dict(cell=key,topology="buck_boost_4switch",leg_ids=legs)
    selected={key:"pair.module.json"}
    links=assurance.physical_loops([cell],selected)
    receipt=dict(plan=dict(required=[["hotloop","cell:"+k] for k in legs]),
                 observed={"hotloop/cell:"+k:1 for k in legs})
    assurance.check_loops(links,receipt)
    receipt["observed"]["hotloop/cell:"+legs[1]]=0
    with pytest.raises(ValueError,match="unobserved specialist"):
        assurance.check_loops(links,receipt)
    with pytest.raises(ValueError,match="missing four-switch"):
        assurance.physical_loops([dict(cell,leg_ids=legs[:1])],selected)


def test_local_only_cannot_spend_router_budget(monkeypatch,tmp_path):
    from haslam.stage import shared
    monkeypatch.setattr(shared,"local",lambda *a,**kw:None)
    monkeypatch.setattr(shared,"menu",lambda *a:pytest.fail("global route"))
    assert population.route(tmp_path,"p0",plane=False,seed=2,shared_trials=1,
                            parent={},incremental=True,local_only=True) is None
    with pytest.raises(ValueError,match="incumbent"):
        population.evolve(tmp_path,1,10,local_only=True)
