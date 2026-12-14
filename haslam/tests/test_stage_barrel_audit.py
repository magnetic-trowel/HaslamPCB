# SPDX-License-Identifier: GPL-3.0-or-later
from dataclasses import replace

import numpy as np
import pytest
from shapely.geometry import box

from haslam.board.model import Via
from haslam.route.critical_physics import via_current
from haslam.stage.barrel_audit import Span, check_flow, cut_bound, mix_spans, signed_options, topology
from haslam.stage.contact_heat import barrel_packets
from haslam.physics import copper_sheet


def edge(name, a, b):
    return Span(name, "F.Cu", "B.Cu", a, b, .3, 1.6, (a, b))


def test_series_reverse_and_parallel():
    a, b = edge("a", 0, 1), edge("b", 2, 1)
    demand = [1.054, 0., -1.054]
    limit = 1.054 / via_current(.3)
    bound, forced = cut_bound(demand, [a, b])
    assert bound == pytest.approx(limit)
    assert forced == {a.key: 1.054, b.key: -1.054}
    assert check_flow(demand, [a, b], forced)["over_limit"]
    with pytest.raises(ArithmeticError):
        check_flow(demand, [a, b], {a.key: 1.054, b.key: 1.054})
    b = replace(b, a=0)
    demand = [1.054, -1.054]
    bound, forced = cut_bound(demand, [a, b])
    assert not forced and bound == pytest.approx(limit/2)
    # A feasible equal split cannot guarantee actual sharing.
    result = check_flow(demand, [a, b], {a.key: 1., b.key: .054})
    assert result["over_limit"] and result["lower_util"] < 1


def test_shunted_and_missing():
    a = edge("a", 0, 0)
    assert cut_bound([0.], [a])[1] == {}
    with pytest.raises(ValueError):
        check_flow([0.], [a], {})
    with pytest.raises(ValueError):
        cut_bound([1., -1.], [a])
    with pytest.raises(ValueError):
        cut_bound([1., -1.], [])
    with pytest.raises(ValueError):
        cut_bound([1., -1.], [a, a])


def test_rms_not_mean_and_partition():
    s = edge("a", 0, 1)
    states = [check_flow([i, -i], [s], {s.key: i}) for i in (1., -1.)]
    mixed = mix_spans(states, [.5, .5])
    row, = mixed
    assert row["rms_A"] == 1 and row["mean_A"] == 0
    packets = list(barrel_packets(mixed))
    assert [p["layer"] for p in packets] == ["F.Cu", "B.Cu"]
    assert sum(np.dot(p["weights"], p["watts"]) for p in packets) == pytest.approx(states[0]["barrel_W"])
    with pytest.raises(ValueError):
        mix_spans(states, [.5, .6])
    states[1]["spans"][0]["drill_mm"] = .5
    with pytest.raises(ValueError):
        mix_spans(states, [.5, .5])


def test_signed_via_only_ideal_pads():
    layers = ["F.Cu", "B.Cu"]
    via = Via("v", "n", 0., 0., .6, .3, layers)
    g = box(-.5, -.5, .5, .5)
    pads = [("a", g, layers[:1]), ("b", g, layers[1:])]
    fills = dict.fromkeys(layers, [g])
    flow = {"a": -2., "b": 2.}
    depths = dict(zip(layers, [0., 1.6]))
    loads, spans = topology("n", [], [via], fills, pads, flow, depths)
    span, = spans
    assert cut_bound(loads, spans)[1][span.key] == -2.
    args = ("n", [], [via], pads, fills, flow, dict.fromkeys(layers, .035), 1.6,
            dict.fromkeys(layers, 0.))
    r = copper_sheet.evaluate(*args, electrical_only=True, **signed_options())
    assert r["dc_sections"][0][-1] == pytest.approx(-1.)
    with pytest.raises(ValueError):
        copper_sheet.evaluate(*args, hz=1000, electrical_only=True, **signed_options())


def test_mixed_bridge_and_parallel_unequal_capacities():
    a = edge("a", 0, 1)
    b = replace(edge("b", 1, 0), drill=.5)
    c = replace(edge("c", 1, 2), drill=1.5)
    bound, forced = cut_bound([2., 0., -2.], [a, b, c, edge("d", 1, 1)])
    assert bound == pytest.approx(2/(via_current(.3)+via_current(.5)))
    assert forced == {c.key: 2.}


