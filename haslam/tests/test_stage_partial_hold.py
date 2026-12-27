# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Actual host pick, deadline and retention path with deterministic KiCad verdicts."""
from types import SimpleNamespace as NS
import pytest
from shapely.geometry import box

from haslam.stage import integrate, pose_pool
from haslam.joint import stages
from test_stage_halo_offer import fixture
from haslam.stage import halo_offer


def test_no_check_after_placement_consumes_wall_reserve(monkeypatch):
    from haslam import budget
    for room, kept in [(0, 10), (10, -1), (10, 10)]:
        monkeypatch.setattr(budget, "room", lambda: room)
        monkeypatch.setattr(budget, "kept_room", lambda: kept)
        if min(room, kept) <= 0:
            with pytest.raises(integrate.OutOfTime, match="finish reservation"):
                stages._require_check_room()
        else:
            stages._require_check_room()


def test_intercomponent_pad_gap_checked_even_on_a_control_net(monkeypatch):
    from haslam.stage import copper
    from place_terms_fixtures import board, fp
    monkeypatch.setattr(copper,"net_clearance",lambda *_:.2)
    parts=[fp("U1","IC",[("1","EN",0.,0.,.5,.5),("2","VIN",0.,1.,.5,.5)],10.,10.),
           fp("C2","C",[("2","GND",0.,0.,.5,.5)],10.65,10.)]
    b=board(parts,size=(30.,20.),layers=2,planes=())
    moves={f.uuid:(f.x,f.y,0.,"F") for f in parts}
    fail,=integrate.pad_clearance_failures(b,moves)
    assert fail["distance_mm"]==pytest.approx(.15)
    assert fail["required_mm"]==.2
    moves[parts[1].uuid]=(10.7,10.,0.,"F")
    assert not list(integrate.pad_clearance_failures(b,moves))


def test_trapped_pins_guide_placement_without_losing_the_loss_extreme():
    def offer(watts,pins):
        return dict(obj={"W.stage":watts,"trapped_ports":pins,"loop_mm":1,"exposure":2,"switch_mm2":1})
    front=integrate.non_dominated([offer(.010,3),offer(.017,0),offer(.014,1)])
    assert len(front)==3
    choice,rep=integrate.pick(front)
    assert choice==1 and rep["pin_egress"]["eligible"]==[1]
    assert rep["vs_lowest_watts"]["index"]==0
    assert integrate.pick(front,axes=tuple(["W"]))[0]==0
    legacy=offer(.009,0)
    del legacy["obj"]["trapped_ports"]
    mixed=integrate.non_dominated(front+[legacy])
    assert len(mixed)==4
    assert "pin_egress" not in integrate.pick(mixed)[1]


def test_partial_land_remains_a_tradeoff_until_refill():
    board, original = fixture()
    complete, _ = halo_offer.alternative(board, original)
    for m in (original, complete):
        m["host_poses"] = [[18.,12.,0.]]
    cell = original["source"]["cell"]
    variants = [("original",original),("complete",complete)]
    pool = pose_pool.PosePool(board,(),{},("track",),print,None,None)
    fr = pool.front(cell,variants,None)["front"]
    assert {c["module"] for c in fr} == {"original","complete"}
    chosen = fr[integrate.pick(fr,axes=("W",))[0]]
    assert chosen["module"]=="complete"
    assert chosen["obj"]["split_thermal_lands"]==0
    pool.reject(chosen)
    retry=pool.front(cell,variants,None)["front"]
    assert retry and all(c["module"]=="original" for c in retry)
    board.zones[0].outline=box(0,0,2,2)
    pool=pose_pool.PosePool(board,(),{},("track",),print,None,None)
    assert all("split_thermal_lands" not in c["obj"] for c in pool.front(cell,variants,None)["front"])


