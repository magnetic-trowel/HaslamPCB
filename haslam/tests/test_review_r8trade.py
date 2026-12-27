# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import json

import pytest

from haslam.review.__main__ import inspect, main
from haslam.review.dc import Snapshot
from haslam.review.guide import analyze, centered
from haslam.review.trade import rank,record,measure,exposure
from test_review_dc import pad,pcb,track

LOAD={"V":{"A.1":.002,"B.1":-.002}}


def line(tmp_path,name,width):
    return pcb(tmp_path,pad("A",0)+pad("B",11)+track(0,11,width),name)


def test_cli_portfolio_navigation(tmp_path,capsys):
    a=line(tmp_path,"base",.2)
    b=line(tmp_path,"other",.4)
    spec=tmp_path/"choice.json"
    spec.write_text(json.dumps(dict(baseline="base",boards={"base":a.name,"alternative":b.name},
                                    pitch_mm=.25,loads=LOAD)))
    args=["--portfolio",str(spec)]
    assert main(args)==0
    r=json.loads(capsys.readouterr().out)
    assert r["recommended"]=="alternative"
    assert r["frontier"]==["alternative"]
    assert r["compared_to_parent"]["probe_W"]["direction"]=="lower"
    assert main(args+["--actions"])==0
    c=json.loads(capsys.readouterr().out)
    assert c["recommended"]=="alternative"
    assert "records" not in c
    assert c["readout"]["after_worst_mV"]==pytest.approx(c["primary"]["max_drop_V"]["after"][-1]*1e3,rel=1.e-5)
    assert c["readout"]["saved_uW"]==pytest.approx(
        (c["primary"]["probe_W"]["before"][-1]-c["primary"]["probe_W"]["after"][-1])*1e6,rel=1.e-5)
    assert c["primary"]["probe_W"]["after"][0]==pytest.approx(c["primary"]["probe_W"]["before"][0]/2)


def test_uncertain_design_and_changed_brief_kept_apart(tmp_path):
    a=record(measure(Snapshot(line(tmp_path,"a",.2)),LOAD,{},.25))
    b=record(measure(Snapshot(line(tmp_path,"b",.4)),LOAD,{},.25))
    c=dict(a,signature="not the same netlist")
    d=dict(b,issues=["unresolved mesh"])
    r=rank(dict(a=a,b=b,c=c,d=d),"a")
    assert set(r["unresolved"])=={"c","d"} and r["recommended"]=="b"
    blocked=rank(dict(a=d,b=b),"a")
    assert blocked["recommended"] is None and set(blocked["unresolved"])=={"a","b"}
    assert "baseline" in blocked["unresolved"]["b"][0]
    # Preserve the lower-loss layout as an option when a risk axis is missing.
    b["missing"].append("drive closure")
    assert set(rank(dict(a=a,b=b),"a")["frontier"])=={"a","b"}
    with pytest.raises(ValueError):
        rank(dict(a=a,b=b),"a",prefer="invented")


def test_opposing_plate_preserves_switch_area_trade(tmp_path):
    def candidate(name,width):
        layers=track(0,11,.5,layer="B.Cu",net="quiet")
        p=pcb(tmp_path,pad("A",0)+pad("B",11)+track(0,11,width)+layers,name)
        return Snapshot(p)
    a,b=candidate("a",.2),candidate("b",.4)
    for s in (a,b):
        g=exposure(s,["V"])["V"]
        assert g["overlap_mm2"]>0 and g["plate_pF"]>0
        assert g["facing"][0]["net"]=="quiet"
    r={k:record(measure(s,LOAD,{"compact_nets":["V"]},.25)) for k,s in (("a",a),("b",b))}
    view=rank(r,"a")
    assert view["frontier"]==["a","b"] and view["recommended"]=="b"
    assert rank(r,"a",prefer="plate_pF/V")["recommended"]=="a"


def test_follow_up_checks_are_distinct_and_never_rerank(tmp_path):
    from haslam.review.portfolio import load
    from haslam.review.trade import compact
    files={k:line(tmp_path,k,w).name for k,w in (
        ("base",.2),("a",.3),("b",.31),("copy",.31),("best",.4))}
    manifest=tmp_path/"portfolio.json"
    manifest.write_text(json.dumps(dict(baseline="base",boards=files,pitch_mm=.25,loads=LOAD)))
    result=load(manifest)
    assert result["recommended"]=="best" and result["frontier"]==["best"]
    assert set(result["records"])==set(files)
    assert result["verification"]["queue"]==["b","a"]
    view=compact(result)["verification"]
    assert view["next"]=="b" and view["extra_count"]==2 and "queue" not in view


