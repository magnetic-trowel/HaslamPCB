# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Controls for comparing a solver change that can itself change proposed edits."""
from collections import Counter
from pathlib import Path

import pytest

import driver8_rings as rings


def test_segment_reversal_is_not_a_new_route_or_a_new_width():
    t = dict(net="A",layer="F.Cu",width=.25,start=[1,2],end=[3,4])
    a = dict(geometry=dict(tracks=[t],pending=["refill"]))
    b = dict(geometry=dict(tracks=[dict(t,start=t["end"],end=t["start"])]))
    assert rings.canonical_edit(a)==rings.canonical_edit(b)
    b["geometry"]["tracks"][0]["width"]=.26
    assert rings.canonical_edit(a)!=rings.canonical_edit(b)
    assert a["geometry"]["tracks"][0]==t


def test_projected_equivalence_requires_both_tolerances_and_identical_vias(monkeypatch):
    def check(contacts,areas):
        monkeypatch.setattr(rings,"coverage",lambda _: [dict(changed_mm2=v) for v in areas])
        early={"trial":dict(copper="before",contacts="unchanged")}
        late={"trial":dict(copper="after",contacts=contacts)}
        rings.match_shapes("trial",(Path("a"),Path("b")),[early,late])
        return late["trial"]["copper"]
    assert check("unchanged",[0,0])=="before"
    assert check("unchanged",[0,1e-12])=="after"
    assert check("drill changed",[0,0])=="after"


def test_edit_order_and_estimates_are_distinct():
    def rows(*tags):
        return [dict(edit=tag,estimated_delta_W=i) for i,tag in enumerate(tags)]
    a,b = rows("a","b","b","d"), rows("b","b","c")
    assert rings.changes(a,b)==dict(before=4,after=3,same_order=False,same_index=1,
                                   reordered=1,retired=2,added=1)
    assert rings.changes([dict(edit="x",estimated_delta_W=-1)],rows("x"))["same_order"]
    first = dict(geometry=dict(vias=[dict(x=1)]),tracks={"R":.2,"Q":.1})
    second = dict(geometry=dict(vias=[dict(x=2)]),tracks={"R":.3,"S":.1})
    assert rings.compare_edits(first,second)==dict(widths={"R":[.2,.3],"Q":[.1,None],"S":[None,.1]},
                                                 geometry={"vias":dict(removed=1,added=1)})


def test_terminal_work_checks_injection_sign_and_barrel_loss():
    row = dict(injection_A={"source":1.,"sink":-1.},pad_V={"source":0.,"sink":-.25},
               loss_W=.25,sheet_loss_W={"F.Cu":.125},vias=[[0,0,"F.Cu",1.,.125]])
    data = dict(results={"V":row})
    assert rings.energy(data)["V"]["residual_W"]==0
    row["sheet_loss_W"]["F.Cu"]=.25
    assert rings.energy(data)["V"]["residual_W"]==.125


def record(x, *, reverse=False):
    return dict(samples={"loss_W/V":[x],"probe_W":[x],"drop_V/V":[x],"max_drop_V":[x]},
                signed={"coupling":[-1 if reverse else 1]},missing=[])


def sample():
    return dict(records={"input":record(2.),"a":record(1.),"b":record(3.)},
                frontier=["a"],dominated_by={"input":["a"],"b":["a","input"]},unresolved={})


def test_rebuild_dominance_honors_polarity_and_unobserved_axes():
    q = sample()
    assert rings.check_front(q)==["a"]
    q["records"]["a"]=record(1.,reverse=True)
    with pytest.raises(ValueError,match="dominance"):
        rings.check_front(q)
    q.update(frontier=["a","input"],dominated_by={"b":["input"]})
    assert rings.check_front(q)==q["frontier"]
    q["records"]["b"]["missing"].append("unknown")
    q.update(frontier=["a","b","input"],dominated_by={})
    assert rings.check_front(q)==q["frontier"]


def test_match_copper_first_and_exclude_a_different_action_at_same_position():
    old,new = sample(),sample()
    def layouts(a,b):
        return {"input":dict(copper="p"),"a":dict(copper=a),"b":dict(copper=b)}
    counts = Counter()
    comp = rings.measurements(old,new,[layouts("A","B"),layouts("B","C")],counts)
    assert comp["matched"]["a"]["prior"]=="b"
    assert counts["matched_trials"]==1 and counts["reversed"]==4
    assert "b" not in comp["matched"]
    assert not counts["matching_frontiers"]
    with pytest.raises(ValueError,match="changed native baseline"):
        rings.measurements(old,new,[layouts("A","B"),dict(layouts("A","B"),input=dict(copper="X"))],counts)


def test_an_estimate_is_not_a_post_refill_measurement():
    layouts={"a":{"id":"X"},"b":{"id":"Y"}}
    mapping={"X":{"estimated_delta_W":{"V":-1.}},"Y":{"estimated_delta_W":{"V":-1.}}}
    data = rings.predictions(layouts,mapping,sample())
    assert data["a"]["nets"]["V"]["observed"]=="lower"
    assert data["b"]["nets"]["V"]==dict(estimated_W=-1.,observed_W=1.,predicted="lower",observed="higher")


def test_electrical_summary_uses_only_matched_copper_for_cohort_drift():
    def source(loss):
        return {"V":dict(work_W=loss,residual_W=0.,via_links=1),
                "G":dict(work_W=1.,residual_W=0.,via_links=0)}
    matched={"input":dict(probe_W=[[4.,2.],[3.,3.]])}
    evidence=dict(initial_energy=[source(2.),source(2.5)],comparison=dict(matched=matched),
                  trials={"a":{"coverage":{"a":[dict(changed_mm2=.02)]}}})
    result=rings.electrical({"x":evidence})
    assert result["rail_change_pct"]["via"]["median"]==25.
    assert result["rail_change_pct"]["no_via"]["maximum"]==0.
    assert result["matched_probe_change_pct"]["input"]["minimum"]==50.
    assert result["matched_probe_change_pct"]["trial"] is None
    assert result["changed_surface_mm2"]["median"]==.02
