# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""The layout kit on a small made-up board: placement by relation, routing, ground, and what it reports when something does not fit."""
import json
import math

import pytest

pytest.importorskip("numba")
from shapely.geometry import LineString, Point, Polygon, box

from haslam.layout import arrange, copper, explore, intent, measure
from haslam.layout.design import Board, By, Design, DesignError, describe, kicad, line_impedance, line_width, open_board
from haslam.layout.maze import Router, _Run

CLEAR = 0.15


def _box(x0, y0, x1, y1):
    return [[[x0, y0], [x1, y0], [x1, y1], [x0, y1]]]


def _pad(number, net, x, y, w=1.0, h=0.6, drill=0.0, bare=False):
    shape = _box(x - w / 2, y - h / 2, x + w / 2, y + h / 2)
    layers = {} if bare else {"F": [shape], "B": [shape]} if drill else {"F": [shape]}
    return dict(num=str(number), net=net, fn="", x=x, y=y, shape=layers, drill=drill, np=bare, clr=0)


def _part(ref, pads, w, h, x=0, y=0, locked=False):
    return dict(ref=ref, value="", lib="", locked=locked, x=x, y=y, rot=0, side="F", pads=pads, court=[_box(-w / 2, -h / 2, w / 2, h / 2)])


def _chip(ref, nets):
    """Two rows of four, pin 1 top left, counter-clockwise."""
    at = [(-2.5, -1.9 + 1.27 * i) for i in range(4)] + [(2.5, 1.9 - 1.27 * i) for i in range(4)]
    return _part(ref, [_pad(i + 1, n, x, y) for i, (n, (x, y)) in enumerate(zip(nets, at))], 6.5, 5.4)


def _small(ref, a, b):
    return _part(ref, [_pad(1, a, -0.75, 0, 0.7, 0.8), _pad(2, b, 0.75, 0, 0.7, 0.8)], 2.4, 1.2)


def _board(**more):
    parts = [_part("J1", [_pad(1, "VIN", 0, -1.27, 1.6, 1.6, 0.9), _pad(2, "GND", 0, 1.27, 1.6, 1.6, 0.9)], 3, 6, 2.5, 10, locked=True),
             _part("H1", [_pad("", "", 0, 0, drill=3.0, bare=True)], 5, 5, 27, 3, locked=True),
             _chip("U1", ["VIN", "A", "B", "GND", "C", "D", "GND", "VIN"]), _chip("U2", ["VIN", "D", "C", "GND", "B", "A", "GND", "VIN"]),
             _small("C1", "VIN", "GND"), _small("C2", "VIN", "GND"), _small("R1", "A", "GND")]
    one = dict(width=0.25, clr=CLEAR, via=0.6, drill=0.3)
    return Board({**dict(parts=parts, outline=[_box(0, 0, 30, 20)], nets={n: one for n in ("VIN", "GND", "A", "B", "C", "D")}, keep=[], copper=2,
                         rules=dict(clr=CLEAR, width=0.15, via=0.5, drill=0.3, ring=0.1, edge=0.3, hole=0.2, h2h=0.25)), **more})


PLACE = """
PLACE = {'U1': (11, 9, 0), 'U2': (22, 11, 0), 'C1': by(1, 'U1.1', 'N', turn=90), 'C2': by(1, 'U2.1', 'N', turn=90), 'R1': by(1, 'U1.2', 'W')}
# --- COPPER
"""


def _design(tmp_path, text, board=None, name="a.py"):
    (tmp_path / name).write_text(text)
    board = board or _board()
    return board, Design(tmp_path / name, board)


def _plan(tmp_path, text, board=None):
    board, design = _design(tmp_path, text, board)
    plan, faults = copper.plan(board, design, log=lambda *_: None)
    return board, plan, faults


def _shapes(board, plan):
    """[(net, layer, shape)] of all copper but the pours."""
    out = [(q["net"] or f"{p.ref}.{q['num']}", layer, g) for p, q, c in board.pads() for layer, g in c.items()]
    out += [(n, layer, LineString(pts).buffer(w / 2)) for n, layer, w, pts in plan["tracks"]]
    return out + [(n, layer, Point(x, y).buffer(d / 2)) for n, x, y, d, _ in plan["vias"] for layer in "FB"]


def _joined(shapes, net):
    """Number of separate pieces of a net, through vias and drilled pads."""
    mine = [(layer, g) for n, layer, g in shapes if n == net]
    parent = list(range(len(mine)))

    def find(a):
        while parent[a] != a:
            a = parent[a]
        return a
    for i, (k, g) in enumerate(mine):
        for j, (m, h) in enumerate(mine[:i]):
            if (k == m and g.distance(h) < 1e-3) or (k != m and g.equals(h)):
                parent[find(i)] = find(j)
    return len({find(i) for i in range(len(mine))})


