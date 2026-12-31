# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise independent charge diagnostics on a portfolio withheld from ranking."""
import json

from haslam.review import pair
from test_review_r12_pair import example, LOADS, SOURCES


def request(tmp_path):
    old,new=example(tmp_path)
    path=tmp_path/"inputs.json"
    path.write_text(json.dumps(dict(boards=dict(original=str(old),trial=str(new)),
                                    baseline="original",loads=LOADS)))
    return path


def test_signed_issue_keeps_copy_and_separate_measurements(tmp_path,monkeypatch):
    p=request(tmp_path)
    plain=pair.alternatives(p,SOURCES)
    assert not plain["pending_review"] and not plain["charge"]["diagnostic_only"]
    standard=pair.evaluate
    def held(*args,**kwargs):
        report=standard(*args,**kwargs)
        report["unresolved"]={k:["coupling polarity reversed on rising"] for k in report["records"]}
        return report
    monkeypatch.setattr(pair,"evaluate",held)
    out=pair.alternatives(p,SOURCES)
    assert out["status"]=="held" and out["recommended"] is None
    assert out["retained"]==[] and out["pending_review"]==out["order"]
    assert out["holds"]["paired"] and "charge" not in out["holds"]
    assert out["charge"]["diagnostic_only"]
    assert out["charge"]["order"]==plain["charge"]["order"]
    assert out["charge"]["sources"]==plain["charge"]["sources"]
    assert not out["only_separated_minimum"] and not out["charge"]["only_separated_minimum"]


def test_invalid_copper_does_not_reenter_through_charge(tmp_path,monkeypatch):
    p=request(tmp_path)
    monkeypatch.setattr(pair.charge,"issues",lambda snap:["refill_required"])
    def bad(*args):
        raise AssertionError("attempted a solve on uncertified copper")
    monkeypatch.setattr(pair,"_common_electric",bad)
    result=pair.alternatives(p,SOURCES)
    assert set(result["holds"]["copper"])=={"original","trial"}
    assert result["charge"]["diagnostic_only"] and result["charge"]["order"]==[]
    assert result["status"]=="held" and len(result["pending_review"])==2
