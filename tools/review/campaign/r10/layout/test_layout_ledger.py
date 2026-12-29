# SPDX-License-Identifier: GPL-3.0-or-later
"""Small fixture with native rejections and shared retry feedback. No CAD required."""
import json
import random

import pytest

import ledger as tool


def save(p,obj):
    p.parent.mkdir(parents=True,exist_ok=True)
    p.write_text(json.dumps(obj,sort_keys=True),encoding="utf-8")
    return tool.sha(p)


def usage():
    return dict(input_tokens=20,cached_input_tokens=5,output_tokens=3,reasoning_output_tokens=2)


def receipt(label, path, data, meta, pose, status):
    path.mkdir(parents=True)
    start=data/"start.kicad_pcb"
    (path/start.name).write_bytes(start.read_bytes())
    arm=tool.SECOND.get(label,label)
    if arm=="raw":
        save(path/"decision.json",dict(place=pose))
    else:
        save(path/"request.json",dict(requested={} if label=="auto" else pose,seed=1))
    r=dict(name="b",seed=1,arm=arm,status=status,budget_s=95,rounds=2,pitch=.5,total_s=10.,
           source_intact=True,start_sha256=meta["pcb"],source_files=tool.files(start),
           attempted=status not in ("no candidate","placement DRC"), review_inputs_sha256="a"*64)
    def chip(measure):
        return dict(wall_s=3 if measure else 1,user_s=.4,system_s=.1,peak_rss_KiB=900 if measure else 500)
    def native(fname,errors,n):
        items=[dict(type=k,severity="error") for k in errors]
        save(path/fname,dict(violations=items,unconnected_items=[{}]*n))
    stages=r["stages"]={"place" if arm=="raw" else "layout":chip(False)}
    if status!="no candidate":
        stages["preflight"]=chip(False)
        r.update(pre_errors={"overlap":1} if status=="placement DRC" else {}, pre_opens=7)
        native("preflight.json",r["pre_errors"],7)
    if r["attempted"]:
        for stage in ("route","drc","refill"):
            stages[stage]=chip(False)
        board=path/"board.kicad_pcb"
        board.write_bytes(label.encode())
        r.update(sha256=tool.sha(board),opens=int(status=="DRC"),
                 errors={"clearance":1} if status=="DRC" else {})
        native("drc.json",r["errors"],r["opens"])
        if status!="DRC":
            stages["measure"]=chip(True)
            r["issues"]=["missing"] if status=="unresolved" else []
    save(path/"result.json",r)


def reseal(folder):
    assets=("picks.json","private.json","audit.json","digests.json")
    save(folder/"seal.json",{f:tool.sha(folder/f) for f in assets})


def sample(root):
    origin,retry,first,second,bundle,data=[root/n for n in ("origin","retry","one","two","vote","data")]
    data.mkdir()
    start=data/"start.kicad_pcb"
    start.write_bytes(b"start")
    key="b-1"
    trials={"native":[False,["raw","retry"]],"fitted":[True,["fit","refit"]],
            "judge":[False,["fit","refit"]],"auto":[True,["auto"]],
            "aligned":[True,["fit","aligned"]],"guided":[True,["fit","guided"]]}
    save(origin/"frozen.json",dict(cases={"b":dict(files={"start.kicad_pcb":tool.sha(start)},seeds=[1])},
         wheel="e"*64,trials=trials,parameters=dict(time_s=95,rounds=2,pitch_mm=.5,finish=False,reuse=False)))
    for folder,x in [(origin,2),(retry,3)]:
        q=folder/"jobs"/key
        identity=save(q/"problem.json",{"private":"never-publish"})
        pose=save(q/"pose.json",dict(requested={"C":[x,1,0]}))
        save(q/"session.json",dict(pose=pose,usage=usage(),duration=x))
        meta=dict(board="b",seed=1,data=str(data),identity=identity,pcb=tool.sha(start))
        if folder==retry:
            meta["previous"]=save(q/"previous.json",dict(requested={"C":[2,1,0]},
                                  native=dict(after_routing=True,errors=0,opens=0)))
        save(folder/"inputs.json",{key:meta})
    outcomes=dict(retry="placement DRC",aligned="no candidate",guided="DRC",auto="unresolved")
    paths={}
    for n in tool.SLOTS:
        target=second if n in tool.SECOND else first
        paths[n]=target/key/tool.SECOND.get(n,n)
        receipt(n,paths[n],data,meta,{"C":[3 if target==second else 2,1,0]},outcomes.get(n,"measured"))
    jobs,picks,audit={},{},[]
    for arm,(assist,slots) in trials.items():
        job="rank-"+tool.sha256((key+arm).encode()).hexdigest()[:16]
        label=key+"-"+arm
        failures={n:outcomes[n] for n in slots if outcomes.get(n) in ("no candidate","DRC","placement DRC")}
        names=sorted(set(slots)-failures.keys())
        random.Random("blind10/"+key).shuffle(names)
        common=dict(board="b",seed=1,data=str(data),stage="layout",arm=arm,assisted=assist)
        note=picks[label]=dict(eligible=len(names),choice=names[0],failures=failures)
        item=jobs[job]=dict(**common,failures=failures,options={})
        if len(names)>1:
            item["prompt"]="f"*64
            note.update(seconds=4,usage=usage(),answer="1"*64)
        for i,name in enumerate(names):
            b=paths[name]/"board.kicad_pcb"
            files=tool.files(b)
            item["options"][chr(65+i)]=dict(strategy=name,file=str(b),files=files,
                                             measured=tool.sha(paths[name]/"result.json"))
            audit.append(dict(common,id=name,file=str(b),files=files,chosen=i==0,pcb_sha256=tool.sha(b)))
    for n,m in (("private",jobs),("picks",picks),("audit",audit),("digests",{})):
        save(bundle/(n+".json"),m)
    reseal(bundle)
    return origin,retry,first,second,[bundle]


