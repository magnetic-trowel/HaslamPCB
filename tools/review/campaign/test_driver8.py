# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Public driver campaign controls, no editor or install required."""
from collections import Counter
from pathlib import Path
import sys

import pytest

import driver8 as driver
from fixtures8 import read, save, sha


def setup_case(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path)
    key = "sample-1"
    parent = Path("starts")/key/driver.BOARD
    parent.parent.mkdir(parents=True)
    parent.write_bytes(b"original")
    for f in (Path("data/sample/loads.json"),Path("installed")/key/"checks.json"):
        f.parent.mkdir(parents=True)
        save(f,{})
    info = dict(board_sha256=sha(parent),source="draft",board="sample",group="development")
    save(Path("starts.json"),{key:info,"other":dict(excluded="no start")})
    return key,info,parent


def timing(label):
    return dict(task=label,wall_s=3.5,cpu_s=2.,max_rss_KiB=10,output_B=100,exit=0)


def test_blocked_card_no_host_or_substitution(tmp_path,monkeypatch):
    key,info,parent = setup_case(tmp_path,monkeypatch)
    def invoke(exe,folder,label,*args):
        if label=="request":
            assert "--edit" not in args and "--assist" in args and "--refine" in args
            assert args[args.index("--pitch")+1]==".5"
        else:
            assert label=="next" and "--next" in args
        d = dict(board_sha256=sha(parent),step="Resolve contacts",assist={"variants":[{"id":"test"}]})
        save(folder/(label+".json"),d)
        return timing(label),d
    monkeypatch.setattr(driver,"invoke",invoke)
    monkeypatch.setattr(driver,"native",lambda *args: pytest.fail("blocked card reached the host"))
    assert driver.plans()=={key:info}
    folder = tmp_path/"out"
    driver.run_one(key,info,folder,None,None)
    row = driver.summarize(key,info,folder)
    assert row["status"]=="blocked" and row["selected"] is None
    assert row["emitted"]==[] and not row["rows"]
    assert row["compact_B"]==100 and row["request_B"]==100
    assert row["cpu_s"]==4. and row["wall_s"]==7. and row["max_rss_KiB"]==10
    old = Path("autonomous")/key
    old.mkdir(parents=True)
    for label in ("request.json","next.json"):
        save(old/label,read(folder/label))
    driver.audit(row,folder,{"driver2":{"branch":"start"}})
    assert row["matching_ids"] and row["emitted"]==[]
    assert row["driver2"]["match"] and row["status"]=="blocked"
    assert driver.aggregate({key:row})["driver2_comparisons"]==1
    assert driver.aggregate({key:row})["geometry"]["selected"]["checked"]==0
    assert "total" not in driver.aggregate({key:row})["max_rss_KiB"]
    parent.with_suffix(".kicad_dru").write_bytes(b"changed")
    with pytest.raises(ValueError,match="rule change"):
        driver.summarize(key,info,folder)


def test_expected_choices_and_warning_substitutions():
    report = dict(assist=dict(variants=[dict(id=x) for x in ("a","b","c")]))
    assert driver.expected_ids(report,dict(trial=dict(id="a")))==["a","b"]
    assert driver.expected_ids(report,dict(trial=dict(id="a",without_compact_additions={"id":"c"})))==["a","c"]
    with pytest.raises(ValueError):
        driver.expected_ids(report,dict(trial=dict(id="c")))
    with pytest.raises(ValueError):
        driver.expected_ids(report,dict(trial=dict(id="a",without_compact_additions={"id":"a"})))
    assert driver.delta(dict(silk=5,courtyard=1),dict(silk=3,sliver=2,courtyard=1))=={"silk":-2,"sliver":2}