# -- placement --------------------------------------------------------------------------------------------------------

def test_by_puts_the_pad_opposite_its_target(tmp_path):
    board, design = _design(tmp_path, PLACE)
    assert design.notes == []
    r1, u1 = board.pin("R1.1"), board.pin("U1.2")
    assert r1[1] == pytest.approx(u1[1], abs=0.15) and r1[0] < u1[0]
    assert board.pin("R1.2")[0] < r1[0]                   # the body lies away from the target
    c1 = board.pin("C1.1"), board.pin("C1.2")
    assert c1[0][1] == pytest.approx(c1[1][1])            # turned a quarter
    assert not board.parts["C1"].body().intersects(board.parts["U1"].body())


def test_by_waits_for_the_part_it_refers_to_and_names_a_circle():
    board = _board()
    notes = board.place({"C1": By("1", "U1.1", "W"), "U1": (15, 10, 0)})
    assert board.pin("C1.1")[0] < board.pin("U1.1")[0] and notes == ["not placed: C2 R1 U2"]
    with pytest.raises(DesignError, match="never placed: C1 -> C2.1, C2 -> C1.1"):
        _board().place({"C1": By("1", "C2.1", "W"), "C2": By("1", "C1.1", "W")})


def test_overlap_and_edge_are_reported():
    notes = " | ".join(_board().place({"U1": (11, 9, 0), "U2": (12, 9, 0), "C1": (0.5, 1, 0)}))
    assert "OVERLAP U1 U2" in notes and "C1: pads outside the board" in notes


@pytest.mark.parametrize("x", (12.4, 12.36))
def test_a_near_miss_is_snapped(x):
    board = _board()
    notes = board.place({"C1": (10, 10, 0), "C2": (x, 10, 0)})
    assert any("C2: snapped" in n for n in notes) and not any("C1" in n for n in notes)
    assert board.parts["C2"].body().distance(board.parts["C1"].body()) >= 0.015 and abs(board.parts["C2"].pose[0] - x) < 0.075


def test_a_larger_overlap_is_named():
    notes = " | ".join(_board().place({"C1": (10, 10, 0), "C2": (12.3, 10, 0)}))
    assert "OVERLAP" in notes and "snapped" not in notes


def test_a_drilled_pad_through_a_body_on_the_other_side_is_named():
    assert any("drilled pad" in n for n in _board().place({"C1": (2.5, 9, 0, "B")}))


def test_line_impedance_meets_the_known_limits():
    # plane far away: a coplanar line in air; wide track over a near plane: parallel plates with their fringe of 0.44 h a side
    assert line_impedance(1.0, 0.2, 1e3, 1.0) == pytest.approx(30 * math.pi * _coplanar(1.0 / 1.4), rel=0.01)
    assert line_impedance(10, 1e3, 1, 4.0) == pytest.approx(376.7 / 2 / 10.88, rel=0.03)
    assert line_impedance(line_width(50, 0.3, 1.51, 4.5), 0.3, 1.51, 4.5) == pytest.approx(50)


def _coplanar(k):
    from scipy.special import ellipk
    return ellipk(1 - k * k) / ellipk(k * k)


def test_a_turned_part_follows_kicad():
    board = _board()
    board.place({"U1": (10, 10, 90)})                      # counter-clockwise with y down: pin 1 goes to the lower left
    assert board.pin("U1.1") == (8.1, 12.5)
    board.place({"U1": (10, 10, 0, "B")})
    assert set(board.parts["U1"].copper(board.parts["U1"].pads[0])) == {"B"}


def test_a_variant_adds_to_its_base(tmp_path):
    (tmp_path / "a.py").write_text(PLACE + "WIDTH = {'VIN': .5}\nVIAS = [('GND', 5, 5)]\n")
    _, d = _design(tmp_path, "# base: a.py\nPLACE = {'U2': (20, 11, 180)}\n# --- COPPER\nWIDTH = {'A': .3}\nVIAS += [('GND', 6, 5)]\n", name="b.py")
    assert d.PLACE["U2"] == (20, 11, 180) and "U1" in d.PLACE
    assert d.WIDTH == {"VIN": .5, "A": .3} and len(d.VIAS) == 2


def test_a_variant_beats_its_base_wherever_it_says_so(tmp_path):
    (tmp_path / "a.py").write_text(PLACE + "WIDTH = {'VIN': .5}\n")
    _, d = _design(tmp_path, "# base: a.py\nWIDTH = {'VIN': .8}\n", name="b.py")
    assert d.WIDTH == {"VIN": .8}
    with pytest.raises(DesignError, match="VIAS belongs below"):
        _design(tmp_path, "# base: a.py\nVIAS = [('GND', 6, 5)]\n# --- COPPER\nFAT = {}\n", name="c.py")


