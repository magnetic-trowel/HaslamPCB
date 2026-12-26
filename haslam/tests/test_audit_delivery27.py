# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent receipt-auditor counterexamples. No route generation or KiCad."""
import json
from pathlib import Path

import pytest


@ pytest.fixture
def audit(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2]/"tools/research/converter"))
    import audit_delivery27
    return audit_delivery27


def test_promotion_separates_host_preference(audit):
    raw=dict(clean=True,front=["incumbent","child"],representative="incumbent")
    pop=dict(raw,members=[])
    audit.check_promotion(raw,pop,{})
    choice=dict(tag="incumbent")
    pop["preference"]=choice
    audit.check_promotion(raw,pop,dict(preference=choice))
    with pytest.raises(ValueError,match="missing host preference"):
        audit.check_promotion(raw,pop,{})
    with pytest.raises(ValueError,match="invalid tie-break"):
        audit.check_promotion(raw,pop,dict(preference=dict(tag="child")))
    with pytest.raises(ValueError,match="promotion mismatch"):
        audit.check_promotion(raw,dict(pop,front=["incumbent"]),dict(preference=choice))


def sample():
    # B is better on risk and worse on power. Neither can eliminate the other.
    scores={"A":{"loss.copper":1.,"risk":2.},"B":{"loss.copper":2.,"risk":1.}}
    return dict(samples={k:[v,v] for k,v in scores.items()},refined=scores,confirmed=scores,
                bounds={k:{a:[x,x] for a,x in v.items()} for k,v in scores.items()},
                shifted={},phase_checks={},unstable=[],front=["A","B"],eliminated_by={},
                representative="A",selection={"balanced":"A","retained":2})


def test_shifted_supply_error_blocks_removal_even_when_pickup_converges(audit):
    from haslam.stage.promotion import reliable
    def point(x):
        return {"pickup.peak":0., "supply.peak":x}
    rows={"a":[point(1),point(1)],"b":[point(2),point(2)]}
    base=lambda k: rows[k][0]
    r=reliable(rows,base,base,phase_probe=lambda k,p:point(3) if k=="a" and p==(.5,0) else base(k))
    r.update(samples=rows,representative="b",selection={"balanced":"b","retained":2})
    pop=json.loads(json.dumps(r))
    assert pop["phase_checks"]["a"]["escaped"]==["supply.peak"]
    assert pop["unstable"]==["a"] and audit.frontier(pop,set(rows))==["a","b"]
    pop["phase_checks"]["a"]["samples"][0]["supply.peak"]=1.
    with pytest.raises(ValueError,match="phase escapes"):
        audit.frontier(pop,set(rows))


def test_switching_loss_holdout_cannot_silently_disappear(audit):
    from haslam.stage.promotion import reliable
    rows={"a":[{"loss.swnode":1.}]*2,"b":[{"loss.swnode":2.}]*2}
    r=reliable(rows,lambda k:rows[k][0],lambda k:{"loss.swnode":3.} if k=="a" else rows[k][0])
    assert set(r["front"])==set(rows) and r["unstable"]==["a"]
    pop=json.loads(json.dumps(dict(r,samples=rows)))
    assert audit.envelope(pop,"a")[1]
    pop["monitored_axes"]=[]
    with pytest.raises(ValueError,match="holdout coverage"):
        audit.envelope(pop,"a")


def test_no_loss_of_tradeoff(audit):
    result=sample()
    assert audit.frontier(result,{"A","B"})==["A","B"]
    result["front"].pop()
    with pytest.raises(ValueError,match="lost or extra"):
        audit.frontier(result,{"A","B"})
    result["eliminated_by"]["B"]=["A"]
    with pytest.raises(ValueError,match="invalid removal"):
        audit.frontier(result,{"A","B"})


def test_stable_witness_required(audit):
    result=sample()
    result["confirmed"]["A"]["risk"]=1.
    result["bounds"]["A"]["risk"]=[1.,1.]
    result.update(front=["A"],eliminated_by={"B":["A"]})
    result["selection"]["retained"]=1
    assert audit.frontier(result,{"A","B"})==["A"]
    result["confirmed"]=dict(result["confirmed"])
    del result["confirmed"]["B"]
    with pytest.raises(ValueError,match="invalid removal"):
        audit.frontier(result,{"A","B"})


@ pytest.mark.parametrize("bad",["absent","nan","box","unstable","axis"])
def test_corrupt_field_evidence(audit,bad):
    result=sample()
    if bad=="absent":
        del result["samples"]["B"]
    elif bad=="box":
        result["bounds"]["A"]["risk"][1]=0.2
    elif bad=="unstable":
        result["unstable"]=["A"]
    elif bad=="axis":
        result["samples"]["A"][0]={"loss.copper":1.}
    else:
        result["confirmed"]["A"]["risk"]=float("nan")
    with pytest.raises(ValueError):
        audit.frontier(result,{"A","B"})


