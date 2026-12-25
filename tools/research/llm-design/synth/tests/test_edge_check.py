# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""edge_check.py: a part that belongs on an edge reaches it, with its mating direction clear (F7 audit, 2026-12-24: a
USB receptacle 11 mm inside the board behind a button, 0 DRC errors). No KiCad needed."""
import sys
from pathlib import Path

import pytest

pytest.importorskip("shapely")
pytest.importorskip("haslam.board.kicad_file")
sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import edge_check as E  # noqa: E402


def fp(ref, x, y, box, pads=((0, 0),), extra="", layer="F"):
    x0, y0, x1, y1 = box
    pts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    crt = "".join(f'(fp_line (start {a[0]} {a[1]}) (end {b[0]} {b[1]}) (stroke (width 0.05) (type solid)) '
                  f'(layer "{layer}.CrtYd"))' for a, b in zip(pts, pts[1:] + pts[:1]))
    ps = "".join(f'(pad "{i + 1}" smd rect (at {p[0]} {p[1]}) (size 1 1) (layers "{layer}.Cu"))' for i, p in enumerate(pads))
    return (f'(footprint "t:{ref}" (layer "{layer}.Cu") (uuid "u-{ref}") (at {x} {y}) '
            f'(property "Reference" "{ref}" (at 0 0) (layer "{layer}.SilkS")) {crt}{extra}{ps})')


def board(tmp_path, *fps, W=60, H=30):
    p = tmp_path / "b.kicad_pcb"
    p.write_text('(kicad_pcb (version 20241229) (generator "t") (general (thickness 1.6)) '
                 '(layers (0 "F.Cu" signal) (2 "B.Cu" signal) (25 "Edge.Cuts" user)) (net 0 "") '
                 f'(gr_rect (start 100 50) (end {100 + W} {50 + H}) (stroke (width 0.05) (type solid)) (fill no) '
                 '(layer "Edge.Cuts"))' + "".join(fps) + ")")
    return p


BOX = (-3, -4, 6, 4)          # the body overhangs the pads to the east: a sideways receptacle at rot 0
SPEC = {"fixed": {"J1": {"edge": "east", "inset": 6}}}


def test_reach_and_a_part_in_the_mouth(tmp_path):
    ok = E.check(board(tmp_path, fp("J1", 154, 65, BOX)), SPEC)
    assert not ok["fail"] and ok["parts"]["J1"]["ok"]
    far = E.check(board(tmp_path, fp("J1", 143, 65, BOX), fp("SW1", 155, 65, (-2, -2, 2, 2))), SPEC)
    assert len(far["fail"]) == 1 and "11.0 mm inside the east edge" in far["fail"][0] and "SW1" in far["fail"][0]
    back = E.check(board(tmp_path, fp("J1", 153.5, 65, BOX), fp("C1", 159.8, 65, (-.2, -1, .2, 1), layer="B")), SPEC)
    assert not back["fail"]                                                  # the other side of the board is clear


def test_a_known_mating_side_that_points_away_fails_and_a_hint_is_only_said(tmp_path):
    p = board(tmp_path, fp("J1", 154, 65, BOX))
    assert "faces north" in E.check(p, {"fixed": {"J1": {"edge": "east", "face": "north"}}})["fail"][0]
    west = E.check(board(tmp_path, fp("J1", 103, 65, BOX)), {"fixed": {"J1": {"edge": "west", "inset": 3}}})
    assert not west["fail"] and "J1" in west["unknown"][0]                   # only the overhang says east


def test_an_unstated_edge_is_said_not_judged(tmp_path):
    p = board(tmp_path, fp("J1", 143, 65, BOX))
    r = E.check(p, {"fixed": {"J1": {"x": 43, "y": 15}}})
    assert not r["fail"] and "no edge is stated" in r["unknown"][0]
    assert E.check(p, {}) == {"parts": {}, "fail": [], "unknown": []}        # neither fixed nor stated


def test_the_edge_drawn_in_the_footprint_is_a_fact(tmp_path):
    mark = ('(fp_text user "PCB Edge" (at 5 0) (layer "Dwgs.User"))'
            '(fp_line (start 5 -4) (end 5 4) (stroke (width 0.1) (type solid)) (layer "Dwgs.User"))')
    assert "J1" in E.check(board(tmp_path, fp("J1", 143, 65, BOX, extra=mark)), {})["fail"][0]
    assert not E.check(board(tmp_path, fp("J1", 154, 65, BOX, extra=mark)), {})["fail"]


def test_the_relation_states_the_edge_and_its_tolerance(tmp_path):
    it = {"relations": [{"id": "e", "kind": "on_edge", "part": "J1", "edge": "edge:east", "mag": "2 mm"}]}
    assert not E.check(board(tmp_path, fp("J1", 152.5, 65, BOX)), {}, it)["fail"]
    assert E.check(board(tmp_path, fp("J1", 151, 65, BOX)), {}, it)["fail"]
