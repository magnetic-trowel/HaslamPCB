# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import numpy as np
import pytest
from shapely.geometry import box
from haslam.board.model import Board, Footprint, Pad, Stackup, Via
from haslam.optimization import CoverageError
from haslam.stage import host_thermal as ht


def coupon(x=0.,y=0.,width=1.):
    layers = ["F.Cu","B.Cu"]
    b = Board("",0,outline=[box(x,y,x+width,y+1.)],
              stackup=Stackup(layers,[.035,.035],[1.],[4.]))
    for ref,layer,cx in (("A","F.Cu",x+.5),("B","B.Cu",x+width-.5)):
        pad = Pad("1","net","smd","rect",(.8,.8),0.,0.,0.,cx,y+.5,layers=[layer])
        b.footprints.append(Footprint(ref,"","",ref,cx,y+.5,0.0,layer[0],False,pads=[pad]))
    return b


def spec():
    return dict(contacts={"a":{"A.1":1.},"b":{"B.1":1.}}, h_W_m2K=20.,k_cu_W_mK=390.,
                k_in_W_mK=.5,k_z_W_mK=.3,samples=[dict(heat_W=[.001,0.],max_rise_K=[0.,100.]),
                                                dict(heat_W=[0.,.001])])


def test_exact_two_node():
    # One square mm, two cooled faces, one through-board path.
    report = ht.evaluate(spec(),["a","b"],coupon(),{},1.)
    g,h = .3*1e-6/.001,20.*1e-6
    expected = np.linalg.inv([[g+h,-g],[-g,g+h]])
    np.testing.assert_allclose(report["R_K_W"],expected,rtol=1e-12)
    assert report["samples"][0]["within_limits"]==[False,True]
    assert "within_limits" not in report["samples"][1]
    assert ht.peak(report)==pytest.approx(.001*expected[0,0])


def test_offset_weighted_contacts_and_direct_solution():
    s = spec()
    s["contacts"]["b"] = {"A.1":.2,"B.1":.8}
    baseline = ht.evaluate(s,["a","b"],coupon(width=4.),{},.25)
    board = coupon(37.125,-17.625,width=4.)
    t,b = ht.assemble(s,["a","b"],board,{},.25)
    assert not b[t.idx[1],0].any()
    assert b[t.idx[0,:,:4],0].sum()==pytest.approx(1.)
    assert b[t.idx[1,:,-4:],1].sum()==pytest.approx(.8)
    np.testing.assert_allclose(b.T @ np.linalg.solve(t.A.toarray(),b),baseline["R_K_W"],rtol=1e-10)
    assert baseline["balance_W"]<1e-9


def test_barrel_and_refill():
    s,b = spec(),coupon(width=4.)
    no_fill = ht.evaluate(s,["a","b"],b,{},.25)
    fills = {"net":{"F.Cu":[box(0,0,4,1)]}}
    with_fill = ht.evaluate(s,["a","b"],b,fills,.25)
    assert with_fill["R_K_W"][0][0]<no_fill["R_K_W"][0][0]
    b.vias = [Via("v","net",3.5,.5,.5,.2,b.stackup.copper)]
    with pytest.raises(CoverageError,match="plating"):
        ht.evaluate(s,["a","b"],b,fills,.25)
    s["plating_mm"] = .02
    with_via = ht.evaluate(s,["a","b"],b,fills,.25)
    assert with_via["barrels"]==1
    assert with_via["R_K_W"][0][0]<with_fill["R_K_W"][0][0]


@ pytest.mark.parametrize("change",[
    {"contacts":{"a":{"bad":1},"b":{"A.1":1}}},
    {"contacts":{"a":{"A.1":.9},"b":{"B.1":1}}},
    {"h_W_m2K":0},{"k_cu_W_mK":float("nan")},{"samples":[]},
    {"samples":[dict(heat_W=[0.,-.1])]}, {"samples":[dict(heat_W=[.1])]},
])
def test_reject_invalid(change):
    with pytest.raises((CoverageError,ValueError)):
        ht.evaluate(dict(spec(),**change),["a","b"],coupon(),{},1.)


def test_default_stack_must_be_accepted():
    b = coupon()
    b.stackup.source = "default"
    with pytest.raises(CoverageError,match="stackup"):
        ht.evaluate(spec(),["a","b"],b,{},1.)
    assert ht.evaluate(dict(spec(),allow_default_stackup=True),["a","b"],b,{},1.)["stackup_source"]=="default"


def test_interface_preserves_unknown_limits_and_failure():
    from haslam.stage import interfaces
    model = spec()
    request = dict(schema=interfaces.SCHEMA,source="coupon",ports=["a","b"],thermal_dc=model)
    result = interfaces.evaluate(request,board=coupon(),fills={},pitch=1.)
    assert result["limits_ok"] is False
    assert result["thermal_dc"]["contacts"]==model["contacts"]
    model["samples"].pop(0)
    assert interfaces.evaluate(request,board=coupon(),fills={},pitch=1.)["limits_ok"] is None
