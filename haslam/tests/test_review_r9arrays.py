# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Measured geometry and contact currents drive placement, including weak rails."""
from copy import deepcopy
from math import pi

import pytest
import shapely as sh

from haslam.review import branch_width, distribute as D, pulse_array as A
from test_review_r9branch import scene, stage_trial


def test_power_invariance_and_barrel_intervals():
    for scale in (1.e-20,1.,1.e13):
        def case(x,y,a,w):
            return {"loss_W":2*scale,"vias":[
                (x,y,"F.Cu",a,scale*w*.1),(x,y,"In1.Cu",a,scale*w*.9)]}
        states = [(case(2,4,1,1),1.),(case(7,4,-1,1),1.),
                  (case(5,4,0,0),1.),(case(5,7,0,1.e-25),1.)]
        sites,budget = A._schedule("P",states)
        assert budget == 2
        assert {row[2] for row in sites}=={(2,4),(7,4)}
        # Opposing directions at a crossing cannot cancel dissipation.
        sites,budget = A._schedule("P",[(case(1,1,1,1),1.),(case(1,1,-1,1),2.)])
        assert budget == 1 and len(sites)==1
        assert sites[0][4]/scale == pytest.approx(3.)


def test_independent_drill_sets_and_obstacles(tmp_path):
    s,r,_ = scene(tmp_path)
    origin = r["results"]["V"]
    states = {"V":[(origin,1.)]}
    item = dict(nets=[],edit={})
    results = list(A.extend(s,item,["V"],states))
    assert len(results)==2
    one,more = results
    assert len(one[0].board.vias)==4
    assert len(more[0].board.vias)>4
    for view,trial in results:
        assert len({(v.x,v.y) for v in view.board.vias}) == len(view.board.vias)
        assert trial["transition_array"]["V"]==len(view.board.vias)-2
        assert trial["nets"]==["V"]
        solved = view.solve("V",origin["injection_A"],pitch=.5)
        assert solved["loss_W"]<origin["loss_W"]
    assert len(s.board.vias)==2 and item==dict(nets=[],edit={})
    assert not list(A.extend(s,item,["Z"],states))
    area = list(sh.box(-1,-1,14,2).exterior.coords)
    filled = {"nets":["Z"],"edit":{"geometry":{"pours":[dict(layer="F.Cu",ring=area,net="Z")]}}}
    assert not list(A.extend(s,filled,["V"],states))
    v,trial = A.reserve_first(s,r,["V"],dict(legs=[]),{})
    merged = deepcopy(item)
    A.merge(merged,trial)
    assert merged["array_order"]=="before pours"
    assert len(merged["edit"]["geometry"]["vias"]) == len(v.board.vias)-2


def test_width_prices_conduction_and_charging_without_narrowing():
    # Pick coefficients for an analytical stationary point at 1 mm.
    w = branch_width._economic_width
    watts = (4+pi/2)/.2
    assert w(.2,4,watts,1.,3.) == pytest.approx(1.,abs=1.e-6)
    assert w(.2,4,watts,1.,.6) == pytest.approx(.6,abs=1.e-6)
    assert w(.2,4,watts,100.,3.) == .2
    assert w(.2,4,watts*.5,1.,3.) < 1.
    assert w(.2,4,watts*.5,.5,3.) == pytest.approx(1.,abs=1.e-6)


def test_priced_branch_regenerates_on_live_copper(tmp_path):
    s,r,p = scene(tmp_path)
    node = r["checks"]["switching"]["V"]
    node["corners"]["run"]["charge_W"] = 1.e-6
    priced = next(t for t in branch_width.propose(s,r,p) if t["branch"].get("basis"))
    stage_trial(s,r,priced,tmp_path/"copy")
    original = deepcopy(priced)
    ids = priced["request"]["tracks"]
    ids[next(iter(ids))] += .001
    with pytest.raises(ValueError,match="verified switch branch"):
        stage_trial(s,r,priced,tmp_path/"invalid")
    p["preserve_nets"] = ["V"]
    assert not list(branch_width.propose(s,r,p))
    assert original["branch"]["pins"] == ["A.1","B.1"]


def test_proposal_cache_respects_order_precision_and_lifetime():
    a = sh.box(0,0,1,1)
    b = sh.box(0,1,2,2)
    assert D._unions.get() is None
    with D.reuse_unions():
        frozen = D._union([a,b])
        assert frozen is D._union([a,b])
        assert frozen is not D._union([b,a])
        assert frozen is not D._union([sh.set_precision(a,.1),b])
        assert not frozen.equals(D._union([a,sh.box(0,1,1,2)]))
        with D.reuse_unions():
            assert frozen is not D._union([a,b])
        assert frozen is D._union([a,b])
    assert D._unions.get() is None
