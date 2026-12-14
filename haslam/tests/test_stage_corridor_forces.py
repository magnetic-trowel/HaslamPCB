# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
import math

import pytest
from shapely.geometry import LineString, box

from haslam.board.model import Board, Footprint, Pad, Rules, Stackup
from haslam.stage.corridor_forces import access, measure, propose


def part(name, x, y, net, size=(.5, .5), locked=False):
    pad = Pad("1", net, "smd", "rect", size, .1, 0., 0., x+.1, y, ["F.Cu"])
    return Footprint(name, "", "", name, x, y, 0., "F", locked, pads=[pad],
                     courtyard=[box(-.25, -.25, .35, .25)])


def setup():
    b = Board("", 0, [part("driver", 0, 0, "phase"), part("member", 1.8, .7, "ground")],
              outline=[box(-6, -6, 6, 6)], rules=Rules(clearance=.2, track_min=.2),
              stackup=Stackup(["F.Cu", "B.Cu"], [.035, .035], [1.5], [4.]))
    cell = dict(id="leg", controller="driver", caps=["member"], sw="phase", gnd="ground")
    row = dict(state="nominal", terminal=[["driver.1"]], net="phase", over_limit=True, load_A=3.)
    return b, [cell], [row]


def test_enclosed_by_fixed_pads_routes_to_review():
    b, cells, rows = setup()
    for i, (x, y, w, h) in enumerate([(0, 1, 3, .4), (0, -1, 3, .4),
                                       (-1, 0, .4, 2), (1, 0, .4, 2)]):
        b.footprints.append(part(str(i), x, y, "wall", (w, h), True))
    moves, evidence = propose(b, cells, b, rows)
    assert not moves and evidence[0]["review"] == "assembly or topology"
    fp = b.footprints[0]
    result = access(b, {}, fp, fp.pads[0], box(2, -2, 4, 2), 8.)
    assert not result["layers"] and result["via"] is None


def test_clearance_and_obstacle_on_other_layer():
    line = LineString([(0, 0), (2, 0)])
    width, hits = measure(line, [("fill", "other", .2, box(1, .5, 2, 1))], 1.)
    assert width == pytest.approx(.6)
    assert hits[0][1] == "other"
    b, _, _ = setup()
    fp = b.footprints[0]
    front = box(-1, -1, 1, 1).buffer(.65).difference(box(-1, -1, 1, 1))
    res = access(b, {"wall": {"F.Cu": [front]}}, fp, fp.pads[0], box(2, -1, 3, 1), .1)
    assert "B.Cu" in res["layers"]
    assert res["via"] and res["barrel_A"] > .1


def test_legal_translation_and_matched_control():
    b, cells, rows = setup()
    moves, _ = propose(b, cells, b, rows)
    assert moves and moves[0].recovered_mm > 0
    assert set(moves[0].proposed) == {"member"}
    assert set(moves[0].touched) == {"phase", "ground"}
    assert b.footprints[1].y == .7
    blind, _ = propose(b, cells, b, rows, blind_seed=9)
    def length(move):
        return math.dist(move.original["member"][:2], move.proposed["member"][:2])
    assert length(blind[0]) == pytest.approx(length(moves[0]))
    assert blind[0].proposed != moves[0].proposed
    assert moves[0] not in propose(b, cells, b, rows, history=[moves[0].proposed])[0]
    b.footprints[1].locked = True
    assert not propose(b, cells, b, rows)[0]


def test_healthy_or_unknown_never_triggers_widening():
    b, cells, rows = setup()
    for override in [dict(over_limit=False), dict(load_A=None), dict(state="unresolved")]:
        assert propose(b, cells, b, [dict(rows[0], **override)]) == ([], [])


def test_shared_pad_competes_only_on_same_layer(monkeypatch):
    from pathlib import Path
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools/research/elastic"))
    from stage_corridor import competing

    b, cells, rows = setup()
    moves, evidence = propose(b, cells, b, rows)
    move = moves[0]
    ray = next(r for r in evidence if r.get("segment") == move.segment)
    assert competing(move, [dict(ray, layer="B.Cu", net="other")]) == ("phase",)
    assert competing(move, [dict(ray, net="other")]) == ("phase", "other")


def test_repeated_pose_after_writer_rounding_and_ground_unknown():
    from haslam.stage.corridor_forces import access_report

    b, cells, rows = setup()
    moves, _ = propose(b, cells, b, rows)
    record = {u: (round(x, 6), round(y, 6), r, side) for u, (x, y, r, side) in moves[0].proposed.items()}
    assert moves[0] not in propose(b, cells, b, rows, history=[record])[0]
    rows[0]["cell"] = "leg"
    b.footprints[0].pads.append(Pad("2", "ground", "smd", "rect", (.4, .4), -1, 0, 0, -1, 0, ["F.Cu"]))
    exits = [dict(net="ground", port=dict(x=-4, y=0, layer="F.Cu", current_A=None))]
    result = access_report(b, {}, cells, rows, exits)
    assert result[0]["state"] == "no external port"
    assert result[1]["role"] == "return" and result[1]["state"] == "current unknown"
    assert result[1]["through_via"] is None


