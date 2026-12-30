# SPDX-License-Identifier: GPL-3.0-or-later
"""Check the paired experiment on tiny in-memory saved and refilled copper."""
from types import SimpleNamespace

import pytest

from experiment9 import read, save
import compare12
import pair12
import routed12
import support12


def polygon(x,y):
    return [[x,y],[x+4,y],[x+4,y+4],[x,y+4]]


def pictured():
    rows=[dict(uuid="a",net="R",layer="F.Cu",polygons_nm=[[polygon(0,0)]]),
          dict(uuid="b",net="R",layer="F.Cu",polygons_nm=[[polygon(2,0)]]),
          dict(uuid="c",net="R",layer="F.Cu",polygons_nm=[])]
    layers=[SimpleNamespace(zone=v["uuid"],layer=v["layer"],net=v["net"],
             status="saved_unverified" if v["polygons_nm"] else "absent",polygons=v["polygons_nm"]) for v in rows]
    s=SimpleNamespace(saved=SimpleNamespace(layers=layers,inputs={},board_sha256="a"*64),
                      with_refill=lambda record: record)
    return s,dict(zones=rows,opens=[])


def test_native_union_does_not_count_overlapping_copper_twice():
    snapshot,a=pictured()
    result=support12.summarize(snapshot,a,a)
    row,=result["same_net"]
    assert row["active"]==2 and row["zones"]==3
    assert row["union_mm2"]==24e-12 and row["overlap_mm2"]==8e-12
    assert result["stamp"]["empty_zone_layers"]==[dict(id="c",net="R",layer="F.Cu")]
    assert result["fast_warnings"]==[dict(net="R",layer="F.Cu",status="absent")]


def test_open_changed_or_unreadable_refill_is_not_a_zero():
    s,a=pictured()
    with pytest.raises(ValueError,match="pad disconnection"):
        support12.summarize(s,a,dict(a,opens=["x"]))
    _,b=pictured()
    b["zones"][1]["polygons_nm"]=[[polygon(1,0)]]
    with pytest.raises(ValueError,match="shapes differ"):
        support12.summarize(s,a,b)
    s.saved.layers[0].polygons=[]
    with pytest.raises(ValueError,match="unreadable"):
        support12.summarize(s,a,a)


def test_challenge_fairness(tmp_path,monkeypatch):
    save(tmp_path/"inputs.json",{"p":{}})
    monkeypatch.setattr(compare12,"checked",lambda r,k:(tmp_path,None))
    monkeypatch.setattr(compare12,"second",lambda r,k:{"status":"failed","opens":2})
    seen={}
    monkeypatch.setattr(compare12,"schedule",lambda r,a,m:seen.update({a:m["p"]}))
    save(tmp_path/"geometry.json",{"loads_A":{"S":1}})
    compare12.send_second(tmp_path,"plain")
    compare12.send_second(tmp_path,"critic",{"p":{"W":.2}})
    assert seen["critic"].startswith(seen["plain"].removesuffix(routed12.END))
    assert '"W":0.2' not in seen["plain"] and '"W":0.2' in seen["critic"]
    with pytest.raises(ValueError):
        compare12.send_second(tmp_path,"plain",{"p":{}})


def test_no_pair_is_dropped_for_unresolved_physics(tmp_path,monkeypatch):
    from measure12 import ARMS
    assert all(len(set(order))==2 for order in ARMS.values())
    assert ARMS["control"][0]==ARMS["guided"][0]==ARMS["hybrid"][0]=="origin"
    assert "origin" not in ARMS["deterministic"]
    record=dict(issues=["polarity"],samples={},signature="ab")
    monkeypatch.setattr(pair12,"checked",lambda r,k:(tmp_path,dict(board="X",seed=17)))
    monkeypatch.setattr(pair12,"receipt",lambda r,k,t:(record,{"status":"measured"}) if t!="origin"
                        else (None,{"status":"drc"}))
    monkeypatch.setattr(pair12,"material",lambda r,k,t,a,s:dict(tag=t,chosen=t==s))
    rows,s=pair12.results(tmp_path,"X","control",ARMS["control"])
    assert s["withheld"] and s["nominee"] is None
    assert [v["tag"] for v in rows if v["chosen"]]==["input"]
    assert s["attempts"]["origin"]["status"]=="drc"


def test_cost_charge_count_and_missing_data():
    import handoff12
    response=dict(wall_s=4.,usage=dict(input_tokens=20,output_tokens=2,cached_input_tokens=9))
    child=dict(session=response,timing={"apply":dict(cpu_s=.1,wall_s=.3)})
    item=dict(board="b",seed=4,arm="guided",attempts=dict(origin=child,critic=child))
    row=handoff12.costs(item,dict(cpu_s=.25,wall_s=.5))
    assert row["model"]["wall_s"]==8. and row["model"]["input_tokens"]==40
    assert row["model"]["reasoning_output_tokens"] is None
    assert row["proposals"]["cpu_s"]==pytest.approx(.45)
    with pytest.raises(ValueError):
        handoff12.costs(item,dict(cpu_s=-.25,wall_s=.5))


def test_independent_batches_and_duplicate_board_input(tmp_path,monkeypatch):
    import handoff12
    roots=[]
    for board in ("first","second","third"):
        home=tmp_path/board
        home.mkdir()
        save(home/"batch.json",dict(name=board))
        for tag in handoff12.ARMS_MODEL:
            (home/tag).mkdir()
            save(home/tag/"manifest.json",[tag+board])
        roots.append((home,handoff12.sha(home/"batch.json")))
    def fake(home):
        return [dict(board="first" if home.name=="third" else home.name)],[],[],{}
    monkeypatch.setattr(handoff12,"load",fake)
    handoff12.join(tmp_path/"result",roots[:2])
    assert read(tmp_path/"result"/"rows.json")==[dict(board="first"),dict(board="second")]
    with pytest.raises(ValueError,match="repeated board"):
        handoff12.join(tmp_path/"invalid",roots)
    with pytest.raises(ValueError,match="different registered batch"):
        handoff12.join(tmp_path/"invalid",[(roots[0][0],"0"*64)])
    assert not (tmp_path/"invalid").exists()


def test_oversized_geometry_transport_and_digest(tmp_path):
    from types import SimpleNamespace
    from cadfile12 import apply
    from experiment9 import sha
    p=tmp_path/"request.json"
    data=dict(geometry=dict(tracks=[dict(net="P",layer="F.Cu",width=.5,start=[i,2.],
               end=[i+1,2.]) for i in range(2400)]))
    save(p,data)
    assert p.stat().st_size>131072
    digest=sha(p)
    calls=[]
    def unique(pairs):
        if len(pairs)!=len(dict(pairs)):
            raise ValueError("duplicate")
        return dict(pairs)
    editor=SimpleNamespace(unique=unique,edit=lambda *args:calls.append(args))
    apply("a","b",p,digest,editor)
    assert calls==[("a","b",data)]
    p.write_text('{"geometry":{},"geometry":{}}')
    with pytest.raises(ValueError,match="changed"):
        apply("a","b",p,digest,editor)
    with pytest.raises(ValueError,match="duplicate"):
        apply("a","b",p,sha(p),editor)
    assert len(calls)==1
