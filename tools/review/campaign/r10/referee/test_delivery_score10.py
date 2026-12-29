# SPDX-License-Identifier: GPL-3.0-or-later
import pytest
import delivery_score10 as s


def record(name,v,lo=0.,sign=1):
    x=s.score10.interval([v-lo,v+lo])
    return dict(board="b",seed=3,arm=name,artifact_sha256=name,chosen=True,
                job=name,case="f",strict=True,missing={},projection={},errors=0,opens=0,
                axes={"dc_W":{m:x for m in {*s.CONTACTS,"peec"}},"sense_V/y":{m:x for m in {*s.CONTACTS,"peec"}}},
                fv_pitches_mm=[.05,.03],field_support={"grids":[.1,.2]},polarity={"sense_V/y":sign})


def test_missing_is_not_a_loss_or_win():
    a=record("a",1.)
    b=record("b",2.)
    assert s.frontier([a,b])=={"a"}
    assert s.compare(a,None)["guarded"]=="missing-right"
    b["axes"]["dc_W"].pop("wall")
    res=s.compare(a,b)
    assert res["axes"]["dc_W"]["agreement"]=="unavailable"
    assert res["axes"]["dc_W"]["field"]=="lower"
    assert s.frontier([a,b])=={"a","b"}
    b["case"]="another"
    with pytest.raises(ValueError,match="unmatched"):
        s.compare(a,b)


def test_polarity_reversal_is_not_robust_dominance():
    a,b=record("a",1.),record("b",2.,sign=-1)
    result=s.compare(a,b)
    assert (result["strict"],result["guarded"])==("left-dominates","unresolved")
    assert result["axes"]["sense_V/y"]["polarity"]=="reversed"
    assert s.frontier([a,b])=={"a","b"}
    assert s.voltage_sign([3.,-1.])==0
    assert s.voltage_sign([-2.,-1.])==-1


def test_shared_start_and_holds_across_repeated_seeds():
    a,b=record("a",1.),record("b",1.1,.2)
    r=dict(manifest_sha256="m",candidates=[a,b,dict(b,seed=7)])
    q=s.study(r,["b-3","b-7"],[("a","b")])
    totals=q["comparisons"]["a-vs-b"]
    assert totals["summary"]["guarded"]=={"unresolved":1,"missing-left":1}
    assert totals["summary"]["axes"]["dc_W"]["agreement"]=={"overlap":1}
    assert q["coverage"]["a"]["strict"]==1
    assert totals["leave_one_out"]["b"]["median_dc_percent"] is None
    with pytest.raises(ValueError,match="starts"):
        s.study(r,["b-3"],[("a","b")])