def test_failed_protection_check_cannot_be_counted_as_success(tmp_path,monkeypatch):
    key,info,parent = setup_case(tmp_path,monkeypatch)
    folder = tmp_path/"out"
    folder.mkdir()
    h = sha(parent)
    trials = folder/"trials"
    save(folder/"request.json",dict(board_sha256=h,assist=dict(variants=[dict(id="a",edit={})])))
    save(folder/"next.json",dict(board_sha256=h,step="try",trial=dict(id="a")))
    rows = {}
    for name,vid in (("input",None),("trial-01","a")):
        dst=trials/name
        dst.mkdir(parents=True)
        (dst/driver.BOARD).write_bytes(b"refilled")
        save(dst/"drc.json",dict(source=driver.BOARD,kicad_version="10.0.9",included_severities=["error","warning"],
                                violations=[dict(type="sliver",severity="warning")] if vid else [],
                                unconnected_items=[],ignored_checks=[]))
        if vid:
            save(dst/"stage.json",dict(parent_sha256=h,variant=vid,board_sha256="stage"))
            rows[name]=dict(kind="paired",id=vid,status="failed",protected_changes={"other":["locks"]})
        else:
            rows[name]=dict(kind="parent",id=vid,status="checked",native=driver.native_record(dst/"drc.json",None))
            rows[name]["native"]["board_sha256"]=sha(dst/driver.BOARD)
    save(trials/"result.json",dict(parent_sha256=h,selected=None,rows=rows,elapsed_s=2.3))
    save(folder/"output.json",dict(selected=None,trials={"input":{},"trial-01":{}}))
    _,source=driver.inputs(key,info)
    rec=dict(key=key,status="withheld",selected=None,timing=[timing("host")],**source)
    save(folder/"receipt.json",dict(rec,files=driver.evidence_files(folder)))
    row=driver.summarize(key,info,folder)
    assert row["rows"]["trial-01"]["warning_delta"]==dict(sliver=1)
    assert row["status"]=="withheld" and row["rows"]["trial-01"]["status"]=="failed"
    assert driver.aggregate({key:row})["statuses"]==dict(failed=1)
    assert driver.aggregate({key:row})["native_warnings"]["trials"]["increased"]==dict(sliver=1)
    (trials/"trial-01"/driver.BOARD).write_bytes(b"changed")
    with pytest.raises(ValueError,match="changed input or evidence"):
        driver.summarize(key,info,folder)


def test_geometry_hashes_include_multiplicity_and_ignore_order():
    a,b = ("A",1),("B",2)
    solids = Counter([a,b,b])
    edges = Counter([a,b])
    same = driver.compare_geometry((solids,edges),(Counter([b,b,a]),edges))
    assert all(not info["differences"] and info["public"]==info["archived"] for info in same.values())
    changed = driver.compare_geometry((solids,edges),(edges,solids))
    assert all(info["differences"]==1 and info["public"]!=info["archived"] for info in changed.values())


def test_audit_binds_parent_decision_and_materialized_edit(tmp_path,monkeypatch):
    key,info,parent=setup_case(tmp_path,monkeypatch)
    d=Path("starts")/key/"shipped"
    d.mkdir()
    save(d/"dispatch.json",dict(first=dict(id="a",branch="paired")))
    p=Path("live")/key/"paired"
    (p/"input").mkdir(parents=True)
    (p/"input"/driver.BOARD).write_bytes(parent.read_bytes())
    (p/driver.BOARD).write_bytes(b"new")
    save(p/"outcome.json",dict(board_sha256=sha(p/driver.BOARD),parent="start"))
    save(p/"decision.json",dict(tracks={"12345678":.6}))
    edit=dict(tracks={"12345678-bc":.6})
    assert driver.archived_trial(key,"a",edit,driver.files(parent))=="paired"
    assert driver.archived_trial(key,"b",edit,driver.files(parent)) is None
    with pytest.raises(ValueError,match="different editor"):
        driver.archived_trial(key,"a",{},driver.files(parent))
    (p/driver.BOARD).write_bytes(b"other")
    with pytest.raises(ValueError,match="changed archived"):
        driver.archived_trial(key,"a",edit,driver.files(parent))


def test_cli_no_audit_by_default(monkeypatch):
    captured=[]
    monkeypatch.setattr(driver,"run",lambda *args:captured.append(args))
    monkeypatch.setattr(sys,"argv",["driver8.py","run","python","kicad","out"])
    driver.main()
    assert captured==[(Path("out"),Path("python"),Path("kicad"),driver.DRIVER,False)]
    monkeypatch.setattr(sys,"argv",[*sys.argv,"--script","kit/review_trials.py","--next"])
    driver.main()
    assert captured[-1]==(Path("out"),Path("python"),Path("kicad"),Path("kit/review_trials.py"),True)


