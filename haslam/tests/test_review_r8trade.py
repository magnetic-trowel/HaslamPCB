# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import json

import pytest

from haslam.review.__main__ import inspect, main
from haslam.review.dc import Snapshot
from haslam.review.guide import analyze, centered
from haslam.review.trade import rank,record,measure,exposure,table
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
    saved=tmp_path/"measured.json"
    saved.write_text(json.dumps(r))
    assert main(["--report",str(saved),"--actions"])==0
    assert json.loads(capsys.readouterr().out)==c
    assert main(["--report",str(saved),"--next"])==0
    brief=json.loads(capsys.readouterr().out)
    assert brief["recommended"]=="alternative"
    assert brief["primary"]["saved_uW"]==c["readout"]["saved_uW"]
    assert brief["primary"]["land_balance"]=="unknown"
    assert brief["primary"]["loss"]==brief["primary"]["drop"]=="lower"
    assert main(args+["--next"])==0
    assert json.loads(capsys.readouterr().out)==brief
    assert main(["--report",str(saved),"--summary"])==0
    comparison=json.loads(capsys.readouterr().out)
    row=comparison["rows"]["alternative"]
    assert row["probe_uW"]==c["readout"]["after_uW"]
    assert row["worst_mV"]==c["readout"]["after_worst_mV"]
    assert row["loss"]==row["drop"]=="lower" and row["worst_rails"]==["V"]
    assert row["new_land_warnings"] is None
    assert main(args+["--actions","--limit","0"])==0
    assert json.loads(capsys.readouterr().out)["table"]==comparison


def test_third_grid_keeps_capped_rail_and_checks_remainder(tmp_path,capsys,monkeypatch):
    from test_review_loops import branch,rect
    from haslam.review import portfolio
    p = pcb(tmp_path,branch("P",0)+branch("G",3)+branch("S",6),"one")
    spec=tmp_path/"confirm.json"
    loads={n:{n+"a.1":1,n+"b.1":-1} for n in ("P","G")}
    checks=dict(loops=dict(test=dict(drive=rect("P","G"),receiver=rect("S","G"),current_A=-2,
        external_links=[["Pb.1","Gb.1"],["Ga.1","Pa.1"],["Sb.1","Gb.1"],["Ga.1","Sa.1"]])))
    spec.write_text(json.dumps(dict(boards={"a":p.name,"b":p.name},baseline="a",
                                     pitch_mm=.5,loads=loads,checks=checks)))
    old=portfolio.load(spec)
    initial=old["records"]["a"]
    solve=Snapshot.solve
    def capped(self,net,amps,**kw):
        if kw["pitch"]==.125 and net=="G":
            r=solve(self,net,amps,**dict(kw,pitch=.25))
            r["pitch_mm"]=.125
            return r
        return solve(self,net,amps,**kw)
    monkeypatch.setattr(Snapshot,"solve",capped)
    assert main(["--portfolio",str(spec),"--refine"])==0
    report=json.loads(capsys.readouterr().out)
    row=report["records"]["a"]
    assert row["signature"]!=initial["signature"]
    assert row["confirmation"]["repeated"]==["G"]
    assert row["confirmation"]["limited_loops"]["test"]==[["drive","G"],["receiver","G"]]
    for m,x in initial["samples"].items():
        assert row["samples"][m][:len(x)]==x
    assert len(row["samples"]["loss_W/G"])==2 and len(row["samples"]["loss_W/P"])==3
    assert row["samples"]["probe_W"][2]==pytest.approx(
        row["samples"]["loss_W/P"][2]+row["samples"]["loss_W/G"][1])
    assert len(row["signed"]["shared_V/test"])==3
    saved=tmp_path/"measured.json"
    saved.write_text(json.dumps(report))
    for flag in ("--next","--actions","--summary"):
        assert main(["--report",str(saved),flag])==0
        view=json.loads(capsys.readouterr().out)
        assert view["refinement"]["repeated_nets"]==["G"]
        assert view["refinement"]["limited_loops"]==["test"]
    # A repeated pair alone must remain blocked.
    spec.write_text(json.dumps(dict(boards={"a":p.name,"b":p.name},baseline="a",
                                    pitch_mm=.25,loads=loads,checks=checks)))
    assert main(["--portfolio",str(spec),"--refine","--next"])==1
    blocked=json.loads(capsys.readouterr().out)
    assert blocked["recommended"] is None and "repeated mesh on G" in blocked["blocked"]["reasons"][0]


