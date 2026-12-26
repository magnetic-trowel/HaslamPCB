# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Obstacle-aware feed guidance, in isolation and on a real pose screen."""
from types import SimpleNamespace as Obj
import numpy as np
import pytest
from shapely.geometry import box, Polygon
from haslam.stage import spatial, dispatch, pathways, shared

F,B="F.Cu","B.Cu"
BOARD=box(0,0,12,12)


def field(terminals, barriers=(), back=None, landing=BOARD):
    blocks={F:list(barriers)}
    if back is not None:
        blocks[B]=list(back)
    return spatial.surfaces(BOARD,blocks,terminals,.2,[.035]*len(blocks),landing,70.)


def test_detour_and_width_response():
    points=np.array([[9.,6.],[1.,3.]])
    source=[(1.,6.,1.,(F,))]
    direct=field(source)[F].sample(points)
    detour=field(source,[box(4,1,6,10)])[F].sample(points)
    assert detour[0]>direct[0] and detour[1]==pytest.approx(direct[1])
    narrow=[box(4,0,6,5.7),box(4,6.3,6,12)]
    def penalty(amps):
        pad=[(1.,6.,amps,(F,))]
        return field(pad,narrow)[F].sample(points)[0]-field(pad)[F].sample(points)[0]
    assert penalty(8.)>penalty(.05)>0


def test_backside_load_and_legal_transition_needed():
    source=[(1.,6.,1.,(B,))]
    assert F not in field(source,back=[],landing=Polygon())
    via=field(source,back=[],landing=box(10.,1,11,11))
    p=np.array([[2.,6.]])
    assert np.isfinite(via[F].sample(p)[0])
    assert via[F].sample(p)[0]>via[B].sample(p)[0]+10
    # A common plated endpoint is a single injection.
    dual=field([(1.,6.,1.,(F,B))],back=[],landing=Polygon())
    assert dual[F].weight==dual[B].weight==via[F].weight
    assert dual[F].terminals==1


def test_rotations_and_current_reversal():
    poses=np.array([[4.,6.],[8.,6.]])
    def score(amps):
        entries={}
        for i,a in enumerate(amps):
            s=field([(1.+10*i,6.,a,(F,))])[F]
            entries[i]=[(s,0,0)]
        return spatial.price(entries,poses,(1.,0.,0.,1.))
    assert score([1.,.1]).argmin()==0
    assert score([.1,1.]).argmin()==1
    np.testing.assert_allclose(score([1.,.1]),score([-1.,-.1]))
    s=field([(1.,6.,1.,(F,))])[F]
    expected=s.sample(poses+np.array([0.,1.]))
    np.testing.assert_allclose(spatial.price({"a":[(s,1,0)]},poses,(0,-1,1,0)),expected)


def test_disconnected_or_unknown_feeds_do_not_drop_the_original():
    walls=[box(4,0,6,12)]
    assert not field([(1.,6.,1.,(F,)),(10.,6.,1.,(F,))],walls)
    assert not spatial.Atlas(None,{}).entries({},())
    poses=[(4.,6.,0)]
    m,score={},{}
    pathways.merge(m,score,poses,[])
    assert m["host_poses"]==[[4.,6.,0]] and not score
    pathways.merge(m,score,poses,[(7.,poses[0]),(3.,(8.,6.,90))])
    assert m["host_poses"]==[[4.,6.,0],[8.,6.,90]]
    assert score==dict(spatial_probe_mm=3.,spatial_added=1)


def test_expansion_preserves_explicit_bank_and_bound_membership(tmp_path,monkeypatch):
    src=tmp_path/"input"
    src.write_bytes(b"same")
    board=Obj(footprints=[Obj(ref=r) for r in ("A","B","C1","C2")])
    monkeypatch.setattr(dispatch,"load",lambda _:board)
    def cells(_):
        return [dict(cell=k,origin="inferred",required=False,topology="buck",nets={"vin":"V"},
                     roles={"controller":[k],"input_caps":["C1","C2"]}) for k in ("A","B")]
    monkeypatch.setattr(dispatch,"recognize",cells)
    monkeypatch.setattr(dispatch,"_offers",lambda b,p,d,c,t,f:dict(cells=c))
    monkeypatch.setattr(dispatch,"model_inputs",lambda b,p,c:{row["cell"]:row["nets"] for row in c})
    spec=dict(schema=dispatch.SCHEMA,automatic=False,modules=[dict(cell="A",roles={"input_caps":"C1"})])
    prepared=dispatch.prepare(src,tmp_path,spec)
    assert prepared["model_inputs"]=={"A":{"vin":"V"}}
    original,=prepared["cells"]
    original.update(bound=["A","C1"])
    report=dict(schema=dispatch.SCHEMA,input_sha256=dispatch.digest(src),cells=[original])
    refreshed=dispatch.expand(src,tmp_path,report,16)
    assert refreshed["model_inputs"]==prepared["model_inputs"]
    expanded,=refreshed["cells"]
    assert expanded==original
    report["cells"][0]["nets"]["vin"]="other"
    with pytest.raises(ValueError,match="changed cell binding"):
        dispatch.expand(src,tmp_path,report,16)
    with pytest.raises(ValueError,match="changed cell binding"):
        shared.pool([report,dict(report,cells=[dict(original,bound=["B"])])],tmp_path/"out")


def test_spatial_pick_uses_the_same_pose_when_no_data_and_changes_with_a_load():
    from test_stage_integrate import _variant_board, _variant
    from haslam.stage import integrate
    b=_variant_board(False)
    m=_variant("watts",.1,2,1)
    m.update(host_poses=[[22.,12.,0],[9.,12.,0]],spatial_poses=[[9.,12.,0]])
    m["nets"]={"vin":"VIN","sw":"SW","gnd":"GND"}
    m["ports"]=[dict(layer=F,x=0,y=0,net="vin")]
    def pick(atlas):
        fr=integrate.front(b,{"A":[("a.module.json",m)]},feed_atlas=atlas)["A"]
        pts=fr["front"]
        i,_=integrate.pick(pts,axes=("W","displaced","spatial"))
        return pts[i]["pose"],fr.get("spatial")
    baseline,_=pick(None)
    unknown,trace=pick(spatial.Atlas(b,{}))
    assert unknown==baseline and not trace["used"]
    atlas=spatial.Atlas(b,{"J.1":1.})
    atlas.maps["VIN"]={F:spatial.Surface((0,0),1.,np.tile(np.arange(36),(24,1)),1.,1)}
    chosen,trace=pick(atlas)
    assert trace["used"] and trace["poses"]==2 and chosen==[9.,12.,0] and chosen!=baseline
    assert not dispatch.spatial_match(m,b)
    anchor=next(f for f in b.footprints if f.ref=="U1")
    anchor.x,anchor.y,anchor.rot=chosen
    assert dispatch.spatial_match(m,b)
    anchor.rot=90
    assert not dispatch.spatial_match(m,b)
