# SPDX-License-Identifier: GPL-3.0-or-later
"""The public transfer trial uses one model draft, two distinct retries, and five menus."""
import json
import random

import pytest

import ledger as L
import public_ledger as P
from test_layout_ledger import receipt, reseal, save, usage


def synthetic(tmp_path):
    origin,retry,coach,first,second,votes,data = [tmp_path/x for x in
        ("origin","literal","hybrid","one","two","votes","fixture")]
    key = "opaque-93"
    data.mkdir()
    source = data/"start.kicad_pcb"
    source.write_bytes(b"blank")
    policy = dict(literal=["raw","retry"],hybrid=["fit","coach"],deterministic=["auto"],
                  router_s=150,rounds=2,pitch_mm=.5)
    save(origin/"frozen.json",dict(protocol=policy,wheel="8"*64,
                                   cases={"opaque":dict(files={source.name:L.sha(source)},seeds=[93])}))
    poses = {}
    for i,folder in enumerate((origin,retry,coach),1):
        work = folder/"jobs"/key
        identity = save(work/"problem.json",{"secret":"do not publish"})
        pose = poses[folder] = {"A":[i,0,90]}
        saved = save(work/"pose.json",dict(requested=pose))
        save(work/"session.json",dict(pose=saved,usage=usage(),duration=i))
        meta = dict(board="opaque",seed=93,pcb=L.sha(source),data=str(data),identity=identity)
        if i!=1:
            meta["previous"] = save(work/"previous.json",dict(requested=poses[origin]))
        save(folder/"inputs.json",{key:meta})
    paths = {}
    for n in P.NAMES:
        tag = "refit" if n=="coach" else n
        parent = second if tag in L.SECOND else first
        directory = paths[n] = parent/key/L.SECOND.get(tag,tag)
        pose = poses[retry if n=="retry" else coach if n=="coach" else origin]
        receipt(tag,directory,data,meta,pose,"measured")
        if n not in ("raw","retry"):
            save(directory/"request.json",dict(seed=93,requested={} if n=="auto" else pose))
        result = L.read(directory/"result.json")
        result.update(budget_s=150,name="opaque",seed=93)
        save(directory/"result.json",result)
    jobs,picks,audit = {},{},[]
    for arm,(assisted,options) in P.TRIALS.items():
        job = "rank-"+L.sha256((key+arm).encode()).hexdigest()[:16]
        common = dict(board="opaque",seed=93,arm=arm,stage="layout",assisted=assisted,data=str(data))
        choices = sorted(options)
        random.Random("blind10/"+key).shuffle(choices)
        entry = jobs[job] = dict(common,options={},failures={})
        vote = picks[key+"-"+arm] = dict(choice=choices[0],eligible=len(choices),failures={})
        if len(choices)>1:
            entry["prompt"] = "a"*64
            vote.update(usage=usage(),answer="d"*64,seconds=5)
        for index,n in enumerate(choices):
            board = paths[n]/"board.kicad_pcb"
            files = L.files(board)
            entry["options"][chr(65+index)] = dict(strategy=n,files=files,file=str(board),
                           measured=L.sha(paths[n]/"result.json"))
            audit.append(dict(common,id=n,file=str(board),files=files,chosen=index==0,pcb_sha256=L.sha(board)))
    for name,value in (("picks",picks),("private",jobs),("audit",audit),("digests",{})):
        save(votes/(name+".json"),value)
    reseal(votes)
    return origin,retry,coach,first,second,votes


def test_each_menu_pays_for_its_own_feedback(tmp_path):
    result = P.build(*synthetic(tmp_path))
    assert str(tmp_path) not in json.dumps(result)
    arms = result["arms"]
    assert arms["literal"]["total_s"]==22
    assert arms["literalview"]["total_s"]==28
    assert arms["hybrid"]["total_s"]==29
    assert arms["hybridblind"]["total_s"]==26
    assert arms["deterministic"]["model"]["sessions"]==0
    assert result["unique"]["model"]["sessions"]==7
    assert result["unique"]["native_executions"]==5
    assert result["unique"]["instrumented_s"]==76


def test_public_ledger_rejects_false_route_credit(tmp_path):
    source = synthetic(tmp_path)
    file = source[3]/"opaque-93"/"fit"/"result.json"
    save(file,dict(L.read(file),shared_trial_sha256="f"*64,attempted=False,shared_stages=['route']))
    with pytest.raises(ValueError,match="route credit"):
        P.build(*source)


def test_unavailable_reservation_must_be_unrouted_and_charged(tmp_path):
    folder = tmp_path/"fit"
    extra = tmp_path/"reservation-unavailable"
    spec = tmp_path/"request.json"
    order = dict(opens=["failed_net"],route_sensitive=["failed_net"])
    save(spec,order)
    save(extra/"reserve.json",order)
    save(extra/"lanes.json",{"reservations":[]})
    values = dict(seed=1,source_files={},pose_sha256="c"*64,review_inputs_sha256="a"*64)
    save(folder/"result.json",dict(values,stages={"route":{}},attempted=True))
    attempt = dict(values,reservation_count=0,total_s=2,status="no reservation",attempted=False,
                   stages={"reserve":dict(wall_s=1,user_s=.1,system_s=.2,peak_rss_KiB=300)})
    save(extra/"result.json",attempt)
    row = dict(trial_s=5,stages={})
    P.reservation(folder,row,spec)
    assert row["trial_s"]==7 and row["stages"]["unavailable_reserve"]["wall_s"]==1
    save(extra/"result.json",dict(attempt,attempted=True))
    with pytest.raises(ValueError,match="fallback"):
        P.reservation(folder,row,spec)


def test_canonical_route_is_an_offer_without_a_second_execution(tmp_path):
    source = synthetic(tmp_path)
    meta = L.read(source[0]/"inputs.json")["opaque-93"]
    work = source[3]/"opaque-93"
    old,new = work/"raw",work/"fit"
    for folder in (old,new):
        (folder/"placed.kicad_pcb").write_bytes(b"same canonical input")
        (folder/"board.kicad_pcb").write_bytes(b"same routed output")
    independent = new/"independent_placed.kicad_pcb"
    independent.write_bytes(b"independent requested pose")
    obs = L.read(old/"result.json")
    obs.update(sha256=L.sha(old/"board.kicad_pcb"),placed_sha256=L.sha(old/"placed.kicad_pcb"))
    peer = save(old/"result.json",obs)
    alt = L.read(new/"result.json")
    alt.update(sha256=obs["sha256"],placed_sha256=obs["placed_sha256"],attempted=False,
               shared_trial_sha256=peer,shared_arm="raw",shared_s=7.,executed_s=3.,
               independent_placed_sha256=L.sha(independent),
               shared_stages=["preflight","route","refill","drc","measure"])
    save(new/"result.json",alt)
    params = dict(time_s=150,rounds=2,pitch_mm=.5)
    row = L.slot(new,"fit",meta,{"A":[1,0,90]},params,allow_shared=True)
    P.share(new,row,{peer:(old,"raw")})
    assert row["attempted"] and row["shared_with"]=="raw" and row["shared_s"]==7.
    with pytest.raises(ValueError,match="unexpected shared"):
        L.slot(new,"fit",meta,{"A":[1,0,90]},params)
