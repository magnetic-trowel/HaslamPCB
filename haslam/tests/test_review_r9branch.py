# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later

"""Width and path replay on an unnamed, synthetic two-layer switch branch."""
from copy import deepcopy
import json

import pytest

from haslam.review import assist,branch_path,branch_vias,branch_width
from haslam.review.__main__ import inspect
from haslam.review.dc import Snapshot
from haslam.review.stage import _source_edits,stage
from haslam.review.summary import digest
from test_review_dc import pad,pcb,track
from test_review_r8assist import EDGE


cases = pytest.mark.parametrize


def scene(tmp_path,extra="",*,parallel=False,width=True):
    def route(text,n):
        return text[:-1]+f'(uuid "abc{n:05d}-abcd-1234-bcde-0123456789ab"))'
    def via(x):
        return f'(via (at {x} 0)(size .7)(drill .3)(layers "F.Cu" "B.Cu")(net "V"))'
    objects = EDGE+pad("A",0)+pad("B",11)
    objects += route(track(0,2,.2),1)+route(track(2,9,.2,layer="B.Cu"),2)
    objects += route(track(9,11,.2),3)+route(via(2),4)+route(via(9),5)
    objects += pad("C",0,3,net="Z")+pad("D",11,3,net="Z")+route(track(0,11,.2,y=3,net="Z"),6)
    path = pcb(tmp_path,objects+extra)
    settings = dict(min_track_width=.13,min_clearance=.16,min_copper_edge_clearance=.3)
    path.with_suffix(".kicad_pro").write_text(json.dumps(
        dict(board=dict(design_settings=dict(rules=settings)))))
    s = Snapshot(path)
    loads = {"V":{"A.1":1.,"B.1":-1.},"Z":{"C.1":-1.,"D.1":1.}}
    node = dict(drive="main",explore_width=width,explore_path=True,explore_vias=parallel,
                observations=dict(victims=[],followers=[]))
    checks = dict(compact_nets=["V"],switching=dict(nodes={"V":node}))
    policy = assist.intent(s,loads,checks)
    policy.update(editable_nets=sorted(loads))
    report = inspect(s,loads,pitch=.5)
    report["checks_sha256"] = policy["checks_sha256"]
    report["checks"] = dict(compact_nets={"V":dict(compact=True)},
        switching={"V":dict(request=node,operating="run",corners=dict(run=dict(legs=[])))},
        loops={"main":{"drive":{"legs":[
            dict(source="C.1",sink="D.1",net="Z")]}}})
    report["assist"] = dict(schema="haslam.review.assist/1",policy=policy,variants=[],pending=[])
    return s,report,policy


def stage_trial(s,report,item,destination):
    item = deepcopy(item)
    item["edit"] = item.pop("request")
    item["id"] = assist._identity(report,report["assist"]["policy"],item)
    report["assist"]["variants"] = [item]
    return stage(s,report,item["id"],destination)


@cases("module",[branch_path,branch_width])
def test_replay_and_idempotence(tmp_path,module):
    s,r,p = scene(tmp_path)
    variant, = module.propose(s,r,p)
    first = stage_trial(s,r,variant,tmp_path/"one")
    assert first == stage_trial(s,r,variant,tmp_path/"two")
    saved = Snapshot(tmp_path/"one"/"board.kicad_pcb")
    assert not first["refilled"] and len(s.board.vias)==2
    assert len(saved.board.vias)==(0 if module is branch_path else 2)
    foreign = lambda b:[t.to_dict() for t in b.tracks if t.net=="Z"]
    assert foreign(saved.board)==foreign(s.board)
    for net,row in r["results"].items():
        check = saved.solve(net,row["injection_A"],pitch=.5)
        assert "error" not in check
        if net=="V":
            assert check["loss_W"]<row["loss_W"]


