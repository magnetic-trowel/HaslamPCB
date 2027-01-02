# SPDX-License-Identifier: GPL-3.0-or-later
import pytest
from physical_alias14 import compare
from reach14 import attain,receipts,PRIMARY,SMALL,LARGE,SEEDS


def payments():
    for b in SMALL|LARGE:
        for s in SEEDS:
            for m in PRIMARY:
                for i,k in enumerate(("first","both"),1):
                    yield dict(case=f"{b}-{s}",method=m,policy=k,calls=str(i),
                               elapsed_s=str(10*i),tokens=str(7*i),first_strict=str(m=="R14"),
                               any_strict=str(m=="R14" or i==2 and m=="R13"))


def test_budget_only_counts_finished_successes():
    book=list(payments())
    done=list(receipts(book))
    events=list(attain(done,"s"))
    assert len(done)==3*3*8 and len(events)==3
    assert events[1]==dict(resource="s",budget=10,Astra=0,R13=0,R14=24)
    assert events[2]==dict(resource="s",budget=20,Astra=0,R13=24,R14=24)
    with pytest.raises(ValueError):
        list(receipts([*book,book[0]]))
    bad=next(v for v in book if v["method"]=="R14" and v["policy"]=="both")
    bad["any_strict"]="False"
    with pytest.raises(ValueError):
        list(receipts(book))


def test_pose_identity_is_separate_from_mask_and_file_identity():
    base=dict(board="d",seed=1,arm="left",rules="a",pose="left",
                sha256="bytes",canonical="aa",copper_mask="mask")
    poses=dict(left={"U3":(1,2,0,"F")},right={"U3":(1,2,180,"F")})
    other=dict(base,arm="right",sha256="changed")
    case=compare(poses,base,other)
    assert not case["moved"] and case["same_canonical"] and case["same_mask"] and not case["same_file"]
    case=compare(poses,base,dict(other,pose="right",canonical="new",copper_mask="other"))
    assert case["rotations"]==1 and case["moved"]==1 and not case["translations"] and not case["same_mask"]
    with pytest.raises(ValueError):
        compare(poses,base,dict(other,rules="different"))