def test_finer_failure_and_wrong_mesh_must_block(tmp_path,monkeypatch):
    from haslam.review import portfolio
    path=line(tmp_path,"demo",.3)
    spec=tmp_path/"case.json"
    spec.write_text(json.dumps(dict(boards={"a":path.name,"b":path.name},baseline="a",pitch_mm=.5,loads=LOAD)))
    solve=Snapshot.solve
    def bad(self,net,amps,**kw):
        if kw["pitch"]==.125:
            return dict(error="mesh failure")
        return solve(self,net,amps,**kw)
    monkeypatch.setattr(Snapshot,"solve",bad)
    r=portfolio.load(spec,refine=True)
    assert r["recommended"] is None and "mesh failure" in str(r["unresolved"])
    assert portfolio.load(spec)["recommended"]=="a"
    spec.write_text(json.dumps(dict(boards={"a":path.name,"b":path.name},axes=[["results","V","loss_W"]],loads=LOAD)))
    with pytest.raises(ValueError,match="requires a baseline"):
        portfolio.load(spec,refine=True)


def test_common_loop_failure_cannot_hide_behind_a_dc_gain(tmp_path):
    from haslam.review.trade import decision
    a,b=(measure(Snapshot(line(tmp_path,key,w)),LOAD,{},.5) for key,w in (("a",.2),("b",.4)))
    for fine,problem in ((dict(error="moment budget"),"moment budget"),
                         (dict(pitch_mm=.25,shared_ohm=-.002),"polarity")):
        for item in (a,b):
            item["checks"]=dict(loops={"sense":dict(pitch_mm=.5,shared_ohm=.001,refinement=fine)})
        view=decision(rank(dict(a=record(a),b=record(b)),"a"))
        assert view["recommended"] is None and problem in view["blocked"]["reasons"][0]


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
    assert table(blocked)["rows"]["b"]==dict(status="unresolved",issues=blocked["unresolved"]["b"])
    assert list(table(r,2)["rows"])==["a","b"] and table(r,2)["total"]==4
    from haslam.review.trade import decision
    stuck=decision(blocked,1)
    assert stuck["recommended"] is None and stuck["unresolved_count"]==2
    assert stuck["blocked"]=={"choice":"a","reasons":["unresolved mesh"]}
    assert "primary" not in stuck
    with pytest.raises(ValueError,match="inconsistent"):
        decision(dict(r,recommended="c"))
    # Preserve the lower-loss layout as an option when a risk axis is missing.
    b["missing"].append("drive closure")
    assert set(rank(dict(a=a,b=b),"a")["frontier"])=={"a","b"}
    with pytest.raises(ValueError):
        rank(dict(a=a,b=b),"a",prefer="invented")


def test_comparison_views_identify_teardrop_regeneration(tmp_path):
    from haslam.review.trade import compact,decision
    measured=measure(Snapshot(line(tmp_path,"input",.2)),LOAD,{},.25)
    old=record(measured)
    assert "teardrops" not in decision(rank({"old":old},"old"))
    measured.update(teardrops=dict(enabled_items=4,generated_zones=2,enabled_nets=["V"]))
    result=rank({"old":old,"new":record(measured)},"old")
    for show in (compact,table,decision):
        view=show(result)
        assert view["teardrops"]["boards"]=={"new":{"enabled_items":4,"generated_zones":2}}
        assert "Regenerate" in view["teardrops"]["action"]
        assert view["recommended"]=="old"


