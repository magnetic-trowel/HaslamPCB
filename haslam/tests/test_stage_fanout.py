# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Synthetic invariant and physics checks for joint escapes."""

from types import SimpleNamespace as NS

import pytest
from shapely.geometry import LineString, box

from haslam.stage import fanout, junction_bound, terminal_guard
from haslam.stage import exploration as ex
from test_stage_exploration import fine, moves, run, stage


def network():
    return dict(
        area=1000.0,
        h=10.0,
        ambient=25.0,
        sinks=[],
        parts={"chip": dict(W=1.0, slope=0.002, R=10.0, limit_C=90.0, sink_G=0.0)},
    )


def test_slope_and_area_bound():
    plan = network()
    b = junction_bound.junction_bounds(plan)["parts"]["chip"]
    assert b["minimum_junction_C"] == pytest.approx(25 + 60 / (1 - 0.12))
    assert b["state"] == "above_limit"
    plan["area"] = b["minimum_area_mm2"]
    assert junction_bound.junction_bounds(plan)["parts"]["chip"][
        "minimum_junction_C"
    ] == pytest.approx(90.0)
    plan["area"] *= 2
    assert (
        junction_bound.junction_bounds(plan)["parts"]["chip"]["state"]
        == "not_ruled_out"
    )


@pytest.mark.parametrize(
    "key,value,state",
    [
        ("sink_G", 0.01, "external_sink"),
        ("slope", -0.01, "unsupported_source"),
        ("R", float("nan"), "unsupported_source"),
        ("W", None, "unsupported_source"),
    ],
)
def test_bounds_cannot_ignore_cooling_or_missing_data(key, value, state):
    plan = network()
    plan["parts"]["chip"][key] = value
    assert junction_bound.junction_bounds(plan)["state"] == state


def test_unstable_and_unsupported_boundary():
    p = network()
    p["parts"]["chip"]["slope"] = 0.02
    row = junction_bound.junction_bounds(p)["parts"]["chip"]
    assert row["state"] == "unstable_lower_bound" and row["minimum_junction_C"] is None
    p["area"] = 0
    assert junction_bound.junction_bounds(p)["state"] == "invalid_boundary"
    p["sinks"] = [{"region": "board"}]
    assert junction_bound.junction_bounds(p)["state"] == "external_sink"


@pytest.mark.parametrize("axis,sign", [(0, 1), (0, -1), (1, 1), (1, -1)])
def test_fan_respects_order_and_outward_direction(axis, sign):
    group = []
    for i in (1, 0, 2):
        x, y = (i, 0) if axis == 1 else (0, i)
        group.append(
            (
                {"net": str(i)},
                NS(width=0.2),
                box(x - 0.15, y - 0.15, x + 0.15, y + 0.15),
            )
        )
    result = fanout.rays(group, axis, sign, {"1"}, 2, 0.6)
    for start, elbow, end in result.values():
        assert sign * (end[axis] - elbow[axis]) == pytest.approx(2)
    assert result["0"][-1][1 - axis] < 0 and result["2"][-1][1 - axis] > 2
    assert result["1"][-1][1 - axis] == pytest.approx(1)


def test_taper_uses_clearance_and_real_terminal():
    wall = LineString([(-1, 0.2), (0, 0.2), (2, 1.8)])
    parts = fanout.taper([(0, 0), (0.02, 0), (2, 0)], wall, 0.2, 1.0, 2.0)
    assert parts[0][0] < parts[-1][0] == 1.0
    assert max(w for w, _, _ in parts) > 1
    assert all(LineString([a, b]).distance(wall) >= w / 2 - 1e-9 for w, a, b in parts)
    with pytest.raises(ValueError, match="blocked fan neck"):
        fanout.taper([(0, 0), (2, 0)], wall, 0.5, 1.0, 2.0)
    with pytest.raises(ValueError, match="insufficient landing"):
        fanout.taper([(0, 0), (0.1, 0)], wall, 0.2, 1.0, 2.0)


@pytest.mark.parametrize(
    "obstacle", ["lock", "via", "second_pad", "branch", "wrong_tip", "zone"]
)
def test_ineligible_stubs_are_never_ripped(monkeypatch, obstacle):
    t = NS(
        net="out",
        start=(0, 0),
        end=(1, 0),
        layer="F.Cu",
        uuid="x",
        locked=False,
        mid=None,
    )
    pad = NS(net="out", layers=["F.Cu"])
    b = NS(footprints=[NS(uuid="u", pads=[pad])], tracks=[t], vias=[], zones=[])
    exits = [dict(net="out", port=dict(x=1, y=0, layer="F.Cu"))]
    monkeypatch.setattr(fanout, "pad_poly", lambda *args: box(-0.1, -0.1, 0.1, 0.1))
    assert fanout.banks(b, exits)
    if obstacle == "lock":
        t.locked = True
    if obstacle == "via":
        b.vias.append(NS(net="out"))
    if obstacle == "second_pad":
        b.footprints[0].pads.append(pad)
    if obstacle == "branch":
        b.tracks.append(t)
    if obstacle == "wrong_tip":
        exits[0]["port"]["x"] = 2
    if obstacle == "zone":
        b.zones.append(NS(net="out", locked=True))
    assert not fanout.banks(b, exits)


