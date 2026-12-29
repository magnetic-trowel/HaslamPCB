# SPDX-License-Identifier: GPL-3.0-or-later
"""Contract tests for the developer bridge. Native DRC runs remain separate."""
from pathlib import Path
import sys
from types import SimpleNamespace

import pytest

from bridge import Stages, identities, save
from pilot import decision, inputs, pose_hash, verify


def test_loads_without_switching_remain_explicit(tmp_path):
    values = dict(loads={"5V":{"J.1":1,"U.1":-1}},fixed={"J":"mount"},
                  checks={"sense":{"drop":{"net":"5V","positive":"J.1","negative":"U.1"}}},
                  roles={"compact":[]},plan={"drive":[]})
    for key,obj in values.items():
        save(tmp_path/(key+".json"),obj)
    loads,checks,fixed,drive = inputs(tmp_path)
    assert fixed==["J"] and drive==[] and loads==values["loads"]
    assert checks==dict(values["checks"],compact_nets=[])
    assert not (tmp_path/"reference.kicad_pcb").exists()


def test_roles_cannot_silently_replace_an_explicit_compact_net(tmp_path):
    for key,obj in dict(loads={},checks={"compact_nets":["X"]},plan={},fixed=[],roles={"compact":[]}).items():
        save(tmp_path/(key+".json"),obj)
    with pytest.raises(ValueError,match="role"):
        inputs(tmp_path)


def saved(x,side="F"):
    f = SimpleNamespace(uuid="a",ref="A",side=side,x=x,y=0,rot=90,pads=[])
    return SimpleNamespace(board=SimpleNamespace(footprints=[f]))


def test_all_anchors_and_sides_are_checked_even_when_unchanged_in_the_spec():
    a,b,c = saved(5),saved(4),saved(5,"B")
    assert len({pose_hash(p) for p in (a,b,c)})==3
    verify(a,b,{"A":[4,0,90]})
    for p in (b,c):
        with pytest.raises(ValueError,match="unexpected movement"):
            verify(a,p,{})


def test_frozen_arm_selection_preserves_distinct_geometry_and_aliases(tmp_path):
    board = SimpleNamespace(saved=SimpleNamespace(board_sha256="base"))
    pose = tmp_path/"pose.json"
    save(pose,{"requested":{"A":[0,0,0]}})
    choices = [dict(kind="joint",id="a"),dict(kind="guided",also=["aligned"],id="b")]
    spec = ({},{},[],[])
    def run(label, flags, **kw):
        import json
        assert label=="layout" and "--layout" in flags
        request = json.loads((tmp_path/"request.json").read_text())
        return dict(board_sha256="base",solver_version="test",request_sha256="r",
                    placement={"alternatives":choices},
                    inputs=dict(spec=request,loads={},checks={}))
    runner = SimpleNamespace(out=tmp_path,wheel=True,reviewer=run,ledger={})
    for arm,key in (("fit","a"),("guided","b"),("aligned","b")):
        args = SimpleNamespace(pose=pose,arm=arm,seed=13)
        assert decision(args,board,spec,runner)[1]["id"]==key


def test_stage_rejects_a_sidecar_change(tmp_path):
    runner = Stages(tmp_path,{"stages":{}},None)
    source = tmp_path/"start.kicad_pcb"
    source.write_bytes(b"start")
    source.with_suffix(".kicad_pro").write_bytes(b"rules")
    before = identities(source)
    folder = tmp_path/"staged"
    folder.mkdir()
    target = folder/"board.kicad_pcb"
    target.write_bytes(b"placed")
    target.with_suffix(".kicad_pro").write_bytes(b"changed")
    runner.reviewer = lambda *a,**kw:dict(variant="p",parent_sha256=before[".kicad_pcb"],
                                         board_sha256=identities(target)[".kicad_pcb"])
    with pytest.raises(ValueError,match="project mismatch"):
        runner.stage({"id":"p"},tmp_path/"placed.kicad_pcb",before)
    assert not (tmp_path/"placed.kicad_pcb").exists()


skipif = pytest.mark.skipif


@skipif(sys.platform!="linux" or not Path("/usr/bin/time").exists(),reason="Linux bridge")
def test_timings_belong_to_each_independent_command(tmp_path):
    case = {"stages":{}}
    runner = Stages(tmp_path,case,None)
    for name in ["a","b"]:
        assert runner.run(name,[sys.executable,"-I","-c","print(42)"],10,report=name+".json")==42
        row = case["stages"][name]
        assert row["wall_s"]>0 and row["exit"]==0 and row["peak_rss_KiB"]>0
    assert "failed_stage" not in case


