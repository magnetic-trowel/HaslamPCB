# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Independent wire integrals and phasors for the stage placement screen."""
from types import SimpleNamespace as NS

import pytest

from haslam.stage import path_screen as paths


def _board():
    def part(ref, x, *nets, fixed=False):
        pads = [NS(number=str(n), net=net, lx=0., ly=0.) for n, net in enumerate(nets, 1)]
        return NS(ref=ref, uuid=ref, x=x, y=0., rot=0., side="F", locked=fixed, pads=pads)
    board = NS(footprints=[part("U", 3, "in", "sw", "0"), part("L", 5, "sw", "out"),
                           part("C", 6, "out", "0"), part("J", 0, "in", "0", fixed=True),
                           part("P", 10, "out", "0", fixed=True)])
    cell = dict(cell="buck", roles=dict(controller=["U"], inductor=["L"], output_caps=["C"]),
                nets=dict(vin="in", vout="out", sw="sw", gnd="0"))
    currents = {"J.1": .4, "U.1": -.4, "U.2": 1., "L.1": -1., "L.2": 1., "P.1": -1.,
                "P.2": 1., "U.3": -.6, "J.2": -.4}
    drive = (150000., {"L.1": -1j, "L.2": 1j, "C.1": -1j, "C.2": 1j, "U.3": -1j, "U.2": 1j})
    return board, cell, currents, drive


def test_integral_of_shared_return_rotations_and_absolute_current():
    b, cell, feeds, drive = _board()
    screen = paths.prepare(b, cell, feeds, drive=drive)
    # Ground carries 0.4 A for 3 mm and the whole amp for the last 7 mm.
    assert screen.at()["by_net_A2mm"] == pytest.approx(
        {"in": .16*3, "sw": 2, "out": 5, "0": .16*3 + 7})
    # Independent wire integrals for a reversed stage and two translations.
    expected = [2*.16*x + 2 + 10-(x-2) + 10-x for x in (4, 7)]
    assert screen.costs([(4, 0), (7, 0)], 180) == pytest.approx(expected)
    assert screen.at((4, 0, 180))["axes"]["path_dc_A2mm"] == pytest.approx(expected[0])
    doubled = paths.prepare(b, cell, {t: 2*i for t, i in feeds.items()}, drive=drive)
    assert doubled.costs([(4, 0)], 180)[0] == pytest.approx(expected[0]*4)


def test_winding_return_and_external_current_coverage():
    b, cell, feeds, drive = _board()
    # Switch node 2 mm, output 1 mm, return 3 mm. Moving just the
    # return land should change the length even with unchanged banks.
    assert paths.prepare(b, cell, feeds, drive=drive).at()["axes"]["ripple_mm"] == 6
    b.footprints[2].pads[1].lx = 7
    assert paths.prepare(b, cell, feeds, drive=drive).at()["axes"]["ripple_mm"] == 13
    drive[1].update({"P.2": .1j, "C.2": .9j})
    row = paths.prepare(b, cell, feeds, drive=drive).at()
    assert "ripple_mm" not in row["axes"]
    assert row["ripple_external_per_A"] == pytest.approx(.1)
    assert "beyond stage" in row["ripple_unavailable"]


def test_unbalanced_and_unknown_boundaries_never_become_cheap_proposals():
    b, cell, feeds, drive = _board()
    b.footprints[-1].locked = False
    partial = paths.prepare(b, cell, feeds, drive=drive)
    assert partial.costs([(0, 0)], 0) is None
    assert "can move" in partial.at()["dc_unavailable"]
    whole = paths.prepare(b, cell, feeds, immutable={"P"}, drive=drive)
    snapshot = paths.prepare(b, cell, feeds, drive=drive, external="placed")
    assert whole.at()["axes"] == snapshot.at()["axes"]
    rows = [dict(_sp=k, pose=(3, 0, 0), obj={"feed": 1.}) for k in "ab"]
    assert paths.annotate(rows, {"a": whole, "b": whole}) == ["path_dc_A2mm", "ripple_mm"]
    changed = paths.prepare(b, cell, {t: i*2 for t, i in feeds.items()}, immutable={"P"}, drive=drive)
    assert paths.annotate(rows, {"a": whole, "b": changed}) == ["ripple_mm"]
    assert not paths.annotate(rows, {"a": whole, "b": snapshot})
    assert all(c["obj"] == {"feed": 1.} for c in rows)
    assert paths.annotate(rows, {"a": whole, "b": partial}) == ["ripple_mm"]
    assert all(c["obj"] == {"feed": 1., "ripple_mm": 6} for c in rows)
    feeds.pop("P.2")
    broken = paths.prepare(b, cell, feeds, immutable={"P"}, drive=drive)
    assert "unbalanced" in broken.at()["dc_unavailable"]


def test_specialist_pick_keeps_fanout_priority_and_explicit_axes():
    from haslam.stage import integrate
    def row(watts, trapped, launch, distance):
        return dict(obj={"W.stage": watts, "loop_mm": 1., "switch_mm2": 2., "exposure": .5,
                         "trapped_ports": trapped, "unlaunched_ports": launch,
                         "path_dc_A2mm": distance, "ripple_mm": distance})
    rows = [row(.1, 1, 0, .1), row(.2, 0, 1, .2), row(.3, 0, 0, .3)]
    idx, detail = integrate.pick(rows)
    assert idx == 2
    assert {"path_dc_A2mm", "ripple_mm"} <= set(detail["pick_axes"])
    assert integrate.pick(rows, axes=("W",))[0] == 0
