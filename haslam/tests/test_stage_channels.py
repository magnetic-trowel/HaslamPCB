# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""M19n.17 channel estimates, anchored replay, and convergence controls."""
from types import SimpleNamespace as Obj

import numpy as np
from shapely.geometry import box
from shapely.prepared import prep

from haslam.stage import channels,pathways,promotion


def test_only_marginal_capacity_is_charged():
    pts=np.array([[3.,0.],[3.,2.],[7.,0.]])
    links=[(1,2.,9,2.)]*3
    price=channels.pressure(pts,(0,0,3,2),(0,0,10,4),[(3,3,6,4)],links,1.)
    np.testing.assert_allclose(price,[2,1,0])
    assert list(channels.gaps(1,8,[(2,4),(3,6),(6.5,9)]))==[(1,2),(6,6.5)]


def test_two_subpitch_lanes_cannot_be_combined():
    pts=np.array([[0.,.6]])
    score=channels.pressure(pts,(0,0,4,1),(0,0,4,2.2),[],[(0,1,4,1)]*2,1.)
    assert score[0]==2


def test_cut_is_rotation_symmetric_and_nonnegative():
    p=np.array([[1.,0.],[0.,1.],[2.,3.]])
    links=[(1,1,7,4),(2,1,7,3)]*3
    flip=lambda a:(a[1],a[0],a[3],a[2])
    board=(0,0,8,5)
    rect=(0,0,4,1)
    a=channels.pressure(p,rect,board,[],links,.8)
    b=channels.pressure(p[:,::-1],flip(rect),flip(board),[],list(map(flip,links)),.8)
    assert np.all(a>=0)
    np.testing.assert_allclose(a,b)


def test_filter_preserves_legal_candidates_in_order():
    g=box(0,0,1,1)
    fixed=box(1,0,5,1).difference(box(2,0,3,1))
    rng=np.random.default_rng(9)
    pts=rng.uniform(-1,6,(1000,2))
    score=rng.random(len(pts))
    sp=Obj(cy={"F":g},_ko_fp={"F":prep(fixed)},_icy_g={},at=lambda _,x:x)
    keep=list(pathways.feasible_order(sp,(0,0,0),pts,score))
    valid=[i for i in np.argsort(score) if fixed.intersection(box(*pts[i],*(pts[i]+1))).area<=1e-3]
    assert len(keep)<len(pts)
    valid_set=set(valid)
    assert [i for i in keep if i in valid_set]==valid


def host():
    def fp(ref,x):
        return Obj(ref=ref,pads=[Obj(net="n",number="1",x=x,y=1.)],side="F",rot=0.,locked=True)
    return Obj(footprints=[fp("J1",0.),fp("J2",3.)],stackup=Obj(copper=["F.Cu","B.Cu"]),
               tracks=[],vias=[],zones=[])


def test_whole_net_replay_requires_matching_fixed_ends():
    b,a=host(),host()
    assert channels.anchored(b,a,())=={"n"}
    assert not channels.anchored(b,a,["n"])
    b.footprints[1].locked=False
    assert not channels.anchored(b,a,())
    b.footprints[1].locked=True
    a.footprints[1].pads[0].x+=.001
    assert not channels.anchored(b,a,())


def test_no_overwrite_or_blind_via_conversion():
    b,a=host(),host()
    b.tracks=[Obj(net="n")]
    assert not channels.anchored(b,a,())
    b.tracks=[]
    a.vias=[Obj(net="n",layers=["F.Cu","In1.Cu"])]
    assert not channels.anchored(b,a,())
    a.vias=[]
    a.zones=[Obj(net="n")]
    assert not channels.anchored(b,a,())


def test_loop_reversal_cannot_hide_behind_stable_pickup():
    data={"a":[{"loop_nH":v,"loss.copper":1.} for v in (1.,2.)],
          "b":[{"loop_nH":3.,"loss.copper":2.}]*2}
    out=promotion.reliable(data,lambda k:dict(loop_nH=1.,**{"loss.copper":1.}),
                            lambda k:dict(loop_nH=4.,**{"loss.copper":1.}))
    check=out["mesh_checks"]["a"]["loop_nH"]
    assert check["reversal"] and not check["held_out"]
    assert out["bounds"]["a"]["loop_nH"][1]>=4.
    assert "b" in out["front"]

def test_shared_via_contact_conserves_current_and_barrel_drop():
    from haslam.physics.copper_sheet import evaluate
    from shapely import union_all
    left,right=box(-.4,-.2,-.05,.2),box(.05,-.2,.4,.2)
    via=Obj(x=0.,y=0.,size=.5,drill=.2,layers=["F.Cu","B.Cu"],net="g",type="through")
    sink=("s",box(3,-.2,3.4,.2),["B.Cu"])
    def solve(pads,inj):
        return evaluate("g",[],[via],pads+[sink],{"B.Cu":[box(0,-.2,3.2,.2)]},
                        dict(inj,s=-1.),{"F.Cu":.035,"B.Cu":.035},1.6,{"F.Cu":.001,"B.Cu":.001},
                        pitch=.16,z={"F.Cu":0.,"B.Cu":1.6},electrical_only=True,loss_map="closed")
    a=solve([("a",left,["F.Cu"]),("b",right,["F.Cu"])],dict(a=.25,b=.75))
    b=solve([("ab",union_all([left,right]),["F.Cu"])],dict(ab=1.))
    assert a["pad_V"]["a"]==a["pad_V"]["b"]
    np.testing.assert_allclose(a["power"],b["power"],rtol=1e-8)
    assert 0<a["barrel_loss"][0][-1]<a["power"]
    np.testing.assert_allclose(a["moments"][:,3:].sum(axis=0),[3.2-.1125,0,1.6],atol=1e-7)