def test_verified_versions_rebind_identical_edits_and_reject_tampering():
    binding = dict(board_sha256="pcb",design_sha256="parts",fill_inputs_sha256="fills",
                   loads_sha256="loads",checks_sha256="checks")
    policy = dict(preserve_nets=["GND"])
    proposal = dict(kind="joint",edit={"tracks":{"abc":.4}})
    ids = []
    for version in ("prior","new"):
        bound = dict(binding,solver_version=version)
        vid = driver._digest([bound,policy,proposal])[:16]
        report = dict(bound,assist=dict(policy=policy,variants=[dict(proposal,id=vid)]))
        assert driver.verified_variants(report)=={vid:proposal}
        ids.append(vid)
    assert len(set(ids))==2
    for changed in (dict(report,solver_version="prior"),dict(report,loads_sha256="other")):
        with pytest.raises(ValueError,match="trial ID"):
            driver.verified_variants(changed)
    report["assist"]["variants"][0]["edit"]["tracks"]["abc"]=.5
    with pytest.raises(ValueError,match="trial ID"):
        driver.verified_variants(report)


def test_exchange_rebinds_only_version_and_verified_id_paths():
    from driver8_identity import rebind
    def request(version):
        binding=dict(board_sha256="pcb",design_sha256="parts",fill_inputs_sha256="layers",
                     loads_sha256="loads",checks_sha256="checks",solver_version=version)
        variants=[]
        for name in ("a","b"):
            action=dict(edit={"tracks":{name:.3}})
            variants.append(dict(action,id=driver._digest([binding,{},action])[:16]))
        return dict(binding,assist=dict(policy={},variants=variants))
    prior,later = request("old"),request("new")
    a,b = driver.verified_variants(prior)
    x,y = driver.verified_variants(later)
    trial=dict(id=a,without_compact_additions=dict(id=b))
    request2,card = rebind(prior,dict(trial=trial,net="old",name=a),later)
    assert request2==later and prior["solver_version"]=="old"
    assert card==dict(trial=dict(id=x,without_compact_additions=dict(id=y)),net="old",name=a)
    assert trial["id"]==a
    later["assist"]["variants"].reverse()
    with pytest.raises(ValueError,match="different proposals"):
        rebind(prior,{},later)


def test_native_text_keeps_actual_copper_and_pads(tmp_path):
    parent,child=(tmp_path/n for n in ("parent","child"))
    pad = '\t(footprint "U1"\n\t\t(pad 1 (at 1 2))\n\t)\n'
    trace = '\t(segment\n\t\t(width 0.2)\n\t\t(uuid "abcdef-001")\n\t)\n'
    def write(path,parts):
        path.write_text('(kicad_pcb\n'+parts+'\t(embedded_fonts no)\n)\n')
    write(parent,pad+trace)
    write(child,trace.replace("001","002")+pad)
    assert driver.native_text(parent)==driver.native_text(child)
    for different in (trace.replace("0.2","0.1")+pad,trace+pad.replace("1 2","4 5")):
        write(child,different)
        assert driver.native_text(parent)!=driver.native_text(child)


def test_reissued_trial_keeps_both_native_hashes_and_old_checks(tmp_path,monkeypatch):
    locks=Counter(),Counter()
    def geometry(path,*,locked):
        assert locked and path.is_file()
        return Counter([("V",1)]),Counter([("F.Cu",2)]),locks
    monkeypatch.setattr(driver,"geometry",geometry)
    before,after=tmp_path/"early",tmp_path/"new"
    label="trial-01"
    def case(folder,vid):
        parent=folder/"trials"/label
        parent.mkdir(parents=True)
        pcb=parent/driver.BOARD
        pcb.write_text(f'(kicad_pcb\n\t(segment\n\t\t(uuid "{vid}")\n\t)\n)\n')
        return dict(files=driver.files(pcb),native={"errors":{}},id=vid,status="checked")
    old=case(before,"abc-123")
    new=case(after,"def-456")
    proposal=dict(edit={"tracks":{"x":.6}},kind="paired")
    data=driver._layout_pair(label,old,new,before,after,{old["id"]:proposal},{new["id"]:proposal},locks)
    assert data["before_sha256"]==old["files"][".kicad_pcb"]
    assert data["after_sha256"]==new["files"][".kicad_pcb"]
    assert not data["bytes"] and all(data[k] for k in ("solids","edges","text","locks","rules","proposal","edit"))
    new["files"][".kicad_pro"]="changed"
    data=driver._layout_pair(label,old,new,before,after,{old["id"]:proposal},{new["id"]:proposal},locks)
    assert data["text"] and not data["rules"]


