# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""M19n.15 routing and field regressions."""
from pathlib import Path
import numpy as np
import pytest
from shapely.geometry import box
from haslam.stage import field_search as search,planes


def test_edge_tradeoffs_do_not_collapse():
    peaks=[8,2,4,5]
    fund=[2,8,4,5]
    rows={i:dict(axes={"pickup.peak":x}) for i,x in enumerate(peaks)}
    data={i:dict(estimate=x) for i,x in enumerate(fund)}
    for turn in range(3):
        tag,front=search.edge_candidates(rows,data,turn)
        assert set(front)=={0,1,2} and tag==turn
    data[2]["estimate"]=np.nan
    with pytest.raises(ValueError):
        search.edge_candidates(rows,data,0)


def test_edge_phase_envelope():
    b={"a":{"pickup.peak":[2,7]}}
    assert search.edge_intervals(b,{"a":[3,4,5,6]})=={"a":[0.,9.]}
    with pytest.raises(ValueError):
        search.edge_intervals(b,{"a":[1,1,1]})


def test_saturation_uses_real_fills():
    def zone(x,layer="F.Cu",net="g"):
        return dict(outline=list(box(0,0,x,x).exterior.coords),net=net,layer=layer)
    fills={"g":{"F.Cu":[box(0,0,5,5).difference(box(3,3,4,4))]}}
    zones=[zone(2),zone(5),zone(2,"B.Cu"),zone(2,net="p")]
    assert planes.effective_zones(zones,fills)==zones[1:]
    assert not planes.metal_delta(fills,fills)
    assert planes.metal_delta(fills,{"g":{"F.Cu":[box(0,0,5,5)]}})=={"g":{"F.Cu":1.}}


parametrize = pytest.mark.parametrize


@parametrize("kind",["pair","plane","slot","via"])
def test_planar_projection_matches_full(monkeypatch,kind):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]/"tools/research/converter"))
    import compare19n13 as ref
    from haslam.physics import peec
    m=ref.coupon(kind,.0004)
    args=m,.00011,1. if kind=="pair" else 4.,1<<28
    g=peec.Green(*args)
    full=peec.Green(*args,reduced=False)
    rng=np.random.default_rng(15)
    for v in (rng.normal(size=len(m.xyz)),rng.normal(size=(len(m.xyz),6))):
        np.testing.assert_allclose(g.magnetic(v),full.magnetic(v),rtol=2e-12,atol=2e-9)
    q=rng.normal(size=len(g.faces))
    np.testing.assert_allclose(g.electric(q),full.electric(q),rtol=2e-12,atol=2e-9)
    assert g.far.nbytes<full.far.nbytes


def test_no_unverified_parent(tmp_path):
    from haslam.stage.population import continuity
    assert continuity(tmp_path,dict(retained=False),tmp_path)=={}
    parent=dict(tag="p",mechanical={"clear":True},retained=True,output="bogus")
    (tmp_path/"p").mkdir()
    (tmp_path/"p"/"out.kicad_pcb").write_text("stale")
    with pytest.raises(ValueError,match="stale"):
        continuity(tmp_path,parent,tmp_path)


def test_joint_noise_keeps_ambiguous_and_conflicting_finalists():
    c=dict(shortlist=["a","b","c"],intervals={"a":{},"b":{},"c":{}},
           separated=[["a","b"],["a","c"]])
    assert search.joint_front(c,{})["status"]=="unverified"
    assert search.joint_front(c,dict(a=[1,2],b=[2,3],c=[0,.5]))["front"]==["a","b","c"]
    assert search.joint_front(c,dict(a=[1,2],b=[3,4],c=[0,.5]))["front"]==["a","c"]

def test_reserve_is_atomic(monkeypatch,tmp_path):
    from haslam.stage import population as pop
    pop.save(tmp_path/"dispatch.json",dict(cells=[dict(cell=k,offers=[1]) for k in "ab"]))
    entries={"a":{"file":"a"}}
    monkeypatch.setattr(pop,"continuity",lambda root,parent,d:entries)
    assert pop.retained_menu(tmp_path,{},tmp_path/"reserve") is None
    entries["b"]={"file":"b"}
    menu=pop.retained_menu(tmp_path,{},tmp_path/"reserve")
    assert [c["offers"][0]["file"] for c in menu["cells"]]==["a","b"]


