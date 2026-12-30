# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy

import pytest

from front12 import STRESS,accounting,compile_study,sensitivity
from test_evidence12 import row


def item(name,scale,charge):
    entry=row(name,scale)
    for section in entry["measurements"].values():
        series=dict(low=charge,high=charge,median=charge)
        section["electric"]={q+"/probe":dict(coverage=series,panel=deepcopy(series))
                             for q in ("source_F","victim_F","world_F")}
        for key in STRESS:
            section["extra"][key]=dict(peec=series)
    return entry


def test_extra_objectives_preserve_opposed_directions_and_decisive_leaders():
    a,b=item("hybrid",1,2),item("native",2,1)
    x,stats=accounting([a,b],["hybrid","native"],"nominal")
    assert x["front"]==dict(primary=1,electric=2,stress=2)
    assert x["relations"]["electric"]["tradeoff"]==1
    assert stats["native","primary"]["picked_dominated"]
    assert x["winners"]["native"]["victim_F"]["chosen"]
    assert not x["winners"]["hybrid"]["victim_F"]["generated"]
    b["measurements"]["nominal"]["electric"]["victim_F/probe"]["panel"]["high"]=2
    x,_=accounting([a,b],["hybrid"],"nominal")
    assert "victim_F" not in x["winners"]["hybrid"]


def test_loss_of_coverage_is_not_pruning_or_false_victory():
    a,b=item("hybrid",1,2),item("native",2,1)
    b["measurements"]["nominal"]["electric_gaps"]=["missing"]
    result,flags=accounting([a,b],["hybrid"],"nominal")
    assert result["usable"]==1 and not flags and not result["winners"]["hybrid"]
    human=item("human",1,2)
    d=compile_study("direct",dict(records=[human]))
    assert len(d)==2 and all(r["usable"]==0 for r in d)
    bad=deepcopy(a)
    bad["measurements"]["nominal"]["extra"][STRESS[0]]={}
    with pytest.raises(ValueError,match="different observations"):
        sensitivity([a,bad],"nominal")
