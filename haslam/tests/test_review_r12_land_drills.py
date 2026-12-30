# SPDX-License-Identifier: GPL-3.0-or-later
"""A same-net stroke must not fill in a drilled aperture during land sampling."""
import pytest

from haslam.review import assist, edit_screen
from haslam.review.dc import Snapshot
from haslam.route.land_balance import reuse_entries


BOARD = """(kicad_pcb (version 20260101)
  (layers (0 "F.Cu" signal) (2 "B.Cu" signal))
  (gr_rect (start 0 0) (end 12 10) (stroke (width 0.05) (type default))
    (fill no) (layer "Edge.Cuts"))
  (footprint "R_0603" (layer "F.Cu") (at 6 5) (property "Reference" "R1")
    (pad "1" smd rect (at -1 0) (size 0.8 0.8) (layers "F.Cu") (net "A"))
    (pad "2" smd rect (at 1 0) (size 0.8 0.8) (layers "F.Cu") (net "B")))
  (footprint "Header" (layer "F.Cu") (at 1 5) (property "Reference" "J1")
    (pad "1" smd rect (at 0 0) (size 0.8 0.8) (layers "F.Cu") (net "A"))
    (pad "2" smd rect (at 9 0) (size 0.8 0.8) (layers "F.Cu") (net "B")))
  (segment (start 1 5) (end 5 5) (width 0.5) (layer "F.Cu") (net "A"))
  (segment (start 7 5) (end 10 5) (width 0.8) (layer "F.Cu") (net "B"))
  %s)"""


def test_bore_changes_only_the_outer_land_sample_in_preview(tmp_path):
    path = tmp_path / "via.kicad_pcb"
    path.write_text(BOARD % "")
    parent = Snapshot(path)
    loads = {"A": {"J1.1": 1, "R1.1": -1}, "B": {"R1.2": 1, "J1.2": -1}}
    via = dict(net="A", at=[4.33, 5], size=0.5, drill=0.3, layers=["F.Cu", "B.Cu"])
    with reuse_entries():
        before = assist.lands(parent)
        out = edit_screen.preflight(parent, loads=loads, checks={"compact_nets": []},
                                    edit={"geometry": {"vias": [via]}})
        assert assist.lands(parent) == before
    assert before["complete"] and not before["warnings"]
    assert out["conflict_count"] == 0 and out["edit_exposure"]["available"]
    # At x = 4.6 - 0.19 the 0.30 bore cuts a chord of about 0.254 mm.
    # The remaining exit is less than one third of the other pad's 0.8 mm.
    assert out["estimated_reflow"]["new_flags"] == ["R1"]
    assert out["estimated_reflow"]["changed_parts"] == 1
    changes = out["estimated_reflow"]["example"]["changed_contours"]
    assert len(changes)==1 and changes[0]["offset_mm"]==pytest.approx(.19)
    assert changes[0]["after_mm"][0]==pytest.approx(.247, abs=.001)


variants = pytest.mark.parametrize


@variants("kind,size,pin,net", [
    ("thru_hole", "0.5 0.5", "1", '(net "A")'),
    ("np_thru_hole", "0.3 0.34", "", ""),
])
def test_saved_slots_cut_overlapping_copper(tmp_path, kind, size, pin, net):
    # Deliberately cross the NPTH too. This checks measurement, not legality.
    slot = f"""(footprint "Slot" (layer "F.Cu") (at 4.33 5) (property "Reference" "H1")
      (pad "{pin}" {kind} oval (at 0 0) (size {size}) (drill oval 0.3 0.34)
        (layers "*.Cu" "*.Mask") {net}))"""
    path = tmp_path / f"{kind}.kicad_pcb"
    path.write_text(BOARD % slot)
    data = assist.lands(Snapshot(path))
    assert data["complete"]
    row, = (r for r in data["rows"] if r["ref"] == "R1")
    exits = row["pads"][0]["exits_mm"]
    assert 0.20 < exits[-1] < 0.22, (kind, exits)
    assert row["why"]
