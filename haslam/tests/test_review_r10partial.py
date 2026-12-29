# SPDX-License-Identifier: GPL-3.0-or-later
"""Distinguish physical conductors, terminal idealization and package-return assumptions."""
import copy
import math

import numpy as np
import pytest
from scipy.integrate import quad

from haslam.review import loops, trade, contrast, portfolio
from haslam.review.dc import Snapshot
from haslam.review.frontier import compare
from test_review_dc import pcb, track
from test_review_loops import branch, rect
from test_review_r9branch import scene


def bypass(tmp_path):
    def plug(ref,x):
        pads=''.join(f'(pad "{name}" smd rect (at 0 {y})(size 1 1)(layers "F.Cu")(net "{name}"))'
                     for name,y in zip("PGST",(0,3,8,11)))
        return (f'(footprint "X" (layer "F.Cu")(at {x} 0)'
                f'(property "Reference" "{ref}") {pads})')
    lines=''.join(track(0,11,y=y,net=n) for n,y in zip("PGST",(0,3,8,11)))
    board=Snapshot(pcb(tmp_path,plug("A",0)+plug("B",11)+lines))
    loads={"P":{"A.P":1.,"B.P":-1.}}
    checks=dict(loops={"in":dict(drive=[["P","A.P","B.P"],["G","B.G","A.G"]],
                                receiver=[["S","A.S","B.S"],["T","B.T","A.T"]])})
    return board,loads,checks


def test_unclosed_strips_match_analytic_neumann_and_reciprocity(tmp_path):
    board=Snapshot(pcb(tmp_path,branch("P",0)+branch("G",3)+branch("S",8)+branch("T",11)))
    p,q=rect("P","G"),rect("S","T")
    rows=loops.analyze(board,dict(a=dict(drive=p,receiver=q,di_dt_A_per_s=2.e6),
                       b=dict(drive=q,receiver=p),
                       c=dict(drive=p,receiver=[[n,y,x] for n,x,y in q[::-1]])),pitch=.125,refine=True)
    # Rectangular 10 x 0.5 mm strips. Equipotentials end exactly at the
    # inner pad edges. Integrate over the transverse difference coordinate
    # after integrating the longitudinal coordinate analytically.
    length,width=10.,.5
    def strip(offset,radius):
        def at(d):
            a=math.hypot(offset+d,radius)
            return (width-abs(d))*(length*math.asinh(length/a)-math.hypot(length,a)+a)
        return .2/width**2*quad(at,-width,width,points=[0.])[0]
    key="copper_partial_nH"
    for ref in (False,True):
        a,b,c=[r["refinement"] if ref else r for r in rows.values()]
        radius=a["regularization_mm"]
        exact=2*strip(8,radius)-strip(5,radius)-strip(11,radius)
        assert a[key]==pytest.approx(exact,rel=.003)
        assert a[key]==pytest.approx(b[key],rel=1e-11)
        assert a[key]==pytest.approx(-c[key],rel=1e-11)
        assert a["magnetic_V"]==pytest.approx(a["mutual_nH"]*.002)
        assert a[key]!=pytest.approx(a["mutual_nH"])


def test_conductor_mask_retains_vertical_transport_and_cache_isolation(tmp_path):
    board,_,_=scene(tmp_path)
    def read():
        return board.solve("V",{"A.1":1.,"B.1":-1.},pitch=.3,_closed=True)
    sample=read()
    mask=sample["conductor_support"]
    assert mask.dtype==bool and len(mask)==len(sample["moments"])
    vertical=sample["moments"][mask,5]
    assert np.count_nonzero(vertical)==2
    distance=abs(board.z["F.Cu"]-board.z["B.Cu"])
    assert sorted(vertical.real[vertical!=0])==pytest.approx([-distance,distance])
    mask[:]=False
    assert read()["conductor_support"].any()


def test_partial_ambiguity_cannot_decide_or_erase_other_evidence(tmp_path):
    board,loads,checks=bypass(tmp_path)
    report=trade.measure(board,loads,checks,.5)
    key="copper_partial_nH/in"
    normal=trade.record(report)
    assert len(normal["signed"][key])==2
    extra=copy.deepcopy(normal)
    portfolio.confirm(board,report,extra,loads,checks,.5,None)
    assert len(extra["samples"][key])==len(extra["signed"][key])==3
    changed=copy.deepcopy(report)
    first=changed["checks"]["loops"]["in"]
    fine=first["refinement"]
    fine["kernel_intervals"]={"copper_partial_nH":[-1.,1.]}
    loops.compare_meshes(first,fine)
    assert fine["copper_partial_unresolved"]
    uncertain=trade.record(changed)
    assert key not in uncertain["samples"] and key in uncertain["missing"]
    assert not uncertain["issues"] and "mutual_nH/in" in uncertain["signed"]
    ranked=trade.rank({"before":normal,"after":uncertain},"before")
    assert set(ranked["frontier"])=={"before","after"}
    view=contrast.contrasts(ranked)
    assert "magnetic_scope" in view
    assert view["measurements"]["copper_partial_pH/in"][1] is None
    direct=compare({"before":report,"after":changed},[["loops","in","copper_partial_nH"]])
    assert "after" in direct["unresolved"]
