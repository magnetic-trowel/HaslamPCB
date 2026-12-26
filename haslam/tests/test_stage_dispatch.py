# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Specialist selection and physical survival are separate obligations."""
import copy
import json
from types import SimpleNamespace as Obj

import pytest
import shapely as sh

from haslam.stage import dispatch as D
from haslam.route.hotloop import hard_zone


def test_alternative_binds_project_and_board_before_finish(tmp_path):
    folder = tmp_path / "trial"
    folder.mkdir()
    board = folder / "board.kicad_pcb"
    board.write_text("option")
    rules = board.with_suffix(".kicad_dru")
    rules.write_text("rules")
    item = dict(board=board.name, sha256=D.digest(board), project=D.project_evidence(board))
    study = dict(complete=True, handoff=dict(alternatives={"one": item}))
    assert D.verified_alternative(folder, study, "one") == board
    rules.write_text("different")
    with pytest.raises(ValueError, match="project"):
        D.verified_alternative(folder, study, "one")
    rules.write_text("rules")
    board.with_suffix(".kicad_pro").write_text("unexpected")
    with pytest.raises(ValueError, match="project"):
        D.verified_alternative(folder, study, "one")
    board.write_text("replaced")
    with pytest.raises(ValueError, match="board changed"):
        D.verified_alternative(folder, study, "one")
    (tmp_path / board.name).write_text("option")
    item["board"] = "../" + board.name
    with pytest.raises(ValueError, match="location"):
        D.verified_alternative(folder, study, "one")


def cell(ref="U1"):
    return dict(cell="cell:buck:"+ref, topology="buck", roles=dict(controller=[ref],inductor=["L1"]),
                nets=dict(vin="BATT"), required=False,origin="inferred",reason=None)


def spec(*modules, **kw):
    return dict(schema=D.SCHEMA,modules=list(modules),**kw)


def test_inference_and_explicit_subset():
    cells = [cell(),cell("U2")]
    assert D.resolve(cells,spec()) == cells
    selected, = D.resolve(cells,spec(dict(roles={"controller":"U2","inductor":["L1"]}),automatic=False))
    assert selected["required"] and selected["cell"]=="cell:buck:U2"
    assert not cells[1]["required"]


def test_contradiction_rejected():
    for bad in [
    dict(roles=dict(controller="U1",inductor="D1")),
    dict(roles=dict(controller="U1"),nets=dict(vin="GND")),
    dict(roles=dict(controller="U1"),topology="boost"),
    dict(roles=dict(controller="U1"),required="false"),
    dict(cell="unknown"),dict(roles=dict(controller="U1"),ignorable=True),
    ]:
        with pytest.raises(ValueError):
            D.resolve([cell()],spec(bad))


def test_multiple_switch_nodes_require_disambiguation():
    a = cell()
    b = dict(a,cell=a["cell"]+":5")
    with pytest.raises(ValueError):
        D.resolve([a,b],spec(dict(roles={"controller":"U1"})))
    with pytest.raises(ValueError):
        D.resolve([a],spec(dict(cell=a["cell"]),dict(cell=a["cell"])))


def test_unassigned_lands_exclude_routes_without_a_common_net(monkeypatch):
    from haslam.stage import gridhost
    pads=[Obj(x=x,y=2,net=net,drill=hole)
          for x,net,hole in [(2,None,0),(4,"",.4),(6,"SW",0)]]
    board=Obj(outline=[sh.box(0,0,8,4)],stackup=Obj(copper=["F","B"]),
              footprints=[Obj(pads=pads)])
    monkeypatch.setattr(gridhost,"pad_poly",lambda f,p:sh.box(p.x-.2,1.8,p.x+.2,2.2))
    grid,holes,nets=gridhost.blocks(board,.1)
    assert dict(nets)=={"SW":[(60,20,False)]}
    assert grid[:,20,20].tolist()==[-1,0]
    assert grid[:,40,20].tolist()==[-1,-1]
    assert holes[20,20]==holes[40,20]==-1
    assert grid[0,60,20]==1


