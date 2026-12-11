# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""haslam.elastic.outline: ties, the rectangle map, feasibility, the size steps and the policy."""
import json
from pathlib import Path

import pytest
from shapely.geometry import Polygon, box

from haslam.elastic import outline as O
from haslam.elastic.model import Body, Design


def _body(name, x0, y0, x1, y1, fixed=True):
    w, h = (x1 - x0) / 2, (y1 - y0) / 2
    return Body(name, (name,), [], box(-w, -h, w, h), x=(x0 + x1) / 2, y=(y0 + y1) / 2, fixed=fixed,
                part_poses={name: (0.0, 0.0, 0.0, "F")})


def _design(bodies, outline=None):
    return Design(bodies=bodies, nets={}, outline=outline or box(0, 0, 100, 60), layers=["F.Cu", "B.Cu"],
                  uuids={b.name: b.name for b in bodies})


def _opts(**kw):
    o = dict(O.DEFAULTS, ties={})
    o.update(kw)
    return o


def test_ties_connectors_holes_and_interior_parts():
    d = _design([_body("H1", 0.05, 0.05, 6.95, 6.95), _body("J1", -0.5, 20, 10, 30), _body("J2", 90, 20, 95, 30),
                 _body("U1", 40, 20, 50, 30), _body("R1", 10, 10, 12, 12, fixed=False)])
    fr = O.Frame(d, _opts())
    ties = {d.bodies[bi].name: es for bi, _g, es in fr.fixed}
    assert ties == {"H1": {"west", "north"}, "J1": {"west"}, "J2": {"east"}, "U1": set()}
    fr = O.Frame(d, _opts(ties={"J2": set(), "U1": {"south"}}))
    ties = {d.bodies[bi].name: es for bi, _g, es in fr.fixed}
    assert ties["J2"] == set() and ties["U1"] == {"south"}


def test_outer_map_keeps_a_rounded_rectangle():
    d = _design([])
    fr = O.Frame(d, _opts())
    assert fr.rect
    sh = dict(west=3, east=7, north=2, south=4)
    assert fr.map_outer(sh, 0, 0) == (3, 2)
    assert fr.map_outer(sh, 100, 60) == (93, 56)
    assert fr.map_outer(sh, 2, 60) == (5, 56)         # a corner arc point rides with its corner
    assert fr.new_box(sh) == (3, 2, 93, 56)


def test_not_a_rectangle_is_kept():
    d = _design([], outline=Polygon([(0, 0), (100, 0), (100, 60), (50, 60), (50, 30), (0, 30)]))
    assert not O.Frame(d, _opts()).rect


def test_items_near_an_edge_move_with_it_interior_vertices_stay():
    fr = O.Frame(_design([]), _opts())
    sh = dict(west=5, east=0, north=4, south=0)
    rule = fr.item_rule(box(0, 0, 100, 20))            # a pour over the north part
    assert fr.map_item_point(rule, sh, 0, 0) == (5, 4)
    assert fr.map_item_point(rule, sh, 100, 20) == (100, 20)
    strip = fr.item_rule(box(0.2, 10, 2.5, 14))        # an edge-strip keep-out moves whole
    assert fr.map_item_point(strip, sh, 0.2, 10) == (5.2, 10)
    assert fr.map_item_point(strip, sh, 2.5, 14) == (7.5, 14)


def test_zone_over_a_tied_part_moves_with_it():
    d = _design([_body("M1", 60, 50, 100.2, 59.8)])
    fr = O.Frame(d, _opts())
    rule = fr.item_rule(box(60, 52, 64, 58.5))
    assert rule == ("rigid", {"east", "south"})
    assert fr.map_item_point(rule, dict(west=0, east=3, north=0, south=2), 60, 52) == (57, 50)


