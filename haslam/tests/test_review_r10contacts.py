# SPDX-License-Identifier: GPL-3.0-or-later
"""Contacts affect the electrical boundary, never the etched land."""
import json
from copy import deepcopy

import pytest

from haslam.review import contacts,checks,portfolio,trade,contrast
from haslam.review.dc import Snapshot
from haslam.review.__main__ import main
from test_review_r10heat import saved,TRACKS,LOADS

STUDY = dict(source="Centered band in part frame for a sensitivity test",
             pads={k:dict(scale=[.5,1.]) for k in LOADS["VIN"]})
CHECK = dict(contacts=dict(stripe=STUDY),
             sense=dict(offset=dict(net="VIN",positive="J1.1",negative="U1.1")))


def test_exact_strip_keeps_all_land_copper_and_does_not_mutate(tmp_path):
    board=Snapshot(saved(tmp_path,tracks=TRACKS.replace("width 0.2","width 1")))
    old=board.solve("VIN",LOADS["VIN"],pitch=.25)
    nominal=old["loss_W"]
    assert nominal==pytest.approx(.0172*.01/.035,rel=1e-8)
    assert "VIN" not in board.fills or not board.fills["VIN"]
    report=trade.measure(board,LOADS,CHECK,.5)
    case=report["checks"]["contacts"]["stripe"]
    # Both pads are 1 mm squares. A half-width strip at each end adds
    # 2 x 0.25 mm of copper between the electrodes at exactly 1 mm width.
    for q in case["nets"]["VIN"]:
        assert q["loss_W"]==pytest.approx(1.05*nominal,rel=1e-8)
        assert q["drop_V"]==pytest.approx(q["loss_W"],rel=1e-9)
        assert q["taps"]["offset"]==pytest.approx(q["drop_V"],rel=1e-9)
    assert board.solve("VIN",LOADS["VIN"],pitch=.25)==old
    assert "VIN" not in board.fills or not board.fills["VIN"]
    same,_,_=contacts.prepare(board,{"J1.1":dict(scale=1)})
    assert same.solve("VIN",LOADS["VIN"],pitch=.25)==old


def test_snapshot_and_all_pitches_are_signed_and_distinct(tmp_path,capsys):
    first=saved(tmp_path)
    second=saved(tmp_path,"other",TRACKS.replace("width 0.2","width 0.5"))
    spec=tmp_path/"menu.json"
    spec.write_text(json.dumps(dict(boards=dict(a=first.name,b=second.name),baseline="a",
                                    loads=LOADS,checks=CHECK,pitch_mm=.5)))
    result=portfolio.load(spec,refine=True)
    assert not result["unresolved"]
    assert result["recommended"]=="b"
    for r in result["records"].values():
        assert len(r["signed"]["contact_sense_V/stripe/offset"])==3
        assert min(r["samples"]["contact_loss_W/stripe/VIN"])>max(r["samples"]["loss_W/VIN"])
        assert r["samples"]["probe_W"]==pytest.approx([
            v+g for v,g in zip(r["samples"]["loss_W/VIN"],r["samples"]["loss_W/GND"])])
    out=contrast.contrasts(result)
    assert out["only_separated_minimum"]["contact_sense_uV/stripe/offset"]=="b"
    loads,case=tmp_path/"loads.json",tmp_path/"checks.json"
    loads.write_text(json.dumps(LOADS))
    case.write_text(json.dumps(CHECK))
    assert main([str(first),"--loads",str(loads),"--checks",str(case),
                 "--pitch",".5","--refine","--summary"])==0
    data=json.loads(capsys.readouterr().out)
    assert "stripe" in str(data) and "offset" in str(data)


def test_contacts_require_explicit_assumptions_and_supported_geometry(tmp_path):
    board=Snapshot(saved(tmp_path))
    source=deepcopy(CHECK)
    for bad in (True,-1.,0.,[1.,1.1],float("nan"),[.1],{"x":1}):
        wrong=deepcopy(CHECK)
        wrong["contacts"]["stripe"]["pads"]["J1.1"]["scale"]=bad
        with pytest.raises(ValueError):
            checks.roles(wrong)
    for bad in ({}, {"case":{"source":"unknown","pads":{}}}, {"case":{"pads":{"J1.1":{"scale":.3}}}}):
        with pytest.raises(ValueError):
            checks.roles({"contacts":bad})
    with pytest.raises(ValueError,match="outside"):
        contacts.prepare(board,{"J1.1":dict(scale=.75,offset_mm=[.5,0.])})
    with pytest.raises(ValueError,match="unknown"):
        contacts.prepare(board,{"U4.4":dict(scale=1)})
    item=contacts.analyze(board,CHECK,{},.5,True)["stripe"]
    assert "error" in item and "nets" not in item
    assert source==CHECK


def test_one_port_not_shared_electrode_and_no_synthetic_null_credit():
    class Fake:
        pads={"N":[(p,None,None) for p in ("F","S","L")]}
        connectivity=dict(terminal_groups={"N":[["F","S","L"]]})
    row = dict(pitch_mm=.5,pad_V=dict(F=1.,S=1.,L=0.),
               dc_one_ports=[dict(boundary_pads=["F"],unloaded_pads=["S"],via_landings_mm=[])])
    req = dict(sense=dict(remote=dict(net="N",positive="S",negative="F")))
    tap=checks.analyze(Fake(),req,.5,False,results={"N":row})["sense"]["remote"]
    assert tap["one_port"]["boundary_pads"]==["F"] and tap["sense_V"]==0.
    del row["dc_one_ports"]
    assert "one_port" not in checks.analyze(Fake(),req,.5,False,results={"N":row})["sense"]["remote"]
