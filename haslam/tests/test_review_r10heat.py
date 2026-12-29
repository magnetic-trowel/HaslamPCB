# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent analytic balances and end-to-end tests of board heat evidence."""
import json
from types import SimpleNamespace

import numpy as np
import pytest
import shapely as sh

from haslam.review import heat, heat_mesh as mesh, portfolio, trade
from haslam.review.__main__ import main
from haslam.review.dc import Snapshot

BOARD = """(kicad_pcb (version 20260101)
  (layers (0 "F.Cu" signal) (2 "B.Cu" signal))
  (gr_rect (start 0 0) (end 17 10) (stroke (width 0.05) (type default))
    (fill no) (layer "Edge.Cuts"))
  (footprint "Terminal" (layer "F.Cu") (at 3 3)
    (property "Reference" "J1") (property "Value" "Supply")
    (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net "VIN"))
    (pad "2" smd rect (at 0 4) (size 1 1) (layers "F.Cu") (net "GND")))
  (footprint "Terminal" (layer "F.Cu") (at 14 3)
    (property "Reference" "U1") (property "Value" "Load")
    (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net "VIN"))
    (pad "2" smd rect (at 0 4) (size 1 1) (layers "F.Cu") (net "GND")))
  {tracks})"""
VIN_ID = "14263410-08c5-444d-8d85-d7542ef9e4d1"
TRACKS = f"""(segment (start 3 3) (end 14 3) (width 0.2) (layer "F.Cu")
    (net "VIN") (uuid "{VIN_ID}"))
  (segment (start 3 7) (end 14 7) (width 0.5) (layer "F.Cu")
    (net "GND") (uuid "52942a80-ea5c-49ec-be3f-bad01253c4f0"))"""
LOADS = {"VIN": {"J1.1": 1, "U1.1": -1}, "GND": {"U1.2": 1, "J1.2": -1}}
CHECKS = {"preserve_nets": ["GND"], "compact_nets": []}

# Same geometry as a PWM source and a resistive load. The supply is
# commutated at J1. The return current follows U1 back to J1.
PWM = dict(
    compact_nets=["VIN"], preserve_nets=["GND"],
    loops=dict(load=dict(drive=[["VIN","J1.1","U1.1"],["GND","U1.2","J1.2"]])),
    switching=dict(schema="haslam.review.switching/1", loads="mean",
                   operating="run", hard_edges=2, nodes={"VIN":dict(
                       drive="load", source="Synthetic pulse fixture",
                       assumptions=["Resistive load, stiff return, one hard rise and fall per cycle"],
                       corners=[dict(name="run",frequency_Hz=1e6,rise_s=1e-8,fall_s=1e-8,
                                     duty=.5,swing_V=12.,current_A=2.)])}))


HEAT = dict(ambient_C=25., h_W_m2K=10., part_W=dict(U1=.15))


def saved(tmp_path, name="test", tracks=TRACKS):
    p = tmp_path/(name+".kicad_pcb")
    p.write_text(BOARD.format(tracks=tracks))
    return p


def test_uniform_foil_matches_two_node_heat_balance():
    # Constant heat flux excites only the laterally uniform mode. The exact
    # answer is two shunts to ambient and a single dielectric conductance.
    layers = ["F.Cu","B.Cu"]
    domain = sh.box(-2,3,10,13)
    s = SimpleNamespace(z=dict(zip(layers,[.0175,1.5175])),thickness=dict.fromkeys(layers,.035),
                        board=SimpleNamespace(stackup=SimpleNamespace(gaps=[1.465])))
    for pitch in (1., .33):
        m = mesh.Mesh(s,domain,dict.fromkeys(layers,domain),[],pitch,(10.,10.))
        area = m.land([domain])
        m.power[0] += .15*area/domain.area
        t,info = m.solve()
        film = domain.area*1.e-6*10
        via = domain.area*1.e-6*.3/.001465
        exact = .15/(film*(film+2*via))*np.array([film+via,via])
        assert np.max(abs(t-exact[:,None]))<1.e-7
        assert info["balance"]<1.e-9
        assert info["board_mm2"]==pytest.approx(domain.area)


def test_copper_tangent_preserves_cut_edges():
    # Clipping a disjoint patch exactly on a board edge forms mixed geometry.
    shape = sh.GeometryCollection([sh.box(2,2,4,8),sh.LineString([(0,0),(1,0)])])
    surface = mesh.surface_only(shape)
    assert surface.equals(sh.box(2,2,4,8))
    _,_,_,a,mask,_ = mesh.tessellate(sh.box(0,0,10,10),{"F.Cu":surface},1.7)
    assert a[mask["F.Cu"]].sum()==pytest.approx(12.)


def test_neck_preserved_below_cell_pitch():
    # Keep the true diagonal width, even on a coarse thermal overlay.
    thermal = sh.LineString([(1.,1.),(3.5,3.),(4.,8.)]).buffer(.035)
    layer = dict(top=thermal,bottom=sh.box(.5,.5,6.,4.))
    domain = sh.box(0,0,10,10).difference(sh.box(6.,4.,7.,5.))
    for pitch in (1.,.4):
        _,_,_,area,masks,_ = mesh.tessellate(domain,layer,pitch)
        for k,v in layer.items():
            assert area[masks[k]].sum()==pytest.approx(v.area,rel=1.e-5)
        assert sum(area)==pytest.approx(domain.area)


