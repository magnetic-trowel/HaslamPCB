# SPDX-License-Identifier: GPL-3.0-or-later
"""Checks for the R8 placement benchmark, independent of the layout toolchain."""
from collections import Counter
from types import SimpleNamespace as Obj

import pytest

import placement8 as replay
from placement8_crossover import assignments
from placement8_width import proposal


def test_balanced_positions_and_carryover_before_aliasing():
    jobs = {f"example{i}-{seed}-ordinary":dict(zip(replay.VARIANTS,"ABBDEF"))
            for i in range(12) for seed in (211,347,569)}
    schedule = assignments(jobs)
    assert all(len(v["keys"])==5 for v in schedule.values())
    for seed in (211,347,569):
        orders = [v["order"] for k,v in schedule.items() if replay.trial(k)[1]==str(seed)]
        positions = Counter((i,a) for o in orders for i,a in enumerate(o))
        transitions = Counter((a,b) for o in orders for a,b in zip(o,o[1:]))
        assert len(positions)==36 and set(positions.values())=={2}
        assert len(transitions)==30 and set(transitions.values())=={2}


def test_frontier_preserves_unresolved_axes_and_counts_aliases_once():
    row = dict(raw="bad",stock="other",auto="other",local="old",joint="new",
               refined="uncertain",human="reference")
    def sample(a,b):
        if "bad" in (a,b):
            return {"unavailable":"open"}
        if a==b:
            return {"probe_W":"same samples","drop_V":"same samples"}
        if (a,b)==("new","old"):
            return {"probe_W":"lower","drop_V":"same samples"}
        return {"probe_W":"lower","drop_V":"overlap"}
    front = replay.dc_frontier(row,sample)
    assert front["machine"]==["new","other","uncertain"]
    assert front["distinct_methods"]==["joint","refined"]
    assert front["dominators"]["old"]==["new"]
    assert not front["improves_human"] and not front["worse_than_human"]


def test_clean_rollback_is_not_a_clean_edit():
    jobs = {"j":dict(group="g",request={"R":[4,5,90]},raw="new",stock="old",
                     local="old",joint="new",refined="new")}
    pools = dict(old={"place":{}},new={"place":{"R":[4,5,90]}})
    out = replay.intent_audit({"rows":jobs},pools,{"g":{"R":[1,1,0]}},
                              {k:{"clean":True} for k in pools})["j"]
    assert replay.intent_summary([out["local"]])["clean_edits"]==0
    assert replay.intent_summary([out["local"]])["clean_rollbacks"]==1
    assert out["local"]["rms_mm"]==5 and out["local"]["wrong_angles"]==1
    assert replay.intent_summary([out["joint"]])["clean_edits"]==1


def fixture():
    board = Obj(stackup=Obj(copper=["F.Cu","B.Cu"]),zones=[Obj(net="return")],
                footprints=[Obj(ref=ref,pads=[Obj(number=str(i),net=net,size=(w,2))
                                for i,(net,w) in enumerate((("source",1),("load",.8)))])
                            for ref in ("A","B")])
    loads = {"source":{"A.0":.5,"B.0":-.5},"load":{"A.1":1,"B.1":-1},
             "return":{"a":1,"b":-1},"switch":{"c":1,"d":-1}}
    return board,loads,{"compact":["switch"],"preserve_nets":[]}


def test_equal_density_candidate_respects_roles_and_feed_widths():
    board,loads,roles = fixture()
    plan = proposal(board,loads,roles)
    assert plan["excluded"]=={"return":"poured","switch":"compact"}
    assert plan["feeds"]["load"]["target_mm"]==.8
    assert plan["feeds"]["source"]["target_mm"]==.4
    with pytest.raises(ValueError,match="protected"):
        proposal(board,loads,dict(roles,preserve_nets=["load"]))


def test_invalid_probes_cannot_generate_width_preferences():
    board,loads,roles = fixture()
    with pytest.raises(ValueError,match="unbalanced"):
        proposal(board,dict(loads,load={"A.1":1}),roles)
    with pytest.raises(ValueError,match="land"):
        proposal(board,dict(loads,load={"A.1":1,"B.0":-1}),roles)
