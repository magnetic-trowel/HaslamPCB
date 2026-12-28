# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""No native editor needed to stage a single explicitly selected copper trial."""
from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path

import pytest

from haslam.review import assist
from haslam.review.__main__ import inspect
from haslam.review.dc import Snapshot
from haslam.review.stage import _source_edits, protected_zone_conflicts, stage
from test_review_dc import pad, pcb, track
from test_review_r8assist import EDGE, ID


def inputs(tmp_path):
    zone = '''(zone (net "G") (layer "B.Cu") (priority 12)
      (polygon (pts (xy -1 -1)(xy 12 -1)(xy 12 1)(xy -1 1)))
      (filled_polygon (layer "B.Cu")(pts (xy -1 -1)(xy 12 -1)(xy 12 1)(xy -1 1))))'''
    text = EDGE + pad("A",0) + pad("B",11)
    text += '(generator "literal (width 1234) (filled_polygon not_a_zone)")'
    text += track(0,11,.2)[:-1]+f'(uuid "{ID}"))' + zone
    path = pcb(tmp_path, text, "parent")
    path.with_suffix(".kicad_pro").write_bytes(b'{}\r\n')
    path.with_suffix(".kicad_dru").write_bytes(b'(version 1)\r\n')
    path.with_suffix(".kicad_prl").write_bytes(b'never copy local editor settings')
    snapshot = Snapshot(path)
    loads = {"V":{"A.1":1., "B.1":-1.}}
    report = inspect(snapshot,loads,pitch=.5,sections=True)
    report["assist"] = assist.build(snapshot,report,loads,assist.intent(snapshot,loads,{}),pitch=.5)
    return path, snapshot, json.loads(json.dumps(report))


def bind(report, edit):
    # Construct a self-consistent envelope to exercise validation in addition
    # to variant-ID mismatch detection.
    item = dict(kind="projected", edit=edit)
    item["id"] = assist._identity(report, report["assist"]["policy"], item)
    report["assist"]["variants"] = [item]
    return item["id"]


def test_preserve_parent_and_sidecars_without_stale_islands(tmp_path):
    path,s,r = inputs(tmp_path)
    originals = {p:p.read_bytes() for p in tmp_path.iterdir()}
    w = next(t for t in r["assist"]["variants"] if t["kind"]=="joint")
    first, second = tmp_path/"one", tmp_path/"two"
    second.mkdir()
    result = stage(s,r,w["id"],first)
    assert result == stage(s,r,w["id"],second)
    assert result["refilled"] is False and result["pending"]
    target = first/result["board"]
    assert result["parent_sha256"] == sha256(originals[path]).hexdigest()
    assert result["board_sha256"] == sha256(target.read_bytes()).hexdigest()
    assert set(result["files"]) == {p.name for p in first.iterdir()} == {
        "board.kicad_pcb","board.kicad_pro","board.kicad_dru"}
    assert target.with_suffix(".kicad_pro").read_bytes() == b'{}\r\n'
    assert target.with_suffix(".kicad_dru").read_bytes() == b'(version 1)\r\n'
    assert '(width 1234) (filled_polygon not_a_zone)' in target.read_text()
    out = Snapshot(target)
    assert out.board.tracks[0].width == pytest.approx(w["edit"]["tracks"][ID])
    assert out.zones["G"] == {"absent"} and s.zones["G"] == {"saved_unverified"}
    assert all(p.read_bytes() == data for p,data in originals.items())
    with pytest.raises(ValueError,match="empty"):
        stage(s,r,w["id"],first)


def test_additions_and_full_track_identifier(tmp_path):
    _,s,r = inputs(tmp_path)
    geometry = dict(tracks=[dict(net="V",start=[.5,0],end=[10,0],width=.4,layer="F.Cu")],
                    vias=[dict(net="V",at=[2,0],size=.6,drill=.3,layers=["F.Cu","B.Cu"])],
                    pours=[dict(net="V",layer="F.Cu",ring=[[0,-1],[11,-1],[11,1],[0,1]])])
    key = bind(r,dict(tracks={ID:.3},geometry=geometry))
    dst = tmp_path/"new"
    out = stage(s,r,key,dst)
    assert out["counts"] == {"tracks":1,"vias":1,"pours":1,"resize":1}
    q = Snapshot(dst/out["board"])
    assert [t.width for t in q.board.tracks] == [.3,.4]
    assert len(q.board.vias)==1 and q.board.vias[0].drill == .3
    assert not any(t.locked for t in q.board.tracks+q.board.vias)
    z = next(z for z in q.board.zones if z.net=="V")
    assert (z.connect,z.clearance,z.min_thickness,z.priority)==("solid",.5,.25,13)


