# SPDX-License-Identifier: GPL-3.0-or-later
"""Guard against credit for a different board, victim, pitch or electrical case."""
from copy import deepcopy

import pytest

import facing8
import replay_panel8
from fixtures8 import save,sha


def test_compare_unpublished_and_unknown_victims(monkeypatch):
    def cold(net):
        return {"SW":dict(area_mm2=5.,opposing=[
            dict(to_net=net,area_mm2=2.,plate_pF=.2),
            dict(to_net=net,area_mm2=1.,plate_pF=None)])}

    a,b=(facing8.faces(cold(n)) for n in ("GND","FB"))
    assert facing8.measure(a,"SW","GND","mm2")==3
    assert facing8.measure(b,"SW","GND","pF")==0
    assert facing8.measure(a,"SW","GND","pF") is None
    with pytest.raises(ValueError):
        facing8.measure({},"SW","GND","mm2")
    with pytest.raises(ValueError):
        facing8.faces({"SW":dict(area_mm2=None,opposing=[])})
    monkeypatch.setattr(facing8,"scopes",lambda v: ({"extended":["loss"]},[]))
    decision=dict(records={"input":{"facing":a},"trial":{"facing":b}},
                  baseline="input",frontier=["trial"],unresolved={})
    ref={"input":dict(sample={"loss":[2.,2.]}),"trial":dict(sample={"loss":[1.,1.]})}
    opposing={"input":a,"trial":b}
    rows,fronts=facing8.compare("case",decision,decision,ref,opposing)
    m={r["opposite"]:r["editor_direction"] for r in rows if r["board"]=="trial" and r["unit"]=="mm2"}
    assert m=={"FB":"new","GND":"absent"}
    assert all(r["editor_direction"]=="unknown" for r in rows if r["board"]=="trial" and r["unit"]=="pF")
    assert fronts["fine"]["all"]==["input","trial"]
    assert fronts["sampled"]["now"]["visible"]==1
    assert fronts["sampled"]["now"]["retained"]==2
    with pytest.raises(ValueError,match="missing layout"):
        facing8.compare("case",decision,decision,ref,{"input":a})


def test_cannot_change_a_decision_outside_the_replay(tmp_path):
    name="trials/comparison.json"
    path=tmp_path/name
    path.parent.mkdir()
    save(path,{"recommended":"input"})
    save(tmp_path/"receipt.json",{"files":{name:sha(path)}})
    assert facing8.decision(tmp_path)["recommended"]=="input"
    save(path,{"recommended":"trial"})
    with pytest.raises(ValueError,match="changed comparison"):
        facing8.decision(tmp_path)


def test_exported_board_replay_keeps_mandatory_observations():
    old=dict(prefer="probe_W",baseline="parent",unresolved=[],frontier=["test"],recommended="test",
             records={k:dict(samples={"probe_W":[j,j]},board_sha256=k)
                      for k,j in (("parent",2.),("test",1.))})
    new=deepcopy(old)
    for k,r in new["records"].items():
        r["samples"]["pair"]=[3.]
        r["board_sha256"]=k+"-export"
    stamps={k:k+"-export" for k in old["records"]}
    result=replay_panel8.compare(old,new,stamps)
    assert result["changes"]==[] and result["identical"]==4 and result["added_axes"]==1
    with pytest.raises(ValueError,match="exported board"):
        replay_panel8.compare(old,old,stamps)
    new["records"]["test"]["samples"]["probe_W"]=[3.,3.]
    result=replay_panel8.compare(old,new,stamps)
    assert result["changes"]==[["test","probe_W","lower","higher"]]
    new["records"]["test"]["samples"]["probe_W"].pop()
    with pytest.raises(ValueError):
        replay_panel8.compare(old,new,stamps)
    del new["records"]["test"]["samples"]["probe_W"]
    with pytest.raises(ValueError,match="axis vanished"):
        replay_panel8.compare(old,new,stamps)
