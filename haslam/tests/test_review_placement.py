# SPDX-License-Identifier: GPL-3.0-or-later
import json
import pytest
from haslam.review.__main__ import main
from haslam.review.placement import plan
from haslam.review.actions import route_trials
from haslam.review.dc import Snapshot
from test_review_dc import pcb, pad, track


def test_search(tmp_path,capsys):
    edges='(gr_rect (start -4 -4)(end 15 6)(stroke(width .05)(type default))(fill no)(layer "Edge.Cuts"))'
    path=pcb(tmp_path,edges+pad("A",0)+pad("B",11)+pad("X",5,1,net="OTHER")+track(0,11))
    data=path.read_bytes()
    s=Snapshot(path)
    spec=dict(move=["A","B"], drive=[["V","A.1","B.1"]],angles=[0,90],rounds=3)
    r=plan(s,spec)
    assert r==plan(s,spec)
    assert r["legal"]>0 and r["alternatives"]
    assert min(a["estimates"]["direct_mm"] for a in r["alternatives"])<10
    for a in r["frontier"]:
        for x,y,_ in a["place"].values():
            assert -3.5<=x<=14.5 and -3.5<=y<=5.5
            assert abs(x-5)>=1 or abs(y-1)>=1
    with pytest.raises(ValueError):
        plan(s,spec,{"V"})
    with pytest.raises(ValueError):
        plan(s,dict(spec,move=["A","A"]))
    inp=tmp_path/"plan.json"
    inp.write_text(json.dumps(spec))
    assert not main([str(path),"--plan",str(inp),"--actions","--limit","1"])
    assert len(json.loads(capsys.readouterr().out)["placement"]["alternatives"])==1
    assert path.read_bytes()==data
    calls=[]
    def route(key,poses):
        calls.append(key)
        return {}, int(bool(poses)), 0
    run=route_trials(r,route,[["results","V","loss_W"]])
    assert len(calls)==1+len(r["alternatives"]) and not run["frontier"]
    assert all(k=="baseline" or v["errors"] for k,v in run["rows"].items())


def test_missing_envelope(tmp_path):
    s=Snapshot(pcb(tmp_path,pad("A",0)+pad("B",11)))
    with pytest.raises(ValueError,match="outline"):
        plan(s,dict(move=["A"],drive=[["V","A.1","B.1"]]))


def test_tradeoffs_and_native_checks():
    from haslam.review.placement import _front

    rows = {"p": (1, 5), "q": (2, 3), "r": (1, 5), "s": (2, 5)}
    assert set(dict(_front(rows))) == {"p", "q", "r"}
    with pytest.raises(ValueError, match="native"):
        route_trials({"alternatives": []}, lambda *_: ({}, False, 0), [])


def test_rotated_group(tmp_path):
    edges = '(gr_rect (start -8 -8)(end 20 8)(stroke(width .05)(type default))(fill no)(layer "Edge.Cuts"))'
    s = Snapshot(pcb(tmp_path, edges + pad("A", 0) + pad("B", 11)))
    spec = dict(move=["A", "B"], drive=[["V", "A.1", "B.1"]], angles=[22.5], rounds=2)
    proposals = plan(s, spec)["frontier"]
    assert proposals
    assert any(pose[2] == 22.5 for p in proposals for pose in p["place"].values())