def test_untrusted_request_fields_and_invalid_dimensions(tmp_path):
    _,s,r = inputs(tmp_path)
    track_edit = dict(net="V",layer="F.Cu",start=[1,0],end=[10,0],width=.4)
    bad = [dict(place={"A":[1,2,3]}),dict(reset_routes=True),dict(command="true"),
           dict(tracks={"missing":1}),dict(tracks={ID:True}),dict(tracks={ID:-.1}),
           dict(width={"G":.3}),dict(geometry={}),
           dict(geometry=dict(vias=[dict(net="V",at=[2,0],drill=.7,size=.6,layers=["F.Cu","B.Cu"])])),
           dict(geometry=dict(pours=[dict(net="V",layer="F.Cu",ring=[[0,0],[1,1],[0,1],[1,0]])]))]
    for change in (dict(net="G"),dict(layer="Edge.Cuts"),dict(width=0.),dict(end=[1,0]),
                   dict(width=2800),dict(command="true")):
        bad.append(dict(geometry=dict(tracks=[dict(track_edit,**change)])))
    for request in bad:
        with pytest.raises(ValueError):
            stage(s,r,bind(r,request),tmp_path/"forbidden")
    assert not (tmp_path/"forbidden").exists()


def test_recheck_live_parent_rules_and_permissions(tmp_path):
    path,s,r = inputs(tmp_path)
    dst = tmp_path/"forbidden"
    key = bind(r,dict(tracks={ID:.3}))
    for suffix in (".kicad_pcb",".kicad_pro",".kicad_dru"):
        src = path.with_suffix(suffix)
        initial = src.read_bytes()
        src.write_bytes(initial+b"\n")
        with pytest.raises(ValueError):
            stage(s,r,key,dst)
        src.write_bytes(initial)
    bad = deepcopy(r)
    bad["assist"]["variants"][0]["edit"]["tracks"][ID] = .4
    with pytest.raises(ValueError,match="changed"):
        stage(s,bad,key,dst)
    for role in ("preserve_nets","compact_nets"):
        bad = deepcopy(r)
        bad["assist"]["policy"][role]=["V"]
        with pytest.raises(ValueError):
            stage(s,bad,bind(bad,dict(tracks={ID:.4})),dst)
    assert not dst.exists()


def test_destination_and_sidecar_symlinks(tmp_path):
    path,s,r = inputs(tmp_path)
    candidate = tmp_path/"symlink"
    target = tmp_path/"outside"
    target.mkdir()
    try:
        candidate.symlink_to(target, target_is_directory=True)
    except OSError:
        pytest.skip("symlinks unavailable")
    key = bind(r,dict(tracks={ID:.4}))
    with pytest.raises(ValueError,match="empty"):
        stage(s,r,key,candidate)
    pro = path.with_suffix(".kicad_pro")
    original = pro.read_bytes()
    pro.unlink()
    other = tmp_path/"other"
    other.write_bytes(original)
    pro.symlink_to(other)
    with pytest.raises(ValueError,match="regular"):
        stage(s,r,key,target)
    assert not list(target.iterdir())


def test_locked_net_and_legacy_format(tmp_path):
    path,s,r = inputs(tmp_path)
    key = bind(r,dict(tracks={ID:.4}))
    dst = tmp_path/"stage"
    original = path.read_text()
    path.write_text(original.replace("20260101","20241229"))
    with pytest.raises(ValueError,match="KiCad 9"):
        stage(s,r,key,dst)
    path.write_text(original.replace("(segment","(segment (locked yes)"))
    live = Snapshot(path)
    loads = {"V":{"A.1":1.,"B.1":-1.}}
    report = inspect(live,loads,pitch=.5,sections=True)
    report["assist"] = assist.build(live,report,loads,assist.intent(live,loads,{}),pitch=.5)
    report["assist"]["policy"]["editable_nets"] = ["V"]
    forged = bind(report,dict(tracks={ID:.4}))
    with pytest.raises(ValueError,match="locked"):
        stage(live,report,forged,dst)
    assert not dst.exists()


