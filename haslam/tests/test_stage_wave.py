# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
from types import SimpleNamespace as Obj

import numpy as np
import pytest
from scipy.sparse.csgraph import dijkstra

from haslam.stage import escape, wire


def test_port_split_survives_rounding_and_never_changes_other_layers():
    segment = ("x", "B.Cu", .2, (0, 0), (2, 2))
    other = ("x", "F.Cu", *segment[2:])
    routes = dict(nets=[dict(net="x", port=dict(x=.9001, y=.9, layer="B.Cu"))], tracks=[other, segment])
    wire.split_ports(routes)
    wire.split_ports(routes)
    a, b, c = routes["tracks"]
    assert a == other
    assert b[-1] == c[-2] == pytest.approx((.90005, .90005))
    assert b[-2] == segment[-2] and c[-1] == segment[-1]


def test_feedback_only_affects_implicated_copper_pairs():
    board = Obj(tracks=[Obj(net="a", uuid="1"), Obj(net="b", uuid="2")], vias=[])
    error = dict(type="clearance", severity="error", items=[dict(uuid="1"), dict(uuid="2")],
                 description="Clearance violation (rule 'x' clearance 0.3000 mm; actual 0.2750 mm)")
    report = dict(violations=[error, dict(error, items=[dict(uuid="1"), dict(uuid="3")])])
    assert wire.clearance_feedback(board, report) == {frozenset(("a", "b")): pytest.approx(.302)}


@pytest.mark.parametrize("layers", [1, 2, 4])
def test_implicit_route_matches_weighted_sparse_reference(layers):
    pytest.importorskip("numba")
    from haslam.stage.wave import nearest
    rng = np.random.default_rng(312)
    for _ in range(12):
        ok = rng.random((layers, 12, 9)) > .24
        via = rng.random((12, 9)) > .7
        costs = rng.random(ok.shape) + .3
        graph, offsets, _, flat = escape._grid3(dict(enumerate(ok)), via, dict(enumerate(costs)), 3.)
        full = np.concatenate([f + i * via.size for i, f in enumerate(flat)])
        targets = np.full(ok.size, np.inf)
        targets[full[-8:]] = rng.random(8) * 3
        ref = dijkstra(graph, directed=True, indices=[0, 1], min_only=True)
        end, pred, price = nearest(ok, via, costs, 3., full[:2], targets)
        assert price == pytest.approx(np.min(ref + targets[full]))
        if np.isfinite(price):
            assert end in full[-8:]
            while pred[end] >= 0:
                end = pred[end]
            assert end in full[:2]
        else:
            assert end == -1


def test_nearest_does_not_substitute_an_exit_for_an_unreachable_pad():
    pytest.importorskip("numba")
    from haslam.stage.wave import grid
    search, *_ = grid({"F": np.array([[True, False, True]])}, np.zeros((1, 3), bool),
                      {"F": np.ones((1, 3))}, 1.)
    best, _ = search(np.array([0]), [("u.1", np.array([2])), ("exit", np.array([0]))], None)
    assert best is None


@pytest.mark.parametrize("expr", [
    "A.hasNetclass('a') || A.hasNetclass('b')",
    "A.hasNetclass('a*') || A.hasNetclass('b')",
    "B.memberOfFootprint('lib:foo') || B.memberOfFootprint('U1')",
    "(B.hasNetclass('b') || B.hasNetclass('x')) && (A.hasNetclass('b') || A.hasNetclass('y'))",
    "A.hasNetclass('a') || B.hasNetclass('x') || B.hasNetclass('y')",
])
def test_rule_folding_preserves_compound_classes_wildcards_and_swaps(expr):
    from haslam.route import rules
    tree = rules.compile_condition(expr)
    folded = rules.fold_memberships(tree)
    examples = [None, {}, dict(netclass="x,b", ref="U1"), dict(netclass="ab"),
                dict(netclass="a", constituents=["x"], ref="U9", lib="lib:foo")]
    for a in examples:
        for b in examples:
            ctx = rules.Ctx(a, b, "F.Cu", "clearance", False, None)
            assert rules.ev(tree, ctx) == rules.ev(folded, ctx)