@pytest.mark.parametrize("text, message", [
    ("PLACE = {'U9': (1, 1, 0)}", "no part U9"), (PLACE + "WIDTH = {'VCC': 1}", "WIDTH: no net 'VCC'"),
    (PLACE + "OPT = {'stich': 1}", "OPT: unknown stich"), (PLACE + "POURS = {}", "POURS must be a list"),
    ("PLACE = {'C1': by(1, 'J1.7', 'E')}", "J1 has no pad 7")])
def test_mistakes_are_named(tmp_path, text, message):
    with pytest.raises(DesignError, match=message):
        _plan(tmp_path, text)


def test_under_is_the_free_area_between_the_pad_rows():
    board = _board()
    board.place({"U1": (10, 10, 0)})
    free = board.under("U1")
    assert free.area > 10 and not any(free.intersects(g) for g in board.parts["U1"].copper(board.parts["U1"].pads[0]).values())


def test_description_names_parts_and_nets():
    text = describe(_board())
    assert "J1" in text and "LOCKED at (2.5,10,0)F" in text and "VIN: J1.1 U1.1" in text


def test_a_logo_and_printed_text(tmp_path):
    board = _board(texts=[dict(text="SWD", layer="B.Silkscreen", x=3, y=4)], parts=[_part("G1", [], 4, 4)])
    assert board.place({"G1": (5, 5, 0)}) == [] and "printed on B.Silkscreen: 'SWD'(3.0,4.0)" in describe(board)


def test_four_layers_are_refused():
    with pytest.raises(DesignError, match="4 copper layers"):
        _board(copper=4)


# -- copper -----------------------------------------------------------------------------------------------------------

def test_everything_is_connected_with_clearance(tmp_path):
    board, plan, faults = _plan(tmp_path, PLACE)
    assert faults == []
    shapes = _shapes(board, plan)
    for net in ("VIN", "A", "B", "C", "D"):
        assert _joined(shapes, net) == 1, net
    for i, (n, layer, g) in enumerate(shapes):
        for m, other, h in shapes[:i]:
            assert n == m or layer != other or g.distance(h) >= CLEAR - 1e-6, (n, m, layer)
    hole = Point(27, 3).buffer(1.5)
    assert all(g.distance(hole) >= 0.2 - 1e-6 for _, _, g in shapes)
    assert all(board.area.buffer(-0.3 + 1e-6).contains(g) for _, _, g in shapes)
    holes = [(x, y) for _, x, y, _, _ in plan["vias"]]
    assert all(Point(a).distance(Point(b)) >= 0.55 for i, a in enumerate(holes) for b in holes[:i])


def test_every_ground_pad_gets_vias_and_the_free_area_is_stitched(tmp_path):
    board, plan, _ = _plan(tmp_path, PLACE)
    vias = [Point(x, y) for n, x, y, _, _ in plan["vias"] if n == "GND"]
    for p, q, c in board.pads():
        if q["net"] == "GND" and not q["drill"]:
            assert sum(v.distance(c["F"]) < 0.7 for v in vias) >= 1, p.ref
    _, sparse, _ = _plan(tmp_path, PLACE + "OPT = {'stitch': 0}")
    assert len(sparse["vias"]) < len(plan["vias"]) / 2
    assert [z["layer"] for z in plan["pours"] if z["net"] == "GND"] == ["B", "F"]


def test_bypass_capacitor_gets_a_direct_link(tmp_path):
    board, plan, _ = _plan(tmp_path, PLACE)
    ends = {board.pin("C1.1"), board.pin("U1.1")}
    assert any(n == "VIN" and {tuple(pts[0]), tuple(pts[-1])} == ends for n, _, _, pts in plan["tracks"])


def test_a_via_with_a_thin_ring_keeps_the_hole_rule(tmp_path):
    thin = dict(width=0.25, clr=0.13, via=0.5, drill=0.3)
    rules = dict(clr=0.13, width=0.15, via=0.5, drill=0.3, ring=0.1, edge=0.3, hole=0.25, h2h=0.25)
    board, plan, faults = _plan(tmp_path, PLACE, _board(nets={n: thin for n in ("VIN", "GND", "A", "B", "C", "D")}, rules=rules))
    assert faults == []
    for n, x, y, _, drill in plan["vias"]:
        hole = Point(x, y).buffer(drill / 2)
        assert all(m == n or g.distance(hole) >= 0.25 - 1e-6 for m, _, g in _shapes(board, plan))


