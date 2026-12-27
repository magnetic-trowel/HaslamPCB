# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy
import json
from pathlib import Path

import pytest
import shapely as sh

from haslam.board.model import Stackup, Track
from haslam.stage import dispatch, egress, switching
from test_stage_port_escape import fixture
from test_stage_halo_offer import fixture as halo_fixture


def test_winding_screen_compares_rated_states_without_claiming_zone_copper():
    b = fixture()
    b.stackup = Stackup(["F.Cu","B.Cu"],[.035,.035],[1.53],[4.])
    for f in b.footprints:
        f.pads[0].x = f.pads[0].y = 0
    b.tracks = [Track("t","a","F.Cu",.3,(2,3),(8,3))]
    drive = {"a":{"U.1":[1.,1.],"J.1":[-1.,-1.]}}
    cell = dict(nets=dict(sw="a"), winding_limit_A=2.)
    axes, rows = switching.winding_screen(b,cell,drive)
    assert len(rows) == 1 and rows[0]["net"] == "a"
    half, _ = switching.winding_screen(b,dict(cell,winding_limit_A=1.),drive)
    assert axes["winding_rise_C"] == pytest.approx(4*half["winding_rise_C"])
    assert axes["winding_density_A_mm2"] == pytest.approx(2*half["winding_density_A_mm2"])
    b.tracks[0].width = .6
    wide, _ = switching.winding_screen(b,cell,drive)
    assert all(0 < wide[k] < axes[k] for k in axes)
    b.tracks = []
    with pytest.raises(ValueError):
        switching.winding_screen(b,cell,drive)


def test_offset_joint_uses_sheet_even_without_a_zone():
    from haslam.physics.width import physics_net, _offset_contacts
    import shapely as sh
    lands = [("U.1", sh.box(-.5,-.5,.5,.5), ["F.Cu"]),
             ("L.1", sh.box(5.5,-.5,6.5,.5), ["F.Cu"])]
    tracks = [Track("a","S","F.Cu",.4,(0.,0.),(3.,0.)),
              Track("b","S","F.Cu",.4,(3.,.1),(6.,.1))]
    args = ("S",tracks,[],lands,{},{"U.1":1., "L.1":-1.},2.,10.)
    assert _offset_contacts("S",tracks,lands)
    auto = physics_net(*args)
    reference = physics_net(*args,sheet_thermal=True)
    assert auto["resistance_model"] == "sheet"
    for k in ["j_a_mm2","hot_rise_c"]:
        assert auto[k] == reference[k] and auto[k] > 0
    tracks[1].start = (3.,0.)
    assert not _offset_contacts("S",tracks,lands)
    tracks[1].end = (5.4,0.)
    assert _offset_contacts("S",tracks,lands)


def test_rated_winding_front_keeps_tradeoffs_and_unknown_coverage():
    from haslam.stage import integrate
    base = dict(loop_mm=5., switch_mm2=1., exposure=0.)
    cheap = dict(obj={**base, "W.stage":.01, "winding_rise_C":15., "winding_density_A_mm2":300.})
    cool = dict(obj={**base, "W.stage":.02, "winding_rise_C":5., "winding_density_A_mm2":180.})
    front = integrate.non_dominated([cheap, cool])
    assert len(front) == 2
    assert set(integrate.WINDING_AXES) <= set(integrate.pick(front)[1]["pick_axes"])
    assert integrate.pick(front, axes=("W",))[0] == 0
    assert integrate.pick(front, axes=("winding_rise_C",))[0] == 1
    unknown = dict(obj={**base, "W.stage":.001})
    mixed = integrate.non_dominated([unknown, cheap, cool])
    assert len(mixed) == 3
    report = integrate.pick(mixed)[1]
    assert set(report["incomplete_winding_axes"]).isdisjoint(report["pick_axes"])


def enclosed():
    host=fixture()
    local=deepcopy(host)
    local.stackup=Stackup(["F.Cu","B.Cu"],[.035,.035],[1.53],[4.])
    local.footprints.pop()
    pts=[(1.4,2.4),(2.6,2.4),(2.6,3.6),(1.4,3.6),(1.4,2.4)]
    local.tracks=[Track(str(i),"return","F.Cu",.2,a,b)
                  for i,(a,b) in enumerate(zip(pts,pts[1:]))]
    return host,local