def test_independent_probe_bounds_include_feed_return_and_all_land_warnings():
    x = {"loss_W/V":[1.,3.],"loss_W/G":[3.,1.],"probe_W":[4.,4.],
         "drop_V/V":[1.,2.],"max_drop_V":[1.,2.],"land_warnings":[1]}
    y = {"loss_W/V":[1.,1.],"loss_W/G":[2.,2.],"probe_W":[3.,3.],
         "drop_V/V":[3.,4.],"max_drop_V":[3.,4.],"land_warnings":[1]}
    assert driver.directions(x,y)["probe_W"]=="overlap"
    assert driver.directions(x,y)["max_drop_V"]=="higher"
    result=dict(baseline="input",prefer="probe_W",recommended="a",frontier=["input","a"],
                unresolved={},missing=[],records={"input":dict(samples=x,land_warnings=["R1"]),
                                                 "a":dict(samples=y,land_warnings=["R2"])})
    view=dict(baseline="input",prefer="probe_W",recommended="a",frontier_count=2,
              input=dict(probe_uW=4e6,worst_mV=2e3),
              primary=dict(choice="a",after_uW=3e6,saved_uW=1e6,worst_mV=4e3,loss="overlap",drop="higher",
                           higher_delta={"max_drop_V":2.,"drop_V/V":2.},new_land_warnings=["R2"],
                           overlap=["loss_W/G","loss_W/V","probe_W"]))
    driver._check_short(view,result)
    view["primary"]["new_land_warnings"]=[]
    with pytest.raises(ValueError,match="warnings"):
        driver._check_short(view,result)


def test_compact_avoids_specific_victim_even_at_constant_total_plate():
    def row(loss,drop,overlap,plate):
        return dict(samples={"loss_W/P":[loss],"probe_W":[loss],"drop_V/P":[drop],
                             "max_drop_V":[drop],"plate_pF/S":[4.],"land_warnings":[0],
                             "facing_pF/S/V":[plate],"facing_mm2/S/V":[overlap]},land_warnings=[],
                    facing={"S":{"V":dict(mm2=overlap,pF=plate)} if overlap else {}})
    full=dict(baseline="input",prefer="probe_W",recommended="first",frontier=["first","other"],
              unresolved={},missing=[],records=dict(input=row(3.,4.,0.,0.),first=row(1.,2.,3.,1.),
                                                     other=row(2.,3.,0.,0.)))
    costs={"facing_mm2/S/V":3.,"facing_pF/S/V":1.}
    view=dict(baseline="input",prefer="probe_W",recommended="first",frontier_count=2,
              input=dict(probe_uW=3e6,worst_mV=4e3),
              primary=dict(choice="first",after_uW=1e6,saved_uW=2e6,worst_mV=2e3,loss="lower",drop="lower",
                           higher_delta=costs,check_facing=[dict(source="S",opposite="V",change="new")]),
              alternative=dict(choice="other",after_uW=2e6,saved_uW=1e6,worst_mV=3e3,loss="lower",drop="lower",
                               avoids=sorted(costs)))
    driver._check_short(view,full)
    alert = view["primary"]["check_facing"][0]
    alert["change"]="increased"
    with pytest.raises(ValueError,match="opposing net"):
        driver._check_short(view,full)
    alert["change"]="new"
    contact=dict(by_net={"V":1},without_alternate=0)
    full["records"]["other"]["contact_limits"]=contact
    with pytest.raises(ValueError,match="contact caveat"):
        driver._check_short(view,full)
    view["contact_limits"]=dict(count=1,boards={"other":contact})
    driver._check_short(view,full)
    for record in full["records"].values():
        record["contact_limits"]=contact
    view["contact_limits"]=contact
    driver._check_short(view,full)
    view["alternative"]["avoids"].pop()
    with pytest.raises(ValueError,match="trade-off"):
        driver._check_short(view,full)


