# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Acceptance inputs and evidence gates. No network or KiCad required."""
import copy
from pathlib import Path
from types import SimpleNamespace as NS
import pytest
import shapely as sh

from haslam.stage import mechanics


@ pytest.fixture
def panel(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]/"tools/research/converter"))
    import accept19n27
    return accept19n27


def test_reservation_is_locked_and_disjoint(panel,monkeypatch):
    rows=panel.reserve()
    assert len(rows)==len({r["repo"].lower() for r in rows.values()})==12
    assert all(rows[k]["pcb_sha256"]==h for k,h in panel.PANEL.items())
    assert set(panel.HOSTS)<=rows.keys()
    monkeypatch.setitem(panel.PANEL,"collision",panel.PANEL["up4"])
    with pytest.raises(ValueError,match="duplicate"):
        panel.reserve()


def test_changed_board_rejected_before_execution(panel,tmp_path):
    folder=tmp_path/"up3/source"
    folder.mkdir(parents=True)
    for suffix in ("pcb","sch"):
        (folder/("up3.kicad_"+suffix)).write_text("changed")
    with pytest.raises(ValueError,match="unexpected"):
        panel.sources(tmp_path,"up3",dict(commit="old"))


def test_second_panel_excludes_first_and_freezes_layout_subset(panel,monkeypatch):
    first=panel.reserve()
    second=panel.reserve(True)
    assert len(second)==12 and len(set(panel.FOLLOWUP_HOSTS))==4
    assert set(panel.FOLLOWUP_HOSTS)<=second.keys()
    assert len({r["repo"].lower() for r in (first|second).values()})==24
    assert all(panel.board_pin(k)==v["pcb_sha256"] for k,v in second.items())
    monkeypatch.setitem(panel.FOLLOWUP,"buck1",panel.PANEL["up1"])
    with pytest.raises(ValueError,match="duplicate"):
        panel.reserve(True)


def test_clean_geometry_cannot_override_application_gates(panel,tmp_path):
    assert panel.application_gates(tmp_path)["width"]=="missing"
    folder=tmp_path/"eval"
    folder.mkdir()
    panel.save(folder/"width.json",{"fail":["GND"],"warn":[],"nets":{"GND":{"physics_fail":["heat"],
               "ground_injections":"plan (partial)","ground_rails":["unresolved source"]}}})
    panel.save(folder/"tombstone.json",{"warnings":[{"ref":"R1"}]})
    result=panel.application_gates(tmp_path)
    assert not result["release_ready"]
    assert result["width"]["reasons"]=={"GND":["heat"]}
    assert result["width"]["returns"]["GND"]["ground_rails"]==["unresolved source"]
    assert result["tombstone"]==["R1"]


def test_dispatch_links_and_artifacts_are_independent(panel,tmp_path):
    path=tmp_path/"in"
    path.write_text("x")
    artifact=tmp_path/"module"
    panel.save(artifact,dict(source=dict(cell="c",anchor="U1"),tracks=[{}],slots=[{"ref":"L1"}]))
    links=[("U1","L1","SW")]
    cell=dict(cell="c",roles=dict(controller=["U1"],inductor=["L1"]),nets=dict(sw="SW"),
              topology="boost",reason=None)
    report=dict(input_sha256=panel.digest(path),offers=str(tmp_path),cells=[cell])
    assert panel.audit(path,report,links)["matched_exposed_pairs"]
    assert not panel.audit(path,report,[])["matched_exposed_pairs"]
    assert not panel.audit(path,report,links*2)["matched_exposed_pairs"]
    assert panel.audit(path,report,links)["offers"]==0
    cell["offers"]=[dict(file="module",sha256=panel.digest(artifact))]
    assert panel.audit(path,report,links)["offers"]==1
    artifact.write_text("wrong")
    with pytest.raises(ValueError,match="changed module"):
        panel.audit(path,report,links)


def test_error_attribution_keeps_multiplicity_and_unidentified_errors(panel):
    def issue(*ids,rule="same",severity="error"):
        return dict(type="clearance",description=rule,severity=severity,
                    items=[dict(uuid=uid) for uid in ids])
    old=dict(violations=[issue("a","b"),issue("c"),issue(""),issue("f",severity="warning")],
             unconnected_items=[])
    new=dict(violations=[issue("b","a"),issue("a","b"),issue("c",rule="new"),issue(""),issue("f")],
             unconnected_items=[{}],unconnected_count=201)
    result=panel.drc_comparison(old,new)
    assert result["also_on_source"]=={"clearance":1}
    assert result["unmatched"]=={"clearance":4}
    assert result["host"]==dict(errors={"clearance":5},opens=201)


def test_conditional_heat_warnings_survive_acceptance(panel,tmp_path):
    (tmp_path/"eval").mkdir()
    panel.save(tmp_path/"eval/width.json",dict(fail=[],warn=["SW"],
               nets={"SW":dict(confidence="low",physics_fail=["heat"],hot_rise_c=25.)}))
    warning=panel.application_gates(tmp_path)["width"]["warning_details"]["SW"]
    assert warning["physics_fail"]==["heat"] and warning["hot_rise_c"]==25.
    assert warning["confidence"]=="low"