def test_only_lone_terminals_leading_outside_the_stage_are_screened():
    host,local=enclosed()
    row,=egress.inspect(host,local,{})["trapped"]
    assert row["net"]=="a" and row["number"]=="1"
    assert not egress.inspect(local,local,{})["ports"]
    assert not egress.inspect(host,local,{"a":{}})["ports"]
    local.tracks.pop()
    local.copper={"other":{"F.Cu":[local.outline[0]]}}
    assert egress.inspect(host,local,{})["ports"][0]["status"]=="planar"
    assert local.copper


def test_reserve_a_rotated_exit_only_on_the_pin_layer():
    host,local=enclosed()
    row,=egress.inspect(host,local,{})["trapped"]
    f,=local.footprints
    f.rot=90
    p,=f.pads
    p.size=(1.6,.4)
    rule,g,wire,diam=next(egress.reservations(local,[row],.2,.6))
    assert (wire,diam)==(.2,.6) and rule.layers==["F.Cu"]
    assert rule.vias and rule.tracks
    assert g.covers(sh.Point(p.x,p.y+1.5))
    assert not g.covers(sh.Point(p.x-1,p.y))


@ pytest.mark.parametrize("fails",[False,True])
def test_retry_preserves_parent_and_both_thermal_alternatives(tmp_path, monkeypatch, fails):
    b,m=halo_fixture()
    path=tmp_path/"in.kicad_pcb"
    path.write_text("fixture")
    def route(*args, reserve=(), **kw):
        if reserve and fails:
            raise sh.errors.GEOSException("blocked lead")
        candidate=deepcopy(m)
        trapped=[] if reserve else [dict(net="out")]
        candidate["screen"]={"trapped_ports":len(trapped)}
        return candidate, dict(pin_egress=dict(trapped=trapped)), None
    monkeypatch.setattr(switching,"variant",route)
    cell=dict(cell="cell:buck:U1",reason=None)
    report=dispatch._offers(b,path,tmp_path,[cell],1,None)
    folder=Path(report["offers"])
    data=[json.loads((folder/r["file"]).read_text()) for r in cell["offers"]]
    assert [m["screen"]["trapped_ports"] for m in data]==([1,1] if fails else [1,1,0,0])
    if fails:
        assert cell["egress_failures"]==[dict(trial=0,error="blocked lead")]


def test_winding_pours_follow_per_net_rules_only_in_rated_trials(monkeypatch):
    from types import SimpleNamespace
    from haslam.stage import copper
    cell = dict(nets=dict(sw="A", sw_out="B", vin="C"))
    board = SimpleNamespace(rules=object())
    gaps = {"A": .15, "B": .35}
    monkeypatch.setattr(copper, "net_clearance", lambda b, n: gaps[n])
    assert switching.winding_clearances(board, cell, None) == {}
    assert switching.winding_clearances(board, cell, 3) == gaps
    board.rules = None
    assert switching.winding_clearances(board, cell, 3) == {}


def test_capacity_retries_use_declared_current_and_keep_parent_history(tmp_path, monkeypatch):
    b,m=halo_fixture()
    path=tmp_path/"in.kicad_pcb"
    path.write_text("fixture")
    net=next(p.net for f in b.footprints for p in f.pads if p.net)
    nodes=[[f.ref,p.number] for f in b.footprints for p in f.pads if p.net==net]
    row=dict(name=net,nodes=nodes,i_max=3)
    doc=tmp_path/"netlist.json"
    doc.write_text(json.dumps(dict(nets=[row])))
    cell=dict(cell="cell:buck:U1",reason=None,nets=dict(sw=net))
    calls=[]
    def route(board,c,seed,store,bound,prior,*,routing_A,**kw):
        calls.append((seed,prior,routing_A))
        if seed==1 and routing_A is None:
            raise ValueError("unrouted")
        return dict(deepcopy(m),screen={}),dict(pin_egress=dict(trapped=[])),seed
    monkeypatch.setattr(switching,"variant",route)
    report=dispatch._offers(b,path,tmp_path,[cell],3,None)
    assert calls==[(0,None,None),(1,0,None),(2,0,None),(1,None,3)]
    assert {r["file"] for r in cell["offers"]} >= {
        "stage-0-0.module.json","stage-0-2.module.json","stage-0-1.capacity.module.json"}
    for bad in (dict(row,nodes=nodes[:-1]),dict(row,i_max=True),dict(row,i_max=-1)):
        assert dispatch.winding_demand(b,cell,[bad]) is None
    assert dispatch.winding_demand(b,cell,[row,row]) is None
    doc.write_text("{}")
    with pytest.raises(ValueError,match="changed routing netlist"):
        dispatch.audit(report,path,path,{})
