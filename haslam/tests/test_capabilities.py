# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Independent expectations. Never build a test's expected set from the selector."""
from types import SimpleNamespace as NS
from copy import deepcopy

from haslam.physics.coverage import host_plan, finish, verified


def test_dc_only_and_missing_temperature():
    brief = {"parts":{"id":{"kind":"ic","ref":"U4"}}}
    plan = host_plan(NS(footprints=[]),brief, {},[],[],NS(loads=[1],self_loads=[]),2)
    assert plan["required"]==[["loss.copper",None],["temp.junction",None]]
    ev = finish(dict(observations=[dict(id="loss.copper",values=[1.,2.])],total={}),plan)
    assert not ev["total"]["complete"]
    assert ev["capabilities"]["missing"]==["temp.junction"]


def test_source_disappearing_cannot_change_declared_requirements():
    plan = host_plan(NS(footprints=[]),{}, {"cells":{"cell:boost:Q8":{}}},[],[],None,1)
    assert ["hotloop","cell:cell:boost:Q8"] in plan["required"]
    assert not verified(finish(dict(total={}),plan))


def test_lost_corner_and_fundamental_only_cannot_pass():
    plan = dict(required=[["loss.loop_ac","x"]],corners=2,diagnostic=False)
    row = dict(id="loss.loop_ac",values=[.1,.2],scope=dict(source="x",R_harmonics_mohm=[1,2,3]))
    ev = finish(dict(total={},observations=[row]),plan)
    assert verified(ev)
    for change in (dict(values=[.1]),dict(values=[1,float('nan')]),dict(open=True),
                   dict(scope=dict(source="x",R_harmonics_mohm=[1.])),
                   dict(scope=dict(source="y",R_harmonics_mohm=[1.,2.]))):
        other = deepcopy(ev)
        other["observations"][0].update(change)
        assert not verified(other)
    assert not verified({})


def test_switching_study_cannot_lose_circuit_by_omission():
    from haslam.stage.study import Study
    from haslam.optimization import CoverageError
    import pytest
    with pytest.raises(CoverageError,match="circuit model"):
        Study({},(1.,),(),("renamed",),()).assess(None,{})


def test_compare_rejects_one_lost_model_or_a_different_corner_set():
    import pytest
    from haslam.physics.coverage import comparable
    def result(n):
        return finish(dict(total=dict(complete=True),observations=[dict(id="loss.copper",values=[1.]*n)]),
                      dict(required=[["loss.copper",None]],corners=n,diagnostic=False))
    comparable([result(1),result(1)])
    with pytest.raises(ValueError,match="Different physics"):
        comparable([result(1),result(2)])
    with pytest.raises(ValueError,match="complete physics"):
        comparable([result(1),dict(result(1),observations=[])])