def test_router_protects_local_pour_and_routes_through_reference_plane():
    assert hard_zone("haslam-pst:cell:buck:U1:gnd")
    assert not hard_zone("haslam-pst:cell:buck:U1:gnd:plane")


def test_survival_and_independent_removal_controls(tmp_path,monkeypatch):
    from haslam import module
    b = Obj(footprints=[Obj(ref=r,value=r,pads=[],uuid=r,x=i,y=0,rot=0,side="F")
                        for i,r in enumerate(["U1","L1"])],
            tracks=[Obj(start=(0,0),end=(1,0),width=.3,net="SW",layer="F.Cu")],
            vias=[Obj(x=1,y=0,net="SW",size=.6,drill=.3)],
            zones=[Obj(net="GND",layers=["B.Cu"],outline=sh.box(0,0,1,1))],
            outline=[sh.box(-1,-1,2,2)],rules=None)
    p = dict(moves={"U1":(0,0,0,"F"),"L1":(1,0,0,"F")},refs=["U1","L1"],unmatched=[],
             tracks=[dict(a=(0,0),b=(1,0),width=.2,net="SW",layer="F.Cu")],
             vias=[vars(b.vias[0])],zones=[dict(net="GND",layer="B.Cu",outline=list(b.zones[0].outline.exterior.coords),holes=[])])
    monkeypatch.setattr(module,"plan",lambda *a,**k:p)
    m = dict(anchor={"ref":"U1"},slots=[{"ref":"L1"}],tracks=p["tracks"],vias=p["vias"],copper=p["zones"])
    assert D.measure(b,m)["retained"]
    # Same endpoints, but the routed semicircle leaves the required span bare.
    changed = copy.deepcopy(b)
    changed.tracks[0].mid = (.5, .5)
    assert not D.measure(changed,m)["retained"]
    from haslam.stage.copper import _track_geom
    copper = _track_geom(changed.tracks[0])
    assert copper.contains(sh.Point(.5, .5)) and not copper.contains(sh.Point(.5, 0))
    for key in ("tracks","vias","zones"):
        changed = copy.deepcopy(b)
        getattr(changed,key).clear()
        assert not D.measure(changed,m)["retained"]
    changed = copy.deepcopy(b)
    changed.footprints[1].x += .1
    assert not D.measure(changed,m)["retained"]
    path = tmp_path/"test.module.json"
    path.write_text(json.dumps(m))
    monkeypatch.setattr(D,"load",lambda path:b)
    c = dict(cell(),required=True,offers=[dict(file=path.name,sha256=D.digest(path),engine="M19m")])
    r = dict(cells=[c],offers=str(tmp_path),input_sha256=D.digest(path))
    stage = dict(summary=dict(chosen={c["cell"]:dict(module=path.name)}))
    assert D.audit(copy.deepcopy(r),path,path,stage)["complete"]
    unknown=dict(summary=dict(chosen={c["cell"]:dict(module="different.module.json")}))
    optional=copy.deepcopy(r)
    optional["cells"][0]["required"]=False
    with pytest.raises(ValueError,match="absent from dispatch"):
        D.audit(optional,path,path,unknown)
    held=D.audit(optional,path,path,stage)
    released=D.audit(held,path,path,dict(stage,default_flow=dict(delivered="default flow")))
    assert released["complete"] and not released["cells"][0]["used"]
    assert "selected" not in released["cells"][0] and "geometry" not in released["cells"][0]
    orphan = copy.deepcopy(b)
    orphan.zones[0].name = "haslam-pst:" + c["cell"] + ":ground"
    with monkeypatch.context() as patch:
        patch.setattr(D, "load", lambda p: b if p == path else orphan)
        (tmp_path / "unreported").write_bytes(b"changed")
        missing = D.audit(copy.deepcopy(released), path, tmp_path / "unreported", {})
        assert not missing["complete"]
        assert missing["unbound_specialist_zones"] == [orphan.zones[0].name]
    edited = copy.deepcopy(r)
    edited["cells"][0]["study"] = dict(added_barrels=[["GND",2.,3.,.6,.3]])
    assert not D.audit(edited,path,path,stage)["complete"]
    for fail in ({},dict(stage,default_flow=dict(delivered="default flow"))):
        assert not D.audit(copy.deepcopy(r),path,path,fail)["complete"]
    path.write_text("{}")
    with pytest.raises(ValueError):
        D.audit(r,path,path,stage)