def test_random_graph_cuts_by_edge_deletion():
    rng = np.random.default_rng(1303)
    for n in range(2, 22):
        edges = [edge(str(i), i, int(rng.integers(i))) for i in range(1, n)]
        for i in range(n//3):
            edges.append(edge("cycle"+str(i), *rng.integers(n, size=2)))
        loads = rng.integers(-3, 4, n)
        loads[0] -= loads.sum()
        _, forced = cut_bound(loads, edges)
        expected = {}
        for e in edges:
            seen = {e.a}
            while True:
                new = seen.copy()
                for other in edges:
                    if e != other and seen.intersection((other.a, other.b)):
                        new.update((other.a, other.b))
                if new == seen:
                    break
                seen = new
            if e.b not in seen:
                expected[e.key] = loads[list(seen)].sum()
        assert forced == expected


def test_edit_moves_attached_end_and_refuses_lock():
    from types import SimpleNamespace as NS
    from haslam.board.model import Track
    from haslam.stage.barrel_move import propose, render
    layers = ["F.Cu", "B.Cu"]
    v = Via("v", "n", 0., 0., .6, .3, layers)
    t = Track("t", "n", layers[0], .2, (0, 0), (2, 0))
    obstruction = Via("o", "m", -.65, 0., .6, .3, layers)
    b = NS(vias=[v, obstruction], tracks=[t], stackup=NS(copper=layers),
           rules=None, footprints=[])
    edits = propose(b, "n", ["v"], .5)
    assert edits["v"]["at"] == edits["t"]["start"]
    assert edits["v"]["at"][0] > 0 and edits["v"]["size"] == (.8,)
    source = '(kicad_pcb\n\t(via (at 0 0) (size .6) (drill .3) (uuid "v"))\n\t(segment (start 0 0) (end 2 0) (uuid "t"))\n)'
    out = render(source, edits)
    assert "(size 0.800000)" in out and "(end 2 0)" in out
    for bad in (source+source, source.replace("(via", "(via (locked yes)")):
        with pytest.raises(ValueError):
            render(bad, edits)
    with pytest.raises(ValueError):
        render(source, {"v": {"drill": (np.nan,)}})
    t.locked = True
    with pytest.raises(ValueError):
        propose(b, "n", ["v"], .5)


def test_sharing_window_signed_cancellation():
    from haslam.stage.barrel_audit import sharing_window
    a = {"v": [2., -2.]}
    b = {"v": [-2., 2.]}
    w = [.5, .5]
    assert sharing_window(a, b, w, {"v": 1.}) == pytest.approx((.25, .75))
    assert sharing_window(a, a, w, {"v": 1.}) is None
    assert sharing_window(a, a, w, {"v": 2.}) == (0., 1.)
    with pytest.raises(ValueError):
        sharing_window(a, b, [.2, .8], {"v": 1.})
    with pytest.raises(ValueError):
        sharing_window(a, {}, w, {"v": 1.})


def test_thermal_output_unchanged_and_section_sign():
    layers = ["F.Cu", "B.Cu"]
    via = Via("v", "n", 2., 1., .6, .3, layers)
    pads = [("a", box(0, .5, 1, 1.5), layers[:1]), ("b", box(3, .5, 4, 1.5), layers[1:])]
    args = ("n", [], [via], pads, dict.fromkeys(layers, [box(0, 0, 4, 2)]),
            {"a": -2., "b": 2.}, dict.fromkeys(layers, .035), 1.6, dict.fromkeys(layers, 2e-5))
    control = copper_sheet.evaluate(*args)
    native = "terminal_model" in signed_options()
    signed = copper_sheet.evaluate(*args, **({} if native else signed_options()))
    assert signed["dc_sections"][0][-1] == pytest.approx(-1.)
    assert control["barrel_currents"][0][-1] == pytest.approx(1.)
    if native:
        assert signed == control
    else:
        assert {k: v for k, v in signed.items() if k != "dc_sections"} == control