def test_plated_walls_are_hollow_and_use_true_span(tmp_path):
    extra = '(via (at 9 3) (size 1) (drill 0.4) (layers "F.Cu" "B.Cu") (net "VIN"))'
    s = Snapshot(saved(tmp_path,tracks=TRACKS+extra))
    data = heat.analyze(s,HEAT,{},{},.65,True)
    assert data["plated_holes"]==1
    # A copper disc instead of a plated wall would conduct about 5x as much.
    assert data["plated_mm2"]==pytest.approx(np.pi*.02*.42,rel=.003)
    assert data["board_mm2"]==pytest.approx(170-np.pi*.2**2,abs=.001)
    domain,metal,rims = mesh.geometry(s)
    m = mesh.Mesh(s,domain,metal,rims,.5,(10.,10.))
    m.via(9.,3.,"F.Cu",.2)
    assert m.power.sum(axis=1)==pytest.approx([.1,.1])
    assert m.solve()[1]["balance"]<1.e-6


def test_signed_pulses_no_cross_term_and_no_charge_heat(tmp_path,capsys):
    p = saved(tmp_path)
    loads, checks = tmp_path/"loads.json",tmp_path/"checks.json"
    loads.write_text(json.dumps(LOADS))
    checks.write_text(json.dumps(dict(PWM,heat=HEAT)))
    assert main([str(p),"--loads",str(loads),"--checks",str(checks),"--pitch",".5","--refine"])==0
    report = json.loads(capsys.readouterr().out)
    dc = .0172*.01/.035*(1/.2+1/.5)
    for name in (None,"refinement"):
        r = report["checks"]["heat"]["board"]
        ac = report["checks"]["switching"]["VIN"]
        if name:
            r,ac = r[name],ac[name]
        assert ac["charge_W"]>0
        assert r["dc_W"]==pytest.approx(dc,rel=1.e-5)
        assert r["pulse_W"]==pytest.approx(ac["pulse_W"])
        assert r["board_W"]==pytest.approx(.15+dc+ac["pulse_W"])
        assert r["board_W"]==pytest.approx(r["rejected_W"],rel=1.e-6)
        assert r["peak_board_C"]==pytest.approx(25+r["peak_rise_K"])
        assert r["peak_rise_K"]>=r["contact_rise_K"]["U1"]>0
    source = tmp_path/"analysis.json"
    source.write_text(json.dumps(report))
    assert main(["--report",str(source),"--next"])==0
    assert len(json.loads(capsys.readouterr().out)["board_heat"]["peak_board_C"])==2


def test_loaded_thermal_portfolio_has_independent_mesh(tmp_path,capsys):
    src = saved(tmp_path)
    dst = saved(tmp_path,"wide",TRACKS.replace("(width 0.2)","(width 0.5)"))
    p = tmp_path/"portfolio.json"
    p.write_text(json.dumps(dict(boards=dict(a=src.name,b=dst.name),baseline="a",loads=LOADS,
                              checks=dict(heat=HEAT),prefer="board_rise_K",pitch_mm=1.)))
    r = portfolio.load(p,refine=True)
    assert not r["unresolved"]
    assert r["recommended"]=="b"
    assert len(r["records"]["a"]["samples"]["board_rise_K"])==3
    assert "contact_rise_K/U1" in r["axes"]
    assert trade.decision(r)["primary"]["board_heat"]=="lower"
    assert len(trade.table(r)["rows"]["b"]["board_rise_K"])==3
    report = tmp_path/"heat-result.json"
    report.write_text(json.dumps(r))
    assert main(["--report",str(report),"--variant","all"])==0
    view = json.loads(capsys.readouterr().out)
    assert set(view["choices"])=={"a","b"}
    assert view["recommended"]=="b"
    assert view["choices"]["b"]["absolute"]["board_rise_K"]==pytest.approx(
        trade.interval(r["records"]["b"],"board_rise_K"),rel=.0001)


def test_heat_input_contract(tmp_path):
    s = Snapshot(saved(tmp_path))
    for change in (dict(h_W_m2K=0),dict(ambient_C=False),dict(part_W=dict(U1=-.1)),
                   dict(contacts={"U1":{"1":.6}}),dict(units="°F"),dict(h_W_m2K={"F.Cu":1})):
        with pytest.raises(ValueError):
            heat.validate(dict(HEAT,**change))
    for change in (dict(part_W=dict(FAKE=.1)),dict(contacts={"U1":{"4":1.}}),dict(part_W={})):
        assert "error" in heat.analyze(s,dict(HEAT,**change),{},{},.5,False)
    first = heat.analyze(s,dict(HEAT,contacts={"U1":{"1":1.}}),{},{},.5,False)
    doubled = heat.analyze(s,dict(HEAT,contacts={"U1":{"1":1.}},part_W=dict(U1=.30)),{},{},.5,False)
    assert doubled["peak_rise_K"]==pytest.approx(2*first["peak_rise_K"])
    assert "error" in heat.analyze(s,HEAT,{"VIN":{"error":"open"}},{},.5,False)
