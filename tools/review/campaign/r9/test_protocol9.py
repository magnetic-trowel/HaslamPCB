# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Local tests of blinding and matched controls. No live model calls."""
import json

import pytest

from advice8 import safe
from choice9 import checked_answer, ordinary
from experiment9 import PCB, checked, files, save, sha, translate
from protocol9 import fingerprint, require_same
from retry9 import evidence, message


def fixture(tmp_path):
    key = "fixture-9031"
    home = tmp_path/"starts"/key
    home.mkdir(parents=True)
    for suffix in (".kicad_pcb",".kicad_pro",".kicad_dru"):
        (home/PCB).with_suffix(suffix).write_text("unshared")
    save(home/"geometry.json",dict(tracks=[["T1","signal"]]))
    save(home/"drc.json",dict(coordinate_units="mm",violations=[]))
    save(home/"loads.json",dict(signal={}))
    data = dict(files=files(home/PCB),inputs={},native=dict(clear=True,warnings=0),data=str(tmp_path),
                trackids={"T1":"12345678"},geometry_sha256=sha(home/"geometry.json"),
                settings={"loads":sha(home/"loads.json")})
    save(tmp_path/"inputs.json",{key:data})
    folder = tmp_path/"ordinary"/key
    folder.mkdir(parents=True)
    error = dict(type="track_dangling",description="irrelevant editor caption",severity="warning",
                 items=[dict(description="private metadata",pos=dict(x=12.3,y=9.2))])
    save(folder/"drc.json",dict(coordinate_units="mm",violations=[error],unconnected_items=[]))
    save(folder/"outcome.json",dict(status="failed",selected="input",
                                  native=dict(errors=[],opens=1,warnings=1,clear=False)))
    return key,home,folder,data


def test_binding(tmp_path):
    key,home,folder,data = fixture(tmp_path)
    assert checked(tmp_path,key)[1]==data
    assert ordinary(tmp_path,key)[0]=={"input":home/PCB}
    (home/"loads.json").write_text("{}")
    with pytest.raises(ValueError, match="settings"):
        checked(tmp_path,key)


def test_prompt_and_native_warnings(tmp_path):
    key,home,folder,data = fixture(tmp_path)
    _,notes,board = evidence(tmp_path,key,1,data)
    assert board is None
    assert notes["new_warning_locations"]["track_dangling"]["example_mm"]==[[12.3,9.2]]
    prompt = message(tmp_path,key,2)
    assert "track_dangling" in prompt and "private metadata" not in prompt
    assert str(tmp_path) not in prompt and "unshared" not in prompt
    with pytest.raises(ValueError):
        safe(prompt+"thread_id")


def test_identity_and_choices():
    editor = dict(tracks={"T1":.5})
    assert translate(editor,{"T1":"id"})==dict(tracks={"id":.5})
    with pytest.raises(ValueError):
        translate(editor,{"T2":"id"})
    for name in ("input","trial-01","retry-2"):
        response = dict(text=json.dumps(dict(choice=name,why="trade",next="check")))
        assert checked_answer(response,[name])["choice"]==name
        with pytest.raises(ValueError):
            checked_answer(response,["other"])
    with pytest.raises(ValueError):
        checked_answer(dict(text='{"choice":"a","choice":"b","why":"x","next":"y"}'),["b"])
    require_same(fingerprint(dict(a=1,b=2)),fingerprint(dict(b=2,a=1)))
    with pytest.raises(ValueError):
        require_same(fingerprint(dict(a=1)),fingerprint(dict(a=2)))