def test_instability_cannot_be_promoted_by_rewriting_both_tie_breaks(audit):
    row=dict(front=["incumbent","child"],representative="child",
             confirmed={"incumbent":{},"child":{}},unstable=["child"],
             preference={"tag":"incumbent"})
    delivery={"preference":row["preference"]}
    audit.check_preference(row,delivery)
    row["preference"]["tag"]="child"
    with pytest.raises(ValueError,match="unsupported numerical promotion"):
        audit.check_preference(row,delivery)


def test_false_complete_coverage(audit):
    receipt=dict(schema="haslam.physics/1",complete=True,missing=[],
                 plan=dict(required=[["hotloop","cell:c"]],diagnostic=False),
                 observed={"hotloop/cell:c":1})
    assert audit.coverage(receipt,["c"])
    with pytest.raises(ValueError,match="missing specialist"):
        audit.coverage(receipt,["c","extra"])
    receipt["observed"]={}
    with pytest.raises(ValueError,match="unobserved model"):
        audit.coverage(receipt,["c"])


def test_delivery_cross_checks_two_leg_ownership(audit,tmp_path,monkeypatch):
    """A complete module flag cannot override different or aliased switching legs."""
    from haslam.stage import dispatch
    def write(path,data):
        path.parent.mkdir(parents=True,exist_ok=True)
        path.write_text(json.dumps(data))
    member=tmp_path/"incumbent"
    run=tmp_path/"layout"
    source=tmp_path/"in.kicad_pcb"
    source.write_text("source")
    for path in (member/"out.kicad_pcb",run/"test.kicad_pcb"):
        write(path,"output")
    expected=audit.digest(run/"test.kicad_pcb")
    item=dict(tag="incumbent",output=expected,input=audit.digest(source),axes={},retained=True,
              selected={"converter":"offer.json"},mechanical={"clear":True},opens=0,errors=[])
    for name in ("member","fitness"):
        write(member/(name+".json"),item)
    legs=["input","output"]
    cell=dict(cell="converter",topology="buck_boost_4switch",selected="offer.json",
              geometry=dict(retained=True),used=True,required=True,study=dict(complete=True),
              leg_ids=legs)
    write(run/"eval/modules.json",dict(complete=True,output_sha256=expected,input_sha256=item["input"],
          offers=str(run/"offers"),cells=[cell]))
    write(run/"work/restarts/report.json",dict(stage={}))
    for path in (member/"check.json",run/"eval/drc.json"):
        write(path,dict(unconnected_items=[],violations=[]))
    write(run/"eval/width.json",dict(fail=[],warn=[]))
    write(run/"eval/tombstone.json",dict(warnings=[]))
    monkeypatch.setattr(dispatch,"audit",lambda *args:dict(complete=True,mechanics=dict(clear=True),
                                                          pads_match=True,cells=[cell]))
    def check(ids):
        for folder in (member,run):
            write(folder/"offers/offer.json",dict(source=dict(leg_ids=ids)))
        return audit.check_member(tmp_path,run,item,source,expected,False,"test.kicad_pcb")
    assert check(legs)["physical_loops"]=={"converter":legs}
    with pytest.raises(ValueError,match="physical loop"):
        check(["input","other"])
    for ids in (["input","input"],["input"]):
        cell["leg_ids"]=ids
        with pytest.raises(ValueError,match="physical loop"):
            check(ids)


def test_missing_member_and_wrong_bytes(audit,tmp_path):
    delivery=dict(count=1,attempted=["p0"],rejected={},runs={"incumbent":"run"},
                  certified={"incumbent":"digest"})
    progress=dict(members=[dict(tag="incumbent",input="x",output="bad",selected={}),dict(tag="p0")])
    with pytest.raises(ValueError,match="missing delivered"):
        audit.inventory(delivery,progress)
    delivery["rejected"]={"p0":"failed"}
    assert audit.inventory(delivery,progress)=={"incumbent"}
    inc=tmp_path/"incumbent"
    inc.mkdir()
    (inc/"member.json").write_text(json.dumps(progress["members"][0]))
    (inc/"out.kicad_pcb").write_text("different board")
    with pytest.raises(ValueError,match="changed raw"):
        audit.attempt_integrity(tmp_path,progress,delivery)


def test_uuid_agnostic_repeat_still_catches_geometry(audit,tmp_path):
    file=tmp_path/"a.kicad_pcb"
    file.write_text("(kicad_pcb (via (at 1 2) (uuid xyz)) (segment (width 0.2)))")
    original=audit.geometry_id(file)
    file.write_text("(kicad_pcb (segment (width 0.2)) (via (at 1 2) (uuid abc)))")
    assert original==audit.geometry_id(file)
    file.write_text("(kicad_pcb (segment (width 0.2)) (via (at 1 3) (uuid abc)))")
    assert original!=audit.geometry_id(file)