def test_wide_tracks_neck_down_between_fine_pads(tmp_path):
    """0.25 mm tracks at a 0.4 mm pitch keep 0.15 mm only when nothing is left over: they leave the pads narrower."""
    nets = [f"N{i}" for i in range(8)]
    row = lambda ref: _part(ref, [_pad(i + 1, n, 0, 0.4 * i - 1.4, 1.0, 0.2) for i, n in enumerate(nets)], 1.6, 3.6)
    one = dict(width=0.25, clr=CLEAR, via=0.6, drill=0.3)
    board = _board(parts=[row("U1"), row("U2")], nets={n: one for n in (*nets, "GND")})
    board, plan, faults = _plan(tmp_path, "PLACE = {'U1': (8, 10, 0), 'U2': (20, 11, 0)}\nOPT = {'grid': .05}\n", board)
    assert faults == []
    assert {w for _, _, w, _ in plan["tracks"]} == {0.15, 0.25} or {w for _, _, w, _ in plan["tracks"]} == {0.2, 0.25}


def test_only_and_keep_are_obeyed(tmp_path):
    region = box(14.5, 0, 17.5, 17)
    _, plan, faults = _plan(tmp_path, PLACE + "ONLY = {'A': 'F', 'B': 'F'}\nKEEP = [('F', (14.5, 0, 17.5, 17))]\n")
    routed = [(n, layer, LineString(pts)) for n, layer, _, pts in plan["tracks"]]
    assert not any(n in "AB" and layer == "B" for n, layer, _ in routed)
    assert not any(layer == "F" and g.intersects(region) for _, layer, g in routed)


def test_going_on_keeps_what_the_change_does_not_touch(tmp_path):
    _, plan, _ = _plan(tmp_path, PLACE)
    board, d = _design(tmp_path, "# base: a.py\nPLACE = {'R1': (6, 16, 0)}\n", name="b.py")
    again, faults = copper.plan(board, d, lambda *_: None, before=json.loads(json.dumps(plan)))
    old, new = ({n: p for n, plane, p in q["paths"] if not plane} for q in (json.loads(json.dumps(plan)), json.loads(json.dumps(again))))
    assert faults == [] and all(old[n] == new[n] for n in "BCD") and old["A"] != new["A"]


def test_a_filter_capacitor_meets_the_ground_at_the_chip_only(tmp_path):
    parts = [_chip("U1", ["VIN", "A", "B", "GND", "C", "D", "GND", "VIN"]), _small("C1", "A", "GND")]
    text = "PLACE = {'U1': (15, 10, 0), 'C1': (9, 11, 90)}\n# --- COPPER\nSERVES = {'C1': 'U1.2'}\nOPT = {'power': (2, 1)}\n"
    board, plan, faults = _plan(tmp_path, text, _board(parts=parts))
    assert faults == [] and len(plan["moats"]) == 1
    cold, moat = board.parts["C1"].pad(2), Polygon(plan["moats"][0]["poly"])
    assert moat.contains(cold) and not any(n == "GND" and moat.contains(Point(x, y)) for n, x, y, _, _ in plan["vias"])
    shapes = [s for s in _shapes(board, dict(plan, vias=[])) if s[0] == "GND" and s[1] == "F"]
    alone = [(n, k, g) for n, k, g in shapes if not any(g.equals(board.parts["U1"].pad(p)) for p in (4, 7))]
    assert _joined(shapes, "GND") < _joined(alone, "GND") + 2 and _joined(shapes, "GND") == 2      # the pin and the capacitor; the other pin


def test_what_cannot_be_routed_is_named_with_its_place(tmp_path):
    wall = PLACE + "KEEP = [('F', (15, 0, 16, 20)), ('B', (15, 0, 16, 20))]\n"
    board, plan, faults = _plan(tmp_path, wall)
    lost = {f.split()[1] for f in faults if f.startswith("UNROUTED")}
    assert lost == {"VIN", "A", "B", "C", "D"}
    assert all("(" in f for f in faults)


def test_hand_copper_too_near_a_pad_is_named(tmp_path):
    _, _, faults = _plan(tmp_path, PLACE + "TRACKS = [('A', 'F', .3, 'U1.2', 'U1.3')]\n")
    assert any("is 0.00 mm from U1.3" in f for f in faults)
    board, design = _design(tmp_path, PLACE + "TRACKS = [('A', 'F', .3, 'U1.2', 'U1.3')]\n")
    assert copper.check_hand(board, design) == faults


