# SPDX-License-Identifier: GPL-3.0-or-later
"""Common electrostatic comparison independent of load and waveform inference."""
from copy import deepcopy
import json

import numpy as np
import pytest
import shapely as sh

from haslam.review import charge,electric
from haslam.review.dc import Snapshot
from haslam.review.__main__ import main
from test_review_dc import pad,pcb,track


def rails(tmp_path,y,name):
    return pcb(tmp_path,pad("A",0)+pad("B",8)+track(0,8)+pad("C",0,y,net="S")+
               pad("D",8,y,net="S")+track(0,8,y=y,net="S"),name)


def test_reject_unknown_or_ambiguous_scenarios():
    for invalid in [None,{},dict(sources=[]),dict(sources=["V"]),dict(sources=[{"net":"V"}]*2)]:
        with pytest.raises(ValueError):
            charge.validate(invalid)
    for change in (dict(victims=["V"]),dict(victims="GND"),dict(reference=[""]),
                   dict(victims=["F"],reference=["F"]),dict(victims=["F","F"]),dict(reference=False),
                   dict(dv_dt_V_s=10**400),dict(dv_dt_V_s=float("nan")),
                   dict(dv_dt_V_s=0),dict(dv_dt_V_s=True),dict(hz=1)):
        with pytest.raises(ValueError):
            charge.validate({"sources":[dict(net="V",**change)]})


def test_compare_moved_signal_with_optional_slew(tmp_path,capsys):
    far=rails(tmp_path,6,"far")
    near=rails(tmp_path,1.5,"near")
    request=tmp_path/"source.json"
    request.write_text(json.dumps(dict(sources=[dict(net="V",victims=["S"],dv_dt_V_s=2e8)])))
    before=far.read_bytes(),near.read_bytes()
    assert main([str(near),"--before",str(far),"--charge",str(request),"--refine"])==0
    result=json.loads(capsys.readouterr().out)
    output=result["tests"]["V"]
    assert not result["holds"] and len(output["levels"])==3
    assert output["levels"][0]["pitch_mm"]==output["levels"][1]["pitch_mm"]*2
    rows=output["axes"]
    assert rows["victim_pF/S"]["direction"]=="higher"
    for version in ("before","after"):
        assert rows["clamped_A/S"][version]["median"]==pytest.approx(rows["victim_pF/S"][version]["median"]*2.e-4)
        for v in output["levels"]:
            a,b=v[version]["values"]["victim_pF/S"]
            assert a==pytest.approx(b,rel=1.e-10,abs=1.e-15)
    assert before==(far.read_bytes(),near.read_bytes())
    with pytest.raises(SystemExit):
        main([str(near),"--charge",str(request),"--netlist"])


def test_vacuum_capacitance_inside_far_field_remainder():
    # Two isolated equal-area panels, homogeneous vacuum, independent
    # closed form for the inverse of the reciprocal potential matrix.
    p=np.array([[0.,0.,0.,.35,1.],[0.,0.,2.,.35,-1.]])
    result=charge._column(p,2.,1.,["S"],[])
    from scipy.special import erfcx
    v=np.sqrt(.35)*3*np.pi/32
    aa=np.sqrt(np.pi)/(2*v)
    ab=aa*erfcx(2/(2*v))
    # For large z the common kernel keeps E[r²] in 1/sqrt(z²+r²).
    # Convexity gives the lower bound. Taylor's next term is bounded by
    # 3 E[r⁴]/(8 z⁵), with E[r⁴]=32 v⁴ for the planar difference.
    # The source and mutual coefficients increase with ab. The exterior
    # coefficient decreases. Test the actual bound, including its sign.
    z=2.
    lower=ab-12*v**4/z**5
    upper=ab
    scale=4*np.pi*electric.EPS_PF_MM
    calc=lambda b:scale*np.array([aa,b,aa-b])/(aa**2-b**2)
    lo,hi=calc(lower),calc(upper)
    assert lower <= 1/z-2*v**2/z**3 <= upper
    values=result["values"]
    got=np.array([values[k][0] for k in ("source_pF","victim_pF/S","world_pF")])
    assert np.all(np.minimum(lo,hi)<=got) and np.all(got<=np.maximum(lo,hi))
    np.testing.assert_allclose(got,calc(1/z-2*v**2/z**3),rtol=1.e-12)
    assert charge.compare(dict(high=1,low=0),dict(high=2,low=1))=="overlap"


def test_unphysical_sign_is_held_not_clipped(monkeypatch):
    p=np.array([[0.,0.,0.,1.,1.],[0.,0.,2.,1.,-1.]])
    monkeypatch.setattr(electric,"_maxwell",lambda *a,**k:
                        (np.ones(2),np.array([[1.,.1],[.1,1.]]),0.,3))
    output=charge._column(p,2.,1.,["S"],[])
    assert output["invalid_sign"]==["victim_pF/S","world_pF"]
    assert output["values"]=={"source_pF":[1.]}


def test_holds_on_split_mismatch_and_unidentified_net(tmp_path):
    spec={"sources":[{"net":"V","reference":["S"]}]}
    incomplete=Snapshot(pcb(tmp_path,pad("A",0)+pad("B",2)))
    assert "split_nets" in charge.run(incomplete,spec)["holds"]["after"]
    ok=Snapshot(rails(tmp_path,2,"both"))
    assert "identity" in charge.run(ok,spec,before=incomplete)["holds"]
    other=deepcopy(spec)
    other["sources"][0]["reference"]=["absent"]
    assert "source/V" in charge.run(ok,other)["holds"]


