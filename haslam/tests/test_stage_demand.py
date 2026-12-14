# SPDX-License-Identifier: GPL-3.0-or-later
from pathlib import Path
from types import SimpleNamespace
import pytest
from haslam.intent.facts import FactsError, check_facts
from haslam.stage.demand import define, project_fraction, redistribute


@pytest.fixture
def research(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]/"tools/research/elastic"))


def test_schedule(research):
    from stage_define import fractions
    names = [str(i) for i in range(60)]
    points = fractions(names)
    assert points == fractions(reversed(names))
    assert len(set(points.values())) == 60
    assert min(points.values()) == .3 and max(points.values()) == .95


def test_project_fraction_stable_under_placement():
    a = SimpleNamespace(ref="U",value="converter",pads=[])
    b = SimpleNamespace(ref="C",value="capacitor",pads=[])
    f = project_fraction(SimpleNamespace(footprints=[a,b]))
    a.x = 75
    assert .3 <= f <= .95
    assert f == project_fraction(SimpleNamespace(footprints=[b,a]))


@pytest.mark.parametrize("fraction", [.299, .951, True, float("nan")])
def test_fraction_range(fraction):
    with pytest.raises(FactsError):
        check_facts({"cells":{"a":{"I_out_A":2,"I_out_fraction":fraction}}})


def test_preserve_explicit_demand():
    raw = {"cells":{"a":{"I_out_A": .05}}}
    brief = {"structures":[dict(id="a",kind="commutation_cell")]}
    result, definitions = define(None,raw,brief=brief,fraction=.95,replace_evaluation=True)
    assert result == raw and definitions["a"]["source"]=="preserved"


def test_synthetic_shares_change_with_current(research):
    from stage_stress import scaled
    def sink(i):
        return dict(I_A_by_rail={"A":i},I_sustained_A_by_rail={"A":i/2},why="stated load for evaluation: old")
    facts = dict(parts=dict(x=sink(.1),y=sink(.3),z=dict(I_A_by_rail={"B":.2})),
                 cells={"c":dict(I_out_A=2,I_out_fraction=.5)})
    redistribute(facts,{"A":[2]})
    check_facts(facts)
    high = scaled(facts,.95)
    assert high["parts"]["x"]["I_A_by_rail"]["A"] == pytest.approx(.95)
    assert high["parts"]["y"]["I_sustained_A_by_rail"]["A"] == pytest.approx(1.425)
    assert high["parts"]["z"]==facts["parts"]["z"]
    assert facts["cells"]["c"]["I_out_A"]==2


def test_missing_rail_does_not_keep_stale_synthetic_current():
    part=dict(I_A_by_rail={"A":1},why="stated load for evaluation: old",theta_jb_C_W=3)
    redistribute(dict(parts=dict(x=part)),{})
    assert "I_A_by_rail" not in part and part["theta_jb_C_W"]==3


def test_copper_acceptance(research):
    from stage_polish import prefer
    def sample(cost, net="X", rise=2, over=()):
        row=dict(net=net,state="nominal",loss_W=1,rise_K=rise)
        return dict(quotes=dict(c=dict(quote_W=cost,L_nH=cost,R_mohm=cost)),
                    dc_screen=dict(results=[row],over_limit=over))
    assert prefer(sample(2),sample(1))
    assert not prefer(sample(2),sample(1,net="Y"))
    assert not prefer(sample(2),sample(1,rise=3))
    assert not prefer(sample(2),sample(1,over=["X"]))


def test_displaced_port_rechecks_every_net_and_is_transactional(tmp_path, monkeypatch):
    from shapely.geometry import Point
    from haslam.stage import wire, interface
    dst = tmp_path/"candidate.kicad_pcb"
    dst.write_bytes(b"test")
    b = SimpleNamespace(tracks=[], footprints=[], stackup=SimpleNamespace(copper=["F.Cu", "B.Cu"]))
    checks = SimpleNamespace(fills=lambda p:{}, contract=lambda *a: SimpleNamespace(allow_vip=False,check=lambda b:None))
    monkeypatch.setattr(wire,"load",lambda p:b)
    monkeypatch.setattr(wire,"stage_info",lambda *a:{})
    monkeypatch.setattr(wire,"envelope",lambda *a:Point(0,0).buffer(2))
    monkeypatch.setattr(wire,"spread",lambda *a:[])
    monkeypatch.setattr(wire.critical_write,"append_items",lambda *a,**kw:None)
    monkeypatch.setattr(wire.drc,"run",lambda *a:{})
    monkeypatch.setattr(wire.drc,"summary",lambda r:dict(errors=0,unconnected=0))
    old = dict(x=1., y=2., layer="F.Cu", current_A=.8, w_mm=.3)
    new = dict(old, x=3., layer="B.Cu")
    rows = [dict(net=n,port=old.copy()) for n in ("A","B")]
    def search(*args,**kw):
        assert kw["min_widths"]=={"A":.3}
        assert kw["currents"]=={"A":.8}
        assert not kw["allow_vip"]
        return dict(nets=[dict(net="A",port=new,walled=[],w_mm=.3,vias=0,length_mm=2.)],tracks=[],vias=[])
    monkeypatch.setattr(wire.escape,"channels",search)
    reject = True
    def verify(path,ports,**kw):
        assert len(ports)==2
        if ports[0]["port"]==old:
            raise interface.WalledPorts(["A"])
        if reject:
            raise interface.WalledPorts(["B"])
    monkeypatch.setattr(interface,"_verify_ports",verify)
    with pytest.raises(interface.WalledPorts):
        wire.movable_ports(dst,[{}],None,checks,rows)
    assert rows[0]["port"]==old
    reject = False
    wire.movable_ports(dst,[{}],None,checks,rows)
    assert rows[0]["previous_port"]==old and rows[0]["port"]==new
    assert rows[1]["port"]==old


