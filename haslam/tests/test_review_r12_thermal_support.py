# SPDX-License-Identifier: GPL-3.0-or-later
"""Thermal grid planning, replay and individual mounting-face contacts."""
import math

import pytest
import shapely as sh

from haslam.review import focus_probe, heat, heat_mesh as fem
from haslam.review.dc import Snapshot


SPEC = dict(ambient_C=22.,h_W_m2K=12.,part_W={"H1":.08})
PAD = '(pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu"))'


def board(tmp_path,pads=PAD,side="F.Cu"):
    pcb = tmp_path/"heater.kicad_pcb"
    pcb.write_text(f"""(kicad_pcb (version 20260101)
      (layers (0 "F.Cu" signal) (2 "B.Cu" signal))
      (gr_rect (start 0 0) (end 10 4) (stroke (width 0.05) (type default))
        (fill no) (layer "Edge.Cuts"))
      (footprint "Heater" (layer "{side}") (at 2 2)
        (property "Reference" "H1") (property "Value" "Heater")
        {pads}))""")
    return Snapshot(pcb)


def test_same_capped_pair_preserves_electrical_requests_and_replays(tmp_path,monkeypatch):
    monkeypatch.setattr(fem,"MAX_GRID",160)
    s = board(tmp_path)
    seen = []

    def solve(net,loads,*,pitch,field):
        seen.append(pitch)
        return {"loss_W":0.}

    monkeypatch.setattr(s,"solve",solve)
    monkeypatch.setattr(heat,"transport",lambda *args: None)
    results = {"RAIL":dict(injection_A={},loss_W=0.)}
    row = heat.analyze(s,SPEC,results,{},.2,True)
    fine = row["refinement"]
    assert seen==[.2,.1]
    assert [row["pitch_mm"],fine["pitch_mm"]]==seen
    assert heat.notice(row)["thermal_step_mm"]==pytest.approx([math.sqrt(2),math.sqrt(.5)])
    assert "thermal_adjustment" in heat.notice(row)
    assert row["mesh_sha256"]!=fine["mesh_sha256"] and not fine["same_mesh"]
    assert fine["triangles"]>row["triangles"] and fine["denser"]
    assert row["board_W"]==pytest.approx(.08) and fine["board_W"]==pytest.approx(.08)
    assert max(row["balance"],fine["balance"])<1.e-6
    mesh,_,_ = focus_probe._loads(s,dict(results=results,checks={"heat":{"board":row}}))
    assert mesh.hash==row["mesh_sha256"] and seen[-1]==.2
    # A single-pass request still uses the finest supported capped mesh.
    single = heat.analyze(s,SPEC,{}, {},.2,False)
    assert single["mesh_sha256"]==fine["mesh_sha256"]
    assert "adjustment" not in single["thermal_grid"]


def test_distinct_requests_unchanged_and_single_cell_detected(tmp_path):
    s = board(tmp_path)
    normal = heat.analyze(s,SPEC,{}, {},1.,True)
    assert heat.notice(normal)["thermal_step_mm"]==[1.,.5]
    assert "thermal_adjustment" not in heat.notice(normal)
    large = heat.analyze(s,SPEC,{}, {},40.,True)
    assert heat.notice(large)["thermal_step_mm"]==[10.,5.]
    assert large["refinement"]["denser"]


def test_unattainable_refinement_keeps_gate_closed(tmp_path,monkeypatch):
    monkeypatch.setattr(fem,"MAX_GRID",2)
    row = heat.analyze(board(tmp_path),SPEC,{}, {},.2,True)
    assert "no distinct thermal subdivisions" in heat.notice(row)["unresolved"]
    issues,axes = [],{}
    heat.record(row,axes,issues,[])
    assert not axes and "no distinct thermal subdivisions" in issues[0]


variants = pytest.mark.parametrize


@variants("pin",["1","2"])
def test_union_does_not_hide_an_off_board_physical_land(tmp_path,pin):
    extra = f'(pad "{pin}" smd rect (at 10 0) (size 1 1) (layers "F.Cu"))'
    s = board(tmp_path,PAD+extra)
    row = heat.analyze(s,SPEC,{}, {},1.,False)
    assert f"H1.{pin} has no copper contact on F.Cu" in row["error"]
    selected = dict(SPEC,contacts={"H1":{"1":1.}})
    row = heat.analyze(s,selected,{}, {},1.,False)
    if pin=="1":
        assert "no copper contact" in row["error"]
    else:
        assert row["contact_support"]["H1"]["union_mm2"]==pytest.approx(1.)


def test_contact_filters_face_copper_and_preserves_partial_cut_area(tmp_path):
    s = board(tmp_path)
    domain = sh.box(0,0,10,4)
    metal = {"F.Cu":sh.box(0,0,2,4),"B.Cu":domain}
    m = fem.Mesh(s,domain,metal,[],1.,heat.validate(SPEC))
    support = {}
    heat.contacts(s,m,SPEC,support=support)
    assert support["H1"]["lands"][0]["copper_mm2"]==pytest.approx(.5)
    assert m.power.sum()==pytest.approx(.08)
    metal["F.Cu"] = sh.Polygon()
    m = fem.Mesh(s,domain,metal,[],1.,heat.validate(SPEC))
    with pytest.raises(ValueError,match="H1.1 has no copper contact on F.Cu"):
        heat.contacts(s,m,SPEC)


def test_back_face_padstack_excludes_drill(tmp_path):
    pad = """(pad "1" thru_hole rect (at 0 0) (size 1 1)
             (drill 0.4) (layers "*.Cu" "*.Mask")
             (padstack (mode front_inner_back) (layer "B.Cu" (shape rect) (size 2 1))))"""
    s = board(tmp_path,pad,"B.Cu")
    row = heat.analyze(s,SPEC,{}, {},1.,False)
    c = row["contact_support"]["H1"]
    assert c["face"]=="B.Cu"
    assert c["lands"][0]["shape_mm2"]==pytest.approx(2.)
    assert c["union_mm2"]==pytest.approx(2.-math.pi*.2**2,abs=.001)
    assert heat.notice(row)["warmest_source_contact"]["face"]=="B.Cu"


def test_body_without_land_and_incomplete_plating_report_unresolved(tmp_path):
    missing = heat.analyze(board(tmp_path,""),SPEC,{}, {},1.,False)
    assert "Body-only contact is unsupported" in missing["error"]
    pad = '(pad "1" thru_hole circle (at -2 0) (size 1 1) (drill .4) (layers "*.Cu" "*.Mask"))'
    clipped = heat.analyze(board(tmp_path,pad),SPEC,{}, {},1.,False)
    assert "incomplete plated wall" in clipped["error"]