def test_feasibility_stops_a_corner_hole_at_an_interior_part():
    d = _design([_body("H3", 0.05, 53.05, 6.95, 59.95), _body("U1", 5, 45, 9, 50)])
    fr = O.Frame(d, _opts())
    z = dict(west=0, east=0, north=0, south=0)
    assert fr.feasible(dict(z, south=2))
    assert not fr.feasible(dict(z, south=5))          # H3 would land on U1
    assert not fr.feasible(dict(z, west=4))            # U1 (untied) would come closer than edge + margin


def test_sizes_follow_the_steps_and_limits():
    bodies = [_body("H1", 0.05, 0.05, 6.95, 6.95), _body("J1", -0.5, 25, 10, 35)]
    bodies += [_body(f"R{i}", 30 + 4 * i, 25, 32 + 4 * i, 35, fixed=False) for i in range(6)]
    d = _design(bodies)
    fr = O.Frame(d, _opts())
    res = O.sizes(fr, d, _opts(), log=lambda s: None)
    assert res
    areas = [w * h for _d, w, h in res]
    assert areas == sorted(areas, reverse=True) and areas[0] <= 6000 * O.STEP + 1e-6
    assert all(float(w).is_integer() and float(h).is_integer() for _d, w, h in res)
    fr2 = O.Frame(d, _opts(fixed_width=True))
    fixed_w = O.sizes(fr2, d, _opts(fixed_width=True), log=lambda s: None)
    assert all(w == 100 for _d, w, h in fixed_w)
    fr3 = O.Frame(d, _opts(min_size=[80, 50]))
    assert all(w >= 80 and h >= 50 for _d, w, h in O.sizes(fr3, d, _opts(min_size=[80, 50]), log=lambda s: None))


def test_policy_reads_the_intent_and_the_cli_wins(tmp_path):
    b = tmp_path / "x.kicad_pcb"
    b.write_text("")
    assert O.policy(b, "auto")[0] == "fixed"           # no intent: fixed
    (tmp_path / "x.haslam_intent.json").write_text(json.dumps(dict(
        schema="haslam.intent/1", board=dict(outline="shrink", keep_edges=["west"], edge_parts={"J9": ["north"]}),
        relations=[dict(id="e", kind="on_edge", part="J3", edge="edge:east")])))
    mode, opts = O.policy(b, "auto")
    assert mode == "shrink" and opts["keep_edges"] == ["west"]
    assert opts["ties"] == {"J9": {"north"}, "J3": {"east"}}
    assert O.policy(b, "fixed")[0] == "fixed"
    assert O.policy(b, "shrink")[0] == "shrink"
    assert "west" not in O.Frame(_design([]), opts).allowed()


BOARD = Path("/var/tmp") / __import__("getpass").getuser() / "elastic/inputs/obd-solar/obd-solar.kicad_pcb"
if not BOARD.exists():
    BOARD = (Path(__file__).resolve().parents[2] / "tools/research/llm-design/designs"
             / "obd-solar/handoff/unplaced/obd-solar.kicad_pcb")


@pytest.mark.skipif(not BOARD.exists(), reason="obd-solar input not on this host")
def test_write_board_round_trip(tmp_path):
    from haslam.elastic import io
    d = io.load(BOARD)
    _m, opts = O.policy(BOARD, "shrink")
    fr = O.Frame(d, opts)
    sh = dict(west=4, east=6, north=3, south=5)
    assert fr.feasible(sh)
    out = tmp_path / "s" / BOARD.name
    O.write_board(BOARD, out, fr, sh)
    d2 = io.load(out)
    assert d2.outline.bounds == pytest.approx((4, 3, 90, 61))
    for _n, _L, g in d2.pours:
        assert g.bounds == pytest.approx((4, 3, 90, 61))
    pos = {b.name: (b.x, b.y) for b in d2.bodies if b.fixed}
    old = {b.name: (b.x, b.y) for b in d.bodies if b.fixed}
    assert pos["H1"] == pytest.approx((old["H1"][0] + 4, old["H1"][1] + 3))
    assert pos["J301"] == pytest.approx((old["J301"][0] - 6, old["J301"][1]))
    assert out.with_suffix(".kicad_dru").exists()
