# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Checks for the switch-area release audit, without loading KiCad."""
from copy import deepcopy

import pytest

import driver8_switch as s


def variant(mode,area,power):
    pours = [dict(net="G",ring=[[1,0],[1,1],[0,0]])]
    if area:
        pours.append(dict(net="S",ring=[[area,0],[0,1],[1,1]]))
    return dict(kind=mode,id="id-"+mode,nets=["S","G"],derived_from="paired",
                edit=dict(tracks={"a":.5},geometry=dict(pours=pours)),
                estimated_compact_added_mm2={"S":area},estimated_drop_V={"G":.1,"S":power},
                estimated_delta_W={"S":power-1.,"G":-.125})


def test_switch_changes_only_its_pour_and_forecast():
    first,held = variant("paired",1.,.5),variant("switch-held",0.,1.)
    s.isolate(first,[held],{"S"})
    bad=deepcopy(held)
    bad["edit"]["tracks"]["a"]=.2
    with pytest.raises(ValueError,match="geometry"):
        s.isolate(first,[bad],{"S"})
    bad=deepcopy(held)
    bad["estimated_delta_W"]["G"]=-.2
    with pytest.raises(ValueError,match="forecast"):
        s.isolate(first,[bad],{"S"})
    bad=variant("switch-held",.1,1.)
    with pytest.raises(ValueError,match="held"):
        s.isolate(first,[bad],{"S"})


def test_middle_needs_bounded_area_and_complete_prediction():
    q=dict(results={"S":dict(loss_W=1.),"G":dict(loss_W=.25)})
    ok=variant("switch-follow",.424244,.875)
    missing=variant("switch-bridge",.3,.25)
    missing["estimated_delta_W"].pop("S")
    expected=dict(kind="switch-follow",id=ok["id"],estimated_total_uW=1e6,
                  estimated_compact_added_mm2={"S":.42424})
    assert s.middle(q,[ok,missing],{"S":1.})==expected
    assert s.middle(q,[ok],{"S":.42424}) is None
    cheap=variant("switch-bridge",.7,.5)
    assert s.middle(q,[ok,cheap],{"S":1.})["id"]==cheap["id"]
    assert s.middle(q,[variant("switch-bridge",0.,.1)],{"S":1.}) is None


def test_latency_deltas_are_paired_by_source_and_cpu_excludes_wall_wait():
    def task(name,seconds):
        return dict(task=name,wall_s=seconds,cpu_s=seconds/2,max_rss_KiB=100,output_B=10)
    def run(first,second,host=False):
        suffix=[task("next",1.)]+([task("host",10.)] if host else [])
        return dict(timing=[[task("request",n),*suffix] for n in (first,second)])
    data=s.paired([run(10.,12.),run(50.,10.,True),run(2.,3.)])
    assert data["request/wall_s"]["delta"]["median"]==1.
    assert data["editor_free/cpu_s"]["delta"]["median"]==.5
    assert data["all/max_rss_KiB"]["after"]["max"]==100
    assert data["host/wall_s"]["after"]["n"]==1
    assert data["visible_B"]["after"]["mean"]==pytest.approx(40./3)


def test_gain_requires_the_actual_held_control():
    def proposal(name,area,power,shown=False):
        return dict(kind=name,observed_mm2=[{"S":area}],expected_mm2={"S":area},
                    estimated_total_uW=power,shown=shown)
    full = proposal("paired",2.,100.)
    held = proposal("switch-held",0.,220.)
    limited = proposal("switch-follow",.5,130.,True)
    assert s.preview_trade([full,limited])=={}
    assert s.preview_trade([full,held,limited])==dict(area_fraction=.25,forecast_area_fraction=.25,
                                                     loss_gain_fraction=.75)
    held["estimated_total_uW"]=None
    assert s.preview_trade([full,held,limited])==dict(area_fraction=.25,forecast_area_fraction=.25)
