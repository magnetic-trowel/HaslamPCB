# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of denominators and physical inference, independent of trial results."""
import json
from hashlib import sha256

import pytest

from compare14 import contrasts, direction, envelope, validated
from options14 import ARMS, choose
from registered14 import submitted


def record(a,h="a",pitch=(.12,.15),volumes=None,strict=True,complete=True):
    def model(x):
        l,r=x
        return dict(count=2,low=l,high=r,median=(l+r)/2)
    methods={"peec":model(a)}
    if volumes is not None:
        methods.update(wall=model(volumes))
    return dict(arm="capacity",strict=strict,artifact_sha=h,
          measurements=dict(paired=dict(complete=complete,probe_mm=list(pitch),
                                       axes=dict(dc_W=methods))))


def contrast(x,y,human=False):
    r={str(i):v for i,v in enumerate(x)}
    name="as_saved" if human else "B"
    portfolios={"A":tuple(r),name:("y",)}
    (result,)=contrasts(dict(r,y=y),portfolios,[("A",name)],{},[("axes","dc_W")])
    return result


def test_envelope_uses_all_members_including_original_and_same_support():
    first=record((2.,3.),"x")
    second=record((0.,4.),"z")
    target=record((3.1,4.),"y")
    q=contrast([first,second],target)
    assert q["left_low"]==0. and q["left_high"]==3. and q["decision"]=="lower"
    assert contrast([first],record((3,4),"q"))["decision"]=="overlap"
    assert contrast([first,record((0,1),"q",pitch=(.2,.1))],target)["decision"]=="missing"
    assert contrast([first],record((3.,5.),"q",pitch=(.1,.1)))["decision"]=="missing"
    assert contrast([first],first)["decision"]=="same"
    with pytest.raises(ValueError,match="same copper"):
        contrast([first],record((2.,4.),"x"))


def test_incomplete_primary_and_human_as_saved_stay_separate():
    first=record((2.,3.),"x",complete=False)
    y=record((4.,6.),"y")
    q=contrast([first],y)
    assert q["decision"]=="lower" and not q["fully_measured"]
    y.update(strict=False,arm="human",mechanical=True,submitted_clean=True)
    assert contrast([first],y)["decision"]=="no pair"
    assert contrast([first],y,True)["decision"]=="lower"
    y.update(mechanical=False)
    assert contrast([first],y,True)["decision"]=="no pair"


def test_method_disagreement_and_nonfinite_measurements():
    def values(r):
        return envelope([r],"axes","dc_W")
    a=values(record((0.,1.),volumes=(5.,6.)))
    b=values(record((3.,4.),volumes=(2.,3.)))
    assert direction(a,b)=="mixed"
    assert direction(a,values(record((3.,4.))))=="missing"
    with pytest.raises(ValueError,match="invalid interval"):
        values(record((2.,float("nan"))))


def test_sealed_grades_must_survive_readback(tmp_path):
    f=tmp_path/"test.json"
    a={"records":[]}
    s=sha256(json.dumps(a,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    f.write_text(json.dumps(dict(a,sha256=s)))
    assert validated(f)==a
    f.write_text(json.dumps(dict(a,extra=True,sha256=s)))
    with pytest.raises(ValueError,match="changed"):
        validated(f)


def test_late_drc_timeout_never_nominates_an_orphan(tmp_path):
    t=tmp_path/"result.json"
    pcb=tmp_path/"board.kicad_pcb"
    pcb.write_bytes(b"saved but no grade")
    t.write_text(json.dumps(dict(source_intact=True,status="failed",
                                 failed_stage="drc",failure="TimeoutExpired")))
    assert not submitted(tmp_path)
    t.write_text(json.dumps(dict(source_intact=True,status="measured",
                                 sha256=sha256(pcb.read_bytes()).hexdigest())))
    assert submitted(tmp_path)
    pcb.write_bytes(b"different")
    with pytest.raises(ValueError,match="stale"):
        submitted(tmp_path)


def test_parent_order_not_result_order():
    rows=[dict(board="q",seed=1,arm=a,strict="True",opens="0",errors="0",
               mechanical="True",sha256=sha256(a.encode()).hexdigest()) for a in ARMS]
    rows[0].update(strict="False",opens="1")
    assert [p["arm"] for p in choose(rows[::-1],["q"],[1])]==["retry","capacity"]
    with pytest.raises(ValueError,match="duplicate"):
        choose(rows+rows,["q"],[1])
    rows[0].update(strict="True")
    with pytest.raises(ValueError,match="strict"):
        choose(rows,["q"],[1])
