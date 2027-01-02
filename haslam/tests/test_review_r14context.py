# SPDX-License-Identifier: GPL-3.0-or-later
"""Refuse inconsistent layout context before paying for field simulation."""
import json

import pytest

from haslam.review import portfolio
from haslam.review.dc import Snapshot
from haslam.review.__main__ import main
from test_review_dc import pad,track,pcb
from test_review_r12_pair import LOADS


def inputs(tmp_path):
    def pins(x=0,locked=True):
        obj=pad("J1",x)
        if locked:
            obj=obj.replace('(layer "F.Cu")','(locked yes) (layer "F.Cu")',1)
        return obj+pad("J2",6)
    paths=dict(first=pins()+track(0,6),
               wider=pins()+track(0,6,w=1),
               unlocked=pins(locked=False)+track(0,6),
               moved=pins(1)+track(1,6),
               changed=pins().replace('"J2"','"J4"')+track(0,6))
    return dict(blank=pcb(tmp_path,pins(),"blank").name,loads=LOADS,
                boards={n:pcb(tmp_path,v,n).name for n,v in paths.items()})


def test_identity_before_solver(tmp_path,monkeypatch,capsys):
    def no_solve(*args,**kwargs):
        raise AssertionError("paid for a numerical solve")
    monkeypatch.setattr(Snapshot,"solve",no_solve)
    spec=inputs(tmp_path)
    manifest=tmp_path/"brief.json"
    manifest.write_text(json.dumps(spec))
    before={f.name:f.read_bytes() for f in tmp_path.iterdir()}
    assert main(["--portfolio",str(manifest),"--preflight"])==1
    d=json.loads(capsys.readouterr().out)
    assert d["status"]=="held" and d["native"]=="unchecked"
    assert set(d["same_context"])=={"first","wider"}
    assert d["holds"]["unlocked"]["locks"]=={"removed":["J1"]}
    assert d["holds"]["moved"]["locks"]=={"moved":["J1"]}
    assert d["holds"]["changed"]["design_changed"]
    assert len(d["board_sha256"])==5
    assert before=={f.name:f.read_bytes() for f in tmp_path.iterdir()}


def test_locked_reference_remains_protected(tmp_path):
    spec=inputs(tmp_path)
    del spec["boards"]["changed"]
    manifest=tmp_path/"a.json"
    a=portfolio.evaluate(spec,manifest=manifest,preflight=True)
    b=portfolio.evaluate(spec,manifest=manifest)
    assert set(a["holds"])==set(b["unresolved"])=={"moved","unlocked"}
    for k in a["holds"]:
        assert "protected geometry differs from blank" in b["unresolved"][k]
        assert a["holds"][k]["locks"]==b["records"][k]["placement_locks"]


def test_probe_and_source_checks(tmp_path,capsys):
    spec=inputs(tmp_path)
    spec["boards"]={k:spec["boards"][k] for k in ("first","wider")}
    manifest=tmp_path/"plan.json"
    manifest.write_text(json.dumps(spec))
    assert main(["--portfolio",str(manifest),"--preflight"])==0
    d=json.loads(capsys.readouterr().out)
    assert d["status"]=="context_only" and not d["holds"] and d["anchor"]=="blank"
    with pytest.raises(ValueError,match="contains copper"):
        portfolio.evaluate(dict(spec,blank=spec["boards"]["first"]),manifest=manifest,preflight=True)
    spec.pop("blank")
    with pytest.raises(ValueError,match="blank or baseline"):
        portfolio.evaluate(spec,manifest=manifest,preflight=True)
    spec["baseline"]="first"
    d=portfolio.evaluate(spec,manifest=manifest,preflight=True)
    assert d["anchor"]=="first" and not d["holds"]
    with pytest.raises(ValueError,match="receipt"):
        portfolio.evaluate(dict(spec,priorities=["sensing"],independent={}),manifest=manifest,preflight=True)
    with pytest.raises(ValueError,match="refill"):
        portfolio.evaluate(dict(spec,refill_records={"first":{}}),manifest=manifest,preflight=True)
    with pytest.raises(SystemExit):
        main(["--portfolio",str(manifest),"--preflight","--refine"])


def test_new_lock_and_movement_of_an_unlocked_part(tmp_path,capsys):
    spec=inputs(tmp_path)
    f=tmp_path/spec["boards"]["wider"]
    data=f.read_text().replace(pad("J2",6),pad("J2",5))
    f.write_text(data)
    spec["boards"].pop("changed")
    plain=portfolio.evaluate(spec,manifest=tmp_path/"plan.json",preflight=True)
    assert "wider" in plain["same_context"]
    f.write_text(data.replace(pad("J2",5),pad("J2",5).replace(
                        '(layer "F.Cu")','(locked yes) (layer "F.Cu")',1)))
    d=portfolio.evaluate(spec,manifest=tmp_path/"plan.json",preflight=True)
    assert d["holds"]["wider"]["locks"]=={"added":["J2"],"moved":["J2"]}


def test_charge_and_routed_comparison(tmp_path,capsys):
    from test_review_r12_pair import SOURCES
    from test_review_r14independent import request
    from haslam.review.summary import digest
    p=request(tmp_path)
    m=json.loads(p.read_bytes())
    charge=tmp_path/"test-charge.json"
    charge.write_text(json.dumps(SOURCES))
    assert main(["--portfolio",str(p),"--preflight","--charge",str(charge)])==0
    receipt=json.loads(capsys.readouterr().out)
    assert receipt["case_sha256"]==digest(dict(portfolio=m,sources=SOURCES))
    assert set(receipt["same_context"])==set(m["boards"])
    m["proposals"]={k:dict(role="original" if k==m["baseline"] else "model",
                           board_sha256=receipt["board_sha256"][k]) for k in m["boards"]}
    m["proposals"]["trial"]["board_sha256"]="f"*64
    with pytest.raises(ValueError,match="registration"):
        portfolio.evaluate(m,manifest=p,preflight=True)


def test_locked_movement_reaches_compact_report(tmp_path):
    from haslam.review.contrast import contrasts
    spec=inputs(tmp_path)
    del spec["boards"]["changed"]
    a=portfolio.evaluate(spec,manifest=tmp_path/"plan.json")
    compact=contrasts(a)
    assert compact["flags"]["moved"]["placement_locks"]=={"moved":["J1"]}
    assert compact["flags"]["unlocked"]["placement_locks"]=={"removed":["J1"]}
