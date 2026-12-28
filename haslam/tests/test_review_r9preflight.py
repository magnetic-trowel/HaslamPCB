# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the installed command grammar and prove the early path skips field solves."""
import json

import pytest

from haslam.review.__main__ import main
from haslam.review.dc import Snapshot
from test_review_r9joint import line
from test_review_r9switching import specimen, stimulus


def args(tmp_path, **change):
    board,loads = specimen(tmp_path)
    edit = {"geometry":{"tracks":[line("P",1.,.98),line("G",2.30,1.70)]}}
    checks = dict(stimulus(),**change)
    a = [str(board)]
    for k,v in (("loads",loads),("edit",edit),("checks",checks)):
        p = tmp_path/k
        p.write_text(json.dumps(v))
        a.extend(["--"+k,str(p)])
    return a


def test_screen_without_field(tmp_path, capsys, monkeypatch):
    def forbidden(*args,**kw):
        raise AssertionError("unexpected solve")
    monkeypatch.setattr(Snapshot,"solve",forbidden)
    a = args(tmp_path)
    original = (tmp_path/"edit").read_bytes()
    assert main(a+["--preflight"]) == 1
    view = json.loads(capsys.readouterr().out)
    issue = next(m for m in view["conflicts"] if m["kind"]=="combined width")
    assert issue["sum_mm"]==2.68 and issue["sum_limit_mm"]<2.68
    assert (tmp_path/"edit").read_bytes()==original
    assert main([a[0],"--before",a[0],"--preflight"])==0
    delta = json.loads(capsys.readouterr().out)
    assert delta["before_sha256"]==delta["board_sha256"] and not delta["changes"]
    a = args(tmp_path,parts={"missing":{"pads":{"1":"P"}}},preserve_nets=["P"])
    assert main(a+["--preflight"]) == 1
    view = json.loads(capsys.readouterr().out)
    assert view["blocked_by"] and "protected" in view["conflicts"][0]["kind"]


def test_screen_projection_is_separate(tmp_path, capsys):
    a = args(tmp_path)
    assert main(a+["--next","--pitch",".4"]) == 0
    view = json.loads(capsys.readouterr().out)
    assert view["original_request"]["conflict_count"] >= 1
    good = {"geometry":{"tracks":[line("P",1.,.7)]}}
    (tmp_path/"edit").write_text(json.dumps(good))
    assert main(a+["--preflight"])==0
    assert json.loads(capsys.readouterr().out)["conflict_count"]==0


def test_preflight_invalid_inputs(tmp_path, capsys):
    a = args(tmp_path)
    for invalid in (a+["--refine"],a+["--before",a[0]],a[:3],a+["--assist"]):
        with pytest.raises(SystemExit):
            main(invalid+["--preflight"])
    assert not capsys.readouterr().out
    for k,v in (("loads",{"P":{"Pa.1":1}}),("checks",{"preserve_net":["P"]}),
                ("checks",{"switching":{"incomplete":True}})):
        a = args(tmp_path)
        (tmp_path/k).write_text(json.dumps(v))
        with pytest.raises(SystemExit):
            main(a+["--preflight"])