def test_replay_separates_new_or_retired_axes_from_common_changes(tmp_path):
    def record(probe,axis):
        return dict(samples={"loss_W/P":[probe],"probe_W":[probe],axis:[1.]},
                    land_warnings=[],conditional_nets=[],issues=[],missing=[])
    before,after = tmp_path/"before",tmp_path/"after"
    for folder,axis,loss in [(before,"old_metric/S",3.),(after,"facing_mm2/S/V",1.)]:
        (folder/"trials").mkdir(parents=True)
        save(folder/"trials/comparison.json",
             dict(baseline="input",frontier=["input","trial"],sign_changes={},missing=[],dominated_by={},
                  records=dict(input=record(2.,axis),trial=record(loss,axis))))
    row=driver._readouts("test",before,after,{"input":{},"trial":{}},{})
    assert row["directions"]==2
    assert row["added_axes"]==[["trial","facing_mm2/S/V","same"]]
    assert row["removed_axes"]==[["trial","old_metric/S","same"]]
    assert row["changes"]==[["trial",m,"higher","lower"] for m in ("loss_W/P","probe_W")]


def test_release_integrity_checks_wheel_contents_even_if_record_is_unchanged(tmp_path):
    from zipfile import ZipFile
    kit = tmp_path/"kit"
    host = kit/"tools/review/review_trials.py"
    host.parent.mkdir(parents=True)
    host.write_text("# compact")
    (kit/"dist").mkdir()
    module="haslam_review/review/fills.py"
    with ZipFile(kit/"dist/haslam_review-v.whl","w") as f:
        f.writestr(module,b"# expected")
    site=tmp_path/"lib/python3/site-packages"
    record=site/"haslam_review-v.dist-info/RECORD"
    record.parent.mkdir(parents=True)
    record.write_text("frozen")
    installed=site/module
    installed.parent.mkdir(parents=True)
    installed.write_bytes(b"# expected")
    plan=dict(host_sha256=sha(host),record_sha256=sha(record))
    assert driver.kit_identity(plan,kit,tmp_path/"bin/python")["package_files"]==1
    host.write_bytes(b"changed host")
    with pytest.raises(ValueError,match="host or installation"):
        driver.kit_identity(plan,kit,tmp_path/"bin/python")
    host.write_text("# compact")
    installed.write_bytes(b"# altered")
    with pytest.raises(ValueError,match="installed code"):
        driver.kit_identity(plan,kit,tmp_path/"bin/python")


def test_incomplete_fill_cannot_silently_emit_a_trial(tmp_path):
    request=dict(zone_layers=[{"status":"absent"},{"status":"saved_unverified"}])
    save(tmp_path/"next.json",dict(step="Refill the input."))
    block=driver.guidance(tmp_path,dict(status="blocked"),request)
    assert block["incomplete"]["layers"]==1
    save(tmp_path/"next.json",dict(step="Refill the new copy.",trial={"id":"x"}))
    with pytest.raises(ValueError,match="fills"):
        driver.guidance(tmp_path,dict(status="blocked"),request)


def test_direct_width_and_fill_message_follow_the_actual_first_edit():
    check=dict(centered_limit_mm=.34,blocker=dict(kind="fill",net="return"))
    trace=dict(uuid="abc",width_mm=.2,trial=check)
    width={"abc":.35}
    request=dict(guide=dict(nets={"V":dict(policy="review",tracks=[trace])}),
                 assist=dict(variants=[dict(edit=dict(tracks=width)),dict(edit={})]))
    card=dict(uuid="abc",net="V",policy="review",width_mm=.2,direct_resize_mm=.35)
    with pytest.raises(ValueError,match="fill caveat"):
        driver.width_request(card,request)
    card["refill"]=dict(net="return",fixed_fill_limit_mm=.34,action="Recheck after refill.")
    assert driver.width_request(card,request)["refill"]=="return"
    width.clear()
    with pytest.raises(ValueError,match="wrong width"):
        driver.width_request(card,request)
    card["direct_resize_mm"]=None
    with pytest.raises(ValueError,match="fill caveat"):
        driver.width_request(card,request)
    del card["refill"]
    assert driver.width_request(card,request)["requested_mm"] is None
    trace["exclusive_loss_W"]=.01
    card.update(layer="F.Cu",isolated_mohm_per_mm=2.4571,exclusive_pct_of_net=25.)
    request.update(assumptions={"copper_mm":{"F.Cu":.035}},results={"V":{"loss_W":.04}})
    assert driver.width_request(card,request)["pct_of_net"]==25.
    card["exclusive_pct_of_net"]=100.
    with pytest.raises(ValueError,match="share of rail loss"):
        driver.width_request(card,request)


