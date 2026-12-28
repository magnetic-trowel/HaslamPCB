# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Exercise the optional composition against the same immutable source."""
import json

import pytest
import shapely as sh

from haslam.review import distribute, guarded, reinforce
from haslam.review.__main__ import inspect
from haslam.review.dc import Snapshot
from test_review_dc import pad, pcb, track
from test_review_r8distribute import FLOW, PAIR


def wire(a, b, number, *, y=0, net="V", layer="F.Cu", lock=False):
    flag = "(locked yes)" if lock else ""
    return track(a,b,.2,y,layer,net)[:-1]+f'{flag}(uuid "{number:08x}-abcd-1234-bcde-0123456789ab"))'


def proposals(s, loads, **kw):
    r = inspect(s,loads,pitch=.5,sections=True)
    d = distribute.propose(s,loads,**kw)
    g = guarded.propose(s,loads,trials=d["trials"],**kw)
    result = reinforce.propose(s,loads,report=r,trials=g["trials"] + d["trials"],**kw)
    json.dumps(result, allow_nan=False)
    return result["trials"]


def test_composition_preserves_input(tmp_path):
    src = pcb(tmp_path,pad("A",0)+pad("B",10)+wire(0,10,1))
    before = src.read_bytes()
    board = Snapshot(src)
    load = {"V":{"A.1":2.5,"B.1":-2.5}}
    parent = board.solve("V",load["V"],pitch=.5)
    trials = proposals(board,load)
    assert trials and len(trials) <= 3
    for t in trials:
        assert sum(t["estimated_delta_W"].values()) < 0
        watts = parent["loss_W"] + t["estimated_delta_W"]["V"]
        assert t["estimated_drop_V"] == {"V":pytest.approx(watts/2.5)}
        assert t["estimated_compact_added_mm2"] == {}
        assert t["edit"]["tracks"][board.board.tracks[0].uuid] > .2
        assert t["edit"]["geometry"]["pours"]
    assert board.board.tracks[0].width == .2 and not board.fills
    assert src.read_bytes() == before
    assert not proposals(board,FLOW,fixed=["V"])
    locked = Snapshot(pcb(tmp_path,pad("A",0)+pad("B",10)+wire(0,10,1,lock=True),"locked"))
    assert not proposals(locked,FLOW)
    with pytest.raises(ValueError):
        reinforce.propose(board,FLOW,report={},trials=[])


def test_a_parallel_via_has_access_on_both_faces(tmp_path,monkeypatch):
    parts = pad("A",0)+pad("B",10,layer="B.Cu")+wire(0,5,1)+wire(5,10,2,layer="B.Cu")
    parts += '''(via (at 5 0)(size 0.6)(drill 0.3)(layers "F.Cu" "B.Cu")(net "V")
                     (uuid "00000003-abcd-1234-bcde-0123456789ab"))'''
    snap = Snapshot(pcb(tmp_path,parts))
    spaces = []
    space = reinforce.Space

    def observe(view):
        if len(view.board.vias)>1:
            for layer in view.z:
                assert len(view._plated[layer]) == len(view.board.vias)
                assert view._plated[layer] is not snap._plated[layer]
            spaces.append(view)
        return space(view)

    monkeypatch.setattr(reinforce,"Space",observe)
    trials = proposals(snap,FLOW)
    assert trials
    trial = next(t for t in trials if t["edit"]["geometry"]["vias"])
    geom = trial["edit"]["geometry"]
    new, = geom["vias"]
    assert new["layers"] == ["F.Cu","B.Cu"]
    assert sh.Point(new["at"]).distance(sh.Point(5,0)) > .6
    assert any(t["end"] == new["at"] for t in geom["tracks"])
    for layer in snap.z:
        coverage = [sh.LineString([t.start,t.end]).buffer(trial["edit"]["tracks"].get(t.uuid,t.width)/2)
                    for t in snap.board.tracks if t.layer == layer]
        coverage += [sh.LineString([t["start"],t["end"]]).buffer(t["width"]/2)
                     for t in geom["tracks"] if t["layer"] == layer]
        assert sh.union_all(coverage).covers(sh.Point(new["at"]))
    assert spaces and len(snap.board.vias) == 1
    assert all(len(snap._plated[layer]) == 1 for layer in snap.z)


