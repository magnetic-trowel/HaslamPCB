# SPDX-License-Identifier: GPL-3.0-or-later
import pytest
from witness12 import inspect,overlap


def example(a,b):
    return [{"items":[{"description":x} for x in (a,b)]}]


def test_witness():
    row=inspect(example("PTH pad 3 [D[2]] of J1","Pad 1 [D[2]] of U2 on B.Cu"))
    assert sum(row["pad"].values())==2 and set(row["part"])=={"J1","U2"}
    moved=inspect(example("Pad 3 [D[2]] of J1 on F.Cu","Via [D[2]] on F.Cu - B.Cu"))
    assert row["net"]==moved["net"] and len(moved["pad"])==1
    assert overlap(row["pad"],moved["pad"],row["pad"])["repeated"]==1
    assert overlap(row["pad"],moved["pad"],{})["expected"] is None
    with pytest.raises(ValueError):
        inspect(example("Pad 1 [A] of U1 on F.Cu","Via [B] on F.Cu - B.Cu"))

def test_two_different_denominators():
    from witness12 import conditioned
    one=("U1","1","in")
    two=("U1","2","out")
    three=("C2","1","in")
    four=("C2","2","gnd")
    result=conditioned([one,two,two],[two],[one,two,three,four])
    assert result["expected"]==.5 and result["repeated"]==1
    assert result["part_conditioned"]==result["net_conditioned"]==1
    alternative=conditioned([one,three],[two],[one,two,three,four])
    assert alternative["part_conditioned"]==.5 and not alternative["net_conditioned"]
