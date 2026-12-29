# SPDX-License-Identifier: GPL-3.0-or-later
"""Verify contact hypotheses without treating a coarse or fine solver as hardware."""
import json
from types import SimpleNamespace

import numpy as np
import pytest
from scipy.sparse import csc_matrix

from haslam.review import heat, heat_contacts as hc, portfolio, trade
from haslam.review.dc import Snapshot

SPEC = dict(h_W_m2K=12., ambient_C=25., part_W={"H1":.15})
LOADS = {"VIN":{"J1.1":1., "H1.1":-1.}}
BOARD = """(kicad_pcb (version 20260101)
 (layers (0 "F.Cu" signal) (2 "B.Cu" signal))
 (gr_rect (start 0 0) (end 17 10) (stroke (width 0.05) (type default))
   (fill no) (layer "Edge.Cuts"))
 (footprint "Terminal" (layer "F.Cu") (at 2 5)
   (property "Reference" "J1") (property "Value" "Supply")
   (pad "1" smd rect (at 0 0) (size 1 1) (layers "F.Cu") (net "VIN")))
 (footprint "Lead" (layer "F.Cu") (at {x} 5 {rot})
   (property "Reference" "H1") (property "Value" "Heater")
   (pad "1" thru_hole circle (at 0 0 {rot}) (size 1.9 1.9)
    (drill {drill}) (layers "*.Cu" {mask}) (net "VIN")))
 (segment (start 2 5) (end {x} 5) (width {width}) (layer "F.Cu") (net "VIN")))"""


def saved(root, name="case", x=13, rot=0, drill=.8, mask='"*.Mask"', width=.4):
    path = root/(name+".kicad_pcb")
    path.write_text(BOARD.format(x=x,rot=rot,drill=drill,mask=mask,width=width))
    return path


def thermal(path, mode="lands"):
    return heat.analyze(Snapshot(path),dict(SPEC,through_contacts=mode), {}, {}, 1., True)


def test_balance_and_independent_package_envelope():
    # Two patches, two surfaces, distinct conductances. Independent dense solve at all
    # 121 simultaneous placements of two source fractions for each pin scenario.
    sinks = np.array([[1.1,.5],[.7,1.3]])
    q = np.array([[.2,.6],[.05,.04]])

    def exact(p,z):
        r,u = .1,.4
        return np.diag(sinks.ravel()) + np.array([
            [p+r,-r,-p,0],[-r,z+r,0,-z],[-p,0,p+u,-u],[0,-z,-u,z+u]])

    m = SimpleNamespace(power=q,sink=sinks)
    a = csc_matrix(exact(.2,.3))
    links = [(np.array([0,1]), np.array([2,3]), np.array([.25,.55]))]
    modes = [(np.array([i]),np.array([i+2]),np.array([q[0,i]])) for i in (0,1)]
    for matrix,ref in [(a,exact(.2,.3)),(hc._with_core(a,links),exact(.45,.85))]:
        result = hc._response(m,matrix,hc.splu(matrix).solve,modes,{})
        lo,hi = result["independent_K"]
        peaks = []
        for x in np.linspace(0.,1.,11):
            for y in np.linspace(0.,1.,11):
                rhs = q.ravel()+np.array([-.2*x,-.6*y,.2*x,.6*y])
                t = np.linalg.solve(ref,rhs)
                assert t @ sinks.ravel() == pytest.approx(q.sum(), abs=1.e-12)
                assert lo-1.e-12 <= t.max() <= hi+1.e-12
                peaks.append(t.max())
        assert max(peaks) == pytest.approx(hi)
        for label,index in (("mount",0),("half",60),("fillet",-1)):
            assert result[label]["board_rise_K"] == pytest.approx(peaks[index])
        with pytest.raises(heat.fem.ConditioningError):
            hc._response(m,matrix,lambda x:x*0,modes,{})


def test_nominal_unchanged_and_full_contact_scenarios(tmp_path):
    path = saved(tmp_path)
    base = heat.analyze(Snapshot(path),SPEC,{}, {}, 1., True)
    assert "through_contacts" not in base
    opt = thermal(path,"lands_and_pin")
    for old,new in ((base,opt),(base["refinement"],opt["refinement"])):
        assert new["peak_rise_K"] == pytest.approx(old["peak_rise_K"], rel=1.e-10)
        assert new["board_W"] == old["board_W"]
        branch = new["through_contacts"]
        assert branch["status"] == "ok", branch
        assert branch["movable_W"] == pytest.approx(.15)
        assert branch["plated_pads"] == 1
        assert set(branch["probes"]) == {"plated","copper_pin"}
        for q in branch["probes"].values():
            assert max(q["balance"], q["residual"]) <= 1.e-6
            assert q["independent_K"][0] <= q["half"]["board_rise_K"] <= q["independent_K"][1]
    assert heat.notice(opt)["through_contacts"]["status"] == "ok"


