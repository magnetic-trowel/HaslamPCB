# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.board.drawings: silkscreen artwork is known by its contents, takes no room, and goes where it can be read."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import critical_fixtures as cf  # noqa: E402

from haslam.board import drawings as D  # noqa: E402
from haslam.board.kicad_file import load  # noqa: E402
from haslam.cli import main  # noqa: E402
from haslam.place.problem import Problem  # noqa: E402

pytestmark = pytest.mark.usefixtures("work_budget")


def _fp(ref, x, y, w, h, layers=("SilkS",), extra="", side="F", locked=False, fill="yes"):
    """A footprint that draws one w x h rectangle per layer at (x, y)."""
    n = sum(map(ord, ref))
    s = (f'\t(footprint "Any:{ref}"\n\t\t(layer "{side}.Cu")\n' + ("\t\t(locked yes)\n" if locked else "")
         + f'\t\t(uuid "00000000-0000-4000-9000-{n:012d}")\n\t\t(at {x} {y})\n'
         f'\t\t(property "Reference" "{ref}"\n\t\t\t(at 0 0 0)\n\t\t\t(layer "{side}.Fab")\n\t\t\t(hide yes)\n'
         f'\t\t\t(uuid "00000000-0000-4000-9001-{n:012d}")\n\t\t)\n')
    for k, l in enumerate(layers):
        s += (f'\t\t(fp_rect\n\t\t\t(start {-w / 2} {-h / 2})\n\t\t\t(end {w / 2} {h / 2})\n'
              f'\t\t\t(stroke\n\t\t\t\t(width 0.1)\n\t\t\t\t(type solid)\n\t\t\t)\n\t\t\t(fill {fill})\n\t\t\t(layer "{side}.{l}")\n'
              f'\t\t\t(uuid "00000000-0000-4000-90{10 + k}-{n:012d}")\n\t\t)\n')
    return s + extra + "\t)\n"


PAD = '\t\t(pad "1" smd rect\n\t\t\t(at 0 0)\n\t\t\t(size 1 1)\n\t\t\t(layers "F.Cu" "F.Mask")\n\t\t\t(uuid "00000000-0000-4000-9099-000000000001")\n\t\t)\n'

LID = ('\t\t(fp_line\n\t\t\t(start -2 0)\n\t\t\t(end 2 0)\n\t\t\t(stroke\n\t\t\t\t(width 0.1)\n\t\t\t\t(type solid)\n\t\t\t)\n'
       '\t\t\t(layer "User.9")\n\t\t\t(uuid "00000000-0000-4000-9098-000000000001")\n\t\t)\n')

CU_TEXT = ('\t\t(fp_text user "REV"\n\t\t\t(at 0 0 0)\n\t\t\t(layer "F.Cu")\n\t\t\t(uuid "00000000-0000-4000-9097-000000000001")\n'
           '\t\t\t(effects\n\t\t\t\t(font\n\t\t\t\t\t(size 1 1)\n\t\t\t\t\t(thickness 0.15)\n\t\t\t\t)\n\t\t\t)\n\t\t)\n')


def _board(d, *extra, staged=()):
    """The fixture's board with `extra` footprints; the parts named in `staged` beside it, as an unplaced task has them."""
    p = cf.write_board(d)
    p.write_text(p.read_text().replace("\t(zone\n", "".join(extra) + "\t(zone\n", 1))
    if staged:
        from haslam.place.writer import write_sexpr
        write_sexpr(p, p, {f.uuid: (160.0 + 8 * k, 110.0, 0.0, "F") for k, f in enumerate(load(p).footprints) if f.ref in staged})
    return p


def _by_ref(p):
    return {f.ref: f for f in load(p).footprints}


def _ink(p, ref):
    b = load(p)
    return D._Drawing(next(f for f in b.footprints if f.ref == ref), D._texts(b, p)).ink()


def _lost(p, ref):
    b = load(p)
    f = next(f for f in b.footprints if f.ref == ref)
    return D._Scene(b, D._texts(b, p), {f.uuid}, 0.0).lost(_ink(p, ref))


def test_a_drawing_is_known_by_its_contents(tmp_path):
    p = _board(tmp_path, _fp("ART", 110, 125, 3, 2), _fp("R99", 120, 126, 3, 2), _fp("LOGO1", 130, 125, 3, 2, extra=PAD),
               _fp("LOGO2", 130, 128, 3, 2, ("SilkS", "CrtYd")), _fp("LOGO3", 135, 125, 3, 2, ("SilkS", "Cu")),
               _fp("LOGO4", 135, 128, 3, 2, ("SilkS", "Mask")), _fp("LOGO5", 105, 125, 3, 2, ("Fab",)), _fp("MODULE", 105, 128, 3, 2, ("SilkS", "Fab")),
               _fp("LID", 110, 128, 3, 2, extra=LID), _fp("MARK", 115, 128, 3, 2, extra=CU_TEXT))
    assert sorted(f.ref for f in D.drawings(load(p))) == ["ART", "R99"]


