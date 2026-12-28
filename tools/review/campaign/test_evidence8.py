# SPDX-License-Identifier: GPL-3.0-or-later
"""Controls for selection, billing, verification and independent comparison."""
from pathlib import Path
import json
from hashlib import sha256

import pytest

from fixtures8 import save
import grade8
import handoff8
import outcomes8
import runtime8
import selection_audit8
import usage8
import workflow8


def test_native_match_binds_all_settings_but_schematic_bookkeeping(tmp_path):
    from native_match8 import same_rules
    from driver8 import files
    a,b=(tmp_path/k/"board.kicad_pcb" for k in ("input","checked"))
    project={"schematic":{"top_level_sheets":[{"name":"s"}]},"board":{"design_settings":{"rules":{}}}}
    for path in (a,b):
        path.parent.mkdir()
        path.touch()
        save(path.with_suffix(".kicad_pro"),project)
    before=files(a)
    project["schematic"]["top_level_sheets"]=[]
    save(b.with_suffix(".kicad_pro"),project)
    assert same_rules(a,b,before)
    project["board"]["design_settings"]["rules"]["min_clearance"]=.01
    save(b.with_suffix(".kicad_pro"),project)
    assert not same_rules(a,b,before)
    save(a.with_suffix(".kicad_pro"),project)
    assert not same_rules(a,b,before)


def test_no_pruning_on_overlapping_ranges_or_missing_axes():
    rows={"a":{"w":[3,1],"d":[1,1]},"b":{"w":[2,2],"d":[1,1]},
          "c":{"w":[4,4],"d":[2,2]},"trade":{"w":[5,4],"d":[.5,.5]}}
    axes=("w","d")
    assert selection_audit8.frontier(rows,axes,point=False)==["a","b","trade"]
    assert selection_audit8.frontier(rows,axes,point=True)==["a","trade"]
    with pytest.raises(ValueError):
        selection_audit8.frontier(rows,("w","missing"),point=True)
    assert outcomes8.sense([1,2],[2,3])=="overlap"
    assert outcomes8.sense([],[5,6])=="unavailable"
    assert outcomes8.sense([float("nan")],[1,2])=="unavailable"


def test_unique_attempts_and_projected_cost(tmp_path,monkeypatch):
    monkeypatch.chdir(tmp_path)
    key="demo"
    save(Path("starts.json"), {key:dict(group="confirmation",source="checks/old")})
    out=Path("starts")/key/"shipped"
    out.mkdir(parents=True)
    arms={"auto":"same","balanced":"same","projected":"fit","distribution":"start"}
    save(out/"dispatch.json",{k:dict(branch=v) for k,v in arms.items()})
    assert grade8.issued(key,"fit","shipped")
    assert not grade8.issued(key,"unissued","shipped")
    assert grade8.issued(key,"unissued","fitted") is None
    for name in ("ordinary","same","fit"):
        p=Path("live")/key/name
        p.mkdir(parents=True)
        save(p/"outcome.json",dict(editor_s=3,cost=dict(input_tokens=101,output_tokens=35,model_s=8)))
    names=("ordinary",*("release-"+n for n in arms))
    aliases,sources=workflow8.paths(key,names)
    def entry(w):
        return dict(record=dict(samples={"probe_W":[w,w]},issues=[],missing=[],signature="demo"),elapsed_s=.2)
    # Failed expensive idea stays billed. Two names for one native attempt count once.
    saved={"start":entry(2.),"ordinary":{"editor_issue":"DRC"},"fit":entry(.7),"same":entry(.6)}
    decision=workflow8.select(key,names,aliases,sources,saved)
    assert decision["branch"]=="same" and decision["failed"]==["ordinary"]
    assert decision["cost"]["input_tokens"]==101 and decision["cost"]["model_s"]==8
    assert decision["cost"]["review_s"]==pytest.approx(.6) and decision["cost"]["editor_s"]==9
    assert decision["unavailable"]==["release-distribution"]
    assert len(decision["attempts"])==3
    save(Path("starts.json"), {key:dict(group="external",source="local")})
    with pytest.raises(ValueError,match="external"):
        workflow8.paths(key,names)