def test_module_input_loop_has_real_unique_endpoints():
    from haslam.excite.cellquote import _input_loop
    bd=SimpleNamespace(circuit=SimpleNamespace(src=lambda *a,**kw:kw),
                       pads_of={"IN":["M.5","C.1"],"RET":["M.6","C.2"]})
    st=dict(controller="u",integrated_inductor=True,rail="IN",gnd="RET",caps=["cap"],id="cell",
            excite=dict(I=1,V=5,t_sw_ns=1,f_sw_Hz=500000),**{"class":"buck"})
    brief={"parts":{"u":{"ref":"M"}}}
    x=_input_loop(bd,st,brief)
    assert (x["pa"], x["pb"], x["scope"])==("M.5","M.6","external_input_loop")
    bd.pads_of["IN"].append("M.7")
    assert _input_loop(bd,st,brief) is None


def test_neck_requires_observed_dc(research):
    from stage_flex import supported
    dc = dict(results=[dict(net="a",state="nominal"), dict(net="b",state="unresolved")], over_limit=[])
    assert supported(dc, ["a"])
    assert not supported(dc, ["a","b"])
    assert not supported(dict(dc,over_limit=["a"]), ["a"])


def test_no_bad_cached_dc_result(research):
    from stage_synth import screen_candidates
    notes=[]
    assert not screen_candidates([(dict(dc_screen=dict(over_limit=["hot"])),None)], None,{},None,notes)
    assert any("hot" in n for n in notes)


def test_contract_rejects_collapsed_or_missing_exit(research):
    from stage_select import admissible
    contract = SimpleNamespace(external={"a","b"},parts=[("x","U1")])
    m = dict(verification="isolated_refill",interface_complete=True,parts={"U1":[]},cells=["c"],
             quotes={"c":{"state":"ok"}},ports=[dict(net="a"),dict(net="b")])
    assert admissible(m,contract)
    assert not admissible(dict(m,ports=[dict(net="a")]*2),contract)
    assert not admissible(dict(m,parts={}),contract)


def test_reinforcement_stays_on_affected_track():
    from haslam.stage import wire
    b=SimpleNamespace(stackup=SimpleNamespace(copper=["F.Cu","B.Cu"]),
                      rules=SimpleNamespace(clearance=.1,track_min=.1,netclasses={}),nets={},
                      tracks=[SimpleNamespace(layer="B.Cu",net="n",start=(0,0),end=(3,0))])
    zones = wire.reinforce(b,{"n":.6},4)
    assert len(zones)==1 and zones[0][1]=="B.Cu" and zones[0][4]==5


def test_landing_requires_width_layer_and_endpoint(monkeypatch):
    from haslam.stage import interface
    monkeypatch.setattr(interface.escape, "_current_width", lambda b,i,l:.4 if l=="Inner" else .2)
    port=dict(x=1.,y=0.,layer="Top",w_mm=.25,current_A=1.)
    t=SimpleNamespace(start=(1.,0.),end=(2.,0.),layer="Top",net="X",width=.25)
    board=SimpleNamespace(tracks=[t])
    assert interface.landing_supports(board,"X",port)
    assert not interface.landing_supports(board,"X",dict(port,x=1.5))
    assert not interface.landing_supports(board,"X",dict(port,w_mm=.3))
    assert not interface.landing_supports(board,"X",dict(port,layer="Inner"))
    t.layer="Inner"
    assert not interface.landing_supports(board,"X",dict(port,layer="Inner"))


def test_direction_is_independent_of_layer():
    from haslam.stage.wire import faces
    from haslam.stage.escape import _approach_cost
    import numpy as np
    assert faces(dict(x=5,y=0,layer="Inner"),(3,0),(1,0))
    assert not faces(dict(x=2,y=0,layer="Top"),(3,0),(1,0))
    raster = SimpleNamespace(x0=0,y0=0,nx=3,h=.1)
    targets = np.array([0,2,3,5])
    cost = _approach_cost(targets, [0,3,6], [np.arange(3)]*2, raster, (0,0), (1,0))
    assert cost[0] == cost[2] > cost[1] == cost[3] == 0


def test_destination_uses_its_own_stackup(monkeypatch):
    from haslam.stage import interface, escape
    monkeypatch.setenv("HASLAM_TRACK_HEAT","ipc2221")
    layers = ["F.Cu","In1.Cu","In2.Cu","B.Cu"]
    st = SimpleNamespace(copper=layers,cu_thickness=[.035,.018,.035,.018])
    board=SimpleNamespace(stackup=st)
    monkeypatch.setattr(escape,"layer_floors",lambda b,ns,layers:({("P",l):.15 for l in layers},{}))
    p=dict(x=0,y=0,layer="F.Cu",w_mm=.301,current_A=1.)
    widths=interface.approach_widths(board,"P",p)
    assert widths["F.Cu"] == .301
    assert widths["In1.Cu"] / widths["In2.Cu"] == pytest.approx(35/18)
    assert widths["In1.Cu"] > widths["In2.Cu"] > widths["B.Cu"] > widths["F.Cu"]
    t=SimpleNamespace(net="P",layer="In1.Cu",start=(0,0),end=(5,0),width=.301)
    board.tracks=[t]
    moved=dict(p,layer=t.layer)
    assert not interface.landing_supports(board,"P",moved)
    t.width=moved["w_mm"]=widths[t.layer]
    assert interface.landing_supports(board,"P",moved)
