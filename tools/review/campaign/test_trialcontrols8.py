# SPDX-License-Identifier: GPL-3.0-or-later
"""Keep the optional R8 peer and switch comparisons paired with issued IDs."""
from copy import deepcopy
from pathlib import Path

import pytest

import driver8 as driver
from fixtures8 import read,save,sha
from peer8 import candidates
from switch_score8 import labels
from test_driver8 import setup_case, timing


def test_matched_submission_stays_in_panel_despite_native_failure(tmp_path,monkeypatch):
    key,info,parent=setup_case(tmp_path,monkeypatch)
    folder=Path("live")/key/"ordinary"
    folder.mkdir(parents=True)
    path=folder/driver.BOARD
    path.write_bytes(b"changed")
    save(folder/"outcome.json",dict(key=key,parent="start",arm="ordinary",board_sha256=sha(path),clear=False))
    peer=candidates({key:info})
    assert peer[key]==(path,{".kicad_pcb":sha(path)})
    path.write_bytes(b"swapped")
    with pytest.raises(ValueError,match="mismatch"):
        candidates({key:info})
    def invoke(exe,folder,label,*args):
        return timing(label),dict(board_sha256=sha(parent),trial=dict(id="a"))
    monkeypatch.setattr(driver,"invoke",invoke)
    with pytest.raises(ValueError,match="changed before"):
        driver.run_one(key,info,tmp_path/"bad",None,None,peer=peer)


def test_blocked_cards_never_submit_peer(tmp_path,monkeypatch):
    key,info,parent=setup_case(tmp_path,monkeypatch)
    def invoke(exe,folder,label,*args):
        return timing(label),dict(board_sha256=sha(parent))
    monkeypatch.setattr(driver,"invoke",invoke)
    folder=tmp_path/"out"
    driver.run_one(key,info,folder,None,None,peer={key:("unavailable",{})})
    receipt=read(folder/"receipt.json")
    assert receipt["candidate"] is None and receipt["status"]=="blocked"


def test_id_order_and_same_feed():
    kinds=["paired","unrelated","balanced","switch-held","switch-follow","switch-bridge"]
    opts=[]
    for k in kinds:
        additions=[] if k in {"balanced","switch-held"} else [dict(net="SW",corner=k)]
        request=dict(tracks=dict(feed=1.),geometry=dict(pours=[dict(net="V"),*additions]))
        opts.append(dict(id=k+"-id",kind=k,edit=request,derived_from="paired"))
    report=dict(assist=dict(policy=dict(compact_nets=["SW"]),variants=opts))
    card=dict(trial=dict(id=opts[0]["id"],without_compact_additions=opts[2],limited_compact_additions=opts[5]))
    for mode,indices in [(None,[0,2]),("middle",[0,2,5]),("all",[0,2,5,3,4])]:
        assert driver.expected_ids(report,card,mode)==[opts[k]["id"] for k in indices]
    ids=driver.expected_ids(report,card,"all")
    receipt=dict(rows={f"trial-{i:02d}":dict(id=k) for i,k in enumerate(ids,1)})
    receipt["rows"]["input"] = {}
    assert labels(report,card,receipt)["middle"]=="trial-03"
    wrong=deepcopy(report)
    wrong["assist"]["variants"][-1]["edit"]["tracks"]["feed"]=1.1
    with pytest.raises(ValueError,match="non-switch"):
        labels(wrong,card,receipt)
    card["trial"]["limited_compact_additions"]=opts[1]
    with pytest.raises(ValueError,match="intermediate"):
        driver.expected_ids(report,card,"middle")