def test_failed_zone_diagnostics_survive_an_unmatched_mesh(tmp_path):
    report = measure(Snapshot(line(tmp_path,"base",.2)),LOAD,{},.25)
    base = record(report)
    report["zone_layers"] = [dict(net="V",layer="F.Cu",id="P3",status="absent")]
    report["results"]["V"] = dict(error="missing saved pour")
    trial = record(report)
    assert trial["signature"]!=base["signature"]
    r = rank(dict(parent=base,attempt=trial),"parent")
    reasons = r["unresolved"]["attempt"]
    assert "absent fill on V F.Cu zone P3" in reasons
    assert "unresolved loss_W/V" in reasons and "mesh" in reasons[0]
    assert trial["issues"]==reasons[1:] and r["recommended"]=="parent"


def test_declared_access_follows_saved_reports_and_both_comparators(tmp_path,capsys):
    from haslam.review.frontier import compare
    from haslam.review.portfolio import load
    from test_review_r8assist import EDGE
    def build(name,width):
        return pcb(tmp_path,EDGE+pad("A",0)+pad("B",11)+track(0,11,width),name)
    a,b=build("input",.2),build("wide",.7)
    request={"access":[dict(kind="antenna",ref="A",side="F",source="connector drawing",
                             confidence="declared",ring=[[2,.13],[9,.13],[9,1],[2,1]])]}
    intent,loads,path=[tmp_path/x for x in ("intent.json","loads.json","portfolio.json")]
    intent.write_text(json.dumps(request))
    loads.write_text(json.dumps(LOAD))
    args=["--refine","--pitch",".5","--intent",str(intent),"--loads",str(loads)]
    assert main([str(a),*args])==0
    original=json.loads(capsys.readouterr().out)
    assert main([str(a),*args,"--probe-width-mm",".7"])==0
    probe=json.loads(capsys.readouterr().out)
    assert probe["preserved_sha256"]==original["preserved_sha256"]
    assert probe["results"]["V"]["width_probe"]["trials"][0]["skipped"]["keepout"]==1
    assert main([str(b),*args,"--before",str(a)])==1
    changed=json.loads(capsys.readouterr().out)
    assert changed["change"]["results"]["V"]["unresolved"]
    assert "antenna" in changed["change"]["intent_conflicts"]["after"][0]
    axes=[["results","V","loss_W"]]
    assert "antenna" in compare({"a":original,"b":changed},axes)["unresolved"]["b"]
    legacy=dict(original)
    del legacy["intent"]
    assert "intent" in compare({"a":original,"b":legacy},axes)["unresolved"]["b"]
    spec=dict(boards={"a":a.name,"b":b.name},pitch_mm=.5,loads=LOAD,intent=request)
    path.write_text(json.dumps(dict(spec,baseline="a")))
    choice=load(path)
    assert choice["recommended"]=="a" and "antenna" in choice["unresolved"]["b"][0]
    path.write_text(json.dumps(dict(spec,axes=axes)))
    assert "antenna" in load(path)["ranking"]["unresolved"]["b"]
    # A different explicit brief cannot be silently compared even if both pass.
    request["access"][0]["source"]="revised drawing"
    intent.write_text(json.dumps(request))
    assert main([str(a),*args])==0
    revised=json.loads(capsys.readouterr().out)
    assert len(compare({"a":original,"b":revised},axes)["groups"])==2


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
    rows=table(view)["rows"]
    assert rows["a"]["switch_mm2"]["V"]<rows["b"]["switch_mm2"]["V"]
    assert rows["a"]["plate_pF"]["V"]<rows["b"]["plate_pF"]["V"]
    for name,warnings in (("a",["R2"]),("b",["C1","R2"])):
        r[name].update(land_warnings=warnings,lands_checked=2)
        r[name]["samples"]["land_warnings"]=[len(warnings)]
    assert table(rank(r,"a"))["rows"]["b"]["new_land_warnings"]==["C1"]
    assert rank(r,"a",prefer="plate_pF/V")["recommended"]=="a"


