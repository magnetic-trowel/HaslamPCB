# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic receipts and additive edits. No editor, model or corpus."""
from copy import deepcopy
import json
import pytest

from continuation import classify, files, gate9, prepare, read
from haslam.review.assist import preserves_projection
from haslam.review.dc import Snapshot
from test_review_dc import pad, pcb, track
from test_review_r8assist import EDGE, ID


def save(path,obj):
    path.write_text(json.dumps(obj))


def problem(tmp_path):
    start = tmp_path/"s"
    first = tmp_path/"m1"
    start.mkdir()
    first.mkdir()
    def example(folder,width):
        metal = track(0,11,width)[:-1]+f'(uuid "{ID}"))'
        def fixed(text,i):
            return text[:-1]+f'(uuid "efe{i:05d}-abcd-1234-bcde-0123456789ab"))'
        body = fixed(EDGE,1)+fixed(pad("A",0),2)+fixed(pad("B",11),3)
        return pcb(folder,body+metal,"board")
    source = example(start,.2)
    target = example(first,.35)
    loads = {"V":{"A.1":.5,"B.1":-.5}}
    spec = dict(compact_nets=[])
    save(start/"loads.json",loads)
    save(start/"r9.json",spec)
    t, = Snapshot(source).board.tracks
    frame = dict(loads_A=loads,high_dv_dt=[],preserve_nets=[],
                 tracks=[["T1",t.net,t.layer,t.width,t.start,t.end,t.mid,t.locked]])
    save(start/"geometry.json",frame)
    raw = dict(tracks={ID[:8]:.35})
    save(first/"request.json",raw)
    save(first/"shown.json",dict(tracks={"T1":.35}))
    stamps = files(target)
    proof = gate9.gate(source,target,raw,editable=list(loads),
        source_sha256=files(source)[".kicad_pcb"],saved_sha256=stamps[".kicad_pcb"])
    assert proof["eligible"],proof.get("issues")
    # Exercise receipt handling with synthetic metadata. This is deliberately
    # not a design rule or native save test.
    native = dict(clear=True,errors=[],opens=0,warnings=0,versions=[stamps])
    save(first/"outcome.json",dict(native=native,files=stamps,fidelity=proof,selected="candidate"))
    return start,first


def test_current_revision_is_common_to_both_authors_and_stale_files_fall_back(tmp_path):
    start,first = problem(tmp_path)
    destination = tmp_path/"next"
    result = prepare(start,first,destination)
    updated = files(first/"board.kicad_pcb")[".kicad_pcb"]
    assert result["branch_input"]==dict(model=updated,reviewer=updated)
    assert read(destination/"geometry.json")["tracks"][0][3]==.35
    assert read(destination/"trackids.json")=={"T1":ID[:8]}
    assert result["retain"]=="saved_first"
    assert all(q["lineage"]=="augmentation_of_saved" for q in result["alternatives"])
    assert any(q["staged"] for q in result["alternatives"])
    (first/"board.kicad_pro").write_text("{}")
    stale = prepare(start,first,tmp_path/"stale")
    assert stale["parent"]["status"]=="missing_or_stale_evidence"
    assert stale["retain"]=="original_input"
    assert all(q["lineage"]=="automatic_control" for q in stale["alternatives"])
    assert read(tmp_path/"stale"/"geometry.json")["tracks"][0][3]==.2


def test_never_resubmit_an_unchanged_rejected_request(tmp_path):
    start,first = problem(tmp_path)
    path = first/"outcome.json"
    status = read(path)
    status["selected"] = "input"
    status["native"].update(clear=False,errors=["clearance"])
    save(path,status)
    result = prepare(start,first,tmp_path/"recovery")
    assert result["parent"]["status"]=="native_rejected"
    rows = result["alternatives"]
    assert any(not r["staged"] and "known native failure" in r["reason"] for r in rows)
    assert any(r["staged"] and r["lineage"]=="automatic_control" for r in rows)
    save(first/"shown.json",dict(tracks={"T1":.45}))
    with pytest.raises(ValueError,match="aliases"):
        prepare(start,first,tmp_path/"wrong")


def test_hybrid_requires_a_real_superset_and_exact_parent_link():
    from haslam.review.summary import digest
    t = dict(net="V",layer="F.Cu",start=[1,0],end=[2,0],width=.25)
    idea = dict(geometry=dict(tracks=[t,t]),tracks={"X":.3})
    child = deepcopy(idea)
    child["tracks"]["Y"] = .5
    entry = dict(kind="transfer",designer_edit=True,edit=child,parent_edit_sha256=digest(idea))
    assert preserves_projection(idea,child)
    assert classify(entry,idea,{},False)=="augmentation_of_projection"
    assert classify(dict(entry,parent_edit_sha256="?"),idea,{},False)=="partial_derivation"
    child["geometry"]["tracks"].pop()
    assert not preserves_projection(idea,child)
    assert classify(entry,idea,{},False)=="partial_derivation"
    assert classify(dict(kind="pulse",corridors_from_edit=True,edit=child),idea,{},False)=="partial_derivation"
