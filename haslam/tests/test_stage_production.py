# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Contract tests at the host/specialist handoff."""
import json

import pytest

from haslam.stage import production as p
from haslam.drc_items import TRACK_CHECK


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data))


def setup_seed(tmp_path, monkeypatch):
    source = tmp_path / "host.kicad_pcb"
    source.write_text("source")
    source.with_suffix(".kicad_pro").write_text("rules")
    source.with_suffix(".haslam_intent.json").write_text("intent")
    source.with_suffix(".components.json").write_text("part facts")
    source.with_suffix(".power.json").write_text("power model")
    run = tmp_path / "s1"
    run.mkdir()
    board = run / source.name
    p.copy_board(source, board)
    board.write_text("routed")
    offers = run / "offers"
    module = "a.module.json"
    put(offers / module, dict(source=dict(cell="cell", engine="M19m")))
    entry = dict(file=module, sha256=p.dispatch.digest(offers/module), engine="M19m")
    cell = dict(cell="cell", selected=module, study=dict(complete=True, track_check=TRACK_CHECK), used=True,
                bound=["U7", "L3"], required=True, offers=[entry])
    put(run/"eval/modules.json", dict(schema=p.dispatch.SCHEMA, complete=True, offers=str(offers),
                                      output_sha256=p.dispatch.digest(board), cells=[cell]))
    put(run/"work/restarts/report.json", dict(stage=dict(summary=dict(chosen={"cell":dict(module=module)}))))
    def audit(report, src, final, stage):
        assert src == source
        assert stage["summary"]["chosen"]["cell"]["module"].endswith(module)
        report.update(complete=True, mechanics=dict(clear=True), output_sha256=p.dispatch.digest(final))
        report["cells"][0].update(used=True, selected=module)
        return report
    monkeypatch.setattr(p.dispatch,"audit",audit)
    def score(root, tag):
        assert (root/"power-model.json").read_text()=="power model"
        assert (root/"components.json").read_text()=="part facts"
        return dict(p.read(root/tag/"member.json"), errors=0,opens=0,axes={"loss.copper":1.0})
    monkeypatch.setattr(p.population,"evaluate_member",score)
    return source, run


def test_old_track_checks_need_fresh_refinement(tmp_path,monkeypatch):
    source,run=setup_seed(tmp_path,monkeypatch)
    path=run/"eval/modules.json"
    report=p.read(path)
    del report["cells"][0]["study"]["track_check"]
    put(path,report)
    with pytest.raises(ValueError,match="complete track checks"):
        p.verified(source,run)


def test_verified_reopens_selected_restart_lineage(tmp_path,monkeypatch):
    source,run=setup_seed(tmp_path,monkeypatch)
    root=run/"work/restarts"
    put(root/"summary.json",dict(kept=2,second="open-alt"))
    put(root/"policy1/restarts/report.json",p.read(root/"report.json"))
    parent=root/"policy1/out.kicad_pcb"
    parent.write_bytes(b"placed")
    start=root/"policy2/best_in.kicad_pcb"
    start.parent.mkdir()
    start.write_bytes(parent.read_bytes())
    assert p.verified(source,run)[1]=={"cell":"a.module.json"}
    start.write_bytes(b"different")
    with pytest.raises(ValueError,match="provenance"):
        p.verified(source,run)


def test_generated_project_changes_cannot_relax_copper_rules(tmp_path):
    a,b,src=[tmp_path/(name+".kicad_pcb") for name in ("parent","child","source")]
    for board in (a,b):
        put(board.with_suffix(".kicad_pro"),dict(schematic=dict(top_level_sheets=[board.stem]),clearance=.2))
    assert p.same_project(src,a,b)
    put(b.with_suffix(".kicad_pro"),dict(schematic=dict(top_level_sheets=[b.stem]),clearance=.1))
    assert not p.same_project(src,a,b)


def test_return_retry_requires_finished_gates_and_original_specialist(tmp_path,monkeypatch):
    source,run=setup_seed(tmp_path,monkeypatch)
    report=p.read(run/"eval/modules.json")
    report["cells"][0]["nets"]={"gnd":"REF"}
    put(run/"eval/modules.json",report)
    put(run/"eval/width.json",dict(fail=["REF"]))
    def local(root,tag,parent,*args,**opts):
        assert opts["return_only"]==["REF"]
        p.shutil.copytree(root/"incumbent",root/tag)
        path=root/tag/"out.kicad_pcb"
        path.write_text("parallel" if opts["parallel"] else "single")
        return dict(parent,tag=tag,output=p.dispatch.digest(path))
    monkeypatch.setattr(p.shared,"local",local)
    def finish(source,target,seed):
        if (target/source.name).read_text()=="parallel":
            return "new width failure"
    outcome=p.recover_return(source,run,tmp_path/"challenge",finish,seed=1)
    assert outcome["attempts"][0]["error"]=="new width failure"
    assert (p.Path(outcome["accepted"])/source.name).read_text()=="single"
    assert (run/source.name).read_text()=="routed"
    put(run/"eval/width.json",dict(fail=["REF","other"]))
    with pytest.raises(ValueError,match="return-only"):
        p.recover_return(source,run,tmp_path/"bad",finish,seed=1)


