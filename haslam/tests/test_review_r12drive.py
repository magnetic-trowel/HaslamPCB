# SPDX-License-Identifier: GPL-3.0-or-later
"""Energy, numerical sensitivity and report coverage for a driven return path."""
from copy import deepcopy
import math

import numpy as np
import pytest
from scipy.integrate import quad

from haslam.review import contrast, loops, portfolio, trade
from haslam.review.dc import Snapshot
from test_review_dc import pcb
from test_review_loops import branch, rect
from test_review_r9branch import scene
from test_review_r10partial import bypass


def parallel(length, distance):
    # Reduce the double integral to one dimension using the number of
    # point pairs at each separation. All dimensions mm, answer nH.
    return .2 * quad(lambda z: (length-z)/math.hypot(z,distance),0.,length)[0]


def test_vertical_transport_conserves_energy_on_subdivision():
    length, spacing, radius = 1.6, 1.2, .15
    exact = 2*(parallel(length,radius)-parallel(length,spacing))
    for cuts in ((0.,length), (0.,.27,.9,1.1,length)):
        sections = [(x,0.,start,end-start,radius,i)
                    for x,i in ((0.,1.),(spacing,-1.))
                    for start,end in zip(cuts,cuts[1:])]
        assert loops._barrel_energy(sections)==pytest.approx(exact,rel=2.e-12)
        assert loops._barrel_energy(sections[::-1])==pytest.approx(exact,rel=2.e-12)
    with pytest.raises(ValueError):
        loops._barrel_energy([(0.,0.,0.,1.,0.,1.)])


def test_real_via_port_never_uses_a_point_self_term(tmp_path):
    board,_,_=scene(tmp_path)
    readings=[]
    for pitch in (.5,.25,.125):
        row=board.solve("V",{"A.1":1.,"B.1":-1.},pitch=pitch,_closed=True)
        active=row["moments"].real[row["conductor_support"]]
        seg=row["barrel_segments"]
        assert len(seg)==2
        x,y,z,length,radius,amp=seg[0]
        assert abs(amp)==pytest.approx(1.)
        assert seg[1][-1]==pytest.approx(-amp)
        spacing=math.hypot(x-seg[1][0],y-seg[1][1])
        exact=2*(parallel(length,radius)-parallel(length,spacing))
        out={"drive":{"legs":[{}]}}
        loops._drive_copper(out,[active],pitch)
        assert "drive_copper_nH" not in out and "barrel" in out["drive_copper_error"]
        out={"drive":{"legs":[{}]}}
        loops._drive_copper(out,[active],pitch,seg)
        assert out["drive_barrel_nH"]==pytest.approx(exact)
        assert out["drive_copper_nH"]>out["drive_barrel_nH"]
        readings.append(out["drive_barrel_nH"])
    assert readings==pytest.approx([readings[0]]*3)


def test_streams_of_uniform_width_converge_to_opposing_strip_integral(tmp_path):
    board=Snapshot(pcb(tmp_path,branch("P",0)+branch("G",3)))
    p=rect("P","G")
    def strip(offset):
        weight=lambda u: (.5-abs(u))*parallel(10.,abs(offset+u))/.5**2
        return quad(weight,-.5,.5,points=[0.])[0]
    exact=2*(strip(0.)-strip(3.))
    rows=loops.analyze(board,dict(a=dict(drive=p),b=dict(
        drive=[[n,y,x] for n,x,y in p[::-1]])),pitch=.125,refine=True)
    estimates=[]
    for field in ("","refinement"):
        a,b=(r[field] if field else r for r in rows.values())
        assert a["drive_copper_nH"]==pytest.approx(b["drive_copper_nH"],rel=1.e-10)
        estimates.append(a["drive_copper_nH"])
    assert abs(estimates[1]-exact)<abs(estimates[0]-exact)
    assert estimates[1]==pytest.approx(exact,rel=.1)


def test_failed_energy_is_never_a_low_score(monkeypatch):
    m=np.array([[0.,0.,0.,1.,0.,0.]])
    out={"drive":{"legs":[{}]}}
    monkeypatch.setattr(loops,"_magnetic",lambda *_:(.1,[1,1],{"kernel_error_nH":.2}))
    loops._drive_copper(out,[m],.1)
    assert "drive_copper_nH" not in out and out["drive_copper_error"]


def test_drive_energy_survives_handoff_but_stalled_or_missing_samples_do_not(tmp_path):
    board,loads,checks=bypass(tmp_path)
    report=trade.measure(board,loads,checks,.5)
    key="drive_copper_nH/in"
    normal=trade.record(report)
    extra=deepcopy(normal)
    portfolio.confirm(board,report,extra,loads,checks,.5,None)
    assert len(extra["samples"][key])==3
    changed=deepcopy(report)
    row=changed["checks"]["loops"]["in"]
    fine=row["refinement"]
    fine["same_node_counts"]=True
    assert key not in trade.record(changed)["samples"]
    fine.pop("same_node_counts")
    fine.pop("drive_copper_nH")
    fine["drive_copper_error"]="missing current"
    broken=trade.record(changed)
    assert key not in broken["samples"] and key in broken["missing"]
    result=trade.rank({"before":normal,"after":broken},"before")
    view=contrast.contrasts(result)
    assert set(result["frontier"])=={"before","after"}
    assert "drive_scope" in view and view["measurements"][key][1] is None


def test_projection_cannot_shrink_the_observed_interval_or_propagate_old_bias():
    def reading(pitch, estimate):
        return dict(pitch_mm=pitch,drive_copper_nH=estimate,
                    drive_copper_summation={"kernel_error_nH":.1})
    first,second,third=reading(.4,3.),reading(.2,5.),reading(.1,5.6)
    loops._drive_sensitivity(first,second)
    assert second["drive_copper_limit_nH"]==7.
    assert second["kernel_intervals"]["drive_copper_nH"]==pytest.approx([4.9,7.3])
    loops._drive_sensitivity(second,third)
    assert third["drive_copper_limit_nH"]==pytest.approx(6.2)
    assert third["kernel_intervals"]["drive_copper_nH"]==pytest.approx([5.5,6.5])
    stalled=dict(reading(.2,5.),same_node_counts=True)
    loops._drive_sensitivity(first,stalled)
    assert "drive_copper_limit_nH" not in stalled
    invalid=reading(.2,1.6)
    loops._drive_sensitivity(first,invalid)
    assert invalid["drive_copper_raw_nH"]==1.6
    assert "drive_copper_nH" not in invalid and "drive_copper_error" in invalid