def test_a_drawing_takes_no_room_unless_locked_or_named_by_an_intent(tmp_path):
    p = _board(tmp_path, _fp("ART", 120, 115, 39, 29), _fp("PIN", 110, 125, 3, 2, locked=True))
    b = load(p)
    P = Problem.build(b)
    by = {q.ref: q for q in P.parts}
    assert not by["ART"].movable and not any("ART" in o.why for o in P.obstacles)
    assert any("PIN" in o.why for o in P.obstacles)
    without = Problem.build(load(_board(tmp_path / "b", _fp("PIN", 110, 125, 3, 2, locked=True))))
    assert P.utilization() == without.utilization()
    assert {q.ref: q for q in Problem.build(b, placed_drawings={by["ART"].uuid}).parts}["ART"].movable


def test_a_staged_drawing_goes_to_a_clear_spot(tmp_path):
    src = _board(tmp_path / "in", _fp("ART", 170, 130, 6, 4), staged=("C5",))
    out = _board(tmp_path / "out", _fp("ART", 170, 130, 6, 4))
    before = _by_ref(out)
    rep = D.settle(out, src)
    after = _by_ref(out)
    assert rep["placed"] == 1 and after["ART"].on_board and _lost(out, "ART") == 0.0
    assert {r: (f.x, f.y, f.rot) for r, f in after.items() if r != "ART"} == \
        {r: (f.x, f.y, f.rot) for r, f in before.items() if r != "ART"}


def test_a_staged_drawing_is_upright_as_its_side_is_read(tmp_path):
    """The task's grid has no angle of its own: 0 on the front, 180 on the back (as the file counts a flipped part)."""
    arts = _fp("ART", 170, 130, 6, 4), _fp("BACK", 170, 140, 6, 4, side="B")
    src = _board(tmp_path / "in", *arts, staged=("C5",))
    out = _board(tmp_path / "out", *arts)
    assert D.settle(out, src)["placed"] == 2
    at = _by_ref(out)
    assert at["ART"].rot % 360 == 0 and at["BACK"].rot % 360 == 180 and at["BACK"].side == "B"
    assert _lost(out, "BACK") == 0.0


def test_mask_zones_and_margin_lines_are_missed(tmp_path):
    free = _fp("FREE", 134, 126, 5, 3)
    zone = ('\t(zone\n\t\t(net 0)\n\t\t(net_name "")\n\t\t(layer "F.Mask")\n\t\t(uuid "00000000-0000-4000-9050-000000000001")\n'
            '\t\t(hatch edge 0.5)\n\t\t(connect_pads (clearance 0))\n\t\t(min_thickness 0.1)\n\t\t(polygon\n\t\t\t(pts (xy 133 125) (xy 135 125) (xy 135 127) (xy 133 127))\n\t\t)\n\t)\n')
    margin = ('\t(gr_line\n\t\t(start 134 120)\n\t\t(end 134 129)\n\t\t(stroke (width 0.1) (type solid))\n\t\t(layer "Margin")\n'
              '\t\t(uuid "00000000-0000-4000-9051-000000000001")\n\t)\n')
    for name, extra in (("zone", zone), ("margin", margin)):
        out = _board(tmp_path / name, free, extra)
        assert _lost(out, "FREE") > 0, name
    assert _lost(_board(tmp_path / "plain", free), "FREE") == 0.0


def test_a_label_that_names_one_part_goes_to_it(tmp_path):
    text = ('\t\t(fp_text user "Y1"\n\t\t\t(at 0 0 0)\n\t\t\t(layer "F.SilkS")\n\t\t\t(uuid "00000000-0000-4000-9060-000000000001")\n'
            '\t\t\t(effects (font (size 1 1) (thickness 0.15)))\n\t\t)\n')
    b = load(_board(tmp_path, _fp("LBL", 170, 130, 3, 2, fill="no", extra=text)))
    f = {x.ref: x for x in b.footprints}
    d = D._Drawing(f["LBL"], [dict(owner=f["LBL"].uuid, layer="F.SilkS", text="Y1", polys=[])])
    at = D._named(b, d)
    assert at is not None and abs(at[0] - f["Y1"].x) < 5 and abs(at[1] - f["Y1"].y) < 5
    d.texts[0]["text"] = "HELLO"
    assert D._named(b, d) is None


def test_a_clear_drawing_stays_and_a_covered_one_moves_to_the_nearest_clear_spot(tmp_path):
    arts = _fp("FREE", 134, 126, 5, 3), _fp("HIT", 113, 121, 3, 2)
    src = _board(tmp_path / "in", *arts, staged=("C4", "C5", "Y1"))       # C4 comes to lie on HIT
    out = _board(tmp_path / "out", *arts)
    rep = D.settle(out, src)
    at = _by_ref(out)
    assert rep["kept"] == 1 and (at["FREE"].x, at["FREE"].y) == (134, 126)
    assert rep["placed"] == 1 and _lost(out, "HIT") == 0.0
    assert abs(at["HIT"].x - 113) + abs(at["HIT"].y - 121) < 8
    assert 0 < rep["moved_mm"]["HIT"] < 8 and "FREE" not in rep["moved_mm"]


