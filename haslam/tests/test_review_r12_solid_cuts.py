# SPDX-License-Identifier: GPL-3.0-or-later
"""A saved plane remains an obstacle, and an unchanged width cannot cut it."""
import json

from haslam.review import edit_screen, neutral
from haslam.review.dc import Snapshot


LOADS = {"A": {"J1.1": 1, "J2.1": -1}, "B": {"J1.2": 1, "J2.2": -1}}
RING = [[2, 5.3], [4, 5.3], [4, 8], [2, 8]]


def board():
    pads = [dict(ref=ref, pin=pin, net=net, at=[x, y], size=[0.5, 0.5],
                 shape="rect", layer="F.Cu")
            for ref, pin, net, x, y in (("J1", "1", "A", 1, 5), ("J2", "1", "A", 5, 5),
                                       ("J1", "2", "B", 2.5, 7), ("J2", "2", "B", 3.5, 7))]
    return dict(schema="haslam.review.board/1", units="mm",
                layers=[dict(name=l, copper_mm=0.035) for l in ("F.Cu", "B.Cu")],
                dielectrics=[dict(gap_mm=1.53, er=4.3)], pads=pads, vias=[],
                outline=[[0, 0], [8, 0], [8, 10], [0, 10]],
                tracks=[dict(net="A", layer="F.Cu", start=[1, 5], end=[5, 5], width=0.2)],
                fills=[dict(net="B", layer="F.Cu", ring=RING)])


def test_neutral_saved_fill_blocks_widening_into_protected_copper(tmp_path):
    path = tmp_path / "saved.json"
    path.write_text(json.dumps(board()))
    # The widened edge reaches y=5.4, overlapping 2 x 0.1 mm of saved B.
    out = edit_screen.preflight(Snapshot(path), loads=LOADS, edit={"tracks": {"track-0": 0.8}},
                                checks={"compact_nets": [], "preserve_nets": ["B"]})
    assert out["conflict_count"] > 0


def test_same_width_at_exact_clearance_does_not_cut_fill(tmp_path):
    path = tmp_path / "unchanged.kicad_pcb"
    source = neutral.to_kicad(json.dumps(board()).encode())
    # Supply the zone outline and rule that neutral saved polygons lack.
    zone = ("(connect_pads (clearance 0.2))(min_thickness 0.1)"
            "(polygon (pts (xy 2 5.3)(xy 4 5.3)(xy 4 8)(xy 2 8)))")
    path.write_text(source.replace("(filled_polygon ", zone + "(filled_polygon ", 1))
    out = edit_screen.preflight(Snapshot(path), loads=LOADS, edit={"tracks": {"track-0": 0.2}},
                                checks={"compact_nets": []})
    assert out["conflict_count"] == 0
    exposure = out["edit_exposure"]
    assert exposure["available"]
    assert exposure["cut_fills"] == []
    assert exposure["metal"] == []