def test_failed_holdout_cannot_evict_even_a_distant_rival():
    sample={"a":[{"loop_nH":1.},{"loop_nH":1.1}],"b":[{"loop_nH":9.}]*2}
    out=promotion.reliable(sample,lambda k:{"loop_nH":1.05},lambda k:{"loop_nH":1.4})
    assert set(out["front"])=={"a","b"} and out["unstable"]==["a"]


def test_ripup_releases_only_minimal_inherited_conflicts():
    def track(net,x,layer):
        return Obj(net=net,layer=layer,width=.2,start=(x,0),end=(x,3))
    b=Obj(tracks=[track("a",1,"F"),track("b",2,"F"),track("c",1,"B"),
                  track("locked",3,"B"),track("far",8,"B")],vias=[],
          stackup=Obj(copper=["F","B"]))
    assert channels.blockers(b,{"a","b","c","far"},[(0,1,4,1)],.3)==["c"]
    assert not channels.blockers(b,{"far"},[(0,1,4,1)],.3)


def test_return_bridge_requires_same_continuous_sheet():
    from haslam.stage.bridges import tied
    from shapely.geometry import Point
    pair=[box(0,0,1,1),box(2,0,3,1)]
    contacts=[Point(.5,.5),Point(2.5,.5)]
    assert not tied(pair,pair,contacts)
    assert tied(pair,[box(0,0,3,1)],contacts)=={(0,1)}
    assert not tied(pair,[box(0,0,3,1)],contacts[:1])


def test_multilayer_detour_is_optional():
    pts=np.array([[3.,0.]])
    args=pts,(0,0,3,2),(0,0,10,4)
    links=[(1,2.,9,2.)]*3
    first=[(3,3,6,4)]
    a=channels.multilayer(*args,({"F":first},1.),links,1.)
    b=channels.multilayer(*args,({"F":first,"B":[]},1.),links,1.)
    assert 0<=b[0]<=a[0] and a[0]>0


def test_mesh_cache_recovers_only_missing_levels_and_rejects_changed_fills(tmp_path):
    from haslam.stage.convergence import SPANS,ladder
    p=tmp_path/"out.kicad_pcb"
    p.write_text("input")
    calls=[]
    def run(h):
        calls.append(h)
        return dict(span=h,rows={"s":dict(risk_V=h)})
    fills={"A":{"F":[box(0,0,2,3)]}}
    first,hits=ladder(tmp_path,p,fills,run)
    assert not hits and calls==list(SPANS)
    next(tmp_path.rglob("0.52.json")).write_text("{}")
    again,hits=ladder(tmp_path,p,fills,run)
    assert again==first and len(hits)==3 and calls==[*SPANS,.52]
    fills["A"]["F"].append(box(5,5,6,6))
    assert not ladder(tmp_path,p,fills,run)[1]
    p.with_suffix(".kicad_dru").write_text("changed")
    assert not ladder(tmp_path,p,fills,run)[1]


def test_shifted_check_targets_contested_oscillation_and_only_widens():
    samples={k:[dict(loop_nH=v) for v in values] for k,values in
             {"a":[1.,2.],"b":[1.2,1.2],"far":[11.,11.]}.items()}
    def refine(k):
        return dict(loop_nH=1.1) if k=="a" else samples[k][-1]
    def confirm(k):
        return dict(loop_nH=1.7) if k=="a" else samples[k][-1]
    out=promotion.reliable(samples,refine,confirm,lambda k:dict(loop_nH=5.))
    assert list(out["shifted"])==["a"]
    assert out["bounds"]["a"]["loop_nH"][1]>=5.
    assert "a" in out["unstable"]


def test_intact_reference_layer_is_reserved_for_return(monkeypatch):
    from haslam.stage import copper
    monkeypatch.setattr(copper,"_via_spec",lambda board,net:(.6,.3,.2))
    edge=box(0,0,10,8)
    board=Obj(stackup=Obj(copper=["F","I1","I2","B"]),footprints=[],tracks=[],vias=[],
              outline=[edge],zones=[Obj(net="ref",layers=["I1"],outline=edge)],keepouts=[])
    model,pitch=channels.layers(board,"ref",.2)
    assert list(model)==["F","I2","B"] and pitch==1.
    board.zones[0].outline=box(1,1,2,2)
    assert len(channels.layers(board,"ref",.2)[0])==4
