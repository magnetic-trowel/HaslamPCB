# SPDX-FileCopyrightText: 2026 HaslamPCB contributors
# SPDX-License-Identifier: GPL-3.0-or-later
"""Geometry checks independent of KiCad refill."""
from types import SimpleNamespace as NS

import pytest
import shapely as sh

from haslam.stage.feed_partition import partition
from haslam.stage.integrate import _apart


def _rail(n, y, layer="F.Cu"):
    return NS(net=n, start=(1, y), end=(9, y), layer=layer, mid=None)


def _zone(n, layer="F.Cu"):
    return n, layer, [list(sh.box(0, 0, 10, 10).exterior.coords)], n, 0, .2


def test_divide_according_to_conductors(monkeypatch):
    monkeypatch.setattr("haslam.stage.copper.net_clearance", lambda b, n: .2)
    b = NS(tracks=[_rail("P", 2), _rail("R", 8), _rail("P", 2, "B.Cu")])
    zones = [_zone("P"), _zone("R"), _zone("P", "B.Cu")]
    for order in [zones, zones[::-1]]:
        out = partition(b, order)
        by = {(n, l): sh.Polygon(r[0], r[1:]) for n, l, r, *_ in out}
        assert by["P", "F.Cu"].area == pytest.approx(49)
        assert by["R", "F.Cu"].area == pytest.approx(49)
        assert by["P", "B.Cu"].area == pytest.approx(100)
        assert by["R", "F.Cu"].distance(by["P", "F.Cu"]) == pytest.approx(.2)
        assert by["R", "F.Cu"].contains(sh.Point(2, 8))


def test_ambiguous_sites_do_not_allocate():
    b = NS(tracks=[_rail("P", 2), _rail("R", 2)], rules=None)
    with pytest.raises(ValueError, match="coincident"):
        partition(b, [_zone("P"), _zone("R")])


def test_surrounded_rail_retains_space(monkeypatch):
    monkeypatch.setattr("haslam.stage.copper.net_clearance", lambda b, n: .2)
    inner = list(_zone("R"))
    inner[2] = [list(sh.box(4, 4, 6, 6).exterior.coords)]
    out = _apart(NS(), [inner, _zone("P")])
    a, b = [sh.Polygon(r[0], r[1:]) for _, _, r, *_ in out]
    assert b.distance(a) >= .2 - 1e-12