def test_swapping_victims_cannot_be_hidden_by_equal_area(tmp_path):
    from haslam.review.trade import compact,decision
    def case(name,width,y):
        board=pad("A",0,10)+pad("B",11,10)+track(0,11,width,10)
        for net,j in (("SHIELD",1),("FB/~S",5)):
            board+=(pad(net+"a",0,j,"B.Cu",net)+pad(net+"b",11,j,"B.Cu",net)
                    +track(0,11,.5,j,"B.Cu",net))
        board+=pad("X",0,y,net="SW")+pad("Y",11,y,net="SW")+track(0,11,.5,y,net="SW")
        s=Snapshot(pcb(tmp_path,board,name))
        return record(measure(s,LOAD,{"compact_nets":["SW"],"preserve_nets":["FB/~S","SHIELD"]},.5))
    records={"old":case("a",.2,1),"new":case("b",.4,5)}
    result=rank(records,"old")
    assert result["recommended"]=="new" and set(result["frontier"])=={"new","old"}
    assert result["compared_to_parent"]["plate_pF/SW"]["direction"]=="same"
    key="facing_pF/SW/FB~1~0S"
    assert key not in records["new"]["samples"]
    assert result["compared_to_parent"][key]["before"]==[0.]
    assert result["compared_to_parent"][key]["after"][0]>0
    assert rank(records,"old",prefer=key)["recommended"]=="old"
    warning=[dict(source="SW",opposite="FB/~S",change="new")]
    assert compact(result)["check_facing"]==table(result)["rows"]["new"]["check_facing"]==warning
    assert decision(result)["primary"]["check_facing"]==warning
    for display in (compact,decision,table):
        assert display(result)["build"]["copper_source"]=="assumed"
    records["new"]["facing"]["SW"]["FB/~S"]["pF"]=None
    unknown=rank(records,"old")
    assert key in unknown["missing"] and key not in unknown["axes"]
    assert "old" in unknown["frontier"]
    # Changing the opposing dielectric evidence after an earlier comparison
    # must not leave its old numeric axis in the group or on the card.
    replay=rank(result["records"],"old")
    assert key not in replay["axes"] and key not in replay["records"]["new"]["samples"]
    assert key in replay["missing"]
    reduced=rank({"old":replay["records"]["old"]},"old")
    assert key not in reduced["axes"] and key not in reduced["missing"]


