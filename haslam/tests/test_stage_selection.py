# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Contract of the routed search projections, independent of a board family."""
from copy import deepcopy
from itertools import permutations
import json
import math

import pytest
from haslam.stage import allocation, selection


def member(tag, energy, pickup, loop, **extras):
    axes = {"loss.copper":energy, "pickup.peak":pickup, "loop_nH":loop, **extras}
    return dict(tag=tag, axes=axes, retained=True, errors=0, opens=0)


def test_adding_a_bad_tail_cannot_expand_a_physical_scale():
    rows = [member("a",1,4,1), member("b",2,2,1), member("c",4,1,1)]
    extended = rows+[member("d",1e9,1,1,signal_mm=1)]
    for group in (rows, extended):
        for ordering in permutations(group):
            assert selection.representative(ordering)["tag"]=="b"
            decisions = selection.report(ordering)
            assert decisions["balanced"]=="b"
            assert decisions["groups"]["balanced"]["references"]["loss.copper"]==dict(best=1,scale=1)
    assert selection.report(extended)["incomplete"]==["signal_mm"]
    assert selection.representative([]) is None


def test_terminal_energy_takes_precedence_and_copper_remains_selectable():
    rows = [member("copper",1,2,1), member("battery",2,2,1)]
    for r,watts in zip(rows,(4.,1.)):
        r["axes"].update({"converter.battery_W":watts, "converter.inverse_hours":watts,
                          "converter.ripple_V":.01, "converter.droop_V":.03,
                          "converter.negative_margin_deg":-50., "converter.max_C":34.})
    receipt = selection.report(rows)
    assert receipt["balanced"]=="battery"
    assert receipt["groups"]["balanced"]["axes"]==["converter.battery_W","pickup.peak","converter.ripple_V"]
    assert receipt["groups"]["layout"]["selected"]=="copper"
    assert "converter.inverse_hours" in receipt["diagnostics"]
    directions=selection.directions({r["tag"]:r["axes"] for r in rows})
    assert directions["loss.copper+pickup.peak+loop_nH"]=="copper"
    assert directions["converter.battery_W"]=="battery"
    json.dumps(receipt, allow_nan=False)


def test_specialist_tie_break_requires_a_paired_held_out_advantage():
    rows=[member("incumbent",2,2,2),member("child",1,1,1)]
    a,b=[r["axes"] for r in rows]
    pair=dict(incumbent=a,child=b)
    r=dict(front=list(pair),representative="child",selection=selection.report(rows),
           samples={k:[v,v] for k,v in pair.items()},refined=pair,confirmed=pair.copy(),
           unstable=[],shifted={})
    assert selection.delivery_preference(r)["tag"]=="child"
    before=selection.delivery_preference(r)
    r["selection"]["groups"]=dict(reversed(list(r["selection"]["groups"].items())))
    assert selection.delivery_preference(r)==before
    r["unstable"]=["child"]
    assert selection.delivery_preference(r)["tag"]=="incumbent"
    r["unstable"]=[]
    r["shifted"]["child"]=dict(values=a)
    assert selection.delivery_preference(r)["reason"]=="unmatched shifted probe"
    r["shifted"]["incumbent"]=dict(values=b)
    assert selection.delivery_preference(r)["reason"]=="grid-dependent preference"
    r["front"]=["child"]
    assert selection.delivery_preference(r)["tag"]=="child"


def test_units_signed_margin_nulls_and_temperatures():
    rows={"a":{"quiet":0., "margin":-45., "temp.junction":0.},
          "b":{"quiet":.2, "margin":15., "temp.junction":10.}}
    refs=selection.references(rows,rows["a"])
    for k,ref in refs.items():
        assert ref.distance(rows["a"][k])==0
        assert 0<ref.distance(rows["b"][k])<1
    assert refs["temp.junction"].scale==273.15
    assert refs["quiet"].scale==.2
    assert selection.references({"z":{"zero":0.}},["zero"])["zero"].distance(0.)==0.
    scaled=selection.references({"a":{"quiet":0.},"b":{"quiet":200.}},["quiet"])
    assert scaled["quiet"].distance(200.)==pytest.approx(refs["quiet"].distance(.2))


def test_uncertain_competitor_cannot_be_excluded_by_a_point_estimate():
    a=member("a",1,2,3)
    b=member("b",1.1,2,3)
    assert selection.projected([a,b],list(a["axes"]))==[a]
    b["uncertainty"]={"loss.copper":.2}
    assert selection.projected([a,b],list(a["axes"]))==[a,b]
    for invalid in [-.2,float("nan"),float("inf")]:
        b["uncertainty"]={"loss.copper":invalid}
        with pytest.raises(ValueError):
            selection.parents([a,b])


def test_rotating_search_can_reach_a_compromise_outside_all_small_fronts():
    # The diagnostic proxy preserves b in the complete archive but should
    # neither crowd out the balanced winner nor disappear from exploration.
    rows=[member("a",1,1,1,signal_mm=100),member("b",2,2,2,signal_mm=1)]
    original=deepcopy(rows)
    history=rows.copy()
    pools=selection.parents(rows)
    assert pools["balanced"][1]==[rows[0]]
    assert pools["explore"][1]==[rows[1]]
    for i,(group,(_,active)) in enumerate(pools.items()):
        picked,focus=allocation.choose(rows,history,["vias","sheet_W"])
        assert picked["selection"]["projection"]==group
        assert picked["tag"] in {r["tag"] for r in active}
        assert math.isfinite(picked["acquisition"])
        assert picked["selection"]["turn"]==i
        history.append(dict(tag=f"failed{i}",parent=picked["tag"],focus=focus))
    assert rows==original


def test_parent_gain_uses_the_same_scale_for_all_children_and_resumes():
    front=[member("b",1,3,1),member("c",3,1,1)]
    child=dict(member("x",1,2,1),parent="b",focus="one")
    records=front+[child]
    picked,focus=allocation.choose(front,records,["one","two"])
    replay=json.loads(json.dumps(records))
    assert allocation.choose(front[::-1],replay,["two","one"])==(picked,focus)
    assert allocation.choose([],records,["one"]) is None
    assert allocation.choose(front,records,[]) is None