def test_finished_population_competes_with_seed(tmp_path, monkeypatch):
    source, run = setup_seed(tmp_path,monkeypatch)
    search = dict(focus="vias", spatial_poses=12, spatial_available=34, spatial_offers=9,
                  selection=dict(cell="offer"), field_search=dict(status="guided"),
                  host_routing=dict(kind="local"))
    def evolve(root, count, seed, *, initial, trials, seconds, local_only):
        assert len(initial)==1 and initial[0]["tag"]=="incumbent" and seconds==0 and local_only
        assert p.read(root/"dispatch.json")["cells"][0]["bound"]==["U7","L3"]
        p.shutil.copytree(root/"incumbent",root/"p0")
        path=root/"p0/out.kicad_pcb"
        path.write_text("raw")
        return initial+[dict(initial[0],tag="p0",output=p.dispatch.digest(path),**search)]
    def finish(src,target,seed):
        path=target/source.name
        assert path.read_text()=="raw"
        path.write_text("finished")
        report=p.read(target/"eval/modules.json")
        report["cells"][0]["study"]=dict(complete=True,track_check=TRACK_CHECK)
        report["output_sha256"]=p.dispatch.digest(path)
        put(target/"eval/modules.json",report)
    def certify(root,records):
        assert [(root/r["tag"]/"out.kicad_pcb").read_text() for r in records]==["routed","finished"]
        assert {k:records[1][k] for k in search} == search
        return dict(clean=True,representative="final-p0",front=["final-p0"],assurance={"complete":True})
    monkeypatch.setattr(p.population,"evolve",evolve)
    monkeypatch.setattr(p.promotion,"certify",certify)
    result=p.challenge(source,run,tmp_path/"population",finish,seed=1)
    assert set(result["runs"])=={"incumbent","final-p0"}
    assert (run/source.name).read_text()=="routed"
    monkeypatch.setattr(p.promotion, "certify", lambda root,rows:dict(clean=True,
                        representative=rows[0]["tag"],front=["incumbent"],assurance={"complete":True}))
    rejected=p.challenge(source,run,tmp_path/"other",lambda *args:"width",seed=1)
    assert list(rejected["runs"])==["incumbent"]
    assert rejected["rejected"]=={"p0":"width"}


def test_reject_stale_input_and_changed_rules(tmp_path, monkeypatch):
    src, run = setup_seed(tmp_path,monkeypatch)
    (run/"host.kicad_pro").write_text("changed")
    with pytest.raises(ValueError,match="changed project"):
        p.verified(src,run)
    (run/src.name).write_text("changed")
    with pytest.raises(ValueError,match="stale"):
        p.verified(src,run)


def test_negative_routing_budget(tmp_path):
    with pytest.raises(ValueError,match="budget"):
        p.challenge(tmp_path/"in",tmp_path/"s",tmp_path/"work",None,seed=1,count=4,seconds=-1)


def test_synthesis_uses_qualified_deck_or_fails(tmp_path, monkeypatch):
    source, run = setup_seed(tmp_path, monkeypatch)
    source.with_suffix(".power.json").unlink()
    with pytest.raises(ValueError, match="bound converter model"):
        p.challenge(source,run,tmp_path/"missing",None,seed=1,synthesized=True)
    source.with_suffix(".synth-power.json").write_text("power model")
    monkeypatch.setattr(p.population, "evolve", lambda *args, **kw:kw["initial"])
    monkeypatch.setattr(p.promotion, "certify", lambda root,rows:dict(clean=True,
                        representative="incumbent",front=["incumbent"],assurance={"complete":True}))
    result = p.challenge(source,run,tmp_path/"automatic",None,seed=1,synthesized=True)
    assert result["model"]==".synth-power.json"
    source.with_suffix(".synth-power.json").write_text("wrong model")
    source.with_suffix(".power.json").write_text("power model")
    with pytest.raises(ValueError, match="ambiguous converter models"):
        p.challenge(source,run,tmp_path/"both",None,seed=1,synthesized=True)
    source.with_suffix(".synth-power.json").unlink()
    result = p.challenge(source,run,tmp_path/"explicit",None,seed=1,synthesized=True)
    assert result["model"]==".power.json"
