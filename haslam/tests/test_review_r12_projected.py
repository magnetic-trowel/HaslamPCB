# SPDX-License-Identifier: GPL-3.0-or-later
"""The original edit, its projection and a larger proposal can change different lands."""
import json
from pathlib import Path

from haslam.review import assist
from haslam.review.copper_reflow import projected, summary
from haslam.review.edit_preview import preview
from haslam.review.dc import Snapshot
from haslam.review.edit_screen import preflight
from haslam.review.exchange import handoff
from haslam.review.stage import stage
from test_review_dc import pad, pcb, track
from test_review_r8assist import EDGE, command


def sample(tmp_path):
    body = """(footprint "R_0603" (layer "F.Cu") (at 4.5 0)
      (property "Reference" "R1")
      (pad "1" smd rect (at 0 0)(size 1 .8)(layers "F.Cu")(net "V"))
      (pad "2" smd rect (at 2 0)(size 1 .8)(layers "F.Cu")(net "Z")))"""
    def stroke(a,b,net,uid):
        return track(a,b,.2,net=net)[:-1]+f'(uuid "{uid}"))'
    p=pcb(tmp_path,EDGE+body+pad("A",0)+stroke(0,4.5,"V","00000001-0000-0000-0000-000000000001")
          +pad("B",11,net="Z")+stroke(6.5,11,"Z","00000002-0000-0000-0000-000000000002"))
    rules=dict(min_track_width=.13,min_clearance=.16,min_copper_edge_clearance=.3)
    p.with_suffix(".kicad_pro").write_text(json.dumps(dict(board=dict(design_settings=dict(rules=rules)))))
    return Snapshot(p), {"V":{"A.1":.01,"R1.1":-.01},"Z":{"R1.2":.01,"B.1":-.01}}


def test_legal_single_stroke_has_its_own_balance_warning(tmp_path,capsys):
    s,loads=sample(tmp_path)
    p=Path(s.board.path)
    idea=dict(tracks={s.board.tracks[0].uuid:.95})
    before=p.read_bytes()
    screen=preflight(s,edit=idea,loads=loads)
    assert not screen["conflict_count"]
    estimated=screen["estimated_reflow"]
    assert estimated["available"] and estimated["new_flags"]==["R1"]
    assert estimated["example"]["ref"]=="R1" and estimated["changed_parts"]==1
    f,g=tmp_path/"loads.json",tmp_path/"idea.json"
    f.write_text(json.dumps(loads))
    g.write_text(json.dumps(idea))
    report=command(capsys,[str(p),"--loads",str(f),"--edit",str(g),"--assist","--pitch",".5","--refine"])
    offer=next(v for v in report["assist"]["variants"] if v["kind"]=="projected")
    assert offer["estimated_reflow"]==estimated
    compact,held=handoff(report)
    assert not held
    assert compact["choices"]["projected"]["estimated_reflow"]["new_flags"]==["R1"]
    stage(s,report,offer["id"],tmp_path/"trial")
    copy=Snapshot(tmp_path/"trial/board.kicad_pcb")
    checked=summary(assist.lands(s),assist.lands(copy))
    assert checked["new_flags"]==estimated["new_flags"] and checked["after"]==estimated["after"]
    assert p.read_bytes()==before and all(t.width==.2 for t in s.board.tracks)
    other=preview(s,dict(width={"V":.95,"Z":.95}),set(loads),policy={})["estimated_reflow"]
    assert other["available"] and not other["new_flags"]


def test_unresolved_edit_does_not_claim_assembly_clearance(tmp_path):
    s,loads=sample(tmp_path)
    r=preflight(s,edit={"tracks":{"absent":.5}},loads=loads)
    assert r["conflict_count"] and not r["estimated_reflow"]["available"]
    check=projected(s,set(),dict(complete=False))
    assert not check["available"] and "new_flags" not in check


def test_exit_cache_only_reuses_identical_windows(tmp_path):
    from haslam.route.land_balance import reuse_entries, _cache
    from haslam.review.copper_overlay import build
    s,loads=sample(tmp_path)
    child,_=build(s,dict(width={"V":.95}),set(loads))
    before,after=assist.lands(s),assist.lands(child)
    assert before!=after
    with reuse_entries():
        sampler=_cache.get()
        assert assist.lands(s)==before
        r=assist.lands(child)
        assert r==after
        assert sampler.cache_info().hits>=1
        changed=sampler.cache_info().misses
        assert changed>=3
        r["rows"][0]["pads"][0]["exits_mm"][0]=0
        with reuse_entries():
            assert assist.lands(child)==after
            assert sampler.cache_info().misses==changed
    assert _cache.get() is None and sampler.cache_info().currsize==0


def test_changed_proposal_or_stale_parent_cannot_inherit_a_clean_preview(tmp_path):
    from haslam.review import copper_overlay, edit_exposure
    from haslam.review.summary import digest
    s,loads=sample(tmp_path)
    q={"tracks":{s.board.tracks[0].uuid:.95}}
    v,cut=copper_overlay.build(s,q,set(loads))
    stale=dict(board_sha256="another",fill_inputs_sha256=digest(s.saved.inputs),lands=assist.lands(v))
    outcome=preview(s,q,set(loads),policy={"checks_sha256":digest({})},report=stale)
    assert all(not c["available"] and "parent" in c["reason"] for c in outcome.values())
    assert not edit_exposure.forecast(s,v,q,{"missing"})["available"]
    q["tracks"][s.board.tracks[0].uuid]=.4
    assert not edit_exposure.forecast(s,v,q,cut)["available"]
