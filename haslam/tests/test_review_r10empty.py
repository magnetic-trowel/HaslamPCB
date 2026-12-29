# SPDX-License-Identifier: GPL-3.0-or-later
"""No automatic inference from absent copper, even in a reused process."""
import json

import pytest

from haslam.review.__main__ import main
from haslam.review.dc import Snapshot
from haslam.review.portfolio import load
from haslam.review.session import Session
from haslam.review.summary import digest
from test_review_dc import pad, pcb, track

LOAD={"J1.1":1.,"J2.1":-1.}
ZONE='(zone (net "V") (layer "B.Cu") (uuid "abcf1234-abcd-1234-bcde-0123456789ab"))'


def board(tmp_path,extra=""):
    return pcb(tmp_path,pad("J1",0)+pad("J2",11)+track(0,11)+ZONE+extra)


def receipt(source):
    z,=source.saved.layers
    return dict(producer="test editor",refilled=True,
                board_sha256=source.saved.board_sha256,fill_inputs_sha256=digest(source.saved.inputs),
                empty_zone_layers=[dict(id=z.zone,net=z.net,layer=z.layer)])


def test_missing_empty_and_edited_are_distinct(tmp_path):
    p=board(tmp_path)
    session=Session()
    s=session.snapshot(p)
    evidence=receipt(s)
    refilled=s.with_refill(evidence)
    record=evidence.pop("empty_zone_layers")
    assert "error" in s.with_refill(evidence).solve("V",LOAD)
    assert "error" in session.snapshot(p).solve("V",LOAD)
    assert not refilled.fills["V"].get("B.Cu")
    assert refilled.refill_evidence["empty_zone_layers"]==record
    assert refilled.solve("V",LOAD)["loss_W"]==pytest.approx(1.72e-5*10/(.5*.035),rel=1e-6)
    for invalid in ([],record*2,[dict(record[0],net="GND")],[dict(record[0],layer="F.Cu")],
                    [dict(record[0],id="different")],[dict(record[0],id=[])],False):
        with pytest.raises(ValueError):
            s.with_refill(dict(evidence,empty_zone_layers=invalid))
    p.with_suffix(".kicad_dru").write_text("(version 1)")
    with pytest.raises(ValueError,match="exact fill inputs"):
        session.snapshot(p).with_refill(dict(evidence,empty_zone_layers=record))


def test_assignment_cannot_hide_an_invalid_or_filled_layer(tmp_path):
    for extra in (ZONE,ZONE.replace("B.Cu","F.Cu").replace("abcf1234","1234abcd")):
        s=Snapshot(board(tmp_path,extra))
        one=receipt(Snapshot(board(tmp_path)))
        with pytest.raises(ValueError,match="unique absent"):
            s.with_refill(dict(one,board_sha256=s.saved.board_sha256,fill_inputs_sha256=digest(s.saved.inputs)))
    p=board(tmp_path)
    r=receipt(Snapshot(p))
    p.write_text(p.read_text().replace(ZONE,ZONE[:-1]+'(filled_polygon (layer "B.Cu")(pts '
                                      '(xy 0 0)(xy 2 0)(xy 2 3)(xy 0 3))))'))
    filled=Snapshot(p)
    assert filled.saved.layers[0].polygons
    with pytest.raises(ValueError,match="unique absent"):
        filled.with_refill(dict(r,board_sha256=filled.saved.board_sha256,fill_inputs_sha256=digest(filled.saved.inputs)))


def test_cli_and_portfolio_keep_assumptions_local(tmp_path,capsys):
    p=board(tmp_path)
    e=receipt(Snapshot(p))
    r=tmp_path/"refill.json"
    r.write_text(json.dumps(e))
    l=tmp_path/"loads.json"
    l.write_text(json.dumps({"V":LOAD}))
    assert main([str(p),"--loads",str(l),"--refill-record",str(r)])==0
    report=json.loads(capsys.readouterr().out)
    assert report["refill_evidence"]["empty_zone_layers"]==e["empty_zone_layers"]
    assert report["results"]["V"]["loss_W"]>0
    proposal=tmp_path/"portfolio.json"
    data=dict(boards=dict(a=p.name,b=p.name),baseline="a",loads={"V":LOAD},pitch_mm=.5,
              refill_records={"a":e})
    proposal.write_text(json.dumps(data))
    view=load(proposal)
    assert view["records"]["a"]["refill_evidence"]==report["refill_evidence"]
    assert "a" not in view["unresolved"] and "b" in view["unresolved"]
    assert "refill_evidence" not in view["records"]["b"]
    data["refill_records"]["misnamed"]=e
    proposal.write_text(json.dumps(data))
    with pytest.raises(ValueError,match="refill records"):
        load(proposal)