def test_unavailable_barrel_and_bad_limits():
    b, cells, rows = setup()
    b.rules.annular_min = .4
    fp = b.footprints[0]
    assert access(b, {}, fp, fp.pads[0], box(2, 2, 3, 3), .1)["via"] is None
    with pytest.raises(ValueError):
        propose(b, cells, b, rows, maximum=0.)


def switched():
    b, cells, rows = setup()
    b.footprints = [part("driver", -4, 2, "control"), part("left", -2, 0, "phase"),
                    part("right", 2, 0, "phase")]
    cells[0].update(caps=[], switches={"high": "left", "low": "right"})
    rows[0].update(terminal=[["left.1"], ["right.1"]], max_via_util=2., full_output_width_mm=1.)
    return b, cells, rows


def test_link_needs_two_complete_terminal_groups_on_one_surface():
    from haslam.stage.corridor_forces import links
    b, _, rows = switched()
    region = box(-2.2, -1, 2.4, 1)
    (net, layer, shape), = links(b, rows, region)
    assert (net, layer) == ("phase", "F.Cu")
    assert region.covers(shape) and shape.covers(LineString([(-2, 0), (2, 0)]))
    assert not list(links(b, rows, box(-1, -1, 1, 1)))
    for changes in [dict(terminal=[["left.1"], ["absent.2"]]), dict(load_A=None),
                    dict(terminal=[["left.1"], ["left.1"]]), dict(over_limit=False)]:
        assert not list(links(b, [dict(rows[0], **changes)], region))
    b.footprints[-1].side = "B"
    assert not list(links(b, rows, region))
    for f in b.footprints[1:]:
        f.side = "B"
        f.pads[0].layers = ["B.Cu"]
    assert next(links(b, rows, region))[1] == "B.Cu"


def test_switch_with_indirect_gate_requires_explicit_role_and_no_locks():
    from copy import deepcopy
    from haslam.stage.corridor_forces import _members
    b, cells, _ = switched()
    f = b.footprints[1]
    f.pads.append(Pad("2", "series", "smd", "rect", (.3, .3), -.5, 0, 0, -2.5, 0, ["F.Cu"]))
    full = deepcopy(b)
    assert set(_members(b, cells, full)) == {"left", "right"}
    full.footprints[1].locked = True
    b.footprints[-1].locked = True
    assert not _members(b, cells, full)
    full.footprints[1].locked = False
    cells[0].update(switches={}, caps=["left"])
    assert not _members(b, cells, full)


def test_turn_recomputes_both_endpoints_and_moving_obstacles():
    from haslam.stage.corridor_forces import _face_terminals, terminal_groups
    b, _, rows = switched()
    left, right = b.footprints[1:]
    pair = terminal_groups(b, rows[0])
    wall = ("pad", (right, right.pads[0]), .1, box(1, -.1, 1.2, .1))
    args = pair, rows[0], [wall], {"right": right}
    moves = list(_face_terminals(*args, lambda _: True, lambda _: False))
    assert moves and all(p.bridge and p.recovered_mm > 0 for _, p in moves)
    assert all(p.segment[-1] != (2.1, 0) for _, p in moves)
    assert not list(_face_terminals(*args, lambda _: False, lambda _: False))
    assert not list(_face_terminals(*args, lambda _: True, lambda _: True))


def test_internal_launch_preserves_exterior_reach_beyond_hull():
    from haslam.stage import flare
    from shapely.geometry import Polygon

    land, limits = box(-.4, -.4, .4, .4), box(-6, -6, 6, 6)
    body = box(-2, -2, 2, 2)
    envelope = box(-.6, -.65, 1.9, .65)
    segments = flare.route(land, limits, Polygon(), body, (1, 0), .2, .8, envelope=envelope)
    assert segments and segments[-1][0] == pytest.approx(.8)
    for width, a, b in segments:
        assert envelope.covers(LineString([a, b]).buffer(width / 2))
    assert not flare.route(land, limits, Polygon(), body, (1, 0), .2, .8,
                           envelope=box(-2, -.3, 2, .3))


def test_bounded_launch_respects_layer_gap_at_pads(monkeypatch):
    from haslam.route.critical_recheck import pad_poly
    from haslam.stage import escape, flare

    b, _, rows = setup()
    obstacle = b.footprints[1]
    land = pad_poly(obstacle, obstacle.pads[0], "F.Cu")
    monkeypatch.setattr(escape, "layer_floors",
                        lambda *args: ({("phase", "F.Cu"): .2}, {("phase", "F.Cu"): .38}))
    measured = []

    def probe(land_shape, limits, blocked, *args, **kwargs):
        measured.append(blocked.covers(land.buffer(.36)))

    monkeypatch.setattr(flare, "route", probe)
    with pytest.raises(ValueError, match="no flared route"):
        flare.launch(b, rows[0], {}, [], envelope=b.outline[0])
    assert measured == [True]