def test_offer_a_measured_trade_without_changing_frontier(tmp_path):
    from haslam.review.trade import compact,decision
    records={}
    for key,width in (("base",.2),("middle",.4),("low",.6)):
        row=record(measure(Snapshot(line(tmp_path,key,width)),LOAD,{},.25))
        row.update(land_warnings=["C1"] if key=="low" else [],lands_checked=1)
        row["samples"].update({"land_warnings":[len(row["land_warnings"])],
                               "area_mm2/SW":[10 if key=="low" else 7],"plate_pF/SW":[.2]})
        records[key]=row
    result=rank(records,"base")
    assert result["recommended"]=="low" and set(result["frontier"])=={"low","middle"}
    before=json.dumps(result)
    view=compact(result)
    assert view["alternative"]["choice"]=="middle"
    assert set(view["alternative"]["avoids"])=={"area_mm2/SW","land/C1"}
    assert 0<view["alternative"]["readout"]["saved_uW"]<view["readout"]["saved_uW"]
    small=decision(result,1)
    assert small["recommended"]=="low" and small["alternative"]["choice"]=="middle"
    assert small["primary"]["higher_count"]==2 and small["alternative"]["avoids_count"]==2
    assert small["primary"]["new_land_warnings"]==["C1"]
    full=decision(result,0)
    assert full["primary"]["higher_delta"]=={"land_warnings":1,"area_mm2/SW":3}
    assert full["alternative"]["avoids"]==view["alternative"]["avoids"]
    assert full["alternative"]["saved_uW"]==view["alternative"]["readout"]["saved_uW"]
    area=decision(rank(records,"base",prefer="area_mm2/SW"))
    assert area["prefer"]=="area_mm2/SW" and area["primary"]["preferred"]["after"]==7
    assert json.dumps(result)==before
    # Keep the alternate in the portfolio when it relieves a penalty but
    # has uncertain savings. Expose the exact reason it wasn't offered.
    from copy import deepcopy
    overlaps=deepcopy(records)
    for m in ("loss_W/V","probe_W"):
        overlaps["middle"]["samples"][m][0]=max(records["base"]["samples"][m])
    brief=decision(rank(overlaps,"base"))
    assert "alternative" not in brief and "withheld" not in small
    held=brief["withheld"]
    assert held["choice"]=="middle" and held["axis"]=="probe_W"
    assert held["after_range"][1]==held["before_range"][1]
    assert "overlap" in held["reason"]
    # Prefer the distinct choice over a second near-identical one if both
    # improve loss but one still adds a flag that the other avoids.
    extra=record(measure(Snapshot(line(tmp_path,"extra",.5)),LOAD,{},.25))
    extra.update(land_warnings=["C1"],lands_checked=1)
    extra["samples"].update({"land_warnings":[1],"area_mm2/SW":[7],"plate_pF/SW":[.2]})
    larger=rank(dict(records,extra=extra),"base")
    assert "extra" in larger["frontier"] and compact(larger)["alternative"]["choice"]=="middle"
    records["middle"]["samples"]["plate_pF/SW"]=[.3]
    assert "alternative" not in compact(rank(records,"base"))
    # A refill can change plate overlap by less than a display digit. Keep
    # that measured increase while showing other penalties that disappeared.
    records["low"]["samples"]["plate_pF/SW"]=[.4]
    records["middle"]["samples"]["plate_pF/SW"]=[.2+1.e-11]
    other=compact(rank(records,"base"))["alternative"]
    assert other["avoids"]==["area_mm2/SW","land/C1"]
    assert 0<other["remaining_vs_input"]["plate_pF/SW"]["delta"]<2.e-11
    assert 0<decision(rank(records,"base"))["alternative"]["higher_delta"]["plate_pF/SW"]<2.e-11
    records["middle"]["samples"]["plate_pF/SW"]=[.5]
    assert "alternative" not in compact(rank(records,"base"))
    del records["middle"]["samples"]["plate_pF/SW"]
    assert "alternative" not in compact(rank(records,"base"))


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
    from haslam.review.trade import decision
    assert decision(result)["check_next"]["choice"]==view["next"]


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
    from haslam.review.portfolio import load
    path=tmp_path/"protected.json"
    path.write_text(json.dumps(dict(boards=dict(b="b.kicad_pcb",a="a.kicad_pcb"),baseline="a",
                                    pitch_mm=.25,loads=LOAD,checks=fixed)))
    result=load(path)
    assert result["recommended"]=="a"
    change=table(result)["rows"]["b"]["protected_changes"]["layers"][0]
    assert (change["net"],change["layer"],change["changes"])==("V","F.Cu",["solid"])
    report=inspect(a,LOAD,pitch=.25,sections=True)
    report["checks_sha256"]=digest(fixed)
    with pytest.raises(ValueError,match="same check"):
        build(a,report,LOAD,intent(a,LOAD,{}),pitch=.25)
    r=record(measure(b,LOAD,{},.25))
    b.board.footprints[0].locked=True
    other=record(measure(b,LOAD,{},.25))
    assert r["signature"]!=other["signature"]
