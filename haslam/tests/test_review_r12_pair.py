# SPDX-License-Identifier: GPL-3.0-or-later
"""Direct comparison must retain competing objectives, evidence gaps and saved files."""
import json

import pytest

from haslam.review import charge,portfolio
from haslam.review.__main__ import main
from haslam.review.contrast import contrasts
from haslam.review.dc import Snapshot
from haslam.review.pair import review
from haslam.review.summary import digest
from test_review_dc import pad,pcb,track

LOADS={"V":{"J1.1":1,"J2.1":-1}}
SOURCES={"sources":[dict(net="V",victims=["S"])]}


def example(tmp_path):
    def layout(name,w,y):
        return pcb(tmp_path,pad("J1",0)+pad("J2",6)+track(0,6,w=w)
                   +pad("A",0,y,net="S")+pad("B",6,y,net="S")
                   +track(0,6,y=y,net="S"),name)
    return layout("old",.3,6),layout("new",.8,1.6)


def test_direct_reuses_matched_data_but_withholds_a_nomination(tmp_path,capsys):
    old,new=example(tmp_path)
    spec=dict(boards=dict(before=str(old),after=str(new)),baseline="before",loads=LOADS)
    before=old.read_bytes(),new.read_bytes()
    src,loads,menu=[tmp_path/(n+".json") for n in ("charge","loads","menu")]
    for p,v in zip((src,loads,menu),(SOURCES,LOADS,spec)):
        p.write_text(json.dumps(v))
    args=[str(new),"--before",str(old),"--loads",str(loads),"--charge",str(src),"--tradeoffs","--refine"]
    assert main(args)==0
    data=json.loads(capsys.readouterr().out)
    assert data["schema"]=="haslam.review.pair/1"
    assert data["recommended"] is None and data["status"]=="screen_only"
    assert data["native"]=="unchecked" and data["order"]==["before","after"]
    assert data["terminal_changes"]["count"]==0 and not data["holds"]
    independent=contrasts(portfolio.load(menu,refine=True))
    assert data["measurements"]==independent["measurements"]
    assert data["vs_input"]["dc_uW"]=={"lower":["after"]}
    held=data["charge"]["sources"]["V"]["axes"]["victim_pF/S"]
    reference=charge.run(Snapshot(new),SOURCES,before=Snapshot(old),shift=True)
    detail=reference["tests"]["V"]["axes"]["victim_pF/S"]
    assert held["direction"]==detail["direction"]=="higher"
    assert held["ranges"]==[[detail[k][edge] for edge in ("low","high")] for k in ("before","after")]
    assert before==(old.read_bytes(),new.read_bytes())
    src.write_text("null")
    with pytest.raises(SystemExit):
        main(args)
    with pytest.raises(SystemExit):
        main(args+["--two-pad"])


def test_missing_receiver_is_not_a_win(tmp_path):
    old,new=example(tmp_path)
    with pytest.raises(ValueError,match="outline"):
        review(new,old,LOADS,pitch="auto")
    for board in (new,old):
        board.write_text(board.read_text().strip()[:-1]+
             '(gr_rect (start -1 -1)(end 8 8)(stroke (width .05)(type solid))(fill no)(layer "Edge.Cuts")))')
    result=review(new,old,LOADS,pitch="auto",sources={"sources":[dict(net="absent")]})
    assert result["holds"]["charge"]["source/absent"] and result["status"]=="held"
    assert result["recommended"] is None
    assert result["requested_mm"][0]==result["pitch_plan"]["first_mm"]


def test_shared_fills_checked_for_inline_and_manifest(tmp_path):
    base=pad("J1",0)+pad("J2",11)+'''
        (zone (net "V") (layer "F.Cu")
          (polygon (pts (xy 0 -2)(xy 11 -2)(xy 11 2)(xy 0 2)))
          (filled_polygon (layer "F.Cu") (pts (xy 0 -.5)(xy 11 -.5)(xy 11 .5)(xy 0 .5))))'''
    p=pcb(tmp_path,base,"first")
    q=pcb(tmp_path,base+track(1,10,.2,.65,net="other"),"new")
    spec=dict(boards={"before":p.name,"after":q.name},baseline="before",loads=LOADS)
    menu=tmp_path/"comparison.json"
    menu.write_text(json.dumps(spec))
    assert "refill_required" in portfolio.load(menu)["unresolved"]["after"]
    test=review(q,p,LOADS)
    assert test["holds"]["fill"]=={"before":[],"after":["V"]}
    row=Snapshot(q)
    record=dict(board_sha256=row.saved.board_sha256,refilled=True,producer="test",
                fill_inputs_sha256=digest(row.saved.inputs))
    checked=review(q,p,LOADS,refill=record)
    assert "fill" not in checked["holds"]
    assert checked["refill_evidence"]["after"]["producer"]=="test"
    assert checked["native"]=="unchecked" and checked["recommended"] is None
    with pytest.raises(ValueError,match="refill"):
        review(p,q,LOADS,refill=record)


def test_unrouted_copy_is_held(tmp_path):
    old,_=example(tmp_path)
    new=pcb(tmp_path,pad("J1",0)+pad("J2",6)+pad("A",0,6,net="S")+pad("B",6,6,net="S")+
            track(0,6,y=6,net="S"),"open")
    data=review(new,old,LOADS,sources=SOURCES)
    assert data["holds"]["terminal_changes"] and data["holds"]["paired"]["after"]
    assert data["holds"]["charge"]["after"]
    assert data["recommended"] is None
