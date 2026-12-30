# SPDX-License-Identifier: GPL-3.0-or-later
from checkdrive12 import policy, direction, paired


def level(x,y=None):
    return {"low":x,"high":x if y is None else y}


def test_copper_saving_does_not_delete_the_inductance_leader():
    rows={"left":{"loss":level(1),"L":level(4)}, "right":{"loss":level(2),"L":level(2)}}
    assert policy(rows,{"loss"})[0]=={"left"}
    assert policy(rows,{"loss","L"})[0]==set(rows)
    rows["left"]["L"]=level(1,3)
    assert policy(rows,{"loss","L"})[0]==set(rows)
    del rows["left"]["L"]
    assert direction(rows["left"],rows["right"],"L")=="unavailable"
    assert policy(rows,{"loss","L"})[0]==set(rows)


def test_identical_or_missing_submissions_do_not_become_predictions():
    a=dict(board="a",seed=1,case="f",chosen=True,arm="r12",strict=True,artifact_sha="x")
    b=dict(a,arm="unaided")
    r=paired({1:[a,b],2:[a]},"nominal",{},"r12","unaided")
    assert not r["drive"]
    assert r["starts"]=={"no-pair":1,"same-artifact":1}