def test_protected_planes_include_distant_refill_and_solid_clearances(tmp_path):
    # KiCad can round distant edges differently when a higher-priority zone
    # overlaps a plane's outline, even when the saved metal is clear.
    plane = '''(zone (net "G") (layer "F.Cu")
      (polygon (pts (xy -1 -1)(xy 12 -1)(xy 12 2)(xy -1 2)))
      (filled_polygon (layer "F.Cu")(pts (xy -1 1.2)(xy 12 1.2)(xy 12 2)(xy -1 2))))'''
    parts = EDGE + pad("A",0) + pad("B",11) + pad("P",9,1.6,net="G")
    parts += track(0,11,.2)[:-1]+f'(uuid "{ID}"))'
    s = Snapshot(pcb(tmp_path,parts+plane))
    loads = {"V":{"A.1":1.,"B.1":-1.}}
    r = inspect(s,loads,pitch=.5,sections=True)
    intent = assist.intent(s,loads,{"preserve_nets":["G"]})
    r["checks_sha256"] = intent["checks_sha256"]
    r["assist"] = assist.build(s,r,loads,intent,pitch=.5,automatic=False)
    locked = Snapshot(pcb(tmp_path,parts+plane.replace("(zone","(zone (locked yes)"),"locked"))
    pour = dict(net="V",layer="F.Cu",ring=[[2,.25],[4,.25],[4,.5],[2,.5]])
    unsafe = [
        dict(geometry=dict(pours=[pour])),
        dict(geometry=dict(tracks=[dict(net="V",layer="F.Cu",start=[2,0],end=[3,1.5],width=.3)])),
        dict(geometry=dict(vias=[dict(net="V",at=[4,1.4],size=.6,drill=.3,layers=["F.Cu","B.Cu"])])),
        dict(tracks={ID:2.6}),
    ]
    for edit in unsafe:
        assert protected_zone_conflicts(s,edit,["G"]) == ["G"]
        assert protected_zone_conflicts(locked,edit,[]) == ["G"]
        with pytest.raises(ValueError,match="protected fill"):
            stage(s,r,bind(r,edit),tmp_path/"forbidden")
    assert not (tmp_path/"forbidden").exists()
    assert not protected_zone_conflicts(s,dict(tracks={ID:.3}),["G"])
    assert not protected_zone_conflicts(s,dict(geometry=dict(pours=[dict(pour,layer="B.Cu")])),["G"])


def test_untrusted_variant_cannot_bypass_live_geometry_or_load_checks(tmp_path):
    _,s,r = inputs(tmp_path)
    dst = tmp_path/"forbidden"
    for request in [
        dict(tracks={ID:.1}),
        dict(geometry=dict(tracks=[dict(net="V",layer="F.Cu",start=[1,0],end=[1,20],width=.3)])),
        dict(geometry=dict(vias=[dict(net="V",at=[0,0],size=.6,drill=.3,layers=["F.Cu","B.Cu"])])),
    ]:
        with pytest.raises(ValueError):
            stage(s,r,bind(r,request),dst)
    edit = dict(tracks={ID:.25})
    for injection in [{"A.1":1},{"A.1":10**400,"B.1":-1},{"missing":1,"B.1":-1}]:
        forged = deepcopy(r)
        forged["results"]["V"]["injection_A"] = injection
        with pytest.raises(ValueError,match="loaded"):
            stage(s,forged,bind(forged,edit),dst)
    for evidence in [dict(guide={"policy":{"compact_nets":["V"]}}),
                     dict(checks={"preserve_nets":{"V":{}}})]:
        forged = dict(r,**evidence)
        with pytest.raises(ValueError,match="policy"):
            stage(s,forged,bind(forged,edit),dst)
    assert not dst.exists()
    with pytest.raises(ValueError):
        _source_edits('(kicad_pcb (generator "(version 20260101)") (version 20241229))',{})


def test_exclusive_stage_failure_rolls_back_only_own_files(tmp_path,monkeypatch):
    _,s,r = inputs(tmp_path)
    dst = tmp_path/"concurrent"
    board = dst/"board.kicad_pcb"
    original = Path.open

    def competing_writer(path, *args, **kwargs):
        if path == board and args == ("xb",):
            assert board.with_suffix(".kicad_dru").exists()
            with original(path,"xb") as stream:
                stream.write(b"concurrent writer")
        return original(path,*args,**kwargs)

    monkeypatch.setattr(Path,"open",competing_writer)
    with pytest.raises(FileExistsError):
        stage(s,r,bind(r,dict(tracks={ID:.3})),dst)
    assert list(dst.iterdir()) == [board]
    assert board.read_bytes() == b"concurrent writer"