def test_contacts_distinguish_a_real_backup_path_and_missing_warning():
    items=[dict(net="V",alternate_path=True),dict(net="G",alternate_path=False)]
    report=dict(results={"V":{},"G":{}},connectivity=dict(contact_limits=items))
    card=dict(contact_limits=dict(by_net={"V":1,"G":1},without_alternate=1,witness=items[1]))
    assert driver.contact_evidence(card,report)["without_alternate"]==1
    card["contact_limits"]["witness"]=items[0]
    with pytest.raises(ValueError,match="alternate path"):
        driver.contact_evidence(card,report)
    with pytest.raises(ValueError,match="missing loaded"):
        driver.contact_evidence({},report)


def test_compact_host_keeps_protected_refill_and_generator_evidence(tmp_path):
    roles=dict(preserve_nets=["G"])
    src=dict(enabled_items=1,generated_zones=0,generated_with_fill=0)
    prompt=dict(src,action="Regenerate and refill before comparing.")
    post=dict(src,generated_zones=1,generated_with_fill=1)
    save(tmp_path/"next.json",dict(trial={"id":"new"},roles=roles,teardrops=prompt,step="Check locks."))
    request=dict(zone_layers=[],assist=dict(policy=roles),teardrops=prompt)
    layers=[dict(net="G",layer="F.Cu",changes=["saved_fill"])]
    failed=dict(kind="paired",status="failed",protected_changes=dict(layers=layers))
    checked=dict(kind="parent",status="checked",native=dict(opens=0,errors={},warnings={},ignored=[],teardrops=post))
    row=dict(rows={"input":checked,"trial-01":failed},status="withheld",selected=None)
    (tmp_path/"trials").mkdir()
    regen=dict(source=src,after_refill=dict(input=post),action="Compare refilled versions only.")
    decision=dict(recommended=None,step="Keep the input.")
    save(tmp_path/"trials/result.json",dict(row,pending=["Keep the input."],teardrops=regen,
                                           next=dict(decision,teardrops={"action":"Refill"})))
    witness=dict(failed,reason="protected fill changed",protected_changes=dict(layers=layers,layer_count=1))
    compact=dict(kind="parent",status="checked",opens=0,errors={},warnings=0,ignored=0)
    view=dict(decision=decision,pending=["Keep the input."],teardrops=regen,
              trials={"input":compact,"trial-01":witness})
    save(tmp_path/"output.json",view)
    notes=driver.guidance(tmp_path,row,request,locks=(Counter(),Counter({"G":2})))
    assert notes["protected"]["layers"]==layers
    assert notes["regenerated"]["after_refill"]["input"]==post
    assert notes["locks"]["routes"]==2
    save(tmp_path/"output.json",dict(view,decision={"recommended":"trial-01"}))
    with pytest.raises(ValueError,match="--next view"):
        driver.guidance(tmp_path,row,request)
    witness["protected_changes"]["layers"]=[]
    save(tmp_path/"output.json",view)
    with pytest.raises(ValueError,match="protected copper"):
        driver.guidance(tmp_path,row,request)


