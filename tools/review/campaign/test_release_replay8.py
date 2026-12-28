# SPDX-License-Identifier: GPL-3.0-or-later
"""A release can improve guidance on an old panel, never replace its evidence."""
from copy import deepcopy
import json
from types import SimpleNamespace
from unittest.mock import patch

import pytest

import release_replay8 as replay

parametrize = pytest.mark.parametrize


def capture():
    def row(name,value):
        return dict(board_sha256="sha-"+name,issues=[],missing=[],signed={},
                    samples={"probe_W":[.21,.2],"area_mm2/S":[value]})
    return dict(baseline="input",prefer="probe_W",frontier=["input","x"],
                recommended="x",records={"input":row("input",1.2),"x":row("x",3.4)})


def test_replay_counts_projection_corrections_but_keeps_front_explicit():
    old=capture()
    new=deepcopy(old)
    new["records"]["x"]["samples"]["area_mm2/S"]=[3.0]
    new["frontier"]=["x"]
    change=replay.comparisons(old,new,{"boards":["input","x"]})
    assert change["same_choice"] and not change["same_front"]
    assert change["changes"]=={"area_mm2":1}
    assert change["area_changes"][0]["delta"]==pytest.approx(-.4)


@parametrize("field",["dc","identity","missing","changed_ids","prefer","signed"])
def test_replay_refuses_to_transfer_changed_evidence(field):
    old=capture()
    new=deepcopy(old)
    x=new["records"]["x"]
    if field=="dc":
        x["samples"]["probe_W"][0]=.2
    if field=="identity":
        x["board_sha256"]="other"
    if field=="missing":
        x["missing"].append("V")
    if field=="changed_ids":
        del new["records"]["input"]
    if field=="prefer":
        new["prefer"]="max_drop_V"
    if field=="signed":
        x["signed"]={"tap":[-.01,.02]}
    with pytest.raises(ValueError):
        replay.comparisons(old,new,{"boards":["input","x"]})


@parametrize("status,blocked,valid",[(1,True,True),(1,False,False),(0,True,False),
                                               (0,False,True),(2,True,False)])
def test_process_status_tracks_unresolved_finding(tmp_path,status,blocked,valid):
    path=tmp_path/"out.json"
    raw=json.dumps({"unresolved":{"one":["no reliable measurement"]} if blocked else {}}).encode()
    with patch.object(replay.subprocess,"run",return_value=SimpleNamespace(returncode=status,stdout=raw,stderr=b"")):
        if valid:
            result,_=replay.run(path,"--portfolio","p.json")
            assert path.read_bytes()==raw and bool(result["unresolved"])==blocked
        else:
            with pytest.raises(ValueError):
                replay.run(path,"--portfolio","p.json")
            assert not path.exists()
