# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

from types import SimpleNamespace as NS
import numpy as np
import pytest

from haslam.stage import commutation as C, population as P, pathways,integrate


def part(ref,*nets):
    return NS(ref=ref,pads=[NS(net=n) for n in nets])


def test_local_search_explores_vias_even_when_growth_loses(tmp_path,monkeypatch):
    from haslam.stage import local_search,shared
    monkeypatch.setattr(local_search,"local",lambda *a,**kw: {"move":"via"})
    monkeypatch.setattr(shared,"local",lambda *a,**kw: {"move":"copper"})
    params=dict(plane=False,seed=1,incremental=True,local_only=True,
                parent={"tag":"best"},shared_trials=1)
    previous=[dict(parent="best",local={"growth":True})]
    assert P.route(tmp_path,"first",**params)["move"]=="copper"
    assert P.route(tmp_path,"second",history=previous,**params)["move"]=="via"
    previous.append(dict(parent="best",local={"proposal":{"mode":"via_descent"}}))
    assert P.route(tmp_path,"third",history=previous,**params)["move"]=="copper"


def test_population_sees_final_escape_and_winding_evidence():
    def offer(name, blocked, rise):
        return dict(file=name, metrics=dict(trapped_ports=blocked, unlaunched_ports=0,
                                            winding_rise_C=rise, winding_density_A_mm2=10*rise))
    cell = dict(offers=[offer("a",1,2.),offer("b",0,9.),offer("c",0,4.)])
    assert [e["file"] for e in P.shortlist(cell)] == ["c","b","a"]
    assert P.shortlist(cell, "winding_rise_C")[0]["file"] == "a"
    cell["offers"].append(dict(file="unknown",metrics={}))
    assert len(P.shortlist(cell)) == 4
    assert P.shortlist(cell)[0]["file"] == "a"


def test_wide_menu_order_matches_pairwise_counts():
    rng=np.random.default_rng(98)
    axes=("sheet_W","loop_mm","winding_density_A_mm2")
    cell=dict(offers=[dict(file=str(i),metrics=dict(zip(axes,map(int,row)),
                         trapped_ports=i%3,unlaunched_ports=i%4,interface_turns=i%5))
                      for i,row in enumerate(rng.integers(0,15,(320,3)))])
    entries=[x for x in cell["offers"] if x["metrics"]["interface_turns"]]
    for focus in (None,*axes):
        def reference(x):
            m=x["metrics"]
            ranks={k:sum(y["metrics"][k]<m[k] for y in entries) for k in axes}
            access=() if focus else (m["trapped_ports"],m["unlaunched_ports"])
            return (*access,ranks.get(focus,max(ranks.values())),sum(ranks.values()),x["file"])
        assert P.shortlist(cell,focus)==sorted(entries,key=reference)


def test_work_drc_preserves_signed_candidate(tmp_path,monkeypatch):
    from pathlib import Path
    from haslam.route import drc
    d=tmp_path/"trial"
    d.mkdir()
    board=d/"out.kicad_pcb"
    board.write_text("original")
    rules=board.with_suffix(".kicad_dru")
    rules.write_text("specific rules")
    P.save(d/"member.json",dict(output=P.dispatch.digest(board),retained=False))
    def normalize(path,report,cache):
        probe=Path(path)
        assert probe.with_suffix(".kicad_dru").read_text()==rules.read_text()
        probe.write_text("normalized")
        return dict(violations=[],unconnected_items=[])
    monkeypatch.setattr(drc,"run",normalize)
    assert P.evaluate_member(tmp_path,"trial")["errors"]==0
    assert board.read_text()=="original"


def test_buck_difference_cycle_excludes_continuous_winding():
    board=NS(footprints=[part("A","V","S","G"),part("B","G","S"),part("C","V","G"),part("L","S","O")])
    cell=dict(topology="buck",roles=dict(controller=["A"],input_caps=["C"],switches=["A","B"]),
              nets=dict(vin="V",vout="O",gnd="G",sw="S"))
    assert C.cycles(board,cell)==[[("A","V"),("C","V"),("C","G"),("B","G"),("B","S"),("A","S")]]
    cell["roles"]["switches"]=["A"]
    assert C.cycles(board,cell)==[[("A","V"),("C","V"),("C","G"),("A","G")]]
    cell.update(topology="boost",roles=dict(controller=["B"],output_caps=["C"],switches=["A","B"]))
    cell["nets"]["vout"]="V"
    board.footprints[0]=part("A","V","S")
    assert C.cycles(board,cell)[0][-1]==("A","S")


def test_area_cannot_cancel_and_rotation_preserves_cost():
    cross=np.array([[0.,0.],[2.,2.],[2.,0.],[0.,2.]])
    assert C.cost(cross)>4+4*np.sqrt(2)
    assert C.cost(cross)==pytest.approx(C.cost(cross @ np.array([[0,1],[-1,0]])+7))


def test_shared_corridor_pressure_and_signal_tree():
    pts=np.array([[1.,1.],[10.,10.]])
    link=(0.,1.,4.,1.)
    demand=lambda n:pathways.pressure(pts,(-1,-1,1,1),[link]*n,.4)
    assert demand(2)[0]>2*demand(1)[0] and demand(2)[1]==0
    parts=[NS(ref=str(x),locked=True,pads=[NS(net="sig",x=x,y=0)]) for x in (3,1,9)]
    assert pathways.corridors(NS(footprints=parts),set())==pathways.corridors(NS(footprints=parts[::-1]),set())