def test_hand_copper_that_just_misses_its_clearance_is_snapped(tmp_path):
    said = []                                               # U1.2's pad ends at y 8.07: a via of 0.6 needs its centre at 8.52
    board, d = _design(tmp_path, PLACE + "VIAS = [('GND', 8.5, 9.29)]\n")
    pad = board.parts["U1"].pad(3).bounds
    d.VIAS[:] = [("GND", 8.5, pad[3] + 0.3 + CLEAR - 0.03)]
    assert copper.check_hand(board, d, said.append) == [] and any("snapped" in s for s in said)
    d.VIAS[:] = [("GND", 8.5, pad[3] + 0.3 + CLEAR - 0.12)]
    assert any("from U1.3" in f for f in copper.check_hand(board, d))
    d.VIAS[:], said[:] = [], []
    d.TRACKS[:] = [("GND", "F", 0.5, "U1.4", (8.5, pad[3] + 0.25 + CLEAR - 0.02), (4, pad[3] + 0.25 + CLEAR - 0.02))]
    copper.check_hand(board, d, said.append)
    assert any("snapped" in s or "narrowed" in s for s in said)


@pytest.mark.parametrize("hole", [_box(12, 14, 18, 16)[0], [[15 + 2 * math.cos(a / 8), 15 + 2 * math.sin(a / 8)] for a in range(50)],
                                  [[12, 14], [18, 14], [18, 17], [16, 17], [16, 15], [12, 15]]])
def test_vias_keep_their_distance_from_a_cut_out(tmp_path, hole):
    board, plan, _ = _plan(tmp_path, PLACE + "OPT = {'stitch': 1}\n", _board(outline=[_box(0, 0, 30, 20) + [hole]]))
    cut = Polygon(hole)
    assert plan["vias"] and all(cut.distance(Point(x, y)) >= 0.3 + 0.3 for _, x, y, _, _ in plan["vias"])
    assert any(cut.distance(Point(x, y)) < 1.5 for _, x, y, _, _ in plan["vias"])
    d = Design(tmp_path / "a.py", board)
    d.TRACKS[:] = [("A", "F", 0.3, (15, 12), (15, 18))]
    assert any("cut-out" in f for f in copper.check_hand(board, d))


def test_hand_copper_in_a_keepout_is_named(tmp_path):
    keep = dict(poly=[_box(5, 14, 9, 18)], layers=["F", "B"], tracks=True, vias=True, pour=False, ref="")
    board, d = _design(tmp_path, PLACE + "VIAS = [('GND', 7, 16)]\nTRACKS = [('A', 'F', .25, (3, 16), (12, 16))]\n", _board(keep=[keep]))
    text = " ".join(copper.check_hand(board, d))
    assert "without vias" in text and "without tracks" in text


def test_vias_go_into_an_exposed_pad_not_into_a_capacitors(tmp_path):
    chip = _part("U1", [_pad(1, "A", -2, -1), _pad(2, "A", -2, 1), _pad(3, "A", 2, 1), _pad(4, "A", 2, -1), _pad(5, "GND", 0, 0, 2, 2)], 6, 4)
    capacitor = _part("C1", [_pad(1, "A", -2, 0, 2, 2), _pad(2, "GND", 2, 0, 2, 2)], 7, 3)
    board, plan, _ = _plan(tmp_path, "PLACE = {'U1': (8, 10, 0), 'C1': (20, 10, 0)}\n", _board(parts=[chip, capacitor]))
    inside = lambda p, q: sum(board.parts[p].pad(q).contains(Point(x, y)) for _, x, y, _, _ in plan["vias"])
    assert inside("U1", 5) >= 4 and inside("C1", 2) == 0
    rule = dict(ref="", poly=[_box(5, 7, 11, 13)], layers=["F", "B"], tracks=False, vias=True, pour=False)
    board, plan, _ = _plan(tmp_path, "PLACE = {'U1': (8, 10, 0), 'C1': (20, 10, 0)}\n", _board(parts=[chip, capacitor], keep=[rule]))
    assert inside("U1", 5) == 0


def test_a_pour_goes_round_a_through_hole_pad(tmp_path):
    board, plan, _ = _plan(tmp_path, PLACE + "POURS = [('VIN', 'F', (2.5, 8, 8, 9))]\n")
    area = Polygon(next(z for z in plan["pours"] if z["prio"])["poly"])
    assert area.contains(board.parts["J1"].pad(1).buffer(0.6))


def test_a_strip_joins_two_pads(tmp_path):
    board, plan, faults = _plan(tmp_path, PLACE + "POURS = [('GND', 'F', strip('U1.7', (15, 9), 'U1.4', 1.2))]\n")
    area = Polygon(next(z for z in plan["pours"] if z["prio"])["poly"])
    assert faults == [] and all(area.contains(Point(board.pin(p))) for p in ("U1.7", "U1.4"))