def test_connectivity_and_real_switching_engine(tmp_path,monkeypatch):
    from test_excite_dc_feed_loads import _buck
    from circuit_fixtures import board
    from haslam.board.model import Stackup
    from haslam.stage import switching as S

    b = board(_buck())
    b.stackup = Stackup(["F.Cu","B.Cu"],[.035]*2,[1.53],[4.2])
    for f in b.footprints:
        f.courtyard = [sh.box(-1.6,-1.9,1.6,1.9)]
        for i,p in enumerate(f.pads):
            p.lx = p.x = -1. if i<len(f.pads)//2 else 1.
            p.ly = p.y = (i%3-1)*1.25 if len(f.pads)==6 else 0.
            p.size = (.7,.7)
            p.layers = ["F.Cu"]
    c, = D.recognize(b)
    assert c["roles"]["controller"]==["U1"]
    assert c["roles"]["feedback"]==["R1","R2"]
    assert c["sensitive"]==["FB"]
    calls = []
    def watch(obj,name):
        fn = getattr(obj,name)
        def record(*args,**kwargs):
            calls.append(name)
            return fn(*args,**kwargs)
        monkeypatch.setattr(obj,name,record)
    for obj,name in [(S.powerpack,"arrange"),(S.orient,"orient"),(S.redistribute,"negotiate"),
                     (S.operating,"operating"),(S.boundary,"evolve")]:
        watch(obj,name)
    src = tmp_path/"in.kicad_pcb"
    src.write_text("fixture")
    monkeypatch.setattr(D,"load",lambda _:b)
    r = D.prepare(src,tmp_path,spec(trials=3))
    c, = r["cells"]
    assert c.get("offers"), c["failures"]
    assert set(calls)=={"arrange","orient","negotiate","operating","evolve"}
    assert all(o["engine"]=="M19m" and o["metrics"]["paths"] and
               o["metrics"]["sheet_W"]>0 for o in c["offers"])
    assert not b.tracks and not b.vias

    # A solder aperture and a plated hole share a single device pin.
    controller = next(f for f in b.footprints if f.ref=="U1")
    land = next(p for p in controller.pads if p.net=="GND")
    hole = copy.deepcopy(land)
    hole.drill, hole.size, hole.kind, hole.layers = .2,(.4,.4),"thru_hole",["F.Cu","B.Cu"]
    controller.pads.append(hole)
    compound, = D.prepare(src,tmp_path,spec(trials=3))["cells"]
    assert compound.get("offers"), compound["failures"]
    assert compound["offers"][0]["metrics"]["compound"]==["U1."+land.number]
    assert len(controller.pads)==7


def test_wide_copper_has_to_fit_before_pose_selection():
    from test_stage_integrate import _variant_board, _variant
    from haslam.stage.integrate import StagePose
    b = _variant_board(False)
    m = _variant("watts",.1,2,1)
    pose = (18.,12.,0.)
    assert StagePose(b,m,feeds={}).legal(pose)
    # Keep the wide stroke clear of U1's adjacent GND pad at every pose.
    m["tracks"] = [dict(net="sw",layer="F.Cu",width=2.,a=[1.5,0.],b=[17.5,0.])]
    sp = StagePose(b,m,feeds={})
    assert not sp.legal(pose)
    assert sp.exact(pose)
    assert sp.legal((15.,12.,0.))


def test_declared_bank_does_not_claim_other_rail_capacitors():
    original = cell()
    original["roles"]["input_caps"] = ["C1","C9"]
    chosen, = D.resolve([original],spec(dict(roles={"controller":"U1","input_caps":"C9"})))
    assert chosen["roles"]["input_caps"]==["C9"]
    assert original["roles"]["input_caps"]==["C1","C9"]
