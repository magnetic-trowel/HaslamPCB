# SPDX-License-Identifier: GPL-3.0-or-later
from copy import deepcopy
from dataclasses import replace

import pytest

from haslam.review import assist, checks, compact_width, sketch
from haslam.review.__main__ import inspect
from haslam.review.dc import Snapshot
from haslam.review.stage import stage
from haslam.review.summary import digest
from test_review_r9branch import scene,stage_trial

cases = pytest.mark.parametrize


def ready(tmp_path):
    s,r,_ = scene(tmp_path)
    loads = {n:v["injection_A"] for n,v in r["results"].items()}
    r["results"] = inspect(s,loads,pitch=.5,tracks=True)["results"]
    control = dict(compact_nets=["V"],compact_widths=["V"])
    p = assist.intent(s,loads,control)
    p["editable_nets"] = sorted(loads)
    r["checks_sha256"] = digest(control)
    r["checks"] = checks.analyze(s,control,.5,False,results=r["results"])
    r["assist"]["policy"] = p
    return s,r,p,loads


def test_width_opt_in_stages_exactly_only_on_active_loaded_branches(tmp_path):
    s,r,p,loads = ready(tmp_path)
    r["assist"] = assist.build(s,r,loads,p,pitch=.5,edit=dict(width={"V":.4}))
    options = assist.options(r)
    records = [v for v in options["trials"] if v["kind"]=="compact-width"]
    assert {v["profile"] for v in records}=={"terminal","requested","intermediate"}
    assert all(v["compact_additions"]==["V"] for v in records)
    assert options["copper_choices"]["compact_widths"]["available"]
    assert "unknown" in records[0]["scope"]
    assert any(o["purpose"]=="width opportunity" for o in options["planned_tests"])
    for i,v in enumerate(records):
        assert v["estimated_compact_added_mm2"]["V"]>0
        out = tmp_path/f"s{i}"
        receipt = stage(s,r,v["id"],out)
        assert receipt["counts"]=={"resize":3}
        saved = Snapshot(out/"board.kicad_pcb")
        assert len(saved.board.tracks)==4 and len(saved.board.vias)==2
        assert all(t.width==.2 for t in saved.board.tracks if t.net=="Z")
        assert all(t.width>.2 for t in saved.board.tracks if t.net=="V")
        if v["profile"]=="requested":
            assert all(t.width==.4 for t in saved.board.tracks if t.net=="V")
        solved = saved.solve("V",loads["V"],pitch=.5)
        assert solved["loss_W"]<r["results"]["V"]["loss_W"]


def test_cannot_substitute_new_shapes_width_or_eligibility_even_after_rehash(tmp_path):
    s,r,p,_ = ready(tmp_path)
    original = next(compact_width.propose(s,r,p,{}))
    altered = deepcopy(original)
    widths = altered["request"]["tracks"]
    widths[next(iter(widths))] -= .02
    with pytest.raises(ValueError, match="approved compact path"):
        stage_trial(s,r,altered,tmp_path/"reject1")
    altered = deepcopy(original)
    altered["request"]["geometry"] = {"vias":[]}
    with pytest.raises(ValueError, match="approved compact path"):
        stage_trial(s,r,altered,tmp_path/"reject2")
    p.pop("compact_widths_sha256")
    assert not list(compact_width.propose(s,r,p,{}))
    with pytest.raises(ValueError, match="approved compact path"):
        stage_trial(s,r,original,tmp_path/"reject3")
    assert not list(tmp_path.glob("reject*"))


@cases("nets,protected", [(["V","V"],[]),([],[]),(["Z"],[]),(["V"],["V"]),("V",[])])
def test_only_authorize_explicit_distinct_editable_compact_nets(nets,protected):
    with pytest.raises(ValueError,match="compact_widths"):
        checks.roles(dict(compact_nets=["V"],compact_widths=nets,preserve_nets=protected))


def test_joint_compact_trades_keep_the_whole_projection(tmp_path):
    s,r,p,loads = ready(tmp_path)
    r["assist"] = assist.build(s,r,loads,p,pitch=.5,edit=dict(width={"V":.4,"Z":.32}))
    options = assist.options(r)
    record = next(o for o in options["trials"] if o["kind"]=="compact-extension")
    assert record["relation"]=="preserves_projection"
    assert any(o["purpose"]=="combined width" for o in options["planned_tests"])
    trial = tmp_path/"extended"
    saved = stage(s,r,record["id"],trial)
    assert saved["counts"]=={"resize":4}
    result = Snapshot(trial/"board.kicad_pcb")
    assert {t.net:t.width for t in result.board.tracks}=={"V":.4,"Z":.32}
    r["assist"]["variants"] = [x for x in r["assist"]["variants"] if x["kind"]!="projected"]
    with pytest.raises(ValueError,match="verified projection"):
        stage(s,r,record["id"],tmp_path/"bad")


def test_width_cap_leaves_room_for_the_staged_annulus_and_hole(tmp_path):
    from collections import defaultdict
    from haslam.board.model import Via
    from haslam.review.stage import _screen,via_width_limit
    s,_,_,_ = ready(tmp_path)
    t = next(t for t in s.board.tracks if t.layer=="B.Cu")
    v = Via("","Z",5.,1.,.7,.3,list(s.z))
    cap = via_width_limit(s.board,t,v)
    assert t.width<cap<2*(1.-.35-.16)
    assert via_width_limit(s.board,t,replace(v,net=t.net))==float("inf")
    _screen(s,{t.uuid:cap},defaultdict(list,vias=[v]),set())
    with pytest.raises(ValueError,match="via clearance"):
        _screen(s,{t.uuid:2*(1.-.35-.16)},defaultdict(list,vias=[v]),set())


def test_duplicate_padless_art_is_anchored_without_relabeling_copper(tmp_path):
    s,_,_,_ = ready(tmp_path)
    f = s.board.footprints[0]
    duplicates = [replace(f,ref="G***",pads=[],x=float(i),uuid=f"private{i}") for i in range(2)]
    s.board.footprints.extend(duplicates)
    g = sketch.brief(s)
    artwork = [v for k,v in g["parts"].items() if k.startswith("fixed-art-")]
    assert len(artwork)==2 and all(row["fixed"] is not None for row in artwork)
    assert "private" not in str(g)
    assert s.board.footprints[-1].ref=="G***"
    s.board.footprints.append(replace(f,uuid="another"))
    with pytest.raises(ValueError,match="assign unique"):
        sketch.brief(s)
