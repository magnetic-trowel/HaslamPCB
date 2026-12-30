# SPDX-License-Identifier: GPL-3.0-or-later
"""Finite thermal contact updates versus rebuilt systems, and guarded proposals."""
from types import SimpleNamespace

import numpy as np
import pytest

from haslam.review import assist, focus_probe, trade
from haslam.review.dc import Snapshot


cases = pytest.mark.parametrize


@cases("layers",[2,4])
def test_finite_contact_update_and_energy(layers):
    # Two sites per layer, lateral conduction, vertical laminate and surface films.
    n=2*layers
    ground=np.zeros(n)
    ground[[0,1,-2,-1]]=.01
    K=np.diag(ground)
    powers=np.zeros(n)
    powers[[0,-1]]=.15,.05
    incidence=[]
    for i in range(n):
        for d in ((1,2) if i%2==0 else (2,)):
            if i+d>=n:
                continue
            edge=np.zeros(n)
            edge[[i,i+d]]=1,-1
            K+=(.12 if d==1 else .001)*np.outer(edge,edge)
            if d==2:
                incidence.append(edge)
    D=np.array(incidence).T
    r=np.linspace(40,170,D.shape[1])
    prior=np.linalg.solve(K,powers)
    result=focus_probe._update(prior,D,np.linalg.solve(K,D),r)
    np.testing.assert_allclose(result,np.linalg.solve(K+(D/r) @ D.T,powers),rtol=1.e-12)
    assert result.min()>0 and powers @ result<powers @ prior
    assert result @ ground==pytest.approx(powers.sum())


def test_gradient_integral_rigid_motion():
    m=SimpleNamespace(pts=np.array([[1.,2.],[2.,2.],[2.,3.],[1.,3.]]),
                      ix=np.array([[0,1,2],[2,3,0]]),area=np.array([.5,.5]))
    T=m.pts @ np.array([3.,4.])+7.
    for angle in [0,.225,1.234]:
        c,s=np.cos(angle),np.sin(angle)
        m.pts=m.pts @ np.array([[c,-s],[s,c]])+np.array([13.,-14.])
        assert focus_probe._gradient(m,T).sum()==pytest.approx(25.)


BOARD="""(kicad_pcb (version 20260101)
 (layers (0 "F.Cu" signal) (2 "B.Cu" signal))
 (gr_rect (start 0 0) (end 17 10) (stroke (width 0.05) (type default))
   (fill no) (layer "Edge.Cuts"))
 (footprint "Terminal" (layer "F.Cu") (at 2 5)
   (property "Reference" "J1") (property "Value" "Supply")
   (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net "V")))
 (footprint "Heater" (layer "F.Cu") (at 14 5)
   (property "Reference" "H1") (property "Value" "Heater")
   (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net "V")))
 (segment (start 2 5) (end 14 5) (width 2.5) (layer "F.Cu") (net "V"))
 (via (at 4 5) (size 0.65) (drill 0.3) (layers "F.Cu" "B.Cu") (net "V"))
 (segment (start 4 5) (end 14 5) (width 2.5) (layer "B.Cu") (net "V")))"""


def test_real_mesh_energy_and_guards(tmp_path):
    path=tmp_path/"hot.kicad_pcb"
    path.write_text(BOARD)
    original=path.read_bytes()
    s=Snapshot(path)
    loads={"V":{"J1.1":1.,"H1.1":-1.}}
    checks={"heat":dict(h_W_m2K=10.,ambient_C=25.,part_W={"H1":.1})}
    report=trade.measure(s,loads,checks,.5)
    policy=dict(assist.intent(s,loads,checks),editable_nets=["V"],compact_nets=[])
    report["assist"]=dict(policy=policy)
    row=focus_probe.spread(s,report,mode="via")
    assert "edit" in row,row
    assert row["board_W"]==pytest.approx(.1+report["results"]["V"]["loss_W"])
    assert row["peak_rise_K"][1]<row["peak_rise_K"][0]
    assert all(abs(v["at"][0]-14)>.5 or abs(v["at"][1]-5)>.5 for v in row["edit"]["geometry"]["vias"])
    other=focus_probe.spread(s,report,policy=policy)
    assert other["exposure"]["net"]=="V" and other["exposure"]["added_mm2"]>0
    assert other["verify"]["changed_driver"] == "V"
    assert other["edit"]["geometry"]["pours"] and other["source_contact"]=="H1"
    assert other==focus_probe.spread(s,report)
    with pytest.raises(ValueError,match="different checks"):
        focus_probe.spread(s,report,policy=dict(policy,checks_sha256="0"*64))
    for key in ("preserve_nets","compact_nets"):
        denied=focus_probe.spread(s,report,policy={**policy,key:["V"]})
        assert "unavailable" in denied and "edit" not in denied
    with pytest.raises(ValueError,match="wrong report"):
        focus_probe.spread(s,{**report,"board_sha256":"0"*64},policy=policy)
    assert path.read_bytes()==original


def test_flags_explicit_drive_and_exposes_untyped_neighbors(tmp_path):
    path=tmp_path/"hot.kicad_pcb"
    path.write_text(BOARD[:-1]+"""
      (segment (start 3 7) (end 7 7) (width 0.3) (layer "B.Cu") (net "SIG"))
      (segment (start 3 8) (end 7 8) (width 0.25) (layer "F.Cu") (net "SCLK")))""")
    snapshot=Snapshot(path)
    loop=dict(drive=dict(legs=[dict(net="V")]),receiver=dict(legs=[dict(net="SCLK")]))
    data=dict(checks=dict(loops={"test":loop}))
    item=dict(net="V",layer="F.Cu",ring=[[3,5],[7,5],[7,7.5],[3,7.5]])
    result=focus_probe._exposure(snapshot,data,dict(edit=dict(geometry=dict(pours=[item]))),{})
    assert result["changed_paths"]==[{"loop":"test","leg":"drive"}]
    rows={r["net"]:r for r in result["matched"]}
    assert rows["SIG"]["roles"]==[]
    assert rows["SIG"]["opposite"][0]["mm2"]>1
    assert rows["SCLK"]["roles"]==["receiver"]
    assert rows["SCLK"]["same_layer_gap_mm"]==pytest.approx(.375)