def trial(root, arm, *, checks=None, metrics=None):
    import hashlib
    import json
    checks = checks or {}
    payload = json.dumps([{},checks],sort_keys=True).encode()
    path = root / "a-1" / arm
    path.mkdir(parents=True)
    save(path/"loads.json",{})
    save(path/"checks.json",checks)
    save(path/"result.json",dict(name="a",seed=1,start_sha256="board",arm=arm,
                                 budget_s=95,rounds=2,status="measured",issues=[],
                                 review_inputs_sha256=hashlib.sha256(payload).hexdigest(),
                                 errors={},opens=0,samples=metrics or {"probe_W":[.2,.1]}))
    return [(root,arm)]


def test_equal_attempts_do_not_hide_an_incomplete_switching_result(tmp_path):
    from compare import compare
    lhs = trial(tmp_path,"raw")
    rhs = trial(tmp_path,"fit")
    result = compare(lhs,rhs,"fixture")
    assert result["choices"][0]["axis"]=="probe_W"
    assert result["comparisons"]["probe_W"]["equal"]==1
    with pytest.raises(ValueError,match="same attempt"):
        compare(lhs+lhs,rhs+rhs,"fixture")
    incomplete = trial(tmp_path,"guided",checks={"switching":{"nodes":{"SW":{}}}})
    with pytest.raises(ValueError,match="layout_W"):
        compare(lhs,incomplete,"fixture")
    save(tmp_path/"a-1"/"fit"/"checks.json",{"new":"case"})
    with pytest.raises(ValueError,match="changed"):
        compare(lhs,rhs,"fixture")


def test_mismatched_electrical_scenarios_cannot_form_a_pair(tmp_path):
    from compare import compare
    lhs = trial(tmp_path,"raw")
    rhs = trial(tmp_path,"fit",checks={"compact_nets":["hot"]})
    with pytest.raises(ValueError,match="different starts"):
        compare(lhs,rhs,"probe_W")


def test_trial_manifest_binds_project_and_separates_retries(tmp_path):
    from hashlib import sha256
    from manifest import build
    directory = tmp_path / "a-1" / "raw"
    directory.mkdir(parents=True)
    board = directory / "board.kicad_pcb"
    board.write_bytes(b"board")
    side = board.with_suffix(".kicad_dru")
    side.write_bytes(b"rules")
    meta = {"a-1":{"board":"a","seed":1,"data":str(tmp_path),"pcb":"start"}}
    save(directory/"result.json", dict(name="a",seed=1,start_sha256="start",arm="raw",
         status="measured",sha256=sha256(board.read_bytes()).hexdigest(),errors={},opens=0,
         source_files={".kicad_pcb":"start",".kicad_dru":sha256(side.read_bytes()).hexdigest()}))
    rows,counts,ledger = build(meta,tmp_path,["raw"],series="retry")
    assert counts=={"measured":1}
    assert rows[0]["arm"]==ledger[0]["arm"]=="retry-raw" and rows[0]["assisted"] is False
    assert rows[0]["files"][".kicad_dru"]==sha256(side.read_bytes()).hexdigest()
    side.write_bytes(b"changed")
    with pytest.raises(ValueError,match="project"):
        build(meta,tmp_path,["raw"])
    with pytest.raises(ValueError,match="distinct"):
        build(meta,tmp_path,["raw","raw"])


def test_reference_supplies_project_only_without_replacing_the_start(tmp_path):
    from pilot import fixture_files
    blank = tmp_path/"start.kicad_pcb"
    ref = tmp_path/"reference.kicad_pro"
    (tmp_path/"human.kicad_pcb").write_bytes(b"routed original")
    ref.write_bytes(b"rules")
    with pytest.raises(ValueError,match="blank-board"):
        fixture_files(blank,tmp_path)
    blank.write_bytes(b"blank")
    assert fixture_files(blank,tmp_path)=={".kicad_pcb":blank,".kicad_pro":ref}
    assert fixture_files(blank,tmp_path,v1=True)=={".kicad_pcb":blank}
    (tmp_path/"human.kicad_pro").write_bytes(b"different rules")
    with pytest.raises(ValueError,match="conflicting"):
        fixture_files(blank,tmp_path)
    actual = blank.with_suffix(".kicad_pro")
    actual.write_bytes(b"start rules")
    assert fixture_files(blank,tmp_path)[".kicad_pro"]==actual