def test_only_ambiguous_edges_refined():
    from haslam.stage.robust_return import refine_edges
    bounds={k:{"pickup.peak":[v,v+1]} for k,v in zip("abc",[1,2,7])}
    phases={k:[v]*4 for k,v in zip("abc",[1,2,7])}
    def solve(k,pitch,phase):
        assert pitch==.18 and k!="c"
        return {"pickup.peak":3. if phase==(.5,.5) else 2.}
    boxes,log=refine_edges(bounds,phases,solve)
    assert set(log)=={"a","b"} and not log["a"]["inside_previous"]
    assert boxes["a"]==[1,4] and boxes["c"]==[7,8]


def test_congestion_does_not_cross_layers():
    from types import SimpleNamespace as Obj
    from haslam.stage.routed_feedback import detours
    tracks=[Obj(net="n",layer=l,start=a,end=b) for l,a,b in
            [(1,(0,0),(1,1)),(2,(1,1),(2,0))]]
    b=Obj(tracks=tracks)
    assert not detours(b,set())
    tracks[1].layer=1
    assert detours(b,set())==[(0,0,2,0)]
    assert not detours(b,{"n"})


def test_controller_evidence_invalidates_cache(tmp_path):
    p=tmp_path/"out.kicad_pcb"
    first=search.fingerprint(tmp_path,p,"board")
    (tmp_path/"components.json").write_text("{}")
    assert first!=search.fingerprint(tmp_path,p,"board")
    assert search.restored(p,first,"board") is None

def test_failed_reserve_resumes_alternate(tmp_path,monkeypatch):
    from haslam.stage import population as pop
    failed=dict(tag="p",seed=3,retained=False)
    for tag in ("p","p-retry","p-retry-alternate"):
        path=tmp_path/tag
        path.mkdir()
        pop.save(path/"member.json",dict(tag=tag))
    monkeypatch.setattr(pop,"retained_menu",lambda *a:{"cells":[]})
    monkeypatch.setattr(pop,"evaluate_member",lambda root,tag:dict(tag=tag,recovery_of="p",opens=1))
    assert pop.recover(tmp_path,failed,{},3,1)["tag"]=="p-retry-alternate"


def test_unconnected_items_create_escape_corridors(tmp_path):
    from haslam.stage import population as pop
    row={"opens":1,"tag":"p"}
    folder=tmp_path/"p"
    folder.mkdir()
    pop.save(folder/"check.json",{"unconnected_items":[dict(items=[
        dict(pos=dict(x=1,y=2)),dict(pos=dict(x=4,y=6))])]})
    assert pop.escape_links(tmp_path,row)==[(1,2,4,6)]
    assert pop.escape_links(tmp_path,dict(row,opens=0))==[]


def test_field_receipt_integrity(tmp_path):
    import hashlib,json
    from haslam.stage import population as pop
    field={"rows":{"a":{"risk_V":2.}},"coarse":{"rows":{"a":{"risk_V":3.}}}}
    data=dict(output="A",key="B",field=field,estimate=4.)
    file=tmp_path/"receipt.json"
    digest=hashlib.sha256(json.dumps(data,sort_keys=True).encode()).hexdigest()
    pop.save(file,dict(data=data,digest=digest),compact=True)
    assert search.restored(file,"B","A")==data
    assert search.restored(file,"B","C") is None
    field["pads"]={"changed":1}
    pop.save(file,dict(data=data,digest=digest),compact=True)
    assert search.restored(file,"B","A") is None

def test_fine_phase_reversal_blocks_dominance():
    coupled=dict(shortlist=["a","b","c"],intervals={},separated=[["a","b"],["a","c"]])
    fine={"b":dict(inside_previous=True,spread_V=.4,coarse_spread_V=.1)}
    result=search.joint_front(coupled,dict(a=[0,1],b=[2,3],c=[3,4]),fine)
    assert result["status"]=="unresolved" and result["front"]==["a","b"]
    fine["a"]=dict(inside_previous=False,spread_V=.01,coarse_spread_V=.1)
    assert search.joint_front(coupled,dict(a=[0,1],b=[2,3],c=[3,4]),fine)["separated"]==[]