def test_scoring_keeps_failed_draft_and_unavailable_human(monkeypatch):
    baseline=dict(raw=dict(clean=True,status="done"),sample=dict(probe_W=[2.,2.]),failure="")
    unavailable=dict(raw=dict(clean=False,status="done"),sample={},failure="rejected")
    missing=dict(raw={},sample={},failure="editor")
    data={"start":baseline,"human":unavailable,"bad":missing}
    monkeypatch.setattr(outcomes8,"load",lambda key,k:data[k])
    monkeypatch.setattr(outcomes8,"score",lambda a,b:{} if b is unavailable else {"probe_W":"same samples"})
    r=outcomes8.row("demo-1","bad","bad",record=dict(board="demo",seed=1,group="transfer"),primary=baseline)
    assert not r["eligible"] and not r["feasible"] and r["complete"]
    assert r["kept_input"] and r["saved_pct"]==0
    assert "eligible_saved_pct" not in r and r["human_probe_W"]=="unavailable"
    assert outcomes8.summarize([r])["kept_input"]==1
    baseline["raw"]["status"]="dc"
    assert not outcomes8.row("demo-1","bad","bad",record=dict(board="demo",seed=1,group="transfer"),
                             primary=baseline)["complete"]


def test_handoff_precision_and_family_weighting():
    assert handoff8.numeric(0,0) and not handoff8.numeric(False,0)
    assert handoff8.numeric(.01235,.0123456) and not handoff8.numeric(.0123,.0123456)
    assert handoff8.numeric(None,None) and not handoff8.numeric(0,None)
    assert not handoff8.numeric(float("inf"),1.)
    # Family with three seeds counts equally to family with one.
    r=outcomes8.interval([("a",1),("a",1),("a",1),("b",3)],samples=1000)
    assert r["mean"]==2 and r["boards"]==2


def test_installed_parity_requires_complete_source_and_variant_bytes(tmp_path):
    before,after=tmp_path/"a",tmp_path/"b"
    req=dict(assist=dict(policy={},variants=[dict(kind="auto",edit="A")]))
    for folder in (before,after):
        d=folder/"auto"
        d.mkdir(parents=True)
        (d/"board.kicad_pcb").write_bytes(b"board")
        save(folder/"run.json",dict(auto=dict(id="a",staged=True)))
        save(folder/"request.json",req)
    assert runtime8.parity(before,after)==1
    (after/"auto"/"board.kicad_pro").write_bytes(b"new rule")
    with pytest.raises(ValueError,match="staged"):
        runtime8.parity(before,after)
    save(after/"request.json",dict(req,loads_sha256="different"))
    with pytest.raises(ValueError,match="loads_sha256"):
        runtime8.parity(before,after)


def test_receipts_reject_edited_prompts_tools_and_reused_sessions(tmp_path):
    job="draft-seed-option"
    q=tmp_path/"queue"
    (q/job).mkdir(parents=True)
    p=q/(job+".1.in")
    p.write_bytes(b"blind")
    save(tmp_path/"manifest.json",[job])
    save(tmp_path/"digests.json",{job:sha256(p.read_bytes()).hexdigest()})
    (q/job/"thread").write_text("unique")
    usage=dict(input_tokens=100,output_tokens=23,cached_input_tokens=40,reasoning_output_tokens=10)
    save(q/(job+".1.json"),dict(text="decision",duration=1.,usage=usage))
    events=[dict(type="thread.started",thread_id="unique"),
            dict(type="item.completed",item=dict(type="agent_message",text="decision")),
            dict(type="turn.completed",usage=usage)]
    log=q/(job+".1.log")
    log.write_text("\n".join(json.dumps(e) for e in events))
    seen=set()
    r,=usage8.collect(tmp_path,seen)
    assert r["tokens"]==123 and r["noncached_tokens"]==83
    with pytest.raises(ValueError,match="repeated"):
        list(usage8.collect(tmp_path,seen))
    with log.open("a") as f:
        f.write("\n"+json.dumps(dict(type="item.started",item=dict(type="command_execution"))))
    with pytest.raises(ValueError,match="tool"):
        list(usage8.collect(tmp_path,set()))
    p.write_bytes(b"leak")
    with pytest.raises(ValueError,match="prompt"):
        list(usage8.collect(tmp_path,set()))
