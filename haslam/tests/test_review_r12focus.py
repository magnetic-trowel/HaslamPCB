# SPDX-License-Identifier: GPL-3.0-or-later
"""One proposal, with separate thermal sources, sign support and authorization."""
from copy import deepcopy
from types import SimpleNamespace

import pytest
import shapely as sh

from haslam.review import copper_hybrid, focus


def _trace(key, start, end, watts, **kw):
    row = dict(uuid=key, layer="F.Cu", start_mm=[start,0], end_mm=[end,0],
               width_mm=.2, trial=dict(width_mm=.4), exclusive_loss_W=watts,
               locked=False, signed_A_range=[.3,.5])
    row.update(kw)
    return row


def _report():
    runs = [_trace("a",0,1,.004),_trace("b",1,2,.007),_trace("c",2,3,.002),
            _trace("d",3,4,.1,locked=True),_trace("e",4,5,.2,signed_A_range=[-.5,.3])]
    p = dict(editable_nets=["V","SW","R"], preserve_nets=["R"], compact_nets=["SW"])
    g = dict(nets={n:dict(policy="review",tracks=deepcopy(runs)) for n in p["editable_nets"]})
    g["nets"]["V"].update(via_loss_W=.001,largest_via_section=[1.,1.,"F.Cu",-.4,.001])
    x = {n:dict(loss_W=.25,j_eff_A_mm2=15.,refinement=dict(j_eff_A_mm2=17.),
                vias=[[1.,1.,"F.Cu",-.4,.001]]) for n in p["editable_nets"]}
    h = dict(peak_board_C=40.,peak_rise_K=15.,layer="F.Cu",board_W=.9,part_W=.15,
             dc_W=.75,pulse_W=0.,xy_mm=[1.,1.],contact_rise_K={"D1":12.,"U2":14.},
             area_distributed_induced_W=0., assumptions=dict(input=dict(part_W={"D1":.1,"U2":.05})))
    loop = dict(mutual_nH=-.01,shared_ohm=.003,refinement=dict(mutual_nH=.01))
    return dict(guide=g,results=x,board_sha256="a"*64,assumptions=dict(copper_mm={"F.Cu":.035}),
                checks=dict(loops=dict(test=loop),heat=dict(board=h),
                            returns=dict(sensor=dict(reference="R",uncovered_mm=0.,
                                transitions=[dict(status="no_direct_contact")]))),
                assist=dict(schema="haslam.review.assist/1",policy=p,variants=[]))


def test_one_width_run_and_explicit_uncertainty():
    r = _report()
    before = deepcopy(r)
    x = focus.assess(r,priorities=["pickup","loss"])
    assert x["retain_input"] and x["focus"]["group"]=="pickup"
    assert x["evidence"]["loops"]["test"]["polarity_unresolved"]
    assert x["evidence"]["unavailable"]["returns/sensor"]["unverified"]
    rail = x["evidence"]["rails"]["V"]
    assert rail["j_eff_A_mm2"]==[15.,17.] and rail["via"]["downward_A"]==-.4
    assert x["local"]["edit"]=={"tracks":{"a":.4,"b":.4,"c":.4}}
    assert x["local"]["lead"]["max_section_avg_abs_A_mm2"]==pytest.approx(.5/(.2*.035))
    assert x["local"]["isolated_saving_W"]==pytest.approx(.0065)
    h = x["evidence"]["heat"]["board"]
    assert h["warmest_source_contact"]["ref"]=="U2"
    assert h["leading_sources"]["D1"]["part_W"]==.1
    assert focus.assess(r,priorities=["pickup","loss"])==x and r==before


def test_no_proposals_on_protected_branches_or_missing_models():
    r = _report()
    r["assist"]["policy"]["preserve_nets"].append("V")
    r["checks"]["heat"]["board"]={"error":"missing parts"}
    x = focus.assess(r,priorities=["thermal"])
    assert "local" not in x and x["unmatched"]==["thermal"]
    assert x["evidence"]["unavailable"]["heat/board"]=="missing parts"
    r["assist"]["policy"]["preserve_nets"].remove("V")
    r["assist"]["skipped"]={"all":"unresolved"}
    assert "local" not in focus.assess(r)
    with pytest.raises(ValueError):
        focus.assess({})


def test_unchanged_compact_leg_priced_on_a_subset_of_rails():
    powers = dict(legs=[dict(net="SW",ac_W=.2),dict(net="V",ac_W=.3)],
                  charge_W=.4, induced_W={"R":.01})
    obs = dict(operating="a",corners=dict(a=powers))
    report = dict(checks=dict(switching=dict(SW=obs)),results=dict(V=dict(loss_W=.5)))
    ac = {"1":1.,"2":-1.}
    pulses = {n:dict(loss_W=.1,injection_A=ac) for n in ("SW","V")}
    mean = dict(V={"1":2.,"2":-2.})
    # The caller asks to reshape V only, but supplies all pulse solutions.
    cases,switch = copper_hybrid._drives(None,report,mean,["V"],.5,pulses)
    assert list(cases)==["V"] and len(cases["V"])==2
    assert switch[1]==powers
    def solve(n,current,*,pitch,film):
        return dict(loss_W=.05 if current==ac else .25, drop_V=.01)
    view = SimpleNamespace(z={"F.Cu":.1},_shapes={"F.Cu":[("SW",sh.box(0,0,1,1),None)]},solve=solve)
    item = dict(nets=["V"])
    copper_hybrid._price(view,view,item,report,cases,switch,.5)
    assert item["estimated_pulse_W"]==pytest.approx(.2+.3/2+.01)
    assert item["estimated_layout_W"]==pytest.approx(.25+.36+.4)
    cases,switch = copper_hybrid._drives(None,report,mean,["V"],.5,{"SW":pulses["SW"]})
    with pytest.raises(ValueError,match="missing pulse projections"):
        copper_hybrid._price(view,view,dict(nets=["V"]),report,cases,switch,.5)
