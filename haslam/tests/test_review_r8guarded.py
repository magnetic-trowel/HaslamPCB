# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Focused tests of signed loop-guided and protected copper proposals."""
import json

import pytest
import shapely as sh

from haslam.review.dc import Snapshot
from haslam.review.guarded import _project, propose
from haslam.review.loops import analyze
from test_review_dc import pad, pcb, track
from test_review_r8distribute import PAIR, PATH, polygons, replay


LEGS = [["V", "A.1", "B.1"], ["G", "D.1", "C.1"]]
LOOPS = {"drive loop": {"drive": LEGS, "external_links":[["B.1","D.1"],["C.1","A.1"]]}}
RETURN = pad("C", 0, 4, net="G") + pad("D", 10, 4, net="G") + track(0, 10, .2, 4, net="G")


def test_signed_projection_and_return_path(tmp_path):
    parts = PATH+RETURN
    snap = Snapshot(pcb(tmp_path, parts))
    result = propose(snap, PAIR, loops=LOOPS, trials=[])
    pending = propose(snap, PAIR, loops={"external":{"drive":LEGS}}, trials=[])
    assert not pending["trials"] and "external_links" in pending["projections"]["external"]["error"]
    json.dumps(result, allow_nan=False)
    area = result["projections"]["drive loop"]["signed_xy_mm2"]
    assert area == pytest.approx(40.)
    assert _project(snap, [[n,b,a] for n,a,b in reversed(LEGS)], .5)[0] == pytest.approx(-area)
    trial, = result["trials"]
    assert trial["kind"] == "inside"
    assert set(trial["nets"]) == set(PAIR)
    assert not trial["exposed_planes"]
    after = replay(tmp_path, parts, trial)
    for pitch in (.5, .25):
        old, new = (analyze(board, LOOPS, pitch=pitch)["drive loop"] for board in (snap, after))
        assert new["drive_area_mm2"] < old["drive_area_mm2"]
        assert new["drive_resistance_ohm"] < old["drive_resistance_ohm"]
        assert _project(after, LEGS, pitch)[0] == pytest.approx(new["drive"]["area_vector_mm2"][2])


def test_guarded_excludes_sw_and_cross_layer_receivers(tmp_path):
    parts = PATH+RETURN+track(3,7,.2,4.8,"B.Cu","RECEIVER")
    snap = Snapshot(pcb(tmp_path,parts))
    result = propose(snap, PAIR, compact=["V"], sensitive=["RECEIVER"], loops=LOOPS)
    assert result["trials"] and result["trials"][0]["kind"] == "guarded"
    for trial in result["trials"]:
        if trial["kind"] != "spine":
            assert "V" not in trial["nets"]
        additions = polygons(trial)
        assert "RECEIVER" not in additions
        for g in additions.values():
            assert g.disjoint(snap._strokes["RECEIVER", "B.Cu"][0][1])
        if "G" in additions:
            assert additions["G"].distance(snap._strokes["V", "F.Cu"][0][1]) >= abs(
                snap.z["F.Cu"]-snap.z["B.Cu"])


def test_locked_fixed_and_unresolvable(tmp_path):
    locked = Snapshot(pcb(tmp_path, PATH.replace("(segment", "(segment (locked yes)") + RETURN))
    result = propose(locked, PAIR, fixed=["G"], loops=LOOPS)
    assert result["warnings"] and not result["trials"]
    assert result["skipped"] == {"G":"preserve_nets", "V":"locked geometry"}
    assert not propose(locked, PAIR, sensitive=["UNRESOLVED"])["trials"]
    result = propose(locked, PAIR, loops={"bad": {"drive":[["G","C.1","MISSING"]]}}, trials=[])
    assert "error" in result["projections"]["bad"]
    assert result["warnings"] and not result["trials"]
    assert not propose(locked, PAIR, sensitive=["G"])["trials"]
    with pytest.raises(ValueError):
        propose(locked, PAIR, sensitive="G")


def test_both_attachment_regions_held_in_guarded_variant(tmp_path):
    two = '''(footprint "Example" (layer "F.Cu")(at 5 0)
      (property "Reference" "X1")
      (pad "1" smd rect (at 0 0)(size 1 1)(layers "F.Cu")(net "V"))
      (pad "2" smd rect (at 0 4)(size 1 1)(layers "F.Cu")(net "G")))'''
    snap = Snapshot(pcb(tmp_path, PATH+RETURN+two))
    trial = propose(snap, PAIR)["trials"][0]
    assert trial["kind"] == "guarded"
    pieces = polygons(trial)
    for n in PAIR:
        g = next(g for k, g, _ in snap.pads[n] if k.startswith("X1."))
        assert pieces[n].distance(g) >= .25


def test_a_donor_can_overwhelm_the_directional_chord(tmp_path):
    parts = PATH+RETURN
    snap = Snapshot(pcb(tmp_path, parts))
    # Extra copper below V draws its effective center away from the return.
    donor = [dict(kind="distribution", geometry=dict(pours=[
        dict(net="V", layer="F.Cu", ring=[[0,-3],[10,-3],[10,.1],[0,.1]])]))]
    candidates = propose(snap, PAIR, loops=LOOPS, trials=donor)["trials"]
    inside = next(t for t in candidates if t["kind"]=="inside")
    assert inside["omitted_for_projection"] == ["V"]
    assert inside["nets"] == ["G"]
    assert not snap.fills
    after = replay(tmp_path, parts, inside)
    assert inside["estimated_xy_mm2"]["drive loop"] == pytest.approx(_project(after, LEGS, .5)[0])
    assert _project(after, LEGS, .25)[0] < _project(snap, LEGS, .25)[0]


def test_spine_is_a_separate_compact_alternative(tmp_path):
    snap = Snapshot(pcb(tmp_path, PATH+RETURN))
    trials = propose(snap, PAIR, compact=["V"])["trials"]
    spine = next(t for t in trials if t["kind"]=="spine")
    strip = polygons(spine)["V"]
    assert strip.area and sh.box(-.5,-.21,10.5,.21).covers(strip)
    assert all("V" not in trial["nets"] for trial in trials if trial["kind"] != "spine")
