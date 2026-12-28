# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Current through a complete cut must obey KCL even on a coarse mesh.

The expected currents below come from terminal balance, symmetry or parallel
sheet resistance. They do not depend on a reference mesher or on local |J|.
"""
import math

import pytest

from haslam.review.dc import Snapshot
from test_review_dc import pad, pcb


def segment(start, end, width, layer="F.Cu"):
    return (f'(segment (start {start[0]} {start[1]}) (end {end[0]} {end[1]})'
            f' (width {width}) (layer "{layer}") (net "V"))')


def solve(tmp_path, parts, drive, pitch):
    snap = Snapshot(pcb(tmp_path, parts))
    result = snap.solve("V", drive, pitch=pitch, sections=True)
    assert "error" not in result, result
    strokes = {}
    for layer, attr in result["attribution"].items():
        assert "error" not in attr, attr
        for row in attr["tracks"]:
            strokes[layer, tuple(row["start_mm"]), tuple(row["end_mm"])] = row
    return result, strokes


def samples(row, n=3):
    readings = row["sections"]
    assert len(readings) == n
    assert row["section_status"] == ("sampled" if n == 3 else "partial")
    return [s["current_A"] for s in sorted(readings, key=lambda x: x["fraction"])]


def check(row, amps, drive, n=3):
    expected = amps if isinstance(amps, list) else [amps] * n
    assert samples(row, n) == pytest.approx(expected, rel=0, abs=2e-7 * abs(drive))


parametrize = pytest.mark.parametrize


@parametrize("pitch,end,width", [
    (.25, (3., 3.), .1),       # profile cut through large diagonal elements
    (.25, (3., 2.), .1),
    (.125, (1.2, 3.), .8),     # broad stroke close to pad corners
    (.125, (2.1, -3.), .8),
    (.0625, (3., 2.), .2),
])
@parametrize("reverse", [False, True])
def test_single_skew_trace(tmp_path, pitch, end, width, reverse):
    a, b = ((0., 0.), end)
    p, q = (b, a) if reverse else (a, b)
    parts = pad("A", *a) + pad("B", *b) + segment(p, q, width)
    _, strokes = solve(tmp_path, parts, {"A.1": 1., "B.1": -1.}, pitch)
    check(strokes["F.Cu", p, q], -1. if reverse else 1., 1.)


@parametrize("pitch,x,length", [
    (.25, 1.1, 1.5),
    (.125, 4.024, 1.0),
    (.0625, 4.024, .75),
])
def test_open_stub_carries_no_net_current(tmp_path, pitch, x, length):
    a, b, c, d = (0, 0), (11, 0), (x, 0), (x, length)
    parts = pad("A", *a) + pad("B", *b) + segment(a, b, .25) + segment(c, d, .8)
    result, strokes = solve(tmp_path, parts, {"A.1": 1., "B.1": -1.}, pitch)
    check(strokes["F.Cu", c, d], 0., 1.)
    check(strokes["F.Cu", a, b], 1., 1.)
    # A dead end still redistributes current near the junction. Zero net flux
    # cannot be used to drop an element's dissipated energy.
    attr = result["attribution"]["F.Cu"]
    energy = attr["shared_or_pour_W"] + math.fsum(r["exclusive_loss_W"] for r in attr["tracks"])
    assert energy == pytest.approx(result["loss_W"], rel=1e-7)


@parametrize("ia,ib", [(.11, .23), (1., -.72), (.002, -.0005)])
def test_unequal_branch_tap_and_sign(tmp_path, ia, ib):
    a, b, junction, c = (0, 0), (12, 0), (6, 0), (6, 4)
    parts = (pad("A", *a) + pad("B", *b) + pad("C", *c)
             + segment(a, b, .2) + segment(c, junction, .13))
    drive = {"A.1": ia, "B.1": ib, "C.1": -ia-ib}
    _, strokes = solve(tmp_path, parts, drive, .25)
    magnitude = max(map(abs, drive.values()))
    # The central trunk cut hits the branch and cannot be called independent.
    check(strokes["F.Cu", a, b], [ia, -ib], magnitude, n=2)
    check(strokes["F.Cu", c, junction], -ia-ib, magnitude)


@parametrize("amps", [2.5, -3., 1e-6])
def test_thin_parallel_paths(tmp_path, amps):
    p, q, r, s = (11, -.275), (0, -.275), (0, .175), (11, .175)
    parts = pad("A", 0) + pad("B", 11) + segment(p, q, .1) + segment(r, s, .4)
    _, strokes = solve(tmp_path, parts, {"A.1": amps, "B.1": -amps}, .25)
    check(strokes["F.Cu", p, q], -.2*amps, amps)
    check(strokes["F.Cu", r, s], .8*amps, amps)


def test_diagonal_parallel_conservation_without_assuming_the_split(tmp_path):
    p, q, r, s = (.18, -.18), (7.18, 6.82), (6.82, 7.18), (-.18, .18)
    parts = pad("A", 0) + pad("B", 7, 7) + segment(p, q, .12) + segment(r, s, .22)
    _, strokes = solve(tmp_path, parts, {"A.1": .45, "B.1": -.45}, .25)
    first = samples(strokes["F.Cu", p, q])
    second = samples(strokes["F.Cu", r, s])
    assert min(first) > 0 and max(second) < 0
    assert first == pytest.approx([first[0]]*3, abs=1e-7)
    assert second == pytest.approx([second[0]]*3, abs=1e-7)
    assert first[0] - second[0] == pytest.approx(.45, abs=1e-7)


def test_via_intersects_one_cut_and_drains_the_branch(tmp_path):
    a, b, via = (0, 0), (11, 0), (5.5, 0)
    parts = (pad("A", *a) + pad("B", *b, layer="B.Cu")
             + segment(a, b, .16) + segment(b, via, .2, "B.Cu")
             + '(via (at 5.5 0) (size .7) (drill .3) (layers "F.Cu" "B.Cu") (net "V"))')
    result, strokes = solve(tmp_path, parts, {"A.1": .37, "B.1": -.37}, .25)
    check(strokes["F.Cu", a, b], [.37, 0.], .37, n=2)
    check(strokes["B.Cu", b, via], -.37, .37)
    assert len(result["vias"]) == 1
    assert result["vias"][0][3] == pytest.approx(.37, abs=1e-7)