def test_both_geometries_and_registration_depend_on_union_only():
    p=[(1,0.,sh.box(0,0,1,1)),(0,1.,sh.box(0,0,4,2))]
    r=[(1,0.,sh.box(2,0,3,1)),(0,1.,sh.box(0,0,4,2))]
    x=charge._common([p,r],True)
    y=charge._common([r,p],True)
    for (pitch,centre,raw),(h,c,rev) in zip(x,y,strict=True):
        assert h==pitch and c==centre
        np.testing.assert_array_equal(raw[0],rev[1])
        np.testing.assert_array_equal(raw[1],rev[0])


def test_translation_cannot_earn_a_win_from_a_new_ground_tile(monkeypatch):
    def floor(dx):
        return [(1,0.,sh.box(dx,0,dx+.5,.5)),(-1,0.,sh.box(dx+1.8,.35,dx+2.2,.75)),
                (0,0.,sh.box(dx+.65,1.15,dx+.85,1.35))]
    monkeypatch.setattr(electric,"_faces",lambda dx,*args:(floor(dx),1.6,4.2))
    result=charge.evaluate([0.,95.5],{"net":"V","victims":["S"]},False)
    for side in ("before","after"):
        x,y=[z[side] for z in result["levels"]]
        assert y["driven_panels"]>x["driven_panels"]
        assert y["clamped_panels"]["S"]>x["clamped_panels"]["S"]
    assert all(x["direction"]=="overlap" for x in result["axes"].values())


def test_far_receiver_needs_its_own_grid_evidence():
    faces=[(1,0.,sh.box(0,0,1,1)),(-1,0.,sh.box(48,0,49,1))]
    c,d=charge._common([faces],False)
    assert np.count_nonzero(c[2][0][:,4]==-1)<np.count_nonzero(d[2][0][:,4]==-1)
    faces[1]=(-1,0.,sh.box(48.0001,.0001,48.0002,.0002))
    with pytest.raises(ValueError,match="every named electrode"):
        charge._common([faces],False)


def test_independent_snapshots_still_need_a_refill_check(tmp_path):
    from haslam.review.summary import digest
    spec={"sources":[{"net":"V"}]}
    base=pad("J1",0)+pad("J2",11)+'''
        (zone (net "V") (layer "F.Cu")
          (polygon (pts (xy 0 -2)(xy 11 -2)(xy 11 2)(xy 0 2)))
          (filled_polygon (layer "F.Cu") (pts (xy 0 -.5)(xy 11 -.5)(xy 11 .5)(xy 0 .5))))'''
    first=Snapshot(pcb(tmp_path,base,"old"))
    new=Snapshot(pcb(tmp_path,base+track(1,10,.2,.65,net="other"),"new"))
    assert "refill_required" in charge.run(new,spec,before=first)["holds"]["after"]
    checked=new.with_refill(dict(board_sha256=new.saved.board_sha256,
        fill_inputs_sha256=digest(new.saved.inputs),refilled=True,producer="test"))
    result=charge.run(checked,spec,before=first)
    assert "after" not in result["holds"]
    assert result["refill_evidence"]["after"]["producer"]=="test"


def test_bounded_symmetric_factor_keeps_residual_and_condition():
    gen=np.random.default_rng(112)
    a=gen.normal(size=(89,89))
    a=a@a.T+np.eye(len(a))
    rhs=gen.normal(size=(len(a),3))
    scratch=np.asfortranarray(a)
    x,error=electric._panel_voltages(scratch,rhs)
    np.testing.assert_array_equal(np.tril(a),np.tril(scratch))
    np.testing.assert_allclose(x,np.linalg.solve(a,rhs),atol=1e-12)
    assert error<1.e-10 and np.max(np.abs(a@x-rhs))<1.e-10
    for v in (-1.,0.,1.e-30,np.nan):
        with pytest.raises(ValueError):
            electric._panel_voltages(np.asfortranarray(np.diag([1.,v])),np.ones((2,1)))


def test_tile_positions_and_solution_match_dense_reference(monkeypatch):
    gen=np.random.default_rng(22)
    for n in (31,109,585):
        p=np.column_stack((gen.uniform(-10,10,(n,2)),gen.choice([0.,1.6],n),
                           gen.uniform(.001,.1,n),gen.choice([-1.,1.,0.],n)))
        other=[p[:,4]==-1]
        with monkeypatch.context() as temp:
            temp.setattr(electric,"STANDARD_PANELS",4)
            temp.setattr(electric,"_INTERACTION_TILE",43)
            tiled=electric._maxwell(p,1.6,4.,observe=other)
        direct=electric._maxwell(p,1.6,4.,observe=other)
        assert tiled[2]<1.e-10
        for a,b in zip(tiled[:2],direct[:2]):
            np.testing.assert_allclose(a,b,atol=1.e-10,rtol=1.e-9)


def test_only_refinement_retries_a_geometric_budget(monkeypatch):
    scales=[]
    def budget(sets,shift,*,scale):
        scales.append(scale)
        if scale==1:
            raise charge._PanelBudget("input over budget")
        return "resolved"
    monkeypatch.setattr(charge,"_grids",budget)
    with pytest.raises(charge._PanelBudget):
        charge._common([],False)
    assert scales==[1]
    assert charge._common([],True)=="resolved" and scales==[1,1,3]
    def unrelated(sets,shift,*,scale):
        assert scale==1
        raise ValueError("no distinct grid")
    monkeypatch.setattr(charge,"_grids",unrelated)
    with pytest.raises(ValueError,match="no distinct grid"):
        charge._common([],True)