def test_a_ground_area_cut_off_by_a_pour_is_tied_or_reported(tmp_path):
    ring = "[(18, 1), (24, 1), (24, 5), (18, 5), (18, 1.6), (18.6, 1.6), (18.6, 4.4), (23.4, 4.4), (23.4, 1.6), (18, 1.6)]"
    _, plan, faults = _plan(tmp_path, PLACE + f"POURS = [('VIN', 'F', {ring})]\nVIAS = [('GND', 21, 3)]\n")
    assert not any("ISLAND" in f for f in faults)           # the via reaches the plane below


def test_no_stitching_via_is_left_in_cut_off_copper(tmp_path):
    ring = lambda layer: "".join(f"('C', '{layer}', {b})," for b in ((18, 1, 24, 1.6), (18, 4.4, 24, 5), (18, 1, 18.6, 5), (23.4, 1, 24, 5)))
    _, plan, faults = _plan(tmp_path, PLACE + f"POURS = [{ring('F')}{ring('B')}]\nOPT = {{'stitch': 1}}\n")
    assert not any(18.6 < x < 23.4 and 1.6 < y < 4.4 for n, x, y, _, _ in plan["vias"] if n == "GND")


def test_the_pickup_names_the_net_and_the_pads_it_passes():
    J = {"U1.3": [1, 0], "C1.2": [-1, 0], "U1.5": [-1, 0], "R1.1": [1, 0]}
    dv = {"U1.3": [0.9, 0], "C1.2": [0, 0], "U1.5": [0, 0], "R1.1": [0.1, 0]}
    result = dict(observations=[dict(scope=dict(kind="victim", observer="v", source="s"), transfer=dict(edge=dict(J=J, dv=dv)))])
    nets = {"U1.3": "GND", "C1.2": "GND", "U1.5": "FB", "R1.1": "FB"}
    assert measure.pickup(result, nets) == {("v", "s"): "GND 90% (U1.3 .. C1.2), FB 10% (U1.5 .. R1.1)"}


def test_router_survives_a_search_at_settled_pressure():
    """Float32 distances once lost the small steps beside a large conflict price, and the search never ended."""
    r = Router(box(0, 0, 20, 20), 0.1, 0.15, 0.3, 0.6, 0.15, {0.25}, 1.5)
    for k in range(12):
        for x, name in ((1, "a"), (19, "b")):
            shape = box(x - 0.2, 9 + 0.1 * k, x + 0.2, 9.08 + 0.1 * k)
            r.terminal(shape, f"n{k}", (0,), f"{name}{k}")
    r.keep_out(box(9, 0, 10, 9.4), 0)
    r.keep_out(box(9, 10.4, 10, 20), 0)
    for k in (0, 1):
        r.no_via(box(0, 0, 20, 20), 0)
    found = r.run([(f"n{k}", [2 * k, 2 * k + 1], False) for k in range(12)], {}, {}, 2.0, 15, log=lambda *_: None)
    assert 0 < len(found.failed) < 12


# -- intent and exploration -------------------------------------------------------------------------------------------

INTENT = """
flow: J1 > U1 > U2
cap C1 at U1.1, C2 at U2.1
near: R1 U1.2
precious: A
clocked: U1 20 mA 1 MHz / U2
"""


def _read(tmp_path, text, board=None):
    (tmp_path / "a.intent").write_text(text)
    return intent.read(tmp_path / "a.intent", board or _board())


def test_an_intent_is_read_and_its_faults_are_all_named(tmp_path):
    it = _read(tmp_path, INTENT)
    assert it.caps == [("C1", "U1.1"), ("C2", "U2.1")] and it.precious == ["A"]
    assert it.facts == {"U1": {"core_I_A": 0.02, "core_f_Hz": 1e6}, "U2": {}}
    with pytest.raises(DesignError) as e:
        _read(tmp_path, "cap C1 at U1.2\nnear: R9 U1\nprecious: Q\n")
    assert all(w in str(e.value) for w in ("C1 has no pad on the net of U1.2", "no part R9", "net Q"))
    with pytest.raises(DesignError, match="clocked.*U2"):
        _read(tmp_path, "unclocked: U1\n")


def test_arranging_follows_the_intent_and_small_changes_stay_small(tmp_path):
    P = arrange.Problem(_board(), _read(tmp_path, INTENT))
    f = P.run(1, 60_000)
    poses, stuck, _ = arrange.legal(P, f["poses"])
    assert not stuck and set(poses) == {"U1", "U2", "C1", "C2", "R1"} and P.measure(poses)["cap_max"] < 3
    assert P.board.place(poses) == []
    near = P.run(2, 10_000, poses, ["R1"], ["R1"])["poses"]
    assert all(near[r][:3] == tuple(poses[r][:3]) for r in poses if r != "R1")


