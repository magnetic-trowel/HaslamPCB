# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Escape diagnostics at placed (before routing) geometry."""
import shapely as sh

from circuit_fixtures import board, fp
from haslam.board.model import Rules,NetClass,Keepout,Track,Via
from haslam.stage.port_escape import inspect


def pad(ref,n,x,y,size=(.6,.6),layer="F.Cu"):
    f=fp(ref,"test","test",[("1",n,"","passive")])
    p=f.pads[0]
    p.x=f.x=x
    p.y=f.y=y
    p.size=size
    p.layers=[layer]
    return f


def fixture(*more):
    b=board([pad("U","a",2,3),pad("J","a",8,3),*more])
    b.outline=[sh.box(0,0,10,6)]
    b.rules=Rules(clearance=.2,track_min=.2,via_min=.5,via_drill_min=.3,
                  edge_clearance=.3,hole_clearance=.25,hole_to_hole=.25,
                  netclasses={"Default":NetClass("Default",.2,.2,.6,.3)})
    return b


def test_clearance_channel_and_external_blocker_after_rotation():
    b=fixture(pad("block","b",5,1.625,(1,2.25)),
              pad("aux","b",5,4.375,(1,2.25)))
    b.keepouts=[Keepout("k","no drill",["*.Cu"],b.outline[0],vias=True)]
    result=inspect(b,"uuid-U")
    assert not result["clear"]
    row,=result["trapped"]
    assert row["blockers"]==["aux","block"]
    assert row["via_mm"]==[.6,.3]
    b.footprints[-1].rot=90
    assert inspect(b,["U"])["ports"][0]["status"]=="planar"
    assert inspect(b,["U"],width=.9)["trapped"]


def test_via_transfer_requires_legal_landing_on_both_sides():
    b=fixture(pad("wall","b",5,3,(1,5)))
    row,=inspect(b,"U")["ports"]
    assert row["status"]=="via"
    # No landing to the right of the wall, so a via at the source alone
    # cannot rescue the pair.
    b.keepouts=[Keepout("k","right",["B.Cu"],sh.box(5,0,10,6),vias=True)]
    assert inspect(b,"U")["trapped"]
    p=b.footprints[1].pads[0]
    p.kind="thru_hole"
    p.drill=.3
    assert inspect(b,"U")["ports"][0]["status"]=="via"


def test_connected_pad_and_existing_same_net_via_do_not_need_escape():
    b=fixture(pad("wall","b",5,3,(1,5)))
    b.keepouts=[Keepout("k","no drill",["*.Cu"],b.outline[0],vias=True)]
    b.vias=[Via(str(x),"a",x,3,.6,.3,["F.Cu","B.Cu"]) for x in (3,7)]
    assert inspect(b,"U")["ports"][0]["status"]=="planar"
    b.vias=[]
    b.tracks=[Track("bridge","a","F.Cu",.2,(2,3),(8,3))]
    b.footprints.pop()
    b.keepouts.append(Keepout("k2","no new tracks",["F.Cu"],sh.box(4,0,6,6),tracks=True))
    assert inspect(b,"U")["clear"]


def test_internal_net_and_incomplete_geometry_are_distinct():
    b=fixture()
    assert inspect(b,["U","J"])==dict(ports=[],trapped=[],clear=True,unknown=[])
    assert inspect(b,["U","unknown"])["unknown"]
    assert inspect(b,["U"],via=(.25,.2))["unknown"]
    b.outline=[]
    assert not inspect(b,"U")["clear"]


def bottleneck(tmp_path,monkeypatch):
    import critical_fixtures as fixture
    from haslam.board import kicad_file
    def part(ref,n,x,y,h):
        return (ref,"test","test",x,y,0,[("1",n,0,0,1.,h,"smd",0.,"","passive")],(.5,h/2))
    monkeypatch.setattr(fixture,"ORIGIN",(0.,0.))
    monkeypatch.setattr(fixture,"SIZE",(10.,6.))
    monkeypatch.setattr(fixture,"PARTS",[
        part("U2","sig",2.,3.,.6),part("J7","sig",8.,3.,.6),
        part("R3","other",5.,1.625,2.25),part("R4","other",5.,4.375,2.25)])
    src=fixture.write_board(tmp_path)
    load=kicad_file.load
    def no_vias(path):
        b=load(path)
        b.keepouts.append(Keepout("v","no drill",["*.Cu"],b.outline[0],vias=True))
        return b
    monkeypatch.setattr(kicad_file,"load",no_vias)
    return src,tmp_path/"result.kicad_pcb",no_vias


def test_relief_requires_serialized_geometry_and_paired_drc(tmp_path,monkeypatch):
    from pathlib import Path
    from haslam.route import drc
    from haslam.stage.port_escape import relieve
    source,dest,load=bottleneck(tmp_path,monkeypatch)
    original=source.read_bytes()
    calls=[]
    def judge(path,out,cache):
        assert not cache
        x=Path(path)
        calls.append(inspect(load(x),"U2")["clear"])
        x.write_text("temporary DRC processing")
        return dict(violations=[],unconnected_items=[])
    monkeypatch.setattr(drc,"run",judge)
    result=relieve(source,dest,["U2"],immovable=["R4"])
    assert result["accepted"] and list(result["moved"])==["R3"]
    assert calls==[False,True] and source.read_bytes()==original
    assert inspect(load(dest),"U2")["clear"]
    assert dest.with_suffix(".kicad_pro").read_bytes()==source.with_suffix(".kicad_pro").read_bytes()


def test_relief_preserves_locks_deadline_and_error_identity(tmp_path,monkeypatch):
    from haslam.route import drc
    from haslam.stage.port_escape import relieve
    source,dest,load=bottleneck(tmp_path,monkeypatch)
    assert not relieve(source,dest,"U2",stop=lambda:True)["attempts"]
    locked=next(f.uuid for f in load(source).footprints if f.ref=="R4")
    assert not relieve(source,dest,"U2",immovable=["R3",locked])["attempts"]
    def judge(path,out,cache):
        item="other" if inspect(load(path),"U2")["clear"] else "existing"
        return dict(violations=[dict(type="clearance",severity="error",description="same",
                                    items=[dict(uuid=item)])],unconnected_items=[])
    monkeypatch.setattr(drc,"run",judge)
    result=relieve(source,dest,"U2")
    assert not result["accepted"] and not dest.exists()
    assert result["attempts"][0]["new_errors"]==["clearance"]


def test_relief_across_cells_keeps_shared_ports_and_all_locks(tmp_path,monkeypatch):
    from haslam.route import drc
    from haslam.stage.port_escape import relieve
    source,dest,load=bottleneck(tmp_path,monkeypatch)
    groups={"source":["U2"],"sink":["J7"]}
    monkeypatch.setattr(drc,"run",lambda *a,**kw:dict(violations=[],unconnected_items=[]))
    result=relieve(source,dest,"U2",groups=groups,immovable=["R4"])
    assert result["accepted"] and list(result["moved"])==["R3"]
    assert {p["ref"] for p in result["before"]["trapped"]}=={"U2","J7"}
    assert all(cell["clear"] for cell in result["after"]["cells"].values())
    groups["fixed"]=["R3","R4"]
    assert not relieve(source,dest,"U2",groups=groups)["attempts"]
