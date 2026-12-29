# SPDX-License-Identifier: GPL-3.0-or-later
"""Routed placement feedback must show both the drive and signed receiver."""
import json

import numpy as np
import pytest

from haslam.review.layout_feedback import feedback
from haslam.review.__main__ import main


def _route():
    return dict(connectivity={},results={
        "ground":dict(injection_A={"A.1":0.7,"B.1":-0.7},loss_W=0.49,drop_V=0.7,
                      pad_V={"A.1":0.7,"B.1":0.,"C.1":1.4},
                      vias=[[4.,5.,"B.Cu",-.6,.1]],sheet_loss_W={"F.Cu":.39},
                      refinement=dict(loss_W=.5,drop_V=.71,denser=True)),
        "power":dict(error="unsupported contacts")})


def test_initial_slope_at_fixed_current():
    d=feedback(_route())
    assert d["unresolved"]=={"dc/power":"unsupported contacts"}
    net=d["dc"]["ground"]
    assert net["loss_W"]==[.49,.5] and net["widest_voltage_span"]==["A.1","B.1"]
    assert net["costliest_barrel_segment"]["abs_A"]==.6
    g=1.e-7
    def power(dg):
        # Two 0.5 ohm branches and a ground contact at B.1.
        voltage=np.linalg.solve([[2.+dg,-2.],[-2.,4.]],[.7,0.])
        return voltage[0]*.7
    assert net["initial_saving_W_per_S"]==pytest.approx((power(0)-power(g))/g,rel=2.e-6)


def test_each_reference_term_retains_its_polarity_even_if_total_cancels():
    report=_route()
    report["checks"]=dict(loops=dict(near=dict(
        drive=dict(legs=[]),receiver=dict(legs=[dict(net=n,source=n+"A",sink=n+"B") for n in ("a","b")]),
        shared_by_net_ohm={"a":-.5,"b":.5},shared_ohm=0.,
        refinement=dict(shared_by_net_ohm={"a":.7,"b":-.7},shared_ohm=0.)),
        separate=dict(drive=dict(legs=[]),receiver=dict(legs=[]),shared_by_net_ohm={})))
    loops=feedback(report)["loops"]
    assert loops["near"]["shared_ohm"]==[0.,0.]
    assert loops["near"]["term_polarity_uncertain"]
    assert loops["near"]["shared_copper"]["a"]["ohm"]==[-.5,.7]
    assert loops["separate"]["no_common_net"]
    report["connectivity"]["refill_required"]=["plane"]
    assert "dc" not in feedback(report)


def test_guide_replan_is_available_offline(tmp_path,capsys):
    from test_review_r10heat import BOARD,TRACKS,LOADS
    path=tmp_path/"board.kicad_pcb"
    path.write_text(BOARD.format(tracks=TRACKS))
    loads=tmp_path/"loads.json"
    loads.write_text(json.dumps(LOADS))
    assert main([str(path),"--loads",str(loads),"--refine","--guide","rails","--actions"])==0
    info=json.loads(capsys.readouterr().out)["replan"]
    assert info["dc"]["VIN"]["widest_voltage_span"]==["J1.1","U1.1"]
    assert info["dc"]["GND"]["widest_voltage_span"]==["U1.2","J1.2"]
    assert len(info["dc"]["GND"]["loss_W"])==2