def member(tag,**axes):
    return dict(tag=tag,axes=axes,errors=0,opens=0,retained=True,mechanical={"clear":True},
                selected={"c":"a"},focus=None,plane=False)


def test_no_false_specialist_credit_or_dominance():
    a=member("a",loss=1,pickup=2)
    b=member("b",loss=2,pickup=1)
    c=member("c",loss=.1)
    reject=member("d",loss=0,pickup=0)
    assert P.archive([a,b,c,member("e",loss=3,pickup=3),dict(reject,opens=1),
                      dict(reject,retained=False),dict(reject,mechanical={"clear":False})])==[a,b,c]
    assert P.mutation([a,b])[0]["tag"]=="a"
    assert P.mutation([a,b])[1]=="exposure"


def test_screen_and_default_pick_include_coupling():
    entries=[dict(file=str(i),metrics=dict(loop_mm=1,interface_turns=1,exposure=i)) for i in [3,1]]
    assert P.shortlist(dict(offers=entries))[0]["file"]=="1"
    fr=[dict(obj={"W.stage":1,"exposure":n,"loop_mm":1,"switch_mm2":1}) for n in [3,1]]
    i,report=integrate.pick(fr)
    assert i==1 and "exposure" in report["pick_axes"]


def test_reconnected_growth_respects_copper(monkeypatch):
    from haslam.stage import copper
    monkeypatch.setattr(copper,"net_clearance",lambda *a:.2)
    def track(n,y,width):
        return NS(net=n,start=(0,y),end=(1,y),width=width,layer="F.Cu")
    a,b=track("a",0,1),track("b",.5,.2)
    board=NS(tracks=[a,b],footprints=[],vias=[],stackup=NS(copper=["F.Cu","B.Cu"]))
    assert C.clear_tracks(board,.2)==1
    assert .398<=a.width<=.4


def test_representative_and_atomic_resume(tmp_path):
    import json
    rows=[member("hot",loss=3,pickup=1),member("cold",loss=1,pickup=3),
          member("middle",loss=2,pickup=2)]
    assert P.representative(rows)==rows[-1]
    assert P.representative([]) is None
    P.save(tmp_path/"population.json",rows)
    P.save(tmp_path/"population.json",rows[::-1])
    assert json.loads((tmp_path/"population.json").read_text())==rows[::-1]
    assert len(list(tmp_path.iterdir()))==1


def test_region_is_bounded_and_respects_existing_feed(monkeypatch):
    import shapely as sh
    from haslam.stage import opportunities
    monkeypatch.setattr(opportunities,"barrels",lambda c,stitch:[])
    obstacle=sh.box(3,0,5,6)
    board=NS(rules=None,outline=[sh.box(0,0,10,6)],stackup=NS(copper=["F.Cu","B.Cu"],gaps=[1.5]),
             tracks=[NS(layer="F.Cu",net="VIN",start=(0,2),end=(10,2),width=1)],
             zones=[NS(layers=["B.Cu"],outline=obstacle,net="OUT")])
    ctx=NS(board=board,returns=["GND"],drive={"VIN":{}})
    zones=C.return_regions(ctx)["zones"]
    assert len(zones)==2
    for z in zones:
        region=sh.Polygon(z["outline"],z["holes"])
        assert board.outline[0].covers(region) and region.disjoint(obstacle)
        assert z["net"]=="GND" and z["layer"]=="B.Cu"


def test_late_return_skips_host_reference(monkeypatch,tmp_path):
    import shapely as sh
    folder=tmp_path/"p0"
    (folder/"offers").mkdir(parents=True)
    (folder/"offers"/"a.module.json").write_text('{"nets":{"gnd":"GND"}}')
    path=folder/"out.kicad_pcb"
    path.write_text("example")
    region=sh.box(0,0,20,8)
    zone=NS(layers=["B.Cu"],net="GND",priority=0,outline=region)
    b=NS(zones=[zone],outline=[region],rules=None,stackup=NS(copper=["F.Cu","B.Cu"]))
    monkeypatch.setattr(P.dispatch,"load",lambda path:b)
    parent=dict(member("p0",loss=.01),output=P.dispatch.digest(path))
    assert P.late_return(tmp_path,parent) is None
    assert not (tmp_path/"p0g").exists()


def test_resume_rejects_replaced_board(tmp_path):
    d=tmp_path/"p0"
    d.mkdir()
    src=tmp_path/"in.kicad_pcb"
    src.write_text("fixed")
    out=d/"out.kicad_pcb"
    out.write_text("first")
    record=dict(member("p0",loss=1),output=P.dispatch.digest(out),input=P.dispatch.digest(src))
    P.save(d/"member.json",record)
    P.save(d/"fitness.json",record)
    assert P.evolve(tmp_path,1,211)==[record]
    out.write_text("other")
    with pytest.raises(ValueError,match="changed population"):
        P.evolve(tmp_path,1,211)
