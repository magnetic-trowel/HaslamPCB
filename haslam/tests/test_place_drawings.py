# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.place.drawings: logos, labels and lids drawn as footprints take only the room the circuit leaves."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import critical_fixtures as cf  # noqa: E402

from haslam.board import kicad_file  # noqa: E402
from haslam.cli import main  # noqa: E402
from haslam.place import drawings  # noqa: E402
from haslam.place.problem import Problem  # noqa: E402

pytestmark = pytest.mark.usefixtures("work_budget")


def _drawing(ref, w, h, crtyd=False, layer="F"):
    n = sum(map(ord, ref))
    box = f"(start {-w / 2} {-h / 2})\n\t\t\t(end {w / 2} {h / 2})"
    line = "(stroke\n\t\t\t\t(width 0.1)\n\t\t\t\t(type solid)\n\t\t\t)\n\t\t\t(fill no)"
    s = (f'\t(footprint "Art:{ref}"\n\t\t(layer "{layer}.Cu")\n\t\t(uuid "00000000-0000-4000-9000-{n:012d}")\n\t\t(at 120 115)\n'
         f'\t\t(property "Reference" "{ref}"\n\t\t\t(at 0 0 0)\n\t\t\t(layer "{layer}.Fab")\n\t\t\t(hide yes)\n'
         f'\t\t\t(uuid "00000000-0000-4000-9001-{n:012d}")\n\t\t)\n\t\t(attr board_only exclude_from_pos_files)\n')
    for k, l in enumerate(["Fab"] + (["CrtYd"] if crtyd else [])):
        s += (f'\t\t(fp_rect\n\t\t\t{box}\n\t\t\t{line}\n\t\t\t(layer "{layer}.{l}")\n'
              f'\t\t\t(uuid "00000000-0000-4000-900{2 + k}-{n:012d}")\n\t\t)\n')
    return s + "\t)\n"


def _board(tmp_path, *extra):
    p = cf.write_board(tmp_path / "in")
    p.write_text(p.read_text().replace("\t(zone\n", "".join(extra) + "\t(zone\n", 1))
    return p


def _problem(p):
    P = Problem.build(kicad_file.load(p))
    return P, {q.ref: q for q in P.parts}


def test_only_a_footprint_that_can_break_no_rule_is_a_drawing(tmp_path):
    P, by = _problem(_board(tmp_path, _drawing("LOGO1", 8, 5), _drawing("LID1", 8, 5, crtyd=True)))
    assert {r for r, q in by.items() if drawings.is_drawing(q)} == {"LOGO1"}
    drawings.aside(P)
    assert by["LOGO1"].i not in P.mov and by["LID1"].i in P.mov


def test_a_drawing_an_intent_names_stays_a_part(tmp_path):
    P, by = _problem(_board(tmp_path, _drawing("LOGO1", 8, 5)))
    assert drawings.aside(P, keep={by["LOGO1"].uuid}) == [] and by["LOGO1"].i in P.mov


def _place(tmp_path, monkeypatch, *extra):
    from haslam import budget
    monkeypatch.setattr(budget, "_clock", None)      # a run of its own: its ceiling is not the last one's
    src = _board(tmp_path, *extra)
    out, rep = tmp_path / "out" / "board.kicad_pcb", tmp_path / "report.json"
    main(["place", str(src), str(out), "--time", "45", "--seed", "1", "--writer", "sexpr", "--report", str(rep)])
    return json.loads(rep.read_text()), {f.ref: f for f in kicad_file.load(out).footprints}


def test_a_drawing_larger_than_the_board_changes_nothing_for_the_circuit(tmp_path, monkeypatch):
    """juniper: an 8337 mm^2 logo on a smaller board overlapped every part; pulling the floorplan apart around it left
    the anneal 227 moves per part of its 10,000."""
    ref, at0 = _place(tmp_path / "a", monkeypatch)
    rep, at = _place(tmp_path / "b", monkeypatch, _drawing("LOGO1", 60, 50))
    assert rep["legal"] and rep["exact"] == []
    assert {r: (f.x, f.y, f.rot) for r, f in at.items() if r != "LOGO1"} == {r: (f.x, f.y, f.rot) for r, f in at0.items()}
    assert rep["drawings"]["covered"] == {"LOGO1": None}
    assert [h["objects"] for h in rep["hazards"] if h["code"] == "drawing_covered"] == [["LOGO1"]]


def test_a_drawing_that_fits_goes_into_free_room(tmp_path, monkeypatch):
    rep, at = _place(tmp_path, monkeypatch, _drawing("LOGO1", 6, 4), _drawing("LOGO2", 3, 2))
    assert sorted(rep["drawings"]["placed"]) == ["LOGO1", "LOGO2"] and rep["legal"] and rep["exact"] == []
