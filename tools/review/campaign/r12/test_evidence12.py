# SPDX-License-Identifier: GPL-3.0-or-later
"""Fail closed on mixed admission, changed probes and unearned credit."""
from copy import deepcopy

import pytest

from evidence12 import EXPERIMENTS, PRIMARY, compare_fields, evaluate, pool


def row(arm="native",value=1,*,thermal=True):
    interval={"peec":{"low":value, "high":value, "median":value}}
    keys=set(PRIMARY)
    if not thermal:
        keys.remove("thermal_rise_K")
    series=dict(axes={k:deepcopy(interval) for k in keys},
                electric={"source_F/rail":{"panel":interval["peec"]}},
                extra={},complete=thermal,missing=[] if thermal else ["thermal"],
                electric_gaps=[], probe_mm=[.30,.20])
    counters=dict(opens=0,errors=0)
    return dict(id="input",arm=arm,board="trial",seed=3,job="J",chosen=True,strict=True,
                artifact_sha="board-"+str(value),file_sha="base",case="C",submitted_clean=True,
                mechanical=True,changed_fill=False,issues=[],submitted=counters,refill=counters,
                fv_complete=True,fv_mm=[.1,.065],fv={k:interval for k in ("dc_W","max_drop_V")},
                fields={k:dict(window=[0,0,1,1], shape=[5,5]) for k in ("0.2","0.3")},
                measurements={s:series for s in ("nominal","all","nominated")})


def test_gap_can_only_support_directions():
    a,b=row("hybrid",thermal=False),row(value=2)
    state,values=compare_fields(a,b,"nominal")
    assert state=="electrical-only"
    signs={k:x for k,x,_ in values}
    assert signs["dc_W"]=="lower" and signs["thermal_rise_K"]=="unavailable"
    assert signs["source_F"]=="unavailable"
    a["measurements"]["nominal"]["missing"].append("load")
    assert compare_fields(a,b,"nominal")==("incomplete",[])
    a["strict"]=False
    assert compare_fields(a,b,"nominal")==("held",[])


def test_mismatched_grids_or_stimuli():
    a,b=row("hybrid",1),row(value=2)
    a["case"]="different"
    with pytest.raises(ValueError,match="different probes"):
        compare_fields(a,b,"nominal")
    a["case"]=b["case"]
    b["fields"]["0.2"]["window"][0]=-.01
    with pytest.raises(ValueError,match="mismatched"):
        compare_fields(a,b,"nominal")


def test_common_edits_require_identical_input_and_no_credit_for_a_hold():
    pins={"trial":dict(movable=5,seeds=[3,4])}
    parents={"trial":dict(seed=3,files={".kicad_pcb":"base"})}
    block=dict(records=[row(a) for a in EXPERIMENTS["editor"][:-1]],pareto={})
    status=evaluate("editor",[block],pins,parents)
    assert status["gates"]["hybrid"]["input_unchanged"]==1
    pair=status["paired"]["hybrid-parent"]["nominal"]
    assert pair["coverage"]=={"same-artifact":1} and not pair["probes"]
    assert status["summaries"]["overall"]["starts"]==1
    with pytest.raises(ValueError,match="repeated"):
        pool("editor",[block,block],pins,parents)
    block["records"][0]["artifact_sha"]="alternative"
    with pytest.raises(ValueError,match="mismatched input"):
        pool("editor",[block],pins,parents)


def test_preserve_an_empty_arm_and_count_each_drawing_only_once():
    papers=dict(records=[row("human",3),row("native",4)],pareto={})
    papers["records"][0].update(submitted_human=True,strict=False,changed_fill=True)
    res=evaluate("direct",[papers],{"trial":dict(movable=10,seeds=[3])})
    assert res["gates"]["hybrid"]["unsubmitted"]==1
    totals=res["summaries"]["overall"]["totals"]
    assert totals["human"]["strict"]==0 and totals["human"]["full"]==1
    assert res["paired"]["native-human"]["nominal"]["probes"]["dc_W"]=={"higher":1}
    assert res["paired"]["hybrid-native"]["nominal"]["coverage"]=={"no-pair":1}
    with pytest.raises(ValueError,match="incomplete"):
        evaluate("direct",[papers],{"trial":dict(movable=10,seeds=[3,4])})