def test_the_parts_near_a_fault_are_tried_elsewhere(tmp_path):
    P = arrange.Problem(_board(), _read(tmp_path, INTENT))
    poses = {"U1": (11, 9, 0, "F"), "U2": (22, 11, 0, "F"), "C1": (11, 3, 0, "F"), "C2": (22, 5, 0, "F"), "R1": (5, 17, 0, "F")}
    near, crowded = explore._around(P, poses, ["UNROUTED A [U1.2 J1.1]: no room left; crowded near (8.5, 8.4)"])
    assert crowded == ["J1", "U1"] and "U1" in near and "U2" not in near and "J1" not in near


def test_only_boards_that_nothing_beats_are_shown():
    row = lambda name, **k: {**dict(design=name, open=0, errors=0, back_mm=10, sig_vias=4, first="20/18 0 0", harm=5.0), **k}
    rows = [row("a"), row("b", harm=9.0), row("c", harm=2.0, back_mm=30), row("d", open=1, harm=6.0), dict(design="e", errors="FAILED x")]
    assert [r["design"] for r in explore.nondominated(rows)] == ["a", "c"]


# -- report -----------------------------------------------------------------------------------------------------------

def _crossing(first=()):
    """X runs left to right, Y top to bottom; one of them has to change layers."""
    r = Router(box(0, 0, 20, 20), 0.1, 0.15, 0.3, 0.6, 0.25, {0.25}, 1.5)
    tasks = []
    for net, a, b in ("X", (2, 10), (18, 10)), ("Y", (10, 2), (10, 18)):
        for k, (x, y) in enumerate((a, b)):
            shape = box(x - 0.5, y - 0.5, x + 0.5, y + 0.5)
            r.block(shape, net, [0])
            r.terminal(shape, net, [0], f"{net}{k}")
        r.keep_out(box(0, 0, 1, 1), 1)
        tasks.append((net, [k for k, t in enumerate(r.terminals) if t.net == net], False))
    return r.run(tasks, {"X": 0.25, "Y": 0.25}, {}, 2.0, 100, lambda *_: None, first=first)


@pytest.mark.parametrize("net", "XY")
def test_a_first_net_keeps_the_front(net):
    found = _crossing([net])
    assert not found.failed and {v[0] for v in found.vias} == {"XY".replace(net, "")}


def test_tracks_have_no_needless_bends():
    r = Router(box(0, 0, 20, 20), 0.1, 0.15, 0.3, 0.6, 0.25, {0.25}, 1.5)
    for k, (x, y) in enumerate([(2, 3), (17, 9)]):
        r.terminal(box(x - 0.2, y - 0.2, x + 0.2, y + 0.2), "X", [0], str(k))
    r.block(box(8, 0, 9, 4), "Z", [0])
    found = r.run([("X", [0, 1], False)], {"X": 0.25}, {}, 2.0, 20, lambda *_: None)
    assert not found.failed and len(found.tracks) <= 3
    assert all(LineString(t[3]).distance(box(8, 0, 9, 4)) >= 0.125 + 0.15 - 1e-6 for t in found.tracks)


def test_a_straightened_track_keeps_off_other_tracks_at_its_drawn_width():
    """A net is drawn narrow only beside fixed copper: beside another net's track it is wide, however near its pad."""
    r = Router(box(0, 0, 10, 10), 0.1, 0.15, 0.3, 0.6, 0.15, {0.4}, 1.5)
    r.block(box(1, 5.6, 6, 6), "Z", [0])                                            # row 53 is narrow because of this
    r.near[:] = True
    run = _Run(r, [], {"A": 0.4, "B": 0.4}, {}, 2.0, 0.15, 2)
    run._put("B", [[(0, 45, x) for x in range(33, 38)]], 1)                         # too near row 50 for a wide track only
    path = [(0, 50 + min(3, i, 30 - i), 20 + i) for i in range(31)]
    new = run._straight("A", [path])[0]
    assert run._conflicts("A", [path], 0)[0] == 0 == run._conflicts("A", [new], 0)[0]
    assert (new[0], new[-1]) == (path[0], path[-1])


def test_wiring_names_what_a_review_would(tmp_path):
    board, d = _design(tmp_path, PLACE.replace("'C1': by(1, 'U1.1', 'N', turn=90)", "'C1': (8, 17, 0)"))
    plan, _ = copper.plan(board, d, lambda *_: None)
    said = []
    row = measure.wiring(board, plan, {"A"}, said.append)
    back, vias = row["back_mm"], row["sig_vias"]
    text = "\n".join(said)
    assert vias == sum(v[0] != "GND" for v in plan["vias"]) and f"{back} mm on the back" in text
    assert "capacitors far from any chip pin they serve: C1" in text and "FIRST nets: A " in text


