# SPDX-License-Identifier: GPL-3.0-or-later
from copy import copy
from types import SimpleNamespace

import numpy as np
import pytest
from haslam.board.model import Stackup
from haslam.stage.barrel_opportunity import BarrelMap
from haslam.stage.thermal import Scene
from shapely import box
from test_stage_thermal import fixture


def scene(layers=2):
    b, p = fixture()
    b.outline = [b.outline[0] - box(1, 1, 2, 2)]
    if layers == 4:
        b.stackup = Stackup(
            ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"],
            [0.035, 0.018, 0.018, 0.035],
            [0.25, 0.992, 0.25],
            [4.2] * 3,
        )
    p["parts"]["a"]["W"] = 0.22
    p["parts"]["b"]["sink_G"] = 0.025
    s = Scene(
        b, {"return": {l: [box(2, 3, 10, 7)] for l in b.stackup.copper}}, p, pitch=0.5
    )
    s.bypass_heat = np.zeros_like(s.q)
    s.bypass_heat[-1, 9, 8] = 0.03
    return s


def rebuilt(s, sites):
    other = copy(s)
    other.grid = copy(s.grid)
    other.grid.vias = list(s.grid.vias) + [
        SimpleNamespace(x=x, y=y, drill=d, layers=range(len(s.grid.names)))
        for x, y, d in sites
    ]
    return other.solve()


@pytest.mark.parametrize("layers", [2, 4])
@pytest.mark.parametrize(
    "sites",
    [
        [(4.2, 5.6, 0.3)],
        [(4.2, 5.6, 0.3), (8.2, 5.6, 0.4)],
        [(4.05, 5.05, 0.2), (4.45, 5.45, 0.2)],
    ],
)
def test_response_matches_new_network(layers, sites):
    s = scene(layers)
    baseline = s.solve()
    f = BarrelMap(s)
    guess = f.evaluate(sites)
    full = rebuilt(s, sites)
    assert abs(full["energy_residual_W"]) < 1e-7
    assert guess["peak_rise_K"] == pytest.approx(full["peak_rise_K"], abs=1e-7)
    assert guess["loss_reduction_W"] == pytest.approx(
        baseline["total_W"] - full["total_W"], abs=1e-9
    )
    for ref, p in full["packages"].items():
        assert guess["margin_K"][ref] == pytest.approx(
            p["limit_C"] - p["junction_C"], abs=1e-7
        )
    assert guess["resolved_sites"] == len({s.grid.cell(x, y) for x, y, d in sites})
    assert not guess["verified"]
    assert s.solve()["total_W"] == baseline["total_W"]


def test_field_and_twin_adapter():
    s = scene()
    f = BarrelMap(s)
    mask = np.zeros_like(s.grid.active)
    cell = s.grid.cell(4.2, 5.6)
    mask[cell] = True
    mask[~s.grid.active] = True
    twin = f.twins(
        {"kind": "twins", "added": [("return", 4.2, 5.6, 0.65, 0.3)], "vias": []}
    )
    a = f.field(0.3, mask=mask)
    assert np.isfinite(a).sum() == 1
    assert a[cell] == twin["peak_gain_K"]
    assert f.field(0.3, mask=mask, ref="a")[cell] == twin["junction_gain_K"]["a"]
    for invalid in [[], [(1.25, 1.25, 0.3)], [(4.0, 4.0, 0.3)] * 2, [(4.0, 4.0, -1.0)]]:
        with pytest.raises(ValueError):
            f.evaluate(invalid)
    with pytest.raises(ValueError):
        f.twins({"kind": "drill"})
    s.unknown = ["x"]
    with pytest.raises(ValueError):
        BarrelMap(s)


def test_all_options_survive_ranking():
    from haslam.stage.barrel_opportunity import rank_twins

    s = scene()
    c = BarrelMap(s)
    uncached = BarrelMap(s, cache_bytes=0)
    opts = {
        i: {"kind": "twins", "added": [("return", x, 5.0, 0.65, 0.3)]}
        for i, x in enumerate([4.0, 8.0, 4.0])
    }
    rows = rank_twins({"first": c, "repeat": uncached}, opts, rise_K=10.0)
    assert rows.keys() == opts.keys()
    assert rows[0] == rows[2]
    assert list(rows).index(0) < list(rows).index(2)
    assert c._column.cache_info().hits == 1
    assert uncached._column.cache_info().currsize == 0
    for row in rows.values():
        assert row["cases"]["first"] == row["cases"]["repeat"]
        assert not row["verified"]
    with pytest.raises(ValueError):
        rank_twins({0: c, 1: BarrelMap(scene(4))}, opts, rise_K=10.0)


def test_pair_is_not_sum_of_two_gains():
    s = scene()
    f = BarrelMap(s)
    a, b = (4.0, 5.75, 0.3), (4.75, 5.75, 0.3)
    separate = sum(f.evaluate([x])["peak_gain_K"] for x in (a, b))
    joint = f.evaluate([a, b])
    assert abs(separate - joint["peak_gain_K"]) > 1e-4
    assert joint["peak_rise_K"] == pytest.approx(
        rebuilt(s, [a, b])["peak_rise_K"], abs=1e-7
    )
