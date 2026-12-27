# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Shared menus, local legalization, and convergence-aware promotion."""
from types import SimpleNamespace as Obj
from shapely.geometry import box
from shapely.affinity import translate,rotate
import pytest
from haslam.stage import bridges,dispatch,integrate,promotion,shared


def test_shared_pool_distinct_content_and_integrity(tmp_path):
    def entry(n,text):
        root=tmp_path/n
        root.mkdir()
        f=root/"same.module.json"
        f.write_text(text)
        return dict(input_sha256="host",offers=str(root),cells=[dict(cell="u",roles={},nets={},
                    offers=[dict(file=f.name,sha256=dispatch.digest(f))])])
    a,b,c=[entry(*item) for item in (("a","A"),("b","B"),("c","A"))]
    result=shared.pool([a,b,c],tmp_path/"pool")
    assert len(result["cells"][0]["offers"])==2
    assert len(a["cells"][0]["offers"])==1
    b["cells"][0]["nets"]["x"]="y"
    with pytest.raises(ValueError,match="binding"):
        shared.pool([a,b],tmp_path/"next")
    (tmp_path/"a"/"same.module.json").write_text("C")
    with pytest.raises(ValueError,match="changed proposal"):
        shared.pool([a],tmp_path/"last")


def test_pose_bound_keeps_boundary_and_all_rotated_legal_options():
    sp=object.__new__(integrate.StagePose)
    sp.inside=box(0,0,10,7)
    sp.cy_all=box(-2,-1,2,1)
    sp.poses=lambda:((x,y,a,0.) for x in range(11) for y in range(8) for a in (0,90,180,270))
    sp.at=lambda p,g:translate(rotate(g,p[2],origin=(0,0)),p[0],p[1])
    assert list(integrate.bounded_poses(sp))==[p for p in sp.poses() if sp.inside.covers(sp.at(p,sp.cy_all))]


def test_coplanar_bridge_does_not_cross_foreign_track(monkeypatch):
    from haslam.stage import copper
    monkeypatch.setattr(copper,"_track_spec",lambda *_:(.2,.2))
    board=Obj(tracks=[],vias=[])
    fills={"n":{"F":[box(0,0,1,1),box(2,0,3,1)]}}
    tracks,holes=next(bridges.coplanar(board,fills,"n"))
    assert not holes and len(tracks)==1 and tracks[0][:3]==("n","F",.2)
    board.tracks.append(Obj(net="foreign",layer="F",width=.25,start=(1.5,-1),end=(1.5,2)))
    assert not list(bridges.coplanar(board,fills,"n"))


def test_fragmented_pour_still_tries_cross_layer(tmp_path,monkeypatch):
    from haslam.route import critical_recheck,critical_write
    path=tmp_path/"out.kicad_pcb"
    path.write_text("open")
    report=dict(unconnected_items=[dict(items=[dict(description="[n]")])],violations=[])
    via=("n",2.,1.,.6,.3)
    monkeypatch.setattr(dispatch,"load",lambda p:Obj(nets={"n"}))
    monkeypatch.setattr(critical_recheck,"fills_of",lambda p:{})
    monkeypatch.setattr(bridges,"coplanar",lambda *_:iter([([("n",)],[])]*20))
    monkeypatch.setattr(bridges,"sites",lambda *_:iter([via]))
    monkeypatch.setattr(critical_write,"append_items",
                        lambda src,dest,tracks,vias:dest.write_text("closed" if vias else "open"))
    def check(file,*args,**kwargs):
        return report if path.with_name("bridge.kicad_pcb").read_text()=="open" else dict(
            unconnected_items=[],violations=[])
    result,added=bridges.close(path,report,check)
    assert added==[via] and not result["unconnected_items"] and path.read_text()=="closed"


def test_coarse_dominance_needs_two_confirmed_endpoints():
    sample={"a":[dict(loop_nH=1.)]*2,"b":[dict(loop_nH=4.)]*2}
    ref=lambda k:sample[k][0]
    r=promotion.reliable(sample,ref,ref)
    assert r["eliminated_by"]=={"b":["a"]}
    r=promotion.reliable(sample,ref,lambda k:dict(loop_nH=.8) if k=="b" else ref(k))
    assert set(r["front"])==set(sample) and r["unstable"]==["b"]