@ pytest.mark.parametrize("timeout,verified",[(True,True),(False,True),(True,False)])
def test_deadline_after_one_cell_fails(tmp_path,monkeypatch,timeout,verified):
    from haslam.route import critical_write
    from haslam import budget
    placed=tmp_path/"placed.kicad_pcb"
    placed.write_text("raw")
    stages_obj=NS(opts={},input=placed,stage_report={},log=lambda *_:None,_load=lambda p:None)
    monkeypatch.setattr(stages,"_project",lambda *a:None)
    monkeypatch.setattr(critical_write,"routing",lambda path:[])
    monkeypatch.setattr(integrate,"feed_currents",lambda *a:{})
    monkeypatch.setattr(budget,"NEEDS",{},raising=False)
    monkeypatch.setattr(budget,"wall_left",lambda:5.)
    monkeypatch.setattr(budget,"kept_room",lambda:5.)
    mods=[(key,dict(source={"cell":key})) for key in ["A","B"]]
    def front(self,cell,variants,blocked):
        if self.rejected:
            raise (integrate.OutOfTime if timeout else ValueError)("deadline")
        self.current[cell]=cell
        sp=NS(footprint=lambda pose:box(0,0,1,1))
        c=dict(cell=cell,module=cell,path=cell,pose=[1,2,0],feed_mode="track",
               obj={"W.stage":1,"exposure":2,"loop_mm":3,"switch_mm2":1},_sp=sp,_m=variants[0][1])
        return dict(variants=[],front=[c],considered=1)
    monkeypatch.setattr(pose_pool.PosePool,"front",front)
    def attempt(path,held,mods,res,*a):
        held.write_text("A only")
        return res,dict(held=[dict(cell="A",legal={"as_moved":{"ok":True}} if verified else {})],
                        skipped=[dict(cell="B",why=["conflict"])])
    stages_obj._hold_once=attempt
    stages.HaslamStages._hold(stages_obj,placed,mods,NS(report={},problem=NS()),3,50,{},NS(footprints=[]),
                              menu={k:[(k,m)] for k,m in mods})
    report=stages_obj.stage_report
    assert "deadline" in report["hold_error"]
    if timeout and verified:
        assert placed.read_text()=="A only"
        assert stages_obj._stage_cells=={"A"}
        assert set(report["summary"]["chosen"])=={"A"}
        assert "exposure" in report["front"]["A"]["pick"]["pick_axes"]
    else:
        assert placed.read_text()=="raw"
        assert report["summary"]["held"]==0


@ pytest.mark.parametrize("outcome",["clear","trapped","timeout","unknown","no_room","relieved"])
def test_port_trial_preserves_legal_backup(tmp_path,monkeypatch,outcome):
    from haslam.route import critical_write
    from haslam.stage import port_escape
    from haslam import budget
    placed=tmp_path/"placed.kicad_pcb"
    placed.write_text("raw")
    runner=NS(opts={},input=placed,stage_report={},log=lambda *_:None,_load=lambda p:p.read_text())
    monkeypatch.setattr(stages,"_project",lambda *a:None)
    monkeypatch.setattr(critical_write,"routing",lambda path:[])
    monkeypatch.setattr(integrate,"feed_currents",lambda *a:{})
    monkeypatch.setattr(budget,"NEEDS",{},raising=False)
    monkeypatch.setattr(budget,"room",lambda:0 if outcome=="no_room" else 5.)
    monkeypatch.setattr(budget,"kept_room",lambda:5.)
    mod=("A",dict(source={"cell":"A"}))
    def front(self,cell,variants,blocked):
        assert outcome!="no_room"
        self.current[cell]=cell
        sp=NS(footprint=lambda pose:box(0,0,1,1))
        candidates=[dict(cell=cell,module=cell,path=cell,pose=[x,2,0],feed_mode="track",
                         obj={"W.stage":x,"exposure":x,"loop_mm":x,"switch_mm2":x},_sp=sp,_m=mod[1])
                    for x in (1,2)]
        return dict(variants=[],front=candidates,considered=2)
    monkeypatch.setattr(pose_pool.PosePool,"front",front)
    def attempt(path,held,mods,res,seed,time_s,opts,imm,poses,lg):
        held.write_text(str(poses["A"][0]))
        if poses["A"][0]==2 and outcome=="timeout":
            raise integrate.OutOfTime("deadline")
        return res,dict(held=[dict(cell="A",locked=["U1"],legal={"as_moved":{"ok":True}})],skipped=[])
    runner._hold_once=attempt
    def inspect(board,refs):
        assert refs==["U1"]
        clear=board=="2" and outcome=="clear"
        return dict(clear=clear,trapped=[] if clear or (board=="2" and outcome=="unknown") else [{"ref":"U1"}])
    monkeypatch.setattr(port_escape,"inspect",inspect)
    def relieve(src,dst,members,**kwargs):
        if outcome!="relieved":
            return dict(accepted=False)
        dst.write_text("moved")
        return dict(accepted=True,after=dict(clear=True,trapped=[]))
    monkeypatch.setattr(port_escape,"relieve",relieve)
    stages.HaslamStages._hold(runner,placed,[mod],NS(report={},problem=NS()),3,50,{},NS(footprints=[]),
                              menu={"A":[mod]})
    if outcome=="no_room":
        assert "deadline" in runner.stage_report["hold_error"]
        assert placed.read_text()=="raw"
    elif outcome=="relieved":
        assert placed.read_text()=="moved"
        assert runner.stage_report["hold"]["port_relief"]["accepted"]
        assert "escape_trials" not in runner.stage_report
    else:
        assert placed.read_text()==("2" if outcome=="clear" else "1")
        assert runner.stage_report["escape_trials"][0]["accepted"]==(outcome=="clear")
