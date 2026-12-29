# SPDX-License-Identifier: GPL-3.0-or-later
"""Blank jobs must preserve hard anchors or stop before serialization."""
from copy import deepcopy
from types import SimpleNamespace

import pytest
import shapely as sh

from haslam.review import sketch
from haslam.review.dc import Snapshot
from haslam.review.intent import fixed_geometry
from haslam.stage import mechanics


def board(tmp_path, copper="", *, spacing=1.5):
    path = tmp_path/"source.kicad_pcb"
    def part(ref, x, fixed):
        return f'''(footprint "Mount" (layer "F.Cu") (at {x} 5)
    (property "Reference" "{ref}") (locked {"yes" if fixed else "no"})
    (fp_rect (start -1 -1) (end 1 1) (stroke (width 0.05) (type default))
      (fill none) (layer "F.CrtYd"))
    (pad "1" smd rect (at 0 0) (size 0.6 0.6) (layers "F.Cu") (net "N")))'''
    path.write_text(f'''(kicad_pcb (version 20260101)
  (layers (0 "F.Cu" signal) (2 "B.Cu" signal))
  (gr_rect (start 0 0) (end 20 12) (stroke (width 0.05) (type default))
    (fill no) (layer "Edge.Cuts"))
  {part("A", 3, True)}
  {part("B", 3+spacing, True)}
  {part("R1", 13, False)}
  {copper})''')
    return path


cases = pytest.mark.parametrize


@cases("copper,group", [
    ('(segment locked (start 3 5) (end 9 5) (width 0.2) (layer "F.Cu") (net "N"))', "tracks"),
    ('(arc (start 3 5) (mid 6 2) (end 9 5) (width 0.2) (layer "F.Cu") (net "N") (locked yes))', "tracks"),
    ('(via (at 3 5) (size 0.7) (drill 0.3) (layers "F.Cu" "B.Cu") (net "N") (locked))', "vias"),
    ('(zone (net "N") (layer "F.Cu") (locked yes) (polygon (pts (xy 1 1) (xy 13 4) (xy 3 8))))', "zones"),
    ('(group "wired" (locked yes) (members "1"))', None),
])
def test_unsupported_pre_routes_never_written(tmp_path, copper, group):
    p = board(tmp_path, copper, spacing=4)
    before = p.read_bytes()
    plan = mechanics.reset_preflight(p)
    if group:
        assert len(plan["locked_copper"][group]) == 1
    out = tmp_path/"new"/"blank.kicad_pcb"
    with pytest.raises(ValueError, match="locked"):
        mechanics.prepare(p, out)
    assert not out.parent.exists() and p.read_bytes() == before


def test_approved_pair_has_scoped_witness(tmp_path):
    p = board(tmp_path)
    row, = mechanics.reset_preflight(p)["fixed_geometry"]
    assert row["status"] == "approval_required" and row["pair"] == ["A","B"]
    approval = {k:row[k] for k in ("pair","side","witness")}
    approval["source"] = "tested mating assembly"
    assert not mechanics.reset_preflight(p, fixed_overlaps=[approval])["holds"]
    for bad in ([approval, approval], [dict(approval, source=" ")], [dict(approval,side="B")]):
        with pytest.raises(ValueError, match="fixed_overlaps"):
            mechanics.reset_preflight(p, fixed_overlaps=bad)
    s = Snapshot(p)
    def request(solve, **args):
        return sketch.planning(s, args, solve=solve, loads={}, checks={})
    assert request(False)["geometry"]["fixed_geometry"] == [row]
    hold = request(True)["placement"]
    assert not hold["alternatives"] and hold["conflicts"] == [row]
    allowed = request(True, fixed_overlaps=[approval])["placement"]
    assert allowed["fixed_geometry"][0]["status"] == "approved"
    assert allowed["alternatives"]
    with pytest.raises(ValueError, match="stale"):
        mechanics.reset_preflight(board(tmp_path, spacing=1.6), fixed_overlaps=[approval])


def test_touch_opposite_and_estimated_bodies():
    def part(x, side="F"):
        return SimpleNamespace(lib_id="Socket", pads=[1], x=x, y=0, rot=0, flags=[],
                               side=side, courtyard=[sh.box(-1,-1,1,1)],courtyard_back=[], body=[])
    parts = {"A":part(0),"B":part(2)}
    assert fixed_geometry(parts) == []
    b = parts["B"] = part(0,"B")
    assert fixed_geometry(parts) == []
    b.courtyard_back = b.courtyard
    assert fixed_geometry(parts)[0]["status"] == "approval_required"
    b.side = "F"
    b.body,b.courtyard,b.courtyard_back = b.courtyard,[],[]
    assert fixed_geometry(parts)[0]["status"] == "advisory"


def test_pin_or_pose_loss_blocks_blank(tmp_path):
    from haslam.board.kicad_file import load
    b = load(board(tmp_path,spacing=4))
    anchors = mechanics.anchor_parts(b)
    mechanics._verify_reset(b,b,anchors)
    changed = deepcopy(b)
    changed.footprints[0].pads[0].net = "lost"
    with pytest.raises(ValueError, match="functional attachment"):
        mechanics._verify_reset(b,changed,anchors)
    moved = deepcopy(b)
    mechanics.anchor_parts(moved)["A"].x += 1
    with pytest.raises(ValueError, match="pose"):
        mechanics._verify_reset(b,moved,anchors)