def test_joint_tree_copper_inside_prior_hull():
    from haslam.stage import escape, wire
    from shapely.geometry import Point, Polygon

    b, cells, _ = setup()
    info = dict(fps=b.footprints, nets=[], layer="F.Cu")
    region = box(-3, -3, 3, 3)
    limit = box(-1, -1, 2.5, 1.5)
    result = escape.channels(b, info, region, joint=True, copper_limit=limit)
    assert len(result["nets"]) == 2
    assert all(e.get("port") and not e["walled"] for e in result["nets"])
    for _, _, w, a, z in result["tracks"]:
        assert limit.covers(LineString([a, z]).buffer(w / 2))
    for _, x, y, size, _ in result["vias"]:
        assert limit.covers(Point(x, y).buffer(size / 2))
    zones = wire.spread(b, result, [], region, copper_limit=limit)
    assert len(zones) == 2
    for _, _, rings, *_ in zones:
        assert limit.buffer(1e-6).covers(Polygon(rings[0]))
    with pytest.raises(ValueError, match="convex"):
        escape.channels(b, info, region, joint=True, copper_limit=limit.difference(box(0, 0, 1, 1)))


def test_area_retry_is_charged_once_and_preserves_original():
    from haslam.stage import feedback

    request = dict(layer=None, proposal="test")
    moves = []

    def evaluate(pair, move, i, record):
        moves.append(move)
        record["retry_inside_hull"] = True
        raise ValueError("larger copper envelope")

    original = ("pose", ("rail",), 1., request)
    fallback, history = feedback.search("seed", evaluate, [], 5, lambda: False,
                                        options_for=lambda _: iter([original]))
    assert fallback == "seed" and len(history) == 2
    assert moves[1][3] == dict(request, bound_tree=True) and "bound_tree" not in request


def test_near_edge_pad_still_launches_a_real_segment():
    from haslam.stage import escape
    b, _, _ = setup()
    b.footprints = b.footprints[:1]
    limit = box(-.20, -1, 2, 1)
    ch = escape.channels(b, dict(fps=b.footprints, nets=[], layer="F.Cu"),
                         box(-2, -2, 3, 3), joint=True, copper_limit=limit)
    port = ch["nets"][0]["port"]
    assert any(math.dist((port["x"], port["y"]), z) <= .0002
               for _, _, _, a, b in ch["tracks"] for z in (a, b))


def test_rejected_pose_seeds_one_generation_only(monkeypatch):
    from copy import deepcopy
    from pathlib import Path
    from haslam.stage import feedback
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "tools/research/elastic"))
    from stage_corridor import Experiments

    old = {name: {"results": []} for name in feedback.SCREENS}
    old["phase_stress"]["results"] = [
        dict(net=n, state="nominal", cell=n, over_limit=True, terminal=[["x"], ["y"]])
        for n in "abc"]
    old["quotes"] = {n: dict(quote_W=1., L_nH=1., R_mohm=1.) for n in "abc"}
    new = deepcopy(old)
    new["phase_stress"]["results"][0]["over_limit"] = False
    new["quotes"]["b"]["R_mohm"] = 1.1
    new["quotes"]["c"]["L_nH"] = 1.2
    row = dict(kind="pose", step=1, rejection="loop regression", nets=["a"])
    trial = (new, "unaccepted")
    moves = list(Experiments.followup((old, "seed"), trial, row))
    assert [m[1] for m in moves] == [("c",), ("b",)]
    assert all(m[3]["parent"] is trial for m in moves)
    assert not list(Experiments.followup((old, "seed"), trial, dict(row, kind="extend")))
    new["phase_stress"]["results"][0]["over_limit"] = True
    assert not list(Experiments.followup((old, "seed"), trial, row))


def test_composite_rechecked_against_incumbent(monkeypatch):
    from haslam.stage import feedback

    monkeypatch.setattr(feedback, "summary", lambda m: {})
    seen = []

    def compare(before, after):
        seen.append((before, after))
        return "loop regression" if after == "pose" else "new overload"

    def followup(current, trial, row):
        if row["kind"] == "pose":
            yield ("extend", ("other",), 1., dict(parent=trial, layer=None))

    monkeypatch.setattr(feedback, "compare", compare)
    chosen, history = feedback.search(
        ("seed", 0), lambda pair, move, i, row: (move[0], i), [], 4, lambda: False,
        options_for=lambda _: iter([("pose", ("out",), 1., dict(layer=None))]),
        followup=followup)
    assert chosen == ("seed", 0)
    assert seen == [("seed", "pose"), ("seed", "extend")]
    assert [m["rejection"] for m in history] == ["loop regression", "new overload"]
