# SPDX-License-Identifier: GPL-3.0-or-later
import pytest

from haslam.optimization import frontier, intervals
from haslam.stage.switching import host_preference
from haslam.stage.opportunities import directed_stitches


def test_arc_obstacle_view_covers_original_without_changing_export():
    from math import cos, sin, pi
    from types import SimpleNamespace
    from haslam.board.model import Track
    from haslam.stage.opportunities import Routing, obstacle_view
    from shapely.geometry import LineString, Point

    arc = Track("arc", "power", "F.Cu", .4, (5, 0), (-5, 0), (0, -5), True)
    board = SimpleNamespace(tracks=[arc])
    case = Routing(board, {}, {}, {}, (), (), (), ())
    view = obstacle_view(case)
    assert board.tracks == [arc] and arc.mid == (0, -5)
    assert all(t.mid is None and t.locked and t.net == arc.net for t in view.board.tracks)
    assert obstacle_view(view) is view
    strokes = view.board.tracks
    line = LineString([strokes[0].start] + [t.end for t in strokes])
    for i in range(501):
        theta = -pi*i/500
        for radius in (4.8, 5.2):
            assert line.distance(Point(radius*cos(theta), radius*sin(theta))) <= strokes[0].width/2 + 1e-10
    arc.mid = (0, 0)
    with pytest.raises(ValueError, match="Degenerate"):
        obstacle_view(case)


def test_delivery_can_improve_without_pruning_a_shared_uncertainty():
    def cases(cost, cooling):
        return [dict(loss=cost, heat=x) for x in cooling]
    samples = {"host": cases(5, [2, 3]), "good": cases(4, [2, 3]),
               "cross": cases(3, [2.1, 2.9])}
    boxes = {k: intervals(rows) for k, rows in samples.items()}
    result = dict(intervals=boxes, front=frontier(boxes))
    selected, passing = host_preference(result, samples)
    assert selected == "good" and set(passing) == {"good"}
    assert passing["good"]["maximum_delta"] == dict(loss=-1, heat=0)
    assert set(result["front"]) == set(samples)
    samples["good"].reverse()
    assert host_preference(result, samples)[0] == "host"
    samples["good"][0]["heat"] += 1
    with pytest.raises(ValueError):
        host_preference(result, samples)


def test_pickup_is_a_tradeoff_independent_of_legacy_prices():
    from haslam.stage.switching import host_objectives
    def measured(loss, feedback, score):
        ev = dict(total=dict(robust=score, worst=score), cells=[dict(L_loop_nH=1, R_loop_mohm=2)],
                  observations=[dict(id="loss.copper", values=[loss]),
                                dict(id="pickup.peak", scope=dict(observer="sense"), values=[2., 3.]),
                                dict(id="pickup.peak", scope=dict(observer="feedback"), values=[.01, feedback])])
        return host_objectives(ev)
    assert measured(.1, 1., 0) == measured(.1, 1., 9999)
    samples = {"host": [measured(.2, .02, 0)], "efficient": [measured(.1, 1., 9999)]}
    boxes = {k: intervals(rows) for k, rows in samples.items()}
    assert set(frontier(boxes)) == set(samples)
    assert host_preference(dict(intervals=boxes, front=frontier(boxes)), samples) == ("host", {})


def test_site_partition_retains_the_original_via_dimensions(monkeypatch):
    from haslam.stage import opportunities
    vias = [dict(x=i, y=1., net="return", size=.6, drill=.3) for i in range(4)]
    rows = [dict(v, slopes=[dict(V_per_S=x) for x in slopes], worst_slope=max(slopes))
            for v, slopes in zip(vias, [(-1, -2), (1, 2), (-1, 1)])]
    rows.append(dict(vias[-1], unresolved=[.2]))
    monkeypatch.setattr(opportunities, "stitch_directions", lambda *args: rows)
    groups = directed_stitches(vias, [], "s", "v")
    assert groups == dict(descending=vias[:1], ascending=vias[1:2], uncertain=vias[2:])
    with pytest.raises(ValueError):
        directed_stitches(vias[:-1], [], "s", "v")


def test_shared_host_probes_offer_distinct_subsets_and_record_failure(monkeypatch):
    from types import SimpleNamespace
    from haslam.excite import evaluate
    from haslam.stage import opportunities, switching
    def pair(kind, peak):
        return dict(id="pickup.peak", scope=dict(source_kind=kind, source="leg", observer="pin"),
                    transfer={"edge": {}}, values=[0, peak])
    target = switching.pickup_target([pair("core", 9), pair("cell", 2), dict(pair("cell", 5), open=True)])
    assert target == dict(source="leg", observer="pin", peak_V=2)
    sites = [dict(x=i) for i in range(4)]
    monkeypatch.setattr(opportunities, "barrels", lambda *a, **kw: sites)
    monkeypatch.setattr(opportunities, "directed_stitches", lambda *a: dict(descending=sites[:3]))
    calls = []
    def solve(path, **kw):
        calls.append(kw["pitch"])
        assert kw["sources"] == ["leg"] and kw["transfer_probe"] == "pin"
        return dict(seconds=1)
    monkeypatch.setattr(evaluate, "evaluate", solve)
    ctx = SimpleNamespace(fills={})
    receipt = {}
    ops = switching.stitch_operators("parent", target, None, receipt)
    assert ops["return_directed"][1](ctx) == sites[:3]
    assert ops["return_single"][1](ctx) == sites[:1]
    assert calls == [.25, .2] and receipt["counts"]["descending"] == 3
    def failed(*a, **kw):
        raise ArithmeticError("unresolved transfer")
    monkeypatch.setattr(evaluate, "evaluate", failed)
    receipt = {}
    ops = switching.stitch_operators("parent", target, None, receipt)
    assert ops["return_single"][1](ctx) == ops["return_directed"][1](ctx) == []
    assert "unresolved transfer" in receipt["reason"]