def test_public_ledger_counts_shared_work_without_double_billing(tmp_path):
    d=tool.build(*sample(tmp_path))
    assert "never-publish" not in json.dumps(d) and str(tmp_path) not in json.dumps(d)
    assert d["unique"]["physical"]["slots"]==7 and d["unique"]["model"]["sessions"]==4
    native=d["arms"]["native"]
    assert native["total_s"]==22 and native["instrumented_total_s"]==25
    assert native["model"]["input_tokens"]==40 and native["model"]["cached_input_tokens"]==10
    assert native["opportunities"]["placement_errors"]=={"overlap":1}
    assert native["workflow"]["peak_rss_KiB"]==500 and native["instrumented"]["peak_rss_KiB"]==900
    fit,judge=d["arms"]["fitted"],d["arms"]["judge"]
    assert fit["additional_slots"]==judge["additional_slots"]==1
    assert fit["additional_cost"]["wall_s"]==7
    assert fit["total_s"]==36 and judge["total_s"]==30
    assert fit["instrumented_total_s"]==judge["instrumented_total_s"]==39
    assert fit["model"]["sessions"]==3 and fit["selector_cost"]["output_tokens"]==3
    assert d["arms"]["auto"]["model"]["sessions"]==0
    assert d["slots"]["auto"]["statuses"]=={"unresolved":1}
    assert d["slots"]["guided"]["boards_with_opens"]==1
    assert d["slots"]["guided"]["native_errors"]=={"clearance":1}
    assert d["slots"]["aligned"]["route_attempts"]==0


def test_stale_votes_labels_and_project_identity_are_rejected(tmp_path):
    origin,retry,first,second,folders=sample(tmp_path)
    def run(groups=folders):
        return tool.build(origin,retry,first,second,groups)
    with pytest.raises(ValueError,match="collision"):
        run(folders+folders)
    ballot=folders[0]/"picks.json"
    original=ballot.read_bytes()
    data=tool.read(ballot)
    data["b-1-native"]["choice"]="retry"
    save(ballot,data)
    with pytest.raises(ValueError,match="changed ballot"):
        run()
    reseal(folders[0])
    with pytest.raises(ValueError,match="singleton"):
        run()
    ballot.write_bytes(original)
    reseal(folders[0])
    (first/"b-1"/"fit"/"board.kicad_pro").write_text("changed")
    with pytest.raises(ValueError,match="saved board"):
        run()


def test_input_and_token_controls(tmp_path):
    with pytest.raises(ValueError,match="subsets"):
        tool.card(1,dict(usage(),cached_input_tokens=30))
    origin,retry,first,second,folders=sample(tmp_path)
    (retry/"jobs"/"b-1"/"previous.json").write_text("{}")
    with pytest.raises(ValueError,match="feedback parent"):
        tool.build(origin,retry,first,second,folders)



def test_official_audit_must_match_all_offers_including_unchosen(tmp_path):
    args=sample(tmp_path)
    entries=tool.read(args[-1][0]/"audit.json")
    combined=tmp_path/"all.json"
    save(combined,list(reversed(entries)))
    report=tool.build(*args,audit=combined)
    assert report["audit_sha256"]==tool.sha(combined)
    assert report["slots"]["auto"]["incomplete_checks"]=={"other":1}
    save(combined,[r for r in entries if r["chosen"]])
    with pytest.raises(ValueError,match="combined"):
        tool.build(*args,audit=combined)
