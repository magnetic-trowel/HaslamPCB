# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Pads stay where a track can end on them (haslam.place.reach): not wholly inside a rule area that
forbids tracks, nor on the strip a Margin line cuts off the board. Regression: netted pads were placed
in areas that forbid only tracks and vias and beyond a Margin rectangle, legal for the placer, and
their nets stayed open in every run."""
import pytest

from haslam.board.kicad_file import load
from haslam.place.anneal import Annealer
from haslam.place.legalize import exact_check, legalize
from haslam.place.problem import Problem
from haslam.place.state import State, grid_violations

pytestmark = pytest.mark.usefixtures("work_budget")
ALL = ("tracks", "vias", "copperpour")


def _area(pts, forbid=ALL, layers=("F.Cu", "B.Cu"), n=0):
    rules = " ".join(f"({k} {'not_allowed' if k in forbid else 'allowed'})"
                     for k in ("tracks", "vias", "pads", "copperpour", "footprints"))
    x0, y0, x1, y1 = pts
    return (f'(zone (net 0) (net_name "") (layers {" ".join(chr(34) + l + chr(34) for l in layers)}) '
            f'(uuid "00000000-0000-4000-8000-0000000a{n:04d}") (name "area{n}") (hatch edge 0.5) '
            f'(keepout {rules}) (polygon (pts (xy {x0} {y0}) (xy {x1} {y0}) (xy {x1} {y1}) (xy {x0} {y1}))))')


def _part(ref, x, y, nets, n, locked=False, kind="smd", extra=""):
    """Two 1 x 1 mm pads 2 mm apart (1.6 mm holes' rings when kind is thru_hole)."""
    ly, dr = ('"F.Cu" "F.Mask"', "") if kind == "smd" else ('"*.Cu" "*.Mask"', "(drill 0.5) ")
    s = (f'(footprint "t:R" (layer "F.Cu") (uuid "00000000-0000-4000-8000-{n:012d}") (at {x} {y})'
         f'{" (locked yes)" if locked else ""}'
         f' (property "Reference" "{ref}" (at 0 0 0) (layer "F.Fab") (uuid "00000000-0000-4000-8001-{n:012d}"))'
         ' (fp_rect (start -1.75 -0.75) (end 1.75 0.75) (stroke (width 0.05) (type solid)) (fill no) (layer "F.CrtYd"))')
    for k, net in enumerate(nets):
        nn = f'(net {("GND", "A", "B").index(net) + 1} "{net}")' if net else ""
        s += (f' (pad "{k + 1}" {kind} {"rect" if kind == "smd" else "circle"} (at {2 * k - 1} 0) (size 1 1) {dr}'
              f'(layers {ly}) {nn})')
    return s + extra + ")"


def _board(tmp_path, items, margin=(), size=20):
    s = ['(kicad_pcb (version 20240108) (generator "pcbnew")',
         '(layers (0 "F.Cu" signal) (31 "B.Cu" signal) (44 "Edge.Cuts" user) (45 "Margin" user) '
         '(39 "F.Mask" user) (49 "F.Fab" user) (47 "F.CrtYd" user))',
         '(setup (pad_to_mask_clearance 0))', '(net 0 "")', '(net 1 "GND")', '(net 2 "A")', '(net 3 "B")',
         f'(gr_rect (start 0 0) (end {size} {size}) (stroke (width 0.05) (type solid)) (fill no) (layer "Edge.Cuts"))']
    for x0, y0, x1, y1 in margin:
        s.append(f'(gr_rect (start {x0} {y0}) (end {x1} {y1}) (stroke (width 0.1) (type solid)) (fill no) (layer "Margin"))')
    f = tmp_path / "reach.kicad_pcb"
    f.write_text("\n".join(s + list(items) + [")"]))
    b = load(f)
    b.rules.track_min = 0.2
    b.rules.via_min = 0.6
    return b


def _at_input(P):
    st = State(P)
    for p in P.parts:
        if p.movable:
            st.X[p.i], st.Y[p.i] = P.grid_of(p.x0, p.y0)
            st.K[p.i] = 0
    return st


def _judge(tmp_path, items, ref="R1", **kw):
    """(exact findings, grid verdict) of part `ref` where the file puts it."""
    P = Problem.build(_board(tmp_path, items, **kw))
    st = _at_input(P)
    i = next(p.i for p in P.parts if p.ref == ref)
    found = [v for v in exact_check(P, st, parts=[i]) if v["type"] == "pad_unreachable"]
    return bool(found), bool(P.region_cells(i, int(st.X[i]), int(st.Y[i]), int(st.K[i])))


FAR = _part("J1", 16, 16, ("GND", "A"), 9, locked=True)
R1 = _part("R1", 5, 5, ("GND", "A"), 1)
OVER = (2, 2, 8, 8)


def test_a_netted_pad_inside_a_no_track_area_is_refused_in_grid_and_exact_check(tmp_path):
    assert _judge(tmp_path, [R1, FAR, _area(OVER)]) == (True, True)
    assert _judge(tmp_path, [R1, FAR]) == (False, False)


def test_an_area_that_lets_tracks_pass_is_no_obstacle(tmp_path):
    assert _judge(tmp_path, [R1, FAR, _area(OVER, forbid=("vias", "copperpour"))]) == (False, False)


def test_a_pad_that_sticks_out_of_the_area_by_half_a_track_is_reachable(tmp_path):
    # pads span x 3.5..4.5 and 5.5..6.5; a 0.2 mm track ends on pad 2 once its centre is 0.1 mm past the area
    assert _judge(tmp_path, [R1, FAR, _area((4.6, 2, 5.9, 8))]) == (False, False)
    assert _judge(tmp_path, [R1, FAR, _area((4.8, 2, 6.45, 8))])[0]          # 0.05 mm out: too little
    assert not _judge(tmp_path, [R1, FAR, _area((4.8, 2, 6.35, 8))])[0]


def test_areas_on_some_layers(tmp_path):
    front, back = _area(OVER, layers=("F.Cu",)), _area(OVER, layers=("B.Cu",))
    drilled = _part("R1", 5, 5, ("GND", "A"), 1, kind="thru_hole")
    assert _judge(tmp_path, [R1, FAR, back]) == (False, False)
    assert _judge(tmp_path, [R1, FAR, front]) == (True, True)
    assert _judge(tmp_path, [drilled, FAR, front]) == (False, False)          # leaves on the back
    assert _judge(tmp_path, [drilled, FAR, front, _area(OVER, layers=("B.Cu",), n=1)]) == (True, True)


def test_an_island_inside_areas_needs_a_layer_a_via_can_reach(tmp_path):
    ring = [(1, 1, 9, 2), (1, 8, 9, 9), (1, 1, 2, 9), (8, 1, 9, 9)]
    walls = [_area(r, layers=("F.Cu",), n=k) for k, r in enumerate(ring)]
    assert _judge(tmp_path, [R1, FAR] + walls) == (False, False)              # a via beside the pad, then B.Cu
    floor = _area((1, 1, 9, 9), layers=("B.Cu",), forbid=("vias",), n=8)
    assert _judge(tmp_path, [R1, FAR, floor] + walls, size=40)[0]             # no via fits in: an island


def test_nets_that_need_no_track_may_sit_anywhere(tmp_path):
    lone = _part("R1", 5, 5, ("B", None), 1)
    assert _judge(tmp_path, [lone, FAR, _area(OVER)]) == (False, False)


def test_a_zone_of_the_net_reaches_the_pad_unless_fills_are_forbidden_too(tmp_path):
    r = _part("R1", 5, 5, ("GND", None), 1)
    pour = ('(zone (net 1) (net_name "GND") (layer "F.Cu") (uuid "00000000-0000-4000-8000-0000000b0000") '
            '(hatch edge 0.5) (connect_pads (clearance 0.2)) (min_thickness 0.2) (fill yes) '
            '(polygon (pts (xy 1 1) (xy 19 1) (xy 19 19) (xy 1 19))))')
    assert _judge(tmp_path, [r, FAR, pour, _area(OVER, forbid=("tracks", "vias"))]) == (False, False)
    assert _judge(tmp_path, [r, FAR, pour, _area(OVER)]) == (True, True)


def test_locked_parts_are_not_judged_and_open_the_piece_they_sit_in(tmp_path):
    P = Problem.build(_board(tmp_path, [_part("J2", 5, 5, ("GND", "A"), 1, locked=True), FAR, _area(OVER)]))
    assert not [v for v in exact_check(P, _at_input(P)) if v["type"] == "pad_unreachable"]
    # J2 sits beyond the Margin rectangle: its nets may be used there, others not
    strip = (6, 0.5, 19.5, 19.5)
    j2 = _part("J2", 3, 4, ("GND", "A"), 2, locked=True)
    far = _part("J3", 16, 12, ("B", "B"), 8, locked=True)
    assert _judge(tmp_path, [_part("R1", 3, 10, ("GND", "A"), 1), j2, FAR], margin=[strip]) == (False, False)
    assert _judge(tmp_path, [_part("R1", 3, 10, ("B", None), 1), j2, FAR, far], margin=[strip]) == (True, True)


def test_the_strip_outside_a_margin_rectangle_is_cut_off(tmp_path):
    m = [(6, 0.5, 19.5, 19.5)]
    assert _judge(tmp_path, [_part("R1", 3, 10, ("GND", "A"), 1), FAR], margin=m) == (True, True)
    assert _judge(tmp_path, [_part("R1", 9, 10, ("GND", "A"), 1), FAR], margin=m) == (False, False)
    b = _board(tmp_path, [_part("R1", 3, 10, ("GND", "A"), 1), FAR], margin=m)
    b.rules.severities["copper_edge_clearance"] = "ignore"
    assert not Problem.build(b, severity="board").reach.on


def test_a_margin_line_through_the_middle_closes_neither_half_the_parts_need(tmp_path):
    many = [_part(f"C{k}", 3 + 4 * (k % 4), 2 + 2 * (k // 4), ("GND", "A"), 20 + k) for k in range(32)]
    m = [(-5, 9.9, 25, 10.1)]
    assert _judge(tmp_path, [_part("R1", 5, 16, ("GND", "A"), 1)] + many, margin=m, size=20) == (False, False)
    # a part across that line, both pads on it: which half it belongs to is not known, so it is not refused
    assert _judge(tmp_path, [_part("R1", 5, 10, ("GND", "A"), 1)] + many, margin=m, size=20) == (False, False)
    # few parts: one half holds them all, and copper may not cross the line
    P = Problem.build(_board(tmp_path, [_part("R1", 5, 16, ("GND", "A"), 1)], margin=m))
    assert len(P.reach.comps) > len(P.reach.open)


def test_a_wall_between_two_regions_closes_neither(tmp_path):
    """An isolation gap: both sides are board to use (barriers prices the nets that cross)."""
    wall = _area((9, 0, 10, 20))
    assert _judge(tmp_path, [_part("R1", 4, 10, ("GND", "A"), 1), FAR, wall]) == (False, False)


def test_an_area_owned_by_a_movable_part_counts_against_other_parts_only(tmp_path):
    own = " " + _area((3, 3, 7, 7))
    owner = _part("U1", 5, 9, ("GND", "A"), 1, extra=own)
    P = Problem.build(_board(tmp_path, [owner, _part("R1", 5, 5, ("GND", "A"), 2), FAR]))
    found = [v for v in exact_check(P, _at_input(P)) if v["type"] == "pad_unreachable"]
    assert [sorted(v["refs"]) for v in found] == [["R1", "U1"]]


def test_a_part_without_a_legal_pose_keeps_no_rule(tmp_path):
    P = Problem.build(_board(tmp_path, [R1, _part("J1", 16, 16, ("GND", "A"), 9), _area((-1, -1, 21, 21))]))
    st = _at_input(P)
    assert {P.parts[i].ref for i in P.reach_waived} == {"R1", "J1"}
    assert not [v for v in exact_check(P, st) if v["type"] == "pad_unreachable"]
    assert any("no place on the board" in n for n in P.notes)


def test_a_board_without_such_features_is_unchanged(tmp_path):
    P = Problem.build(_board(tmp_path, [R1, FAR]))
    assert not P.reach.on and P.thru_tabs == [] and all(r.g_thru == () for p in P.parts for r in p.rots)


def test_annealer_and_legalizer_bring_the_pads_out(tmp_path):
    parts = [_part(f"R{k}", 5, 3 + 2 * k, ("GND", "A"), k) for k in range(1, 4)]
    b = _board(tmp_path, parts + [_part("J1", 16, 16, ("GND", "A"), 9, locked=True), _area((1, 1, 9, 14))])
    P = Problem.build(b)
    st = _at_input(P)
    cells = lambda s: sum(P.region_cells(i, int(s.X[i]), int(s.Y[i]), int(s.K[i])) for i in P.mov)  # noqa: E731
    assert cells(st) > 0
    a = Annealer(P, st, terms=None, seed=0, w_cong=0.0)
    a.run(cpu_s=60.0, max_moves=4000)
    a.write_back()
    assert cells(st) == 0
    st = _at_input(P)
    legalize(P, st, time_s=20.0, workers=1, seed=0)
    assert not grid_violations(st) and exact_check(P, st) == []


def test_a_padstack_is_judged_by_each_layers_own_copper(tmp_path):
    """The exact check hands over the copper of the part's own side; a layer whose shape the padstack does
    not state has the pad's base shape."""
    import shapely
    P = Problem.build(_board(tmp_path, [_part("R1", 5, 5, ("GND", "A"), 1, kind="thru_hole"), FAR, _area(OVER, layers=("F.Cu",))]))
    p = next(p for p in P.parts if p.ref == "R1")
    p.fp.pads[0].layer_shapes = {"F.Cu": dict(shape="circle", size=(3.0, 3.0), rratio=0.0)}
    pose = (p.x0, p.y0, p.rot0, p.side)
    side = [(shapely.Point(4, 5).buffer(1.5), 0, p.fp.pads[0]), (shapely.Point(6, 5).buffer(0.5), 1, p.fp.pads[1])]
    got = dict(P.reach._copper(p.fp, [0], pose, side))
    assert got["F.Cu"].bounds[2] - got["F.Cu"].bounds[0] == pytest.approx(3.0, abs=0.01)
    assert got["B.Cu"].bounds[2] - got["B.Cu"].bounds[0] == pytest.approx(1.0, abs=0.01)
