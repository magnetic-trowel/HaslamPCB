# SPDX-License-Identifier: GPL-3.0-or-later

import pytest
from haslam.board import transform
from haslam.board.model import Via
from haslam.stage import thermal
from haslam.stage import thermal_opportunity as op
from shapely.geometry import Point, box
from test_stage_thermal import fixture


def test_neck_and_island():
    pad = box(0, 0, 2, 2)
    island = box(4, 0, 6, 2)
    narrow = box(1, 0.95, 5, 1.05)
    assert op.connected(pad, island, 0.2).is_empty
    assert op.connected(pad, pad | island | narrow, 0.2).disjoint(island)
    assert op.connected(pad, pad | island | narrow.buffer(0.2), 0.2).intersects(island)


def test_survey_is_optional_and_switch_is_excluded():
    b, plan = fixture()
    assert "opportunities" not in thermal.evaluate(b, {}, plan)
    result = thermal.evaluate(b, {}, plan, opportunities=True)
    assert len(result["requests"]) >= 2
    assert all(q["gain_K"] > 0 and q["connected_mm2"] > 0 for q in result["requests"])
    assert {r["target_mm2"] for r in result["opportunities"]} >= {4, 12}
    plan["cells"].append({"id": "other", "sw": "return"})
    assert not thermal.evaluate(b, {}, plan, ids=["stage"], opportunities=True)[
        "requests"
    ]


def test_partial_refill_and_matched_recomputation():
    b, plan = fixture()
    before = thermal.Scene(b, {}, plan)
    base = thermal.summarize(before, before.solve(capture=True))
    reqs, _ = op.survey(before, {}, base, plan["cells"], [], None)
    q = thermal.placed(reqs[0], lambda g: g)
    half = q["geometry"][0].intersection(box(0, 0, 12, 5))
    after = thermal.Scene(b, {"return": {"F.Cu": [half]}}, plan)
    report = op.fulfillment(q, before.grid, after.grid)
    assert 0 < report["outstanding_mm2"] < q["added_mm2"]
    assert report["requires_resolve"]
    actual = thermal.summarize(after, after.solve())
    assert op.check_gain(q, base, actual)["uncertainty_K"] > 0
    with pytest.raises(ValueError):
        op.check_gain(q, base, dict(actual, pitch_mm=0.1))


def test_stitch_roundtrip_and_energy():
    b, plan = fixture()
    b.vias.append(Via("v", "return", 6, 5, 0.6, 0.3, b.stackup.copper))
    fills = {"return": {l: [box(2, 3, 10, 7)] for l in b.stackup.copper}}
    s = thermal.Scene(b, fills, plan)
    m = s.grid
    block = thermal.escape.obstacles(b, fills, "return", m.outline)
    sites = list(
        op.stitch_sites(
            m, "return", op.rooted(m, "F.Cu", "return"), m.outline, block, Point(3, 5)
        )
    )
    assert len(sites) == 2
    for v in sites:
        assert Point(v["xy"]).distance(box(2.5, 4.5, 3.5, 5.5)) >= v["size_mm"] / 2
    assert op.balanced(op.probe(s, "F.Cu", None, sites))
    assert len(m.vias) == 1
    pose = (5, 4, 90, "B")
    local = transform.to_local(*sites[0]["xy"], *pose)
    q = {"geometry": [], "layer": "B.Cu", "stitches": [{"xy": local}]}
    placed = thermal.placed(
        q,
        lambda g: transform.place_geom(g, *pose),
        lambda l: transform.flip_layer(l, 2),
    )
    assert placed["layer"] == "F.Cu"
    assert placed["stitches"][0]["xy"] == pytest.approx(sites[0]["xy"])


def test_bridge_and_movable_obstruction():
    old = box(0, 0, 2, 2) | box(4, 0, 6, 2)
    room = box(0, 0, 6, 2)

    def bridges(x):
        obstacle = box(x, -1, x + 0.5, 3)
        return [
            g
            for kind, _, g in op.patches(
                room - obstacle, old, Point(1, 1), 0.2, 0.1, (1.0,)
            )
            if kind == "bridge"
        ]

    assert not bridges(3)
    assert bridges(7)


def test_floating_barrel_is_not_a_reservoir():
    b, _ = fixture()
    b.vias.append(Via("v", "return", 6, 8, 0.6, 0.3, b.stackup.copper))
    fills = {"return": {"B.Cu": [box(1, 7, 10, 9)]}}
    m = thermal.Grid(b, fills, 0.25, 14500)
    assert op.rooted(m, "B.Cu", "return").is_empty
    fills["return"]["F.Cu"] = [box(5, 5, 7, 8)]
    m = thermal.Grid(b, fills, 0.25, 14500)
    assert op.rooted(m, "B.Cu", "return").area >= 18


def test_obstruction_move_is_advisory_and_respects_lock():
    b, _ = fixture()
    f = b.footprints[0]
    f.body = [box(-0.6, -0.6, 0.6, 0.6)]
    f.pads[0].net = "signal"
    request = {"geometry": [box(3.4, 4, 4, 6)], "layer": "F.Cu", "net": "return"}
    suggestions = list(op.obstruction_moves(b, request))
    assert suggestions and suggestions[0]["requires_reroute"]
    assert suggestions[0]["delta_mm"][0] < 0 and f.x == 3
    f.locked = True
    assert not list(op.obstruction_moves(b, request))


def test_via_fulfillment_requires_a_terminal_path_on_refill():
    b, _ = fixture()
    request = {
        "net": "return",
        "layer": "F.Cu",
        "geometry": [],
        "added_mm2": 0.0,
        "neck_mm": 0.15,
        "required_vias": 1,
        "stitches": [{"xy": (6, 8), "size_mm": 0.6, "drill_mm": 0.3}],
    }
    old = thermal.Grid(b, {}, 0.25, 14500)
    b.vias.append(Via("v", "return", 6, 8, 0.6, 0.3, b.stackup.copper))
    new = thermal.Grid(b, {}, 0.25, 14500)
    assert op.fulfillment(request, old, new)["outstanding_vias"] == 1
    new = thermal.Grid(
        b,
        {"return": {"F.Cu": [box(5, 5, 7, 8)], "B.Cu": [box(5, 7, 7, 9)]}},
        0.25,
        14500,
    )
    assert op.fulfillment(request, old, new)["outstanding_vias"] == 0