@cases("width",[True,False])
def test_authorized_crossings_are_independent_and_both_share_current(tmp_path,width):
    s,r,policy = scene(tmp_path,parallel=True,width=width)
    options = list(branch_vias.proposed(s,r,policy))
    assert len(options)==2
    assert len(s.board.vias)==2
    assert [len(item["request"]["geometry"]["vias"]) for item in options]==[2,4]
    original = r["results"]["V"]
    for i,trial in enumerate(options):
        assert bool(trial["request"]["tracks"]) == width
        # Recheck exact persisted geometry. No new proposal is authorized
        # by simply recalculating the ID on a modified request.
        saved = tmp_path/str(i)
        stage_trial(s,r,trial,saved)
        child = Snapshot(saved/"board.kicad_pcb")
        result = child.solve("V",original["injection_A"],pitch=.25)
        assert len(result["vias"]) == 4+2*i
        assert max(abs(v[3]) for v in result["vias"]) < 1.
        assert sum(v[4] for v in result["vias"]) < sum(v[4] for v in original["vias"])
        altered = deepcopy(trial)
        altered["request"]["geometry"]["vias"][0]["at"][1] += .001
        with pytest.raises(ValueError,match="unverified switch transition"):
            stage_trial(s,r,altered,tmp_path/"bad")
    policy.pop("branch_vias_sha256")
    assert list(branch_vias.proposed(s,r,policy))==[]


def test_via_opt_in_does_not_override_locks_or_protected_copper(tmp_path):
    s,r,p = scene(tmp_path)
    assert not list(branch_vias.proposed(s,r,p))
    node = r["checks"]["switching"]["V"]["request"]
    node["explore_vias"] = True
    p["branch_vias_sha256"] = digest({"V":node})
    p["preserve_nets"] = ["V"]
    assert not list(branch_vias.proposed(s,r,p))
    p["preserve_nets"] = []
    s.board.vias[0].locked = True
    assert not list(branch_vias.proposed(s,r,p))


@cases("module",[branch_path,branch_width])
@cases("case",["opt_out","policy","net_lock","preserve","inferred","ambiguous"])
def test_guarded_authority(tmp_path,module,case):
    s,r,p = scene(tmp_path)
    key = "explore_path" if module is branch_path else "explore_width"
    node = r["checks"]["switching"]["V"]["request"]
    if case=="opt_out":
        node[key] = False
    elif case=="policy":
        node[key] = 1
    elif case=="net_lock":
        s.board.vias[0].locked = True
    elif case=="preserve":
        p["preserve_nets"] = ["V"]
    elif case=="inferred":
        p["compact_declared"] = False
    elif case=="ambiguous":
        s.pads["V"].append(s.pads["V"][0])
    try:
        assert not list(module.propose(s,r,p))
    except ValueError as err:
        assert "authorization" in str(err)


@cases("bad",["source","delete","coordinates","kind","add","via","extra","metadata"])
def test_cannot_stage_modified_path_even_with_valid_envelope(tmp_path,bad):
    s,r,p = scene(tmp_path)
    trial, = branch_path.propose(s,r,p)
    edit = trial["request"]
    if bad=="source":
        trial["branch"]["original_sha256"] = "0"*64
    elif bad=="delete":
        edit["remove"].popitem()
    elif bad=="coordinates":
        edit["geometry"]["tracks"][0]["end"][0] += .01
    elif bad=="kind":
        trial["kind"] = "joint"
    elif bad=="add":
        edit["remove"][s.board.tracks[-1].uuid] = "segment"
    elif bad=="via":
        edit["geometry"]["vias"].append({})
    elif bad=="extra":
        edit["width"] = {"Z":.25}
    elif bad=="metadata":
        trial["branch"]["pins"].reverse()
    dst = tmp_path/"rejected"
    with pytest.raises(ValueError):
        stage_trial(s,r,trial,dst)
    assert not dst.exists()


def test_paired_width_requires_exact_compact_map(tmp_path):
    s,r,p = scene(tmp_path)
    trial, = branch_width.propose(s,r,p)
    trial["kind"] = "branch-paired"
    targets = trial["request"]["tracks"]
    first = next(iter(targets))
    targets[s.board.tracks[-1].uuid] = .3
    assert stage_trial(s,r,trial,tmp_path/"ok")["counts"]["resize"]==len(targets)
    for k,v in [(first,.4),(first[:8],.3)]:
        bad = deepcopy(trial)
        bad["request"]["tracks"][k] = v
        with pytest.raises(ValueError):
            stage_trial(s,r,bad,tmp_path/"rejected")


def test_removal_only_direct_children_and_no_locked_or_duplicate_objects():
    text = '(kicad_pcb (version 20260101) (footprint "f" (pad "1" (uuid "u")))%s)'
    for obj in ('','(via (uuid "u"))','(segment (locked yes)(uuid "u"))',
                '(segment (uuid "u"))(segment (uuid "u"))'):
        with pytest.raises(ValueError):
            _source_edits(text%obj,{},{"u":"segment"})
