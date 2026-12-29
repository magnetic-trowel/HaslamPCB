# SPDX-License-Identifier: GPL-3.0-or-later
"""A new reference location must never be an opportunity to edit copper."""
from hashlib import sha256
import json

import pytest

from haslam.board import sexpr as sx
from haslam.review import realization, silk_text
from haslam.review.__main__ import main
from haslam.review.dc import Snapshot
from test_review_dc import pcb, track
from test_review_r10layout import FRAME


def part(name,x,offset=0,*,side="F",owner="",field="",font="",angle=0,justify=""):
    return f'''(footprint "Label" (layer "{side}.Cu") (at {x} 0 {angle})
    {owner} (uuid "fp-{name}")
    (descr "Literal parentheses (property \\"Reference\\" \\"Other\\" (at 13 42))")
    (property "Reference" "{name}" (at {offset} 0 {angle}) {field}
       (layer "{side}.SilkS") (uuid "ref-{name}")
       (effects (font (size 1 1) (thickness .15) {font}) {justify}))
    (property "Value" "A" (at 0 2) (layer "{side}.SilkS")
       (effects (font (size 1 1) (thickness .15))))
    (pad "1" smd rect (at 0 0 {angle}) (size 1 1)
       (layers "{side}.Cu" "{side}.Mask") (net "V")))'''


def project(tmp_path,items,frame=FRAME):
    p = pcb(tmp_path,frame+items)
    p.with_suffix(".kicad_pro").write_text(json.dumps({
        "board":{"design_settings":{"rules":{"min_silk_clearance":.15}}}
    }))
    return p


def test_live_cli_receipt_opt_in_and_no_op(tmp_path,capsys):
    board = project(tmp_path,part("A1",-3,6)+part("B2",3,owner="(locked yes)")+track(-3,3))
    raw = board.read_bytes()
    spec = tmp_path/"spec.json"
    spec.write_text("{}")
    call = [str(board),"--legend",str(spec)]
    assert main(call)==0
    risks = json.loads(capsys.readouterr().out)
    assert any(r["rule"]=="silk_over_copper" for r in risks["before"])
    assert not risks["ready"] and not risks["staged"] and risks["moves"]==[]
    dest = tmp_path/"out"
    assert main(call+["--stage",str(dest)])==1
    assert not json.loads(capsys.readouterr().out)["staged"] and not dest.exists()
    spec.write_text('{"move":["A1"]}')
    assert main(call+["--next"])==0
    short = json.loads(capsys.readouterr().out)
    assert short["moved"]==["A1"] and not short["staged"]
    assert main(call+["--stage",str(dest)])==0
    result = json.loads(capsys.readouterr().out)
    assert result["ready"] and result["staged"] and result["refilled"] is False
    assert result["skipped"]["B2"]=="locked"
    assert result["parent_sha256"]==sha256(raw).hexdigest()
    assert board.read_bytes()==raw
    copy = dest/"board.kicad_pcb"
    assert result["board_sha256"]==short["board_sha256"]==sha256(copy.read_bytes()).hexdigest()
    assert (dest/"board.kicad_pro").read_bytes()==board.with_suffix(".kicad_pro").read_bytes()
    first = sx.parse(raw.decode("utf-8"))
    last = sx.parse(copy.read_text())
    for tree in (first,last):
        fp = sx.first(tree,"footprint")
        coordinate = sx.first(sx.first(fp,"property"),"at")
        coordinate[1:3] = ["X","Y"]
    assert first==last
    live = Snapshot(copy)
    realization.require(live.board,result["routes"])
    assert realization.context(Snapshot(board).board,{})==result["context"]
    assert not silk_text.compose(copy,{"move":["A1"]})["moves"]
    with pytest.raises(ValueError,match="empty"):
        silk_text.compose(board,{"move":"all"},destination=dest)


parametrize = pytest.mark.parametrize


@parametrize("owner,field,font,extra",[
    ("(locked yes)","","",""),("locked","","",""),("","(locked yes)","",""),
    ("","(unlocked no)","",""),("","(hide yes)","",""),("","","(face \"Private\")",""),
    ("","","(italic yes)",""),("","","",'(group "" (locked yes)(members "fp-A1"))'),
    ("","","",'(group "" (locked yes)(members "ref-A1"))'),
    ("","","",'(group "" (locked yes)(members "outer"))'
              '(group "" (uuid "outer")(members "ref-A1"))')
])
def test_locked_hidden_and_unknown_stay(tmp_path,owner,field,font,extra):
    board = project(tmp_path,part("A1",0,owner=owner,field=field,font=font)+extra)
    out = tmp_path/"out"
    result = silk_text.compose(board,{"move":"all"},out)
    assert "A1" in result["skipped"]
    assert not out.exists() and not result["moves"]