def test_what_the_designer_drew_over_a_drawing_is_no_conflict(tmp_path):
    """Its own caption in a frame, and a part that has not moved."""
    arts = _fp("FRAME", 113, 122, 6, 6), _fp("CAPTION", 113, 122, 2, 1)
    src, out = _board(tmp_path / "in", *arts), _board(tmp_path / "out", *arts)
    text = out.read_text()
    assert D.settle(out, src)["kept"] == 2 and out.read_text() == text


def test_drawings_one_in_another_move_as_one(tmp_path):
    arts = _fp("FRAME", 113, 122, 6, 6, fill="no"), _fp("CAPTION", 113.4, 121, 0.6, 0.6)
    src = _board(tmp_path / "in", *arts, staged=("C4", "C5", "Y1"))
    out = _board(tmp_path / "out", *arts)
    assert D.settle(out, src)["placed"] == 2
    at = _by_ref(out)
    assert (at["FRAME"].x, at["FRAME"].y) != (113, 122)
    assert at["CAPTION"].x - at["FRAME"].x == pytest.approx(0.4) and at["CAPTION"].y - at["FRAME"].y == pytest.approx(-1)


def test_no_clear_spot_is_reported_and_nothing_is_dropped(tmp_path):
    arts = _fp("WIDE", 200, 130, 38, 28), _fp("HUGE", 200, 130, 60, 50)
    src = _board(tmp_path / "in", *arts, staged=("C5",))
    out = _board(tmp_path / "out", *arts)
    rep = {}
    D.finish(rep, out, src)
    at = _by_ref(out)
    assert at["WIDE"].on_board and rep["drawings"]["crowded"]["WIDE"] > 0
    assert (at["HUGE"].x, at["HUGE"].y) == (200, 130) and rep["drawings"]["off_board"] == ["HUGE"]
    assert {h["code"]: h["objects"] for h in rep["hazards"]} == \
        {"drawing_no_room": ["WIDE"], "drawing_under_part": ["WIDE"], "drawing_off_board": ["HUGE"]}


def test_what_a_part_covers_is_told():
    rep = dict(crowded={}, hidden=["ART"], off_board=[])
    assert [(h["code"], h["severity"], h["objects"]) for h in D.hazards(rep)] == [("drawing_under_part", "info", ["ART"])]


def test_a_note_beside_a_finished_layout_and_a_locked_drawing_stay(tmp_path):
    arts = _fp("NOTE", 170, 130, 6, 4), _fp("PIN", 113, 122, 6, 6, locked=True)
    src, out = _board(tmp_path / "in", *arts), _board(tmp_path / "out", *arts)
    text = out.read_text()
    D.settle(out, src)
    assert out.read_text() == text


def test_a_board_without_drawings_is_not_touched(tmp_path):
    src, out = _board(tmp_path / "in"), _board(tmp_path / "out")
    text = out.read_text()
    rep = {}
    D.finish(rep, out, src)
    assert rep == {} and out.read_text() == text


def _place(d, monkeypatch, *extra):
    from haslam import budget
    monkeypatch.setattr(budget, "_clock", None)      # a run of its own: its ceiling is not the last one's
    src = _board(d, *extra, staged=("C1", "C3", "C4", "C5", "Y1", "D1"))
    out, rep = d / "out" / "board.kicad_pcb", d / "report.json"
    main(["place", str(src), str(out), "--time", "45", "--seed", "1", "--writer", "sexpr", "--report", str(rep)])
    return json.loads(rep.read_text()), out


def test_a_drawing_changes_nothing_for_the_circuit(tmp_path, monkeypatch):
    # A cold JIT compile can exhaust the first placement's wall ceiling.
    # Give both counted-work runs the same compiled kernels as layout.sh.
    from haslam.place import engine, warm
    if engine.HAVE_NUMBA and not engine.numba.config.DISABLE_JIT:
        warm._exercise(engine)
    _, plain = _place(tmp_path / "a", monkeypatch)
    rep, out = _place(tmp_path / "b", monkeypatch, _fp("BIG", 200, 130, 60, 50), _fp("ART", 200, 130, 5, 3))
    pose = lambda p: {r: (f.x, f.y, f.rot) for r, f in _by_ref(p).items() if r not in ("BIG", "ART")}  # noqa: E731
    assert pose(out) == pose(plain)
    assert rep["drawings"]["placed"] == 1 and rep["drawings"]["off_board"] == ["BIG"] and _lost(out, "ART") == 0.0
