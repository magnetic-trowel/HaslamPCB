# SPDX-License-Identifier: GPL-3.0-or-later
"""Exact requested overlays, without an editor or a field solve."""
from copy import deepcopy
import json

import pytest
from pytest import fixture

from haslam.review import copper_overlay, edit_exposure, trade
from haslam.review.dc import Snapshot


BOARD = """(kicad_pcb (version 20260101)
 (layers (0 "F.Cu" signal) (2 "B.Cu" signal))
 (gr_rect (start 0 0) (end 18 10) (stroke (width 0.05) (type default))
   (fill no) (layer "Edge.Cuts"))
 (segment (start 2 5) (end 8 5) (width 0.2) (layer "F.Cu") (net "V")
   (uuid "12345678-6418-4264-a64f-f5168dcccd12"))
 (segment (start 10 5) (end 14 5) (width 0.2) (layer "F.Cu") (net "V"))
 (segment (start 2 6.25) (end 8 6.25) (width 0.2) (layer "F.Cu") (net "RX"))
 (segment (start 10 5.6) (end 14 5.6) (width 0.2) (layer "F.Cu") (net "RX"))
 (segment (start 2 3) (end 8 3) (width 0.2) (layer "F.Cu") (net "FB"))
 (zone (net "REF") (layer "B.Cu") (uuid "ed4c1372-1bba-48c8-bde1-c7ad2ef77d0a")
   (connect_pads (clearance 0.2)) (min_thickness 0.1)
   (polygon (pts (xy 1 1)(xy 17 1)(xy 17 9)(xy 1 9)))
   (filled_polygon (layer "B.Cu") (pts (xy 1 1)(xy 17 1)(xy 17 9)(xy 1 9)))))"""


@fixture
def parent(tmp_path):
    path = tmp_path / "exposure.kicad_pcb"
    path.write_text(BOARD)
    return Snapshot(path)


def test_local_and_named_gaps_survive_an_unrelated_tighter_clearance(parent):
    q = {"tracks":{"12345678":.8}}
    view, cuts = copper_overlay.build(parent, q, {"V","REF"})
    loop = dict(drive=dict(legs=[dict(net="V")]),receiver=dict(legs=[dict(net="RX")]))
    report = dict(board_sha256=parent.saved.board_sha256, checks=dict(
        loops={"pulse":loop}, returns={"RX":{"reference":"REF"}}, sense={"tap":{"net":"FB"}}))
    prev = deepcopy(report)
    out = edit_exposure.forecast(parent, view, q, cuts, report=report)
    row = next(g for g in out["gaps"] if g["other"]=="RX")
    assert row["before_mm"] == pytest.approx(.4)
    assert row["after_mm"] == pytest.approx(.4)
    assert row["added_gap_mm"] == pytest.approx(.75, abs=.001)
    assert "receiver" in row["other_roles"]
    assert "sense" in next(g for g in out["gaps"] if g["other"]=="FB")["other_roles"]
    card = edit_exposure.compact(out)
    assert card["facing"][0]["other_roles"] == ["return"]
    assert card["gaps"][0]["other"] == "RX"
    assert card["gaps"][0]["roles"] == ["drive"]
    assert report == prev and parent.board.tracks[0].width == .2
    json.dumps(out, allow_nan=False)
    preflight = edit_exposure.forecast(parent, view, q, cuts, policy={"preserve_nets":["FB"]})
    assert preflight["warnings"] and "preserve" in edit_exposure.compact(preflight)["gaps"][1]["other_roles"]


def test_drill_and_clipped_fill_match_independently_merged_faces(parent):
    q = dict(geometry=dict(vias=[dict(net="V", size=.6, drill=.3, at=[4,5], layers=["F.Cu","B.Cu"])],
                           pours=[dict(net="V", layer="F.Cu", ring=[[2,4],[6,4],[6,5],[2,5]])]))
    v, cuts = copper_overlay.build(parent, q, {"V","REF"})
    out = edit_exposure.forecast(parent, v, q, cuts)
    assert out["drills"] == {"V":1} and out["pours"] == ["V"] and out["cut_fills"] == ["REF"]
    assert next(g for g in out["metal"] if g["net"]=="REF")["removed_mm2"] > 0
    # Count a pair only once, even when both opposing faces changed.
    pairs = [r for r in out["facing"] if {r["net"],r["other"]} == {"V","REF"}]
    pair, = pairs
    def area(s):
        return sum(a["mm2"] for a in trade.exposure(s,["V"])["V"]["facing"] if a["net"]=="REF")
    assert pair["removed_mm2"] > 0 and pair["added_mm2"] > 0
    assert pair["added_mm2"]-pair["removed_mm2"] == pytest.approx(area(v)-area(parent),abs=1.e-9)
    for net in ("V","REF"):
        before,after = (trade.exposure(s,[net])[net]["area_mm2"] for s in (parent,v))
        assert sum(r["added_mm2"]-r["removed_mm2"] for r in out["metal"]
                   if r["net"]==net) == pytest.approx(after-before,abs=1.e-9)


def test_no_false_gain_from_unchanged_width_or_stale_roles(parent):
    q = {"tracks":{"12345678":.2}}
    v,e = copper_overlay.build(parent, q, {"V","REF"})
    result = edit_exposure.forecast(parent,v,q,e)
    assert result["available"] and not result["metal"] and not result["facing"]
    bad = edit_exposure.forecast(parent,v,q,e,report={"board_sha256":"other"})
    assert not bad["available"] and edit_exposure.compact(bad)["reason"]


def test_check_declarations_select_receivers_before_solving(parent):
    q = {"tracks":{"12345678":.8}}
    v,c = copper_overlay.build(parent,q,{"V","REF"})
    loop = dict(drive=[["V","A.1","B.1"]], receiver=[["RX","B.2","C.1"]])
    spec = dict(loops={"pulse":loop}, returns={"RX":{"reference":"REF"}},
                sense={"tap":dict(net="FB",positive="C.2",negative="D.1")})
    r = edit_exposure.forecast(parent,v,q,c,declarations=spec)
    assert r["warnings"] and r["roles_from"]=="declarations only"
    assert "No solved" in r["warnings"][0]
    assert r["facing"][0]["other_roles"]==["return"]
    assert r["facing"][0]["roles"]==["drive"]
    assert {row["other"]:row["other_roles"] for row in r["gaps"]}=={
        "RX":["receiver","signal"], "FB":["sense"]}
    loop["receiver"]=[["RX"]]
    bad = edit_exposure.forecast(parent,v,q,c,declarations=spec)
    assert not bad["available"] and "terminals" in bad["reason"]