@parametrize("spec", [
    {"move":"A1"},{"move":["A1","A1"]},{"move":["unknown"]},{"move":[False]},
    {"move":True},{"rotate":True},{"move":[],"ignore_locks":True},None
])
def test_only_explicit_reference_authority(tmp_path,spec):
    path = project(tmp_path,part("A1",0))
    with pytest.raises(ValueError):
        silk_text.compose(path,spec,tmp_path/"copy")
    assert not (tmp_path/"copy").exists()


@parametrize("side,angle",[("F",0),("F",37.5),("B",90),("B",-22.5)])
def test_saved_rotation_is_not_changed(tmp_path,side,angle):
    p = project(tmp_path,part("A1",0,side=side,angle=angle,
                              justify="(justify mirror)" if side=="B" else ""))
    r = silk_text.compose(p,{"move":"all"},tmp_path/"moved")
    assert len(r["moves"])==1 and not r["after"]
    fp = sx.first(sx.parse((tmp_path/"moved/board.kicad_pcb").read_text()),"footprint")
    assert float(sx.first(sx.first(fp,"property"),"at")[3])==angle


def test_opposite_face_mask_not_a_conflict(tmp_path):
    p = project(tmp_path,part("A1",-3,6)+part("B2",3,side="B"))
    result = silk_text.compose(p,{"move":["A1"]})
    assert not any("A1" in hit["refs"] for hit in result["before"])
    assert not result["moves"]


def test_edge_and_no_room(tmp_path):
    frame = '(gr_rect (start -1 -1)(end 1 1)(stroke(width .05)(type default))(fill no)(layer "Edge.Cuts"))'
    p = project(tmp_path,part("A1",0,2),frame)
    result = silk_text.compose(p,{"move":"all"})
    assert any(r["rule"]=="silk_edge_clearance" for r in result["before"])
    assert not result["moves"] and "no unambiguous" in result["skipped"]["A1"]


@parametrize("tenting,open_",[
    ("(front yes) (back no)",False),("(front no) (back yes)",True),("front",False),("none",True)
])
def test_exposed_via_vs_tented(tmp_path,tenting,open_):
    via = f'(via (at 3 0)(size .8)(drill .4)(layers "F.Cu" "B.Cu")(net "V")(tenting {tenting}))'
    board = project(tmp_path,part("A1",-3,6)+via)
    r = silk_text.compose(board,{"move":"all"})
    assert bool(r["moves"])==open_


def test_filled_polygon_and_nonreference_artwork_preserved(tmp_path):
    fill = ('(zone (net "V")(layer "B.Cu")'
            '(polygon (pts (xy -4 -4)(xy 4 -4)(xy 0 4)))'
            '(filled_polygon(layer "B.Cu")(pts (xy -3 -3)(xy 3 -3)(xy 0 3))))')
    logo = '(gr_text "Other (at 5 6)" (at 3 0) (layer "F.SilkS")(effects(font(size 1 1))))'
    p = project(tmp_path,part("A1",-3,6)+fill+logo)
    out = tmp_path/"out"
    r = silk_text.compose(p,{"move":"all"},out)
    assert len(r["moves"])==1 and r["staged"]
    saved = (out/"board.kicad_pcb").read_text()
    assert fill in saved and logo in saved and '(property "Value" "A" (at 0 2)' in saved


def test_static_ink_vs_board_edge_does_not_authorize_moving_artwork(tmp_path):
    line = '(gr_line (start -11 3) (end 0 3) (stroke (width .2) (type default)) (layer "F.SilkS"))'
    p = project(tmp_path,part("A1",1,2)+line)
    result = silk_text.compose(p,{"move":"all"})
    assert not result["moves"] and not result["after"]
    diag = silk_text.compact(result)["other_ink"]
    assert diag["grouped"]["silk_edge_clearance"]==1
    assert diag["examples"][0]["kind"]=="stroke"


def test_placement_reports_anchor_ink_obstruction_without_moving_parts(tmp_path):
    from haslam.review.layout_search import propose
    p = project(tmp_path,part("A1",-3,6,owner="(locked yes)")+part("B2",3,2))
    s = Snapshot(p)
    plan = propose(s,dict(fixed=["A1"],requested={"B2":[3,0,0]},limit=1))
    q, = plan["alternatives"]
    assert q["kind"]=="exact" and q["place"]=={}
    risk = q["routing"]["fixed_silk"]
    assert risk["estimated_pairs"]==1
    assert risk["example"]["fixed"]=="A1" and risk["example"]["movable"]=="B2"
    assert risk["example"]["side"]=="F" and risk["example"]["ink"]=="text"
    assert risk["example"]["estimated_gap_mm"]==0
    clear = propose(s,dict(fixed=["A1"],requested={"B2":[6,0,0]},limit=1))
    assert "fixed_silk" not in clear["alternatives"][0]["routing"]


