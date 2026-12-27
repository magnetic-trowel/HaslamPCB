# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import json
from haslam.stage import population, local_search, shared
from test_stage_population import member


def test_unavailable_child_advances_projection_without_entering_front(tmp_path,monkeypatch):
    initial=dict(member("original",**{"loss.copper":.1,"heat.peak":3.}),output="a")
    monkeypatch.setattr(population,"route",lambda *a,**kw:None)
    monkeypatch.setattr("haslam.stage.field_search.Search.choose",lambda self,rs,p,e:p)
    monkeypatch.setattr("haslam.stage.field_search.Search.evaluate",lambda *a:{})
    assert population.evolve(tmp_path,4,7,initial=[initial],local_only=True)==[initial]
    report=json.loads((tmp_path/"progress.json").read_text())
    assert report["front"]==["original"]
    assert [r["selection"]["turn"] for r in report["missed"]]==[0,1,2,3]
    assert {r["focus"] for r in report["missed"]}==set(population.LOCAL_FOCUSES)
    monkeypatch.setattr(population,"route",lambda *a,**kw: (_ for _ in ()).throw(AssertionError("retried")))
    assert population.evolve(tmp_path,4,7,initial=[initial],local_only=True)==[initial]
    assert population.mutation([dict(initial,return_hotspot=True)],local_only=True)[1]=="return_access"


def test_failed_via_and_actual_copper_are_recorded_separately(tmp_path,monkeypatch):
    parent=dict(member("a",loss=1),selection={"nominee":"b","realized_parent":"a"})
    def copper(*args,**kwargs):
        (tmp_path/"b").mkdir()
        return dict(local={"proposal":{"mode":"fallback"}},focus="reference")
    calls=[]
    monkeypatch.setattr(local_search,"local",lambda *a,**kw:calls.append("via"))
    monkeypatch.setattr(shared,"local",copper)
    row=population.route(tmp_path,"b",plane=False,seed=1,parent=parent,focus="vias",
                         shared_trials=1,incremental=True,local_only=True)
    assert calls==["via"]
    assert row["operator"]=="copper" and row["requested_focus"]=="vias"
    assert row["selection"]==parent["selection"]
    assert json.loads((tmp_path/"b/member.json").read_text())==row