def test_resource_report_only_includes_numbers(panel,tmp_path):
    path=tmp_path/"resources.txt"
    assert panel.resources(path) is None
    path.write_text("Command being timed: PRIVATE\nUser time (seconds): 7.8\nSystem time (seconds): 1\n"
                    "Elapsed (wall clock) time (h:mm:ss or m:ss): 1:00:03.5\n"
                    "Maximum resident set size (kbytes): 907\n")
    assert panel.resources(path)==dict(wall_s=3603.5,cpu_s=8.8,peak_process_kib=907)


def test_edge_origin_pose_review_uses_no_connector_role_or_lock(panel):
    original=holes()
    original.footprints[0].x=0
    delivered=copy.deepcopy(original)
    delivered.footprints.reverse()
    delivered.footprints[0].x+=1
    assert not panel.edge_changes(original,delivered)
    delivered.footprints[1].rot=90
    assert panel.edge_changes(original,delivered)[0]["original"]==(0,5,0,"F")
    delivered.footprints[1].rot=360
    assert not panel.edge_changes(original,delivered)
    delivered.footprints[1].x=4
    assert len(panel.edge_changes(original,delivered))==1


def test_outer_via_overlaps_count_once_and_distinguish_drill_and_annulus(panel):
    from haslam.board.model import Via
    from circuit_fixtures import fp,board
    f=fp("P","test","test",[("1","GND","","passive")])
    f.x,f.y,f.rot,f.side=10.,20.,90.,"B"
    pad,=f.pads
    pad.ly=1  # mirrored and rotated centre (9,20)
    pad.size=(2.,1.)
    pad.layers=["B.Cu"]
    b=board([f])
    b.vias=[Via(str(i),"GND",9+x,20.,.6,.3,["F.Cu","B.Cu"])
            for i,x in enumerate((0,.6,.7,.8))]
    b.vias.append(Via("5","GND",9.,20.,.6,.3,["F.Cu","In1.Cu"],type="blind"))
    result=panel.via_pad_review(b)
    assert result["counts"]==dict(center=1,drill_only=1,annulus_only=1)
    assert result["findings"][2]["contacts"][0]["drill_edge_gap_mm"]==pytest.approx(.05)
    assert not result["unknown"]
    pad.layers=["*.Cu"]
    b.vias.pop()
    result=panel.via_pad_review(b)
    assert result["counts"]==dict(center=1,drill_only=1,annulus_only=1)
    assert len(result["findings"][0]["contacts"])==2
    b.vias[0].drill=0
    assert panel.via_pad_review(b)["unknown"]


def holes():
    return NS(footprints=[NS(ref="REF**",uuid=str(i),x=3+i*5,y=5,rot=0,side="F",
            value="hole",lib_id="drill",locked=True,courtyard=[],courtyard_back=[],
            pads=[NS(kind="np_thru_hole",net="")],body=[sh.box(-1,-1,1,1)])
            for i in range(2)],outline=[sh.box(0,0,20,10)])


def test_hole_identity_and_locked_motion(monkeypatch):
    from haslam.circuit import brief
    monkeypatch.setattr(brief,"build",lambda *a,**kw:dict(parts={}))
    board=holes()
    fixed=mechanics.anchor_parts(board)
    assert len(fixed)==2 and set(fixed)==set(mechanics.interfaces(board))
    changed=copy.deepcopy(board)
    changed.footprints.reverse()
    assert mechanics.inspect(changed,fixed)["clear"]
    changed.footprints[0].x+=1
    assert mechanics.inspect(changed,fixed)["moved"]==["@uuid:1"]
    changed.footprints[0].x=3
    assert mechanics.inspect(changed,fixed)["overlap"]
    changed.footprints.pop()
    assert not mechanics.inspect(changed,fixed)["clear"]


@ pytest.mark.parametrize("net,kind",[("GND","np_thru_hole"),("","thru_hole"),("","smd")])
def test_duplicate_electrical_parts_still_block(net,kind):
    board=holes()
    board.footprints[1].pads[0]=NS(net=net,kind=kind)
    with pytest.raises(ValueError,match="duplicate populated"):
        mechanics.anchor_parts(board)


def test_external_boundary_role_is_independent_of_part_class(monkeypatch):
    from haslam.circuit import brief
    parts = [NS(uuid=k,ref=k,locked=False,lib_id="generic",pads=[NS()],value="RF")
             for k in ("A","B","C")]
    monkeypatch.setattr(brief,"build",lambda *a,**kw:dict(parts={
        "A":dict(kind="antenna",external="antenna"),
        "B":dict(kind="connector",external="cable"),
        "C":dict(kind="inductor",external=None)}))
    assert mechanics.interfaces(NS(footprints=parts))=={"A":"antenna","B":"connector"}


def test_unused_plated_mount_is_locked_but_duplicate_electrical_parts_fail():
    board=holes()
    for f in board.footprints:
        f.pads=[NS(kind="thru_hole",drill=d,net="",number="1") for d in (3.,.5,.5)]
    assert set(mechanics.anchor_parts(board))=={"@uuid:0","@uuid:1"}
    board.footprints[0].pads[0].number="2"
    with pytest.raises(ValueError,match="duplicate populated"):
        mechanics.anchor_parts(board)