def test_live_draft_retains_the_same_fixed_ink_warning(tmp_path):
    from haslam.review import draft
    p = project(tmp_path,part("A1",-3,6,owner="(locked yes)")+part("B2",3,2))
    spec = dict(layout=dict(fixed=["A1"],requested={"B2":[3,0,0]}),
                paths=dict(traces=[["V","F.Cu",.3,"A1.1","B2.1"]]))
    result = draft.compose(p,spec,loads={},checks={})
    assert result["ready"] and result["placement"]=="exact"
    warning = result["fixed_silk"]
    assert warning["example"]["fixed"]=="A1" and warning["example"]["movable"]=="B2"
    assert warning==draft.compact(result)["fixed_silk"]


def test_original_electrical_scope_remains_verifiable(tmp_path):
    path = project(tmp_path,part("A1",-3,6)+part("B2",3,2)+track(-3,3))
    s = Snapshot(path)
    loads = {"V":{"A1.1":1,"B2.1":-1}}
    receipt = dict(routes=realization.receipt(realization.inventory(s.board)),
                   context=realization.context(s.board,dict(loads=loads)))
    out = tmp_path/"copy"
    result = silk_text.compose(path,{"move":"all"},out)
    assert result["context"]["required"]=={} and result["routes"]==receipt["routes"]
    actual = Snapshot(out/"board.kicad_pcb")
    args = dict(checks={},intent=None,film=None)
    checked = realization.verify(actual.board,receipt,loads=loads,**args)
    assert checked["inputs_matched"]==["loads"]
    with pytest.raises(ValueError,match="--loads"):
        realization.verify(actual.board,receipt,loads={},**args)


def test_writer_drift_cannot_change_a_label_silently(tmp_path,monkeypatch):
    p = project(tmp_path,part("A1",0))
    original = p.read_bytes()
    fmt = silk_text.writer.fmt
    monkeypatch.setattr(silk_text.writer,"fmt",lambda v:fmt(v+.001))
    with pytest.raises(ValueError,match="readback"):
        silk_text.compose(p,{"move":["A1"]},tmp_path/"copy")
    assert not (tmp_path/"copy").exists() and p.read_bytes()==original


def test_original_change_aborts_staging(tmp_path,monkeypatch):
    p = project(tmp_path,part("A1",0))
    before = silk_text._edit
    def concurrent(*args,**kwargs):
        result = before(*args,**kwargs)
        p.write_bytes(p.read_bytes()+b" ")
        return result
    monkeypatch.setattr(silk_text,"_edit",concurrent)
    with pytest.raises(ValueError,match="source changed"):
        silk_text.compose(p,{"move":"all"},tmp_path/"copy")
    assert not (tmp_path/"copy").exists()


def test_authorized_bold_field_retains_its_format(tmp_path):
    p = project(tmp_path,part("A1",0,font="(bold yes)"))
    out = tmp_path/"copy"
    assert silk_text.compose(p,{"move":"all"},out)["staged"]
    assert "(bold yes)" in (out/"board.kicad_pcb").read_text()


def test_paired_displacement_is_atomic_and_never_displaces_immutable_ink(tmp_path,monkeypatch):
    p = project(tmp_path,part("A1",-3)+part("B2",3))
    board = Snapshot(p).board
    marks = silk_text._walls(board)
    labels,_ = silk_text._fields(board,p.read_text(),marks)
    original = {n:r[2] for n,r in labels.items()}
    # Isolate the assignment by giving each field one legal spot,
    # initially occupied by the other. Geometry is tested separately.
    choices = {"A1":[original["B2"]],"B2":[original["A1"]]}
    def spots(row,marks,edge,gap,omitted):
        assert omitted=={r[0] for r in labels.values()}
        return choices[row[1].ref]
    monkeypatch.setattr(silk_text,"_spots",spots)
    _,assign = silk_text._allocate(set(labels),labels,marks,None,.15)
    assert assign("A1",original,False) is None
    swap = assign("A1",original,True)
    assert tuple(swap["A1"])==original["B2"] and tuple(swap["B2"])==original["A1"]
    choices["B2"] = []
    _,assign = silk_text._allocate(set(labels),labels,marks,None,.15)
    assert assign("A1",original,True) is None
    assert original=={n:r[2] for n,r in labels.items()}