def test_release_replay_rechecks_both_receipts_for_blocked_cards(tmp_path,monkeypatch):
    key,info,parent=setup_case(tmp_path,monkeypatch)
    script=tmp_path/"review_trials.py"
    script.write_bytes(b"frozen")
    before,middle,after=tmp_path/"earlier",tmp_path/"middle",tmp_path/"later"
    for out,short,version in ((before,False,"old"),(middle,True,"previous"),(after,True,"new")):
        folder=out/key
        folder.mkdir(parents=True)
        (out/"review_trials.py").write_bytes(script.read_bytes())
        save(out/"plan.json",dict(keys=[key],starts_sha256=sha(Path("starts.json")),
                                 record_sha256="record",host_sha256=sha(script),host_next=short))
        request=dict(board_sha256=sha(parent),design_sha256="parts",fill_inputs_sha256="layers",
                     loads_sha256="loads",checks_sha256="checks",solver_version=version,results={},
                     assist=dict(policy={},variants=[]),zone_layers=[{"status":"absent"}])
        save(folder/"request.json",request)
        save(folder/"next.json",dict(board_sha256=sha(parent),step="Refill the input."))
        _,fingerprint=driver.inputs(key,info)
        save(folder/"receipt.json",dict(key=key,status="blocked",selected=None,
             timing=[timing("request"),timing("next")],files=driver.evidence_files(folder),**fingerprint))
    driver.collect(before)
    driver.collect(middle)
    original=sha(before/"summary.json")
    monkeypatch.setattr(driver,"geometry",lambda *a,**k:(None,None,(Counter(),Counter())))
    result=driver.replay(before,after)
    assert result["summary"]["choices"]==1 and result["summary"]["trials"]["count"]==0
    assert result["summary"]["guidance"]["incomplete"]==[key]
    assert result["baseline_sha256"]==original and result["versions"]==[("old","new")]
    paired=driver.replay(middle,after)
    assert paired["versions"]==[("previous","new")] and paired["summary"]==result["summary"]
    assert sha(before/"summary.json")==original
    old=before/key/"receipt.json"
    save(old,dict(read(old),timing=[timing("host")]))
    with pytest.raises(ValueError,match="changed original"):
        driver.replay(before,after)


def test_native_face_bounds_separate_resolution_and_paired_changes():
    import driver8_faces as reference
    material=reference.material("",1.6)
    assert material["source"]=="assumed" and material["mm"]==pytest.approx(1.51)
    explicit=reference.material('(stackup\n(layer "dielectric 1"\n(thickness .8)(epsilon_r 4)\n)\n)',1.6)
    assert explicit==dict(source="file",mm=.8,er=4.)
    assert reference.plate(1.,explicit)==pytest.approx(.044270939064)
    def native(a,b):
        return material,[Counter({("S","G"):v}) for v in (a,b)]
    def reported(a):
        return dict(facing={"S":{"G":dict(mm2=a,pF=reference.plate(a,material))}})
    measured=dict(input=native(2.,2.1),a=native(2.01,2.11),b=native(2.,2.1))
    saved=dict(input=reported(2.),a=reported(2.01),b=reported(2.0000000001))
    pair,=reference.compare(measured,saved,"input")
    rows=pair["layouts"]
    assert rows["a"]["native_change"]=="overlap" and rows["a"]["paired_change"]=="higher"
    assert rows["b"]["change"]=="higher" and rows["b"]["paired_change"]=="same"


def test_face_sensitivity_substitutes_only_projection_and_plate():
    from driver8_face_rank import redraw
    def row(area):
        return dict(facing={"S":{"G":dict(mm2=area,pF=area/2)}},
                    samples={"area_mm2/S":[5.],"loss_W/S":[.1,.2],"overlap_mm2/S":[area],
                             "plate_pF/S":[area/2],"facing_pF/S/G":[area/2]})
    records=dict(input=row(1.),trial=row(2.))
    measurements=[dict(source="S",opposite="G",layouts={
        k:dict(native_mm2=[a],native_pF=[a/2]) for k,a in (("input",1.1),("trial",1.9))})]
    changed=redraw(records,"input",measurements,scale=0)
    assert changed["trial"]["samples"]=={"area_mm2/S":[5.],"loss_W/S":[.1,.2],
                                      "overlap_mm2/S":[1.9],"plate_pF/S":[.95]}
    tied=redraw(records,"input",measurements,ties=[("trial","S","G")])
    assert tied["trial"]==tied["input"] and records["trial"]==row(2.)