def test_local_identity_distinct_board_responses_and_missing_contact(tmp_path):
    a = hc.collect(thermal(saved(tmp_path,"a")))
    b = hc.collect(thermal(saved(tmp_path,"b", x=10,rot=90)))
    c = hc.collect(thermal(saved(tmp_path,"c", drill=1.)))
    assert a["pattern_sha256"] == b["pattern_sha256"] != c["pattern_sha256"]
    assert a["board_sha256"] != b["board_sha256"] and a["samples"] != b["samples"]
    assert hc._matched(a,b) is None and hc._matched(a,c)
    data = thermal(saved(tmp_path,mask='"F.Mask"'))
    assert data["peak_rise_K"] > 0
    study = hc.collect(data)
    assert study["status"] == "unavailable" and "exposed" in study["reason"]
    with pytest.raises(ValueError,match="through_contacts"):
        heat.validate(dict(SPEC,through_contacts=True))


def test_study_recovery_does_not_replace_original_estimate():
    row = dict(peak_rise_K=1.,through_contacts=dict(retry=True,reason="bad",status="unavailable"))
    hc.retry(row,lambda:dict(peak_rise_K=2.,through_contacts=dict(status="ok")))
    assert row["peak_rise_K"] == 1.
    assert row["through_contacts"]["recovery"]["mount_change_K"] == 1.


def test_matching_slots_and_sensitive_ranking(tmp_path):
    path = tmp_path/"portfolio.json"
    path.write_text(json.dumps(dict(boards=dict(a=saved(tmp_path,"a").name,
        b=saved(tmp_path,"b",width=2.).name), baseline="a", loads=LOADS, pitch_mm=1.,
        prefer="board_rise_K", checks=dict(heat=dict(SPEC,through_contacts="lands")))))
    result = portfolio.load(path, refine=True)
    assert not result["unresolved"], result["unresolved"]
    rec = result["records"]
    for r in rec.values():
        count = len(r["samples"]["board_rise_K"])
        assert count >= 2
        assert all(len(c["board_rise_K"]) == count for c in r["through_contacts"]["samples"].values())
    assert "through_contacts" in trade.decision(result)["primary"]
    assert "through_contacts" in trade.ranges(result)["choices"]["b"]

    # Known strict nominal improvement, reversed only under a matched fillet hypothesis.
    for name,z in rec.items():
        level = 1. if name=="b" else 2.
        z["samples"] = {"probe_W":[level]*2,"max_drop_V":[level]*2,"board_rise_K":[level]*2}
        z["issues"],z["missing"] = [],[]
        z.pop("fill_precision",None)
        z["through_contacts"]["samples"] = {
            "plated/mount":{"board_rise_K":[level]*2},
            "plated/fillet":{"board_rise_K":[3.-level]*2}}
    r = trade.rank(rec,"a",prefer="board_rise_K")
    assert r["frontier"] == ["a","b"] and r["recommended"]=="a"
    assert r["contact_review"]["withheld"]=="b"
    assert trade.decision(r)["contact_review"]["evidence"]["ranking"]=="contact_dependent"
    rec["b"]["through_contacts"]["samples"]["plated/fillet"]["board_rise_K"]=[.5,.5]
    assert trade.rank(rec,"a",prefer="board_rise_K")["frontier"]==["b"]
    rec["b"]["through_contacts"]["pattern_sha256"]="different"
    assert hc.compare(rec["b"],rec["a"])["status"]=="unmatched"
    assert trade.rank(rec,"a",prefer="board_rise_K")["frontier"]==["a","b"]


def test_contact_receipt_needs_its_own_board_and_mesh(tmp_path):
    row = thermal(saved(tmp_path))
    good = dict(board_sha256=row["through_contacts"]["board_sha256"], missing=[])
    hc.attach(good,row)
    assert good["through_contacts"]["status"]=="ok"
    copy = dict(good,board_sha256="other")
    assert not hc.preserves(copy,good)
    assert hc.compare(copy,good)["status"]=="unmatched"
    hc.attach(copy,row)
    assert copy["through_contacts"]["status"]=="unavailable"
    assert copy["missing"]==["through-contact sensitivity"]
    row["mesh_sha256"] = "unrelated"
    assert hc.collect(row)["status"]=="unavailable"


def test_mixed_contacts_and_unpowered_through_pin(tmp_path):
    p = saved(tmp_path)
    p.write_text(p.read_text().replace('(layers "*.Cu" "*.Mask") (net "VIN")))',
        '(layers "*.Cu" "*.Mask") (net "VIN")) '
        '(pad "2" smd rect (at 0 3) (size 1 1) (layers "F.Cu") (net "SENSE")))'))
    for fraction in (0.,.35,1.):
        spec = dict(SPEC,through_contacts="lands",contacts={"H1":{"1":fraction,"2":1.-fraction}})
        result = heat.analyze(Snapshot(p),spec,{}, {},1.,False)["through_contacts"]
        if fraction:
            assert result["status"]=="ok"
            assert result["movable_W"]==pytest.approx(.15*fraction)
        else:
            assert result["status"]=="not_applicable"


def test_mask_over_a_plated_hole_is_not_an_alternate_contact(tmp_path):
    p = saved(tmp_path)
    p.write_text(p.read_text().replace('(drill ', '(solder_mask_margin -0.7) (drill '))
    item = thermal(p)["through_contacts"]
    assert item["status"]=="unavailable" and "annulus" in item["reason"]