def test_monotone_control_and_diagnostic_partial():
    assert run(config=ex.Config(policy="monotone"))[0][1] == 0
    m = stage()
    m["thermal"]["high_parts"] = ["U"]
    m["output_stress"]["results"][0]["over_limit"] = True

    def repair(pair, move, i, row):
        mod, _ = pair
        mod["copper"].append(i)
        mod["output_stress"]["results"][0]["over_limit"] = False
        return mod, 1

    result, history = ex.search(
        (m, 0),
        repair,
        [],
        1,
        lambda: False,
        fine,
        config=ex.Config(fanout=True),
        context="fixed",
        propose=moves,
        fanout_available=lambda *args: True,
    )
    assert history[0]["kind"] == "fanout"
    assert history[0]["partial"] and history[0]["checks"]
    assert result[1] == 0 and history[0]["incumbent"] == 0


def test_selective_extension():
    nets = ["a", "b"]
    exits = [
        dict(net=n, port=dict(layer="F.Cu", x=1.0, y=i, w_mm=1.0), length_mm=1.0)
        for i, n in enumerate(nets)
    ]
    board = NS(
        tracks=[
            NS(
                net=n,
                layer="F.Cu",
                start=(0.0, i),
                end=(1.0, i),
                locked=False,
                mid=None,
            )
            for i, n in enumerate(nets)
        ]
    )
    rows = {n: dict(rise_K=r, rise_delta_K=0.1) for n, r in zip(nets, (8.5, 5.0))}
    tracks = fanout.extend(board, exits, nets, 1.0, 1.2, rows, 8.5)
    assert [t[2] for t in tracks] == [1.2, 1.0]
    assert all(e["length_mm"] == 2 and e["port"]["x"] == 2 for e in exits)
    with pytest.raises(ValueError, match="ambiguous"):
        fanout.extend(board, exits, nets, 1.0, 1.2, rows, 8.5)


def test_ambiguous_or_missing_terminal_evidence_blocks_acceptance():
    m = stage()
    case = m["output_stress"]["results"][0]["cases"][0]
    case.update(coarse_nodes=100, nodes=300)
    ref = dict(case, rise_K=20, over_limit=True)
    compare = terminal_guard.comparison
    assert compare(ref, case) is None
    assert compare(ref, dict(case, nodes=100)) == "terminal mesh did not refine"
    assert compare(ref, dict(case, rise_K=9.96)) == "unresolved finer terminal margin"
    assert compare(ref, dict(case, rise_K=10.01)) == "finer terminal overload"
    assert compare(ref, dict(case, state="unresolved")) == "unresolved finer terminal"
    assert compare(ref, dict(case, max_via_util=1.01)) == "finer terminal overload"
    assert compare(ref, dict(case, loss_W=float("nan"))) == "invalid finer terminal"
    b = stage()
    b["output_stress"]["results"][0]["cases"][0]["injection"] = {"U.1": 0.2}
    assert terminal_guard.check(m, b, None, {}) == "changed terminal excitation"


def test_finer_pair_uses_matched_pitch():
    a, b = stage(), stage()
    calls = []

    def solve(i, k, r, case, pitch):
        calls.append((i, pitch))
        return dict(case, coarse_nodes=100, nodes=300)

    rec = {}
    assert terminal_guard.check(a, b, solve, rec) is None
    assert calls == [(0, 0.0625), (1, 0.0625)]
    assert rec["terminals"][0]["requested_pitch_mm"] == 0.03125


def test_search_retries_extension_from_unmodified_parent():
    seed = stage()
    seed["output_stress"]["results"][0]["over_limit"] = True

    def evaluate(pair, move, i, row):
        m, path = pair
        if i == 1:
            raise ValueError("blocked")
        m["copper"].append(i)
        m["output_stress"]["results"][0]["over_limit"] = False
        return m, path + 1

    result, steps = ex.search(
        (seed, 0),
        evaluate,
        [],
        3,
        lambda: False,
        fine,
        config=ex.Config(fanout=True, extension_mm=0.7),
        context="fixed",
        propose=moves,
        fanout_available=lambda *args: True,
    )
    assert [r["kind"] for r in steps] == ["fanout", "fanout_extend", "fanout_extend"]
    assert [r["parent"] for r in steps] == [0, 1, 1]
    assert steps[0]["incumbent"] == 0 and result[0]["copper"] == [0, 2]