def test_thermal_assumptions_and_mixed_receipts(tmp_path):
    s=Snapshot(line(tmp_path,"a",.25))
    r=inspect(s,LOAD,pitch=.25,refine=True,sections=True,film={"F.Cu":10.,"B.Cu":10.})
    g=analyze(s,r,experiments=1)
    m=g["nets"]["V"]["tracks"][0]["trial"]["measured"]
    assert "delta_K" in m and "delta_K" in m["refined"]
    with pytest.raises(ValueError):
        analyze(s,r,experiments=1,film={"F.Cu":20.,"B.Cu":10.})
    for op in (analyze,centered):
        with pytest.raises(ValueError):
            op(s,dict(r,fill_inputs_sha256="changed"))
    r["results"]["V"]["refinement"]["pitch_mm"]=.25
    with pytest.raises(ValueError):
        analyze(s,r)


def test_locked_net_does_not_generate_width_trials(tmp_path):
    a=track(0,6,.25)
    b=track(6,11,.25).replace("(segment","(segment (locked yes)")
    path=pcb(tmp_path,pad("A",0)+pad("B",11)+a+b)
    s=Snapshot(path)
    r=inspect(s,LOAD,pitch=.25,sections=True)
    g=analyze(s,r,experiments=2)
    assert g["experiments"]==0 and g["nets"]["V"]["policy"]=="locked"
    assert not centered(s,r)


def test_explicit_barrel_endpoints_and_loop_closure(tmp_path):
    from haslam.review.loops import analyze as loops
    from test_review_loops import branch,rect
    p = branch("P",0).replace("smd rect","thru_hole circle").replace(
        '(layers "F.Cu")','(drill 0.3)(layers "*.Cu" "*.Mask")')
    s = Snapshot(pcb(tmp_path,p+branch("G",3)))
    drive=rect("P","G")
    requests={name:dict(drive=drive,contact_layers={"Pa.1":layer,"Pb.1":layer})
              for name,layer in (("front","F.Cu"),("back","B.Cu"),("missing","In1.Cu"))}
    requests["unknown"]=dict(drive=drive)
    requests["unused"]=dict(drive=drive,contact_layers={"U4.7":"B.Cu"})
    rows=loops(s,requests,pitch=.3,refine=True)
    for name in ("missing","unknown","unused"):
        assert "error" in rows[name]
    for name in ("front","back"):
        r=rows[name]
        assert r["drive"]["closure_residual_mm"]<1.e-7
        assert r["refinement"]["drive"]["closure_residual_mm"]<1.e-7
        assert r["contact_layers"]==requests[name]["contact_layers"]
    assert rows["front"]["drive_resistance_ohm"]==pytest.approx(rows["back"]["drive_resistance_ohm"])
    # Opposite vertical links have equal and opposite current. The package
    # links still end at the declared side, changing the projected vector.
    assert rows["front"]["drive"]["legs"][0]["assumed_link"]["from_mm"][2]!=(
        rows["back"]["drive"]["legs"][0]["assumed_link"]["from_mm"][2])


def test_protected_measurements_include_real_copper_and_locks(tmp_path):
    from haslam.review.assist import build,intent
    from haslam.review.summary import digest
    a=Snapshot(line(tmp_path,"a",.2))
    b=Snapshot(line(tmp_path,"b",.4))
    fixed={"preserve_nets":["V"]}
    records={key:record(measure(s,LOAD,fixed,.25)) for key,s in (("a",a),("b",b))}
    ranking=rank(records,"a")
    assert ranking["recommended"]=="a" and "b" in ranking["unresolved"]
    report=inspect(a,LOAD,pitch=.25,sections=True)
    report["checks_sha256"]=digest(fixed)
    with pytest.raises(ValueError,match="same check"):
        build(a,report,LOAD,intent(a,LOAD,{}),pitch=.25)
    r=record(measure(b,LOAD,{},.25))
    b.board.footprints[0].locked=True
    other=record(measure(b,LOAD,{},.25))
    assert r["signature"]!=other["signature"]