def test_report_gives_shares_positions_and_assumptions():
    text = ("total harm: robust 9.0, typical 5.0\nharms, worst first\n"
            "   2.00 [ 1.0 .. 3.0]  L  0.50 nH            supply:U1:VIN  <-  core:U2\n   0.50 [ 0.1 .. 1.0]  T_j 80 C   heat:R1\n\nwould settle\n"
            "  core:U2:VIN  I_A  0.3  A  prior\n")
    lines = measure.explain(text, {"U1": (1, 2), "U2": (3, 4), "R1": (5, 6)}, 5.0)
    assert "120% of total  supply:U1:VIN(1.0,2.0)  <-  core:U2(3.0,4.0)  L  0.50 nH" in lines[0]      # price of u = 2: 2 + 4
    assert "80 C" in lines[1] and "heat:R1(5.0,6.0)" in lines[1]
    assert "U2 300 mA" in lines[-1]


KICAD_PART = """
 (footprint "test:R" (layer "F.Cu") (at {x} {y} {rot}) (property "Reference" "{ref}" (at 0 -2 0) (layer "F.SilkS"))
  (fp_rect (start -1.5 -0.7) (end 1.5 0.7) (stroke (width 0.05) (type solid)) (fill no) (layer "F.CrtYd"))
  (pad "1" smd rect (at -0.9 0 {rot}) (size 0.8 0.9) (layers "F.Cu" "F.Mask") (net 1 "A"))
  (pad "2" smd rect (at 0.9 0 {rot}) (size 0.8 0.9) (layers "F.Cu" "F.Mask") (net 2 "GND")))"""
KICAD_BOARD = """(kicad_pcb (version 20240108) (generator "test")
 (general (thickness 1.6)) (paper "A4")
 (layers (0 "F.Cu" signal) (31 "B.Cu" signal) (37 "F.SilkS" user) (39 "F.Mask" user) (44 "Edge.Cuts" user) (47 "F.CrtYd" user))
 (net 0 "") (net 1 "A") (net 2 "GND")
 (gr_rect (start 0 0) (end 20 12) (stroke (width 0.05) (type solid)) (fill no) (layer "Edge.Cuts"))""" \
    + KICAD_PART.format(ref="R1", x=30, y=3, rot=0) + KICAD_PART.format(ref="R1", x=30, y=6, rot=90) + "\n)\n"


@pytest.mark.kicad
def test_a_board_goes_through_kicad(tmp_path):
    from haslam.board.pcbnew_io import kicad_python
    try:
        kicad_python()
    except Exception as e:
        pytest.skip(f"no KiCad: {e}")
    source, out = tmp_path / "in.kicad_pcb", tmp_path / "out.kicad_pcb"
    source.write_text(KICAD_BOARD)
    board, plan, faults = _plan(tmp_path, "PLACE = {'R1': (5, 5, 0), 'R1#2': by(1, 'R1.1', 'S', gap=2)}\n", open_board(source, tmp_path))
    assert faults == []
    (tmp_path / "plan.json").write_text(json.dumps(plan))
    kicad("write", source, tmp_path / "plan.json", out)
    assert measure.check(out, log=lambda *_: None)[1] == 0
    again = open_board(out, tmp_path)
    where = lambda b: sorted((q, round(x, 2), round(y, 2)) for ref in b.parts for q in "12" for x, y in [b.pin(f"{ref}.{q}")])
    assert where(again) == where(board)                     # as a set: KiCad may save parts that share a reference in another order
    (tmp_path / "spec.json").write_text(json.dumps(dict(stuck=["R1 Reference"], height=None, thickness=0.1)))
    hidden = out.read_text().count("(hide yes)")
    kicad("labels", out, tmp_path / "spec.json", out)
    assert out.read_text().count("(hide yes)") == hidden + 2    # both parts called R1


def test_base_is_found_beside_the_design_and_from_the_working_folder(tmp_path, monkeypatch):
    work = tmp_path / "work"
    work.mkdir()
    (work / "c1.py").write_text("PLACE = {}\n# --- COPPER\n")
    monkeypatch.chdir(tmp_path)
    for own, base in ((work / "m1.py", "c1.py"), (work / "m2.py", "work/c1.py"), (tmp_path / "m3.py", "work/c1.py")):
        own.write_text(f"# base: {base}\n")
        assert [f[0].name for f in Design._files(own)] == ["c1.py", own.name]
    (work / "m4.py").write_text("# base: gone.py\n")
    with pytest.raises(DesignError, match="gone.py"):
        Design._files(work / "m4.py")