def test_thermal_inputs_are_explicit_and_replayable(tmp_path):
    scenario = {"ambient_C":25,"h_W_m2K":10,"part_W":{"L1":.5}}
    for key,obj in dict(loads={},checks={},plan={},fixed=[],thermal=scenario).items():
        save(tmp_path/(key+".json"),obj)
    assert inputs(tmp_path)[1]=={"heat":scenario}
    assert inputs(tmp_path,v1=True)[1]=={}
    save(tmp_path/"checks.json",{"heat":dict(scenario,ambient_C=90)})
    with pytest.raises(ValueError,match="thermal"):
        inputs(tmp_path)


def test_optional_reservation_receipt_keeps_pristine_parent(tmp_path):
    from pilot import reserve
    request = tmp_path/"open.json"
    save(request,{"opens":["B"]})
    parent = tmp_path/"placed.kicad_pcb"
    parent.write_bytes(b"clean placement")
    parent.with_suffix(".kicad_dru").write_bytes(b"custom rules")
    before = identities(parent)
    runner = Stages(tmp_path,{"stages":{}},None)
    result = dict(inputs=dict(spec={"opens":["B"]},checks={},intent=None),
                  reservations=[],request_sha256="r",board_sha256=before[".kicad_pcb"])
    runner.reviewer = lambda *a,**kw:result
    assert reserve(runner,parent,request,"all",{},None) is None
    assert not (tmp_path/"prewired.kicad_pcb").exists()
    result["reservations"].append(dict(id="R1",net="B",points_mm=[[0,0],[2,1]]))
    target = tmp_path/"reserved"/"board.kicad_pcb"
    target.parent.mkdir()
    target.write_bytes(b"placed with hints")
    receipt = dict(variant="R1",request_sha256="r",nets=["B"],segments=1,
                   parent_sha256=before[".kicad_pcb"],board_sha256=identities(target)[".kicad_pcb"])
    runner.reviewer = lambda stage,*a,**kw: result if stage=="reserve" else receipt
    with pytest.raises(ValueError,match="sidecars"):
        reserve(runner,parent,request,"R1",{},None)
    target.with_suffix(".kicad_dru").write_bytes(b"custom rules")
    copy = reserve(runner,parent,request,"R1",{},None)
    assert identities(copy)==identities(target)
    assert identities(parent)==before
    assert runner.ledger["reservation"]==receipt


def test_exact_sharing_keeps_a_native_failure_and_checks_rules(tmp_path,monkeypatch):
    import pilot
    left,right = tmp_path/"raw",tmp_path/"fit"
    left.mkdir()
    right.mkdir()
    source = saved(1)
    source.board.tracks,source.board.vias,source.board.copper = [],[],[]
    monkeypatch.setattr(pilot,"Snapshot",lambda path:source)
    for root in (left,right):
        for stem in ("start","placed"):
            (root/(stem+".kicad_pro")).write_bytes(b"rules")
            (root/(stem+".kicad_pcb")).write_bytes(b"reset" if stem=="start" else root.name.encode())
        save(root/"loads.json",{})
        save(root/"checks.json",{})
    def case(folder):
        return dict(name="case",arm=folder.name,stages={},seed=2,start_sha256=identities(
                    folder/"start.kicad_pcb")[".kicad_pcb"],source_files=identities(folder/"start.kicad_pcb"),
                    native_policy_sha256="frozen",pose_sha256=pose_hash(source),
                    placed_sha256=identities(folder/"placed.kicad_pcb")[".kicad_pcb"])
    first = dict(case(left),source_intact=True,status="placement DRC",
                 pre_errors={"overlapping_footprints":1},stages={"preflight":{"wall_s":1.2}})
    save(left/"result.json",first)
    save(left/"preflight.json",{"violations":[]})
    runner = Stages(right,dict(case(right),seed=3),None)
    assert not pilot.share_route(runner,left,source,{})
    runner.ledger["seed"]=2
    save(right/"loads.json",{"different":True})
    with pytest.raises(ValueError,match="scenario"):
        pilot.share_route(runner,left,source,{})
    save(right/"loads.json",{})
    assert pilot.share_route(runner,left,source,{})
    assert runner.ledger["status"]=="placement DRC" and runner.ledger["shared_s"]==1.2
    assert (right/"independent_placed.kicad_pcb").read_bytes()==b"fit"
    assert (right/"placed.kicad_pcb").read_bytes()==b"raw"
    assert (right/"preflight.json").read_bytes()==(left/"preflight.json").read_bytes()