def test_balanced_alternative_holds_both_land_entries_and_switch(tmp_path):
    parts = pad("A",0)+pad("B",12)+wire(0,3,1)+wire(3,12,2)
    parts += pad("C",0,5,net="G")+pad("D",12,5,net="G")+wire(0,12,3,net="G",y=5)
    parts += '''(footprint "R_0603" (layer "F.Cu")(at 1 0)(property "Reference" "R1")
      (pad "1" smd rect (at 0 0)(size 1 1)(layers "F.Cu")(net "V"))
      (pad "2" smd rect (at 0 2)(size 1 1)(layers "F.Cu")(net "S")))'''
    snap = Snapshot(pcb(tmp_path,parts))
    options = proposals(snap,PAIR,compact=["G"])
    trial = next(t for t in options if t["kind"]=="balanced")
    assert "G" not in trial["nets"]
    assert trial["estimated_compact_added_mm2"] == {"G":0.}
    assert all(set(t["estimated_drop_V"]) == set(t["nets"]) for t in options)
    skipped = {t.uuid for t in snap.board.tracks if t.net=="G" or t.start==(0.,0.)}
    assert not skipped.intersection(trial["edit"].get("tracks", {}))
    land = next(g for k,g,_ in snap.pads["V"] if k=="R1.1")
    for p in trial["edit"]["geometry"]["pours"]:
        assert p["net"]=="V" and sh.Polygon(p["ring"]).distance(land) >= .25


def test_price_only_loaded_editable_plane_cuts(tmp_path):
    parts = pad("A",0)+pad("B",10)+wire(0,10,1).replace("(width 0.2)","(width 0.6)")
    parts += pad("C",0,3,net="G")+pad("D",10,3,net="G")
    # The return already reaches the board edge. A paired pour must not
    # make up the lost return area by growing beyond the board.
    parts += '(gr_rect (start -2 -3)(end 12 5)(stroke(width 0.1)(type solid))(fill no)(layer "Edge.Cuts"))'
    parts += '''(zone (net "G")(layer "F.Cu")(min_thickness .15)
      (polygon (pts (xy -2 .65)(xy 12 .65)(xy 12 5)(xy -2 5)))
      (filled_polygon (layer "F.Cu")(pts (xy -2 .65)(xy 12 .65)(xy 12 5)(xy -2 5))))'''
    snap = Snapshot(pcb(tmp_path,parts))
    trials = proposals(snap,PAIR)
    paired = next(t for t in trials if t["kind"]=="paired")
    assert paired["exposed_planes"] == ["G"]
    assert set(paired["estimated_delta_W"]) == {"G","V"}
    assert paired["estimated_delta_W"]["G"] > 0 and paired["estimated_delta_W"]["V"] < 0
    assert all(not t["exposed_planes"] for t in proposals(snap,PAIR,fixed=["G"]))
    assert all(not t["exposed_planes"] for t in proposals(snap,FLOW))


def test_provisional_compact_area_excludes_overlap_holes_and_prior_copper(tmp_path):
    text = pad("A",0) + '''(via (at 5 0)(size .6)(drill .3)(layers "F.Cu" "B.Cu")(net "V"))
        (zone (net "V")(layer "F.Cu")
          (polygon (pts (xy 4.5 -.5)(xy 4.65 -.5)(xy 4.65 .5)(xy 4.5 .5)))
          (filled_polygon (layer "F.Cu")(pts (xy 4.5 -.5)(xy 4.65 -.5)(xy 4.65 .5)(xy 4.5 .5))))'''
    snap = Snapshot(pcb(tmp_path,text))
    trial = reinforce._view(snap)
    assert reinforce._compact_added(snap,trial,"V") == 0.
    for layer in ("F.Cu","B.Cu"):
        trial.fills["V"].setdefault(layer,[]).extend([sh.box(4.5,-.5,5.25,.5),sh.box(5,-.5,5.5,.5)])
    # One square millimetre per face less the old filled strip on the top,
    # and the entire via disk (annulus plus drilled opening) on both faces.
    expected = 2*(1-sh.Point(5,0).buffer(.3).area) - .15
    assert reinforce._compact_added(snap,trial,"V") == pytest.approx(expected)
