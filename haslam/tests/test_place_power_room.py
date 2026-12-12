# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Room for power copper (haslam.place.power_room) on power_width_bench's obd_u301 board: escape boxes in front of
U301's small power pins, the minimal-move pass that clears them, channels, and the placer's soft term."""
from pathlib import Path

import pytest

from haslam.place import power_room as PR

REPO = Path(__file__).resolve().parents[2]
OBD = REPO / "tools/research/routing/power_width_bench/boards/obd_u301/obd_u301.kicad_pcb"


@pytest.fixture(scope="module")
def obd():
    if not OBD.exists():
        pytest.skip("power_width_bench boards not in this checkout")
    from haslam.board.kicad_file import load
    return load(OBD, rules=True)


def test_escape_boxes_sit_ahead_of_the_small_power_pins(obd):
    ctx = PR.context(obd, loops=False)
    boxes = PR.escape_boxes(ctx, ctx.poses0)
    pins = {b.pin for b in boxes}
    # VBAT 13/17, SW1 18, SW2 3, VBUS 4; GND has a pour and is left to its plane
    assert pins == {"U301.13", "U301.17", "U301.18", "U301.3", "U301.4"}
    u = ctx.courtyard("U301", ctx.poses0["U301"])
    for b in boxes:
        w, c = ctx.power[b.net]
        assert b.geom.area == pytest.approx((w + 2 * c) * PR.ESCAPE_LEN, rel=1e-6)
        assert not b.geom.within(u)     # it starts at the pin's outer end, outside the package


def test_escape_room_clears_the_boxes_legally_and_keeps_the_outline(obd):
    rep = {}
    poses, rep = PR.run(obd, "escape_room", report=rep)
    ctx = PR.context(obd)
    boxes = PR.escape_boxes(ctx, poses)
    assert rep["escape_conflicts_before"]
    assert not PR.conflicts(ctx, poses, boxes)
    assert not rep["overlaps_after"] and not rep["escape_unresolved"]
    assert set(rep["displaced"]) <= {"C304", "C305", "C312", "C302"}
    assert all(v <= PR.LOOP_CAP + 1e-9 for v in rep["loop_ratio"].values())
    assert poses["U301"] == ctx.poses0["U301"]      # ICs are held; their satellites move


def test_channels_reach_every_power_net_without_a_pour(obd):
    ctx = PR.context(obd, loops=False)
    rep = {}
    ch = PR.channels(ctx, ctx.poses0, report=rep)
    assert {r.net for r in ch} == {n for n in ctx.power if n not in ctx.zoned}
    assert not rep.get("channel_unroutable")


def test_escape_grid_prices_unrelated_bodies_only(obd):
    from haslam.place.problem import Problem
    P = Problem.build(obd)
    grid, rep = PR.escape_grid(P)
    ref = {p.i: p.ref for p in P.parts}
    srcs = {ref[i] for i, (_s, srs, _t) in grid.items() if any(srs)}
    assert srcs == {"U301"}
    assert len(rep["boxes"]) == 5
    # L301 has pads on SW1 and SW2: free in those boxes, a target of VBAT's and VBUS's
    l301 = next(v for i, v in grid.items() if ref[i] == "L301")
    assert len(l301[2][0]) == 3


def test_declared_load_reserves_only_selected_escapes(obd):
    from haslam.place.problem import Problem
    p = Problem.build(obd)
    _, small = PR.escape_grid(p, loads={"VBUS": .001}, declared_only=True)
    _, large = PR.escape_grid(p, loads={"VBUS": 8.}, declared_only=True)
    assert not small["boxes"]
    assert {row["pin"] for row in large["boxes"]} == {"U301.4"}