def test_bare_and_enveloped_facts_have_the_same_operating_point(tmp_path):
    import json
    from haslam.stage.options import operating_facts
    board = tmp_path / "stage.kicad_pcb"
    assert operating_facts(board) is None
    facts = {"cells": {"cell:buck:U1": {"I_out_A": [1., 2., 3.], "why": "load test"}}}
    for doc in (facts, {"schema": "haslam.intent/1", "facts": facts}):
        board.with_suffix(".haslam_intent.json").write_text(json.dumps(doc))
        assert operating_facts(board) == facts


def test_dc_exit_balance_and_duplicate_pads():
    from shapely.geometry import Point
    from haslam.stage.dc_screen import contacts, copper_sheet
    pad = (Obj(ref="C1"), Obj(number="2", layers=["F.Cu"]), Point(0, 0).buffer(.4))
    port = dict(x=10., y=0., layer="F.Cu", w_mm=.3, current_A=2.)
    amps = {"C1.2": -2.}
    pads, flow = contacts([pad], amps, port)
    assert flow == {"pad0": -2., "exit": 2.}
    assert pads[-1][1].centroid.x == pytest.approx(10)
    with pytest.raises(copper_sheet.Unsupported, match="duplicate"):
        contacts([pad, pad], amps, port)
    with pytest.raises(copper_sheet.Unsupported, match="differs"):
        contacts([pad], amps, dict(port, current_A=1.))


def test_unresolved_current_is_not_zero_or_verified():
    from haslam.stage.dc_screen import qualify
    report = qualify([dict(net="a", state="unresolved"), dict(net="b", state="nominal", over_limit=True)])
    assert report["over_limit"] == ["b"]
    assert report["unresolved"] == ["a"]
    assert report["capacity_verified"] is False


def test_feedback_never_narrows_or_uses_unknown_heat():
    from haslam.stage.dc_screen import width_feedback
    tracks = [Obj(net="power", width=.2), Obj(net="power", width=.25)]
    rows = [dict(net="missing", state="unresolved"),
            dict(net="cool", state="nominal", rise_K=2., rise_delta_K=.01),
            dict(net="power", state="nominal", rise_K=38., rise_delta_K=2.)]
    assert width_feedback(rows, tracks, limit=10.) == {"power": .5}


def test_core_repair_replays_only_for_identical_project_and_geometry(tmp_path, monkeypatch):
    import json
    from haslam.stage import interface
    calls = []
    def repair(path, report, before):
        calls.append(path.name)
        path.write_bytes(path.read_bytes() + b" fixed")
        report.write_text(json.dumps(dict(source=path.name)))
        return dict(errors=0, unconnected=0)
    monkeypatch.setattr(interface, "_reconnect", repair)
    checks = interface.InterfaceChecks()
    for label, rules, data in [("a", "1", b"t"), ("b", "1", b"t"), ("c", "2", b"t"), ("d", "1", b"u")]:
        path = tmp_path / (label + ".kicad_pcb")
        path.write_bytes(data)
        path.with_suffix(".kicad_dru").write_text(rules)
        report = path.with_suffix(".json")
        checks.repair_core(path, report, dict(errors=0, unconnected=1), checks._key(path))
        assert path.read_bytes() == data + b" fixed"
        assert json.loads(report.read_text())["source"] == path.name
    assert calls == ["a.kicad_pcb", "c.kicad_pcb", "d.kicad_pcb"]


def test_layer_specific_trace_floors_leave_inner_copper_available(monkeypatch):
    from haslam.stage import poses
    from haslam.route import rules
    copper = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]
    rb = rules.build(copper, {"min_track": .09, "min_clearance": .09}, {}, {"rail"})
    rb.rules.append(rules.Rule("heavy copper", None, lambda l: l in {"F.Cu", "B.Cu"},
                               [rules.Constraint("track_width", min=.16),
                                rules.Constraint("clearance", min=.17)], source="custom"))
    book = Obj(rb=rb, custom=True, item=lambda *a, **k: dict(type="Track", net="rail", copper=True))
    monkeypatch.setattr(poses, "_RuleBook", lambda *a: book)
    monkeypatch.setattr(escape, "_spec", lambda *a: (.09, .45, .2))
    widths, gaps = escape.layer_floors(Obj(rules=Obj(track_min=.09)), ["rail"], copper)
    assert [widths["rail", layer] for layer in copper] == [.16, .09, .09, .16]
    assert [gaps["rail", layer] for layer in copper] == [.17, .09, .09, .17]
